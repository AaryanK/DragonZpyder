"""Opt-in OAuth resource server for external Personal harness clients.

No cookies, service bearer, model-supplied owner or arbitrary route dispatch.
The registered client must use the exact resource as its token audience.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

import jwt
from fastapi import HTTPException

from identity.http_bridge import _enabled, _identity_db, _issuer
from identity.tokens import SigningIdentity

PATH = "/v2/personal/harness/mcp"
SCOPES = frozenset({
    "harness:discover", "harness:workflows", "harness:files",
    "harness:memory", "harness:apps", "harness:computer", "harness:artifacts",
})


def configuration():
    if os.getenv("DRAGONZPYDER_HARNESS_MCP_ENABLED") != "1":
        raise HTTPException(404, "Not found")
    _enabled()
    issuer = _issuer()
    client_id = os.getenv("DRAGONZPYDER_HARNESS_MCP_CLIENT_ID", "")
    resource = issuer + PATH
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,100}", client_id):
        raise HTTPException(503, "Harness OAuth client not configured")
    return issuer, resource, client_id


def check_resource_parameter(client_id, resource):
    """Allow RFC 8707 resource only for the explicitly registered harness client."""
    _, expected, registered = configuration()
    if client_id != registered or resource != expected:
        raise HTTPException(400, "Invalid OAuth resource")


@dataclass(frozen=True)
class Principal:
    subject: str
    scopes: frozenset[str]
    issued_at: int


def validate_token(token, signer, resource):
    try:
        if not isinstance(token, str) or not 16 <= len(token) <= 8192:
            raise ValueError
        header = jwt.get_unverified_header(token)
        if header.get("typ") != "at+jwt" or header.get("kid") != signer.kid:
            raise ValueError
        key = jwt.PyJWK.from_dict(signer.jwk()).key
        claims = jwt.decode(token, key, algorithms=["RS256"], issuer=signer.issuer,
                            audience=resource, options={"require": [
                                "iss", "aud", "sub", "iat", "nbf", "exp", "jti",
                                "scope", "token_use", "typ"], "strict_aud": True})
        if (claims["token_use"] != "access" or claims["typ"] != "at+jwt"
                or claims["aud"] != resource
                or type(claims["iat"]) is not int or type(claims["exp"]) is not int
                or not 0 < claims["exp"] - claims["iat"] <= 300
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", claims["sub"])):
            raise ValueError
        scopes = frozenset(claims["scope"].split())
        if "harness:discover" not in scopes or not scopes <= SCOPES:
            raise ValueError
        return Principal(claims["sub"], scopes, claims["iat"])
    except (jwt.PyJWTError, ValueError, TypeError, KeyError, AttributeError):
        raise HTTPException(401, "Invalid harness access token") from None


async def authenticate(request):
    issuer, resource, client_id = configuration()
    supplied = request.headers.getlist("authorization")
    if len(supplied) != 1 or not supplied[0].startswith("Bearer "):
        raise HTTPException(401, "Bearer access token required")
    signer = SigningIdentity.from_environment()
    if signer.issuer != issuer:
        raise HTTPException(503, "Issuer unavailable")
    principal = validate_token(supplied[0][7:], signer, resource)
    # Per-call live account and client authorization; no session impersonation.
    async with _identity_db() as db:
        client = await db.fetchrow("""SELECT audience,allowed_scope
            FROM identity_oauth_clients WHERE client_id=$1 AND enabled=TRUE""", client_id)
        unique = await db.fetchval("SELECT count(*) FROM identity_oauth_clients WHERE audience=$1", resource)
        if (unique != 1 or not client or client["audience"] != resource
                or not principal.scopes <= frozenset(client["allowed_scope"].split())):
            raise HTTPException(401, "Harness client authorization revoked")
        row = await db.fetchrow("""SELECT a.status='active' AND a.source_active AS active,
            (SELECT max(s.revoked_at) FROM identity_browser_sessions s
             WHERE s.subject=a.subject) AS revoked_at
            FROM identity_accounts a WHERE a.subject=$1""", principal.subject)
        if not row or not row["active"]:
            raise HTTPException(401, "Account unavailable")
        # Existing credential-reset watermark. Missing required migration fails closed.
        exists = await db.fetchval(
            "SELECT to_regclass('public.identity_credential_revocations') IS NOT NULL")
        if not exists:
            raise HTTPException(503, "Credential revocation storage unavailable")
        watermark = await db.fetchval(
            "SELECT revoked_at FROM public.identity_credential_revocations WHERE subject=$1",
            principal.subject)
        if any(value is not None and value.timestamp() >= principal.issued_at
               for value in (row["revoked_at"], watermark)):
            raise HTTPException(401, "Harness access revoked")
    return principal
