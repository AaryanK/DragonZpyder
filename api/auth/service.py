"""Private service and administrator bearer authentication.

These checks resolve an operator-issued service secret or a separate admin
secret. They do not resolve browser users, OIDC grants or delegated workflow
authority. The caller must apply the existing endpoint-specific policy.
"""
from __future__ import annotations

import hmac
import json
import os
import re

from fastapi import Request


def caller_identity(request: Request) -> str | None:
    """Derive the app ID from an operator-issued secret, never a browser header."""
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        return None
    bearer = header[7:]
    # A separately rotated token authenticates only the private agent
    # inference protocol. Do not grant provider, admin or legacy API access.
    dedicated_agent = os.getenv("DRAGONZPYDER_AGENT_GATEWAY_SERVICE_TOKEN", "")
    if (request.url.path.startswith("/internal/agent/v1/")
            and os.getenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED") == "1"
            and len(dedicated_agent) >= 40
            and hmac.compare_digest(bearer, dedicated_agent)):
        return "agent-runtime"
    legacy = os.getenv("DRAGONZPYDER_RUNTIME_TOKEN", "")
    if len(legacy) >= 32 and hmac.compare_digest(bearer, legacy):
        return "legacy"
    try:
        keys = json.loads(os.getenv("DRAGONZPYDER_APP_KEYS_JSON", "{}"))
    except ValueError:
        return None
    if not isinstance(keys, dict):
        return None
    for app_id, token in keys.items():
        if (isinstance(app_id, str) and re.fullmatch(r"[a-z0-9_-]{2,60}", app_id)
                and isinstance(token, str) and len(token) >= 32
                and hmac.compare_digest(bearer, token)):
            return app_id
    return None


def admin_authorized(request: Request) -> bool:
    secret = os.getenv("DRAGONZPYDER_ADMIN_TOKEN", "")
    header = request.headers.get("authorization", "")
    return (len(secret) >= 40 and header.startswith("Bearer ") and
            hmac.compare_digest(header[7:], secret))
