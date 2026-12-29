"""Browser-only connection endpoints; never accept model-selected URLs or credentials.

Reuses DragonZpyder identity's existing Secure HttpOnly host-only session and
CSRF verifier. Operly business auth remains separate and unchanged.
"""
from __future__ import annotations

import os
import re
import base64
import hashlib
import hmac
import json
import time
from uuid import UUID
from typing import Literal
from urllib.parse import parse_qs, urlsplit
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .mcp_connections import (ConnectionDenied, NativeCallbackPending, native_mcp_enabled,
                              require_gate, reviewed_providers, callback_url)
from identity.http_bridge import _identity_db
from identity.sessions import resolve_browser_session
from auth.dependencies import resolve_browser_principal
from .mcp_network_boundary import BoundaryDenied

router = APIRouter(prefix="/internal/mcp", include_in_schema=False)


class BeginConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(default="", max_length=80)
    automatic_chat: bool = False
    automatic_actions: bool = False
    requested_scopes: list[str] | None = Field(default=None,max_length=40)


class CancelGoogleAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attempt_id: str = Field(pattern=r"^[a-f0-9]{64}$")


class BeginNativeConnection(BeginConnection):
    code_challenge: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class CompleteNativeConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: str = Field(pattern=r"^[A-Za-z0-9_-]{43,128}$")
    verifier: str = Field(pattern=r"^[A-Za-z0-9_-]{43,128}$")


def _native_enabled():
    if not native_mcp_enabled():
        raise HTTPException(404, "Not found")


def _enabled() -> None:
    try:
        require_gate()
    except ConnectionDenied:
        raise HTTPException(404, "Not found") from None


def _manager(request: Request):
    manager = getattr(request.app.state, "mcp_connections", None)
    if manager is None:
        raise HTTPException(503, "MCP connection store unavailable")
    return manager


async def _session(request: Request, *, changing: bool) -> tuple[str, str]:
    """Retain MCP's own gate and opaque session reference, share browser authentication."""
    principal = await resolve_browser_principal(
        request, changing=changing, db_factory=_identity_db,
        issuer_resolver=lambda: os.getenv("DRAGONZPYDER_IDENTITY_ISSUER", "").rstrip("/"),
        session_resolver=resolve_browser_session,
        denial_detail="Active first-party browser session required",
    )
    return principal.subject, request.cookies.get("__Host-dz_identity", "")


def app_views_enabled():
    from .mcp_host import sdk_auto_ready
    from .mcp_network_boundary import enabled as namespace_enabled
    return (os.getenv("DRAGONZPYDER_MCP_APPS_ENABLED")=="1"
            and sdk_auto_ready() and namespace_enabled())


def _app_gate():
    _enabled()
    if not app_views_enabled():
        raise HTTPException(404,"Interactive app host unavailable")


async def _reviewed_app_views(manager, owner, alias):
    """Use live provider metadata, not user/model-supplied resource URLs."""
    if not re.fullmatch(r"c[a-f0-9]{30}",alias):
        raise ConnectionDenied("Invalid account")
    accounts=await manager.list_connections(owner)
    account=next((a for a in accounts if a["connection_id"]==alias and a["status"]=="active"),None)
    provider=reviewed_providers().get(account["provider_id"]) if account else None
    if not provider or provider.sdk_mode!="sdk_auto" or provider.provider_id=="operly":
        raise ConnectionDenied("Active modern provider required")
    resources={r for r in provider.resource_uris if r.startswith("ui://")}
    if not resources:
        return provider,{}
    from .mcp_host import app_resource_catalog
    grant=await manager.grant_catalog(owner=owner,alias=alias,authorized=True)
    if not grant.isolated:
        raise ConnectionDenied("Isolated app transport required")
    rows=await app_resource_catalog(grant)
    return provider,{r["tool_name"]:r["resource_uri"] for r in rows
                    if r["resource_uri"] in resources}


def _view_token(owner,session,alias,tool,uri):
    # HMAC key is the existing opaque HttpOnly browser session. Never send
    # that key, provider bearer, or provider resource URI into the iframe.
    if not session:
        raise ConnectionDenied("Browser session required")
    data={"alias":alias,"tool":tool,"resource_sha256":hashlib.sha256(uri.encode()).hexdigest(),
          "expires":int(time.time())+900}
    raw=json.dumps(data,sort_keys=True,separators=(",",":")).encode()
    body=base64.urlsafe_b64encode(raw).decode().rstrip("=")
    sig=hmac.new(session.encode(),("dz-app-view-v1\0"+owner+"\0"+body).encode(),hashlib.sha256).hexdigest()
    return body+"."+sig


def _verify_view_token(token,owner,session,alias):
    try:
        if not session or not isinstance(token,str) or len(token)>2048:
            raise ValueError()
        body,sig=token.split(".")
        expected=hmac.new(session.encode(),("dz-app-view-v1\0"+owner+"\0"+body).encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig,expected):
            raise ValueError()
        data=json.loads(base64.urlsafe_b64decode(body+"="*((-len(body))%4)))
        if (set(data)!={"alias","tool","resource_sha256","expires"} or data["alias"]!=alias
                or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}",data["tool"])
                or not re.fullmatch(r"[a-f0-9]{64}",data["resource_sha256"])
                or type(data["expires"]) is not int or not int(time.time())<data["expires"]<=int(time.time())+900):
            raise ValueError()
        return data
    except (ValueError,TypeError,KeyError):
        raise ConnectionDenied("App view expired or invalid") from None


class OpenAppView(BaseModel):
    model_config=ConfigDict(extra="forbid")
    tool_name:str=Field(pattern=r"^[A-Za-z0-9_.:-]{1,160}$")


class AppViewRead(BaseModel):
    model_config=ConfigDict(extra="forbid")
    view_token:str=Field(min_length=1,max_length=2048)
    tool_name:str=Field(pattern=r"^[A-Za-z0-9_.:-]{1,160}$")
    arguments:dict=Field(default_factory=dict)


class AppViewAction(AppViewRead):
    conversation_id:UUID|None=None


@router.get("/connections/{alias}/app-views")
async def app_views(alias:str,request:Request):
    _app_gate()
    owner,_=await _session(request,changing=False)
    try:
        _,views=await _reviewed_app_views(_manager(request),owner,alias)
        return JSONResponse({"views":[{"tool_name":name} for name in sorted(views)[:40]]},
                            headers={"Cache-Control":"no-store"})
    except ConnectionDenied:
        raise HTTPException(403,"Interactive app unavailable for this account") from None
    except Exception:
        raise HTTPException(503,"Interactive app discovery unavailable") from None


@router.post("/connections/{alias}/app-views/open")
async def open_app_view(alias:str,payload:OpenAppView,request:Request):
    _app_gate()
    owner,session=await _session(request,changing=True)
    manager=_manager(request)
    from .mcp_host import read_reviewed_app_resource
    try:
        provider,views=await _reviewed_app_views(manager,owner,alias)
        uri=views.get(payload.tool_name)
        if not uri:
            raise ConnectionDenied("Unreviewed app view")
        grant=await manager.grant_primitive(owner=owner,alias=alias,kind="resource",identifier=uri,authorized=True)
        if not grant.isolated:
            raise ConnectionDenied("Isolated app transport required")
        data=await read_reviewed_app_resource(grant,tool_name=payload.tool_name)
        # Initial host is reviewed-read-only. No mutation grant or arbitrary
        # provider tools enter the view; all calls reauthorize below.
        from .mcp_actions import action_enabled
        action_tools=sorted(name for name,_ in getattr(provider,"approval_tools",()) if name not in getattr(provider,"interactive_action_tools",())) if action_enabled() else []
        return JSONResponse({"tool_name":payload.tool_name,"html":data["html"],
            "sha256":data["sha256"],"resource_id_sha256":hashlib.sha256(uri.encode()).hexdigest(),
            "view_token":_view_token(owner,session,alias,payload.tool_name,uri),
            "read_tools":sorted(provider.readonly_tools),"action_tools":action_tools},
            headers={"Cache-Control":"no-store","Referrer-Policy":"no-referrer"})
    except ConnectionDenied:
        raise HTTPException(403,"Interactive app view not authorized") from None
    except Exception:
        raise HTTPException(503,"Interactive app view unavailable") from None


@router.post("/connections/{alias}/app-views/read")
async def app_view_read(alias:str,payload:AppViewRead,request:Request):
    _app_gate()
    owner,session=await _session(request,changing=True)
    manager=_manager(request)
    from .mcp_host import invoke_app_read
    try:
        view=_verify_view_token(payload.view_token,owner,session,alias)
        provider,views=await _reviewed_app_views(manager,owner,alias)
        uri=views.get(view["tool"])
        if (not uri or hashlib.sha256(uri.encode()).hexdigest()!=view["resource_sha256"]
                or payload.tool_name not in provider.readonly_tools):
            raise ConnectionDenied("App view read not authorized")
        grant=await manager.grant(owner=owner,alias=alias,capability=payload.tool_name,authorized=True)
        if not grant.isolated:
            raise ConnectionDenied("Isolated app transport required")
        result=await invoke_app_read(grant,name=payload.tool_name,arguments=payload.arguments)
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except ConnectionDenied:
        raise HTTPException(403,"App view read not authorized or expired") from None
    except Exception:
        raise HTTPException(503,"App read outcome unavailable; do not replay automatically") from None


@router.post("/connections/{alias}/app-views/action")
async def app_view_action(alias:str,payload:AppViewAction,request:Request):
    _app_gate()
    owner,session=await _session(request,changing=True)
    manager=_manager(request)
    from .mcp_actions import prepare
    try:
        view=_verify_view_token(payload.view_token,owner,session,alias)
        provider,views=await _reviewed_app_views(manager,owner,alias)
        uri=views.get(view["tool"])
        if (not uri or hashlib.sha256(uri.encode()).hexdigest()!=view["resource_sha256"]
                or payload.tool_name not in dict(provider.approval_tools)
                or payload.tool_name in provider.interactive_action_tools):
            raise ConnectionDenied("App action not reviewed")
        if payload.conversation_id is not None:
            from .personal_dependencies import _conversation_db, _require_conversation
            async with _conversation_db() as db:
                await _require_conversation(db,user=owner,conversation_id=payload.conversation_id)
        result=await prepare(manager,owner=owner,alias=alias,capability=payload.tool_name,
            arguments=payload.arguments,conversation_id=payload.conversation_id,
            app_view={"tool":view["tool"],"resource_sha256":view["resource_sha256"]})
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except (ConnectionDenied,HTTPException):
        raise HTTPException(403,"App action not authorized") from None
    except Exception:
        raise HTTPException(503,"App action preparation outcome unavailable; inspect approvals") from None


# Native workspaces can control reviewed tools even when the provider has no
# advertised ui:// resource. Keep the same account, network and approval gates.
async def _native_tool_policy(manager,owner,alias,*,include_live=False,strict_live=False):
    if not re.fullmatch(r"c[a-f0-9]{30}",alias):
        raise ConnectionDenied("Invalid account")
    rows=await manager.list_connections(owner)
    record=next((x for x in rows if x["connection_id"]==alias and x["status"]=="active"),None)
    provider=reviewed_providers().get(record["provider_id"]) if record else None
    if not provider or provider.sdk_mode!="sdk_auto" or provider.provider_id=="operly":
        raise ConnectionDenied("Active reviewed modern provider required")
    from .mcp_actions import action_enabled
    reads=set(provider.readonly_tools)
    actions=set(dict(provider.approval_tools))-reads-set(provider.interactive_action_tools) if action_enabled() else set()
    policy={name:"read" for name in reads}|{name:"review" for name in actions}
    if include_live and action_enabled() and provider.provider_id!="consensus":
        # Same owner-bound, isolated metadata discovery as foreground chat.
        # Unknown names are never inferred to be reads. They can only be
        # prepared for exact review after live rediscovery and schema checks.
        from .mcp_managed_catalog import _advertised_metadata
        try:
            metadata=await _advertised_metadata(manager,owner,alias,False)
            names={r["name"] for r in metadata}
        except Exception:
            if strict_live:raise ConnectionDenied("Live tool inventory unavailable") from None
            names=set()
        for name in names-reads-set(dict(provider.approval_tools))-set(provider.interactive_action_tools):
            policy[name]="dynamic_review"
    return policy


class NativeToolDescribe(OpenAppView):
    pass


class NativeToolSubmit(NativeToolDescribe):
    permission:Literal["read","review","dynamic_review"]
    schema_sha256:str=Field(pattern=r"^[a-f0-9]{64}$")
    arguments:dict=Field(default_factory=dict)
    conversation_id:UUID|None=None


async def _native_tool_resolve(manager,owner,alias,name,permission):
    import asyncio
    from .mcp_broker import discover_granted_mcp_tools
    if permission in ("review","dynamic_review"):
        from .mcp_actions import resolve
        _,_,grant,tool=await resolve(manager,owner,alias,name,**({"dynamic":True} if permission=="dynamic_review" else {}))
    else:
        grant=await manager.grant(owner=owner,alias=alias,capability=name,authorized=True)
        if not grant.isolated:
            raise ConnectionDenied("Isolated native tool transport required")
        tools=await asyncio.wait_for(discover_granted_mcp_tools([grant],max_tools=1),timeout=25)
        if len(tools)!=1:raise ConnectionDenied("Exact tool unavailable")
        tool=tools[0]
    if not grant.isolated:raise ConnectionDenied("Isolated native tool transport required")
    return grant,tool


@router.get("/connections/{alias}/native-tools")
async def native_tool_inventory(alias:str,request:Request):
    _app_gate()
    owner,_=await _session(request,changing=False)
    try:
        policy=await _native_tool_policy(_manager(request),owner,alias,include_live=True)
        return JSONResponse({"tools":[{"tool_name":n,"permission":policy[n]} for n in sorted(policy)[:200]]},headers={"Cache-Control":"no-store"})
    except ConnectionDenied:
        raise HTTPException(403,"Native tools unavailable for this account") from None
    except Exception:
        raise HTTPException(503,"Native tool inventory unavailable") from None


@router.post("/connections/{alias}/native-tools/describe")
async def native_tool_describe(alias:str,payload:NativeToolDescribe,request:Request):
    _app_gate()
    owner,_=await _session(request,changing=True)
    manager=_manager(request)
    from .mcp_broker import input_schema,schema_digest
    from .mcp_managed_catalog import _redact
    try:
        permission=(await _native_tool_policy(manager,owner,alias)).get(payload.tool_name)
        if not permission:
            permission=(await _native_tool_policy(manager,owner,alias,include_live=True,strict_live=True)).get(payload.tool_name)
        if not permission:raise ConnectionDenied("Unreviewed tool")
        grant,tool=await _native_tool_resolve(manager,owner,alias,payload.tool_name,permission)
        schema=input_schema(tool)
        raw=json.dumps(schema,ensure_ascii=False,allow_nan=False)
        secret=grant.headers.get("Authorization","")[7:]
        if len(raw.encode())>32000 or secret and secret in raw:
            raise ConnectionDenied("Unsafe or oversized schema")
        return JSONResponse({"account_id":alias,"tool_name":payload.tool_name,"permission":permission,
            "schema_sha256":schema_digest(schema),"input_schema":schema,
            "description":_redact(str(getattr(tool,"description",""))[:2000],secret)},headers={"Cache-Control":"no-store"})
    except ConnectionDenied:
        raise HTTPException(403,"Native tool not authorized") from None
    except Exception:
        raise HTTPException(503,"Native tool schema unavailable") from None


@router.post("/connections/{alias}/native-tools/submit")
async def native_tool_submit(alias:str,payload:NativeToolSubmit,request:Request):
    _app_gate()
    owner,_=await _session(request,changing=True)
    manager=_manager(request)
    from .mcp_broker import invoke_granted_mcp_tool
    from .mcp_managed_catalog import _redact
    from dataclasses import asdict
    try:
        permission=(await _native_tool_policy(manager,owner,alias,include_live=payload.permission=="dynamic_review",strict_live=payload.permission=="dynamic_review")).get(payload.tool_name)
        if not permission or permission!=payload.permission:raise ConnectionDenied("Unreviewed or changed tool policy")
        if len(json.dumps(payload.arguments,allow_nan=False).encode())>16000:
            raise ValueError("Arguments exceed bound")
        if payload.conversation_id is not None:
            from .personal_dependencies import _conversation_db, _require_conversation
            async with _conversation_db() as db:
                await _require_conversation(db,user=owner,conversation_id=payload.conversation_id)
        if permission in ("review","dynamic_review"):
            # Never dispatch routinely or grant background authority. For a
            # live-discovered action, exact review remains mandatory.
            from .mcp_actions import prepare
            result=await prepare(manager,owner=owner,alias=alias,capability=payload.tool_name,
                arguments=payload.arguments,conversation_id=payload.conversation_id,
                expected_schema_sha256=payload.schema_sha256,**({"dynamic":True} if permission=="dynamic_review" else {}))
            return JSONResponse({"kind":"review","approval":result},headers={"Cache-Control":"no-store"})
        grant,tool=await _native_tool_resolve(manager,owner,alias,payload.tool_name,permission)
        secret=grant.headers.get("Authorization","")[7:]
        if secret and secret in json.dumps(payload.arguments):
            raise ConnectionDenied("Credential echo in arguments")
        outcome=await invoke_granted_mcp_tool(tools=[tool],provider_id=alias,capability_id=payload.tool_name,
            approved_ids=grant.capability_ids,unattended_read_ids=grant.capability_ids,
            arguments=payload.arguments,expected_schema_sha256=payload.schema_sha256,timeout_seconds=30)
        safe=_redact(outcome.result,secret)
        data=json.dumps(safe,default=str,ensure_ascii=False,allow_nan=False).encode()
        truncated=len(data)>32000
        # Reuse the reviewed provider-specific result projector; never infer
        # a file or resource link from arbitrary provider/model metadata.
        projected=[]
        if not truncated:
            from .google_workspace_mcp import endpoint,SERVICES
            from .workspace_results import cards
            service=next((n for n in SERVICES if grant.url==endpoint(n)),None)
            if service:
                try:projected=cards(service,payload.tool_name,payload.arguments,safe)[:24]
                except (TypeError,ValueError,AttributeError,KeyError):pass
        return JSONResponse({"kind":"read","receipt":asdict(outcome.receipt),"result_truncated":truncated,
            "result":data[:32000].decode(errors="replace") if truncated else json.loads(data),"workspace_cards":projected},
            headers={"Cache-Control":"no-store"})
    except (ConnectionDenied,HTTPException,PermissionError):
        raise HTTPException(403,"Native tool not authorized") from None
    except ValueError:
        raise HTTPException(409,"Schema or arguments changed; inspect the exact tool again") from None
    except Exception:
        raise HTTPException(503,"Tool outcome unavailable; inspect approvals or provider state before another submission") from None


class WorkspaceCardAction(BaseModel):
    model_config=ConfigDict(extra="forbid")
    conversation_id:UUID
    request_id:UUID
    source_ref:str=Field(pattern=r"^[a-f0-9]{64}$")
    action:Literal["read_message","edit_event_title"]
    title:str|None=Field(default=None,max_length=200)


@router.post("/workspace-card-action")
async def workspace_card_action(payload:WorkspaceCardAction,request:Request):
    """Restricted owner/session-bound result selection. Never execute writes."""
    _app_gate()
    owner,_=await _session(request,changing=True)
    manager=_manager(request)
    from .personal_dependencies import _conversation_db
    from .workspace_card_actions import lookup,operation
    from .google_workspace_mcp import endpoint
    from .mcp_broker import input_schema,schema_digest,validate_arguments,invoke_granted_mcp_tool
    from .mcp_managed_catalog import _redact
    from .workspace_results import cards
    from dataclasses import asdict
    try:
        async with _conversation_db() as db:
            binding=await lookup(db,owner,payload.conversation_id,payload.request_id,payload.source_ref)
        tool_name,args,action_type=operation(binding,payload.action,payload.title)
        alias=binding["account"]
        policy=await _native_tool_policy(manager,owner,alias,include_live=action_type=="action",strict_live=action_type=="action")
        permission=policy.get(tool_name)
        if (action_type=="read" and permission!="read") or (action_type=="action" and permission not in {"review","dynamic_review"}):
            raise ConnectionDenied("Exact source operation unavailable")
        grant,tool=await _native_tool_resolve(manager,owner,alias,tool_name,permission)
        if grant.url!=endpoint(binding["service"]):
            raise ConnectionDenied("Source account changed provider")
        schema=input_schema(tool)
        props=schema.get("properties") if isinstance(schema,dict) else None
        # No guessing alternate argument names or relying on permissive unknown
        # properties: the exact supported operation must exist in live schema.
        if not isinstance(props,dict) or not all(k in props for k in args):
            raise ValueError("Unsupported live source schema")
        validate_arguments(tool,args)
        sha=schema_digest(schema)
        secret=grant.headers.get("Authorization","")[7:]
        if secret and secret in json.dumps(args):
            raise ConnectionDenied("Unsafe source argument")
        if action_type=="action":
            from .mcp_actions import prepare,digest
            key=digest({"request":str(payload.request_id),"source":payload.source_ref,"action":payload.action,"args":args})
            approval=await prepare(manager,owner=owner,alias=alias,capability=tool_name,arguments=args,
                conversation_id=payload.conversation_id,origin_request_id=payload.request_id,
                expected_schema_sha256=sha,source_selection_key=key,**({"dynamic":True} if permission=="dynamic_review" else {}))
            return JSONResponse({"kind":"review","approval":approval},headers={"Cache-Control":"no-store"})
        outcome=await invoke_granted_mcp_tool(tools=[tool],provider_id=alias,capability_id=tool_name,
            approved_ids=grant.capability_ids,unattended_read_ids=grant.capability_ids,arguments=args,
            expected_schema_sha256=sha,timeout_seconds=30)
        safe=_redact(outcome.result,secret)
        rows=cards("gmail",tool_name,args,safe)
        # Require the provider's observed message to match the selected ID.
        from .workspace_results import result_object
        actual=result_object(safe)
        if not isinstance(actual,dict) or actual.get("id")!=binding["item"] or len(rows)!=1:
            raise ValueError("Selected message not confirmed")
        return JSONResponse({"kind":"read","receipt":asdict(outcome.receipt),"card":rows[0]},headers={"Cache-Control":"no-store"})
    except HTTPException:
        raise
    except (ConnectionDenied,PermissionError):
        raise HTTPException(403,"Exact source operation not authorized") from None
    except ValueError:
        raise HTTPException(409,"Source or provider schema unavailable; refresh the original result") from None
    except Exception:
        raise HTTPException(503,"Operation outcome unavailable; inspect existing approvals before repeating") from None


@router.get("/providers")
async def providers(request: Request):
    _enabled()
    await _session(request, changing=False)
    from .mcp_actions import action_enabled
    return {"providers": [
        {"provider_id": p.provider_id, "description": p.description,
         "requested_scopes": list(p.requested_scopes),
         "sdk_mode":p.sdk_mode, **({"interactive_views":True} if app_views_enabled() and p.sdk_mode=="sdk_auto" and any(u.startswith("ui://") for u in p.resource_uris) else {}), **({"native_tools":True} if app_views_enabled() and p.sdk_mode=="sdk_auto" and p.provider_id!="operly" and (p.readonly_tools or p.approval_tools or action_enabled()) else {})}
        for p in reviewed_providers().values()
    ]}


@router.post("/connections/{provider_id}/start")
async def start(provider_id: str, payload: BeginConnection, request: Request):
    _enabled()
    owner, session = await _session(request, changing=True)
    try:
        url = await _manager(request).begin(
            owner=owner, session_secret=session, provider_id=provider_id,
            label=payload.label, automatic_chat=payload.automatic_chat,
            **({"automatic_actions":True} if payload.automatic_actions else {}),
            **({"requested_scopes":payload.requested_scopes} if payload.requested_scopes is not None else {}),
        )
        result = {"authorization_url": url}
        from .google_workspace_mcp import provider_is_google
        provider = reviewed_providers().get(provider_id)
        if provider and provider_is_google(provider):
            states = parse_qs(urlsplit(url).query).get("state", [])
            if len(states) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", states[0]):
                raise ConnectionDenied("Authorization state unavailable")
            result["attempt_id"] = hashlib.sha256(states[0].encode("utf-8")).hexdigest()
        return result
    except (BoundaryDenied, TimeoutError):
        raise HTTPException(503, "Restricted MCP connection runtime unavailable") from None
    except ConnectionDenied:
        raise HTTPException(403, "Connection request denied") from None


@router.post("/connections/{provider_id}/cancel-attempt")
async def cancel_google_attempt(provider_id: str, payload: CancelGoogleAttempt, request: Request):
    _enabled()
    owner, session = await _session(request, changing=True)
    try:
        cancelled = await _manager(request).cancel_google_web_attempt(
            owner=owner, session_secret=session, provider_id=provider_id,
            attempt_id=payload.attempt_id)
        return {"cancelled": cancelled}
    except ConnectionDenied:
        raise HTTPException(403, "Pending authorization cancellation denied") from None


@router.post("/connections/{provider_id}/native/start")
async def native_start(provider_id: str, payload: BeginNativeConnection, request: Request):
    _enabled()
    _native_enabled()
    owner, session = await _session(request, changing=True)
    try:
        url = await _manager(request).begin(owner=owner, session_secret=session,
                                           provider_id=provider_id, label=payload.label,
                                           native_challenge=payload.code_challenge, automatic_chat=payload.automatic_chat,
                                           **({"automatic_actions":True} if payload.automatic_actions else {}),
                                           **({"requested_scopes":payload.requested_scopes} if payload.requested_scopes is not None else {}))
        states = parse_qs(urlsplit(url).query).get("state", [])
        if len(states)!=1 or not re.fullmatch(r"[A-Za-z0-9_-]{43,128}",states[0]):
            raise ConnectionDenied("Authorization state unavailable")
        return {"authorization_url":url,"state":states[0],"expires_in":600}
    except (BoundaryDenied, TimeoutError):
        raise HTTPException(503, "Restricted MCP connection runtime unavailable") from None
    except ConnectionDenied:
        raise HTTPException(403,"Native connection request denied") from None


@router.post("/connections/native/complete")
async def native_complete(payload: CompleteNativeConnection, request: Request):
    _enabled()
    _native_enabled()
    owner, session = await _session(request, changing=True)
    try:
        return await _manager(request).finish_native(owner=owner,session_secret=session,
                                                       state=payload.state,verifier=payload.verifier)
    except NativeCallbackPending:
        raise HTTPException(409,detail={"code":"NATIVE_OAUTH_PENDING","message":"Complete provider authorization in your browser"}) from None
    except ConnectionDenied:
        raise HTTPException(403,"Native OAuth proof rejected") from None


@router.get("/native/return", response_class=HTMLResponse)
async def native_return():
    _enabled()
    _native_enabled()
    return HTMLResponse("<h1>Return to DragonZpyder</h1><p>Open the Android app and tap Complete connection. No account is authorized until that step succeeds.</p>",
                        headers={"Cache-Control":"no-store","Referrer-Policy":"no-referrer"})


@router.get("/oauth/callback", response_class=HTMLResponse)
async def callback(request: Request, state: str = "", code: str = "",
                   iss: str | None = None, error: str | None = None):
    _enabled()
    if error:
        return HTMLResponse(
            '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Connection not completed · DragonZpyder</title>'
            '<style>body{font:16px system-ui;background:#19181b;color:#f5f2ed;display:grid;place-items:center;min-height:100vh;margin:0}'
            'main{max-width:420px;padding:28px}a{color:#ffac84}p{line-height:1.5}strong{color:#ff9463}</style>'
            '<main><strong>DZ · DragonZpyder</strong><h1>Connection not completed</h1>'
            '<p>Authorization was cancelled or declined by the provider. No new access was confirmed.</p>'
            '<p><a href="/app?panel=connections">Return to Apps and try again</a></p></main></html>',
            status_code=400, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    if native_mcp_enabled():
        try:
            if await _manager(request).stage_native_callback(state=state,code=code,issuer_response=iss):
                redirect = "/dz/internal/mcp/native/return" if callback_url().endswith("/dz/internal/mcp/oauth/callback") else "/internal/mcp/native/return"
                return RedirectResponse(redirect,status_code=303,
                                        headers={"Cache-Control":"no-store","Referrer-Policy":"no-referrer"})
        except ConnectionDenied:
            raise HTTPException(403,"Native OAuth callback rejected") from None
    owner, session = await _session(request, changing=False)
    try:
        await _manager(request).finish(
            owner=owner, session_secret=session, state=state, code=code,
            issuer_response=iss,
        )
    except ConnectionDenied:
        raise HTTPException(403, "OAuth callback rejected") from None
    # Immediately replace the code/state-bearing URL before showing a page.
    # No access token, refresh token, authorization code or account ID is
    # returned to browser JavaScript or placed in the clean success URL.
    redirect = ("/dz/internal/mcp/connected"
                if callback_url().endswith("/dz/internal/mcp/oauth/callback")
                else "/internal/mcp/connected")
    return RedirectResponse(redirect, status_code=303,
                            headers={"Cache-Control": "no-store",
                                     "Referrer-Policy": "no-referrer"})


@router.get("/connected", response_class=HTMLResponse)
async def connected(request: Request):
    _enabled()
    await _session(request, changing=False)
    # Both same-tab and popup flows return to the native Apps surface. The
    # initiating chat already polls the owner-bound connection and closes its
    # popup; direct navigation remains a normal signed-in workspace view.
    return RedirectResponse("/app?panel=connections", status_code=303,
                            headers={"Cache-Control": "no-store",
                                     "Referrer-Policy": "no-referrer"})


@router.get("/connections")
async def list_connections(request: Request):
    _enabled()
    owner, _ = await _session(request, changing=False)
    return {"connections": await _manager(request).list_connections(owner)}


async def _github_setup_status(manager, owner: str, alias: str) -> dict:
    """Bounded, owner-scoped GitHub installation and repository readiness check.

    A partial/denied provider inventory is unknown, never proof of zero access.
    This is onboarding metadata only; GitHub still authorizes each invocation.
    """
    rows = await manager.list_connections(owner)
    if not any(r["connection_id"] == alias and r["provider_id"] == "github"
               and r["status"] == "active" for r in rows):
        raise ConnectionDenied("Unknown active GitHub account")
    base = {"provider_id": "github", "connection_id": alias}
    args = {"owner": owner, "alias": alias, "authorized": True}
    first = await manager.inspect_provider_access(**args)
    if first.get("status") != "live" or first.get("resource_access") != "installation_inventory":
        return {**base, "status": "unknown"}
    installations = first.get("installations", [])
    total = first.get("total_count")
    if not installations:
        return {**base, "status": "installation_required" if total == 0 and first.get("next_page") is None else "unknown", "installation_count": total}
    complete = first.get("next_page") is None and (total is None or total == len(installations))
    # The existing provider metadata method bounds each page to five entries.
    for installation in installations[:5]:
        if installation.get("suspended"):
            continue
        page = await manager.inspect_provider_access(**args, installation_id=installation["installation_id"])
        if page.get("status") != "live":
            complete = False
            continue
        if page.get("repositories"):
            return {**base, "status": "ready", "installation_count": total}
        if page.get("total_count") != 0 or page.get("next_page") is not None:
            complete = False
    return {**base, "status": "repository_access_required" if complete else "unknown", "installation_count": total}


@router.get("/connections/{alias}/github-setup")
async def github_setup(alias: str, request: Request):
    _enabled()
    owner, _ = await _session(request, changing=False)
    if not re.fullmatch(r"c[a-f0-9]{30}", alias):
        raise HTTPException(404, "Unknown connection")
    try:
        result = await _github_setup_status(_manager(request), owner, alias)
        # No provider credentials or provider-supplied URLs enter the browser.
        slug = os.getenv("DZ_GITHUB_APP_SLUG", "dragonzpyder")
        if re.fullmatch(r"[a-z0-9][a-z0-9-]{0,99}", slug):
            result["installation_url"] = "https://github.com/apps/" + slug + "/installations/new"
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
    except ConnectionDenied:
        raise HTTPException(404, "Unknown active GitHub connection") from None
    except (BoundaryDenied, TimeoutError):
        raise HTTPException(503, "GitHub access check unavailable") from None


class AutomaticChatConsent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    actions: bool | None = None


@router.post("/connections/{alias}/automatic-chat")
async def automatic_chat(alias: str, payload: AutomaticChatConsent, request: Request):
    _enabled()
    owner, _ = await _session(request, changing=True)
    try:
        enabled = await _manager(request).set_automatic_chat(owner, alias, payload.enabled,
            **({"actions":payload.actions} if payload.actions is not None else {}))
        return {"automatic_chat": enabled, **({"automatic_actions":enabled and payload.actions} if payload.actions is not None else {})}
    except ConnectionDenied:
        raise HTTPException(403, "Automatic chat consent not authorized") from None


class ProbeConnection(BaseModel):
    model_config=ConfigDict(extra="forbid")
    tool_name:str=Field(pattern=r"^[A-Za-z0-9_.:-]{1,160}$")


@router.post("/connections/{alias}/probe")
async def probe_connection(alias:str,payload:ProbeConnection,request:Request):
    """Inspect live negotiated capabilities using only existing reviewed read authority."""
    _enabled()
    owner,_=await _session(request,changing=True)
    from .mcp_host import probe_grant
    try:
        grant=await _manager(request).grant(owner=owner,alias=alias,capability=payload.tool_name,authorized=True)
        return await probe_grant(grant)
    except ConnectionDenied:
        raise HTTPException(403,"MCP connection probe not authorized") from None
    except Exception:
        raise HTTPException(503,"MCP capability probe unsuccessful") from None


class ConnectionReadinessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


@router.post("/connections/{alias}/readiness")
async def connection_readiness(alias: str, payload: ConnectionReadinessRequest, request: Request):
    """Owner-triggered check of one exact reviewed read schema, never invocation."""
    import asyncio
    from .mcp_broker import discover_granted_mcp_tools
    from .mcp_connections import mcp_denial_contract
    _enabled()
    owner, _ = await _session(request, changing=True)
    manager = _manager(request)
    if not re.fullmatch(r"c[a-f0-9]{30}", alias):
        raise HTTPException(404, "Connection unavailable")
    try:
        records = await manager.list_connections(owner)
    except Exception:
        raise HTTPException(503, "Connection access check unavailable") from None
    account = next((a for a in records if a["connection_id"] == alias), None)
    if account is None:
        raise HTTPException(404, "Connection unavailable")
    automatic = account.get("automatic_chat") is True
    provider = reviewed_providers().get(account["provider_id"])
    base = {"connection_id": alias, "provider_id": account["provider_id"],
            "automatic_chat": automatic, "check": "reviewed_read_schema",
            "executed": False}
    def respond(**result):
        return JSONResponse({**base, **result}, headers={"Cache-Control": "no-store"})
    if account["status"] != "active":
        code = "mcp_connection_revoked" if account["status"] == "revoked" else "mcp_reconnect_required" if account["status"] == "expired" else "mcp_account_unavailable"
        return respond(**mcp_denial_contract(ConnectionDenied("Connection unavailable", code=code), describe=True))
    if not provider or not provider.readonly_tools:
        return respond(status="unknown", error_code="mcp_no_reviewed_read",
                       reconnect_required=False)
    # No model or browser can choose arbitrary tools or provider URLs here.
    # One bounded metadata probe confirms only this reviewed capability.
    tool_name = sorted(provider.readonly_tools)[0]
    try:
        grant = await manager.grant(owner=owner, alias=alias, capability=tool_name,
                                   authorized=True, automatic_chat=automatic)
        tools = await asyncio.wait_for(discover_granted_mcp_tools([grant], max_tools=1), timeout=20)
        if len(tools) != 1:
            raise ConnectionDenied("Reviewed schema unavailable", code="mcp_schema_rejected")
        # Revalidate browser authority after provider I/O; do not expose schemas or results.
        current_owner, _ = await _session(request, changing=True)
        if current_owner != owner:
            raise HTTPException(403, "Connection unavailable")
        return respond(status="ready", reconnect_required=False, error_code=None)
    except HTTPException:
        raise
    except PermissionError as error:
        return respond(**mcp_denial_contract(error, describe=True))
    except Exception:
        return respond(status="unknown", error_code="mcp_capability_probe_unavailable",
                       reconnect_required=False)


class ConfirmAction(BaseModel):
    model_config=ConfigDict(extra="forbid")
    approval_digest:str=Field(pattern=r"^[0-9a-f]{64}$")
    answers:dict|None=None


@router.get("/actions")
async def list_actions(request:Request):
    _enabled()
    owner,_=await _session(request,changing=False)
    from .mcp_actions import list_pending,action_enabled
    if not action_enabled():
        return {"enabled":False,"actions":[]}
    try:
        return JSONResponse({"enabled":True,"actions":await list_pending(_manager(request),owner)},headers={"Cache-Control":"no-store"})
    except Exception:
        raise HTTPException(503,"Action approval store unavailable") from None


@router.post("/actions/{action_id}/approve")
async def approve_action(action_id:UUID,payload:ConfirmAction,request:Request):
    _enabled()
    owner,_=await _session(request,changing=True)
    from .mcp_actions import approve
    async def authorize():
        live_owner,_=await _session(request,changing=True)
        if live_owner!=owner:
            raise ConnectionDenied("Action owner changed")
    try:
        app_result={}
        result=await approve(_manager(request),owner=owner,aid=action_id,
                             approval_digest=payload.approval_digest,authorize=authorize,answers=payload.answers,result_sink=app_result)
        return JSONResponse({**result,**({"app_result":app_result} if app_result else {})},headers={"Cache-Control":"no-store"})
    except ConnectionDenied:
        raise HTTPException(409,"Action expired, changed, denied or already consumed") from None
    except Exception:
        raise HTTPException(503,"Action outcome unconfirmed; inspect the approval before retrying") from None


@router.post("/actions/{action_id}/cancel")
async def cancel_action(action_id:UUID,request:Request):
    _enabled()
    owner,_=await _session(request,changing=True)
    from .mcp_actions import cancel
    try:
        return JSONResponse(await cancel(_manager(request),owner,action_id),headers={"Cache-Control":"no-store"})
    except ConnectionDenied:
        raise HTTPException(409,"Action is no longer cancellable") from None
    except Exception:
        raise HTTPException(503,"Action cancellation unconfirmed") from None


@router.delete("/connections/{alias}")
async def disconnect(alias: str, request: Request):
    _enabled()
    owner, _ = await _session(request, changing=True)
    if not re.fullmatch(r"c[a-f0-9]{30}", alias):
        raise HTTPException(404, "Unknown connection")
    expected=getattr(request,"query_params",{}).get("expected_digest")
    if expected is not None and (request.query_params.get("confirm")!="true" or not re.fullmatch(r"[a-f0-9]{64}",expected)):
        raise HTTPException(422,"Confirm exact reviewed connection")
    try:
        disconnected=await _manager(request).disconnect(owner,alias,expected_digest=expected) if expected is not None else await _manager(request).disconnect(owner,alias)
    except ConnectionDenied:
        raise HTTPException(409,"Connection changed; refresh and review again") from None
    if not disconnected:
        raise HTTPException(404, "Unknown connection")
    return {"disconnected": True}
