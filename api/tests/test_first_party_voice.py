"""Retired realtime transport keeps only safe hangup and expiry cleanup."""
import asyncio
import httpx
from agent_platform import first_party_voice as voice

def test_realtime_router_is_teardown_only():
    assert [r.path for r in voice.router.routes] == ["/v2/personal/voice/{session_id}/end"]

def test_hangup_uses_fixed_provider_and_idempotent_not_found():
    requests=[]
    def handle(request):
        requests.append(request)
        return httpx.Response(404)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            assert await voice._hangup(client,"test-only","rtc_1")
            assert not await voice._hangup(client,"test-only","../bad")
    asyncio.run(run())
    assert len(requests)==1
    assert str(requests[0].url)=="https://api.openai.com/v1/realtime/calls/rtc_1/hangup"
