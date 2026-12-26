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
             "automatic_chat":True,"automatic_actions":True,"scopes":["documents.read"]}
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


def test_followup_resolves_dynamic_action_without_model_rediscovery(monkeypatch):
    install(monkeypatch)
    alias="c"+"a"*30
    other="c"+"b"*30
    account={"provider_id":"example","connection_id":alias,"status":"active",
             "automatic_chat":True,"automatic_actions":True,"scopes":["documents.read"]}
    manager=SimpleNamespace(list_connections=AsyncMock(return_value=[account]),
        grant_catalog=AsyncMock(return_value=broker.McpGrant(alias,config()["mcp_url"],
            frozenset({"service.example.com"}),{"Authorization":"Bearer synthetic"},
            frozenset(),"sdk_auto",isolated=True)))
    remote=AsyncMock(return_value=[{"name":"send_message","description":"Send message"}])
    monkeypatch.setattr(mcp_host,"advertised_tool_catalog",remote)
    monkeypatch.setattr(mcp_actions,"action_enabled",lambda:True)
    monkeypatch.setattr(managed,"_ADVERTISED_CACHE",__import__("collections").OrderedDict())
    prepare=AsyncMock(return_value={"action_id":"synthetic","state":"pending",
        "tool_name":"send_message","expires_at":"later"})
    monkeypatch.setattr(mcp_actions,"prepare",prepare)
    authorize=AsyncMock()

    async def new_turn():
        live=set()
        tools=await managed.managed_catalog_tools(manager=manager,owner="owner",
            selected_account_ids=[],automatic_account_ids=(alias,),authorize=authorize,
            live_actions=live)
        return live,{t.name:t for t in tools}

    async def scenario():
        # The initial request discovered the action, but the next request
        # receives an empty catalog, just as a new foreground chat turn does.
        first_live,first=await new_turn()
        directory=managed.app_directory_tools(manager=manager,owner="owner",
            selected_account_ids=[],authorize=authorize,live_actions=first_live)[1]
        await directory.ainvoke({"service":"example"})
        assert (alias,"send_message") in first_live
        args={"provider_id":alias,"tool_name":"send_message",
              "arguments":{"to":["self@example.com"]}}
        assert (await first["prepare_mcp_action"].ainvoke(args))["state"]=="pending_user_approval"
        live,followup=await new_turn()
        assert not live
        args["arguments"]={"to":["external@example.com"]}
        result=await followup["prepare_mcp_action"].ainvoke(args)
        assert result["state"]=="pending_user_approval"
        assert (alias,"send_message") in live
        assert prepare.await_count==2
        assert prepare.call_args.kwargs["arguments"]==args["arguments"]
        assert prepare.call_args.kwargs["dynamic"] is True
        assert prepare.call_args.kwargs["automatic_chat"] is True
        # Cached metadata still requires a current account grant.
        assert manager.grant_catalog.await_count==2
        assert remote.await_count==1
        denied=await followup["prepare_mcp_action"].ainvoke({**args,"tool_name":"not_advertised"})
        assert denied["error_code"]=="mcp_action_not_advertised"
        assert denied["executed"] is False
        before=manager.grant_catalog.await_count
        await followup["prepare_mcp_action"].ainvoke({**args,"provider_id":other})
        assert manager.grant_catalog.await_count==before
        assert prepare.await_count==2
        # Account access revoked after the new turn was initialized.
        _,revoked=await new_turn()
        account["automatic_chat"]=False
        result=await revoked["prepare_mcp_action"].ainvoke(args)
        assert result["executed"] is False
        assert prepare.await_count==2
        assert manager.grant_catalog.await_count==before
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


def test_completed_reviewed_read_captures_exact_app_resource_without_replay(monkeypatch):
    import hashlib
    from agent_platform import mcp_connection_http as routes
    alias="c"+"a"*30
    uri="ui://example/dashboard.html"
    grant=broker.McpGrant(alias,config()["mcp_url"],frozenset({"service.example.com"}),{"Authorization":"Bearer synthetic"},frozenset({"lookup"}),"sdk_auto",isolated=True)
    manager=SimpleNamespace(grant_catalog=AsyncMock(return_value=grant))
    capture=[]
    cat=managed.ManagedMcpRunCatalog([broker.CatalogGrant(grant,frozenset({"lookup"}))],owner="owner",manager=manager,scheduled=False,authorize=AsyncMock(),app_results=capture,app_policies={alias:{uri}})
    monkeypatch.setattr(routes,"app_views_enabled",lambda:True)
    inventory=AsyncMock(return_value=[{"tool_name":"lookup","resource_uri":uri}])
    monkeypatch.setattr(mcp_host,"app_resource_catalog",inventory)
    result={"content":[{"type":"text","text":"recorded"}],"structuredContent":{"value":7}}
    receipt=SimpleNamespace(result_sha256="b"*64)
    asyncio.run(cat._capture_app_result(grant,alias,"lookup",{"x":7},result,receipt))
    assert len(capture)==1 and capture[0]["result"]==result and capture[0]["arguments"]=={"x":7}
    assert capture[0]["resource_id_sha256"]==hashlib.sha256(uri.encode()).hexdigest()
    asyncio.run(cat._capture_app_result(grant,alias,"lookup",{"x":"synthetic"},result,receipt))
    assert inventory.await_count==1 and len(capture)==1
    inventory.return_value=[{"tool_name":"lookup","resource_uri":"ui://example/other.html"}]
    asyncio.run(cat._capture_app_result(grant,alias,"lookup",{},result,receipt))
    assert len(capture)==1


def test_app_result_projection_drops_host_metadata_and_rejects_invalid_records():
    from uuid import uuid4
    record={"id":str(uuid4()),"account_id":"c"+"a"*30,"tool_name":"lookup","resource_id_sha256":"a"*64,"result_sha256":"b"*64,"arguments":{},"result":{"content":[{"type":"text","text":"safe","_meta":{"private":"not forwarded"}}],"_meta":{"private":"not forwarded"},"structuredContent":{"value":2}},"view_token":"not forwarded"}
    result=managed.validated_app_results([record,record])
    assert len(result)==1
    assert result[0]["result"]=={"content":[{"type":"text","text":"safe"}],"structuredContent":{"value":2}}
    assert "not forwarded" not in json.dumps(result)
    for bad in [{**record,"account_id":"other"},{**record,"result":{"isError":True,"content":[]}},{**record,"arguments":{"huge":"x"*49000}}]:
        assert managed.validated_app_results([bad])==[]
