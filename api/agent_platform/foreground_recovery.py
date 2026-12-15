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


async def reconcile_operations(db,*,owner,parent,root,cid,current,authorize,manager=None):
    """Persist only proof identities/status; no raw arguments or provider data."""
    from . import artifacts
    evidence=[]
    try:
        operations=exact_operations(current["messages"])
    except (KeyError,TypeError,ValueError):
        return {"state":"blocked","reason":"ambiguous_checkpoint","operations":[]}
    registry=native_reconcilers(db)
    safe=True
    for ordinal,(call_id,name,args,receipt) in enumerate(operations):
        await authorize()
        attempt=EffectAttempt(owner,parent,digest({"root":str(root)}),str(ordinal),name,call_id,args)
        item={"identity":attempt.identity,"tool":name,"disposition":"unknown"}
        outcome=tool_outcome(receipt) if receipt is not None else "unknown"
        if name in SAFE:
            item["disposition"]="returned" if outcome=="returned" else "safe_local_or_read_retry"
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
            if receipt is None or outcome!="returned":
                # Even independently recovered output bytes do not settle a
                # pending graph tool node. Never allow its re-execution.
                safe=False
        else:
            # Exact external approval receipts may be inspected, never used
            # as authority to repeat or change an action. Provider return is
            # not effect verification. Unknown/new remote mutations are blocked.
            value=decoded(getattr(receipt,"content",None)) if receipt is not None else None
            if manager is not None and value and value.get("action_id"):
                try:
                    from .mcp_actions import _bound_receipt
                    observed=await _bound_receipt(manager,owner=owner,conversation_id=cid,
                        aid=value["action_id"],expected_origin_request_id=parent)
                    item["provider_state"]=observed["state"]
                    item["disposition"]="external_returned" if observed["state"]=="completed" else "external_blocked"
                except Exception:
                    pass
        if item["disposition"] not in ("returned","safe_local_or_read_retry","verified_applied"):
            safe=False
        evidence.append(item)
    return {"state":"safe" if safe else "blocked","operations":evidence}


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
            ,r.response->>'termination_reason' AS termination_reason,
            r.response->>'recovery_blocked' AS recovery_blocked
            FROM dz_first_party_chat_requests r
            WHERE r.status='completed' AND NOT r.cancel_requested
            AND r.response->>'status'='incomplete'
            AND r.response->>'termination_reason' IN ('interrupted_execution_recovered','execution_deadline',
                'external_outcome_unconfirmed','external_approval_required','external_connection_required')
            AND r.objective_admission->>'recovery_session_hash' ~ '^[0-9a-f]{64}$'
            AND (r.recovery_operations IS NULL OR r.recovery_operations->>'state'='safe')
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
                    authorize=verify,manager=getattr(request.app.state,"mcp_connections",None))
            if row["termination_reason"] not in ("interrupted_execution_recovered","execution_deadline") or row["recovery_blocked"]=="true":
                proof={**proof,"state":"blocked","reason":"original_control_unsettled"}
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
                    return {"state":"blocked"}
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
    # Reuse exact original user text and selected inputs; never restore flags
    # or app credentials in a worker context. The continuation re-reads files.
    original_payload=chat.ChatInput.model_validate(admission["payload"])
    payload=chat.ChatInput(message=original["message"],conversation_id=cid,request_id=successor,
        resume_incomplete_request_id=parent,attachment_ids=original_payload.attachment_ids)
    await chat._chat_owned(payload,request,owner,recovery_authority=authorize)
    return {"state":"resumed","request_id":str(successor)}
