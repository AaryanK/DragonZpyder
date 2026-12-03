"""Fail-closed, provider-enforced key limits for staging and native workflows.

Provider key ceilings are aggregate allowances, separate from immutable
per-objective atomic reservations. No missing or resetting key cap is approved.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import os
import asyncio
import httpx

MAX_STAGING_TOTAL_USD = Decimal("0.50")
# Operator-approved lifetime key ceiling, 2026-11-28; not a per-job cap.
MAX_PRODUCTION_TOTAL_USD = Decimal("3.00")


def parent_key_ceiling() -> Decimal:
    """Only explicit production can use the approved production allowance."""
    if os.getenv("RAILWAY_ENVIRONMENT_NAME") == "production":
        return MAX_PRODUCTION_TOTAL_USD
    return MAX_STAGING_TOTAL_USD


def workflow_key_ceiling() -> Decimal | None:
    """Production parent jobs use the existing finite provider key allowance.

    This does not increase or create an OpenRouter key limit. Staging and
    unrelated provider consumers retain their existing explicit ceilings.
    """
    return None if os.getenv("RAILWAY_ENVIRONMENT_NAME")=="production" else MAX_STAGING_TOTAL_USD


def _dollar(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        return None
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return amount if amount.is_finite() and amount >= 0 else None


def evaluate_key_budget(payload: object, *, max_total: Decimal | None = MAX_STAGING_TOTAL_USD) -> dict:
    """Treat missing, resettable or larger key caps as NOT approved."""
    def denied(reason: str) -> dict:
        return {"approved": False, "reason": reason}

    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        return denied("invalid_provider_budget_response")
    data = payload["data"]
    cap = _dollar(data.get("limit"))
    remaining = _dollar(data.get("limit_remaining"))
    if cap is None or cap <= 0:
        return denied("key_has_no_verified_hard_cap")
    if max_total is None and os.getenv("RAILWAY_ENVIRONMENT_NAME")!="production":
        return denied("invalid_operator_budget")
    if max_total is not None and max_total not in (MAX_STAGING_TOTAL_USD, MAX_PRODUCTION_TOTAL_USD):
        return denied("invalid_operator_budget")
    if max_total is not None and cap > max_total:
        return denied("key_hard_cap_exceeds_approved_total")
    # A resetting key could exceed the approved lifetime total.
    if data.get("limit_reset") is not None:
        return denied("resettable_key_cap_not_permitted")
    if remaining is None or remaining > cap:
        return denied("invalid_remaining_budget")
    if remaining <= 0:
        return denied("key_budget_exhausted")
    return {
        "approved": True,
        "reason": "hard_nonresetting_key_cap_verified",
        "limit_usd": str(cap),
        "remaining_usd": str(remaining),
    }


async def verify_key_budget(client: httpx.AsyncClient, key: str, *,
                            max_total: Decimal | None = MAX_STAGING_TOTAL_USD) -> dict:
    if not isinstance(key, str) or len(key) < 20:
        return {"approved": False, "reason": "provider_key_unavailable"}
    # This is a read-only credential check, not a paid generation. Retry
    # transient transport/5xx errors once. Never retry credential rejection.
    for attempt in range(2):
        try:
            response = await client.get("https://openrouter.ai/api/v1/key",
                headers={"Authorization": "Bearer " + key},timeout=5,
                follow_redirects=False)
            if response.status_code==200:
                return evaluate_key_budget(response.json(), max_total=max_total)
            if response.status_code in (401,403):
                return {"approved":False,"reason":"provider_key_rejected"}
            if response.status_code==429:
                return {"approved":False,"reason":"provider_budget_rate_limited"}
            if response.status_code<500:
                return {"approved":False,"reason":"provider_budget_http_rejected"}
        except (httpx.HTTPError,ValueError,TypeError):
            pass
        if attempt==0:
            await asyncio.sleep(.25)
    return {"approved":False,"reason":"provider_budget_lookup_failed"}
