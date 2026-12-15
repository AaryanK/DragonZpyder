"""Authenticated, bounded automatic foreground continuation.

Use the existing request ledger, exact graph checkpoint, native effect
readbacks and Hatchet worker. No browser impersonation, new external writes,
or replay of uncertain operations. A missing proof is a block, not consent.
"""
from __future__ import annotations

import asyncio
import json
import os
from uuid import UUID, uuid5
from contextvars import ContextVar

from .effect_reconciliation import EffectAttempt, digest, native_reconcilers
from .tool_outcomes import tool_outcome

# These names are fixed server-owned capabilities, never provider descriptions.
# Virtual state is checkpoint-local; public research is read-only.
SAFE = frozenset({"ls","glob","grep","read_file","write_file","edit_file",
    "write_todos","task","web_search","web_fetch","inspect_attachment",
    "check_quadratic_gradient_step","check_trilinear_interpolation",
    "select_capabilities","read_execution_receipt"})
OUTPUTS = frozenset({"create_text_artifact","create_document_artifact",
    "create_spreadsheet_artifact","computer_publish_file","generate_image","generate_speech"})
COMPUTER_LOCAL=frozenset({"computer_shell","computer_python","computer_read_file","computer_write_file",
    "computer_list_files","computer_search_files","computer_import_attachment","computer_inspect_attachment",
    "computer_read_pdf_page"})
MCP_READS=frozenset({"search_tools","describe_tool","discover_mcp_actions","describe_mcp_action",
    "discover_mcp_context","read_mcp_context","get_mcp_action_status","search_apps","list_app_tools","inspect_app_access"})
active_scope=ContextVar("dz_foreground_recovery_scope",default=None)


def prior_action_decision(payload,priors,*,provider_read=False):
    """Exact immutable action receipt matching; no semantic equivalence guesses."""
    keys=("connection_id","account_label","policy","arguments","schema_sha256",
          "description_sha256","conversation_id","operation_key","artifact_binding")
    matches=[row for row,prior in priors if all(prior.get(k)==payload.get(k) for k in keys)]
    if matches:
        if len(matches)==1 and matches[0]["state"]=="completed":
            return "reuse",matches[0]
        return "blocked",None
    writes=[(row,prior) for row,prior in priors if prior.get("policy",{}).get("provider_read") is not True]
    if provider_read:
        return "new",None
    if any(row["state"] in ("pending","executing","uncertain") for row,_ in writes):
        return "blocked",None
    if (payload.get("operation_key")=="workspace-populate" and len(writes)==1
            and writes[0][0]["state"]=="completed" and writes[0][1].get("operation_key")=="workspace-create"):
        return "new",None
    return ("review",None) if writes else ("new",None)


def frozen_scope(admission,root,origins):
    raw=admission.get("recovery_scope")
    if not isinstance(raw,dict):
        raw={}
    def ids(key,limit):
        value=raw.get(key,[])
        if not isinstance(value,list) or len(value)>limit or any(not isinstance(v,str) or not 1<=len(v)<=120 for v in value):
            raise ValueError("Invalid recorded recovery capability scope")
        return list(dict.fromkeys(value))
    selected=ids("selected",10)
    automatic=[a for a in ids("automatic",100) if a not in selected]
    return {"root":str(root),"origins":[str(x) for x in origins],"selected":selected,
            "automatic":automatic,"public":ids("public",100),
            "computer":raw.get("computer") is True,"media":raw.get("media") is True,
            "computer_isolated":raw.get("computer_isolated") is True,"pending_messages":[]}


async def lineage(db,owner,cid,parent,root):
    """Recover only recorded same-objective ancestors; fail closed on broken links."""
    origins=[]; current=parent
    while current not in origins and len(origins)<64:
        origins.append(current)
        if current==root:
            return origins
        row=await db.fetchrow("""SELECT objective_admission,response FROM dz_first_party_chat_requests
            WHERE owner_id=$1 AND conversation_id=$2 AND request_id=$3 AND status='completed'
            AND NOT cancel_requested""",owner,cid,current)
        if not row:
            break
        adm=decoded(row["objective_admission"]) or {}
        report=decoded(row["response"]) or {}
        try:
            if adm and adm.get("root_request_id")!=str(root):break
            current=UUID(adm.get("parent_request_id") or report.get("resumed_from_request_id") or report.get("resume_of"))
        except (TypeError,ValueError,AttributeError):break
    raise ValueError("Original objective lineage cannot be reconciled")


def enabled():
    return os.getenv("DRAGONZPYDER_FOREGROUND_RECOVERY_ENABLED")=="1"


def child_id(parent):
    return uuid5(UUID(str(parent)),"dz-foreground-recovery-v1")


def decoded(value):
    if isinstance(value,str):
        try:
            value=json.loads(value)
        except (ValueError,TypeError):
            return None
    return value if isinstance(value,dict) else None


def exact_operations(messages):
    """Pair exact persisted call IDs and tool names; reject ambiguous graphs."""
    calls={}; receipts={}
    if not isinstance(messages,list) or not messages or len(messages)>2000:
        raise ValueError("Missing or oversized checkpoint")
    for message in messages:
        kind=getattr(message,"type",None)
        if kind=="ai":
            if getattr(message,"invalid_tool_calls",None):
                raise ValueError("Invalid checkpoint tool call")
            for call in getattr(message,"tool_calls",[]) or []:
                if not isinstance(call,dict):
                    raise ValueError("Invalid checkpoint call")
                cid=call.get("id"); name=call.get("name"); args=call.get("args")
                if (not isinstance(cid,str) or not 1<=len(cid)<=256 or cid in calls
                        or not isinstance(name,str) or not 1<=len(name)<=120
                        or not isinstance(args,dict) or len(calls)>=256):
                    raise ValueError("Ambiguous checkpoint call")
                calls[cid]=(name,args)
        elif kind=="tool":
            cid=getattr(message,"tool_call_id",None)
            if cid not in calls or cid in receipts or getattr(message,"name",None)!=calls[cid][0]:
                raise ValueError("Unbound checkpoint receipt")
            receipts[cid]=message
    return [(cid,name,args,receipts.get(cid)) for cid,(name,args) in calls.items()]


async def exact_external_action(manager,*,owner,parent,cid,args,receipt):
    """Reconcile only exact origin-bound, integrity-checked approval rows."""
    if manager is None:
        return None
    from .mcp_actions import _bound_receipt,digest as action_digest
    if receipt and receipt.get("action_id"):
        return await _bound_receipt(manager,owner=owner,conversation_id=cid,
            aid=receipt["action_id"],expected_origin_request_id=parent)
    if not all(key in args for key in ("provider_id","tool_name","arguments")):
        return None
    async with manager.pool.acquire() as db:
        rows=await db.fetch("""SELECT * FROM dz_mcp_action_approvals WHERE owner_id=$1
            AND created_at>=now()-interval '7 days' ORDER BY created_at DESC LIMIT 512""",owner)
    if len(rows)>=512:
        return None
    matches=[]
    for row in rows:
        prior=manager.cipher.open(owner,"action:"+str(row["id"]),row["encrypted_payload"])
        if action_digest(prior)!=row["approval_digest"]:
            return None
        if (prior.get("origin_request_id")!=str(parent) or prior.get("conversation_id")!=str(cid)
                or prior.get("connection_id")!=args["provider_id"]
                or prior.get("policy",{}).get("tool")!=args["tool_name"]
                or prior.get("arguments")!=args["arguments"]):
            continue
        files=prior.get("artifact_binding",{}).get("files",[])
        if args.get("artifact_ids"):
            if [p.get("id") for p in files]!=args["artifact_ids"]:continue
        elif args.get("artifact_bindings"):
            if [{"file_id":p.get("id"),"path":p.get("path"),"encoding":p.get("encoding")} for p in files]!=args["artifact_bindings"]:continue
        elif files:
            continue
        matches.append(row["id"])
    if len(matches)!=1:
        return None
    return await _bound_receipt(manager,owner=owner,conversation_id=cid,aid=matches[0],expected_origin_request_id=parent)


async def reconcile_operations(db,*,owner,parent,root,cid,current,authorize,manager=None,scope=None):
    """Persist only proof identities/status; no raw arguments or provider data."""
    from . import artifacts
    evidence=[]
    try:
        operations=exact_operations(current["messages"])
    except (KeyError,TypeError,ValueError):
        return {"state":"blocked","reason":"ambiguous_checkpoint","operations":[]}
    registry=native_reconcilers(db)
    safe=True
    pending=[]
    waiting=False
    computer_safe=False
    if scope and scope["computer"] and scope["computer_isolated"] and any(name in COMPUTER_LOCAL for _,name,_,_ in operations):
        rows=await db.fetch("""SELECT state FROM dz_computer_allocations WHERE owner_id=$1 AND run_id=ANY($2::uuid[])""",owner,[UUID(x) for x in scope["origins"]])
        computer_safe=bool(rows) and all(row["state"]=="destroyed" for row in rows)
        waiting=bool(rows) and not computer_safe
    for ordinal,(call_id,name,args,receipt) in enumerate(operations):
        await authorize()
        attempt=EffectAttempt(owner,parent,digest({"root":str(root)}),str(ordinal),name,call_id,args)
        item={"identity":attempt.identity,"tool":name,"disposition":"unknown"}
        outcome=tool_outcome(receipt) if receipt is not None else "unknown"
        if name in SAFE or name in MCP_READS or (name.startswith("mcp_read_") and outcome=="returned"):
            item["disposition"]="returned" if outcome=="returned" else "safe_local_or_read_retry"
        elif name in COMPUTER_LOCAL and computer_safe:
            item["disposition"]="safe_local_or_read_retry"
        elif name in ("inspect_image","transcribe_audio","computer_review_render","computer_inspect_pdf_visual") and outcome=="returned":
            item["disposition"]="returned"
        elif name in OUTPUTS:
            # An exact returned artifact must still belong to the prior run,
            # and its bytes must independently match its recorded digest.
            value=decoded(getattr(receipt,"content",None)) if receipt is not None else None
            if outcome=="returned" and value:
                metadata=value.get("artifact",value)
                if isinstance(metadata,dict):
                    try:
                        fid=UUID(metadata["id"]); sha=metadata["sha256"]
                        row=await db.fetchrow("""SELECT sha256 FROM dz_agent_artifacts
                            WHERE owner_id=$1 AND run_id=$2 AND id=$3 AND direction='generated'
                            AND storage_state='ready'""",owner,parent,fid)
                        if row is not None and row["sha256"]==sha:
                            info,raw=await artifacts.get(db,owner=owner,file_id=fid)
                            import hashlib
                            if info["sha256"]==sha and hashlib.sha256(raw).hexdigest()==sha:
                                item.update(disposition="verified_applied",artifact_id=str(fid),sha256=sha)
                    except (KeyError,TypeError,ValueError,PermissionError):
                        pass
            if item["disposition"]=="unknown":
                proof=await registry.prove(attempt,authorize)
                if proof is not None and proof.disposition=="verified_applied":
                    item.update(disposition=proof.disposition,source=proof.source)
                    metadata=proof.result.get("artifact",proof.result) if isinstance(proof.result,dict) else {}
                    if isinstance(metadata,dict) and isinstance(metadata.get("id"),str) and isinstance(metadata.get("sha256"),str):
                        item.update(artifact_id=metadata["id"],sha256=metadata["sha256"])
            if receipt is None and item["disposition"]=="verified_applied":
                pending.append({"call_id":call_id,"name":name,"status":"success",
                    "content":{"recovered_artifact_id":item.get("artifact_id"),"sha256":item.get("sha256"),"verified_applied":True}})
            elif outcome!="returned":
                safe=False
        else:
            # Exact external approval receipts may be inspected, never used
            # as authority to repeat or change an action. Provider return is
            # not effect verification. Unknown/new remote mutations are blocked.
            value=decoded(getattr(receipt,"content",None)) if receipt is not None else None
            if manager is not None and (name in ("prepare_mcp_action","invoke_tool") or (value and value.get("action_id"))):
                try:
                    observed=await exact_external_action(manager,owner=owner,parent=parent,cid=cid,args=args,receipt=value)
                    if observed:
                        item["provider_state"]=observed["state"]
                        item["action_id"]=observed.get("action_id")
                        item["disposition"]="external_returned" if observed["state"]=="completed" else "external_blocked"
                        if observed["state"] in ("pending","executing"):
                            waiting=True
                        if receipt is None and observed["state"]=="completed":
                            pending.append({"call_id":call_id,"name":name,"status":"success",
                                "content":{**observed,"effect_verified":False}})
                except Exception:
                    pass
        if item["disposition"] not in ("returned","safe_local_or_read_retry","verified_applied","external_returned"):
            safe=False
        if receipt is None and item["disposition"]=="safe_local_or_read_retry":
            pending.append({"call_id":call_id,"name":name,"status":"error",
                "content":{"status":"interrupted","message":"Prior local or read operation did not settle. Reconstruct or read again only within the current grant."}})
        evidence.append(item)
    return {"state":"safe" if safe else "waiting" if waiting else "blocked","operations":evidence,"pending":pending}


async def resume_one(request, *, db_factory=None):
    """One worker wake. The parent/root fence is durable before child dispatch."""
    if not enabled():
        return {"state":"disabled"}
    from . import first_party_chat as chat
    from .native_workflows import verify_authority
    from .execution_contract import personal_thread
    if db_factory is None:
        db_factory=chat._conversation_db
    runtime=getattr(request.app.state,"agent_runtime",None)
    if runtime is None or runtime._checkpointer is None:
        return {"state":"unavailable"}
    async with db_factory() as db:
        # Only interrupted requests, not arbitrary failure/approval responses.
        # A settled blocked proof is never retried by this unattended path.
        row=await db.fetchrow("""SELECT r.owner_id,r.request_id,r.conversation_id,r.objective_admission
            ,r.response AS response,r.response->>'termination_reason' AS termination_reason,
            r.response->>'recovery_blocked' AS recovery_blocked
            FROM dz_first_party_chat_requests r
            WHERE r.status='completed' AND NOT r.cancel_requested
            AND r.response->>'status'='incomplete'
            AND r.response->>'termination_reason' IN ('interrupted_execution_recovered','execution_deadline',
                'external_outcome_unconfirmed','external_approval_required','external_connection_required')
            AND r.objective_admission->>'recovery_session_hash' ~ '^[0-9a-f]{64}
            AND (r.recovery_operations IS NULL OR r.recovery_operations->>'state' IN ('safe','waiting'))
            AND (r.recovery_claimed_at IS NULL OR r.recovery_claimed_at<now()-interval '15 minutes')
            AND NOT EXISTS(SELECT 1 FROM dz_first_party_chat_requests newer
                WHERE newer.owner_id=r.owner_id AND newer.conversation_id=r.conversation_id
                AND (newer.created_at,newer.request_id)>(r.created_at,r.request_id))
            ORDER BY r.updated_at LIMIT 1""")
        if row is None:
            return {"state":"idle"}
        owner,parent,cid=row["owner_id"],row["request_id"],row["conversation_id"]
        admission=decoded(row["objective_admission"])
        fields=chat.admission_recovery_fields(admission,parent)
        if not fields:
            return {"state":"blocked"}
        original=fields["incomplete_resume"]
        root=UUID(original["root_request_id"]); successor=child_id(parent)
        try:
            origins=await lineage(db,owner,cid,parent,root)
            scope=frozen_scope(admission,root,origins)
        except ValueError:
            await db.execute("""UPDATE dz_first_party_chat_requests SET recovery_operations=$3::jsonb
                WHERE owner_id=$1 AND request_id=$2""",owner,parent,json.dumps({"state":"blocked","reason":"lineage_or_scope_invalid"}))
            return {"state":"blocked"}
        session=admission["recovery_session_hash"]
        lock="dragonzpyder-first-party:"+owner+":"+str(cid)
        if not await db.fetchval("SELECT pg_try_advisory_lock(hashtextextended($1,0))",lock):
            return {"state":"busy"}
        try:
            async def verify():
                if not enabled():
                    raise PermissionError("Foreground recovery disabled")
                await verify_authority(owner,session)
            try:
                await verify()
            except PermissionError:
                await db.execute("""UPDATE dz_first_party_chat_requests SET recovery_operations=$3::jsonb
                    WHERE owner_id=$1 AND request_id=$2""",owner,parent,json.dumps({"state":"blocked","reason":"authority_revoked"}))
                return {"state":"blocked"}
            saved=await asyncio.wait_for(runtime._checkpointer.aget_tuple({"configurable":{
                "thread_id":personal_thread(owner,str(cid))}}),timeout=5)
            current=chat.recoverable_checkpoint_turn(saved.checkpoint.get("channel_values"),parent) if saved is not None else None
            if current is None or chat.checkpoint_recovery_objective(current,parent)!=fields:
                proof={"state":"blocked","reason":"checkpoint_mismatch","operations":[]}
            else:
                proof=await reconcile_operations(db,owner=owner,parent=parent,root=root,cid=cid,current=current,
                    authorize=verify,manager=getattr(request.app.state,"mcp_connections",None),scope=scope)
            response=decoded(row["response"]) or {}
            control=response.get("mcp_approval_request")
            exact_approval=bool(isinstance(control,dict) and any(item.get("action_id")==control.get("action_id")
                and item.get("disposition")=="external_returned" for item in proof.get("operations",[])))
            scope["control_reconciled"]=exact_approval and row["termination_reason"]=="external_approval_required"
            if (row["termination_reason"] not in ("interrupted_execution_recovered","execution_deadline") or row["recovery_blocked"]=="true") and not scope["control_reconciled"]:
                proof={**proof,"state":"waiting" if proof["state"]=="waiting" else "blocked","reason":"original_control_unsettled"}
            if scope["computer"] and not scope["computer_isolated"]:
                if any(item["tool"] in COMPUTER_LOCAL for item in proof.get("operations",[])):
                    proof={**proof,"state":"blocked","reason":"persistent_computer_effect_unconfirmed"}
            from langchain_core.messages import ToolMessage
            scope["pending_messages"]=[ToolMessage(content=json.dumps(p["content"]),name=p["name"],
                tool_call_id=p["call_id"],status=p["status"]) for p in proof.pop("pending",[])]
            # Exact durable root/child reservation, with a lease for crashes
            # BEFORE child admission. Once admitted the child is never replayed.
            async with db.transaction():
                latest=await db.fetchval("""SELECT EXISTS(SELECT 1 FROM dz_first_party_chat_requests p
                    WHERE p.owner_id=$1 AND p.request_id=$2 AND p.conversation_id=$3 AND NOT p.cancel_requested
                    AND p.status='completed' AND NOT EXISTS(SELECT 1 FROM dz_first_party_chat_requests n
                        WHERE n.owner_id=p.owner_id AND n.conversation_id=p.conversation_id
                        AND (n.created_at,n.request_id)>(p.created_at,p.request_id)))""",owner,parent,cid)
                if not latest:
                    return {"state":"superseded"}
                await db.execute("""UPDATE dz_first_party_chat_requests SET recovery_operations=$3::jsonb,
                    recovery_claimed_at=now() WHERE owner_id=$1 AND request_id=$2""",owner,parent,json.dumps(proof))
                if proof["state"]!="safe":
                    return {"state":proof["state"]}
                claimed=await db.fetchval("""UPDATE dz_first_party_chat_requests
                    SET recovery_child_id=$4,recovery_attempts=CASE WHEN recovery_child_id=$4 THEN recovery_attempts ELSE recovery_attempts+1 END
                    WHERE owner_id=$1 AND request_id=$2 AND conversation_id=$3
                    AND created_at>=now()-interval '7 days' AND NOT cancel_requested
                    AND (recovery_child_id=$4 OR (recovery_attempts<3 AND (recovery_child_id IS NULL OR recovery_child_id=$5)))
                    AND NOT EXISTS(SELECT 1 FROM dz_first_party_chat_requests c
                        WHERE c.owner_id=$1 AND c.request_id=$4)
                    RETURNING request_id""",owner,root,cid,successor,parent)
                if claimed!=root:
                    await db.execute("""UPDATE dz_first_party_chat_requests SET recovery_operations=$3::jsonb
                        WHERE owner_id=$1 AND request_id=$2""",owner,parent,json.dumps({**proof,"state":"already_claimed"}))
                    return {"state":"already_claimed"}
        finally:
            await db.execute("SELECT pg_advisory_unlock(hashtextextended($1,0))",lock)
    async def authorize():
        if not enabled():
            raise PermissionError("Foreground recovery disabled")
        await verify_authority(owner,session)
        async with db_factory() as db:
            allowed=await db.fetchval("""SELECT EXISTS(SELECT 1 FROM dz_first_party_chat_requests p
                JOIN dz_first_party_chat_requests r ON r.owner_id=p.owner_id AND r.conversation_id=p.conversation_id
                WHERE p.owner_id=$1 AND p.request_id=$2 AND p.conversation_id=$3 AND r.request_id=$4
                AND r.recovery_child_id=$5 AND NOT p.cancel_requested AND NOT r.cancel_requested
                AND NOT EXISTS(SELECT 1 FROM dz_first_party_chat_requests n
                    WHERE n.owner_id=p.owner_id AND n.conversation_id=p.conversation_id AND n.request_id<>$5
                    AND (n.created_at,n.request_id)>(p.created_at,p.request_id)))""",owner,parent,cid,root,successor)
            if allowed is not True:
                raise PermissionError("Recovery objective cancelled or superseded")
    await authorize()
    # Restore the server-pinned capability ceiling; live checks remain mandatory.
    original_payload=chat.ChatInput.model_validate(admission["payload"])
    payload=chat.ChatInput(message=original["message"],conversation_id=cid,request_id=successor,
        resume_incomplete_request_id=parent,attachment_ids=original_payload.attachment_ids,
        mcp_connection_ids=scope["selected"],allow_computer=scope["computer"],allow_media=scope["media"])
    scope["session_hash"]=session
    token=active_scope.set(scope)
    try:
        await chat._chat_owned(payload,request,owner,recovery_authority=authorize)
    finally:
        active_scope.reset(token)
    return {"state":"resumed","request_id":str(successor)}

            AND r.created_at>=now()-interval '7 days'
            AND (r.recovery_operations IS NULL OR r.recovery_operations->>'state' IN ('safe','waiting'))
            AND (r.recovery_claimed_at IS NULL OR r.recovery_claimed_at<now()-interval '15 minutes')
            AND NOT EXISTS(SELECT 1 FROM dz_first_party_chat_requests newer
                WHERE newer.owner_id=r.owner_id AND newer.conversation_id=r.conversation_id
                AND (newer.created_at,newer.request_id)>(r.created_at,r.request_id))
            ORDER BY r.updated_at LIMIT 1""")
        if row is None:
            return {"state":"idle"}
        owner,parent,cid=row["owner_id"],row["request_id"],row["conversation_id"]
        admission=decoded(row["objective_admission"])
        fields=chat.admission_recovery_fields(admission,parent)
        if not fields:
            return {"state":"blocked"}
        original=fields["incomplete_resume"]
        root=UUID(original["root_request_id"]); successor=child_id(parent)
        try:
            origins=await lineage(db,owner,cid,parent,root)
            scope=frozen_scope(admission,root,origins)
        except ValueError:
            await db.execute("""UPDATE dz_first_party_chat_requests SET recovery_operations=$3::jsonb
                WHERE owner_id=$1 AND request_id=$2""",owner,parent,json.dumps({"state":"blocked","reason":"lineage_or_scope_invalid"}))
            return {"state":"blocked"}
        session=admission["recovery_session_hash"]
        lock="dragonzpyder-first-party:"+owner+":"+str(cid)
        if not await db.fetchval("SELECT pg_try_advisory_lock(hashtextextended($1,0))",lock):
            return {"state":"busy"}
        try:
            async def verify():
                if not enabled():
                    raise PermissionError("Foreground recovery disabled")
                await verify_authority(owner,session)
            try:
                await verify()
            except PermissionError:
                await db.execute("""UPDATE dz_first_party_chat_requests SET recovery_operations=$3::jsonb
                    WHERE owner_id=$1 AND request_id=$2""",owner,parent,json.dumps({"state":"blocked","reason":"authority_revoked"}))
                return {"state":"blocked"}
            saved=await asyncio.wait_for(runtime._checkpointer.aget_tuple({"configurable":{
                "thread_id":personal_thread(owner,str(cid))}}),timeout=5)
            current=chat.recoverable_checkpoint_turn(saved.checkpoint.get("channel_values"),parent) if saved is not None else None
            if current is None or chat.checkpoint_recovery_objective(current,parent)!=fields:
                proof={"state":"blocked","reason":"checkpoint_mismatch","operations":[]}
            else:
                proof=await reconcile_operations(db,owner=owner,parent=parent,root=root,cid=cid,current=current,
                    authorize=verify,manager=getattr(request.app.state,"mcp_connections",None),scope=scope)
            if row["termination_reason"] not in ("interrupted_execution_recovered","execution_deadline") or row["recovery_blocked"]=="true":
                proof={**proof,"state":"waiting" if proof["state"]=="waiting" else "blocked","reason":"original_control_unsettled"}
            if scope["computer"] and not scope["computer_isolated"]:
                if any(item["tool"] in COMPUTER_LOCAL for item in proof.get("operations",[])):
                    proof={**proof,"state":"blocked","reason":"persistent_computer_effect_unconfirmed"}
            from langchain_core.messages import ToolMessage
            scope["pending_messages"]=[ToolMessage(content=json.dumps(p["content"]),name=p["name"],
                tool_call_id=p["call_id"],status=p["status"]) for p in proof.pop("pending",[])]
            # Exact durable root/child reservation, with a lease for crashes
            # BEFORE child admission. Once admitted the child is never replayed.
            async with db.transaction():
                latest=await db.fetchval("""SELECT EXISTS(SELECT 1 FROM dz_first_party_chat_requests p
                    WHERE p.owner_id=$1 AND p.request_id=$2 AND p.conversation_id=$3 AND NOT p.cancel_requested
                    AND p.status='completed' AND NOT EXISTS(SELECT 1 FROM dz_first_party_chat_requests n
                        WHERE n.owner_id=p.owner_id AND n.conversation_id=p.conversation_id
                        AND (n.created_at,n.request_id)>(p.created_at,p.request_id)))""",owner,parent,cid)
                if not latest:
                    return {"state":"superseded"}
                await db.execute("""UPDATE dz_first_party_chat_requests SET recovery_operations=$3::jsonb,
                    recovery_claimed_at=now() WHERE owner_id=$1 AND request_id=$2""",owner,parent,json.dumps(proof))
                if proof["state"]!="safe":
                    return {"state":proof["state"]}
                claimed=await db.fetchval("""UPDATE dz_first_party_chat_requests
                    SET recovery_child_id=$4 WHERE owner_id=$1 AND request_id=$2 AND conversation_id=$3
                    AND NOT cancel_requested AND (recovery_child_id IS NULL OR recovery_child_id=$4)
                    AND NOT EXISTS(SELECT 1 FROM dz_first_party_chat_requests c
                        WHERE c.owner_id=$1 AND c.request_id=$4)
                    RETURNING request_id""",owner,root,cid,successor)
                if claimed!=root:
                    await db.execute("""UPDATE dz_first_party_chat_requests SET recovery_operations=$3::jsonb
                        WHERE owner_id=$1 AND request_id=$2""",owner,parent,json.dumps({**proof,"state":"already_claimed"}))
                    return {"state":"already_claimed"}
        finally:
            await db.execute("SELECT pg_advisory_unlock(hashtextextended($1,0))",lock)
    async def authorize():
        if not enabled():
            raise PermissionError("Foreground recovery disabled")
        await verify_authority(owner,session)
        async with db_factory() as db:
            allowed=await db.fetchval("""SELECT EXISTS(SELECT 1 FROM dz_first_party_chat_requests p
                JOIN dz_first_party_chat_requests r ON r.owner_id=p.owner_id AND r.conversation_id=p.conversation_id
                WHERE p.owner_id=$1 AND p.request_id=$2 AND p.conversation_id=$3 AND r.request_id=$4
                AND r.recovery_child_id=$5 AND NOT p.cancel_requested AND NOT r.cancel_requested
                AND NOT EXISTS(SELECT 1 FROM dz_first_party_chat_requests n
                    WHERE n.owner_id=p.owner_id AND n.conversation_id=p.conversation_id AND n.request_id<>$5
                    AND (n.created_at,n.request_id)>(p.created_at,p.request_id)))""",owner,parent,cid,root,successor)
            if allowed is not True:
                raise PermissionError("Recovery objective cancelled or superseded")
    await authorize()
    # Restore the server-pinned capability ceiling; live checks remain mandatory.
    original_payload=chat.ChatInput.model_validate(admission["payload"])
    payload=chat.ChatInput(message=original["message"],conversation_id=cid,request_id=successor,
        resume_incomplete_request_id=parent,attachment_ids=original_payload.attachment_ids,
        mcp_connection_ids=scope["selected"],allow_computer=scope["computer"],allow_media=scope["media"])
    token=active_scope.set(scope)
    try:
        await chat._chat_owned(payload,request,owner,recovery_authority=authorize)
    finally:
        active_scope.reset(token)
    return {"state":"resumed","request_id":str(successor)}
