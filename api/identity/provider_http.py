"""Feature-gated Google/Discord access with explicit Google registration consent.

Legacy login/signup remain strict; opt-in Google access resolves exact provider
subjects, activates eligible pending imports with a fresh receipt, and never
merges accounts by email. Login challenges are persisted, browser bound
and consumed once. Google requires signed ID token and nonce; Discord requires
server-to-server OAuth code exchange and state-bound browser callback.
"""
from __future__ import annotations

import os
import logging
import asyncio
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field, StrictBool

from .http_bridge import _enabled, _identity_db, _issuer
from .provider_challenges import create_provider_challenge, consume_provider_challenge
from .providers import (ProviderProofDenied, verify_google_identity_token,
                        exchange_discord_oauth_code, find_login_account)
from .sessions import create_browser_session
from .native_signup import register_native_google_account
from .profile_avatar import save_google_avatar

router = APIRouter(prefix="/identity/v1/provider", tags=["identity-provider"])
logger = logging.getLogger(__name__)
DISCORD_BROWSER_CALLBACK = "https://dragonzpyder.xyz/dz/identity/v1/provider/discord/callback"


def _origin_check(request: Request) -> None:
    if request.headers.get("origin") != _issuer():
        raise HTTPException(403, "Origin rejected")


def _success(session):
    response = JSONResponse({"authenticated": True}, headers={"Cache-Control": "no-store"})
    response.set_cookie("__Host-dz_identity", session.secret, secure=True,
                        httponly=True, samesite="lax", path="/", max_age=604800)
    response.set_cookie("__Host-dz_csrf", session.csrf, secure=True,
                        httponly=False, samesite="lax", path="/", max_age=604800)
    response.delete_cookie("__Host-dz_provider", secure=True, httponly=True,
                           samesite="lax", path="/")
    return response


@router.post("/{provider}/start", include_in_schema=False)
async def start_provider(provider: str, request: Request):
    _enabled()
    _origin_check(request)
    if provider not in ("google", "discord"):
        raise HTTPException(404, "Unsupported provider")
    async with _identity_db() as conn:
        challenge = await create_provider_challenge(conn, provider=provider)
    data = {"provider": provider, "state": challenge.state}
    if provider == "google":
        if not os.getenv("DRAGONZPYDER_IDENTITY_GOOGLE_CLIENT_ID"):
            raise HTTPException(503, "Google login unavailable")
        data["nonce"] = challenge.nonce
        data["client_id"] = os.getenv("DRAGONZPYDER_IDENTITY_GOOGLE_CLIENT_ID")
    else:
        client_id = os.getenv("DRAGONZPYDER_IDENTITY_DISCORD_CLIENT_ID", "")
        redirect = DISCORD_BROWSER_CALLBACK
        if not client_id or not os.getenv("DRAGONZPYDER_IDENTITY_DISCORD_CLIENT_SECRET") or os.getenv("DRAGONZPYDER_IDENTITY_DISCORD_REDIRECT_URI") != redirect:
            raise HTTPException(503, "Discord login unavailable")
        data["authorization_url"] = "https://discord.com/oauth2/authorize?" + urlencode({
            "client_id": client_id, "redirect_uri": redirect, "response_type": "code",
            "scope": "identify", "state": challenge.state,
        })
    response = JSONResponse(data, headers={"Cache-Control": "no-store"})
    response.set_cookie("__Host-dz_discord_provider" if provider == "discord" else "__Host-dz_provider", challenge.binding, secure=True,
                        httponly=True, samesite="lax", path="/", max_age=300)
    return response


class GoogleComplete(BaseModel):
    state: str = Field(min_length=40, max_length=128)
    credential: str = Field(min_length=1, max_length=8192)
    # New clients disclose and explicitly request account creation if new.
    continue_with_google: StrictBool = False


async def _resolve_google_access(conn, proof):
    """Resolve verified exact Google subjects, with receipted activation of eligible imports."""
    try:
        return await find_login_account(conn, proof)
    except ProviderProofDenied:
        pass
    if proof.provider != "google" or not proof.provider_subject or not proof.verified_email:
        raise ProviderProofDenied("Verified Google identity required")
    pending = await conn.fetchval("""SELECT EXISTS (
        SELECT 1 FROM public.identity_provider_links p
        JOIN public.identity_accounts a ON a.subject=p.subject
        WHERE p.provider='google' AND p.provider_subject=$1
          AND p.source='auth' AND p.login_eligible AND a.status='pending'
          AND a.source_active AND a.identity_origin='operly_import'
          AND a.source_operly_user_id=a.subject)""", proof.provider_subject)
    if pending is True:
        # The owner-installed primitive records fresh proof and the existing
        # individual activation receipt atomically. Until installed, retain
        # the migration route rather than grant unreceipted access.
        installed = await conn.fetchval(
            "SELECT to_regprocedure('public.activate_verified_google_import(text)') IS NOT NULL")
        if not installed:
            return None
        subject = await conn.fetchval(
            "SELECT public.activate_verified_google_import($1::text)",
            proof.provider_subject)
        if not subject:
            raise ProviderProofDenied("Provider authentication rejected")
        return subject
    # Existing disabled/ineligible links and verified-email collisions fail
    # closed inside the existing transactional signup uniqueness checks.
    return await register_native_google_account(conn, proof)


def _migration_required():
    response = JSONResponse({"authenticated": False, "status": "migration_required"},
                            headers={"Cache-Control": "no-store"})
    response.delete_cookie("__Host-dz_provider", secure=True, httponly=True,
                           samesite="lax", path="/")
    return response


async def _google_login_or_signup(payload: GoogleComplete, request: Request, *, register: bool):
    _enabled()
    _origin_check(request)
    stage = "challenge"
    try:
        async with _identity_db() as conn:
            challenge = await consume_provider_challenge(
                conn, provider="google", state=payload.state,
                binding=request.cookies.get("__Host-dz_provider", ""),
            )
        if challenge.nonce is None:
            raise ProviderProofDenied("Google nonce missing")
        stage = "token_verification"
        proof = await asyncio.to_thread(verify_google_identity_token, payload.credential, expected_nonce=challenge.nonce)
        stage = "account_resolution" if payload.continue_with_google else ("account_registration" if register else "account_lookup")
        async with _identity_db() as conn:
            if payload.continue_with_google:
                subject = await _resolve_google_access(conn, proof)
                if subject is None:
                    return _migration_required()
            else:
                subject = (await register_native_google_account(conn, proof)
                           if register else await find_login_account(conn, proof))
            await save_google_avatar(conn, subject, proof)
            session = await create_browser_session(conn, authenticated_subject=subject)
    except ProviderProofDenied:
        logger.warning("Google authentication rejected at stage=%s", stage)
        raise HTTPException(401, "Provider authentication rejected") from None
    return _success(session)


@router.post("/google/complete", include_in_schema=False)
async def complete_google(payload: GoogleComplete, request: Request):
    return await _google_login_or_signup(payload, request, register=False)


@router.post("/google/signup", include_in_schema=False)
async def signup_google(payload: GoogleComplete, request: Request):
    # Explicit new-account intent; an existing email/provider ID is never
    # matched to another account or silently merged by signup.
    return await _google_login_or_signup(payload, request, register=True)


@router.get("/discord/callback", include_in_schema=False)
async def complete_discord(request: Request, code: str = "", state: str = "", error: str = ""):
    _enabled()
    try:
        async with _identity_db() as conn:
            await consume_provider_challenge(
                conn, provider="discord", state=state,
                binding=request.cookies.get("__Host-dz_discord_provider", ""),
            )
        if error:
            raise ProviderProofDenied("Discord authorization denied")
        async with httpx.AsyncClient() as client:
            proof = await exchange_discord_oauth_code(
                client, code=code,
                redirect_uri=DISCORD_BROWSER_CALLBACK,
            )
        async with _identity_db() as conn:
            subject = await find_login_account(conn, proof)
            session = await create_browser_session(conn, authenticated_subject=subject)
    except ProviderProofDenied:
        logger.warning("Discord browser authentication rejected")
        response = RedirectResponse("/login?discord_error=Discord%20authentication%20failed", status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    else:
        response = RedirectResponse("/app", status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        for key, value in _success(session).raw_headers:
            if key == b"set-cookie":
                response.raw_headers.append((key, value))
    response.delete_cookie("__Host-dz_discord_provider", secure=True, httponly=True, samesite="lax", path="/")
    return response
