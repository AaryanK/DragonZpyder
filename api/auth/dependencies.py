"""Canonical first-party browser request authentication boundary.

This module does not authenticate service bearers, OIDC access tokens, or
delegated workflow grants. Those are separate trust domains.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from identity.http_bridge import _enabled as _identity_enabled, _identity_db, _issuer
from identity.sessions import SessionDenied, resolve_browser_session

from .principal import UserPrincipal


async def resolve_browser_principal(
    request: Request,
    *,
    changing: bool,
    db_factory=None,
    issuer_resolver=None,
    session_resolver=None,
    denial_detail: str = "Active DragonZpyder session required",
) -> UserPrincipal:
    """Validate an existing browser session and return its authenticated subject.

    Callers must enforce their surface-specific readiness gates before calling.
    State-changing requests require the configured Origin and session-bound CSRF.
    Optional adapters are trusted in-process compatibility seams, never HTTP
    inputs. Preserve session denial as HTTP 401 and Origin rejection as 403;
    infrastructure failures propagate without becoming authentication success.
    """
    database = _identity_db if db_factory is None else db_factory
    issuer = _issuer if issuer_resolver is None else issuer_resolver
    resolver = resolve_browser_session if session_resolver is None else session_resolver
    if changing:
        expected = issuer()
        if not expected or request.headers.get("origin") != expected:
            raise HTTPException(403, "Origin rejected")
    secret = request.cookies.get("__Host-dz_identity", "")
    csrf = request.headers.get("x-dz-csrf", "") if changing else None
    try:
        async with database() as conn:
            subject = await resolver(
                conn, secret=secret, csrf=csrf, require_csrf=changing,
            )
    except SessionDenied:
        raise HTTPException(401, denial_detail) from None
    principal = UserPrincipal(subject=subject)
    # This is only a request-local marker, never additional authentication.
    from agent_platform.native_api_events import record_authenticated_owner
    record_authenticated_owner(request, principal.subject)
    return principal


async def require_user(request: Request) -> UserPrincipal:
    """FastAPI dependency for new first-party browser-authenticated endpoints.

    Applies the identity HTTP readiness/production gate and requires mutation
    protection for methods other than GET, HEAD and OPTIONS. Safe-method routes
    must not mutate state. Domain readiness and resource authorization remain
    the responsibility of the endpoint/service.
    """
    _identity_enabled()
    return await resolve_browser_principal(
        request, changing=request.method.upper() not in {"GET", "HEAD", "OPTIONS"},
    )


CurrentUser = Annotated[UserPrincipal, Depends(require_user)]
