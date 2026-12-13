"""Browser-only connection endpoints; never accept model-selected URLs or credentials.

Reuses DragonZpyder identity's existing Secure HttpOnly host-only session and
CSRF verifier. Operly business auth remains separate and unchanged.
"""
from __future__ import annotations

import os
import re
from uuid import UUID
from urllib.parse import parse_qs, urlsplit
from fastapi import APIRouter, Header, HTTPException, Request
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


@router.get("/providers")
async def providers(request: Request):
    _enabled()
    await _session(request, changing=False)
    return {"providers": [
        {"provider_id": p.provider_id, "description": p.description,
         "requested_scopes": list(p.requested_scopes),
         "sdk_mode":p.sdk_mode}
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
        )
        return {"authorization_url": url}
    except (BoundaryDenied, TimeoutError):
        raise HTTPException(503, "Restricted MCP connection runtime unavailable") from None
    except ConnectionDenied:
        raise HTTPException(403, "Connection request denied") from None


@router.post("/connections/{provider_id}/native/start")
async def native_start(provider_id: str, payload: BeginNativeConnection, request: Request):
    _enabled()
    _native_enabled()
    owner, session = await _session(request, changing=True)
    try:
        url = await _manager(request).begin(owner=owner, session_secret=session,
                                           provider_id=provider_id, label=payload.label,
                                           native_challenge=payload.code_challenge, automatic_chat=payload.automatic_chat,
                                           **({"automatic_actions":True} if payload.automatic_actions else {}))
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
    except (BoundaryDenied, TimeoutError):
        # State is single-use. Do not replay a possibly consumed provider code.
        redirect = ("/dz/internal/mcp/connection-unavailable"
                    if callback_url().endswith("/dz/internal/mcp/oauth/callback")
                    else "/internal/mcp/connection-unavailable")
        return RedirectResponse(redirect, status_code=303,
                                headers={"Cache-Control":"no-store","Referrer-Policy":"no-referrer"})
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


@router.get("/connection-unavailable", response_class=HTMLResponse)
async def connection_unavailable(request: Request):
    _enabled()
    await _session(request, changing=False)
    return HTMLResponse(
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Connection unavailable · DragonZpyder</title>'
        '<style>body{font:16px system-ui;background:#19181b;color:#f5f2ed;display:grid;place-items:center;min-height:100vh;margin:0}'
        'main{max-width:420px;padding:28px}a{color:#ffac84}p{line-height:1.5}strong{color:#ff9463}</style>'
        '<main><strong>DZ · DragonZpyder</strong><h1>Connection could not be completed</h1>'
        '<p>The account provider returned to DragonZpyder, but our connection service was unavailable. New access was not confirmed.</p>'
        '<p>Close this window and start a new connection attempt in your original chat, or <a href="/app?panel=connections">return to Apps</a>.</p></main></html>',
        status_code=503, headers={"Cache-Control":"no-store","Referrer-Policy":"no-referrer"})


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
        result=await approve(_manager(request),owner=owner,aid=action_id,
                             approval_digest=payload.approval_digest,authorize=authorize,answers=payload.answers)
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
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
    disconnected = await _manager(request).disconnect(owner, alias)
    if not disconnected:
        raise HTTPException(404, "Unknown connection")
    return {"disconnected": True}
