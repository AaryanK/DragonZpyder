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
from .foreground_request_contract import (
    admission_recovery_fields, recoverable_checkpoint_turn, checkpoint_recovery_objective,
)
from .tool_outcomes import tool_outcome

# These names are fixed server-owned capabilities, never provider descriptions.
# Virtual state is checkpoint-local; public research is read-only.
SAFE = frozenset({"ls","glob","grep","read_file","write_file","edit_file",
    "write_todos","task","web_search","web_fetch","verify_source_excerpt","inspect_attachment",
    "check_quadratic_gradient_step","check_trilinear_interpolation",
    "select_capabilities","read_execution_receipt","inspect_workspace_document","verify_artifact_consistency","load_file_skill","load_authoring_skill","surface_web_describe","describe_workflow_engine"})
OUTPUTS = frozenset({"create_text_artifact","create_document_artifact","create_document_from_workspace",
    "create_spreadsheet_artifact","computer_publish_file","generate_image","generate_speech"})
COMPUTER_LOCAL=frozenset({"computer_shell","computer_cancel_shell","computer_python","computer_read_file","computer_write_file",
    "computer_list_files","computer_search_files","computer_import_attachment","computer_inspect_attachment",
    "computer_read_pdf_page"})
REMOTE_FILE_TOOLS=frozenset({"ls","glob","grep","read_file","write_file","edit_file"})
MCP_READS=frozenset({"search_tools","describe_tool","discover_mcp_actions","describe_mcp_action",
    "discover_mcp_context","read_mcp_context","get_mcp_action_status","search_apps","list_app_tools","inspect_app_access"})
active_scope=ContextVar("dz_foreground_recovery_scope",default=None)


def prior_action_decision(payload,priors,*,provider_read=False):
    """Exact immutable action receipt matching; no semantic equivalence guesses."""
    keys=("connection_id","account_label","policy","arguments","schema_sha256",
          "description_sha256","conversation_id","operation_key","artifact_binding",
          "workspace_plan_digest","workspace_read_context","workspace_preview_run_id")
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
            and writes[0][0]["state"]=="completed" and writes[0][1].get("operation_key")=="workspace-create"
            and writes[0][1].get("workspace_plan_digest")==payload.get("workspace_plan_digest")):
        return "new",None
    return ("review",None) if writes else ("new",None)


def computer_only_text_enabled():
    """Operator rollout for the reduced first-party text harness."""
    return os.getenv("DRAGONZPYDER_FIRST_PARTY_COMPUTER_HARNESS") == "1"


async def admission_capability_scope(request,owner,payload):
    """Record the current server consent ceiling before any paid dispatch."""
    from . import artifacts
    from .media_tools import enabled as media_enabled
    from .native_workflows import enabled as durable_enabled
    computer_only = payload.interaction_modality == "text" and computer_only_text_enabled()
    from .tool_relevance import gmail_attachment_intent
    file_send_only=bool(payload.interaction_modality=="text"
        and not (payload.allow_computer or payload.allow_media or payload.allow_durable)
        and gmail_attachment_intent(payload.message,has_candidates=bool(payload.attachment_ids)))
    scope={"selected":list(payload.mcp_connection_ids),"automatic":[],"public":[],
        "computer":not file_send_only and artifacts.enabled() and os.getenv("DRAGONZPYDER_FIRST_PARTY_COMPUTER_ENABLED")=="1",
        "computer_isolated":False,"computer_persistent":False,"computer_backend":None,"media":not computer_only and media_enabled(),
        "durable":durable_enabled(),"computer_only":computer_only}
    # An early admission cannot prove a computer was ever allocated; a fresh
    # isolated successor never inherits personal filesystem authority.
    if scope["computer"]:
        scope["computer_isolated"]=(os.getenv("DRAGONZPYDER_COMPUTER_PERSISTENT_FILES_ENABLED")!="1"
            and os.getenv("DRAGONZPYDER_COMPUTER_WARM_REUSE_ENABLED")!="1")
    if scope["computer"]:
        try:
            from .computer import ScopedComputerTransport
            transport=ScopedComputerTransport.from_environment()
            scope["computer_persistent"]=bool(transport.personal_files)
            scope["computer_backend"]=transport.backend
        except (KeyError,ValueError,RuntimeError):
            scope["computer"]=False
    from .personal_projects import project_intent
    from .personal_inventory import inventory_intent
    from .platform_capabilities import surface_target,appearance_intent,recall_only_intent,inline_presentation_intent,file_content_intent,project_deletion_subject,file_cleanup_intent,connection_lifecycle_intent
    from .capability_overview import self_description_intent
    overview_requested=self_description_intent(payload.message)
    native_project_only=(payload.interaction_modality=="text" and not scope["selected"]
        and not payload.attachment_ids and not payload.allow_durable
        and (project_intent(payload.message).native_only or inventory_intent(payload.message).native_only
             or bool(surface_target(payload.message)) or appearance_intent(payload.message) or recall_only_intent(payload.message)
             or bool(file_content_intent(payload.message)) or bool(project_deletion_subject(payload.message)) or file_cleanup_intent(payload.message) or bool(connection_lifecycle_intent(payload.message)) or overview_requested or (request.headers.get("x-dz-client-surface")=="web" and inline_presentation_intent(payload.message))))
    if (native_project_only and not payload.allow_computer) or file_send_only:
        scope.update(computer=False,computer_isolated=False,computer_persistent=False,computer_backend=None)
    if native_project_only and overview_requested:
        scope["durable"]=False
        if not payload.allow_media:scope["media"]=False
    if file_send_only:
        scope.update(media=False,durable=False)
    manager=getattr(request.app.state,"mcp_connections",None)
    if manager is not None and os.getenv("DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED")=="1" and not native_project_only:
        try:
            from .mcp_managed_catalog import automatic_chat_accounts
            from .mcp_connections import reviewed_providers,require_gate
            from .mcp_adapter import FIRST_PARTY_PUBLIC_FLAG,reviewed_public_catalog_entries
            require_gate()
            scope["automatic"]=list(automatic_chat_accounts(await manager.list_connections(owner),scope["selected"],reviewed_providers(),
                selected_only=getattr(payload,"mcp_connection_mode","automatic")=="selected_only"))
            scope["public"]=[entry.grant.provider_id for entry in reviewed_public_catalog_entries(enabled_flag=FIRST_PARTY_PUBLIC_FLAG)]
        except Exception:
            pass
    return scope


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
            "computer_isolated":raw.get("computer_isolated") is True,
            "computer_persistent":raw.get("computer_persistent") is True,
            "computer_backend":raw.get("computer_backend") if isinstance(raw.get("computer_backend"),str) else None,
            "durable":raw.get("durable") is True,"computer_only":raw.get("computer_only") is True,"pending_messages":[]}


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


async def observed_reviewed_read_failure(manager, *, owner, scope, args, value):
    """Treat a proven read failure as a read outcome, never an unknown write."""
    if (manager is None or not isinstance(scope,dict) or not isinstance(value,dict)
            or value.get("operation_kind")!="reviewed_read" or value.get("status")!="failed"
            or value.get("action_id") or value.get("provider_id")!=args.get("provider_id")
            or value.get("tool_name")!=args.get("tool_name")):
        return False
    alias=args.get("provider_id")
    if alias not in scope.get("selected",[]) and alias not in scope.get("automatic",[]):
        return False
    from .mcp_connections import reviewed_providers
    try:
        account=next((row for row in await manager.list_connections(owner)
                      if row.get("connection_id")==alias and row.get("status")=="active"),None)
        if not account or (alias in scope.get("automatic",[]) and account.get("automatic_chat") is not True):
            return False
        provider=reviewed_providers().get(account.get("provider_id"))
        return provider is not None and args.get("tool_name") in provider.readonly_tools
    except Exception:
        return False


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


async def verify_connection_control(manager,owner,control,scope):
    """Honor only the exact previously requested and now explicitly authorized connection."""
    if manager is None or not isinstance(control,dict):
        return False
    matches=[row for row in await manager.list_connections(owner)
        if row.get("provider_id")==control.get("provider_id") and row.get("status")=="active"
        and row.get("automatic_chat") is True
        and (control.get("mode")!="enable" or row.get("connection_id")==control.get("connection_id"))]
    if control.get("mode") not in ("connect","enable") or len(matches)!=1:
        return False
    alias=matches[0].get("connection_id")
    if not isinstance(alias,str) or not alias:
        return False
    if alias not in scope["selected"] and alias not in scope["automatic"]:
        if len(scope["automatic"])>=100:
            return False
        scope["automatic"].append(alias)
    scope["settled_connection"]=control
    return True


from .workflow_primitive import recovery_route

WORKFLOW_OPERATIONS={"schedule_workflow":"finite","schedule_cron_workflow":"cron",
    "prepare_event_workflow":"event","confirm_event_workflow":"event","confirm_workflow":"confirmation"}
WORKFLOW_READS=frozenset({"discover_events","discover_workflow_tools","inspect_workflow","inspect_cron_workflow","inspect_event_workflow"})

def personal_process_identity(name,args):
    """Match only directly mapped computer operations, not composite tool guesses."""
    from .computer_contract import workspace_path as _path
    try:
        if name=="computer_shell":
            tool="terminal.exec"; value={"command":args["command"],"cwd":_path(args.get("cwd",".")),
                "timeout_seconds":args.get("timeout_seconds",30)}
        elif name=="computer_python":
            tool="python.exec"; value={"code":args["code"],"cwd":_path(args.get("cwd",".")),
                "timeout_seconds":args.get("timeout_seconds",30)}
        elif name=="computer_read_file":
            tool="files.read"; value={"path":_path(args["path"]),"max_bytes":24000}
        elif name=="computer_write_file":
            tool="files.write"; value={"path":_path(args["path"]),"content":args["content"]}
        elif name=="computer_list_files":
            tool="files.list"; value={"path":_path(args.get("path",".")),"max_entries":200}
        elif name=="computer_search_files":
            tool="files.search"; value={"path":_path(args.get("path",".")),"query":args["query"],"max_matches":100}
        else:
            return None
        return digest({"tool":tool,"arguments":value})
    except (KeyError,TypeError,ValueError):
        return None

def personal_process_state(rows,backend):
    if not backend or any(r["runtime_backend"]!=backend for r in rows):
        return "blocked"
    if any(r["state"]!="destroyed" for r in rows):
        return "waiting"
    if any(r["dispatch_started"] and not r["foreground_return_sha256"] and not r.get("foreground_effect_sha256") and r.get("foreground_readonly") is not True for r in rows):
        return "blocked"
    return "safe"

async def reconcile_personal_write(db,*,owner,parent,row,args,authorize,transport):
    """Read exactly the previously requested file; never replay its mutation."""
    import hashlib
    from .computer_contract import workspace_path as _path
    from .computer_admission import admitted_run,ComputerAdmissionPolicy
    from .computer_artifacts import verify_bytes
    from .personal_dependencies import _conversation_db
    try:
        raw=args["content"].encode("utf-8")
        if len(raw)>200000 or row["foreground_request_id"]!=parent or row["state"]!="destroyed":
            return None
        if row["foreground_operation_sha256"]!=personal_process_identity("computer_write_file",args):
            return None
        await authorize()
        run=admitted_run(db_factory=_conversation_db,owner=owner,run_id=uuid5(row["run_id"],"foreground-file-readback"),
            policy=ComputerAdmissionPolicy.from_environment(),transport=transport,
            authorize=authorize,deadline_seconds=180,max_calls=1)
        try:
            path=_path(args["path"])
            packet=await run.execute("artifact.export",{"path":path,"max_bytes":max(1,len(raw))})
            stored=verify_bytes(packet,path=path,maximum=max(1,len(raw)))
        finally:
            await run.close()
        if stored!=raw or not run.cleanup_confirmed:
            return None
        await authorize()
        sha=hashlib.sha256(raw).hexdigest()
        result=await db.fetchval("""UPDATE dz_computer_allocations SET foreground_effect_sha256=$5
            WHERE owner_id=$1 AND run_id=$2 AND foreground_request_id=$3
              AND foreground_operation_sha256=$4 AND state='destroyed' AND dispatch_started
              AND foreground_return_sha256 IS NULL
              AND (foreground_effect_sha256 IS NULL OR foreground_effect_sha256=$5)
            RETURNING foreground_effect_sha256""",owner,row["run_id"],parent,row["foreground_operation_sha256"],sha)
        return sha if result==sha else None
    except Exception:
        return None

async def claim_workflow_activation(db,*,owner,cid,root,kind,target,mode):
    if kind not in ("finite","cron","event") or mode not in ("create","confirm","draft"):
        raise ValueError("Invalid workflow recovery claim")
    claim={"kind":kind,"target":str(target),"mode":mode}
    # The root identity is stable across recovery successors. This CAS
    # prevents a lost finite/cron/event receipt from creating another kind.
    updated=await db.fetchval("""UPDATE dz_first_party_chat_requests SET workflow_recovery_claim=$4::jsonb
        WHERE owner_id=$1 AND request_id=$2 AND conversation_id=$3 AND NOT cancel_requested
        AND (workflow_recovery_claim IS NULL OR workflow_recovery_claim=$4::jsonb)
        RETURNING request_id""",owner,root,cid,json.dumps(claim))
    if updated!=root:
        raise PermissionError("Original workflow activation identity changed")

async def workflow_recovery_state(db,*,owner,cid,root,origins):
    """Read the existing scheduler ledgers, never infer activation from model output."""
    rows=await db.fetch("""SELECT workflow_recovery_claim,workflow_recovery_draft
        FROM dz_first_party_chat_requests WHERE owner_id=$1 AND conversation_id=$2
        AND request_id=ANY($3::uuid[]) AND NOT cancel_requested""",owner,cid,origins)
    claims=[decoded(r["workflow_recovery_claim"]) for r in rows if r["workflow_recovery_claim"] is not None]
    drafts=[decoded(r["workflow_recovery_draft"]) for r in rows if r["workflow_recovery_draft"] is not None]
    if not claims:
        return None
    if any(x!=claims[0] for x in claims) or any(x!=drafts[0] for x in drafts):
        return {"state":"blocked","reason":"conflicting_workflow_identity"}
    claim=claims[0]
    try:
        kind=claim["kind"]; target=UUID(claim["target"]); mode=claim["mode"]
        if kind not in ("finite","cron","event") or mode not in ("create","confirm","draft"):
            raise ValueError
        if mode!="confirm" and target!=root:
            raise ValueError
    except (KeyError,TypeError,ValueError):
        return {"state":"blocked","reason":"invalid_workflow_identity"}
    from .native_workflows import objective_id
    ident=target if kind=="event" and mode=="confirm" else objective_id(owner,target)
    # Optional scheduler tables can be absent on a deployment that has not
    # enabled the corresponding feature. Absence is not proof of dispatch.
    table,column={"finite":("dz_native_workflows","goal_id"),
        "cron":("dz_native_crons","id"),"event":("dz_event_subscriptions","id")}[kind]
    if not await db.fetchval("SELECT to_regclass($1) IS NOT NULL",table):
        return {"state":"blocked","reason":"original_workflow_ledger_unavailable"}
    row=await db.fetchrow(f"SELECT state,plan FROM {table} WHERE owner_id=$1 AND {column}=$2",owner,ident)
    draft=drafts[0] if drafts else None
    if row is None:
        if draft is not None and mode=="draft" and kind in ("finite","cron"):
            from .first_party_chat import _validate_workflow_draft
            try:
                _validate_workflow_draft(draft,target,cid)
            except (ValueError,TypeError):
                return {"state":"blocked","reason":"workflow_draft_expired_or_invalid"}
            return {**claim,"state":"settled","observed":"draft","draft":draft}
        # All scheduler adapters reserve their authoritative row BEFORE dispatch.
        if mode=="confirm" and kind=="event":
            return {"state":"blocked","reason":"approved_event_draft_missing"}
        return {**claim,"state":"not_dispatched"}
    plan=decoded(row["plan"])
    if not plan or plan.get("conversation_id")!=str(cid):
        return {"state":"blocked","reason":"workflow_conversation_mismatch"}
    observed=row["state"]
    if kind=="event" and mode=="confirm" and observed=="draft":
        return {**claim,"state":"not_dispatched","observed":observed}
    accepted={"finite":{"active","inflight","completed"},"cron":{"active","exhausted"},
        "event":{"draft","active","claimed","scheduled"}}[kind]
    return {**claim,"state":"settled" if observed in accepted else "blocked","observed":observed}

def artifact_predispatch_failure(name,receipt):
    """Known renderer-owned errors that occur before artifact storage."""
    if name not in {"create_document_artifact","create_document_from_workspace","create_spreadsheet_artifact"}:
        return False
    if getattr(receipt,"status",None)!="error" or getattr(receipt,"name",None)!=name:
        return False
    content=getattr(receipt,"content",None)
    return isinstance(content,str) and content.startswith(("ARTIFACT_INVALID_SPECIFICATION:",
        "ARTIFACT_PDF_UNSUPPORTED_GLYPH:", "ARTIFACT_REPAIR_EXHAUSTED:",
        "Invalid or missing workspace JSON specification; correct the draft before publication",
        "Filename must match the supported format"))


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
    remote_files = REMOTE_FILE_TOOLS if scope and scope.get("computer_only") else frozenset()
    local_computer = COMPUTER_LOCAL | remote_files
    computer_safe=False
    personal_rows=[]
    personal_state=None
    if scope and scope["computer"] and scope.get("computer_persistent"):
        personal_rows=[dict(r) for r in await db.fetch("""SELECT run_id,foreground_request_id,foreground_operation_sha256,
            foreground_return_sha256,foreground_effect_sha256,foreground_readonly,dispatch_started,state,runtime_backend
            FROM dz_computer_allocations WHERE owner_id=$1 AND foreground_request_id=ANY($2::uuid[])""",
            owner,[UUID(x) for x in scope["origins"]])]
        personal_state=personal_process_state(personal_rows,scope.get("computer_backend"))
        # The disk itself persists; only reopen its original signed backend.
        # Unknown processes, including any still executing, are never replayed.
        try:
            from .computer import ScopedComputerTransport
            transport=ScopedComputerTransport.from_environment()
            if not transport.personal_files or transport.backend!=scope.get("computer_backend"):
                personal_state="blocked"
            elif all(r["state"]=="destroyed" and r["runtime_backend"]==transport.backend for r in personal_rows):
                # Only an exact file write has authoritative effect readback.
                # Unknown shell/Python side effects remain blocked.
                for r in personal_rows:
                    if (r["foreground_request_id"]==parent and r["dispatch_started"]
                            and not r["foreground_return_sha256"] and not r["foreground_effect_sha256"]
                            and r["foreground_readonly"] is not True):
                        matches=[args for _,name,args,_ in operations if name=="computer_write_file"
                            and personal_process_identity(name,args)==r["foreground_operation_sha256"]]
                        if len(matches)==1:
                            r["foreground_effect_sha256"]=await reconcile_personal_write(db,owner=owner,
                                parent=parent,row=r,args=matches[0],authorize=authorize,transport=transport)
                personal_state=personal_process_state(personal_rows,transport.backend)
        except (KeyError,ValueError,RuntimeError):
            personal_state="blocked"
        if personal_state!="safe":
            safe=False
            waiting=personal_state=="waiting"
    workflow_state=scope.get("workflow_state") if scope else None
    if workflow_state and workflow_state["state"]=="blocked":
        safe=False
    if scope and scope["computer"] and scope["computer_isolated"] and any(name in local_computer for _,name,_,_ in operations):
        rows=await db.fetch("""SELECT state FROM dz_computer_allocations WHERE owner_id=$1 AND run_id=ANY($2::uuid[])""",owner,[UUID(x) for x in scope["origins"]])
        computer_safe=bool(rows) and all(row["state"]=="destroyed" for row in rows)
        waiting=bool(rows) and not computer_safe
    from .mcp_primitive import MCP_PRIMITIVE_NAMES
    for ordinal,(call_id,name,args,receipt) in enumerate(operations):
        checkpoint_name = name
        if name == "mcp" and isinstance(args.get("operation"), str) and args["operation"] in MCP_PRIMITIVE_NAMES and isinstance(args.get("arguments"), dict):
            name, args = args["operation"], args["arguments"]
        await authorize()
        attempt=EffectAttempt(owner,parent,digest({"root":str(root)}),str(ordinal),name,call_id,args)
        item={"identity":attempt.identity,"tool":name,"disposition":"unknown"}
        outcome=tool_outcome(receipt) if receipt is not None else "unknown"
        from .tool_outcomes import mcp_connection_request
        connection=mcp_connection_request([receipt]) if receipt is not None else None
        if connection is not None and scope and connection==scope.get("settled_connection"):
            item["disposition"]="verified_not_dispatched"
        elif name in (SAFE - remote_files) or name in MCP_READS or (name.startswith("mcp_read_") and outcome=="returned"):
            item["disposition"]="returned" if outcome=="returned" else "safe_local_or_read_retry"
        elif name=="invoke_tool" and outcome=="failed" and await observed_reviewed_read_failure(
                manager,owner=owner,scope=scope,args=args,value=decoded(getattr(receipt,"content",None))):
            # The failure itself is observed. Do not equate a failed read
            # with a successful result or send it through mutation reconciliation.
            item.update(disposition="returned",read_failed=True)
        elif name=="invoke_tool" and outcome=="returned":
            value=decoded(getattr(receipt,"content",None)) or {}
            observed=value.get("receipt")
            if (isinstance(observed,dict) and observed.get("status")=="completed"
                    and observed.get("provider_id")==args.get("provider_id")
                    and observed.get("capability_id")==args.get("tool_name")
                    and isinstance(observed.get("arguments_sha256"),str)
                    and observed.get("arguments_sha256")==digest(args.get("arguments",{}))):
                item["disposition"]="returned"
            elif value.get("action_id") and manager is not None:
                try:
                    action=await exact_external_action(manager,owner=owner,parent=parent,cid=cid,args=args,receipt=value)
                    if action and action["state"]=="completed":
                        item.update(disposition="external_returned",action_id=action["action_id"],provider_state="completed")
                except Exception:
                    pass
        elif (recovery_route(args) if name=="workflow" else name) in WORKFLOW_READS:
            item["disposition"]="returned" if outcome=="returned" else "safe_local_or_read_retry"
        elif (recovery_route(args) if name=="workflow" else name) in WORKFLOW_OPERATIONS and workflow_state:
            expected=WORKFLOW_OPERATIONS[recovery_route(args) if name=="workflow" else name]
            if expected in (workflow_state.get("kind"),"confirmation"):
                if workflow_state["state"]=="settled":
                    item["disposition"]="external_returned"
                    if receipt is None:
                        pending.append({"call_id":call_id,"name":name,"status":"success",
                            "content":{"state":workflow_state["observed"],"target":workflow_state["target"],
                                       "objective_verified":False}})
                elif workflow_state["state"]=="not_dispatched":
                    item["disposition"]="verified_not_dispatched"
                    if receipt is None:
                        pending.append({"call_id":call_id,"name":name,"status":"error",
                            "content":{"status":"interrupted","message":"No scheduler dispatch was recorded; resume within original grant."}})
        elif name in local_computer and personal_state=="safe":
            ident=personal_process_identity(name,args)
            exact=[r for r in personal_rows if r["foreground_request_id"]==parent and ident
                and r["foreground_operation_sha256"]==ident and r["dispatch_started"]]
            returned=[r for r in exact if r["foreground_return_sha256"]]
            verified=[r for r in exact if r.get("foreground_effect_sha256")]
            reads=[r for r in exact if r.get("foreground_readonly") is True]
            # Composite tool receipts must already exist in the graph. A
            # missing direct result can be settled by a unique signed process
            # receipt, but never invent its stdout or replay its side effect.
            if (receipt is not None and any(r["foreground_request_id"]==parent and r["foreground_return_sha256"] for r in personal_rows)) or len(returned)==1:
                item["disposition"]="returned"
                if receipt is None:
                    pending.append({"call_id":call_id,"name":name,"status":"success",
                        "content":{"status":"process_returned","receipt_sha256":returned[0]["foreground_return_sha256"],
                                   "message":"Original personal process returned; inspect live files, do not replay."}})
            elif len(verified)==1:
                item["disposition"]="verified_applied"
                item["sha256"]=verified[0]["foreground_effect_sha256"]
                if receipt is None:
                    pending.append({"call_id":call_id,"name":name,"status":"success",
                        "content":{"status":"verified_applied","sha256":item["sha256"],
                                   "message":"Exact file bytes independently verified; do not replay the write."}})
            elif reads and name in ("computer_read_file","computer_list_files","computer_search_files"):
                item["disposition"]="safe_local_or_read_retry"
        elif name in local_computer and computer_safe:
            item["disposition"]="safe_local_or_read_retry"
        elif name in ("inspect_image","transcribe_audio","computer_review_render","computer_inspect_pdf_visual") and outcome=="returned":
            item["disposition"]="returned"
        elif artifact_predispatch_failure(name,receipt):
            item["disposition"]="verified_not_dispatched"
        elif name=="designate_artifact_delivery" and outcome=="returned":
            try:
                fid=UUID(args["file_id"]); role=args["role"]
                value=decoded(getattr(receipt,"content",None)) or {}
                actual=await db.fetchrow("""SELECT delivery_role,sha256 FROM dz_agent_artifacts
                    WHERE owner_id=$1 AND run_id=$2 AND id=$3 AND direction='generated' AND storage_state='ready'""",owner,parent,fid)
                if role in ("final","intermediate") and actual and value.get("id")==str(fid) and value.get("sha256")==actual["sha256"] and actual["delivery_role"]==role:
                    item["disposition"]="verified_applied"
            except (KeyError,TypeError,ValueError):
                pass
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
            elif outcome!="returned" and item["disposition"]!="verified_applied":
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
                        if observed.get("provider_read") is True and observed["state"] in ("rejected","cancelled","expired"):
                            # An integrity-checked provider read form did not
                            # return a result; never reconcile as a write or
                            # replay an answer to the original provider form.
                            item.update(disposition="returned",read_failed=True)
                        else:
                            item["disposition"]="external_returned" if observed["state"]=="completed" else "external_blocked"
                        if observed["state"] in ("pending","executing"):
                            waiting=True
                        if receipt is None and observed["state"]=="completed":
                            pending.append({"call_id":call_id,"name":name,"status":"success",
                                "content":{**observed,"effect_verified":False}})
                except Exception:
                    pass
        if item["disposition"] not in ("returned","safe_local_or_read_retry","verified_applied","external_returned","verified_not_dispatched"):
            safe=False
        if receipt is None and item["disposition"]=="safe_local_or_read_retry":
            pending.append({"call_id":call_id,"name":name,"status":"error",
                "content":{"status":"interrupted","message":"Prior local or read operation did not settle. Reconstruct or read again only within the current grant."}})
        if checkpoint_name == "mcp":
            for entry in pending:
                if entry["call_id"] == call_id:
                    entry.update(name="mcp", mcp_operation=name)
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
            ,r.response AS response,r.foreground_dispatch_started,r.response->>'termination_reason' AS termination_reason,
            r.response->>'recovery_blocked' AS recovery_blocked
            FROM dz_first_party_chat_requests r
            WHERE r.status='completed' AND NOT r.cancel_requested
            AND r.response->>'status'='incomplete'
            AND r.response->>'termination_reason' IN ('interrupted_execution_recovered','execution_deadline',
                'inference_provider_unavailable','inference_output_limit_reached','inference_invalid_tool_arguments','inference_tool_batch_rejected',
                'artifact_requirements_unmet','research_evidence_missing','execution_requirements_unmet','recovery_requirements_unconfirmed',
                'external_outcome_unconfirmed','external_approval_required','external_connection_required',
                'workflow_outcome_unconfirmed','workflow_not_scheduled','cron_outcome_unconfirmed','event_subscription_unconfirmed','computer_execution_unconfirmed')
            AND r.objective_admission->>'recovery_session_hash' ~ '^[0-9a-f]{64}$'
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
        fields=admission_recovery_fields(admission,parent)
        if not fields:
            return {"state":"blocked"}
        original=fields["incomplete_resume"]
        contract=admission.get("acceptance_contract")
        if contract is not None:
            from .execution_contract import objective_acceptance_contract
            # A stored acceptance contract cannot silently change across recovery.
            if contract!=objective_acceptance_contract(original["message"]):
                await db.execute("""UPDATE dz_first_party_chat_requests SET recovery_operations=$3::jsonb
                    WHERE owner_id=$1 AND request_id=$2""",owner,parent,json.dumps({"state":"blocked","reason":"acceptance_contract_changed"}))
                return {"state":"blocked"}
        root=UUID(original["root_request_id"]); successor=child_id(parent)
        try:
            origins=await lineage(db,owner,cid,parent,root)
            scope=frozen_scope(admission,root,origins)
            original_row=await db.fetchrow("""SELECT created_at FROM dz_first_party_chat_requests
                WHERE owner_id=$1 AND conversation_id=$2 AND request_id=$3""",owner,cid,root)
            scope["admitted_at"]=original_row["created_at"]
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
            current=recoverable_checkpoint_turn(saved.checkpoint.get("channel_values"),parent) if saved is not None else None
            response=decoded(row["response"]) or {}
            if scope.get("durable"):
                scope["workflow_state"]=await workflow_recovery_state(db,owner=owner,cid=cid,root=root,origins=origins)
            manager=getattr(request.app.state,"mcp_connections",None)
            connected=False
            if row["termination_reason"]=="external_connection_required":
                from .tool_outcomes import mcp_connection_request
                control=response.get("mcp_connection_request")
                exact=mcp_connection_request(current["messages"]) if current is not None else None
                if isinstance(control,dict) and exact=={k:v for k,v in control.items() if k!="resume_id"}:
                    connected=await verify_connection_control(manager,owner,exact,scope)
            if (current is None and row["foreground_dispatch_started"] is False and
                    (decoded(row["response"]) or {}).get("pre_dispatch_recovered") is True):
                proof={"state":"safe","reason":"authoritative_never_dispatched","operations":[]}
            elif current is None or checkpoint_recovery_objective(current,parent)!=fields:
                proof={"state":"blocked","reason":"checkpoint_mismatch","operations":[]}
            else:
                proof=await reconcile_operations(db,owner=owner,parent=parent,root=root,cid=cid,current=current,
                    authorize=verify,manager=manager,scope=scope)
            control=response.get("mcp_approval_request")
            exact_approval=bool(isinstance(control,dict) and any(item.get("action_id")==control.get("action_id")
                and item.get("disposition")=="external_returned" for item in proof.get("operations",[])))
            scope["control_reconciled"]=bool(connected or (exact_approval and row["termination_reason"]=="external_approval_required")
                or (row["termination_reason"]=="external_outcome_unconfirmed" and proof["state"]=="safe"
                    and any(item["disposition"]=="external_returned" for item in proof.get("operations",[]))))
            if row["termination_reason"]=="external_connection_required" and not connected:
                proof={**proof,"state":"waiting","reason":"connection_authorization_pending"}
            workflow_reason=row["termination_reason"] in ("workflow_outcome_unconfirmed","workflow_not_scheduled","cron_outcome_unconfirmed","event_subscription_unconfirmed")
            if workflow_reason and scope.get("workflow_state") and scope["workflow_state"]["state"] in ("settled","not_dispatched") and proof["state"]=="safe":
                scope["control_reconciled"]=True
            computer_reason=row["termination_reason"]=="computer_execution_unconfirmed"
            if computer_reason and scope.get("computer_persistent") and proof["state"]=="safe":
                scope["control_reconciled"]=True
            if (row["termination_reason"] not in ("interrupted_execution_recovered","execution_deadline",
                    "inference_provider_unavailable","inference_output_limit_reached","inference_invalid_tool_arguments","inference_tool_batch_rejected",
                    "artifact_requirements_unmet","research_evidence_missing","execution_requirements_unmet","recovery_requirements_unconfirmed") or row["recovery_blocked"]=="true") and not scope["control_reconciled"]:
                proof={**proof,"state":"waiting" if proof["state"]=="waiting" else "blocked","reason":"original_control_unsettled"}
            if scope["computer"] and not scope["computer_isolated"] and not scope.get("computer_persistent"):
                if any(item["tool"] in COMPUTER_LOCAL for item in proof.get("operations",[])):
                    proof={**proof,"state":"blocked","reason":"persistent_computer_effect_unconfirmed"}
            from langchain_core.messages import ToolMessage
            scope["pending_messages"]=[ToolMessage(content=json.dumps(p["content"]),name=p["name"],
                tool_call_id=p["call_id"],status=p["status"],
                additional_kwargs={"mcp_operation":p["mcp_operation"]} if "mcp_operation" in p else {}) for p in proof.pop("pending",[])]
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
                    recovery_claimed_at=now(),response=response || $4::jsonb WHERE owner_id=$1 AND request_id=$2""",
                    owner,parent,json.dumps(proof),json.dumps({"automatic_recovery_status":proof["state"]}))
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
                AND NOT EXISTS(SELECT 1 FROM dz_first_party_chat_requests x WHERE x.owner_id=p.owner_id
                    AND x.conversation_id=p.conversation_id AND (x.request_id=ANY($6::uuid[]) OR x.request_id=$5)
                    AND x.cancel_requested)
                AND NOT EXISTS(SELECT 1 FROM dz_first_party_chat_requests n
                    WHERE n.owner_id=p.owner_id AND n.conversation_id=p.conversation_id AND n.request_id<>$5
                    AND (n.created_at,n.request_id)>(p.created_at,p.request_id)))""",owner,parent,cid,root,successor,origins)
            if allowed is not True:
                raise PermissionError("Recovery objective cancelled or superseded")
    await authorize()
    # Restore the server-pinned capability ceiling; live checks remain mandatory.
    original_payload=chat.ChatInput.model_validate(admission["payload"])
    payload=chat.ChatInput(message=original["message"],conversation_id=cid,request_id=successor,
        resume_incomplete_request_id=parent,attachment_ids=original_payload.attachment_ids,
        mcp_connection_ids=scope["selected"],mcp_connection_mode=original_payload.mcp_connection_mode,
        allow_computer=scope["computer"],allow_media=scope["media"])
    scope.update(session_hash=session,owner=owner,conversation_id=str(cid),successor=str(successor))
    token=active_scope.set(scope)
    try:
        await chat._chat_owned(payload,request,owner,recovery_authority=authorize)
    finally:
        active_scope.reset(token)
    return {"state":"resumed","request_id":str(successor)}
