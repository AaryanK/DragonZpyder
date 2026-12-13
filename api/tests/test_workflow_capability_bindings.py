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
