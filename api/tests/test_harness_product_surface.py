"""One agent implementation; product presentation is server-selected and
cannot expand tool authority or impersonate an unrelated user account.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_platform import harness


def test_one_shared_harness_but_distinct_product_presentation(monkeypatch):
    prompts = []
    def capture(**kwargs):
        prompts.append(kwargs["system_prompt"])
        return kwargs
    monkeypatch.setattr(harness, "create_deep_agent", capture)
    monkeypatch.delenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", raising=False)
    monkeypatch.delenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", raising=False)

    default = harness.build_frontier_agent(
        object(), object(), product_surface="dragonzpyder")
    branded = harness.build_frontier_agent(
        object(), object(), product_surface="operly")
    assert default["backend"].__class__ is branded["backend"].__class__
    assert "DragonZpyder's general-purpose autonomous agent" in prompts[0]
    assert "Operly AI assistant inside the Operly" not in prompts[0]
    assert "Operly AI assistant inside the Operly" in prompts[1]
    assert "underlying agent execution platform" in prompts[1]
    assert "Only claim access to workspaces" in prompts[1]
    assert default["tools"] == branded["tools"]


def test_arbitrary_brand_or_client_selected_identity_rejected(monkeypatch):
    with pytest.raises(ValueError, match="Unknown agent product surface"):
        harness.build_frontier_agent(object(), object(), product_surface="custom-sso-spoof")


def test_delegated_tools_prompt_does_not_deny_authorized_business_tools(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setenv("DRAGONZPYDER_OPERLY_TOOLS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "0")
    monkeypatch.setattr(harness, "create_deep_agent", lambda **kwargs: kwargs)
    configured = harness.build_frontier_agent(object(), object(),
        delegated_tools=[SimpleNamespace(name="operly_workflow_list")], product_surface="operly")
    prompt = configured["system_prompt"]
    assert "business tools are NOT available" not in prompt
    assert "invoke the matching authorized tool directly" in prompt
    assert "operly_workflow_list" in [getattr(t, "name", "") for t in configured["tools"]]

def test_harness_rejects_duplicate_root_tool_names_before_graph_build(monkeypatch):
    from types import SimpleNamespace
    from agent_platform.capability_hub import CapabilityHubError
    monkeypatch.setenv("DRAGONZPYDER_OPERLY_TOOLS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "0")
    monkeypatch.setattr(harness, "create_deep_agent", lambda **kw: pytest.fail("graph construction must not occur"))
    with pytest.raises(CapabilityHubError, match="Duplicate"):
        harness.build_frontier_agent(object(), object(), product_surface="operly",
            delegated_tools=[SimpleNamespace(name="external_read"), SimpleNamespace(name="external_read")])

@pytest.mark.parametrize("surface", ["dragonzpyder", "external", "operly"])
@pytest.mark.parametrize("modality", ["text", "voice"])
def test_agent_identity_is_server_owned_for_every_product_surface(monkeypatch, surface, modality):
    from agent_platform.agent_identity import AGENT_IDENTITY
    monkeypatch.setattr(harness, "create_deep_agent", lambda **kwargs: kwargs)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "0")
    configured = harness.build_frontier_agent(
        object(), object(), product_surface=surface, interaction_modality=modality)
    assert configured["system_prompt"].startswith(AGENT_IDENTITY)
    assert "not ChatGPT" in AGENT_IDENTITY
    assert "only verified information" in AGENT_IDENTITY
    assert all(s["system_prompt"].startswith(AGENT_IDENTITY)
               for s in configured["subagents"])


def test_research_specialist_preserves_identity():
    from agent_platform.agent_identity import AGENT_IDENTITY
    specs = harness.specialist_specs(search_tools=[object()])
    assert {s["name"] for s in specs} >= {"analyst", "builder", "verifier", "researcher"}
    assert all(s["system_prompt"].startswith(AGENT_IDENTITY) for s in specs)
