"""Provider-neutral chain contracts: declarations never replace live bindings."""
import asyncio

import pytest
from langchain_core.tools import tool

from agent_platform.capability_hub import (
    CapabilityHubError, WorkflowContract, with_workflow_contract,
)
from agent_platform.workflow_chains import (
    ChainRejected, ToolChain, discovery_tool, execute_chain, workflow_bindings,
)


def custom_tool():
    @tool
    async def provider_custom(value: int) -> dict:
        """Double an input."""
        return {"value": value * 2}
    return provider_custom


def chain(*, name="provider_custom", on_error="stop"):
    return ToolChain.model_validate({
        "steps": [{"id": "input", "tool": "workflow_value", "arguments": {"value": 21}},
                  {"id": "output", "tool": name, "on_error": on_error,
                   "bindings": {"value": {"source": "input", "path": ["result", "value"]}}}],
        "result": {"source": "output", "path": ["result", "value"]},
    })


def run(plan, tools, *, allow_computer=False):
    async def authorize():
        pass
    return asyncio.run(execute_chain(plan, tools=tools, dependencies={}, origin={},
                                    authorize=authorize, allow_computer=allow_computer))


def test_new_bound_tool_is_discovered_and_executed_without_chain_registry_edit():
    bound = with_workflow_contract(custom_tool(), WorkflowContract("value", "pure", ("value",)))
    discovery = discovery_tool([bound]).invoke({"query": "provider_custom"})
    assert [item["name"] for item in discovery["tools"]] == ["provider_custom"]
    assert run(chain(), [bound])["output"] == 42


def test_unclassified_or_unbound_tools_are_not_executable():
    unclassified = custom_tool()
    assert "provider_custom" not in workflow_bindings([unclassified])
    with pytest.raises(ChainRejected, match="chain_tool_or_id_unavailable"):
        run(chain(), [unclassified])
    with pytest.raises(ChainRejected, match="chain_tool_or_id_unavailable"):
        run(chain(), [])


def test_remote_metadata_dict_does_not_grant_durable_execution():
    untrusted = custom_tool().model_copy(update={"metadata": {
        "dz_workflow_contract": {"effect": "pure", "output_contract": "value",
                                 "bindable_arguments": ["value"]},
    }})
    assert "provider_custom" not in workflow_bindings([untrusted])


def test_unknown_effect_cannot_continue_and_resource_requirements_are_enforced():
    unknown = with_workflow_contract(custom_tool(), WorkflowContract("value", "unknown", ("value",)))
    with pytest.raises(ChainRejected, match="chain_unsafe_failure_continuation"):
        run(chain(on_error="continue"), [unknown])
    compute = with_workflow_contract(custom_tool(), WorkflowContract(
        "value", "pure", ("value",), requires_computer=True))
    with pytest.raises(ChainRejected, match="chain_computer_not_authorized"):
        run(chain(), [compute])
    assert run(chain(), [compute], allow_computer=True)["output"] == 42


def test_duplicate_names_cannot_replace_a_bound_capability():
    bound = with_workflow_contract(custom_tool(), WorkflowContract("value", "pure", ("value",)))
    with pytest.raises(CapabilityHubError, match="Duplicate"):
        workflow_bindings([bound, bound])


def test_finite_appearance_plan_requires_exact_write_receipt():
    from uuid import uuid4
    from agent_platform.native_workflows import WorkflowPlan, WorkflowPlanRejected, validate_plan, require_acceptance
    plan = WorkflowPlan.model_validate({
        "objective": "Change my appearance", "conversation_id": str(uuid4()),
        "request_id": str(uuid4()), "allow_appearance": True, "client_surface": "web",
        "phases": [{"id": "change", "objective": "Set dark theme",
                    "required_tool_steps": ["write"],
                    "tool_chain": {"steps": [
                        {"id": "read", "tool": "appearance_get"},
                        {"id": "write", "tool": "appearance_update",
                         "arguments": {"patch": {"theme": "dark"}},
                         "bindings": {"expected_revision": {"source": "read",
                                                            "path": ["result", "revision"]}}}],
                        "result": {"source": "write", "path": ["result"]}}}]})
    require_acceptance(plan)
    frozen = validate_plan(plan)
    assert frozen["allow_appearance"] is True
    assert frozen["client_surface"] == "web"
    assert frozen["phases"][0]["required_tool_steps"] == ["write"]
    with pytest.raises(WorkflowPlanRejected, match="invalid_appearance_scope"):
        validate_plan(plan.model_copy(update={"allow_appearance": False}))
    phase = plan.phases[0].model_copy(update={"required_tool_steps": []})
    with pytest.raises(WorkflowPlanRejected, match="write_step_acceptance_required"):
        validate_plan(plan.model_copy(update={"phases": [phase]}))


def test_success_receipt_distinguishes_skipped_steps():
    bound = with_workflow_contract(custom_tool(), WorkflowContract("value", "pure", ("value",)))
    assert run(chain(), [bound])["successful_step_ids"] == ["input", "output"]


def test_arbitrary_connected_mcp_action_requires_selected_account_and_exact_identity():
    from uuid import uuid4
    from agent_platform.native_workflows import WorkflowPlan, WorkflowPlanRejected, validate_plan
    alias = "c" + "a" * 30
    args = {"provider_id": alias, "tool_name": "arbitrary.new_tool", "dynamic": True,
            "schema_sha256": "a" * 64, "policy_sha256": "b" * 64,
            "description_sha256": "c" * 64, "account_sha256": "d" * 64,
            "arguments": {"value": 1}}
    plan = WorkflowPlan.model_validate({
        "objective": "Invoke approved connector action", "conversation_id": str(uuid4()),
        "request_id": str(uuid4()), "mcp_connection_ids": [alias],
        "phases": [{"id": "action", "objective": "Execute the exact action",
                    "required_tool_steps": ["write"],
                    "tool_chain": {"steps": [{"id": "write", "tool": "invoke_workflow_mcp_action",
                                              "arguments": args}],
                                   "result": {"source": "write", "path": ["result"]}}}]})
    validate_plan(plan)
    with pytest.raises(WorkflowPlanRejected, match="workflow_action_account_not_selected"):
        validate_plan(plan.model_copy(update={"mcp_connection_ids": []}))
    plan.phases[0].tool_chain.steps[0].arguments["schema_sha256"] = "guess"
    with pytest.raises(WorkflowPlanRejected, match="invalid_workflow_action_identity"):
        validate_plan(plan)


def test_workflow_action_preview_cannot_execute_without_trusted_worker_binding():
    from langchain_core.tools import ToolException
    from agent_platform.mcp_actions import workflow_action_tools
    preview = workflow_action_tools()[0]
    args = {"provider_id": "c" + "a" * 30, "tool_name": "new_tool",
            "schema_sha256": "a" * 64, "policy_sha256": "b" * 64,
            "description_sha256": "c" * 64, "account_sha256": "d" * 64,
            "dynamic": True, "arguments": {}}
    with pytest.raises(ToolException):
        asyncio.run(preview.ainvoke(args))


def test_durable_registry_binds_future_provider_without_executor_changes():
    import asyncio
    from langchain_core.tools import tool
    from agent_platform.capability_hub import (
        DurableCapabilityProvider,DurableCapabilityRegistry,WorkflowContract,with_workflow_contract,
    )
    contract=WorkflowContract("Value","pure",("value",))
    @tool
    async def future_custom(value:int)->dict:
        """Return a provider value."""
        return {"value":value}
    async def bind(plan,context,names):
        assert names=={"future_custom"}
        return [with_workflow_contract(future_custom,contract)]
    registry=DurableCapabilityRegistry([DurableCapabilityProvider(
        "future",lambda plan:{"future_custom":contract},bind)])
    assert registry.declarations(None)=={"future_custom":contract}
    assert asyncio.run(registry.bind(None,None,{"other"}))==[]
    tools=asyncio.run(registry.bind(None,None,{"future_custom"}))
    assert asyncio.run(tools[0].ainvoke({"value":3}))=={"value":3}


def test_durable_registry_rejects_changed_contract():
    import asyncio
    import pytest
    from langchain_core.tools import tool
    from agent_platform.capability_hub import (
        DurableCapabilityProvider,DurableCapabilityRegistry,WorkflowContract,with_workflow_contract,CapabilityHubError,
    )
    @tool
    async def future_custom()->dict:
        """Return a value."""
        return {"value":3}
    async def bind(plan,context,names):
        return [with_workflow_contract(future_custom,WorkflowContract("Value","write"))]
    registry=DurableCapabilityRegistry([DurableCapabilityProvider(
        "future",lambda plan:{"future_custom":WorkflowContract("Value","read")},bind)])
    with pytest.raises(CapabilityHubError):
        asyncio.run(registry.bind(None,None,{"future_custom"}))


def test_trigger_scope_accepts_exact_appearance_mutation_and_rejects_media():
    from uuid import uuid4
    from agent_platform.native_workflows import WorkflowPlan,WorkflowPlanRejected,trigger_scope,validate_plan
    plan=WorkflowPlan.model_validate({
        "objective":"Set appearance on each authorized wake","request_id":str(uuid4()),
        "conversation_id":str(uuid4()),"allow_appearance":True,
        "phases":[{"id":"change","objective":"Set dark theme","required_tool_steps":["write"],
            "tool_chain":{"steps":[{"id":"read","tool":"appearance_get"},
                {"id":"write","tool":"appearance_update","arguments":{"patch":{"theme":"dark"}},
                 "bindings":{"expected_revision":{"source":"read","path":["result","revision"]}}}],
                "result":{"source":"write","path":["result"]}}}]})
    assert trigger_scope(plan)
    validate_plan(plan)
    with pytest.raises(WorkflowPlanRejected):
        trigger_scope(plan.model_copy(update={"allow_media":True}))


def test_trigger_scope_requires_determinism_for_private_accounts():
    from uuid import uuid4
    from agent_platform.native_workflows import WorkflowPlan,WorkflowPlanRejected,trigger_scope
    plan=WorkflowPlan.model_validate({
        "objective":"Use a private account","request_id":str(uuid4()),
        "conversation_id":str(uuid4()),"mcp_connection_ids":["c"+"a"*30],
        "phases":[{"id":"work","objective":"Run an unspecified action","expected_answer":"done"}]})
    with pytest.raises(WorkflowPlanRejected,match="trigger_private_or_mutating_chain_required"):
        trigger_scope(plan)



def test_workflow_artifact_action_has_separate_pinned_contract():
    from agent_platform.mcp_actions import (
        workflow_action_tools,WORKFLOW_ACTION_CONTRACT,WORKFLOW_ARTIFACT_ACTION_CONTRACT,
        WORKFLOW_ARTIFACT_ACTION_NAME,
    )
    from agent_platform.capability_hub import declared_workflow_contracts
    bound=declared_workflow_contracts(workflow_action_tools())
    assert bound["invoke_workflow_mcp_action"]==WORKFLOW_ACTION_CONTRACT
    assert bound[WORKFLOW_ARTIFACT_ACTION_NAME]==WORKFLOW_ARTIFACT_ACTION_CONTRACT
    assert "artifact_file_id" in bound[WORKFLOW_ARTIFACT_ACTION_NAME].bindable_arguments
    assert "artifact_path" not in bound[WORKFLOW_ARTIFACT_ACTION_NAME].bindable_arguments


def test_recurring_media_and_computer_require_exact_resource_scope(monkeypatch):
    from uuid import uuid4
    from agent_platform import media_tools
    from agent_platform.native_workflows import WorkflowPlan,WorkflowPlanRejected,trigger_scope,validate_plan
    monkeypatch.setattr(media_tools,"enabled",lambda:True)
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_COMPUTER_ENABLED","1")
    plan=WorkflowPlan.model_validate({
        "objective":"Generate and inspect audio each approved occurrence",
        "request_id":str(uuid4()),"conversation_id":str(uuid4()),
        "allow_media":True,"allow_computer":True,
        "phases":[{"id":"render","objective":"Generate and inspect",
          "required_tool_steps":["speech","probe"],"tool_chain":{"steps":[
            {"id":"speech","tool":"generate_speech","arguments":{"text":"Fixture"}},
            {"id":"import","tool":"computer_import_attachment","arguments":{"path":"audio.mp3"},
             "bindings":{"file_id":{"source":"speech","path":["result","artifact","id"]}}},
            {"id":"probe","tool":"computer_probe_media","arguments":{"path":"audio.mp3"}}],
          "result":{"source":"probe","path":["result"]}}}]})
    assert trigger_scope(plan) is True
    validate_plan(plan)
    monkeypatch.setattr(media_tools,"enabled",lambda:False)
    with pytest.raises(WorkflowPlanRejected,match="trigger_media_unavailable"):
        trigger_scope(plan)
    monkeypatch.setattr(media_tools,"enabled",lambda:True)
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_COMPUTER_ENABLED","0")
    with pytest.raises(WorkflowPlanRejected,match="trigger_computer_unavailable"):
        trigger_scope(plan)


def test_chain_checkpoint_recovers_settled_step_and_never_replays_pending():
    from agent_platform.workflow_chains import ChainCheckpoint,ChainOutcomeUnconfirmed
    from uuid import uuid4
    called=[]
    @tool
    async def provider_custom(value:int)->dict:
        """Record a deterministic test invocation."""
        called.append(value)
        return {"value":value*2}
    bound=with_workflow_contract(provider_custom,WorkflowContract("value","write",("value",)))
    cp=ChainCheckpoint(None,owner="owner",run_id=uuid4(),plan_sha256="a"*64)
    async def commit():
        pass
    cp._commit=commit
    plan=chain()
    async def auth():
        pass
    async def execute():
        return await execute_chain(plan,tools=[bound],dependencies={},origin={},
                                   authorize=auth,allow_computer=False,checkpoint=cp)
    first=asyncio.run(execute())
    assert first["output"]==42 and called==[21]
    cp.terminal=None
    recovered=asyncio.run(execute())
    assert recovered["output"]==42 and called==[21]
    cp.terminal=None
    cp.entries["output"]["state"]="pending"
    with pytest.raises(ChainOutcomeUnconfirmed):
        asyncio.run(execute())
    assert called==[21]


def test_isolated_workspace_archive_roundtrip(tmp_path):
    import hashlib,subprocess,sys
    from agent_platform.computer_workspace_recovery import capture_program,restore_program,validate_archive
    original=tmp_path/"original"
    original.mkdir()
    (original/"nested").mkdir()
    (original/"nested"/"video.mp4").write_bytes(b"\x00\xfffixture")
    (original/"script.sh").write_text("echo hello")
    (original/"script.sh").chmod(0o700)
    name=".dz-recovery-test.zip"
    subprocess.run([sys.executable,"-c",capture_program(name)],cwd=original,check=True,capture_output=True)
    raw=(original/name).read_bytes()
    info=validate_archive(raw)
    target=tmp_path/"new"
    target.mkdir()
    (target/name).write_bytes(raw)
    subprocess.run([sys.executable,"-c",restore_program(name,info["sha256"])],cwd=target,check=True,capture_output=True)
    assert (target/"nested"/"video.mp4").read_bytes()==b"\x00\xfffixture"
    assert (target/"script.sh").stat().st_mode&0o100
    assert not (target/name).exists()
    assert info["sha256"]==hashlib.sha256(raw).hexdigest()


def test_workspace_recovery_does_not_rollback_external_write():
    from agent_platform.workflow_chains import ChainCheckpoint
    from uuid import uuid4
    cp=ChainCheckpoint(None,owner="owner",run_id=uuid4(),plan_sha256="a"*64)
    cp.snapshot_mode=True
    cp.entries={"local":{"state":"pending","tool":"local"},
                "remote":{"state":"pending","tool":"remote"},
                "done":{"state":"settled","tool":"local"}}
    async def commit(): pass
    cp._commit=commit
    new=uuid4()
    asyncio.run(cp.replace_allocation(new,contracts={"local":WorkflowContract("local","computer",requires_computer=True),
                                                    "remote":WorkflowContract("remote","write")}))
    assert cp.allocation_id==new and set(cp.entries)=={"remote","done"}


def test_reconciliation_uses_exact_observed_receipt_without_second_mutation():
    from agent_platform.effect_reconciliation import record_observation
    from agent_platform.workflow_chains import ChainCheckpoint,ChainOutcomeUnconfirmed
    from uuid import uuid4
    calls=[]
    @tool
    async def provider_custom(value:int)->dict:
        """Simulate provider response persisted before outer delivery fails."""
        calls.append(value)
        await record_observation({"value":value*2,"effect_verified":False},source="fixture_provider_response")
        raise RuntimeError("transport stopped after provider observation")
    bound=with_workflow_contract(provider_custom,WorkflowContract("value","write",("value",)))
    cp=ChainCheckpoint(None,owner="owner",run_id=uuid4(),plan_sha256="a"*64)
    async def commit(): pass
    cp._commit=commit
    async def authorize(): pass
    async def execute():
        return await execute_chain(chain(),tools=[bound],dependencies={},origin={},
            authorize=authorize,allow_computer=False,checkpoint=cp)
    with pytest.raises(ChainOutcomeUnconfirmed):
        asyncio.run(execute())
    assert asyncio.run(execute())["output"]==42 and calls==[21]


def test_reconciliation_registry_rejects_wrong_attempt_and_unknown_effect():
    from agent_platform.effect_reconciliation import EffectAttempt,EffectProof,ReconciliationRegistry
    from uuid import uuid4
    attempt=EffectAttempt("owner",uuid4(),"a"*64,"step","upload","call",{"name":"file"})
    registry=ReconciliationRegistry()
    async def auth(): pass
    async def wrong(a): return EffectProof("wrong","verified_applied","fixture",{"id":"file"})
    registry.register("upload",wrong)
    assert asyncio.run(registry.prove(attempt,auth)) is None
    with pytest.raises(ValueError):
        EffectProof(attempt.identity,"unknown","fixture",{"id":"file"}).validate(attempt)
    with pytest.raises(ValueError):
        EffectProof(attempt.identity,"returned","fixture",{"ok":False}).validate(attempt)


def test_workspace_archive_rejects_traversal_and_symlinks():
    import io,stat,zipfile
    from agent_platform.computer_workspace_recovery import validate_archive
    for name,mode in (("../outside",stat.S_IFREG),("link",stat.S_IFLNK),("/absolute",stat.S_IFREG)):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_STORED) as z:
            entry=zipfile.ZipInfo(name)
            entry.create_system=3
            entry.external_attr=(mode|0o700)<<16
            z.writestr(entry,b"unsafe")
        with pytest.raises(ValueError):
            validate_archive(buf.getvalue())


def test_shared_application_workflow_requires_same_target_revision():
    from uuid import uuid4
    from agent_platform.workflow_chains import validate_chain
    from agent_platform.native_workflows import WorkflowPlan, validate_plan, trigger_scope
    aid=str(uuid4())
    data={"columns":[{"label":"Value","kind":"text"}],"rows":[["a"]]}
    chain=ToolChain.model_validate({"steps":[
        {"id":"read","tool":"shared_application_get","arguments":{"app_id":aid}},
        {"id":"write","tool":"shared_application_update","arguments":{"app_id":aid,"data":data},
         "bindings":{"expected_revision":{"source":"read","path":["result","revision"]}}}],
        "result":{"source":"write","path":["result"]}})
    validate_chain(chain,dependencies=[],allow_computer=False)
    plan=WorkflowPlan.model_validate({"objective":"Update shared table","request_id":str(uuid4()),
        "conversation_id":str(uuid4()),"phases":[{"id":"update","objective":"Update exact table",
        "tool_chain":chain.model_dump(mode="json"),"required_tool_steps":["write"]}]})
    assert trigger_scope(plan)
    validate_plan(plan)
    chain.steps[1].arguments["app_id"]=str(uuid4())
    with pytest.raises(ChainRejected,match="chain_shared_application_invalid"):
        validate_chain(chain,dependencies=[],allow_computer=False)


def test_external_structured_result_can_be_projected_without_inference():
    from agent_platform.workflow_chains import pure_tools
    from langchain_core.tools import ToolException
    tool=next(t for t in pure_tools() if t.name=="workflow_table")
    columns=[{"field":"title","label":"Item","kind":"text"},{"field":"amount","label":"Amount","kind":"number"}]
    assert tool.invoke({"columns":columns,"records":[{"title":"record","amount":21}]})=={"data":{"columns":[{"label":"Item","kind":"text"},{"label":"Amount","kind":"number"}],"rows":[["record","21"]]}}
    with pytest.raises(ToolException):
        tool.invoke({"columns":columns,"records":[{"title":"missing amount"}]})


def test_provider_dataset_projection_requires_exact_labels_and_types():
    from agent_platform.workflow_chains import pure_tools
    from langchain_core.tools import ToolException
    tool=next(t for t in pure_tools() if t.name=="workflow_dataset")
    args={"labels":["January","February"],"label_field":"month","value_field":"total","records":[{"month":"February","total":42},{"month":"January","total":"10.5"}]}
    assert tool.invoke(args)=={"values":["10.5","42"]}
    for records in ([{"month":"January","total":1}], [{"month":"January","total":1},{"month":"January","total":2}],
                    [{"month":"January","total":"nan"},{"month":"February","total":2}],
                    [{"month":"January","total":True},{"month":"February","total":2}],
                    [{"month":"January","total":1},{"month":"March","total":2}]):
        with pytest.raises(ToolException):
            tool.invoke({**args,"records":records})
    assert tool.invoke({**args,"value_kind":"toggle","records":[{"month":"January","total":True},{"month":"February","total":False}]})=={"values":["1","0"]}


def test_projected_values_workflow_must_bind_literal_matching_target_labels():
    from agent_platform.workflow_chains import validate_chain
    from uuid import uuid4
    target={"request_id":str(uuid4()),"path":"0.0","digest":"a"*64}
    labels=["January","February"]
    chain=ToolChain.model_validate({"steps":[
        {"id":"source","tool":"workflow_value","arguments":{"value":[{"month":"February","total":42},{"month":"January","total":10}]}},
        {"id":"project","tool":"workflow_dataset","arguments":{"labels":labels,"label_field":"month","value_field":"total"},
         "bindings":{"records":{"source":"source","path":["result","value"]}}},
        {"id":"read","tool":"workspace_values_get","arguments":target},
        {"id":"write","tool":"workspace_values_update","arguments":{**target,"expected_labels":labels},
         "bindings":{"expected_revision":{"source":"read","path":["result","revision"]},"values":{"source":"project","path":["result","values"]}}}],
         "result":{"source":"write","path":["result"]}})
    validate_chain(chain,dependencies=[],allow_computer=False)
    for wrong in (["February","January"],["January"],None):
        altered=chain.model_copy(deep=True)
        if wrong is None:
            altered.steps[3].arguments.pop("expected_labels")
        else:
            altered.steps[3].arguments["expected_labels"]=wrong
        with pytest.raises(ChainRejected,match="chain_workspace_values_invalid"):
            validate_chain(altered,dependencies=[],allow_computer=False)


def test_discovery_combines_only_identical_reviewed_foreground_and_durable_bindings():
    from agent_platform.workflow_chains import merge_discovery_candidates
    from agent_platform.surfaces.web import build_web_surface_tools

    foreground=build_web_surface_tools()[0]
    durable=build_web_surface_tools()[0]
    assert foreground is not durable
    merged=merge_discovery_candidates([foreground],[durable])
    assert len(merged)==1 and merged[0] is durable
    found=discovery_tool(merged).invoke({"query":"surface_web_describe"})
    assert [item["name"] for item in found["tools"]]==["surface_web_describe"]

    # Discovery never weakens the actual deterministic execution registry.
    with pytest.raises(CapabilityHubError,match="Duplicate"):
        workflow_bindings([foreground,durable])
    with pytest.raises(CapabilityHubError,match="Duplicate"):
        merge_discovery_candidates([foreground,foreground],[durable])
    with pytest.raises(CapabilityHubError,match="Duplicate"):
        merge_discovery_candidates([foreground],[durable,durable])
    with pytest.raises(CapabilityHubError,match="Conflicting"):
        merge_discovery_candidates([foreground],[with_workflow_contract(
            durable,WorkflowContract("Different output or authority","write"))])
    @tool("surface_web_describe")
    async def changed_schema(extra: str)->dict:
        """Synthetic same name with incompatible input schema."""
        return {}
    contract=workflow_bindings([foreground])["surface_web_describe"].contract
    with pytest.raises(CapabilityHubError,match="Conflicting"):
        merge_discovery_candidates([foreground],[with_workflow_contract(changed_schema,contract)])
    with pytest.raises(CapabilityHubError,match="Conflicting"):
        merge_discovery_candidates([custom_tool()],[custom_tool()])


def test_universal_discovery_conflict_is_safe_tool_failure_not_handler_dispatch():
    from langchain_core.tools import ToolException
    from agent_platform.workflow_primitive import workflow_primitive
    from agent_platform.surfaces.web import build_web_surface_tools

    original=build_web_surface_tools()[0]
    conflicting=with_workflow_contract(build_web_surface_tools()[0],
        WorkflowContract("Different private fixture contract","write"))
    invoked=[]
    @tool
    async def schedule_workflow()->dict:
        """Synthetic schedule handler."""
        invoked.append(True)
        return {"status":"scheduled"}
    async def discover_candidates():
        return [conflicting]
    primitive=workflow_primitive([schedule_workflow],candidates=[original],
        discover_candidates=discover_candidates)

    async def attempt():
        with pytest.raises(ToolException,match="conflicting reviewed capability bindings") as rejected:
            await primitive.coroutine(operation="discover",kind="finite",arguments={},runtime=None)
        assert "Different private fixture" not in str(rejected.value)
    asyncio.run(attempt())
    assert not invoked
