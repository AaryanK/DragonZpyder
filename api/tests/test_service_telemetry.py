"""Service journal boundary tests, with no external calls or private payloads."""
import asyncio
import hashlib
import hmac
import time
from uuid import uuid4
import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from observability import ServiceJournalProcessor
import service_telemetry as st


def test_verified_parent_bound_to_exact_path_and_secret(monkeypatch):
    secret="s"*48
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN",secret)
    parent="00-"+uuid4().hex+"-"+uuid4().hex[:16]+"-01"
    stamp=str(int(time.time()))
    path="/v2/personal/chat"
    proof=hmac.new(secret.encode(),f"dz-edge-v1\n{stamp}\nPOST\n{path}\n{parent}".encode(),hashlib.sha256).hexdigest()
    headers={"traceparent":parent,"x-dz-trace-time":stamp,"x-dz-trace-proof":proof}
    assert st.verified_parent(headers,"POST",path)==parent
    assert st.verified_parent(headers,"GET",path) is None
    assert st.verified_parent(headers,"POST",path+"/other") is None
    assert st.verified_parent({"traceparent":parent},"POST",path) is None


def test_metadata_only_and_service_auth_boundaries():
    item=st.event("api",uuid4().hex,uuid4().hex[:16],None,"personal.request.execute","attempted",origin_request_id=uuid4())
    assert st.normalize(item,"api")[10] is not None
    with pytest.raises(ValueError):st.normalize({**item,"payload":"private"},"api")
    with pytest.raises(ValueError):st.normalize({**item,"service":"web"},"web")
    with pytest.raises(ValueError):st.normalize({**item,"duration_ms":float("inf")},"api")
    worker=st.event("worker",uuid4().hex,uuid4().hex[:16],None,"worker.agent","started",origin_request_id=uuid4())
    with pytest.raises(ValueError):st.normalize(worker,"worker")


def test_actual_otel_span_and_checkpoint(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    rows=[]
    monkeypatch.setattr(st,"enqueue",rows.append)
    provider=TracerProvider(sampler=ALWAYS_ON)
    provider.add_span_processor(ServiceJournalProcessor("api"))
    tracer=provider.get_tracer("test")
    with tracer.start_as_current_span("personal.request.execute") as span:
        ctx=span.get_span_context()
        st.checkpoint("personal.request.execute","attempted",origin_request_id=uuid4())
        with tracer.start_as_current_span("artifact.read"):
            pass
    assert [r["stage"] for r in rows]==["started","attempted","started","finished","finished"]
    assert rows[0]["span_id"]==rows[1]["span_id"]==f"{ctx.span_id:016x}"
    assert rows[2]["parent_span_id"]==rows[0]["span_id"]
    assert all(r["trace_id"]==f"{ctx.trace_id:032x}" for r in rows)
    for row in rows:st.normalize(row,"api")
    provider.shutdown()


def test_asgi_stream_observations(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    rows=[]
    monkeypatch.setattr(st,"enqueue",rows.append)
    provider=TracerProvider(sampler=ALWAYS_ON)
    provider.add_span_processor(ServiceJournalProcessor("api"))
    monkeypatch.setattr(trace,"get_tracer",provider.get_tracer)
    async def app(scope,receive,send):
        await send({"type":"http.response.start","status":200,"headers":[]})
        await send({"type":"http.response.body","body":b"private","more_body":True})
        await send({"type":"http.response.body","body":b"","more_body":False})
    async def send(message):pass
    async def receive():return {"type":"http.request"}
    asyncio.run(st.ServiceTraceMiddleware(app)({"type":"http","path":"/v2/personal/chat","method":"POST","headers":[]},receive,send))
    assert [r["stage"] for r in rows]==["started","headers","first_body","finished","finished"]
    assert len({r["trace_id"] for r in rows})==1
    assert "private" not in str(rows)
    provider.shutdown()
