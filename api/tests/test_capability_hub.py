"""Per-run capability registration guard: no dynamic tool escalation."""
from types import SimpleNamespace
import pytest

from agent_platform.capability_hub import (
    CapabilityHub, CapabilityHubError,
)


async def empty(_):
    return {}


def fake(name):
    return SimpleNamespace(name=name, ainvoke=empty)


def test_bindings_have_provider_and_risk_without_leaking_secrets():
    hub = CapabilityHub(max_tools=3)
    hub.register(provider="native", risk="local", tools=[fake("read_file")])
    hub.register(provider="operly", risk="read_only", tools=[fake("business_status")])
    assert [r["name"] for r in hub.catalog()] == ["read_file", "business_status"]
    assert [r["risk"] for r in hub.catalog()] == ["local", "read_only"]
    assert [t.name for t in hub.tools()] == ["read_file", "business_status"]


def test_duplicate_name_cannot_override_a_registered_tool():
    hub = CapabilityHub()
    hub.register(provider="native", risk="local", tools=[fake("read_file")])
    with pytest.raises(CapabilityHubError):
        hub.register(provider="mcp", risk="approved", tools=[fake("read_file")])
    assert len(hub.tools()) == 1


@pytest.mark.parametrize("provider,risk,tool", [
    ("unknown/evil", "read_only", fake("safe_tool")),
    ("operly", "unreviewed", fake("safe_tool")),
    ("operly", "read_only", fake("../escape")),
    ("operly", "read_only", "not-a-langchain-tool"),
])
def test_invalid_capability_binding_is_rejected(provider, risk, tool):
    with pytest.raises(CapabilityHubError):
        CapabilityHub().register(provider=provider, risk=risk, tools=[tool])

def test_harness_uses_the_shared_capability_selector():
    from agent_platform import harness, capability_hub
    assert harness.model_capability_selector is capability_hub.model_capability_selector


def test_catalog_capacity_is_not_the_provider_schema_ceiling():
    from agent_platform.capability_hub import capability_family_catalog
    from agent_platform.gateway_protocol import MAX_AGENT_TOOLS
    tools = [fake(f"candidate_{i}") for i in range(MAX_AGENT_TOOLS + 20)]
    catalog = capability_family_catalog({"external_apps": tools, "memory": []})
    assert len(catalog["external_apps"]) == MAX_AGENT_TOOLS + 20
    assert "memory" not in catalog
    assert MAX_AGENT_TOOLS == 128

def test_root_registry_preserves_exact_bound_objects_and_rejects_collisions():
    from agent_platform.capability_hub import collect_authorized_tools
    a, b = fake("native_read"), fake("remote_read")
    bound = collect_authorized_tools({"native": [a], "external_apps": [b]})
    assert bound[0] is a and bound[1] is b
    with pytest.raises(CapabilityHubError, match="Duplicate"):
        collect_authorized_tools({"native": [a], "external_apps": [fake(a.name)]})
    with pytest.raises(CapabilityHubError, match="Invalid"):
        collect_authorized_tools({"native": [fake("../escape")]})
    assert len(collect_authorized_tools({"external_apps": [fake(f"candidate_{i}") for i in range(150)]})) == 150
