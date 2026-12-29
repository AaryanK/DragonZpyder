"""Offline regressions for the cold runner's pre-dispatch readiness gate."""
import asyncio

import httpx
import pytest

from agent_platform.computer import ComputerScope, ScopedComputerTransport, COMPUTER_READINESS_MAX_SECONDS
from agent_platform.computer_run import ComputerRun, ComputerRunGrant, readiness_progress_reporter

def test_computer_contract_compatibility_and_direct_consumers():
    from agent_platform import computer_contract, computer_run, computer_artifacts, computer_filesystem, media_composition

    assert computer_run._path is computer_artifacts._path is media_composition._path is computer_contract.workspace_path
    assert computer_run.computer_receipt_error_code is computer_artifacts.computer_receipt_error_code is computer_filesystem.computer_receipt_error_code is computer_contract.computer_receipt_error_code
    assert computer_run.ComputerReceiptFailure is computer_artifacts.ComputerReceiptFailure is computer_contract.ComputerReceiptFailure

    # New signed runtime outcomes must reach every consumer through one contract.
    for classify in (computer_run.computer_receipt_error_code,
                     computer_artifacts.computer_receipt_error_code,
                     computer_filesystem.computer_receipt_error_code):
        for reason in ("output_limit", "launch_failed"):
            assert classify({"ok": True, "exit_code": None, "failure_reason": reason},
                            operation="terminal.exec") == "computer_" + reason
        for cancelled, cleaned in ((True, True), (True, False), (False, True), (False, False)):
            expected = "computer_shell_cancelled" if cancelled and cleaned else "computer_operation_unconfirmed"
            assert classify({"ok": False, "error_type": "HelperCancelled", "cancelled": cancelled,
                             "cleanup_confirmed": cleaned}, operation="terminal.exec") == expected
        assert classify({"ok": False, "error_type": "HelperCancelled"},
                        operation="terminal.exec") == "computer_operation_unconfirmed"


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
            assert 0 < timeout <= COMPUTER_READINESS_MAX_SECONDS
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
            assert run.readiness_timed_out is (failure=="readiness")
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


def test_exact_physical_workspace_path_alias_and_no_alternate_lookup():
    from langchain_core.tools import ToolException
    from agent_platform.computer_run import _path

    assert _path("nested/report.txt") == "nested/report.txt"
    assert _path("/workspace/work/nested/report.txt") == "nested/report.txt"
    assert _path("/workspace/work") == "."
    # A directory named work inside the real workspace is not stripped.
    assert _path("work/report.txt") == "work/report.txt"
    for value in ("/etc/passwd", "/workspace/private.txt", "/workspace/workspaces/x",
                  "/workspace/work/../private.txt", "../private.txt", "a/../b",
                  "a\\b", "a\x00b", " file.txt"):
        with pytest.raises(ToolException):
            _path(value)


def test_returned_computer_failure_records_safe_code_and_log_correlation(caplog):
    import json
    from uuid import uuid4
    from agent_platform.inference_telemetry import origin_context, operation_context
    from agent_platform.run_telemetry import RunTelemetry, safe_tool_error_code
    from agent_platform.computer_run import computer_receipt_error_code
    from langchain_core.messages import ToolMessage

    class Runner:
        def __init__(self): self.calls = []
        async def create(self, **kwargs): return {"id":"synthetic-test"}
        async def execute_authorized(self, *, tool_id, args, **kwargs):
            self.calls.append((tool_id,args))
            if tool_id == "artifact.export":
                return {"ok":False,"error_type":"FileNotFoundError","error":"SECRET_FILE_TEXT"}
            if tool_id == "terminal.exec":
                return {"ok":True,"exit_code":1,"process_returncode":1,
                        "failure_reason":"nonzero_exit","failure_category":"unclassified_nonzero",
                        "stderr":"SECRET_COMMAND_OUTPUT","termination_signal":None}
            return {"ok":True,"exit_code":0,"stdout":"SECRET_STDOUT"}
        async def destroy_authorized(self,*args,**kwargs): return {"destroyed":True}

    async def scenario():
        runner = Runner()
        run = ComputerRun(runner,ComputerRunGrant(ComputerScope("personal","owner-fixture","session-fixture")))
        run.telemetry = RunTelemetry()
        request_id = uuid4()
        origin = origin_context.set(("private-owner",str(request_id),None))
        operation = operation_context.set("a"*32)
        try:
            await run.execute("artifact.export", {"path":"private-name.txt"})
            await run.execute("terminal.exec", {"command":"SECRET_COMMAND","cwd":"."})
            await run.execute("python.exec", {"code":"print(1)"})
            assert await run.close()
        finally:
            operation_context.reset(operation)
            origin_context.reset(origin)
        report = run.telemetry.snapshot(status="incomplete")
        outcomes = [e for e in report["boundary_events"] if e["stage"] == "computer_execute"]
        assert [(e["outcome"],e["error_code"]) for e in outcomes] == [
            ("failed","filesystem_not_found"),("failed","computer_nonzero_exit"),("returned",None)]
        assert [e["operation_id"] for e in outcomes] == ["a"*32]*3
        rows = [json.loads(r.getMessage().split("DZ_COMPUTER_DIAGNOSTIC ",1)[1])
                for r in caplog.records if "DZ_COMPUTER_DIAGNOSTIC " in r.getMessage()]
        assert len(rows) == 2 and all(r["request_id"] == str(request_id) and r["operation_id"] == "a"*32 for r in rows)
        assert rows[0]["path_class"] == "workspace_relative" and rows[0]["path_depth"] == 1
        assert rows[1]["exit_code"] == 1 and rows[1]["termination_signal"] is None
        assert len(runner.calls) == 3  # no replay or implicit alternate path probe
        assert all(secret not in caplog.text for secret in
                   ("SECRET_COMMAND","SECRET_FILE_TEXT","SECRET_STDOUT","private-name.txt","private-owner"))

    asyncio.run(scenario())
    assert computer_receipt_error_code(
        {"ok":True,"exit_code":0,"failure_reason":"nonzero_exit","stdout":"FileNotFoundError"},
        operation="python.exec") is None
    assert computer_receipt_error_code(
        {"ok":False,"error_type":"SECRET_PROVIDER_ERROR"},operation="artifact.export") == "computer_operation_unconfirmed"


def test_artifact_export_failure_retains_reason_but_only_exact_readback_can_pass():
    import base64, hashlib, json
    from contextlib import asynccontextmanager
    from uuid import uuid4
    from agent_platform.computer_artifacts import ComputerArtifacts, computer_artifact_tools, verify_bytes
    from agent_platform.artifacts import MAX_BYTES
    from agent_platform.run_telemetry import safe_tool_error_code
    from agent_platform.computer_run import ComputerReceiptFailure

    class Runner:
        def __init__(self): self.calls=[]
        async def create(self, **kwargs): return {"id":"fixture"}
        async def execute_authorized(self,*,tool_id,args,**kwargs):
            self.calls.append((tool_id,args))
            return {"ok":False,"error_type":"FileNotFoundError","error":"sensitive raw provider message"}
        async def destroy_authorized(self,*args,**kwargs): return {"destroyed":True}

    @asynccontextmanager
    async def no_db():
        raise AssertionError("No storage mutation on an unconfirmed export")
        yield

    async def scenario():
        runner=Runner()
        run=ComputerRun(runner,ComputerRunGrant(ComputerScope("personal","owner-test","fixture-test")))
        binding=ComputerArtifacts(run=run,db_factory=no_db,owner="owner-test",run_id=uuid4(),allowed_ids=[])
        publish=next(t for t in computer_artifact_tools(binding) if t.name=="computer_publish_file")
        response=await publish.ainvoke({"type":"tool_call","id":"fixture",
            "name":"computer_publish_file","args":{"path":"/workspace/work/nested/report.txt","filename":"report.txt","content_type":"text/plain"}})
        assert response.status=="error"
        assert safe_tool_error_code(response)=="filesystem_not_found"
        import json
        missing=json.loads(response.content)
        assert missing["artifact_published"] is False
        assert "Do not repeat the same missing export" in missing["message"]
        assert "sensitive" not in response.content
        assert runner.calls == [("artifact.export",{"path":"nested/report.txt","max_bytes":MAX_BYTES})]
        assert await run.close()
    asyncio.run(scenario())

    data=b"exact\n"
    packet={"ok":True,"path":"nested/report.txt","size_bytes":len(data),
            "content_base64":base64.b64encode(data).decode(),"sha256":hashlib.sha256(data).hexdigest()}
    assert verify_bytes(packet,path="nested/report.txt")==data
    with pytest.raises(ValueError):
        verify_bytes(packet,path="work/nested/report.txt")
    with pytest.raises(ComputerReceiptFailure, match="filesystem_not_found"):
        verify_bytes({"ok":False,"error_type":"FileNotFoundError"},path="nested/report.txt")


def test_virtual_filesystem_missing_file_uses_fixed_error_prefix():
    from agent_platform.computer_filesystem import ComputerFilesystem

    class FixtureRun:
        failure_code=None
        async def execute(self, operation, args):
            return {"ok":False,"error_type":"FileNotFoundError","error":"private payload"}
    async def run():
        result=await ComputerFilesystem(FixtureRun()).aread("/workspace/nested/report.txt")
        assert result.error.startswith("File not found")
        assert "private payload" not in result.error
    asyncio.run(run())


@pytest.mark.parametrize("ready_at", [37, None])
def test_cold_probe_late_ready_and_hard_cap_without_wall_clock_wait(monkeypatch,ready_at):
    from types import SimpleNamespace
    from agent_platform import computer as module
    elapsed=0
    requests=[]
    async def sleep(seconds):
        nonlocal elapsed
        elapsed+=seconds
    monkeypatch.setattr(module,"time",SimpleNamespace(monotonic=lambda:elapsed))
    monkeypatch.setattr(module,"asyncio",SimpleNamespace(wait_for=asyncio.wait_for,sleep=sleep))
    def handler(request):
        requests.append(request)
        assert request.method=="GET" and request.url.path=="/health"
        assert "authorization" not in request.headers and "x-operly-signature" not in request.headers
        return httpx.Response(200,json=healthy()) if ready_at is not None and elapsed>=ready_at else httpx.Response(503)
    original=httpx.AsyncClient
    monkeypatch.setattr(httpx,"AsyncClient",lambda **kw: original(transport=httpx.MockTransport(handler),**kw))
    if ready_at is not None:
        asyncio.run(transport().wait_until_ready(timeout=180))
        assert elapsed==37 and len(requests)==38
    else:
        with pytest.raises(TimeoutError,match="before dispatch"):
            asyncio.run(transport().wait_until_ready(timeout=180))
        assert elapsed==COMPUTER_READINESS_MAX_SECONDS==75 and len(requests)==75


def test_readiness_respects_grant_and_cancellation_no_dispatch():
    events=[]
    seen=asyncio.Event()
    class Admission:
        async def reserve(self): events.append("reserve")
        async def mark_dispatched(self): events.append("dispatch")
        async def release_undispatched(self): events.append("release")
    class Transport:
        backend="namespace:"+HOST
        async def wait_until_ready(self,*,timeout):
            assert 0<timeout<=45 # 60-second existing grant minus 15s headroom
            seen.set()
            await asyncio.Event().wait()
        async def create(self,**kwargs):
            raise AssertionError("No signed allocation after cancellation")
    async def authorize():
        events.append("authorize")
    async def scenario():
        run=ComputerRun(Transport(),ComputerRunGrant(ComputerScope("personal","owner","request"),deadline_seconds=60),
                        admission=Admission(),authorize=authorize)
        run.readiness_progress=lambda state: events.append(state)
        task=asyncio.create_task(run.execute("python.exec",{}))
        await seen.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert run.failure_code=="computer_preallocation_failed"
        assert run.readiness_timed_out is False
        with pytest.raises(RuntimeError,match="stopped"):
            await run.execute("python.exec",{})
        await run.close()
        assert events==["authorize","reserve","checking","release"]
    asyncio.run(scenario())

def test_progress_deduplicates_warm_checks_per_request():
    events = []
    announce = readiness_progress_reporter(events.append)
    for state in ("checking", "checking", "ready", "checking", "ready", "unknown"):
        announce(state)
    assert events == [
        {"type": "phase", "message": "Starting Computer…"},
        {"type": "phase", "message": "Computer ready"},
    ]
    # Another request uses an independent reporter.
    readiness_progress_reporter(events.append)("checking")
    assert events[-1] == {"type": "phase", "message": "Starting Computer…"}

@pytest.mark.parametrize("tamper",[False,True])
def test_resource_snapshot_requires_nonce_bound_receipt(monkeypatch,tamper):
    from uuid import uuid4
    import base64,json
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    import service_telemetry as st
    import observability
    t=transport()
    provider=TracerProvider()
    monkeypatch.setattr(trace,"get_tracer",provider.get_tracer)
    rows=[];snapshots=[]
    monkeypatch.setattr(st,"enqueue",rows.append)
    monkeypatch.setattr(st,"enqueue_computer_health",snapshots.append)
    def handler(request):
        nonce=request.headers["x-operly-nonce"]
        parent=request.headers["traceparent"]
        body=b'{"ok":true}'
        receipt=".".join([parent[3:35],parent[36:52],uuid4().hex[:16],"operation","10","",""])
        encoded=base64.urlsafe_b64encode(json.dumps({"synthetic":True}).encode()).decode().rstrip("=")
        proof=t._signature(("dz-runner-resources-v1\n"+nonce+"\n200\n"+receipt+"\n"+encoded).encode())
        return httpx.Response(200,content=body,headers={
            "X-Operly-Signature":t._signature((nonce+"\n200\n").encode()+body),
            "X-DZ-Runner-Trace":receipt,"X-DZ-Runner-Trace-Proof":t._signature(("dz-runner-trace-v1\n"+nonce+"\n200\n"+receipt).encode()),
            "X-DZ-Runner-Resources":encoded,"X-DZ-Runner-Resources-Proof":"0"*64 if tamper else proof})
    original=httpx.AsyncClient
    monkeypatch.setattr(httpx,"AsyncClient",lambda **kw:original(transport=httpx.MockTransport(handler),**kw))
    async def run():
        with observability.operation_span("personal.request.execute"):
            assert await t._call("POST","/v2/computer/process",{})=={"ok":True}
    asyncio.run(run())
    assert len(rows)==1 and rows[0]["service"]=="computer"
    assert snapshots==([] if tamper else [{"synthetic":True}])
    provider.shutdown()


def test_parallel_personal_shells_keep_independent_leases_and_wait_for_cleanup():
    from uuid import uuid4
    async def scenario():
        started, leases, released = [], [], []
        unblock = asyncio.Event()
        all_started = asyncio.Event()
        class Transport:
            personal_files = True
            backend = "namespace:" + HOST
            async def run_personal_process(self, *, scope, tool_id, args):
                started.append((scope.principal_id, scope.client_session_id, args["shell_id"]))
                if len(started) == 5:
                    all_started.set()
                await unblock.wait()
                return {"ok": True, "exit_code": 0, "shell_id": args["shell_id"], "stdout": "done"}
        class Admission:
            def __init__(self, scope): self.scope = scope
            async def reserve(self): leases.append(self.scope.client_session_id)
            async def finish(self, **kwargs):
                assert kwargs["confirmed"]
                released.append(self.scope.client_session_id)
        async def authorize(): pass
        run = ComputerRun(Transport(), ComputerRunGrant(ComputerScope("personal","owner-fixture","run-fixture"), max_calls=6),
                          authorize=authorize, operation_admission_factory=lambda scope, _: Admission(scope), parallel_personal_shells=5)
        ids = [str(uuid4()) for _ in range(5)]
        jobs = [asyncio.create_task(run.execute("terminal.exec", {"command":"printf okay", "shell_id": sid})) for sid in ids]
        await asyncio.wait_for(all_started.wait(), 2)
        assert len(set(leases)) == 5 and not released
        assert {x[0] for x in started} == {"owner-fixture"}
        assert {x[2] for x in started} == set(ids)
        with pytest.raises(RuntimeError, match="capacity"):
            await run.execute("terminal.exec", {"command":"printf duplicate", "shell_id": ids[0]})
        with pytest.raises(RuntimeError, match="Wait"):
            await run.execute("files.write", {"path":"x", "content":"x"})
        closing = asyncio.create_task(run.close())
        await asyncio.sleep(0)
        assert not closing.done()
        unblock.set()
        results = await asyncio.gather(*jobs)
        assert [item["shell_id"] for item in results] == ids
        assert await closing
        assert set(released) == set(leases)
    asyncio.run(scenario())


def test_output_and_launch_failures_are_not_successful_or_missing_receipts():
    from agent_platform.computer_run import computer_receipt_error_code
    assert computer_receipt_error_code({"ok":True,"exit_code":None,"failure_reason":"output_limit"},operation="terminal.exec") == "computer_output_limit"
    assert computer_receipt_error_code({"ok":True,"exit_code":None,"failure_reason":"launch_failed"},operation="terminal.exec") == "computer_launch_failed"
    assert computer_receipt_error_code({"ok":True,"exit_code":0,"stdout":"output_limit"},operation="terminal.exec") is None


def test_named_shell_cancellation_only_targets_exact_admitted_child_scope():
    from uuid import uuid4
    async def scenario():
        started, releases, cancel_calls={}, {}, []
        class Transport:
            personal_files=True
            backend="namespace:"+HOST
            async def run_personal_process(self,*,scope,tool_id,args):
                started[args["shell_id"]]=scope
                event=asyncio.Event();releases[args["shell_id"]]=event
                await event.wait()
                if cancel_calls and scope==cancel_calls[0][0]:
                    return {"ok":False,"error_type":"HelperCancelled","cancelled":True,"cleanup_confirmed":True}
                return {"ok":True,"exit_code":0,"stdout":"peer-finished"}
            async def cancel_personal_shell(self,*,scope,shell_id):
                assert started[shell_id]==scope
                cancel_calls.append((scope,shell_id))
                releases[shell_id].set()
                return {"state":"cancelled","cancelled":True,"cleanup_confirmed":True,"execution_id":str(uuid4())}
        class Admission:
            async def reserve(self): pass
            async def finish(self,**kwargs): assert kwargs["confirmed"]
        async def authorize(): pass
        run=ComputerRun(Transport(),ComputerRunGrant(ComputerScope("personal","owner-fixture","run-fixture"),max_calls=3),
            authorize=authorize,operation_admission_factory=lambda *_: Admission(),parallel_personal_shells=2)
        a,b,c=[str(uuid4()) for _ in range(3)]
        first=asyncio.create_task(run.execute("terminal.exec",{"command":"sleep 30","shell_id":a}))
        peer=asyncio.create_task(run.execute("terminal.exec",{"command":"printf okay","shell_id":b}))
        for _ in range(100):
            if len(started)==2: break
            await asyncio.sleep(.001)
        assert len(started)==2
        assert (await run.cancel_shell(c))["state"]=="not_active"
        assert not cancel_calls
        assert (await run.cancel_shell(a))["state"]=="cancelled"
        assert (await first)["error_type"]=="HelperCancelled"
        assert len(cancel_calls)==1
        assert cancel_calls[0][0].principal_id=="owner-fixture"
        assert cancel_calls[0][0].client_session_id!=run.scope.client_session_id
        assert not peer.done()
        releases[b].set()
        assert (await peer)["stdout"]=="peer-finished"
        assert await run.close()
    asyncio.run(scenario())


def test_signed_shell_cancel_adapter_rejects_inconsistent_receipts(monkeypatch):
    from uuid import uuid4
    monkeypatch.setenv("DRAGONZPYDER_COMPUTER_PERSISTENT_FILES_ENABLED","1")
    runner=transport()
    scope=ComputerScope("personal","owner-fixture","execution-fixture")
    shell_id=str(uuid4())
    reply={"state":"cancelled","cancelled":True,"cleanup_confirmed":True,"execution_id":str(uuid4())}
    calls=[]
    async def call(method,path,payload,timeout):
        from agent_platform.computer import namespace_allocation_id
        assert method=="POST" and path==f"/v2/computer/sessions/{namespace_allocation_id(scope, runner.backend)}/cancel-shell"
        assert payload=={"scope":scope.wire(),"shell_id":shell_id}
        calls.append(path)
        return dict(reply)
    monkeypatch.setattr(runner,"_call",call)
    assert asyncio.run(runner.cancel_personal_shell(scope=scope,shell_id=shell_id))["cancelled"]
    reply["cleanup_confirmed"]=False
    with pytest.raises(RuntimeError,match="inconsistent"):
        asyncio.run(runner.cancel_personal_shell(scope=scope,shell_id=shell_id))
    with pytest.raises(ValueError):
        asyncio.run(runner.cancel_personal_shell(scope=scope,shell_id="other-scope"))
    assert len(calls)==2
