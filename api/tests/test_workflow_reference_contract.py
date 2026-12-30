"""Regression tests for model-generated workflow references observed in production."""
import asyncio

import pytest

from agent_platform.workflow_chains import (
    ChainRejected, ToolChain, discovery_tool, execute_chain, validate_chain,
)


def plan(steps, result):
    return ToolChain.model_validate({"steps": steps, "result": result})


def ref(source, *path):
    return {"source": source, "path": list(path)}


def validate(chain):
    return validate_chain(chain, dependencies=[], allow_computer=False)


def execute(chain):
    async def authorize():
        pass
    return asyncio.run(execute_chain(
        chain, tools=[], dependencies={}, origin={},
        authorize=authorize, allow_computer=False,
    ))


def test_production_literal_reference_regression():
    steps = [{"id": "say", "tool": "workflow_value", "arguments": {"value": "helo"}}]
    invalid = plan(steps, ref("say", "value"))
    with pytest.raises(ChainRejected, match="chain_reference_path_invalid"):
        validate(invalid)
    repaired = plan(steps, ref("say", "result", "value"))
    validate(repaired)
    assert execute(repaired)["answer"] == "helo"


@pytest.mark.parametrize("threshold,expected", [(100, True), (120, False)])
def test_conditional_result_binding_and_skip(threshold, expected):
    chain = plan([
        {"id": "total", "tool": "workflow_sum",
         "arguments": {"values": [35, 45, 30]}},
        {"id": "check", "tool": "workflow_compare",
         "arguments": {"right": threshold, "operator": "gt"},
         "bindings": {"left": ref("total", "result", "value")}},
        {"id": "answer", "tool": "workflow_value",
         "arguments": {"value": "THRESHOLD_REACHED"},
         "when": ref("check", "result", "value")},
    ], ref("answer"))
    validate(chain)
    result = execute(chain)
    if expected:
        assert result["output"] == {"ok": True, "result": {"value": "THRESHOLD_REACHED"}}
        assert result["successful_tools"][-1] == "workflow_value"
    else:
        assert result["output"] == {"ok": False, "skipped": True}
        assert "workflow_value" not in result["successful_tools"]


@pytest.mark.parametrize("path", [
    ["value"], ["result", "wrong"], ["result", "value", "child"], ["ok", "child"],
])
def test_bad_static_paths_rejected(path):
    chain = plan([{"id": "total", "tool": "workflow_sum",
                   "arguments": {"values": [1, 2]}}], ref("total", *path))
    with pytest.raises(ChainRejected, match="chain_reference_path_invalid"):
        validate(chain)


def test_binding_and_boolean_contracts_are_checked_before_dispatch():
    steps = [{"id": "total", "tool": "workflow_sum", "arguments": {"values": [1]}}]
    bad_binding = plan(steps + [
        {"id": "check", "tool": "workflow_compare", "arguments": {"right": 1},
         "bindings": {"left": ref("total", "value")}},
    ], ref("check", "result", "value"))
    with pytest.raises(ChainRejected, match="chain_reference_path_invalid"):
        validate(bad_binding)
    bad_condition = plan(steps + [
        {"id": "answer", "tool": "workflow_value", "arguments": {"value": "yes"},
         "when": ref("total", "result", "value")},
    ], ref("answer"))
    with pytest.raises(ChainRejected, match="chain_condition_not_boolean"):
        validate(bad_condition)


def test_dynamic_nested_payload_and_dependency_paths_remain_valid():
    chain = plan([{"id": "payload", "tool": "workflow_value",
                   "arguments": {"value": {"items": ["a", "b"]}}}],
                 ref("payload", "result", "value", "items", 1))
    validate(chain)
    assert execute(chain)["answer"] == "b"
    dependent = plan([{"id": "value", "tool": "workflow_value",
                       "bindings": {"value": ref("phase:prior", "output", "nested")}}],
                     ref("value", "result", "value"))
    validate_chain(dependent, dependencies=["prior"], allow_computer=False)


def test_discovery_advertises_addressable_schema():
    result = discovery_tool([]).invoke({"query": "workflow_sum"})
    tool = next(t for t in result["tools"] if t["name"] == "workflow_sum")
    assert tool["reference_examples"]["value"] == ["result", "value"]
    assert tool["output_schema"]["oneOf"][0]["properties"]["result"]["properties"]["value"] == {"type": "number"}
    assert '["result","value"]' in result["reference_contract"]


def test_invalid_tool_arguments_identify_the_failing_step():
    from agent_platform.workflow_chains import ChainFailure
    chain = plan([{"id": "total", "tool": "workflow_sum", "arguments": {}}],
                 ref("total", "result", "value"))
    with pytest.raises(ChainFailure, match="chain_tool_arguments_invalid") as failure:
        execute(chain)
    assert failure.value.step_id == "total"
    assert failure.value.tool_name == "workflow_sum"


def test_native_tool_outcomes_detect_semantic_failures():
    import json
    from langchain_core.messages import ToolMessage
    from agent_platform.tool_outcomes import tool_outcome
    for name, payload in [
        ("computer_shell", {"exit_code": 1}),
        ("computer_python", {"timed_out": True}),
        ("schedule_workflow", {"state": "blocked"}),
        ("select_capabilities", {"status": "failed"}),
    ]:
        message = ToolMessage(name=name, tool_call_id="x", content=json.dumps(payload))
        assert tool_outcome(message) == "failed"


def test_scheduled_appearance_chain_reuses_live_revision_and_literal_patch():
    from agent_platform.product_appearance import appearance_tools
    from contextlib import asynccontextmanager
    import json
    class DB:
        row=None
        @asynccontextmanager
        async def transaction(self):
            yield
        async def execute(self,*args):
            pass
        async def fetchrow(self,sql,*args):
            if "INSERT INTO dz_personal_appearance" in sql:
                self.row={"revision":args[1],"preferences":json.loads(args[2])}
            return self.row
    db=DB()
    @asynccontextmanager
    async def database():
        yield db
    async def auth():
        pass
    tools=appearance_tools(owner="fixture",db_factory=database,authorize=auth)
    steps=[{"id":"read","tool":"appearance_get"},
        {"id":"change","tool":"appearance_update","arguments":{"patch":{"workspacePreset":"research"}},
         "bindings":{"expected_revision":ref("read","result","revision")}}]
    chain=plan(steps,ref("change","result","preferences","workspacePreset"))
    validate(chain)
    result=asyncio.run(execute_chain(chain,tools=tools,dependencies={},origin={},authorize=auth,allow_computer=False))
    assert result["answer"]=="research"
    assert db.row["revision"]==1
    assert result["successful_tools"]==["appearance_get","appearance_update"]
    for invalid in [
        {**steps[1],"arguments":{"patch":{"owner_id":"other"}}},
        {**steps[1],"bindings":{"expected_revision":ref("origin","revision")}},
        {**steps[1],"on_error":"continue"},
        {**steps[1],"arguments":{},"bindings":{"patch":ref("read","result","preferences")}},
    ]:
        with pytest.raises(ChainRejected):
            validate(plan([steps[0],invalid],ref("change")))

def test_workspace_workflow_requires_exact_target_revision_and_literal_values():
    from uuid import uuid4
    target={"request_id":str(uuid4()),"path":"0.1","digest":"a"*64}
    read={"id":"read","tool":"workspace_values_get","arguments":target}
    write={"id":"write","tool":"workspace_values_update","arguments":{**target,"values":["2","3"]},
           "bindings":{"expected_revision":ref("read","result","revision")}}
    validate(plan([read,write],ref("write","result","values")))
    for invalid in [
        {**write,"arguments":{**write["arguments"],"digest":"b"*64}},
        {**write,"arguments":{**write["arguments"],"path":"0.2"}},
        {**write,"arguments":{**write["arguments"],"values":["=SUM(A1:A2)","3"]}},
        {**write,"bindings":{"expected_revision":ref("origin","revision")}},
        {**write,"on_error":"continue"},
        {**write,"arguments":{**write["arguments"],"owner":"another"}},
    ]:
        with pytest.raises(ChainRejected):
            validate(plan([read,invalid],ref("write")))
    with pytest.raises(ChainRejected):
        validate(plan([{**write,"arguments":{**write["arguments"],"expected_revision":0},"bindings":{}}],ref("write")))


def test_workspace_dataset_update_disallowed_in_foreground():
    from uuid import uuid4
    from langchain_core.tools import ToolException
    from agent_platform.workspace_state import workspace_value_tools
    async def authorize():
        raise AssertionError("Must refuse before database access")
    bound=workspace_value_tools(owner="fixture",conversation_id=uuid4(),db_factory=None,authorize=authorize)
    update=next(t for t in bound if t.name=="workspace_values_update")
    with pytest.raises(ToolException):
        asyncio.run(update.ainvoke({"request_id":str(uuid4()),"path":"0.1","digest":"a"*64,
                                    "expected_revision":1,"values":["2","3"]}))

def test_saved_dataset_workflow_commits_exact_values_and_rejects_stale_and_other_conversations(monkeypatch):
    from contextlib import asynccontextmanager
    from uuid import uuid4
    from fastapi import HTTPException
    from agent_platform import workspace_state
    from agent_platform.workflow_chains import ChainOutcomeUnconfirmed
    from langchain_core.tools import ToolException
    cid,rid=uuid4(),uuid4()
    target={"request_id":str(rid),"path":"0.1","digest":"a"*64}
    key=("fixture",cid,rid,"0.1","a"*64)
    rows={key:{"revision":1,"values":["1","2"],"kind":"numeric"}}
    async def check(db,owner,conversation_id,request_id,path,digest):
        identity=(owner,conversation_id,request_id,path,digest)
        if identity not in rows:
            raise HTTPException(404,"Not found")
        return identity
    async def read(db,identity):
        row=rows[identity]
        return {"revision":row["revision"],"values":list(row["values"])}
    async def write(db,owner,conversation_id,request_id,path,digest,payload,*,require_existing_kind=False,expected_labels=None):
        identity=(owner,conversation_id,request_id,path,digest)
        row=rows[identity]
        assert require_existing_kind
        assert expected_labels is None, "This legacy literal-value fixture has no labelled projection"
        if row["revision"]!=payload.expected_revision or row["kind"]!=payload.value_kind:
            raise HTTPException(409,"Conflict")
        row.update(revision=row["revision"]+1,values=list(payload.values))
        return await read(db,identity)
    monkeypatch.setattr(workspace_state,"_workspace_value_key",check)
    monkeypatch.setattr(workspace_state,"_read_workspace_values",read)
    monkeypatch.setattr(workspace_state,"_write_workspace_values",write)
    @asynccontextmanager
    async def database():
        yield object()
    async def auth():
        pass
    bound=workspace_state.workspace_value_tools(owner="fixture",conversation_id=cid,db_factory=database,authorize=auth,durable=True)
    steps=[{"id":"read","tool":"workspace_values_get","arguments":target},
        {"id":"write","tool":"workspace_values_update","arguments":{**target,"values":["9","10"]},
         "bindings":{"expected_revision":ref("read","result","revision")}}]
    chain=plan(steps,ref("write","result","values"))
    result=asyncio.run(execute_chain(chain,tools=bound,dependencies={},origin={},authorize=auth,allow_computer=False))
    assert result["output"]==["9","10"] and rows[key]["revision"]==2
    stale=plan([{"id":"write","tool":"workspace_values_update","arguments":{**target,"expected_revision":1,"values":["3","4"]}}],ref("write"))
    with pytest.raises(ChainOutcomeUnconfirmed):
        asyncio.run(execute_chain(stale,tools=bound,dependencies={},origin={},authorize=auth,allow_computer=False))
    other=workspace_state.workspace_value_tools(owner="fixture",conversation_id=uuid4(),db_factory=database,authorize=auth,durable=True)
    with pytest.raises(HTTPException):
        asyncio.run(next(t for t in other if t.name=="workspace_values_get").ainvoke(target))
    assert rows[key]["values"]==["9","10"] and rows[key]["revision"]==2



def test_bound_scalar_dataset_values_and_recurring_revision_policy():
    from uuid import uuid4
    from agent_platform.native_workflows import WorkflowPlan,WorkflowPlanRejected,trigger_scope,validate_plan
    from agent_platform.workspace_state import _workspace_scalar_values
    target={"request_id":str(uuid4()),"path":"0.1","digest":"a"*64}
    steps=[{"id":"read","tool":"workspace_values_get","arguments":target},
        {"id":"data","tool":"workflow_value","arguments":{"value":[12,34]}},
        {"id":"write","tool":"workspace_values_update","arguments":target,
         "bindings":{"expected_revision":ref("read","result","revision"),"values":ref("data","result","value")}}]
    chain=plan(steps,ref("write","result","values"))
    validate(chain)
    recurring=WorkflowPlan.model_validate({"objective":"Update saved dataset","request_id":str(uuid4()),
        "conversation_id":str(uuid4()),"phases":[{"id":"refresh","objective":"Refresh values",
        "required_tool_steps":["write"],"tool_chain":chain.model_dump(mode="json")}]})
    assert trigger_scope(recurring)
    validate_plan(recurring)
    bad=recurring.model_copy(deep=True)
    write=bad.phases[0].tool_chain.steps[-1]
    write.bindings.pop("expected_revision")
    write.arguments["expected_revision"]=1
    with pytest.raises(WorkflowPlanRejected,match="trigger_workspace_revision_binding_required"):
        trigger_scope(bad)
    assert _workspace_scalar_values([12,34],"numeric")==["12","34"]
    assert _workspace_scalar_values([True,False],"toggle")==["1","0"]
    with pytest.raises(ValueError):
        _workspace_scalar_values([True,False],"numeric")
    with pytest.raises(ValueError):
        _workspace_scalar_values([{"a":1},2],"numeric")
    invalid=steps[:-1]+[{**steps[-1],"bindings":{"expected_revision":ref("read","result","revision"),"values":ref("origin","values")}}]
    with pytest.raises(ChainRejected):
        validate(plan(invalid,ref("write")))

def test_reviewed_workspace_layout_chain_requires_literal_layout_and_local_revision():
    from uuid import uuid4
    from agent_platform.native_workflows import WorkflowPlan,trigger_scope,validate_plan,WorkflowPlanRejected
    layout={"panels":[{"id":"chat","size":1},{"id":"files","size":3}]}
    steps=[{"id":"read","tool":"workspace_layout_get","arguments":{}},
           {"id":"write","tool":"workspace_layout_update","arguments":{"layout":layout},
            "bindings":{"expected_revision":ref("read","result","revision")}}]
    chain=plan(steps,ref("write","result","revision"))
    validate(chain)
    workflow=WorkflowPlan.model_validate({"objective":"Switch layout","request_id":str(uuid4()),"conversation_id":str(uuid4()),
        "phases":[{"id":"switch","objective":"Switch","required_tool_steps":["write"],"tool_chain":chain.model_dump(mode="json")}]})
    validate_plan(workflow)
    assert trigger_scope(workflow)
    invalid=workflow.model_copy(deep=True)
    step=invalid.phases[0].tool_chain.steps[-1]
    step.bindings.clear();step.arguments["expected_revision"]=0
    with pytest.raises(WorkflowPlanRejected,match="trigger_workspace_revision_binding_required"):
        trigger_scope(invalid)
    with pytest.raises(ChainRejected):
        validate(plan([steps[0],{**steps[1],"arguments":{},"bindings":{"expected_revision":ref("read","result","revision"),"layout":ref("read","result","layout")}}],ref("write")))

def test_cross_provider_chain_requires_complete_exact_read_receipts():
    from agent_platform.mcp_broker import schema_digest,tool_alias,_json_bytes
    from agent_platform.mcp_managed_catalog import MCP_READ_WORKFLOW_CONTRACTS
    from agent_platform.capability_hub import with_workflow_contract
    from agent_platform.workflow_chains import ChainFailure,verify_mcp_chain_result
    from langchain_core.tools import tool
    import hashlib
    a,b="c"+"a"*30,"c"+"b"*30
    schema={"type":"object","properties":{"query":{"type":"string"}},"required":["query"]}
    digest=schema_digest(schema)
    calls=[]
    truncate=False

    @tool("describe_tool")
    def describe(provider_id:str,tool_name:str)->dict:
        """Synthetic exact account schema."""
        assert provider_id in (a,b) and tool_name=="lookup"
        return {"provider_id":provider_id,"tool_name":tool_name,"input_schema":schema,
                "schema_sha256":digest,"permission":"reviewed_read_only"}

    @tool("invoke_tool")
    def invoke(provider_id:str,tool_name:str,arguments:dict,schema_sha256:str)->dict:
        """Synthetic read receipt using the actual broker hashing contract."""
        calls.append((provider_id,arguments))
        payload={"query":"controlled next query" if provider_id==a else arguments["query"]}
        return {"receipt":{"status":"completed","provider_id":provider_id,"capability_id":tool_name,
                    "alias":tool_alias(provider_id,tool_name),"schema_sha256":schema_sha256,
                    "arguments_sha256":hashlib.sha256(_json_bytes(arguments)).hexdigest(),
                    "result_sha256":hashlib.sha256(_json_bytes(payload)).hexdigest()},
                "result":payload,"result_truncated":truncate and provider_id==a,
                "objective_verified":False}

    tools=[with_workflow_contract(t,MCP_READ_WORKFLOW_CONTRACTS[t.name]) for t in (describe,invoke)]
    steps=[
        {"id":"schema_a","tool":"describe_tool","arguments":{"provider_id":a,"tool_name":"lookup"}},
        {"id":"read_a","tool":"invoke_tool","arguments":{"provider_id":a,"tool_name":"lookup","arguments":{"query":"start"}},
         "bindings":{"schema_sha256":ref("schema_a","result","schema_sha256")}},
        {"id":"schema_b","tool":"describe_tool","arguments":{"provider_id":b,"tool_name":"lookup"}},
        {"id":"read_b","tool":"invoke_tool","arguments":{"provider_id":b,"tool_name":"lookup"},
         "bindings":{"schema_sha256":ref("schema_b","result","schema_sha256"),"arguments":ref("read_a","result","result")}},
    ]
    chain=plan(steps,ref("read_b","result","result","query"))
    async def authorize():pass
    async def run():return await execute_chain(chain,tools=tools,dependencies={},origin={},authorize=authorize,allow_computer=False)
    assert asyncio.run(run())["answer"]=="controlled next query"
    assert calls==[(a,{"query":"start"}),(b,{"query":"controlled next query"})]
    args={"provider_id":a,"tool_name":"lookup","arguments":{"query":"start"},"schema_sha256":digest}
    result=invoke.invoke(args)
    verify_mcp_chain_result("invoke_tool",args,result)
    for bad in ({**result,"result":{"query":"altered"}},
                {**result,"receipt":{**result["receipt"],"provider_id":b}},
                {**result,"receipt":{**result["receipt"],"arguments_sha256":"f"*64}},
                {**result,"result_truncated":True}):
        with pytest.raises(ChainFailure,match="chain_mcp_read_evidence_invalid"):
            verify_mcp_chain_result("invoke_tool",args,bad)
    calls.clear();truncate=True
    with pytest.raises(ChainFailure,match="chain_mcp_read_evidence_invalid") as failure:
        asyncio.run(run())
    assert failure.value.step_id=="read_a"
    assert calls==[(a,{"query":"start"})]


def test_monitor_condition_uses_scoped_database_read_and_skips_actions():
    from contextlib import asynccontextmanager
    from unittest.mock import AsyncMock
    from langchain_core.tools import tool
    from agent_platform.capability_hub import WorkflowContract, with_workflow_contract
    from agent_platform.workflow_state import state_tools, QUERIES

    queries = []
    effects = []
    async def authorize():
        return None
    class DB:
        async def fetchval(self, sql, owner):
            queries.append((sql, owner))
            return len(queries)
    @asynccontextmanager
    async def db_factory():
        yield DB()
    @tool
    async def reviewed_action() -> dict:
        """Fixture-only authorized write."""
        effects.append("write")
        return {"ok": True}
    bound = [*state_tools(owner="owner-a", db_factory=db_factory, authorize=authorize),
             with_workflow_contract(reviewed_action, WorkflowContract("write receipt", "write"))]
    chain = ToolChain.model_validate({
        "steps": [
            {"id":"count","tool":"workflow_state_count","arguments":{"resource":"uploads"}},
            {"id":"condition","tool":"workflow_compare","arguments":{"operator":"ge","right":2},
             "bindings":{"left":{"source":"count","path":["result","count"]}}},
            {"id":"action","tool":"reviewed_action"},
        ],
        "monitor_condition":{"source":"condition","path":["result","value"]},
        "result":{"source":"action","path":["result"]},
    })
    async def run():
        async def execute():
            return await execute_chain(chain,tools=bound,dependencies={},origin={},authorize=authorize,allow_computer=False)
        first=await execute()
        assert first["condition_matched"] is False and effects==[]
        assert first["successful_step_ids"]==["count","condition"]
        assert first["output"]=={"condition_matched":False}
        second=await execute()
        assert second["condition_matched"] is True and effects==["write"]
        assert second["successful_step_ids"]==["count","condition","action"]
        assert queries==[(QUERIES["uploads"],"owner-a")]*2
        keyed=ToolChain.model_validate({**chain.model_dump(),"monitor_key":{"source":"count","path":["result","resource"]}})
        claimed=set()
        async def claim(key):
            if key in claimed:
                return False
            claimed.add(key)
            return True
        async def keyed_execute():
            return await execute_chain(keyed,tools=bound,dependencies={},origin={},authorize=authorize,
                allow_computer=False,claim_observation=claim)
        assert (await keyed_execute())["condition_matched"] is True
        assert (await keyed_execute())["condition_matched"] is False
        assert effects==["write","write"] and claimed=={"uploads"}
        with pytest.raises(ChainRejected,match="chain_monitor_key_not_ready"):
            await execute_chain(keyed.model_copy(update={"monitor_key":keyed.result}),tools=bound,
                dependencies={},origin={},authorize=authorize,allow_computer=False,claim_observation=claim)
        bad=chain.model_copy(update={"monitor_condition":chain.result})
        with pytest.raises(ChainRejected,match="chain_monitor_observation_requires_read_or_pure"):
            await execute_chain(bad,tools=bound,dependencies={},origin={},authorize=authorize,allow_computer=False)
        # The model cannot inject an owner or SQL.
        with pytest.raises(Exception):
            await bound[0].ainvoke({"resource":"SELECT * FROM identity_accounts"})
    asyncio.run(run())


def test_monitor_schema_only_state_candidate_cannot_execute():
    from agent_platform.workflow_state import state_tools
    from langchain_core.tools import ToolException
    with pytest.raises(ToolException):
        asyncio.run(state_tools()[0].ainvoke({"resource":"uploads"}))
