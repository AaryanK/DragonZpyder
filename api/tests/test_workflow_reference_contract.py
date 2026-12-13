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
