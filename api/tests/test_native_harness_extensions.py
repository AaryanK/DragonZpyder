"""Offline tests for the new native harness surfaces, never live acceptance."""
import asyncio
import base64
from contextlib import asynccontextmanager
from types import SimpleNamespace
from uuid import uuid4,uuid5
import pytest
from fastapi import HTTPException


def test_reviewed_media_policy_rejects_remote_urls_and_wrong_modalities(monkeypatch):
    from agent_platform.media_policy import validate_media_payload
    monkeypatch.setenv("DRAGONZPYDER_AGENT_VISION_MODEL","test/vision")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_IMAGE_MODEL","test/image")
    raw=b"\x89PNG\r\n\x1a\n"+b"x"*32
    data="data:image/png;base64,"+base64.b64encode(raw).decode()
    payload={"model":"test/vision","messages":[{"role":"user","content":[
        {"type":"text","text":"Describe"},
        {"type":"image_url","image_url":{"url":data}}]}],"max_tokens":768}
    assert validate_media_payload("/chat/completions",payload)=="vision"
    payload["messages"][0]["content"][1]["image_url"]["url"]="https://example.com/private"
    with pytest.raises(ValueError):validate_media_payload("/chat/completions",payload)
    with pytest.raises(ValueError):validate_media_payload("/images",{"model":"test/vision","prompt":"draw","n":1})
    with pytest.raises(ValueError):validate_media_payload("/images",{"model":"test/image","prompt":"draw","n":2})


def test_generic_workflow_plan_forward_dependencies_and_no_extra_authority():
    from agent_platform.native_workflows import WorkflowPlan,WorkflowPhase,validate_plan
    from pydantic import ValidationError
    fields=dict(objective="Research and synthesize",conversation_id=uuid4(),request_id=uuid4())
    a=WorkflowPhase(id="research",objective="Find and compare sources")
    b=WorkflowPhase(id="synthesis",objective="Publish an evidence report",depends_on=["research"])
    assert len(validate_plan(WorkflowPlan(**fields,phases=[a,b]))["phases"])==2
    for phases in ([b,a],[a,a]):
        with pytest.raises(ValueError):validate_plan(WorkflowPlan(**fields,phases=phases))
    with pytest.raises(ValidationError):
        WorkflowPlan(**fields,phases=[a],owner_id="attacker")


def test_native_control_unknown_outcome_stops_next_agent_step():
    from langchain_core.messages import ToolMessage
    from agent_platform.tool_outcomes import tool_outcome, unresolved_external_control
    for name, payload in [
        ("schedule_workflow", '{"state":"uncertain","objective_verified":false}'),
        ("generate_image", '{"status":"outcome_unconfirmed","objective_verified":false}'),
    ]:
        msg = ToolMessage(content=payload, name=name, tool_call_id="test-call")
        assert tool_outcome(msg) == "unknown"
        assert unresolved_external_control([msg]) == "external_outcome_unconfirmed"
    receipt = ToolMessage(content='{"state":"scheduled","objective_verified":false}',
                          name="schedule_workflow",tool_call_id="test-schedule")
    assert unresolved_external_control([receipt]) is None


def test_workspace_handoff_is_bounded_and_does_not_copy_other_state():
    import json
    from agent_platform.native_workflows import workspace_bytes
    files={"/workspace/report.md":{"content":["original"],"created_at":"t","modified_at":"t"},
           "/large_tool_results/raw":{"content":["not part of working directory"]},
           "/workspace/../private":{"content":["invalid path"]}}
    raw,paths=workspace_bytes(files)
    assert paths==["/workspace/report.md"]
    assert json.loads(raw)=={paths[0]:files[paths[0]]}
    with pytest.raises(ValueError):
        workspace_bytes({"/workspace/report.md":{"content":["x"*(512*1024+1)]}})
    with pytest.raises(ValueError):
        workspace_bytes({"/workspace/report.md":{"content":42}})
    raw,_=workspace_bytes({"/workspace/report.md":{"content":"current SDK","encoding":"utf-8"}})
    assert json.loads(raw)["/workspace/report.md"]["content"]=="current SDK"


def test_required_reads_are_evidence_not_model_claims():
    from langchain_core.messages import AIMessage,ToolMessage
    from agent_platform.native_workflows import required_reads_observed
    from agent_platform.tool_outcomes import tool_outcome
    path="/workspace/report.md"
    call=AIMessage(content="",tool_calls=[{"id":"read","name":"read_file","args":{"file_path":path}}])
    for failure in ("Error: File not found","No files found","Permission denied"):
        msg=ToolMessage(name="read_file",tool_call_id="read",content=failure,status="success")
        assert tool_outcome(msg)=="failed"
        assert not required_reads_observed([call,msg,AIMessage(content="I read it.")],[path])
    assert not required_reads_observed([AIMessage(content="I read it.")],[path])
    success=ToolMessage(name="read_file",tool_call_id="read",content="1\tOriginal report",status="success")
    assert required_reads_observed([call,success],[path])
    assert not required_reads_observed([call,success],["/workspace/other.md"])


def test_new_workflow_contract_requires_checkable_outputs():
    from agent_platform.native_workflows import WorkflowPhase,WorkflowPlan,require_acceptance,objective_id
    fields=dict(objective="Produce an evidence report",conversation_id=uuid4(),request_id=uuid4())
    with pytest.raises(ValueError):
        require_acceptance(WorkflowPlan(**fields,phases=[WorkflowPhase(id="verify",objective="Trust me")]))
    require_acceptance(WorkflowPlan(**fields,phases=[WorkflowPhase(id="verify",objective="Publish",required_artifact_names=["report.md"])]))
    require_acceptance(WorkflowPlan(**fields,phases=[WorkflowPhase(id="verify",objective="Return exact text",expected_answer="42")]))
    assert objective_id("owner-a",fields["request_id"])==objective_id("owner-a",fields["request_id"])
    assert objective_id("owner-a",fields["request_id"])!=objective_id("owner-b",fields["request_id"])


def test_origin_budget_is_admitted_before_work(monkeypatch):
    from agent_platform import native_workflows as w
    events=[]
    req=uuid4()
    monkeypatch.setattr(w,"require_gate",lambda:"0.50")
    async def verify(owner,session_hash):
        events.append(("authority",owner,session_hash))
    async def create(goal_id,ceiling,http):
        events.append(("budget",goal_id,ceiling))
    monkeypatch.setattr(w,"verify_authority",verify)
    monkeypatch.setattr(w,"create_budget",create)
    goal,ceiling=asyncio.run(w.admit_origin(owner="owner-a",request_id=req,session_hash="synthetic",http=None))
    assert goal==w.objective_id("owner-a",req) and ceiling=="0.50"
    assert events==[("authority","owner-a","synthetic"),("budget",goal,"0.50")]


def test_artifact_input_acceptance_requires_matching_receipt():
    import json
    from langchain_core.messages import AIMessage,ToolMessage
    from agent_platform.native_workflows import required_artifacts_observed,required_reads_observed
    fid=str(uuid4())
    sha="a"*64
    call=AIMessage(content="",tool_calls=[{"name":"inspect_attachment","args":{"file_id":fid},"id":"read"}])
    receipt=lambda item:ToolMessage(name="inspect_attachment",tool_call_id="read",content=json.dumps(item))
    good={"file":{"id":fid,"sha256":sha},"text":"Original evidence"}
    assert required_artifacts_observed([call,receipt(good)],{fid:sha})
    assert not required_artifacts_observed([call,receipt({"file":good["file"],"status":"requires_isolated_computer"})],{fid:sha})
    assert not required_artifacts_observed([call,receipt(good)],{fid:"b"*64})
    path="/workspace/report.md"
    write=AIMessage(content="",tool_calls=[{"name":"write_file","args":{"file_path":path,"content":"replacement"},"id":"write"}])
    read=AIMessage(content="",tool_calls=[{"name":"read_file","args":{"file_path":path},"id":"read2"}])
    result=ToolMessage(name="read_file",tool_call_id="read2",content="replacement")
    assert not required_reads_observed([write,read,result],[path])
    assert required_reads_observed([read,result,write],[path])


def test_inference_correlation_owner_and_trusted_headers():
    from agent_platform.inference_telemetry import origin_key,origin_headers,read_correlation,origin_context,role_context,model_headers
    request_id=uuid4()
    assert origin_key("one",request_id)!=origin_key("two",request_id)
    token=origin_context.set(("one",request_id,1))
    role=role_context.set("verifier")
    try:
        headers={k.lower():v for k,v in model_headers().items()}
        assert read_correlation(headers)=={}
        result=read_correlation(headers,trusted=True)
        assert result=={"origin_key":origin_key("one",request_id),"origin_request_id":str(request_id),
            "agent_role":"verifier","workflow_phase":1,"operation":"chat"}
        assert read_correlation(dict(headers,**{"x-dz-workflow-phase":"99"}),trusted=True)=={}
    finally:
        role_context.reset(role)
        origin_context.reset(token)
    assert model_headers()=={}


def test_workflow_pre_dispatch_rejections_are_typed():
    from agent_platform.native_workflows import WorkflowPhase,WorkflowPlan,WorkflowPlanRejected,require_acceptance,validate_plan
    plan=WorkflowPlan(objective="Publish",conversation_id=uuid4(),request_id=uuid4(),
        phases=[WorkflowPhase(id="first",objective="Publish")])
    with pytest.raises(WorkflowPlanRejected) as rejected:
        require_acceptance(plan)
    assert rejected.value.code=="missing_phase_acceptance"
    invalid=plan.model_copy(update={"phases":[WorkflowPhase(id="first",objective="Publish",depends_on=["later"],expected_answer="ok")]})
    with pytest.raises(WorkflowPlanRejected) as rejected:
        validate_plan(invalid)
    assert rejected.value.code=="invalid_phase_dependencies"


def test_dispatch_phase_requires_explicit_acceptance_fields():
    from agent_platform.native_workflows import DispatchPhase
    from pydantic import ValidationError
    required=DispatchPhase.model_json_schema()["required"]
    assert "required_artifact_names" in required and "expected_answer" in required
    with pytest.raises(ValidationError):
        DispatchPhase(id="one",objective="Publish")
    assert DispatchPhase(id="one",objective="Publish",required_artifact_names=["report.txt"],expected_answer=None).required_artifact_names==["report.txt"]

def test_failed_schedule_and_artifact_delivery_cannot_claim_success():
    from agent_platform.runtime import summarize_agent_result
    from langchain_core.messages import AIMessage,HumanMessage,ToolMessage
    for name,reason in [("schedule_workflow","workflow_not_confirmed"),("create_document_artifact","artifact_not_delivered"),("generate_speech","media_not_delivered")]:
        report=summarize_agent_result({"messages":[HumanMessage(content="Do it"),ToolMessage(content="Denied",tool_call_id="test",name=name,status="error"),AIMessage(content="Successfully completed!")]})
        assert report["status"]=="incomplete" and report["termination_reason"]==reason
        assert "Successfully completed!" not in report["answer"]

def test_key_verification_distinguishes_revocation_and_transient_errors():
    import httpx
    from agent_platform.key_budget import verify_key_budget
    async def run():
        calls=[]
        def unauthorized(request):
            calls.append(request)
            return httpx.Response(401)
        async with httpx.AsyncClient(transport=httpx.MockTransport(unauthorized)) as client:
            report=await verify_key_budget(client,"synthetic-"+("x"*32))
        assert report=={"approved":False,"reason":"provider_key_rejected"} and len(calls)==1
        calls.clear()
        def transient(request):
            calls.append(request)
            if len(calls)==1:return httpx.Response(503)
            return httpx.Response(200,json={"data":{"limit":0.5,"limit_remaining":0.4,"limit_reset":None}})
        async with httpx.AsyncClient(transport=httpx.MockTransport(transient)) as client:
            report=await verify_key_budget(client,"synthetic-"+("x"*32))
        assert report["approved"] and len(calls)==2
    asyncio.run(run())


def test_production_images_share_inference_credential_and_approved_cap(monkeypatch):
    from agent_platform.media_policy import media_provider_key,media_key_ceiling
    from decimal import Decimal
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.setenv("OPENROUTER_API_KEY","shared-test")
    monkeypatch.setenv("DRAGONZPYDER_IMAGE_OPENROUTER_API_KEY","old-test")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_MEDIA_OPENROUTER_API_KEY","dedicated-test")
    assert media_provider_key("image")==("shared-test",False)
    assert media_key_ceiling("image") is None
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","staging")
    assert media_provider_key("image")==("dedicated-test",False)
    assert media_key_ceiling("image")==Decimal("0.50")

def test_sandbox_launch_allowance_preserves_session_hold_and_existing_higher_limit(monkeypatch):
    from agent_platform.computer_admission import ComputerAdmissionPolicy
    for key,value in {
        "RAILWAY_ENVIRONMENT_NAME":"production",
        "DRAGONZPYDER_COMPUTER_MAX_SESSION_USD":"0.05",
        "DRAGONZPYDER_COMPUTER_OWNER_DAILY_USD":"0.10",
        "DRAGONZPYDER_COMPUTER_GLOBAL_DAILY_USD":"0.20",
        "DRAGONZPYDER_COMPUTER_OWNER_DAILY_FLOOR_USD":"1.00",
        "DRAGONZPYDER_COMPUTER_GLOBAL_DAILY_FLOOR_USD":"3.00",
    }.items():monkeypatch.setenv(key,value)
    policy=ComputerAdmissionPolicy.from_environment()
    from decimal import Decimal
    assert tuple(map(Decimal,(policy.maximum_session_usd,policy.owner_daily_usd,policy.global_daily_usd)))==tuple(map(Decimal,("0.05","1.00","3.00")))
    monkeypatch.setenv("DRAGONZPYDER_COMPUTER_GLOBAL_DAILY_USD","4.00")
    assert Decimal(ComputerAdmissionPolicy.from_environment().global_daily_usd)==Decimal("4.00")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","staging")
    assert Decimal(ComputerAdmissionPolicy.from_environment().owner_daily_usd)==Decimal("0.10")


def test_exact_phase_answer_does_not_accept_extra_prose():
    from agent_platform.native_workflows import exact_phase_answer
    for value in ("PRODUCED-1"," **PRODUCED-1** ","`PRODUCED-1`","```text\nPRODUCED-1\n```"):
        assert exact_phase_answer(value,"PRODUCED-1")
    for value in ("not PRODUCED-1","PRODUCED-1 but failed","PRODUCED-2","**PRODUCED-1** and done"):
        assert not exact_phase_answer(value,"PRODUCED-1")

def test_media_daily_limits_preserve_staging_and_bounded_production(monkeypatch):
    from agent_platform.media_tools import media_daily_limit
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","staging")
    assert media_daily_limit()==12
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    assert media_daily_limit()==60


def test_production_compute_uses_outstanding_exposure_only(monkeypatch):
    from agent_platform.computer_admission import ComputerAdmissionPolicy
    for key,value in {
        "DRAGONZPYDER_COMPUTER_MAX_SESSION_USD":"0.05",
        "DRAGONZPYDER_COMPUTER_OWNER_DAILY_USD":"0.10",
        "DRAGONZPYDER_COMPUTER_GLOBAL_DAILY_USD":"0.20",
    }.items():monkeypatch.setenv(key,value)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    assert ComputerAdmissionPolicy.from_environment().outstanding_only
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","staging")
    assert not ComputerAdmissionPolicy.from_environment().outstanding_only


def test_undispatched_reservation_reconciles_after_reserve_timeout():
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant
    class Admission:
        released=False
        async def reserve(self):
            raise TimeoutError("database response lost")
        async def release_undispatched(self):
            self.released=True
    class Transport:
        async def create(self,**kwargs):
            raise AssertionError("No allocation should be dispatched")
    async def run():
        admission=Admission()
        computer=ComputerRun(Transport(),ComputerRunGrant(ComputerScope("personal","owner","session-123")),admission=admission)
        with pytest.raises(TimeoutError):
            await computer.execute("python.exec",{})
        assert await computer.close()
        assert admission.released
    asyncio.run(run())


def test_computer_capacity_waits_then_allocates_once(monkeypatch):
    from agent_platform import computer_run as module
    from agent_platform.computer import ComputerScope
    monkeypatch.setattr(module, "_ADMISSION_RETRY_INITIAL_SECONDS", 0.001)
    monkeypatch.setattr(module, "_ADMISSION_RETRY_MAX_SECONDS", 0.002)

    class Admission:
        attempts = 0
        reconciliations = 0
        async def reserve(self):
            self.attempts += 1
            if self.attempts < 4:
                raise module.ComputerAdmissionDenied("global_concurrency_exhausted")
        async def reconcile_known_stale(self, transport):
            raise AssertionError("Global pressure must select global maintenance")
        async def reconcile_global_stale(self, transport):
            self.reconciliations += 1
        async def allocated(self, sandbox_id):
            assert sandbox_id == "sandbox-test"
        async def finish(self, **kwargs):
            assert kwargs["confirmed"]

    class Transport:
        creates = 0
        async def create(self, **kwargs):
            self.creates += 1
            assert admission.attempts == 4
            return {"id": "sandbox-test"}
        async def execute_authorized(self, **kwargs):
            return {"ok": True}
        async def destroy_authorized(self, *args, **kwargs):
            return {"destroyed": True}

    admission = Admission()
    async def scenario():
        transport = Transport()
        run = module.ComputerRun(transport, module.ComputerRunGrant(
            ComputerScope("personal", "owner", "session-123")), admission=admission)
        from agent_platform.run_telemetry import RunTelemetry
        run.telemetry=RunTelemetry()
        assert await run.execute("python.exec", {}) == {"ok": True}
        assert transport.creates == 1
        assert admission.reconciliations == 1
        assert await run.close()
        events=run.telemetry.snapshot(status="completed")["boundary_events"]
        assert [(e["stage"],e["outcome"]) for e in events]==[("computer_admission","returned"),("computer_allocate","returned"),("computer_execute","returned"),("computer_cleanup","confirmed")]
        assert "sandbox-test" not in str(events)
    asyncio.run(scenario())


@pytest.mark.parametrize("code,outstanding,expected_attempts", [
    ("global_concurrency_exhausted", True, 2),
    ("owner_spend_reservation_exhausted", False, 2),
    ("duplicate_allocation", True, 1),
])
def test_computer_capacity_deadline_or_nonretryable_denial(monkeypatch, code, outstanding, expected_attempts):
    from types import SimpleNamespace
    from agent_platform import computer_run as module
    from agent_platform.computer import ComputerScope
    monkeypatch.setattr(module, "_ADMISSION_WAIT_SECONDS", 0)

    class Admission:
        policy = SimpleNamespace(outstanding_only=outstanding)
        attempts = 0
        releases = 0
        async def reserve(self):
            self.attempts += 1
            raise module.ComputerAdmissionDenied(code)
        async def reconcile_known_stale(self, transport):
            pass
        async def release_undispatched(self):
            self.releases += 1

    class Transport:
        async def create(self, **kwargs):
            raise AssertionError("No VM should be created on denial")

    async def scenario():
        admission = Admission()
        run = module.ComputerRun(Transport(), module.ComputerRunGrant(
            ComputerScope("personal", "owner", "session-123")), admission=admission)
        with pytest.raises(module.ComputerAdmissionDenied) as exc:
            await run.execute("python.exec", {})
        assert exc.value.code == code
        assert admission.attempts == expected_attempts
        assert await run.close()
        assert admission.releases == (0 if code == "duplicate_allocation" else 1)
    asyncio.run(scenario())


def test_computer_capacity_wait_rechecks_revoked_authority(monkeypatch):
    from agent_platform import computer_run as module
    from agent_platform.computer import ComputerScope
    monkeypatch.setattr(module, "_ADMISSION_RETRY_INITIAL_SECONDS", 0.001)

    class Admission:
        attempts = 0
        released = False
        async def reserve(self):
            self.attempts += 1
            raise module.ComputerAdmissionDenied("owner_concurrency_exhausted")
        async def release_undispatched(self):
            self.released = True

    class Transport:
        async def create(self, **kwargs):
            raise AssertionError("Revoked authority must not allocate")

    async def scenario():
        admission = Admission()
        checks = 0
        async def authorize():
            nonlocal checks
            checks += 1
            if checks > 1:
                raise PermissionError("revoked")
        run = module.ComputerRun(Transport(), module.ComputerRunGrant(
            ComputerScope("personal", "owner", "session-123")), admission=admission,
            authorize=authorize)
        with pytest.raises(PermissionError, match="revoked"):
            await run.execute("python.exec", {})
        assert admission.attempts == 1
        assert await run.close()
        assert admission.released
    asyncio.run(scenario())


def test_visual_review_requires_same_owner_and_run():
    from agent_platform.computer_artifacts import ComputerArtifacts, computer_visual_review_tool
    from agent_platform.media_tools import MediaRun
    from uuid import uuid4
    binding=object.__new__(ComputerArtifacts)
    media=object.__new__(MediaRun)
    binding.owner="owner-a"
    media.owner="owner-b"
    binding.run_id=media.run_id=uuid4()
    media.operations={"vision":("path","model")}
    with pytest.raises(ValueError,match="Same-run"):
        computer_visual_review_tool(binding,media)
    media.owner=binding.owner
    media.run_id=uuid4()
    with pytest.raises(ValueError,match="Same-run"):
        computer_visual_review_tool(binding,media)


def test_benchmark_profiles_only_use_independent_evidence():
    from agent_platform.evaluation import verified_model_profiles
    records=[]
    for model,cost in (("approved",.02),("unapproved",.001),("expensive",.04)):
        records.extend({"evaluation_class":"independent-oracle","model":model,"tier":"authoring",
            "case_id":str(i),"passed":True,"cost_usd":cost,"latency_ms":100} for i in range(40))
    records.extend({"evaluation_class":"heuristic-smoke-only","model":"smoke","tier":"authoring",
        "case_id":str(i),"passed":True,"cost_usd":.0001,"latency_ms":1} for i in range(40))
    profiles=verified_model_profiles(records)
    assert {p["model"] for p in profiles}=={"approved","unapproved","expensive"}
    assert all(p["samples"]==40 and p["successes"]==40 for p in profiles)
    assert next(p for p in profiles if p["model"]=="approved")["cost_per_success"] < next(p for p in profiles if p["model"]=="expensive")["cost_per_success"]


def test_missing_benchmark_cost_excludes_entire_candidate():
    from agent_platform.evaluation import verified_model_profiles
    records=[{"evaluation_class":"independent-oracle","model":"a","tier":"authoring",
              "case_id":"1","passed":True,"cost_usd":.01,"latency_ms":10},
             {"evaluation_class":"independent-oracle","model":"a","tier":"authoring",
              "case_id":"2","passed":False,"cost_usd":None,"latency_ms":10}]
    assert verified_model_profiles(records)==[]


def test_configured_sandbox_provider_headroom(monkeypatch):
    from agent_platform.computer_admission import ComputerAdmissionPolicy
    for key,value in {
        "RAILWAY_ENVIRONMENT_NAME":"production",
        "DRAGONZPYDER_COMPUTER_MAX_SESSION_USD":"0.05",
        "DRAGONZPYDER_COMPUTER_OWNER_DAILY_USD":"1",
        "DRAGONZPYDER_COMPUTER_GLOBAL_DAILY_USD":"3",
        "DRAGONZPYDER_COMPUTER_GLOBAL_ACTIVE":"20",
        "DRAGONZPYDER_COMPUTER_OWNER_ACTIVE":"10",
        "DRAGONZPYDER_COMPUTER_PROVIDER_VM_LIMIT":"12",
        "DRAGONZPYDER_COMPUTER_PROVIDER_HEADROOM":"4",
    }.items():monkeypatch.setenv(key,value)
    policy=ComputerAdmissionPolicy.from_environment()
    assert policy.global_active==8 and policy.owner_active==8
    monkeypatch.setenv("DRAGONZPYDER_COMPUTER_PROVIDER_VM_LIMIT","4")
    with pytest.raises(ValueError):
        ComputerAdmissionPolicy.from_environment()


def test_periodic_sandbox_maintenance_bounded_and_worker_authorized(monkeypatch):
    from agent_platform import native_workflows as nw,computer_admission as admission
    from types import SimpleNamespace
    calls=[]
    async def fake(db_factory,transport,*,include_unknown=False):
        assert include_unknown is True
        calls.append(1)
        return {"claimed":1,"confirmed":len(calls)%2}
    monkeypatch.setattr(admission,"reconcile_stale_allocations",fake)
    async def scenario():
        assert await nw.sandbox_maintenance_batch(None,None)=={"claimed":4,"confirmed":2}
        assert len(calls)==4
        monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN","x"*48)
        with pytest.raises(HTTPException) as exc:
            await nw.sandbox_maintenance(nw.SandboxMaintenanceInput(),SimpleNamespace(headers={}))
        assert exc.value.status_code==403
        assert len(calls)==4
        with pytest.raises(ValueError):
            nw.SandboxMaintenanceInput(sandbox_id="untrusted")
    asyncio.run(scenario())

def test_pre_reserved_computer_run_fences_dispatch_and_does_not_reserve_again():
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun,ComputerRunGrant
    events=[]
    class Admission:
        async def reserve(self):raise AssertionError("duplicate reservation")
        async def mark_dispatched(self):events.append("fence")
        async def allocated(self,vm):events.append("allocated")
        async def finish(self,**kwargs):events.append("finish")
        async def release_undispatched(self):events.append("release")
    class Transport:
        async def create(self,**kwargs):
            assert events==["fence"]
            events.append("create")
            return {"id":"vm"}
        async def execute_authorized(self,**kwargs):return {"ok":True}
        async def destroy_authorized(self,*args,**kwargs):return {"destroyed":True}
    async def exercise():
        grant=ComputerRunGrant(ComputerScope("personal","owner","test-run"))
        run=ComputerRun(Transport(),grant,admission=Admission(),pre_reserved=True)
        assert await run.execute("python.exec",{})=={"ok":True}
        assert await run.close()
        assert events==["fence","create","allocated","finish"]
        never=ComputerRun(Transport(),grant,admission=Admission(),pre_reserved=True)
        assert await never.close()
        assert events[-1]=="release"
    asyncio.run(exercise())


def test_requested_direct_source_requires_matching_read_hash():
    from hashlib import sha256
    from agent_platform.run_telemetry import RunTelemetry
    telemetry=RunTelemetry()
    url="https://docs.python.org/3/library/json.html"
    digest=sha256(url.encode())
    prompt="Read "+url+" using web_fetch."
    telemetry._snippet_sources.add(digest.digest())
    assert telemetry.requested_source_evidence(prompt)=={digest.hexdigest():False}
    telemetry._direct_sources.add(digest.digest())
    assert telemetry.requested_source_evidence(prompt)=={digest.hexdigest():True}


def test_answer_source_evidence_matches_only_observed_answer_urls():
    from hashlib import sha256
    from agent_platform.run_telemetry import RunTelemetry
    telemetry = RunTelemetry()
    direct = "https://example.org/direct"
    search = "https://example.org/search"
    unmentioned = "https://example.org/unmentioned"
    invented = "https://example.org/invented"
    digest = lambda url: sha256(url.encode())
    telemetry._direct_sources.update([digest(direct).digest(), digest(unmentioned).digest()])
    telemetry._snippet_sources.update([digest(direct).digest(), digest(search).digest()])
    assert telemetry.answer_source_evidence(
        f"[Read]({direct}) [Search]({search}) [Unobserved]({invented})"
    ) == {digest(direct).hexdigest(): "direct_read", digest(search).hexdigest(): "search_result"}


def test_absolute_trigger_normalization_and_historical_plan_digest():
    from datetime import datetime, timedelta, timezone
    from agent_platform import native_workflows as w
    now=datetime.now(timezone.utc)
    phase=w.WorkflowPhase(id="first",objective="Read",expected_answer="done")
    fields=dict(objective="Read later",conversation_id=uuid4(),request_id=uuid4(),phases=[phase])
    legacy=w.WorkflowPlan(**fields)
    frozen=w.validate_plan(legacy)
    assert "start_at" not in frozen and "wait_after_previous_minutes" not in frozen["phases"][0]
    assert w.validate_plan(w.WorkflowPlan.model_validate(frozen))==frozen
    local=(now+timedelta(hours=1)).astimezone(timezone(timedelta(hours=-6)))
    plan=w.WorkflowPlan(**fields,start_at=local)
    assert w.absolute_start(plan,now)==local.astimezone(timezone.utc)
    assert w.phase_due_at(plan,0)==local.astimezone(timezone.utc)
    assert w.validate_plan(plan)["start_at"].endswith("Z")
    for invalid in (w.WorkflowPlan(**fields,start_at=local.replace(tzinfo=None)),
                    w.WorkflowPlan(**fields,start_at=local,start_after_minutes=2),
                    w.WorkflowPlan(**fields,start_at=now+timedelta(days=31))):
        with pytest.raises(w.WorkflowPlanRejected): w.validate_plan(invalid)


def test_phase_wait_uses_committed_receipt_timestamp():
    from datetime import datetime, timedelta, timezone
    from agent_platform import native_workflows as w
    now=datetime.now(timezone.utc)
    a=w.WorkflowPhase(id="first",objective="Read",expected_answer="done")
    b=w.WorkflowPhase(id="second",objective="Review later",depends_on=["first"],
                      expected_answer="reviewed",wait_after_previous_minutes=1440)
    plan=w.WorkflowPlan(objective="Timed chain",conversation_id=uuid4(),request_id=uuid4(),phases=[a,b])
    assert w.phase_due_at(plan,1,now)==now+timedelta(days=1)
    assert w.validate_plan(plan)["phases"][1]["wait_after_previous_minutes"]==1440
    with pytest.raises(ValueError): w.phase_due_at(plan,1,None)
    with pytest.raises(w.WorkflowPlanRejected):
        w.validate_plan(plan.model_copy(update={"phases":[a.model_copy(update={"wait_after_previous_minutes":1}),b]}))


def test_workflow_budget_admission_propagates_only_fixed_gateway_rejections(monkeypatch):
    from agent_platform import native_workflows as w
    from types import SimpleNamespace
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_BASE_URL","https://gateway.example/internal/agent/v1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_TOKEN","x"*40)
    class Client:
        def __init__(self,code,status=503):
            self.code=code
            self.status=status
        async def post(self,*args,**kwargs):
            return SimpleNamespace(status_code=self.status,content=b"{}",
                json=lambda:{"error":{"code":self.code,"message":"untrusted upstream detail"}})
    for code in w.WorkflowBudgetAdmissionDenied.MESSAGES:
        with pytest.raises(w.WorkflowBudgetAdmissionDenied) as exc:
            asyncio.run(w.create_budget(uuid4(),"0.50",Client(code)))
        assert exc.value.code==code
        assert str(exc.value)==w.WorkflowBudgetAdmissionDenied.MESSAGES[code]
        assert "untrusted upstream detail" not in str(exc.value)
    for code in ("unknown",["malformed"],None):
        with pytest.raises(RuntimeError,match="Parent budget not confirmed"):
            asyncio.run(w.create_budget(uuid4(),"0.50",Client(code)))
    with pytest.raises(RuntimeError,match="Parent budget not confirmed"):
        asyncio.run(w.create_budget(uuid4(),"0.50",Client("durable_provider_cap_not_verified",500)))


def test_deterministic_workflow_chain_binds_results_and_conditions():
    from agent_platform.workflow_chains import ToolChain,execute_chain
    chain=ToolChain.model_validate({"steps":[
        {"id":"numbers","tool":"workflow_value","arguments":{"value":[2,3,7]}},
        {"id":"total","tool":"workflow_sum","bindings":{"values":{"source":"numbers","path":["result","value"]}}},
        {"id":"check","tool":"workflow_compare","arguments":{"right":12},"bindings":{"left":{"source":"total","path":["result","value"]}}},
        {"id":"verified","tool":"workflow_assert","bindings":{"condition":{"source":"check","path":["result","value"]}}},
        {"id":"skipped","tool":"workflow_value","arguments":{"value":"never"},"when":{"source":"numbers","path":["result","value",0]}}
    ],"result":{"source":"total","path":["result","value"]}})
    # Nonboolean conditions are rejected rather than coerced.
    async def allow(): pass
    from agent_platform.workflow_chains import ChainFailure
    with pytest.raises(ChainFailure,match="chain_condition_not_boolean"):
        asyncio.run(execute_chain(chain,tools=[],dependencies={},origin={},authorize=allow,allow_computer=False))
    chain.steps.pop()
    result=asyncio.run(execute_chain(chain,tools=[],dependencies={},origin={},authorize=allow,allow_computer=False))
    assert result["output"]==12 and result["answer"]=="12"
    assert result["successful_tools"]==["workflow_value","workflow_sum","workflow_compare","workflow_assert"]


def test_deterministic_workflow_chain_rejects_unsafe_bindings_and_forward_refs():
    from agent_platform.workflow_chains import ToolChain,validate_chain,ChainRejected
    cases=[
        {"id":"run","tool":"computer_python","bindings":{"code":{"source":"origin","path":["code"]}}},
        {"id":"run","tool":"workflow_value","bindings":{"value":{"source":"later"}}},
        {"id":"run","tool":"create_text_artifact","on_error":"continue","arguments":{"name":"x.txt","content":"x"}},
        {"id":"run","tool":"invoke_tool","arguments":{}},
    ]
    for step in cases:
        chain=ToolChain.model_validate({"steps":[step],"result":{"source":"run"}})
        with pytest.raises(ChainRejected):
            validate_chain(chain,dependencies=[],allow_computer=True)


def test_deterministic_workflow_chain_handles_known_failure_without_inference():
    from agent_platform.workflow_chains import ToolChain,execute_chain
    chain=ToolChain.model_validate({"steps":[
        {"id":"failed","tool":"workflow_assert","arguments":{"condition":False},"on_error":"continue"},
        {"id":"fallback","tool":"workflow_compare","arguments":{"right":False},"bindings":{"left":{"source":"failed","path":["ok"]}}},
        {"id":"recover","tool":"workflow_value","arguments":{"value":"recovered"},"when":{"source":"fallback","path":["result","value"]}}
    ],"result":{"source":"recover","path":["result","value"]}})
    async def allow(): pass
    result=asyncio.run(execute_chain(chain,tools=[],dependencies={},origin={},authorize=allow,allow_computer=False))
    assert result["output"]=="recovered" and result["failed_tool_count"]==1
    assert result["successful_tools"]==["workflow_compare","workflow_value"]


def test_workflow_queue_counts_pending_not_uncertain_and_allows_testing():
    from agent_platform import native_workflows as w
    class DB:
        def __init__(self,count): self.count=count
        async def fetchval(self,sql,owner):
            assert owner=="owner-a"
            assert "('preparing','active','inflight')" in sql
            assert "'uncertain'" not in sql
            return self.count
    for count in (0,2,12,99):
        asyncio.run(w.require_queue_capacity(DB(count),"owner-a"))
    with pytest.raises(w.WorkflowAdmissionRejected) as exc:
        asyncio.run(w.require_queue_capacity(DB(100),"owner-a"))
    assert exc.value.status_code==429
    assert exc.value.code=="workflow_queue_full"


def test_computer_capability_descriptions_preserve_exact_tool_schemas(monkeypatch):
    from agent_platform.computer_run import computer_tools
    from agent_platform.computer_capabilities import TOOL_DESCRIPTIONS
    from langchain_core.utils.function_calling import convert_to_openai_tool

    def snapshot():
        return {t.name: convert_to_openai_tool(t)["function"]
                for t in computer_tools(None)}

    monkeypatch.setenv("DRAGONZPYDER_COMPUTER_CAPABILITY_CONTEXT_ENABLED", "0")
    baseline = snapshot()
    monkeypatch.setenv("DRAGONZPYDER_COMPUTER_CAPABILITY_CONTEXT_ENABLED", "1")
    rich = snapshot()
    assert set(rich) == set(baseline) == set(TOOL_DESCRIPTIONS)
    for name in rich:
        assert rich[name]["parameters"] == baseline[name]["parameters"]
        assert rich[name]["name"] == baseline[name]["name"]
        assert rich[name]["description"] == TOOL_DESCRIPTIONS[name]
        assert rich[name]["description"] != baseline[name]["description"]
    assert "scientific simulations" in rich["computer_python"]["description"]
    assert "FFmpeg" in rich["computer_shell"]["description"]
    assert "network is disabled" in rich["computer_shell"]["description"]


def test_computer_manifest_only_when_authorized_and_enabled(monkeypatch):
    from agent_platform import harness
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant
    from agent_platform.computer_capabilities import ENVIRONMENT_CONTEXT
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    from langgraph.checkpoint.memory import MemorySaver

    # Capture the real graph constructor arguments, without provider inference
    # or VM allocation. This tests the binding boundary, not model behavior.
    monkeypatch.setattr(harness, "create_deep_agent", lambda **kw: kw)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "0")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    model = FakeMessagesListChatModel(responses=[AIMessage(content="unused")])
    run = ComputerRun(None, ComputerRunGrant(
        ComputerScope("personal", "test-owner", "test-task")))
    monkeypatch.setenv("DRAGONZPYDER_COMPUTER_CAPABILITY_CONTEXT_ENABLED", "1")
    no_grant = harness.build_frontier_agent(model, MemorySaver())
    assert ENVIRONMENT_CONTEXT not in no_grant["system_prompt"]
    assert not any(t.name.startswith("computer_") for t in no_grant["tools"])
    bound = harness.build_frontier_agent(model, MemorySaver(), computer_run=run)
    assert ENVIRONMENT_CONTEXT in bound["system_prompt"]
    assert "network access is disabled" in bound["system_prompt"]
    assert {t.name for t in bound["tools"] if t.name.startswith("computer_")} == {
        "computer_python", "computer_shell", "computer_read_file",
        "computer_write_file", "computer_list_files", "computer_search_files"}
    monkeypatch.setenv("DRAGONZPYDER_COMPUTER_CAPABILITY_CONTEXT_ENABLED", "0")
    baseline = harness.build_frontier_agent(model, MemorySaver(), computer_run=run)
    assert ENVIRONMENT_CONTEXT not in baseline["system_prompt"]
    assert {t.name for t in baseline["tools"]} == {t.name for t in bound["tools"]}


def test_computer_manifest_engines_declared_in_runner_template():
    from pathlib import Path
    from agent_platform.computer_capabilities import ENVIRONMENT_CONTEXT
    template = (Path(__file__).resolve().parents[2] /
                "apps/sandbox_runner/server.mjs").read_text()
    for name in ("numpy", "scipy", "pandas", "polars", "duckdb", "pyarrow",
                 "matplotlib", "Pillow", "python-docx", "openpyxl", "python-pptx",
                 "reportlab", "PyMuPDF", "pypdf", "beautifulsoup4", "lxml",
                 "imageio", "soundfile"):
        assert name in ENVIRONMENT_CONTEXT and name in template
    for name in ("ffmpeg", "poppler-utils", "tesseract-ocr", "nodejs", "npm", "python3-pip"):
        assert '"' + name + '"' in template


def test_warm_computer_reuses_original_scope_and_hold_without_new_allocation():
    from datetime import datetime, timedelta, timezone
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant
    from types import SimpleNamespace

    expires = datetime.now(timezone.utc) + timedelta(minutes=7)
    first_scope = ComputerScope("personal", "owner-123", "request-first")
    second_scope = ComputerScope("personal", "owner-123", "request-second")

    class Admission:
        reserves = 0
        finishes = 0
        def __init__(self, scope): self.scope = scope
        async def reserve(self): self.reserves += 1
        async def allocated(self, sandbox_id): assert sandbox_id == "vm-123"
        async def finish(self, **kw):
            assert kw["confirmed"] is True
            self.finishes += 1

    class Pool:
        lease = None
        async def claim(self):
            lease, self.lease = self.lease, None
            return lease
        async def park(self, admission, sandbox_id, expires_at):
            assert expires_at == expires
            self.lease = SimpleNamespace(admission=admission, sandbox_id=sandbox_id,
                expires_at=expires_at, seconds_left=300)
            return True

    class Runner:
        creates = 0
        destroys = 0
        executions = 0
        async def create(self, **kw):
            assert kw["scope"] == first_scope
            self.creates += 1
            return {"id":"vm-123","expires_at":expires.isoformat()}
        async def status(self, sandbox_id, *, scope):
            assert scope == first_scope and sandbox_id == "vm-123"
            return {"id":sandbox_id,"state":"active","expired":False,
                "private_network":False,"network_policy":"off","expires_at":expires.isoformat()}
        async def execute_authorized(self, *, sandbox_id, scope, **kw):
            assert scope == first_scope and sandbox_id == "vm-123"
            self.executions += 1
            return {"ok":True}
        async def destroy_authorized(self, sandbox_id, *, scope):
            assert scope == first_scope
            self.destroys += 1
            return {"destroyed":True}

    async def exercise():
        runner, pool = Runner(), Pool()
        first, second = Admission(first_scope), Admission(second_scope)
        checks = []
        async def authorize():
            checks.append("authorized")
        a = ComputerRun(runner, ComputerRunGrant(first_scope), admission=first,
                        authorize=authorize, warm_pool=pool)
        assert runner.creates == 0
        await a.execute("files.list", {})
        assert not await a.close(keep_warm=True)
        assert a.session_retained and a.cleanup_confirmed is None
        assert first.reserves == 1 and first.finishes == 0 and runner.destroys == 0
        before = len(checks)
        b = ComputerRun(runner, ComputerRunGrant(second_scope), admission=second,
                        authorize=authorize, warm_pool=pool)
        await b.execute("files.list", {})
        assert b.session_reused and len(checks) > before
        assert b.scope == first_scope and second.reserves == 0
        assert await b.close()
        assert (runner.creates, runner.executions, runner.destroys, first.finishes) == (1,2,1,1)
        assert second.finishes == 0
    asyncio.run(exercise())


@pytest.mark.parametrize("unhealthy,revoked", [(True,False),(False,True)])
def test_warm_computer_does_not_retain_unhealthy_or_revoked_run(unhealthy,revoked):
    from datetime import datetime, timedelta, timezone
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant
    scope = ComputerScope("personal", "owner-123", "request-123")
    class Admission:
        async def reserve(self): pass
        async def allocated(self, sandbox_id): pass
        async def finish(self, **kw): assert kw["confirmed"]
    class Pool:
        async def claim(self): return None
        async def park(self, *args): raise AssertionError("Must not retain")
    class Runner:
        destroys = 0
        async def create(self, **kw):
            return {"id":"vm-123","expires_at":(datetime.now(timezone.utc)+timedelta(minutes=7)).isoformat()}
        async def execute_authorized(self, **kw):
            return {"ok":not unhealthy,"exit_code":int(unhealthy)}
        async def destroy_authorized(self, *args, **kw):
            self.destroys += 1
            return {"destroyed":True}
    async def exercise():
        runner = Runner()
        state = {"revoked":False}
        async def authorize():
            if state["revoked"]:
                raise PermissionError("revoked")
        run = ComputerRun(runner, ComputerRunGrant(scope), admission=Admission(),
                          authorize=authorize, warm_pool=Pool())
        await run.execute("python.exec", {})
        state["revoked"] = revoked
        assert await run.close(keep_warm=True)
        assert runner.destroys == 1 and not run.session_retained
    asyncio.run(exercise())



def test_namespace_transport_requires_pinned_host_and_never_falls_back(monkeypatch):
    import hashlib
    from agent_platform.computer import ComputerScope,ScopedComputerTransport,namespace_allocation_id,configured_computer_backend
    host="0123456789abcdef0123456789abcdef"
    scope=ComputerScope("personal","alice-123","run-123")
    canonical=b'{"scopeKind":"personal","principalId":"alice-123","workspaceId":null,"clientSessionId":"run-123"}'
    monkeypatch.setenv("DRAGONZPYDER_COMPUTER_BACKEND","namespace")
    monkeypatch.delenv("DRAGONZPYDER_NAMESPACE_HOST_ID",raising=False)
    with pytest.raises(ValueError):configured_computer_backend()
    monkeypatch.setenv("DRAGONZPYDER_NAMESPACE_HOST_ID",host)
    assert namespace_allocation_id(scope,configured_computer_backend())=="ns-"+host+"-"+hashlib.sha256(canonical).hexdigest()
    for prefix,url in (("DRAGONZPYDER_COMPUTER_RUNNER_","http://runner.railway.internal"),("DRAGONZPYDER_NAMESPACE_RUNNER_","http://dragonzpyder-computer.railway.internal:3000")):
        monkeypatch.setenv(prefix+"URL",url)
        monkeypatch.setenv(prefix+"TOKEN","x"*32)
        monkeypatch.setenv(prefix+"SIGNING_KEY","y"*32)
    transport=ScopedComputerTransport.from_environment()
    assert transport.backend=="namespace:"+host
    assert transport.for_backend("railway_vm").origin=="http://runner.railway.internal"
    with pytest.raises(ValueError):transport.for_backend("namespace:"+"f"*32)
    monkeypatch.delenv("DRAGONZPYDER_NAMESPACE_RUNNER_TOKEN")
    with pytest.raises(KeyError):ScopedComputerTransport.from_environment()


def test_computer_allocation_projection_is_owner_scoped_and_not_live(monkeypatch):
    from datetime import datetime, timezone
    from agent_platform import first_party_chat as chat
    seen = []
    async def owner(request, *, changing):
        assert changing is False
        return "authenticated-owner"
    class DB:
        async def fetchrow(self, sql, *args, **kwargs):
            seen.append((sql, args, kwargs))
            return {"reserved": 1, "active": 2, "uncertain": 1, "retained": 1,
                    "observed_at": datetime(2026, 12, 5, tzinfo=timezone.utc)}
    @asynccontextmanager
    async def database():
        yield DB()
    monkeypatch.setattr(chat, "_owner", owner)
    monkeypatch.setattr(chat, "_conversation_db", database)
    result = asyncio.run(chat.computer_allocations(SimpleNamespace()))
    assert result == {"source": "owner_allocation_ledger", "reserved": 1,
                      "active": 2, "uncertain": 1, "retained": 1,
                      "observed_at": "2026-12-05T00:00:00+00:00",
                      "live_runtime_verified": False}
    assert "WHERE owner_id=$1" in seen[0][0]
    assert seen[0][1] == ("authenticated-owner",)
    assert seen[0][2]["timeout"] == 5
    assert "sandbox_id" not in seen[0][0]
    class Unavailable:
        async def fetchrow(self, *args, **kwargs):
            raise TimeoutError()
    @asynccontextmanager
    async def unavailable():
        yield Unavailable()
    monkeypatch.setattr(chat, "_conversation_db", unavailable)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(chat.computer_allocations(SimpleNamespace()))
    assert exc.value.status_code == 503


def test_rich_ui_component_selection_guidance_only_native_text(monkeypatch):
    from agent_platform import harness
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    from langgraph.checkpoint.memory import MemorySaver
    monkeypatch.setattr(harness, "create_deep_agent", lambda **kw: kw)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "0")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    model = FakeMessagesListChatModel(responses=[AIMessage(content="unused")])
    import asyncio
    native = harness.build_frontier_agent(model, MemorySaver(), client_surface="web")
    surface = next(t for t in native["tools"] if t.name == "surface_web_describe")
    guide = asyncio.run(surface.ainvoke({}))
    assert guide["surface"] == "web" and guide["schema_version"] == 7
    prompt = guide["guidance"]
    assert "choose the smallest helpful component by semantic intent" in prompt
    assert "do not add a widget just for decoration" in prompt
    for kind in ("metrics", "bar", "line", "donut", "table", "timeline", "cards",
                 "accordion", "checklist", "form", "calculator", "layout"):
        assert "- " + kind + ":" in prompt
    assert "Widget interactions are local" in prompt
    assert "appearance_editor" in prompt and "no model-supplied preferences or actions" in prompt
    for kind in ("reply_choices", "reply_form", "reply_checklist"):
        assert kind in prompt
    assert "not a trusted " in prompt and "approval receipt" in prompt
    assert "explicitly press Send" in prompt
    assert "Version 4 adds source-bound live records" in prompt
    assert "Load current records" in prompt
    assert "not automatically passed back to the model" in prompt
    assert "Version 5 adds a trusted external action review panel" in prompt
    assert "account-wide approval records" in prompt
    assert "Never put action IDs" in prompt
    assert "cannot invent approval requests" in prompt
    assert "execution_records" in prompt
    assert "All interactive, source-backed and action components wait for the final response" in prompt
    for source in ("workflows", "files", "projects", "computer", "connections"):
        assert "\"" + source + "\"" in prompt
    voice = harness.build_frontier_agent(model, MemorySaver(), interaction_modality="voice", client_surface="web")
    operly = harness.build_frontier_agent(model, MemorySaver(), product_surface="operly")
    assert "OPTIONAL GENERATIVE UI" not in voice["system_prompt"]
    assert "OPTIONAL GENERATIVE UI" not in operly["system_prompt"]
    assert "surface_web_describe" not in {t.name for t in voice["tools"]}
    direct = harness.build_frontier_agent(model, MemorySaver())
    android = harness.build_frontier_agent(model, MemorySaver(), client_surface="android")
    for result in (direct, android, operly):
        assert "surface_web_describe" not in {t.name for t in result["tools"]}
        assert "OPTIONAL GENERATIVE UI" not in result["system_prompt"]
    assert "surface_android_describe" in {t.name for t in android["tools"]}
    for result in (direct, native, voice, operly):
        assert "surface_android_describe" not in {t.name for t in result["tools"]}
    assert "Version 7 adds text" in prompt
    assert {t.name for t in native["tools"]} - {"surface_web_describe"} == {t.name for t in voice["tools"]}
    import pytest
    with pytest.raises(ValueError, match="Unknown or incompatible client surface"):
        harness.build_frontier_agent(model, MemorySaver(), client_surface="unknown")
    with pytest.raises(ValueError, match="Unknown or incompatible client surface"):
        harness.build_frontier_agent(model, MemorySaver(), client_surface="web", product_surface="operly")


def test_production_computer_grant_accepts_hundreds_of_tool_calls():
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRunGrant
    grant=ComputerRunGrant(ComputerScope("personal","owner","session-123"),max_calls=256,deadline_seconds=600)
    assert grant.max_calls==256
    with pytest.raises(ValueError):
        ComputerRunGrant(grant.scope,max_calls=257,deadline_seconds=600)


def test_namespace_admission_uses_physical_capacity_without_separate_owner_cap(monkeypatch):
    from agent_platform.computer_admission import ComputerAdmissionPolicy
    from agent_platform import computer_admission
    monkeypatch.setattr(computer_admission,"configured_computer_backend",lambda:"namespace:"+"a"*32)
    for key,value in {
        "DRAGONZPYDER_COMPUTER_MAX_SESSION_USD":"0.01",
        "DRAGONZPYDER_COMPUTER_OWNER_DAILY_USD":"1.00",
        "DRAGONZPYDER_COMPUTER_GLOBAL_DAILY_USD":"10.00",
        "DRAGONZPYDER_COMPUTER_OWNER_ACTIVE":"1",
        "DRAGONZPYDER_COMPUTER_GLOBAL_ACTIVE":"8",
        "DRAGONZPYDER_NAMESPACE_MAX_SESSIONS":"2",
    }.items():monkeypatch.setenv(key,value)
    policy=ComputerAdmissionPolicy.from_environment()
    assert policy.owner_active==policy.global_active==2
    monkeypatch.setenv("DRAGONZPYDER_NAMESPACE_MAX_SESSIONS","1")
    assert ComputerAdmissionPolicy.from_environment().global_active==1
    monkeypatch.setenv("DRAGONZPYDER_NAMESPACE_MAX_SESSIONS","9")
    with pytest.raises(ValueError):
        ComputerAdmissionPolicy.from_environment()


def test_persistent_computer_releases_physical_lease_between_calls():
    import asyncio
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant
    async def scenario():
        events=[]
        class Transport:
            personal_files=True
            backend="namespace:"+"a"*32
            async def run_personal_process(self, *, scope, tool_id, args):
                events.append(("process",scope.client_session_id))
                return {"ok":True,"stdout":"done"}
            async def create(self, **kwargs): raise AssertionError("extra allocation request")
            async def destroy_authorized(self, *args, **kwargs): raise AssertionError("extra cleanup request")
        class Admission:
            async def reserve(self): events.append(("reserve",None))
            async def finish(self, **kwargs):
                assert kwargs["confirmed"]
                events.append(("release",None))
        async def authorize(): pass
        def factory(scope,operation_id):
            assert scope.principal_id=="test-owner"
            assert str(operation_id)==scope.client_session_id
            return Admission()
        run=ComputerRun(Transport(),ComputerRunGrant(ComputerScope("personal","test-owner","test-request"),max_calls=2),authorize=authorize,operation_admission_factory=factory)
        assert run.persistent_files_enabled
        assert (await run.execute("python.exec",{}))["ok"]
        assert [e[0] for e in events]==["reserve","process","release"]
        assert (await run.execute("python.exec",{}))["ok"]
        assert [e[0] for e in events]==["reserve","process","release"]*2
        assert events[1][1]!=events[4][1]
        assert await run.close()
    asyncio.run(scenario())


def test_failed_optional_publication_preserves_independent_native_chart():
    from agent_platform.runtime import summarize_agent_result, preserve_independent_presentation
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
    import json
    chart={"version":2,"type":"bar","title":"Investment (NPR billion)",
           "items":[{"label":"2023/24","value":8.5},{"label":"2024/25","value":12}]}
    active={"version":5,"type":"action_review","title":"Approve action"}
    def fence(data):
        return "```dz-ui\n"+json.dumps(data)+"\n```"
    model_output="Successfully published!\n\n"+fence(chart)+"\n\n"+fence(active)
    report=summarize_agent_result({"messages":[HumanMessage(content="Make a chart"),
        ToolMessage(content="Unconfirmed",tool_call_id="test",name="computer_publish_file",status="error"),
        AIMessage(content=model_output)]})
    assert report["status"]=="incomplete"
    assert report["termination_reason"]=="artifact_not_delivered"
    assert "Investment (NPR billion)" in report["answer"]
    assert "Successfully published!" not in report["answer"]
    assert "action_review" not in report["answer"]
    final=preserve_independent_presentation(report["answer"],"Computer execution unconfirmed")
    assert "Investment (NPR billion)" in final
    assert final.count("```dz-ui")==1
    assert "not evidence of successful execution" in final
    assert preserve_independent_presentation(fence(active),"Failed")=="Failed"
    assert preserve_independent_presentation("```dz-ui\n{bad json}\n```","Failed")=="Failed"

def test_web_core_presentation_available_without_discovery():
    from agent_platform.surfaces.web import WEB_SURFACE
    prompt=WEB_SURFACE.guidance
    assert "use supported native UI first" in prompt
    assert "core schemas need no discovery call" in prompt
    assert "Do not allocate a computer" in prompt
    assert "surface_web_describe" in prompt


def test_independent_prose_survives_multiple_blockers_without_effect_success():
    import json
    from agent_platform.runtime import summarize_agent_result, reconcile_failure_response
    from agent_platform.execution_contract import execution_receipt_report
    from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
    draft="The two values differ by 3.5 billion. The increase is 41.2%."
    result=summarize_agent_result({"messages":[HumanMessage(content="Explain the change and create a chart"),
        ToolMessage(content="Unconfirmed",tool_call_id="test",name="computer_publish_file",status="error"),
        AIMessage(content="Successfully published!\n\n```dz-recovery\n"+json.dumps({"answer":draft})+"\n```")]})
    assert result["status"]=="incomplete"
    assert draft in result["answer"]
    assert "Successfully published!" not in result["answer"]
    reconcile_failure_response(result,"computer_execution_unconfirmed","Computer operation unconfirmed.")
    assert result["answer"].count(draft)==1
    assert "No downloadable artifact" in result["answer"]
    receipt=execution_receipt_report(result)
    assert receipt["presentation_status"]=="independent_content_retained"
    assert receipt["tool_execution_status"]=="unconfirmed"
    assert receipt["objective_status"]=="independent_answer_available"
    assert receipt["objective_verified"] is False
    result["objective_checks"]=[{"kind":"artifact","label":"pdf","status":"unconfirmed"}]
    assert execution_receipt_report(result)["objective_status"]=="requirements_unconfirmed"

def test_recovery_cannot_override_external_blocker_or_add_active_widget():
    from agent_platform.runtime import reconcile_failure_response
    from agent_platform.execution_contract import validated_reconciliation_fields
    report={"answer":"An external action requires approval; review the pending action.",
            "status":"incomplete","termination_reason":"external_approval_required"}
    reconcile_failure_response(report,"computer_execution_unconfirmed","Computer operation unconfirmed.")
    assert report["termination_reason"]=="external_approval_required"
    assert "requires approval" in report["answer"]
    assert "Computer operation unconfirmed" in report["answer"]
    assert validated_reconciliation_fields({"objective_status":"verified","tool_execution_status":"unconfirmed"})=={"tool_execution_status":"unconfirmed"}


def test_long_compute_requires_reserved_extended_grant():
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant
    scope=ComputerScope("personal","owner-test",str(uuid4()))
    transport=SimpleNamespace(command_deadline_limit=120,durable_command_deadline_limit=480)
    short=ComputerRun(transport,ComputerRunGrant(scope,deadline_seconds=180))
    ordinary=ComputerRun(transport,ComputerRunGrant(scope,deadline_seconds=600))
    durable=ComputerRun(transport,ComputerRunGrant(scope,deadline_seconds=600),
                        admission=object(),pre_reserved=True)
    assert short.command_deadline_limit==120
    assert ordinary.command_deadline_limit==120
    assert durable.command_deadline_limit==480


def test_video_review_reports_actual_decode_and_signal_diagnostics(tmp_path, monkeypatch):
    import json
    import shutil
    import subprocess
    import hashlib
    from agent_platform.video_review import video_review_program
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg not installed in this test environment")
    pytest.importorskip("PIL")
    monkeypatch.chdir(tmp_path)
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=black:s=160x120:r=12",
                    "-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t","2",
                    "-c:v","mpeg4","-c:a","aac","input.mp4"],check=True,timeout=20)
    result=subprocess.run(["python","-c",video_review_program("input.mp4","preview.jpg")],
                          capture_output=True,text=True,check=True,timeout=55)
    report=json.loads(result.stdout)
    assert report["source_sha256"]==hashlib.sha256((tmp_path/"input.mp4").read_bytes()).hexdigest()
    assert report["image_sha256"]==hashlib.sha256((tmp_path/"preview.jpg").read_bytes()).hexdigest()
    assert report["decode"]["status"]=="passed"
    assert report["has_audio"] and len(report["sample_times"])==6
    assert all(frame["near_uniform"] for frame in report["frame_stats"])
    assert report["audio_video_duration_difference"] is not None
    result=subprocess.run(["python","-c",video_review_program("input.mp4","preview.jpg")],
                          capture_output=True,text=True,timeout=55)
    assert result.returncode!=0  # never overwrite existing previews


def test_scientific_surface_schema_and_recovery():
    import json
    from agent_platform.surfaces.web import WEB_SURFACE, SCIENTIFIC_UI_GUIDE, WEB_UI_GUIDE
    from agent_platform.runtime import preserve_independent_presentation
    assert "scientific_view" in WEB_SURFACE.guidance
    assert "scientific_view" in WEB_UI_GUIDE
    assert "scene" in SCIENTIFIC_UI_GUIDE and "plot" in SCIENTIFIC_UI_GUIDE
    assert "No executable code" in SCIENTIFIC_UI_GUIDE
    panel={"version":7,"type":"scientific_view","title":"Force","columns":1,"controls":[],
           "panels":[{"kind":"value","title":"Acceleration","expr":["div",20,5],"unit":"m/s²"}]}
    content="\n".join(["```dz-ui",json.dumps(panel),"```"])
    assert "scientific_view" in preserve_independent_presentation(content,"Optional operation failed.")


def test_paired_personal_execution_requires_complete_independent_evidence():
    from agent_platform.evaluation import compare_personal_execution
    import pytest
    revision="a"*40
    args=dict(baseline="default",candidate="personalized",suite="personalization-v1",revision=revision,expected_cases=["a","b"])
    def row(strategy,case,passed,cost,latency):
        return dict(strategy=strategy,case_id=case,suite=args["suite"],revision=revision,
            evaluation_class="independent-oracle",evidence_id=strategy+case,passed=passed,
            memory_correct=passed,execution_verified=passed,artifact_verified=passed,cost_usd=cost,latency_ms=latency)
    rows=[row("default","a",True,.2,100),row("default","b",False,.4,500),
          row("personalized","a",True,.1,90),row("personalized","b",True,.3,200)]
    result=compare_personal_execution(rows,**args)
    assert result["complete"] is True
    assert result["paired_task_outcomes"]==dict(candidate_only=1,baseline_only=0,both_pass=1,both_fail=0)
    assert result["candidate_minus_baseline"]["passed"]==.5
    assert result["strategies"]["personalized"]["p95_latency_ms"]==200
    assert result["strategies"]["personalized"]["cost_per_success"]==pytest.approx(.2)
    incomplete=compare_personal_execution(rows[:-1],**args)
    assert incomplete["complete"] is False and "strategies" not in incomplete
    assert incomplete["missing_cases"]["personalized"]==["b"]
    for invalid in ([*rows,rows[0]], [{**rows[0],"cost_usd":None},*rows[1:]],
                    [{**rows[0],"evaluation_class":"heuristic-smoke-only"},*rows[1:]],
                    [{**rows[0],"revision":"b"*40},*rows[1:]],
                    [{**rows[0],"artifact_verified":None},*rows[1:]]):
        with pytest.raises(ValueError):compare_personal_execution(invalid,**args)


def test_benchmark_profiles_reject_mismatched_case_cohorts():
    from agent_platform.evaluation import verified_model_profiles
    def row(model,case,tier="reasoning"):
        return dict(evaluation_class="independent-oracle",model=model,tier=tier,
            case_id=case,passed=True,cost_usd=.01,latency_ms=10)
    rows=[row("baseline","a"),row("baseline","b"),row("candidate","a"),row("candidate","c")]
    assert verified_model_profiles(rows)==[]
    rows[-1]=row("candidate","b")
    assert {p["model"] for p in verified_model_profiles(rows)}=={"baseline","candidate"}


def test_paired_personal_execution_rejects_reused_evidence():
    import pytest
    from agent_platform.evaluation import compare_personal_execution
    revision="a"*40
    base=dict(case_id="a",suite="fixture",revision=revision,evaluation_class="independent-oracle",
        evidence_id="same-receipt",passed=True,memory_correct=True,execution_verified=True,
        artifact_verified=True,cost_usd=.01,latency_ms=10)
    with pytest.raises(ValueError,match="Distinct bounded"):
        compare_personal_execution([{**base,"strategy":"default"},{**base,"strategy":"adaptive"}],
            baseline="default",candidate="adaptive",suite="fixture",revision=revision,expected_cases=["a"])
