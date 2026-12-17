"""Read-only Fish credential and budget admission; no synthesis or recognition."""
from decimal import Decimal, InvalidOperation
import httpx

SELF_URL="https://api.fish.audio/apikey/self"
EVALUATION_CAP=Decimal("0.50")


def budget_approved(info,scope,reserve):
    """Fail closed on missing billing metadata, wide scopes or resettable limits.

    Fish documents settlement-window overshoot. This is an admission check,
    not a claim that provider charges cannot ever exceed the configured cap.
    """
    if not isinstance(info,dict) or info.get("key_type")!="scoped":
        return False
    if scope not in ("stt:write","tts:write"):
        return False
    scopes=info.get("effective_scopes")
    if scopes!=[scope] or info.get("spend_limit_reset")!="never" or info.get("spend_limit_exceeded") is not False:
        return False
    try:
        raw=[info.get(k) for k in ("spend_limit_usd","spend_current_usd","spend_remaining_usd")]
        if any(not isinstance(v,str) or len(v)>64 for v in raw):return False
        limit,spent,remaining=(Decimal(v) for v in raw)
        if not all(v.is_finite() for v in (limit,spent,remaining,reserve)):return False
        return (Decimal("0")<limit<=EVALUATION_CAP and Decimal("0")<=spent<=limit
                and reserve>0 and reserve<=remaining<=limit-spent)
    except (InvalidOperation,ValueError,TypeError):
        return False


async def verify_fish_budget(http,key,scope,reserve):
    if not isinstance(key,str) or len(key)<20:return False
    try:
        response=await http.get(SELF_URL,headers={"Authorization":"Bearer "+key},
            timeout=5,follow_redirects=False)
        if response.status_code!=200 or len(response.content)>16384:return False
        return budget_approved(response.json(),scope,reserve)
    except (httpx.HTTPError,ValueError,TypeError,AttributeError):
        return False
