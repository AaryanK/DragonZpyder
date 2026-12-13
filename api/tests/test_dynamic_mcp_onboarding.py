"""Configuration-only onboarding and metadata grant boundaries (offline)."""
import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_platform import mcp_connections as connections, mcp_broker as broker
from agent_platform import mcp_host, mcp_network_boundary as boundary
from agent_platform import mcp_managed_catalog as managed, mcp_actions


def config():
    return {"provider_id":"example", "mcp_url":"https://service.example.com/mcp",
            "issuer":"https://auth.example.com", "description":"Search project documents",
            "registration":"dynamic", "requested_scopes":["documents.read"]}


def install(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON","[]")
    monkeypatch.delenv("DRAGONZPYDER_GITHUB_APP_MCP_ENABLED", raising=False)
    name, row = connections.dynamic_provider_config(config())
    monkeypatch.setenv(name, json.dumps(row))
    return name


def test_per_provider_env_registers_without_tool_names(monkeypatch):
    name = install(monkeypatch)
    assert name == "DRAGONZPYDER_MCP_PROVIDER_EXAMPLE_JSON"
    p = connections.reviewed_providers()["example"]
    assert p.sdk_mode == "sdk_auto"
    assert not p.readonly_tools and not p.scheduled_tools and not p.approval_tools


@pytest.mark.parametrize("changes", [
    {"provider_id":"github"}, {"provider_id":"operly"},
    {"mcp_url":"https://127.0.0.1/mcp"}, {"mcp_url":"https://service.example.com"},
    {"issuer":"http://auth.example.com"}, {"readonly_tools":["unknown"]},
    {"registration":"pre_registered", "client_id":"public", "client_secret_env":"OPENROUTER_API_KEY"},
    {"registration":"dynamic", "client_id":"unexpected"},
])
def test_config_cannot_grant_extra_authority(changes):
    with pytest.raises(connections.ConnectionDenied):
        connections.dynamic_provider_config({**config(), **changes})


def test_metadata_only_grant_cannot_discover_executable_tools_or_invoke(monkeypatch):
    g = broker.McpGrant("example",config()["mcp_url"],frozenset({"service.example.com"}),
                        {"Authorization":"Bearer synthetic"},frozenset(),"sdk_auto",isolated=True)
    with pytest.raises(ValueError):
        broker._connection(g)
    assert broker._connection(g,metadata_only=True)["url"]==config()["mcp_url"]
    with pytest.raises(ValueError):
        boundary._grant_payload(g)
    with pytest.raises(ValueError):
        broker.McpRunCatalog([broker.CatalogGrant(g,frozenset())])
    remote=AsyncMock(return_value=[{"name":"new_tool","description":"Search"}])
    monkeypatch.setattr(boundary,"run_operation",remote)
    assert asyncio.run(boundary.advertised_catalog(g))[0]["name"]=="new_tool"
    op=remote.call_args.args[0]
    assert op["op"]=="catalog" and op["grant"]["capabilities"]==[]


def test_independent_discovery_and_dynamic_action_binding(monkeypatch):
    install(monkeypatch)
    alias="c"+"a"*30
    account={"provider_id":"example","connection_id":alias,"status":"active",
             "automatic_chat":True,"automatic_actions":True}
    manager=SimpleNamespace(list_connections=AsyncMock(return_value=[account]),
        grant_catalog=AsyncMock(return_value=broker.McpGrant(alias,config()["mcp_url"],
            frozenset({"service.example.com"}),{"Authorization":"Bearer synthetic"},
            frozenset(),"sdk_auto",isolated=True)))
    remote=AsyncMock(return_value=[{"name":"lookup_42","description":"Find invoices by customer","mcp_app_advertised":True}])
    monkeypatch.setattr(mcp_host,"advertised_tool_catalog",remote)
    monkeypatch.setattr(mcp_actions,"action_enabled",lambda:True)
    managed._ADVERTISED_CACHE.clear()
    async def authorize():
        return None
    async def scenario():
        live=set()
        directory,inventory,*_=managed.app_directory_tools(manager=manager,owner="owner",
            selected_account_ids=[],authorize=authorize,live_actions=live)
        bound=await managed.managed_catalog_tools(manager=manager,owner="owner",
            selected_account_ids=[],automatic_account_ids=(alias,),authorize=authorize,live_actions=live)
        assert "prepare_mcp_action" in {t.name for t in bound}
        assert "describe_mcp_action" in {t.name for t in bound}
        found=await directory.ainvoke({"query":"find invoices"})
        assert any(x.get("tool_name")=="lookup_42" and x["provider_id"]==alias for x in found)
        assert live=={(alias,"lookup_42")}
        assert any(x.get("mcp_app_status")=="advertised_host_unavailable" for x in found)
        result=await inventory.ainvoke({"service":"example"})
        assert result["total"]==1
        assert result["mcp_apps_advertised_by_tools"]==["lookup_42"]
        assert result["mcp_app_status"]=="host_unavailable"
        account["automatic_chat"]=False
        assert (await inventory.ainvoke({"service":"example"}))["status"]=="enable_chat_access"
        assert remote.await_count==1
    asyncio.run(scenario())


def test_metadata_batch_overlaps_and_preserves_partial_results(monkeypatch):
    async def scenario():
        first,second=asyncio.Event(),asyncio.Event()
        async def discover(manager,owner,alias,automatic):
            assert owner=="owner"
            if alias=="a":
                first.set()
                await second.wait()
                return [{"name":"read","description":"Read"}]
            second.set()
            await first.wait()
            raise connections.ConnectionDenied("fixture")
        monkeypatch.setattr(managed,"_advertised_metadata",discover)
        result=await asyncio.wait_for(managed._discover_metadata_batch(None,"owner",[("one","a"),("two","b")],set()),timeout=2)
        assert result==[("one",[{"name":"read","description":"Read"}]),("two",None)]
    asyncio.run(scenario())
