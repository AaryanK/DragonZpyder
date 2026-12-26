"""Surface declarations bind exactly one registered client and modality."""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from langchain_core.tools import tool
from agent_platform.surfaces import SURFACES
from agent_platform.surfaces.registry import SurfaceDefinition, SurfaceRegistry


def test_builtin_surface_binding():
    web = SURFACES.bind(product="dragonzpyder", name="web", modality="text")
    assert [t.name for t in web.tools] == ["surface_web_describe"]
    assert "surface.web" in web.guidance
    result=asyncio.run(web.tools[0].ainvoke({}))
    assert result["schema_version"]==7
    workspace=result["workspace"]
    assert {x["id"] for x in workspace["components"]}=={"chat","work","sources","files","activity"}
    assert workspace["mandatory_panels"]==["chat"] and workspace["max_panels"]==5
    assert workspace["mcp_apps_host_enabled"] is False
    android = SURFACES.bind(product="dragonzpyder", name="android", modality="text")
    assert [t.name for t in android.tools] == ["surface_android_describe"]
    description=asyncio.run(android.tools[0].ainvoke({}))
    assert description["surface"]=="android" and description["web_genui_supported"] is False
    assert "surface.android" in android.guidance
    for name, modality in [(None, "text"), ("web", "voice"), ("android", "voice")]:
        binding = SURFACES.bind(product="dragonzpyder", name=name, modality=modality)
        assert not binding.tools and not binding.guidance
    assert not SURFACES.recognizes("operly", "web")
    assert not SURFACES.recognizes("dragonzpyder", "unknown")
    with pytest.raises(ValueError):
        SURFACES.bind(product="operly", name="web", modality="text")


def test_new_surface_registration_requires_no_harness_change():
    @tool
    async def surface_desktop_describe() -> dict:
        """Describe the desktop presentation surface."""
        return {"surface": "desktop"}

    definition = SurfaceDefinition("desktop", "dragonzpyder", frozenset({"text"}),
                                   (surface_desktop_describe,), "Desktop guidance")
    registry = SurfaceRegistry((definition,))
    assert registry.recognizes("dragonzpyder", "desktop")
    assert registry.bind(product="dragonzpyder", name="desktop", modality="text").tools == (surface_desktop_describe,)
    assert not registry.bind(product="dragonzpyder", name=None, modality="text").tools
    assert not registry.bind(product="dragonzpyder", name="desktop", modality="voice").tools
    with pytest.raises(ValueError, match="Duplicate surface"):
        SurfaceRegistry((definition, definition))
    with pytest.raises(ValueError, match="namespace"):
        SurfaceRegistry((SurfaceDefinition("android", "dragonzpyder", frozenset({"text"}), (surface_desktop_describe,)),))


def test_ingress_can_recognize_surfaces_without_agent_dependencies():
    import subprocess
    import sys
    from pathlib import Path

    subprocess.run(
        [sys.executable, "-c", """
import sys
sys.modules["langchain_core"] = None
from agent_platform.surfaces import SURFACES
assert SURFACES.recognizes("dragonzpyder", "web")
assert not SURFACES.recognizes("operly", "web")
assert not SURFACES.bind(product="dragonzpyder", name="web", modality="voice").tools
assert SURFACES.recognizes("dragonzpyder", "android")
assert not SURFACES.bind(product="dragonzpyder", name="android", modality="voice").tools
"""],
        cwd=Path(__file__).resolve().parents[1], check=True,
    )


def test_factory_is_only_called_for_selected_surface():
    calls = []

    @tool
    async def surface_demo_describe() -> str:
        """Describe the demonstration surface."""
        return "demo"

    def factory():
        calls.append(True)
        return (surface_demo_describe,)

    registry = SurfaceRegistry((SurfaceDefinition("demo", "dragonzpyder",
        frozenset({"text"}), tool_factory=factory),))
    assert registry.recognizes("dragonzpyder", "demo")
    assert not registry.bind(product="dragonzpyder", name="demo", modality="voice").tools
    assert calls == []
    assert registry.bind(product="dragonzpyder", name="demo", modality="text").tools == (surface_demo_describe,)
    assert calls == [True]


def test_web_surface_exposes_apps_only_when_host_enabled(monkeypatch):
    from agent_platform.mcp_connection_http import app_views_enabled
    from agent_platform import mcp_connection_http
    from agent_platform.surfaces.web import build_web_surface_tools
    monkeypatch.setattr(mcp_connection_http,"app_views_enabled",lambda:True)
    value=asyncio.run(build_web_surface_tools()[0].ainvoke({}))["workspace"]
    assert value["mcp_apps_host_enabled"] is True and value["max_panels"]==6
    assert value["components"][-1]=={"id":"apps","kind":"mcp","source":"reviewed_mcp_views","requires_connected_provider":True}


def test_admin_surface_cannot_be_selected_by_personal_or_external_client():
    assert not SURFACES.recognizes("dragonzpyder","admin")
    assert not SURFACES.recognizes("external","admin")
    assert SURFACES.recognizes("admin","admin")
    with pytest.raises(ValueError):
        SURFACES.bind(product="dragonzpyder",name="admin",modality="text")
    with pytest.raises(PermissionError):
        SURFACES.bind(product="admin",name="admin",modality="text")


def test_admin_surface_binds_only_scoped_read_tools(monkeypatch):
    import admin_evidence
    from agent_platform.surfaces.admin import ADMIN_READ_CONTEXT,AdminReadContext
    async def fake(ledger,view,request_id,**options):
        return {"view":view,"sources":{"requests":{"state":"unavailable","rows":[]}}}
    monkeypatch.setattr(admin_evidence,"evidence",fake)
    async def run():
        ctx=AdminReadContext(None,None,"a"*24)
        token=ADMIN_READ_CONTEXT.set(ctx)
        try:
            binding=SURFACES.bind(product="admin",name="admin",modality="text")
            assert {t.name for t in binding.tools}=={"surface_admin_evidence","surface_admin_usage","surface_admin_model_calls","surface_admin_operations","surface_admin_saved_investigations"}
            reader=next(t for t in binding.tools if t.name=="surface_admin_evidence")
            result=await reader.ainvoke({"view":"live"})
            assert result["data"]["sources"]["requests"]["state"]=="unavailable"
            assert ctx.reads==1
        finally:
            ADMIN_READ_CONTEXT.reset(token)
        result=await reader.ainvoke({"view":"live"})
        assert result["state"]=="unavailable"
    asyncio.run(run())


def test_component_contracts_extend_existing_surface_discovery_without_authority(monkeypatch):
    from agent_platform import mcp_connection_http
    from agent_platform.surfaces.web import build_web_surface_tools
    for enabled in (False, True):
        monkeypatch.setattr(mcp_connection_http, "app_views_enabled", lambda: enabled)
        tool = build_web_surface_tools()[0]
        result = asyncio.run(tool.ainvoke({}))
        contracts = result["component_contracts"]
        by_id = {entry["id"]: entry for entry in contracts}
        assert len(by_id) == len(contracts)
        assert result["component_contract_version"] == 1
        assert ("apps" in by_id) == enabled
        assert set(x["id"] for x in result["workspace"]["components"]) <= set(by_id)
        assert by_id["workspace_application"]["source"] == "typed_datasets_and_reviewed_widgets"
        assert "focus" in by_id["workspace_application"]["interactions"]
        assert all(x["authority"] == "existing_host_and_provider_checks" and x["durable_execution"] == "discover_separately" for x in contracts)
        assert "cad" not in by_id and "terminal" not in by_id

def test_widget_catalog_covers_all_generations_and_preserves_action_semantics():
    from agent_platform.surfaces.web import WIDGET_CONTRACTS
    by_id={x["id"]:x for x in WIDGET_CONTRACTS}
    assert len(by_id)==len(WIDGET_CONTRACTS)
    assert by_id["calculator"]["placement"]=="inline_panel"
    assert by_id["metrics"]["versions"]==list(range(1,8))
    assert by_id["workspace_application"]["state"]=="conversation_revision"
    assert by_id["reply_form"]["placement"]=="inline_only"
    assert by_id["action_review"]["source"]=="backend_action"
    assert by_id["app_result"]["source"]=="recorded_mcp_result"
    assert all(set(x)=={"id","versions","placement","state","source","interactions"} for x in WIDGET_CONTRACTS)


def test_task_adaptive_composition_guidance_reuses_existing_contracts():
    web = SURFACES.bind(product="dragonzpyder", name="web", modality="text")
    assert "Task-adaptive composition:" in web.guidance
    assert "no-code" in web.guidance
    assert "memory_search tool is available" in web.guidance
    assert "saved layouts, locks and active edits take precedence" in web.guidance
    assert "Missing memory or failed recall must not block the task" in web.guidance
    assert "Do not save inferred preferences" in web.guidance
    assert "Preserve canonical source bindings" in web.guidance
    assert [tool.name for tool in web.tools] == ["surface_web_describe"]


def test_budget_workspace_focused_schema_and_media_inventory_do_not_grant_actions(monkeypatch):
    from agent_platform import mcp_connection_http
    from agent_platform.surfaces.web import build_web_surface_tools,WIDGET_CONTRACTS
    monkeypatch.setattr(mcp_connection_http,"app_views_enabled",lambda:False)
    tools=build_web_surface_tools()
    assert [tool.name for tool in tools]==["surface_web_describe"]
    budget=asyncio.run(tools[0].ainvoke({"component":"budget_workspace"}))
    assert budget["schema_version"]==7 and "planned_minor" in budget["guidance"]
    widget=next(entry for entry in WIDGET_CONTRACTS if entry["id"]=="budget_workspace")
    assert widget["state"]=="conversation_revision" and widget["placement"]=="inline_panel"
    discovery=asyncio.run(tools[0].ainvoke({}))
    assert any(c["id"]=="budget_workspace" for c in discovery["component_contracts"])
    media=asyncio.run(tools[0].ainvoke({"component":"media_timecode"}))
    assert media["execution"]=="not_exposed"
    inventory=media["action_contracts"]
    assert inventory["version"]==1 and inventory["availability"]=="proposal_only_not_executable"
    assert all(action["status"].startswith("planned_") for action in inventory["actions"])
    assert inventory["binding"]["artifact_id"]=="uuid"
    assert len(set(action["id"] for action in inventory["actions"]))==len(inventory["actions"])
