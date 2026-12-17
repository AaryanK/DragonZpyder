import asyncio
import sys
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform.fish_key_budget import budget_approved, verify_fish_budget


def valid():
    return {"key_type":"scoped","effective_scopes":["stt:write"],"spend_limit_reset":"never",
        "spend_limit_usd":"0.50","spend_current_usd":"0.10","spend_remaining_usd":"0.40",
        "spend_limit_exceeded":False}


@pytest.mark.parametrize("change",[
    {"key_type":"classic"},{"effective_scopes":["stt:write","tts:write"]},
    {"effective_scopes":["tts:write"]},{"spend_limit_reset":"monthly"},
    {"spend_limit_usd":"0.51"},{"spend_limit_usd":None},{"spend_remaining_usd":None},
    {"spend_remaining_usd":"NaN"},{"spend_current_usd":"Infinity"},
    {"spend_remaining_usd":"0.41"},{"spend_remaining_usd":"0.01"},
    {"spend_limit_exceeded":True},{"spend_current_usd":"-0.01"}])
def test_bad_budget_is_rejected(change):
    assert not budget_approved({**valid(),**change},"stt:write",Decimal("0.03"))


def test_read_only_admission_no_redirect_or_generation():
    async def run():
        calls=[]
        def handler(req):
            calls.append(req)
            assert req.method=="GET"
            assert str(req.url)=="https://api.fish.audio/apikey/self"
            assert req.headers["authorization"]=="Bearer sk-fish-"+"x"*32
            return httpx.Response(200,json=valid())
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            assert await verify_fish_budget(client,"sk-fish-"+"x"*32,"stt:write",Decimal("0.03"))
        assert len(calls)==1
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _:httpx.Response(302,headers={"location":"https://example.invalid"})),follow_redirects=True) as client:
            assert not await verify_fish_budget(client,"sk-fish-"+"x"*32,"stt:write",Decimal("0.03"))
    asyncio.run(run())
