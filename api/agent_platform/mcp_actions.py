"""One-shot, user-approved MCP actions. No model-callable execution endpoint.

Use the existing encrypted account store and official SDK broker. A browser
approval authorizes exactly one immutable action; uncertain effects are never
retried automatically. No unattended writes or Operly authority changes.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import re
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


def policy_identity(provider,capability,*,dynamic=False):
    scopes=dict(provider.approval_tools).get(capability)
    app_permissions=dict(provider.app_permissions).get(capability)
    if dynamic:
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
    if app_permissions:
        # These are declared GitHub App permissions, not OAuth scopes. The
        # upstream API enforces the current user/installation intersection.
        policy["required_app_permissions"]=list(app_permissions)
    if capability in provider.routine_action_tools:
        policy["routine_eligible"]=True
    if capability in provider.interactive_action_tools:
        policy["interactive_form"]=True
    return policy


def routine_request_matches(policy, arguments, prompt):
    """Conservative independent foreground intent/target check.

    Provider metadata declares eligibility; only supported argument contracts
    can execute directly. Unknown or bulk operations use the existing approval.
    Never derive the objective from model/tool output.
    """
    if not policy.get("routine_eligible") or policy.get("interactive_form") or type(arguments) is not dict:
        return False
    if not isinstance(prompt,str) or not 1<=len(prompt)<=16000:
        return False
    if policy.get("provider") != "github":
        return False  # Additional providers require reviewed argument contracts.
    tool=policy.get("tool")
    owner,repo=arguments.get("owner"),arguments.get("repo")
    if not all(isinstance(x,str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}",x) for x in (owner,repo)):
        return False
    # Require the exact repository in the actual user turn. No inferred target.
    if not re.search(r"(?<![\w./-])"+re.escape(owner+"/"+repo)+r"(?![\w.-])",prompt,re.I):
        return False
    # Leading explicit request, not a question about a hypothetical or quoted instruction.
    request=re.sub(r"^\s*(?:please\s+|(?:can|could|would) you\s+|i (?:want|need) you to\s+)*","",prompt,flags=re.I)
    if re.search(r"\b(?:do not|don't|never|without changing|hypothetically|pretend|dry run)\b",request,re.I):
        return False
    if tool=="create_or_update_file":
        path=arguments.get("path")
        if not isinstance(path,str) or len(path)>300 or not path or "\\" in path:
            return False
        parts=path.split("/")
        if any(not p or p.startswith(".") for p in parts):
            return False
        if any(re.search(r"(?:secret|credential|password|token|private.?key)",p,re.I) for p in parts):
            return False
        if re.search(r"(?:^|/)(?:Dockerfile|Makefile|AGENTS\.md|CODEOWNERS|package-lock\.json|requirements\.txt)(?:$|/)",path,re.I):
            return False
        branch=arguments.get("branch")
        if branch is not None and (not isinstance(branch,str) or
                (branch!="main" and not re.search(r"(?<![\w./-])"+re.escape(branch)+r"(?![\w./-])",prompt))):
            return False
        creating=bool(re.match(r"^(?:create|add)\b",request,re.I))
        updating=bool(re.match(r"^(?:update|edit|modify)\b",request,re.I))
        if (creating and arguments.get("sha")) or (updating and not arguments.get("sha")):
            return False
        return bool(re.match(r"^(?:create|add|write|update|edit|modify)\b",request,re.I)
                    and re.search(r"(?<![\w./-])"+re.escape(path)+r"(?![\w./-])",prompt)
                    and isinstance(arguments.get("content"),str))
    if tool=="create_branch":
        branch=arguments.get("branch")
        return bool(re.match(r"^(?:create|add|make)\b",request,re.I)
                    and re.search(r"\bbranch\b",request,re.I)
                    and isinstance(branch,str) and len(branch)<=200
                    and re.search(r"(?<![\w./-])"+re.escape(branch)+r"(?![\w./-])",prompt))
    if tool=="create_pull_request":
        return bool(re.match(r"^(?:create|open|submit)\b",request,re.I)
                    and re.search(r"\b(?:pull request|PR)\b",request,re.I)
                    and all(isinstance(arguments.get(k),str) and arguments[k] and
                            re.search(r"(?<![\w./-])"+re.escape(arguments[k])+r"(?![\w./-])",prompt)
                            for k in ("head","base")))
    if tool=="issue_write":
        return bool(arguments.get("method")=="create"
                    and re.match(r"^(?:create|open|file|add)\b",request,re.I)
                    and re.search(r"\bissue\b",request,re.I)
                    and isinstance(arguments.get("title"),str) and arguments["title"]
                    and arguments["title"] in prompt)
    return False


async def resolve(manager,owner,alias,capability,*,automatic_chat=False,dynamic=False):
    require_action_gate()
    records=await manager.list_connections(owner)
    record=next((r for r in records if r["connection_id"]==alias and r["status"]=="active"),None)
    provider=reviewed_providers().get(record["provider_id"]) if record else None
    if not provider:
        raise ConnectionDenied("Action account unavailable")
    policy=policy_identity(provider,capability,dynamic=dynamic)
    grant_fn=manager.grant_dynamic_action if dynamic else manager.grant_reviewed_action
    grant=await grant_fn(owner=owner,alias=alias,capability=capability,authorized=True,
        **({"automatic_chat":True} if automatic_chat else {}))
    if grant.url!=policy["endpoint"] or grant.sdk_mode!=policy["mode"]:
        raise ConnectionDenied("Action provider changed")
    tools=await asyncio.wait_for(discover_granted_mcp_tools([grant],max_tools=1),timeout=25)
    if len(tools)!=1:
        raise ConnectionDenied("Action schema unavailable")
    return record,policy,grant,tools[0]


def approval_view(manager,owner,row):
    payload=manager.cipher.open(owner,"action:"+str(row["id"]),row["encrypted_payload"])
    if digest(payload)!=row["approval_digest"]:
        raise ConnectionDenied("Action integrity mismatch")
    state=row["visible_state"] if "visible_state" in row else row["state"]
    return {"action_id":str(row["id"]),"state":state,"approval_digest":row["approval_digest"],
            "expires_at":row["expires_at"].isoformat(),"connection_id":payload["connection_id"],
            "account_label":payload["account_label"],"provider_id":payload["policy"]["provider"],
            "tool_name":payload["policy"]["tool"],"arguments":payload["arguments"],
            "schema_sha256":payload["schema_sha256"],"required_scopes":payload["policy"]["required_scopes"],
            "required_app_permissions":payload["policy"].get("required_app_permissions",[]),
            "receipt":json.loads(row["receipt"]) if isinstance(row["receipt"],str) else row["receipt"],
            "effect_verified":False,
            "interactive_form":payload["policy"].get("interactive_form") is True,
            **({"routine_request_id":payload["routine_request_id"]} if "routine_request_id" in payload else {}),
            "question":payload["continuation"]["question"] if state=="pending" and payload.get("continuation") else None}


async def prepare(manager,*,owner,alias,capability,arguments,conversation_id=None,automatic_chat=False,routine_request=None,dynamic=False):
    require_action_gate()
    if type(arguments) is not dict or len(canonical(arguments))>16000:
        raise ConnectionDenied("Action arguments exceed bound")
    record,policy,grant,tool=await resolve(manager,owner,alias,capability,
        **({"automatic_chat":True} if automatic_chat else {}),
        **({"dynamic":True} if dynamic else {}))
    if policy.get("interactive_form"):
        from .mcp_interactive import enabled
        if not enabled():raise ConnectionDenied("Interactive MCP actions unavailable")
    schema=input_schema(tool)
    if len(canonical(schema))>32000:
        raise ConnectionDenied("Action schema exceeds bound")
    validate_arguments(tool,arguments)
    secret=grant.headers["Authorization"][7:]
    if secret and (secret in canonical(arguments).decode() or secret in canonical(schema).decode()):
        raise ConnectionDenied("Credential echo in action payload")
    aid=uuid4()
    payload={"connection_id":alias,"account_label":record["label"],"policy":policy,
             "arguments":arguments,"schema_sha256":schema_digest(schema),
             "description_sha256":digest(str(getattr(tool,"description","")))}
    if conversation_id is not None:
        # Bound by the authenticated first-party chat caller, not model arguments.
        payload["conversation_id"]=str(UUID(str(conversation_id)))
    if routine_request is not None and routine_request_matches(policy,arguments,routine_request[1]):
        # Trusted request identity is never a model argument. Same exact action
        # in the same turn reuses its existing one-shot receipt.
        payload["routine_request_id"]=str(UUID(str(routine_request[0])))
        payload["routine_automatic_chat"]=bool(automatic_chat)
        aid=uuid5(NAMESPACE_URL,digest({"owner":owner,"payload":payload}))
    fingerprint=digest(payload)
    sealed=manager.cipher.seal(owner,"action:"+str(aid),payload)
    async with manager.pool.acquire() as db:
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-mcp-action:"+owner)
            if "routine_request_id" in payload:
                existing=await db.fetchrow("SELECT * FROM dz_mcp_action_approvals WHERE owner_id=$1 AND id=$2",owner,aid)
                if existing is not None:
                    return approval_view(manager,owner,existing)
            count=await db.fetchval("""SELECT count(*) FROM dz_mcp_action_approvals WHERE owner_id=$1
                AND (created_at>now()-interval '1 day')""",owner)
            pending=await db.fetchval("""SELECT count(*) FROM dz_mcp_action_approvals WHERE owner_id=$1
                AND state IN ('pending','executing') AND expires_at>now()""",owner)
            if count>=25 or pending>=5:
                raise ConnectionDenied("Action approval allowance exhausted")
            row=await db.fetchrow("""INSERT INTO dz_mcp_action_approvals
                (id,owner_id,approval_digest,encrypted_payload,expires_at,state)
                VALUES($1,$2,$3,$4,now()+interval '15 minutes','pending') RETURNING *""",aid,owner,fingerprint,sealed)
    return approval_view(manager,owner,row)


async def list_pending(manager,owner):
    require_action_gate()
    async with manager.pool.acquire() as db:
        rows=await db.fetch("""SELECT *,CASE WHEN state='pending' AND expires_at<=now() THEN 'expired'
            WHEN state='executing' AND claimed_at<now()-interval '2 minutes' THEN 'uncertain'
            ELSE state END AS visible_state
            FROM dz_mcp_action_approvals WHERE owner_id=$1 AND created_at>now()-interval '7 days'
            ORDER BY created_at DESC LIMIT 25""",owner)
    return [approval_view(manager,owner,row) for row in rows]


async def _bound_receipt(manager,*,owner,conversation_id,aid,allowed_actions=None):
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
    if (digest(payload)!=row["approval_digest"] or payload.get("conversation_id")!=cid
            or (allowed_actions is not None and (payload["connection_id"],payload["policy"]["tool"]) not in allowed_actions)):
        raise ConnectionDenied("Action receipt unavailable")
    state=row["visible_state"]
    # Only server-generated status fields. No opaque state, user answers,
    # argument values, provider response content, approval digest or credentials.
    return {"action_id":str(aid),"state":state,"expires_at":row["expires_at"].isoformat(),
            "provider_response_observed":state=="completed","effect_verified":False,
            "requires_user_approval":state=="pending",
            "review_location":"Connected Apps > Pending actions" if state=="pending" else None}


async def conversation_receipt(manager,*,owner,conversation_id,aid,allowed_actions):
    # A model-callable read always supplies the selected account/tool scope.
    if allowed_actions is None:
        raise ConnectionDenied("Action receipt unavailable")
    return await _bound_receipt(manager,owner=owner,conversation_id=conversation_id,
                                aid=aid,allowed_actions=allowed_actions)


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
        if state not in ("pending","executing","completed","cancelled","expired","rejected","uncertain"):
            continue
        updates.append({"action_id":str(row["id"]),"conversation_id":cid,"state":state,
                        "expires_at":row["expires_at"].isoformat(),
                        "provider_response_observed":state=="completed","effect_verified":False})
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
        messages.append({"role":"assistant","id":"mcp-action-status:"+aid,
                         "content":"Recorded MCP action status (not a user request or authorization). Action "+aid+
                         ": "+labels[item["state"]]})
    return messages


async def cancel(manager,owner,aid):
    require_action_gate()
    async with manager.pool.acquire() as db:
        row=await db.fetchrow("""UPDATE dz_mcp_action_approvals SET state='cancelled',finished_at=now()
            WHERE owner_id=$1 AND id=$2 AND state='pending' RETURNING *""",owner,aid)
    if row is None:
        raise ConnectionDenied("Action not cancellable")
    return approval_view(manager,owner,row)


async def approve(manager,*,owner,aid,approval_digest,authorize,answers=None,routine_request=None):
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
            view=approval_view(manager,owner,row)
            payload=manager.cipher.open(owner,"action:"+str(aid),row["encrypted_payload"])
            if routine_request is not None:
                if (payload.get("routine_request_id")!=str(UUID(str(routine_request[0])))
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
    try:
        async with asyncio.timeout(60):
            await authorize()
            record,policy,grant,tool=await resolve(manager,owner,payload["connection_id"],payload["policy"]["tool"],
                **({"automatic_chat":True} if routine_request is not None and payload.get("routine_automatic_chat") else {}),
                **({"dynamic":True} if payload["policy"].get("dynamic_action") else {}))
            if routine_request is not None and not routine_request_matches(policy,payload["arguments"],routine_request[1]):
                raise ConnectionDenied("Current routine action policy denied")
            if (policy!=payload["policy"] or record["label"]!=payload["account_label"]
                    or schema_digest(input_schema(tool))!=payload["schema_sha256"]
                    or digest(str(getattr(tool,"description","")))!=payload["description_sha256"]):
                raise ConnectionDenied("Approved action definition changed")
            validate_arguments(tool,payload["arguments"])
            await authorize()
            # Once invocation begins, every failure may represent a remote
            # side effect; never mark safe-to-retry, and never auto-replay.
            state="uncertain"
            if policy.get("interactive_form"):
                from .mcp_interactive import invoke_round
                outcome=await invoke_round(grant,tool,payload,answers)
                continuation=outcome["continuation"]
                receipt=outcome["receipt"]
                if continuation is not None:
                    payload={**payload,"continuation":continuation}
                    sealed=manager.cipher.seal(owner,"action:"+str(aid),payload)
                    fingerprint=digest(payload)
                    state="pending"
                else:
                    state="completed"
            else:
                outcome=await invoke_granted_mcp_tool(tools=[tool],provider_id=payload["connection_id"],
                    capability_id=policy["tool"],approved_ids=grant.capability_ids,
                    arguments=payload["arguments"],expected_schema_sha256=payload["schema_sha256"],timeout_seconds=30)
                receipt=asdict(outcome.receipt)
                state="completed"
    except Exception:
        pass
    async with manager.pool.acquire() as db:
        if state=="pending":
            # The original expiry is never extended. Atomically rotate the
            # encrypted question/state and digest, consuming the old approval.
            final=await db.fetchrow("""UPDATE dz_mcp_action_approvals SET state='pending',receipt=$3::jsonb,
                encrypted_payload=$4,approval_digest=$5,claimed_at=NULL
                WHERE owner_id=$1 AND id=$2 AND state='executing' RETURNING *""",
                owner,aid,json.dumps(receipt),sealed,fingerprint)
        else:
            final=await db.fetchrow("""UPDATE dz_mcp_action_approvals SET state=$3,receipt=$4::jsonb,finished_at=now()
                WHERE owner_id=$1 AND id=$2 AND state='executing' RETURNING *""",
                owner,aid,state,json.dumps(receipt) if receipt else None)
    if final is None:
        raise ConnectionDenied("Action completion unconfirmed")
    return approval_view(manager,owner,final)
