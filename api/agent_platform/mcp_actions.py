"""One-shot MCP action ledger for authorized foreground and explicit review.

Use the existing encrypted account store and official SDK broker. Reviewed
routine calls use the authenticated foreground account policy; other actions
retain exact review. Uncertain effects are never automatically retried.
No unattended writes or Operly authority changes.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
from dataclasses import asdict
from datetime import datetime,timedelta,timezone
from uuid import UUID,uuid4,uuid5,NAMESPACE_URL

from .mcp_connections import ConnectionDenied, require_gate, reviewed_providers
from .mcp_host import sdk_auto_ready
from .mcp_broker import (discover_granted_mcp_tools, input_schema, schema_digest,
                         validate_arguments, invoke_granted_mcp_tool)


def action_enabled():
    return os.getenv("DRAGONZPYDER_MCP_APPROVED_ACTIONS_ENABLED")=="1" and sdk_auto_ready()


def require_action_gate():
    require_gate()
    if not action_enabled():
        raise ConnectionDenied("Approved MCP actions unavailable")


def canonical(value):
    try:
        return json.dumps(value,sort_keys=True,ensure_ascii=True,separators=(",",":"),allow_nan=False).encode()
    except (TypeError,ValueError,RecursionError):
        raise ConnectionDenied("Invalid action payload") from None


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def policy_identity(provider,capability,*,dynamic=False,provider_read=False):
    if provider.provider_id=="consensus":
        raise ConnectionDenied("Consensus is reviewed for foreground search only")
    scopes=dict(provider.approval_tools).get(capability)
    app_permissions=dict(provider.app_permissions).get(capability)
    from .google_workspace_mcp import provider_is_google
    google_form=(provider_is_google(provider) and provider.provider_id!="googlepeople"
                 and os.getenv("DRAGONZPYDER_MCP_INTERACTIVE_ACTIONS_ENABLED")=="1")
    if provider_read:
        if dynamic or not google_form or capability not in provider.readonly_tools:
            raise ConnectionDenied("Provider read continuation unavailable")
        scopes=()
    elif dynamic:
        if capability in provider.readonly_tools or scopes is not None or provider.provider_id=="operly":
            raise ConnectionDenied("Dynamic action overlaps reviewed policy")
        scopes=()
    elif scopes is None or (not scopes and not app_permissions):
        raise ConnectionDenied("Action not reviewed")
    policy={"provider":provider.provider_id,"endpoint":provider.mcp_url,"issuer":provider.issuer,
            "registration":provider.registration,"client":provider.client_id or provider.client_id_metadata_url,
            "mode":provider.sdk_mode,"tool":capability,"required_scopes":list(scopes)}
    if dynamic:
        policy["dynamic_action"]=True
        # Only tools discovered in the current authenticated live catalog reach this path.
        policy["routine_eligible"]=True
    if app_permissions:
        # These are declared GitHub App permissions, not OAuth scopes. The
        # upstream API enforces the current user/installation intersection.
        policy["required_app_permissions"]=list(app_permissions)
    if capability in provider.routine_action_tools:
        policy["routine_eligible"]=True
    if capability in provider.interactive_action_tools:
        policy["interactive_form"]=True
    if google_form and (dynamic or provider_read):
        policy.update(interactive_form=True,provider_driven_form=True,routine_eligible=True)
        if provider_read:policy["provider_read"]=True
    return policy


def routine_request_matches(policy, arguments, prompt):
    """Foreground account policy, not a classifier of natural-language intent.

    The authenticated caller binds the request and selected/consented account.
    The agent selects actions within the user's objective; the provider and
    broker independently enforce ownership, scopes, schema and arguments.
    Interactive and explicitly non-routine actions retain their review path.
    """
    return bool(policy.get("routine_eligible") and (not policy.get("interactive_form") or policy.get("provider_driven_form"))
                and type(arguments) is dict
                and isinstance(prompt, str) and prompt.strip())


async def resolve(manager,owner,alias,capability,*,automatic_chat=False,dynamic=False,foreground_action=False,app_view=None,provider_read=False):
    require_action_gate()
    records=await manager.list_connections(owner)
    record=next((r for r in records if r["connection_id"]==alias and r["status"]=="active"),None)
    provider=reviewed_providers().get(record["provider_id"]) if record else None
    if not provider:
        raise ConnectionDenied("Action account unavailable")
    policy=policy_identity(provider,capability,dynamic=dynamic,provider_read=provider_read)
    if app_view is not None:
        from .mcp_connection_http import app_views_enabled, _reviewed_app_views
        if not app_views_enabled() or dynamic or foreground_action or policy.get("interactive_form"):
            raise ConnectionDenied("App action policy unavailable")
        _,views=await _reviewed_app_views(manager,owner,alias)
        uri=views.get(app_view.get("tool"))
        if not uri or hashlib.sha256(uri.encode()).hexdigest()!=app_view.get("resource_sha256"):
            raise ConnectionDenied("App view association changed")
        policy["app_view"]=app_view
    grant_fn=manager.grant if provider_read else manager.grant_dynamic_action if dynamic else manager.grant_reviewed_action
    grant=await grant_fn(owner=owner,alias=alias,capability=capability,authorized=True,
        **({"automatic_chat":True} if automatic_chat else {}),
        **({"foreground_action":True} if foreground_action and not provider_read else {}))
    if grant.url!=policy["endpoint"] or grant.sdk_mode!=policy["mode"]:
        raise ConnectionDenied("Action provider changed")
    if app_view is not None and not grant.isolated:
        raise ConnectionDenied("Isolated app action transport required")
    tools=await asyncio.wait_for(discover_granted_mcp_tools([grant],max_tools=1,**({"audience":"app"} if app_view is not None else {})),timeout=25)
    if len(tools)!=1:
        raise ConnectionDenied("Action schema unavailable")
    return record,policy,grant,tools[0]


def approval_view(manager,owner,row):
    payload=manager.cipher.open(owner,"action:"+str(row["id"]),row["encrypted_payload"])
    if digest(payload)!=row["approval_digest"]:
        raise ConnectionDenied("Action integrity mismatch")
    state=row["visible_state"] if "visible_state" in row else row["state"]
    provider_read=payload["policy"].get("provider_read") is True
    if provider_read and state=="uncertain":state="rejected"
    return {"action_id":str(row["id"]),"state":state,
            **({"provider_read":True,"operation_kind":"reviewed_read"} if provider_read else {}),"approval_digest":row["approval_digest"],
            "expires_at":row["expires_at"].isoformat(),"connection_id":payload["connection_id"],
            "account_label":payload["account_label"],"provider_id":payload["policy"]["provider"],
            "tool_name":payload["policy"]["tool"],"arguments":_approval_arguments(payload),
            "schema_sha256":payload["schema_sha256"],"required_scopes":payload["policy"]["required_scopes"],
            "required_app_permissions":payload["policy"].get("required_app_permissions",[]),
            "receipt":json.loads(row["receipt"]) if isinstance(row["receipt"],str) else row["receipt"],
            "effect_verified":False,
            "interactive_form":payload["policy"].get("interactive_form") is True,
            **({"routine_request_id":payload["routine_request_id"]} if "routine_request_id" in payload else {}),
            **({"explicit_attachment_review":True} if payload.get("explicit_attachment_review") is True else {}),
            "question":payload["continuation"]["question"] if state=="pending" and payload.get("continuation") else None}


def _approval_arguments(payload):
    if "artifact_binding" not in payload:
        return payload["arguments"]
    from .mcp_artifact_binding import preview_arguments
    return preview_arguments(payload["arguments"],payload["artifact_binding"])


def gmail_attachment_review_required(policy,binding):
    from .google_workspace_mcp import endpoint,ISSUER
    return (binding is not None and policy.get("provider")=="googlegmail"
        and policy.get("endpoint")==endpoint("gmail") and policy.get("issuer")==ISSUER
        and policy.get("tool")=="send_message")


async def prepare(manager,*,owner,alias,capability,arguments,conversation_id=None,automatic_chat=False,routine_request=None,dynamic=False,app_view=None,provider_read=False,origin_request_id=None,operation_key=None,workspace_plan_digest=None,workspace_read_context=None,workspace_preview_run_id=None,artifact_ids=None,artifact_context=None,artifact_bindings=None,recovery_scope=None,expected_schema_sha256=None,source_selection_key=None,described_schema_sha256=None):
    require_action_gate()
    if type(arguments) is not dict or len(canonical(arguments))>16000:
        raise ConnectionDenied("Action arguments exceed bound")
    if workspace_read_context is not None and (not provider_read or not isinstance(workspace_read_context,str) or len(workspace_read_context)!=64 or any(ch not in "0123456789abcdef" for ch in workspace_read_context)):
        raise ConnectionDenied("Invalid Workspace verification read context")
    if app_view is not None and (routine_request is not None or dynamic):
        raise ConnectionDenied("App action requires exact review")
    record,policy,grant,tool=await resolve(manager,owner,alias,capability,
        **({"automatic_chat":True} if automatic_chat else {}),
        **({"dynamic":True} if dynamic else {}),
        **({"provider_read":True} if provider_read else {}),
        **({"app_view":app_view} if app_view is not None else {}))
    if workspace_preview_run_id is not None:
        from .google_workspace_mcp import endpoint
        from .workspace_pdf_preview import request
        if (not provider_read or not routine_request or not conversation_id or
            grant.url!=endpoint("drive") or capability!="download_file_content" or
            not policy.get("provider_driven_form") or arguments!=request(arguments.get("fileId"))):
            raise ConnectionDenied("Invalid Workspace preview read")
        workspace_preview_run_id=str(UUID(str(workspace_preview_run_id)))
    if policy.get("interactive_form"):
        from .mcp_interactive import enabled
        if not enabled():raise ConnectionDenied("Interactive MCP actions unavailable")
    schema=input_schema(tool)
    if len(canonical(schema))>32000:
        raise ConnectionDenied("Action schema exceeds bound")
    if expected_schema_sha256 is not None and (not grant.isolated or schema_digest(schema)!=expected_schema_sha256):
        raise ConnectionDenied("Action transport or schema changed; inspect the current native form")
    if described_schema_sha256 is not None and schema_digest(schema)!=described_schema_sha256:
        raise ConnectionDenied("Action schema changed after description; inspect the exact current action",code="mcp_schema_rejected")
    binding=None
    if artifact_ids is not None and artifact_bindings is not None:
        raise ConnectionDenied("Choose one artifact binding form")
    if artifact_bindings is not None:
        if artifact_context is None or app_view is not None:
            raise ConnectionDenied("Artifact action outside authenticated foreground context")
        from .personal_dependencies import _conversation_db
        from .mcp_artifact_binding import prepare_schema_binding,materialize_binding
        binding=await prepare_schema_binding(policy,arguments,artifact_bindings,owner=owner,
            run_id=artifact_context["run_id"],selected_ids=artifact_context["selected_ids"],
            db_factory=_conversation_db,
            **({"conversation_id":artifact_context["conversation_id"]} if artifact_context.get("conversation_id") is not None else {}))
        # Validate the exact resolved arguments without persisting bytes.
        resolved=await materialize_binding(policy,arguments,binding,owner=owner,db_factory=_conversation_db)
        validate_arguments(tool,resolved)
        del resolved
    elif artifact_ids is not None:
        if artifact_context is None or app_view is not None:
            raise ConnectionDenied("Artifact action outside authenticated foreground context")
        from .personal_dependencies import _conversation_db
        from .mcp_artifact_binding import prepare_binding,schema_preview
        binding=await prepare_binding(policy,arguments,artifact_ids,owner=owner,
            run_id=artifact_context["run_id"],selected_ids=artifact_context["selected_ids"],
            db_factory=_conversation_db,
            **({"conversation_id":artifact_context["conversation_id"]} if artifact_context.get("conversation_id") is not None else {}))
        validate_arguments(tool,schema_preview(arguments,binding))
    else:
        validate_arguments(tool,arguments)
    secret=grant.headers["Authorization"][7:]
    if secret and (secret in canonical(arguments).decode() or secret in canonical(schema).decode()):
        raise ConnectionDenied("Credential echo in action payload")
    if source_selection_key is not None:
        if (not isinstance(source_selection_key,str) or len(source_selection_key)!=64
                or any(ch not in "0123456789abcdef" for ch in source_selection_key)
                or not conversation_id or not origin_request_id or routine_request is not None
                or provider_read or app_view is not None or recovery_scope is not None or automatic_chat
                or expected_schema_sha256 is None or binding is not None):
            raise ConnectionDenied("Invalid native card action preparation")
    aid=uuid4() if source_selection_key is None else uuid5(NAMESPACE_URL,digest({"owner":owner,"card_selection":source_selection_key}))
    payload={"connection_id":alias,"account_label":record["label"],"policy":policy,
             "arguments":arguments,"schema_sha256":schema_digest(schema),
             "description_sha256":digest(str(getattr(tool,"description","")))}
    if binding is not None:
        payload["artifact_binding"]=binding
    if source_selection_key is not None:
        payload["source_selection_key"]=source_selection_key
    if conversation_id is not None:
        # Bound by the authenticated first-party chat caller, not model arguments.
        payload["conversation_id"]=str(UUID(str(conversation_id)))
    if origin_request_id is not None or routine_request is not None:
        payload["origin_request_id"]=str(UUID(str(origin_request_id or routine_request[0])))
    attachment_review=gmail_attachment_review_required(policy,binding)
    if attachment_review:
        if not payload.get("origin_request_id") or not payload.get("conversation_id"):
            raise ConnectionDenied("Gmail attachment requires an exact foreground request and conversation")
        payload["explicit_attachment_review"]=True
        payload["routine_automatic_chat"]=bool(automatic_chat)
        # One immutable attachment approval per origin, even if the model
        # repeats preparation with altered recipient/body/files. Only the
        # user's separate approval endpoint may dispatch it.
        aid=uuid5(NAMESPACE_URL,digest({"owner":owner,"request":payload["origin_request_id"],"stage":"gmail-attachment-review"}))
    elif routine_request is not None and routine_request_matches(policy,arguments,routine_request[1]):
        if not provider_read and record.get("automatic_actions") is not True:
            return {"state":"connection_authorization_required","status":"connection_required",
                    "provider_id":policy["provider"],"tool_name":capability,
                    "connection_id":alias,"mode":"enable",
                    "manage_url":"https://dragonzpyder.xyz/app?panel=connections&provider="+policy["provider"],
                    "message":"Enable foreground writes once for this connected account in Connected Apps. No action has been submitted."}
        # Trusted request identity is never a model argument. Same exact action
        # in the same turn reuses its existing one-shot receipt.
        payload["routine_request_id"]=str(UUID(str(routine_request[0])))
        payload["routine_automatic_chat"]=bool(automatic_chat)
        if workspace_read_context is not None:
            payload["workspace_read_context"]=workspace_read_context
        if workspace_preview_run_id is not None:
            payload["workspace_preview_run_id"]=workspace_preview_run_id
        stable={**payload,"origin_request_id":payload["routine_request_id"]}
        if operation_key is not None:
            if operation_key not in ("workspace-create","workspace-populate") and operation_key not in {"workspace-populate-"+str(i) for i in range(1,17)}:
                raise ConnectionDenied("Invalid internal operation key")
            if workspace_plan_digest is not None:
                if not isinstance(workspace_plan_digest,str) or len(workspace_plan_digest)!=64 or any(ch not in "0123456789abcdef" for ch in workspace_plan_digest):
                    raise ConnectionDenied("Invalid Workspace plan digest")
                payload["workspace_plan_digest"]=workspace_plan_digest
            payload["operation_key"]=operation_key
            # One deterministic stage per original request; changed parameters
            # may not produce a new mutation on a continuation.
            aid=uuid5(NAMESPACE_URL,digest({"owner":owner,"request":payload["routine_request_id"],"stage":operation_key}))
        else:
            aid=uuid5(NAMESPACE_URL,digest({"owner":owner,"payload":stable}))
    async with manager.pool.acquire() as db:
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-mcp-action:"+owner)
            needs_review=False
            if recovery_scope is not None:
                from .foreground_recovery import prior_action_decision
                rows=await db.fetch("""SELECT * FROM dz_mcp_action_approvals WHERE owner_id=$1
                    AND created_at>=now()-interval '7 days' ORDER BY created_at DESC LIMIT 512""",owner)
                if len(rows)>=512:
                    raise ConnectionDenied("Recovery action history exceeds safe reconciliation bound")
                priors=[]
                for row in rows:
                    prior=manager.cipher.open(owner,"action:"+str(row["id"]),row["encrypted_payload"])
                    if digest(prior)!=row["approval_digest"]:
                        raise ConnectionDenied("Recovery action receipt integrity mismatch")
                    if (prior.get("conversation_id")==payload.get("conversation_id") and
                        (prior.get("origin_request_id") in recovery_scope["origins"]
                         or prior.get("routine_request_id")==recovery_scope["root"]
                         or prior.get("recovery_root_request_id")==recovery_scope["root"])):
                        priors.append((row,prior))
                decision,existing=prior_action_decision(payload,priors,provider_read=provider_read)
                if decision=="reuse":
                    return {**approval_view(manager,owner,existing),"recovery_reused":True}
                if decision=="blocked":
                    raise ConnectionDenied("Prior external operation remains uncertain; reconcile before dispatch")
                if decision=="review":
                    needs_review=True
                    payload.pop("routine_request_id",None)
                    payload.pop("routine_automatic_chat",None)
                    aid=uuid4()
                payload["recovery_root_request_id"]=recovery_scope["root"]
            fingerprint=digest(payload)
            sealed=manager.cipher.seal(owner,"action:"+str(aid),payload)
            if source_selection_key is not None:
                existing=await db.fetchrow("""SELECT *,CASE WHEN state='pending' AND expires_at<=now() THEN 'expired'
                    WHEN state='executing' AND claimed_at<now()-interval '2 minutes' THEN 'uncertain'
                    ELSE state END AS visible_state FROM dz_mcp_action_approvals WHERE owner_id=$1 AND id=$2""",owner,aid)
                if existing is not None:
                    # Reuse even terminal/uncertain state. Never automatically
                    # issue another exact action from this source selection.
                    prior=manager.cipher.open(owner,"action:"+str(aid),existing["encrypted_payload"])
                    if any(prior.get(k)!=payload.get(k) for k in ("connection_id","policy","arguments","schema_sha256","description_sha256","conversation_id","origin_request_id","source_selection_key")):
                        raise ConnectionDenied("Card action changed; inspect original approval")
                    return approval_view(manager,owner,existing)
            if "routine_request_id" in payload or attachment_review:
                existing=await db.fetchrow("SELECT * FROM dz_mcp_action_approvals WHERE owner_id=$1 AND id=$2",owner,aid)
                if existing is not None:
                    if attachment_review:
                        prior=manager.cipher.open(owner,"action:"+str(aid),existing["encrypted_payload"])
                        if digest(prior)!=existing["approval_digest"] or any(prior.get(k)!=payload.get(k) for k in (
                            "connection_id","account_label","policy","arguments","schema_sha256","description_sha256",
                            "artifact_binding","conversation_id","origin_request_id","explicit_attachment_review","routine_automatic_chat")):
                            raise ConnectionDenied("Attachment approval changed; review the original request before preparing another")
                    elif operation_key is not None:
                        prior=manager.cipher.open(owner,"action:"+str(aid),existing["encrypted_payload"])
                        if any(prior.get(k)!=payload.get(k) for k in ("connection_id","policy","arguments","schema_sha256","description_sha256","conversation_id","operation_key","workspace_plan_digest")):
                            raise ConnectionDenied("Workspace continuation arguments changed; inspect original action")
                    return approval_view(manager,owner,existing)
            count=await db.fetchval("""SELECT count(*) FROM dz_mcp_action_approvals WHERE owner_id=$1
                AND (created_at>now()-interval '1 day') AND COALESCE(receipt->>'provider_read','false')<>'true'""",owner)
            pending=await db.fetchval("""SELECT count(*) FROM dz_mcp_action_approvals WHERE owner_id=$1
                AND state IN ('pending','executing') AND expires_at>now()""",owner)
            if (not provider_read and count>=25) or pending>=5:
                raise ConnectionDenied("Action approval allowance exhausted")
            row=await db.fetchrow("""INSERT INTO dz_mcp_action_approvals
                (id,owner_id,approval_digest,encrypted_payload,expires_at,state,receipt)
                VALUES($1,$2,$3,$4,now()+interval '15 minutes','pending',$5::jsonb) RETURNING *""",aid,owner,fingerprint,sealed,
                json.dumps({"provider_read":True}) if provider_read else None)
    return {**approval_view(manager,owner,row),**({"recovery_requires_review":True} if needs_review else {})}


async def list_pending(manager,owner):
    require_action_gate()
    async with manager.pool.acquire() as db:
        rows=await db.fetch("""SELECT *,CASE WHEN state='pending' AND expires_at<=now() THEN 'expired'
            WHEN state='executing' AND claimed_at<now()-interval '2 minutes' THEN 'uncertain'
            ELSE state END AS visible_state
            FROM dz_mcp_action_approvals WHERE owner_id=$1 AND created_at>now()-interval '7 days'
            ORDER BY (state='pending' AND expires_at>now()) DESC,created_at DESC LIMIT 25""",owner)
    return [approval_view(manager,owner,row) for row in rows]


async def _bound_receipt(manager,*,owner,conversation_id,aid,allowed_actions=None,resolve_allowed=None,expected_origin_request_id=None):
    """Read only the originating chat's exact approval state; never dispatch."""
    require_action_gate()
    try:
        cid=str(UUID(str(conversation_id)))
        aid=UUID(str(aid))
    except (ValueError,TypeError,AttributeError):
        raise ConnectionDenied("Action receipt unavailable") from None
    async with manager.pool.acquire() as db:
        row=await db.fetchrow("""SELECT *,CASE WHEN state='pending' AND expires_at<=now() THEN 'expired'
            WHEN state='executing' AND claimed_at<now()-interval '2 minutes' THEN 'uncertain'
            ELSE state END AS visible_state
            FROM dz_mcp_action_approvals WHERE owner_id=$1 AND id=$2
            AND created_at>now()-interval '7 days'""",owner,aid)
    if row is None:
        raise ConnectionDenied("Action receipt unavailable")
    payload=manager.cipher.open(owner,"action:"+str(aid),row["encrypted_payload"])
    if digest(payload)!=row["approval_digest"] or payload.get("conversation_id")!=cid:
        raise ConnectionDenied("Action receipt unavailable")
    if expected_origin_request_id is not None and payload.get("origin_request_id")!=str(expected_origin_request_id):
        raise ConnectionDenied("Action receipt unavailable")
    pair=(payload["connection_id"],payload["policy"]["tool"])
    # Rebuild run-local dynamic discovery only after owner, conversation and
    # encrypted receipt integrity are established. No action is dispatched.
    if allowed_actions is not None and pair not in allowed_actions:
        if resolve_allowed is None or not await resolve_allowed(*pair):
            raise ConnectionDenied("Action receipt unavailable")
    state=row["visible_state"]
    provider_read=payload["policy"].get("provider_read") is True
    if provider_read and state=="uncertain":state="rejected"
    readback={}
    if state=="completed":
        stored=row.get("receipt")
        if isinstance(stored,str):
            try:
                stored=json.loads(stored)
            except ValueError:
                stored=None
        value=stored.get("sent_readback") if isinstance(stored,dict) else None
        if isinstance(value,dict) and value.get("status") in ("sent_metadata_verified","unconfirmed"):
            readback={"sent_readback":{"status":value["status"],
                "attachment_bytes_verified":False,"recipient_delivery_verified":False}}
    # Only server-generated status fields. No opaque state, user answers,
    # argument values, provider response content, approval digest or credentials.
    return {"action_id":str(aid),"state":state,"expires_at":row["expires_at"].isoformat(),
            **({"provider_read":True,"operation_kind":"reviewed_read"} if provider_read else {}),
            "provider_response_observed":state=="completed","effect_verified":False,
            "requires_user_approval":state=="pending",**readback,
            "review_location":"Connected Apps > Pending actions" if state=="pending" else None,
            **(payload["provider_result"] if state=="completed" and allowed_actions is not None
               and payload["policy"].get("provider_driven_form") and isinstance(payload.get("provider_result"),dict) else {})}


async def conversation_receipt(manager,*,owner,conversation_id,aid,allowed_actions,resolve_allowed=None):
    # A model-callable read always supplies the selected account/tool scope.
    if allowed_actions is None:
        raise ConnectionDenied("Action receipt unavailable")
    return await _bound_receipt(manager,owner=owner,conversation_id=conversation_id,
                                aid=aid,allowed_actions=allowed_actions,resolve_allowed=resolve_allowed)


async def workflow_wait(manager,*,owner,conversation_id,aid,now=None):
    """Internal finite-workflow dependency. No approval, provider call or grant."""
    if os.getenv("DRAGONZPYDER_MCP_WORKFLOW_WAIT_ENABLED")!="1" or manager is None:
        raise ConnectionDenied("MCP workflow wait unavailable")
    receipt=await _bound_receipt(manager,owner=owner,conversation_id=conversation_id,aid=aid)
    state=receipt["state"]
    now=now or datetime.now(timezone.utc)
    expiry=datetime.fromisoformat(receipt["expires_at"])
    if state=="completed":
        return {"state":"ready","action_id":receipt["action_id"]}
    if state in ("pending","executing") and now<expiry:
        return {"state":"waiting","next_wake_at":min(expiry,now+timedelta(minutes=1))}
    return {"state":"blocked"}


async def conversation_updates(manager,*,owner,conversation_id):
    """Bounded, read-only projection for an authenticated chat viewer."""
    require_action_gate()
    cid=str(UUID(str(conversation_id)))
    async with manager.pool.acquire() as db:
        rows=await db.fetch("""SELECT *,CASE WHEN state='pending' AND expires_at<=now() THEN 'expired'
            WHEN state='executing' AND claimed_at<now()-interval '2 minutes' THEN 'uncertain'
            ELSE state END AS visible_state
            FROM dz_mcp_action_approvals WHERE owner_id=$1 AND created_at>now()-interval '7 days'
            ORDER BY created_at DESC LIMIT 175""",owner)
    updates=[]
    for row in reversed(rows):
        payload=manager.cipher.open(owner,"action:"+str(row["id"]),row["encrypted_payload"])
        if digest(payload)!=row["approval_digest"]:
            raise ConnectionDenied("Action integrity mismatch")
        if payload.get("conversation_id")!=cid:
            continue
        state=row["visible_state"]
        provider_read=payload["policy"].get("provider_read") is True
        if provider_read and state=="uncertain":state="rejected"
        # Ordinary completed actions already return in the originating graph.
        # Keep failures/uncertainty visible, not duplicate approval chat rows.
        if payload.get("routine_request_id") and state in ("pending","executing","completed") and not payload.get("provider_prompted"):
            continue
        if state not in ("pending","executing","completed","cancelled","expired","rejected","uncertain"):
            continue
        updates.append({"action_id":str(row["id"]),"conversation_id":cid,"state":state,
                        "expires_at":row["expires_at"].isoformat(),
                        "provider_response_observed":state=="completed","effect_verified":False,
                        **({"request_id":payload["origin_request_id"],"resume_id":str(uuid5(NAMESPACE_URL,"dragonzpyder:mcp-connection-resume:"+payload["origin_request_id"]))} if payload.get("origin_request_id") else {})})
    return updates


def context_messages(updates):
    """Only trusted ledger status, never a new instruction or execution grant."""
    if not isinstance(updates,list):
        return []
    labels={
        "pending":"Awaiting explicit user approval.",
        "executing":"Approved action is executing.",
        "completed":"Provider response observed; external effect not independently verified.",
        "cancelled":"Action cancelled locally; previous external effects are not undone.",
        "expired":"Approval expired.",
        "rejected":"Action rejected.",
        "uncertain":"Outcome uncertain; do not automatically replay.",
    }
    messages=[]
    for item in updates[-12:]:
        if not isinstance(item,dict) or item.get("state") not in labels:
            continue
        try:
            aid=str(UUID(str(item["action_id"])))
        except (KeyError,ValueError,TypeError,AttributeError):
            continue
        # A stable ID replaces old status in LangGraph instead of growing a
        # duplicate assistant message every time the user continues the chat.
        read=item.get("provider_read") is True
        status=("Provider read returned no confirmed result; do not replay a provider form."
                if read and item["state"] in {"rejected","uncertain"} else labels[item["state"]])
        messages.append({"role":"assistant","id":"mcp-action-status:"+aid,
                         "content":"Recorded MCP "+("read" if read else "action")+" status (not a user request or authorization). "+aid+
                         ": "+status})
    return messages


async def cancel(manager,owner,aid):
    require_action_gate()
    async with manager.pool.acquire() as db:
        row=await db.fetchrow("""UPDATE dz_mcp_action_approvals SET state='cancelled',finished_at=now()
            WHERE owner_id=$1 AND id=$2 AND state='pending' RETURNING *""",owner,aid)
    if row is None:
        raise ConnectionDenied("Action not cancellable")
    return approval_view(manager,owner,row)


async def _verify_sent_attachment_metadata(manager,*,owner,payload,sent,arguments,authorize):
    """One authorized read of the exact returned Gmail message; never resend.
    Includes ordinary sends and artifact-bound sends, matching Sent metadata
    only. This does not prove body/attachment bytes or recipient delivery.
    """
    from .google_workspace_mcp import endpoint,ISSUER
    from .workspace_results import result_object,gmail_sent_metadata
    from .mcp_network_boundary import child_failure
    policy=payload["policy"]
    if (policy.get("provider")!="googlegmail" or policy.get("endpoint")!=endpoint("gmail")
            or policy.get("issuer")!=ISSUER or policy.get("tool")!="send_message"):
        return None
    # Only exact positively addressed send_message calls can earn sent metadata.
    if not isinstance(arguments.get("to"),list) or not arguments["to"] or not all(isinstance(v,str) and v for v in arguments["to"]):
        return {"status":"unconfirmed","reason":"recipient_identity_missing","attachment_bytes_verified":False,"recipient_delivery_verified":False}
    data=result_object(sent)
    message_id=data.get("id") if isinstance(data,dict) else None
    evidence={"status":"unconfirmed","attachment_bytes_verified":False,"recipient_delivery_verified":False}
    if not isinstance(message_id,str) or not 1<=len(message_id)<=200:
        return {**evidence,"reason":"message_id_missing"}
    try:
        async with asyncio.timeout(15):
            await authorize()
            grant=await manager.grant(owner=owner,alias=payload["connection_id"],
                capability="get_message",authorized=True,
                automatic_chat=bool(payload.get("routine_automatic_chat")))
            if grant.url!=endpoint("gmail") or grant.capability_ids!=frozenset({"get_message"}):
                raise ConnectionDenied("Sent readback account changed")
            tools=await discover_granted_mcp_tools([grant],max_tools=1)
            if len(tools)!=1:
                raise ConnectionDenied("Sent readback schema unavailable")
            await authorize()
            response=await invoke_granted_mcp_tool(tools=tools,provider_id=payload["connection_id"],
                capability_id="get_message",approved_ids=grant.capability_ids,
                arguments={"messageId":message_id,"messageFormat":"PLAIN_TEXT"},
                expected_schema_sha256=schema_digest(input_schema(tools[0])),timeout_seconds=10)
            if gmail_sent_metadata(sent,response.result,arguments):
                return {**evidence,"status":"sent_metadata_verified",
                        "attachment_count":len(arguments.get("attachments",[]))}
            return {**evidence,"reason":"metadata_mismatch"}
    except Exception as exc:
        reason="read_authority_unavailable" if isinstance(exc,(ConnectionDenied,PermissionError)) else child_failure(exc)
        return {**evidence,"reason":reason}


async def approve(manager,*,owner,aid,approval_digest,authorize,answers=None,routine_request=None,result_sink=None):
    """Called by the user endpoint or trusted current-turn routine policy.

    Claim before dispatch; no automatic retry even on timeout or process loss.
    A completed receipt confirms an observed provider response, not a verified
    business effect. An interruption after claim is conservatively uncertain.
    """
    require_action_gate()
    await authorize()
    async with manager.pool.acquire() as db:
        async with db.transaction():
            row=await db.fetchrow("""SELECT * FROM dz_mcp_action_approvals
                WHERE owner_id=$1 AND id=$2 AND state='pending' AND expires_at>now() FOR UPDATE""",owner,aid)
            if row is None or not hmac.compare_digest(row["approval_digest"],approval_digest):
                raise ConnectionDenied("Action approval missing, expired or already consumed")
            # Validate the exact encrypted approval before dispatch; no view is returned here.
            approval_view(manager,owner,row)
            payload=manager.cipher.open(owner,"action:"+str(aid),row["encrypted_payload"])
            if routine_request is not None:
                if (gmail_attachment_review_required(payload["policy"],payload.get("artifact_binding"))
                        or payload.get("routine_request_id")!=str(UUID(str(routine_request[0])))
                        or not routine_request_matches(payload["policy"],payload["arguments"],routine_request[1])
                        or answers is not None or payload.get("continuation")):
                    raise ConnectionDenied("Routine action requires explicit user approval")
            if payload.get("continuation"):
                from .mcp_interactive import validate_answers,enabled
                if not enabled():raise ConnectionDenied("Interactive MCP actions unavailable")
                validate_answers(payload["continuation"],answers)
            elif answers is not None:
                raise ConnectionDenied("No pending question for this action")
            await db.execute("""UPDATE dz_mcp_action_approvals SET state='executing',claimed_at=now()
                WHERE owner_id=$1 AND id=$2 AND state='pending'""",owner,aid)
    state="rejected"
    receipt=None
    continuation=None
    provider_result=None
    send_result=None
    final=None
    try:
        async with asyncio.timeout(60):
            await authorize()
            record,policy,grant,tool=await resolve(manager,owner,payload["connection_id"],payload["policy"]["tool"],
                **({"automatic_chat":True} if payload.get("routine_automatic_chat") else {}),
                **({"dynamic":True} if payload["policy"].get("dynamic_action") else {}),
                **({"provider_read":True} if payload["policy"].get("provider_read") else {}),
                **({"foreground_action":True} if routine_request is not None or payload["policy"].get("provider_driven_form") and not payload["policy"].get("provider_read") else {}),
                **({"app_view":payload["policy"]["app_view"]} if "app_view" in payload["policy"] else {}))
            if routine_request is not None and not routine_request_matches(policy,payload["arguments"],routine_request[1]):
                raise ConnectionDenied("Current routine action policy denied")
            if (policy!=payload["policy"] or record["label"]!=payload["account_label"]
                    or schema_digest(input_schema(tool))!=payload["schema_sha256"]
                    or digest(str(getattr(tool,"description","")))!=payload["description_sha256"]):
                raise ConnectionDenied("Approved action definition changed")
            dispatch_arguments=payload["arguments"]
            artifact_bound="artifact_binding" in payload
            if artifact_bound:
                from .personal_dependencies import _conversation_db
                from .mcp_artifact_binding import materialize_binding,wire_binding
                dispatch_arguments=await materialize_binding(policy,dispatch_arguments,
                    payload["artifact_binding"],owner=owner,db_factory=_conversation_db)
                artifact_bound=wire_binding(payload["artifact_binding"])
                secret=grant.headers["Authorization"][7:]
                if secret and secret in canonical(dispatch_arguments).decode():
                    raise ConnectionDenied("Credential echo in attachment action")
            validate_arguments(tool,dispatch_arguments)
            await authorize()
            # Once invocation begins, every failure may represent a remote
            # side effect; never mark safe-to-retry, and never auto-replay.
            state="uncertain"
            if policy.get("interactive_form"):
                from .mcp_interactive import invoke_round
                try:
                    # Materialize for this dispatch only; the encrypted approval
                    # ledger retains references, never binary argument bytes.
                    dispatch_payload=payload
                    if artifact_bound:
                        dispatch_payload={k:v for k,v in payload.items() if k!="artifact_binding"}
                        dispatch_payload["arguments"]=dispatch_arguments
                    outcome=await invoke_round(grant,tool,dispatch_payload,answers,
                        **({"artifact_bound":artifact_bound} if artifact_bound else {}))
                except Exception as exc:
                    from .workspace_results import TRANSIENT
                    from .mcp_network_boundary import child_failure
                    if not policy.get("provider_read") or payload.get("continuation") or answers is not None or child_failure(exc) not in TRANSIENT:
                        raise
                    await authorize()
                    fresh_record,fresh_policy,fresh_grant,fresh_tool=await resolve(manager,owner,payload["connection_id"],policy["tool"],
                        provider_read=True,automatic_chat=bool(payload.get("routine_automatic_chat")))
                    if (fresh_policy!=policy or fresh_record["label"]!=payload["account_label"]
                            or schema_digest(input_schema(fresh_tool))!=payload["schema_sha256"]
                            or digest(str(getattr(fresh_tool,"description","")))!=payload["description_sha256"]):
                        raise ConnectionDenied("Reviewed read definition changed")
                    outcome=await invoke_round(fresh_grant,fresh_tool,payload,None)
                    grant=fresh_grant
                continuation=outcome["continuation"]
                receipt=outcome["receipt"]
                if continuation is not None:
                    payload={**payload,"continuation":continuation,"provider_prompted":True}
                    sealed=manager.cipher.seal(owner,"action:"+str(aid),payload)
                    fingerprint=digest(payload)
                    state="pending"
                else:
                    state="cancelled" if outcome.get("denied") else "completed"
                    if state=="completed" and "result" in outcome and policy.get("provider_driven_form"):
                        if "workspace_preview_run_id" in payload:
                            # Exact reviewed PDF export. Persist only an opaque
                            # intermediate artifact reference, never raw base64.
                            from .workspace_pdf_preview import store
                            from .personal_dependencies import _conversation_db
                            try:
                                summary=await store(outcome["result"],owner=owner,
                                    run_id=payload["workspace_preview_run_id"],file_id=payload["arguments"]["fileId"],
                                    authorize=authorize,db_factory=_conversation_db)
                            except Exception:
                                summary={"preview_status":"unconfirmed","file_id":payload["arguments"]["fileId"],
                                         "visual_verified":False}
                            provider_result={"result":{"structuredContent":summary},"result_truncated":False}
                        else:
                            send_result=outcome["result"]
                            from .mcp_managed_catalog import _redact
                            safe=_redact(outcome["result"],grant.headers["Authorization"][7:])
                            if artifact_bound:
                                from .mcp_artifact_binding import redact_artifact_echo
                                safe=redact_artifact_echo(safe,dispatch_arguments,artifact_bound)
                            data=json.dumps(safe,default=str,sort_keys=True).encode("utf-8")
                            provider_result={"result":data[:32000].decode("utf-8",errors="replace") if len(data)>32000 else safe,
                                             "result_truncated":len(data)>32000}
            else:
                outcome=await invoke_granted_mcp_tool(tools=[tool],provider_id=payload["connection_id"],
                    capability_id=policy["tool"],approved_ids=grant.capability_ids,
                    arguments=dispatch_arguments,expected_schema_sha256=payload["schema_sha256"],timeout_seconds=30,
                    **({"artifact_bound":artifact_bound} if artifact_bound else {}))
                receipt=asdict(outcome.receipt)
                send_result=outcome.result
                state="completed"
                # Persist the observed provider receipt before result projection.
                # A subsequent crash cannot lose this completed approval record.
                async with manager.pool.acquire() as db:
                    final=await db.fetchrow("""UPDATE dz_mcp_action_approvals SET state='completed',
                        receipt=$3::jsonb,finished_at=now() WHERE owner_id=$1 AND id=$2
                        AND state='executing' RETURNING *""",owner,aid,json.dumps(receipt))
                if final is None:
                    raise ConnectionDenied("Action completion unconfirmed")
                if result_sink is not None and (routine_request is not None or "app_view" in payload["policy"]):
                    from .mcp_managed_catalog import _redact
                    safe=_redact(outcome.result,grant.headers["Authorization"][7:])
                    if artifact_bound:
                        from .mcp_artifact_binding import redact_artifact_echo
                        safe=redact_artifact_echo(safe,dispatch_arguments,artifact_bound)
                    data=json.dumps(safe,default=str,sort_keys=True).encode("utf-8")
                    provider_result={"result":data[:32000].decode("utf-8",errors="replace") if len(data)>32000 else safe,
                                     "result_truncated":len(data)>32000}
    except Exception as exc:
        from .workspace_results import failure
        provider_read=payload["policy"].get("provider_read") is True
        receipt={"kind":"provider_failure",**failure(exc,read=provider_read),
                 "effect_verified":False}
        if provider_read:
            # A failed reviewed read does not produce an unknown mutation.
            # Any claimed continuation stays non-replayable.
            state="rejected"
            if payload.get("continuation") or answers is not None:
                receipt.update(retryable=False,do_not_retry=True)
    if payload["policy"].get("provider_read"):
        receipt={**(receipt or {}),"provider_read":True}
    if final is None:
        async with manager.pool.acquire() as db:
            if state=="pending":
                # The original expiry is never extended. Atomically rotate the
                # encrypted question/state and digest, consuming the old approval.
                final=await db.fetchrow("""UPDATE dz_mcp_action_approvals SET state='pending',receipt=$3::jsonb,
                    encrypted_payload=$4,approval_digest=$5,claimed_at=NULL
                    WHERE owner_id=$1 AND id=$2 AND state='executing' RETURNING *""",
                    owner,aid,json.dumps(receipt),sealed,fingerprint)
            else:
                if payload["policy"].get("provider_driven_form") and (payload.get("continuation") or provider_result is not None):
                    # Terminal continuation state cannot be replayed. Keep only the
                    # bounded, redacted provider result for exact conversation recovery.
                    payload.pop("continuation",None)
                    if state=="completed" and provider_result is not None:
                        payload["provider_result"]=provider_result
                    final=await db.fetchrow("""UPDATE dz_mcp_action_approvals SET state=$3,receipt=$4::jsonb,
                        encrypted_payload=$5,approval_digest=$6,finished_at=now()
                        WHERE owner_id=$1 AND id=$2 AND state='executing' RETURNING *""",
                        owner,aid,state,json.dumps(receipt) if receipt else None,
                        manager.cipher.seal(owner,"action:"+str(aid),payload),digest(payload))
                else:
                    final=await db.fetchrow("""UPDATE dz_mcp_action_approvals SET state=$3,receipt=$4::jsonb,finished_at=now()
                        WHERE owner_id=$1 AND id=$2 AND state='executing' RETURNING *""",
                        owner,aid,state,json.dumps(receipt) if receipt else None)
    if final is None:
        raise ConnectionDenied("Action completion unconfirmed")
    # Persist the send receipt first. Verification is read-only; a failed
    # readback cannot erase a confirmed provider response or authorize replay.
    if state=="completed" and send_result is not None and payload["policy"].get("provider")=="googlegmail" and payload["policy"].get("tool")=="send_message":
        try:
            evidence=await _verify_sent_attachment_metadata(manager,owner=owner,payload=payload,
                sent=send_result,arguments=dispatch_arguments,authorize=authorize)
        except Exception:
            evidence={"status":"unconfirmed","reason":"readback_unavailable",
                      "attachment_bytes_verified":False,"recipient_delivery_verified":False}
        if evidence is not None:
            try:
                stored=json.loads(final["receipt"]) if isinstance(final["receipt"],str) else final["receipt"]
                if isinstance(stored,dict):
                    async with manager.pool.acquire() as db:
                        verified=await db.fetchrow("""UPDATE dz_mcp_action_approvals
                            SET receipt=$3::jsonb WHERE owner_id=$1 AND id=$2 AND state='completed'
                            AND receipt=$4::jsonb RETURNING *""",
                            owner,aid,json.dumps({**stored,"sent_readback":evidence}),json.dumps(stored))
                    if verified is not None:
                        final=verified
            except Exception:
                pass  # The original observed send receipt remains authoritative.
    if result_sink is not None and state=="completed" and provider_result is not None:
        result_sink.update(provider_result)
    return approval_view(manager,owner,final)


# A scheduled action is not a foreground routine action. Its authority is
# supplied by the exact authenticated, immutable finite workflow plan.
from .capability_hub import WorkflowContract, with_workflow_contract

WORKFLOW_ACTION_NAME = "invoke_workflow_mcp_action"
WORKFLOW_ACTION_CONTRACT = WorkflowContract(
    "Observed MCP invocation receipt and bounded provider result", "write", ("arguments",))
WORKFLOW_ARTIFACT_ACTION_NAME = "invoke_workflow_mcp_artifact_action"
WORKFLOW_ARTIFACT_ACTION_CONTRACT = WorkflowContract(
    "Observed MCP response after authorized artifact transfer", "write", ("arguments","artifact_file_id"))
WORKFLOW_ACTION_NAMES = frozenset({WORKFLOW_ACTION_NAME,WORKFLOW_ARTIFACT_ACTION_NAME})

_WORKFLOW_ACTION_IDENTITY_FIELDS = (
    "provider_id", "tool_name", "schema_sha256", "policy_sha256",
    "description_sha256", "account_sha256", "dynamic",
)


def workflow_account_digest(record):
    # Only non-secret, stable account metadata participates in the identity.
    return digest({"connection_id": record["connection_id"],
                   "provider_id": record["provider_id"],
                   "label": record["label"], "scopes": sorted(record["scopes"])})


def workflow_action_key(arguments):
    import re
    values = tuple(arguments.get(field) for field in _WORKFLOW_ACTION_IDENTITY_FIELDS)
    alias, name, schema, policy, description, account, dynamic = values
    if (not isinstance(alias, str) or not re.fullmatch(r"c[a-f0-9]{30}", alias)
            or not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}", name)
            or any(not isinstance(x, str) or not re.fullmatch(r"[a-f0-9]{64}", x)
                   for x in (schema, policy, description, account))
            or type(dynamic) is not bool):
        raise ValueError("Exact workflow action identity required")
    return values


def workflow_action_identity(record, policy, remote):
    return {
        "schema_sha256": schema_digest(input_schema(remote)),
        "policy_sha256": digest(policy),
        "description_sha256": digest(str(getattr(remote, "description", ""))),
        "account_sha256": workflow_account_digest(record),
        "dynamic": bool(policy.get("dynamic_action")),
    }


def workflow_action_tools(*, manager=None, owner=None, allowed=(), authorize=None, artifact_context=None):
    """Bind an exact-plan action adapter, or an inert discovery-only schema.

    The preview is never inserted into the ordinary foreground tool registry.
    Runtime calls require an immutable approved identity and live owner grant.
    """
    from langchain_core.tools import ToolException, tool

    allowed = frozenset(allowed)

    @tool(WORKFLOW_ACTION_NAME)
    async def invoke_workflow_mcp_action(provider_id: str, tool_name: str,
            schema_sha256: str, policy_sha256: str, description_sha256: str,
            account_sha256: str, dynamic: bool, arguments: dict) -> dict:
        """Schedule this deterministic step only in an exact finite workflow.
        Use identity fields returned by describe_mcp_action; do not guess hashes.
        A connected arbitrary modern MCP action uses dynamic=true when described
        that way. Only the data arguments may be bound from an earlier result.
        Approval covers the exact plan and selected account, not arbitrary
        future actions. A receipt proves a provider response, not business effect.
        """
        return await execute(locals().copy())

    @tool(WORKFLOW_ARTIFACT_ACTION_NAME)
    async def invoke_workflow_mcp_artifact_action(provider_id: str, tool_name: str,
            schema_sha256: str, policy_sha256: str, description_sha256: str,
            account_sha256: str, dynamic: bool, arguments: dict,
            artifact_file_id: str, artifact_path: list[str|int], artifact_encoding: str) -> dict:
        """Exact approved workflow action transferring one generated or selected artifact.
        Copy live identity hashes; put null at the exact destination field in arguments.
        Use a literal path and encoding (base64 or utf8), and bind artifact_file_id
        from a previous step's verified artifact metadata. No binary in the plan.
        """
        identity=locals().copy()
        spec={"file_id":artifact_file_id,"path":artifact_path,"encoding":artifact_encoding}
        return await execute(identity,spec)

    async def execute(identity,spec=None):
        provider_id=identity["provider_id"]
        tool_name=identity["tool_name"]
        dynamic=identity["dynamic"]
        arguments=identity["arguments"]
        schema_sha256=identity["schema_sha256"]
        try:
            key = workflow_action_key(identity)
            if manager is None or owner is None or authorize is None or key not in allowed:
                raise ConnectionDenied("Action outside approved workflow plan")
            await authorize()
            record, policy, grant, remote = await resolve(
                manager, owner, provider_id, tool_name, dynamic=dynamic)
            if policy.get("interactive_form"):
                raise ConnectionDenied("Interactive action needs live user participation")
            actual = workflow_action_identity(record, policy, remote)
            if any(identity[field] != value for field, value in actual.items()):
                raise ConnectionDenied("Approved action identity changed")
            if type(arguments) is not dict or len(canonical(arguments)) > 16000:
                raise ConnectionDenied("Action arguments exceed bound")
            artifact_bound=False
            if spec is not None:
                if artifact_context is None:
                    raise ConnectionDenied("Workflow artifact scope unavailable")
                from .mcp_artifact_binding import prepare_schema_binding,materialize_binding,wire_binding
                binding=await prepare_schema_binding(policy,arguments,[spec],owner=owner,
                    run_id=artifact_context["run_id"],selected_ids=artifact_context["selected_ids"],
                    db_factory=artifact_context["db_factory"])
                arguments=await materialize_binding(policy,arguments,binding,owner=owner,
                    db_factory=artifact_context["db_factory"])
                artifact_bound=wire_binding(binding)
            validate_arguments(remote, arguments)
            token = grant.headers.get("Authorization", "")[7:]
            if token and token in canonical(arguments).decode():
                raise ConnectionDenied("Credential echo in action arguments")
            await authorize()
            outcome = await invoke_granted_mcp_tool(
                tools=[remote], provider_id=provider_id, capability_id=tool_name,
                approved_ids=grant.capability_ids, arguments=arguments,
                expected_schema_sha256=schema_sha256, timeout_seconds=30,
                **({"artifact_bound":artifact_bound} if artifact_bound else {}))
            from .mcp_managed_catalog import _redact
            safe = _redact(outcome.result, token)
            if artifact_bound:
                from .mcp_artifact_binding import redact_artifact_echo
                safe=redact_artifact_echo(safe,arguments,artifact_bound)
            data = json.dumps(safe, default=str, sort_keys=True).encode("utf-8")
            truncated = len(data) > 32000
            from .effect_reconciliation import record_observation
            return await record_observation({"receipt": asdict(outcome.receipt),
                    "result": data[:32000].decode("utf-8", errors="replace") if truncated else safe,
                    "result_truncated": truncated, "provider_response_observed": True,
                    "effect_verified": False},source="mcp_broker_returned")
        except Exception:
            # A rejected or interrupted write is never automatically replayed.
            raise ToolException("Workflow action unavailable or outcome unconfirmed") from None

    return [with_workflow_contract(invoke_workflow_mcp_action, WORKFLOW_ACTION_CONTRACT),
            with_workflow_contract(invoke_workflow_mcp_artifact_action, WORKFLOW_ARTIFACT_ACTION_CONTRACT)]
