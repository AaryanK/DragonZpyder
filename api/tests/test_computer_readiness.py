"""Offline regressions for the cold runner's pre-dispatch readiness gate."""
import asyncio

import httpx
import pytest

from agent_platform.computer import ComputerScope, ScopedComputerTransport
from agent_platform.computer_run import ComputerRun, ComputerRunGrant

HOST = "a" * 32


def transport():
    return ScopedComputerTransport(
        base_url="http://computer.railway.internal:3000",
        token="t" * 48, signing_key="k" * 48,
        backend="namespace:" + HOST,
    )


def healthy(host=HOST):
    return {"ok": True, "service": "dragonzpyder-sandbox-runner",
            "protocol": "scoped-v2", "namespace_host_id": host,
            "computer_runtime": True, "computer_template": {"ready": True}}


def test_cold_runner_waits_for_health_without_sending_credentials(monkeypatch):
    requests = []

    def handler(request):
        requests.append(request)
        assert request.method == "GET" and request.url.path == "/health"
        assert "authorization" not in request.headers
        assert "x-operly-signature" not in request.headers
        if len(requests) == 1:
            raise httpx.ConnectError("cold service", request=request)
        if len(requests) == 2:
            return httpx.Response(503)
        return httpx.Response(200, json=healthy())

    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(handler), **kw))
    asyncio.run(transport().wait_until_ready(timeout=5))
    assert len(requests) == 3


def test_wrong_namespace_does_not_pass_health(monkeypatch):
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=healthy("b" * 32))), **kw))
    with pytest.raises(RuntimeError, match="health identity"):
        asyncio.run(transport().wait_until_ready(timeout=5))


def test_health_timeout_is_bounded(monkeypatch):
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(
        transport=httpx.MockTransport(lambda _: httpx.Response(503)), **kw))
    with pytest.raises(TimeoutError, match="before dispatch"):
        asyncio.run(transport().wait_until_ready(timeout=0.05))


@pytest.mark.parametrize("failure", [None, "readiness", "revoked", "dispatch"])
@pytest.mark.parametrize("direct", [False, True])
def test_run_fences_allocation_after_readiness_and_fresh_authority(failure, direct):
    events = []

    class Admission:
        async def reserve(self): events.append("reserve")
        async def mark_dispatched(self): events.append("fence")
        async def allocated(self, _): events.append("allocated")
        async def release_undispatched(self): events.append("release")
        async def finish(self, **_): events.append("finish")

    async def authorize():
        events.append("authorize")
        if failure == "revoked" and "ready" in events:
            raise PermissionError("revoked")

    class Transport:
        backend = "namespace:" + HOST
        personal_files = True
        async def wait_until_ready(self, *, timeout):
            assert 0 < timeout <= 30
            events.append("ready")
            if failure == "readiness":
                raise TimeoutError("not ready")

        async def create(self, **_):
            events.append("create")
            if failure == "dispatch":
                raise httpx.ReadTimeout("response lost")
            return {"id": "sandbox-test"}

        async def execute_authorized(self, **_):
            events.append("execute")
            return {"ok": True, "exit_code": 0}

        async def run_personal_process(self, **_):
            events.append("process")
            if failure == "dispatch":
                raise httpx.ReadTimeout("response lost")
            return {"ok": True, "exit_code": 0}

        async def destroy_authorized(self, *_, **__):
            events.append("destroy")
            return {"destroyed": True}

    async def scenario():
        run = ComputerRun(Transport(), ComputerRunGrant(
            ComputerScope("personal", "owner-test", "request-test")),
            admission=Admission(), authorize=authorize, direct_process=direct)
        if failure is None:
            assert (await run.execute("python.exec", {}))["ok"]
        else:
            with pytest.raises((TimeoutError, PermissionError, httpx.ReadTimeout)):
                await run.execute("python.exec", {})
            # No retry after any uncertainty or revoked authority.
            with pytest.raises(RuntimeError, match="stopped"):
                await run.execute("python.exec", {})
        await run.close()
        if failure in ("readiness", "revoked"):
            assert "fence" not in events and "create" not in events and "process" not in events
            assert events[-1] == "release"
            assert run.failure_code == "computer_preallocation_failed"
        elif failure == "dispatch":
            assert events.count("process" if direct else "create") == 1
            assert "execute" not in events
            assert run.failure_code == "computer_operation_unconfirmed"
        else:
            assert events[:5] == ["authorize", "reserve", "ready", "authorize", "fence"]
            if direct:
                assert events.count("process") == 1 and "create" not in events
                assert events[-1] == "finish" and "destroy" not in events
            else:
                assert events.count("create") == events.count("execute") == 1
                assert events[-2:] == ["destroy", "finish"]

    asyncio.run(scenario())


def test_readiness_telemetry_is_pre_dispatch_not_uncertain_effect():
    from agent_platform.run_telemetry import RunTelemetry
    from admin_evidence import BOUNDARY_EVENTS, FAILED_BOUNDARY_EVENTS, FAILED_WORKFLOW_BOUNDARY_EVENTS

    telemetry = RunTelemetry()
    telemetry.record_boundary("computer_readiness", "failed",
                              duration_ms=20200, error_code="transport_timeout")
    report = telemetry.snapshot(status="incomplete")
    assert report["boundary_events"][0]["stage"] == "computer_readiness"
    detail = report["tool_failure_details"][0]
    assert detail["reason_code"] == "transport_timeout"
    assert detail["stage"] == "admission"
    assert detail["effect_certainty"] == "not_dispatched"
    for query in (BOUNDARY_EVENTS, FAILED_BOUNDARY_EVENTS, FAILED_WORKFLOW_BOUNDARY_EVENTS):
        assert "'computer_readiness'" in query
