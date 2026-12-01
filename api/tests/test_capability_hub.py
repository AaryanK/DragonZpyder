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

def test_progressive_visibility_never_restores_denied_tools():
    from agent_platform.capability_hub import visible_tools
    ordinary = [fake("capability_" + str(i)) for i in range(50)]
    discovery = fake("discover_capabilities")
    available = [*ordinary, discovery, fake("task")]
    chosen = visible_tools(available, activated=["capability_49", "denied"])
    names = {t.name for t in chosen}
    assert len(chosen) == 40
    assert {"capability_49", "discover_capabilities", "task"} <= names
    assert "denied" not in names
    assert "capability_49" not in {t.name for t in visible_tools(
        [t for t in available if t.name != "capability_49"],
        activated=["capability_49"])}


def test_capability_discovery_scoped_to_run_and_metadata_only():
    a, b = CapabilityHub(), CapabilityHub()
    a.register(provider="native", risk="local", tools=[fake("computer_python")])
    b.register(provider="native", risk="local", tools=[fake("computer_shell")])
    assert [r["name"] for r in a.discover("python")] == ["computer_python"]
    assert b.discover("python") == []
    assert "tool" not in a.discover("python")[0]


def test_model_middleware_prioritizes_discovered_capability():
    import asyncio
    from agent_platform.capability_hub import bind_capability_discovery
    hub = CapabilityHub(max_tools=100)
    hub.register(provider="native", risk="local",
                 tools=[fake("operation_" + str(i)) for i in range(49)] + [fake("special_python")])
    discover, middleware = bind_capability_discovery(hub)
    assert discover.invoke({"query": "python"})[0]["name"] == "special_python"

    class Request:
        def __init__(self, tools):
            self.tools = tools
        def override(self, **kwargs):
            return Request(kwargs["tools"])

    async def handler(request):
        return [t.name for t in request.tools]

    names = asyncio.run(middleware.awrap_model_call(
        Request([*hub.tools(), discover]), handler))
    assert len(names) == 40
    assert "special_python" in names
    assert "discover_capabilities" in names

def test_semantic_initial_activation_prioritizes_authorized_tools():
    import asyncio
    from agent_platform.capability_hub import bind_capability_discovery
    hub=CapabilityHub(max_tools=100)
    hub.register(provider="native",risk="local",tools=[
        *[fake("operation_"+str(i)) for i in range(49)],fake("computer_python")])
    _, middleware=bind_capability_discovery(hub,initial_queries=("execute python",))
    class Request:
        def __init__(self,tools):self.tools=tools
        def override(self,**kwargs):return Request(kwargs["tools"])
    async def handler(request):return [t.name for t in request.tools]
    names=asyncio.run(middleware.awrap_model_call(Request(hub.tools()),handler))
    assert len(names)==40 and "computer_python" in names
    restricted=[t for t in hub.tools() if t.name!="computer_python"]
    assert "computer_python" not in asyncio.run(middleware.awrap_model_call(Request(restricted),handler))
