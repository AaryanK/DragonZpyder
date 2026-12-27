"""Web-owned trace IDs, stream checkpoints, and signed private handoff."""
import asyncio
from backend import telemetry as t


def test_signed_edge_and_stream(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN","s"*48)
    rows=[]
    original=t.emit
    def capture(*args,**kwargs):
        original(*args,**kwargs)
        rows.append(t._queue.pop())
    monkeypatch.setattr(t,"emit",capture)
    async def app(scope,receive,send):
        headers=t.signed_headers("POST","/v2/personal/chat")
        assert headers["traceparent"]!="untrusted"
        assert len(headers["x-dz-trace-proof"])==64
        await send({"type":"http.response.start","status":200,"headers":[]})
        await send({"type":"http.response.body","body":b"private","more_body":True})
        await send({"type":"http.response.body","body":b"","more_body":False})
    async def send(message):pass
    async def receive():return {"type":"http.request"}
    asyncio.run(t.EdgeTraceMiddleware(app)({"type":"http","path":"/dz/v2/personal/chat","headers":[(b"traceparent",b"untrusted")]},receive,send))
    assert [r["stage"] for r in rows]==["started","headers","first_body","finished"]
    assert len({r["trace_id"] for r in rows})==1
    assert "private" not in str(rows)
    assert t.signed_headers("POST","/v2/personal/chat")=={}
