"""MCP SDK adapter safety contracts. No sockets, providers or models."""
import asyncio
from types import SimpleNamespace

import pytest

from agent_platform.capability_hub import CapabilityHub, CapabilityHubError
from agent_platform.mcp_adapter import ApprovedMCPServer, bind_reviewed_remote_mcp


async def empty(_):
    return {}


def reviewed(url="https://mcp.example.com/mcp"):
    return ApprovedMCPServer("search", url, frozenset({"search_lookup"}))


def flags(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_MCP_EXPERIMENTAL_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED", "1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_TRUSTED_HOSTS", "mcp.example.com")


def test_mcp_is_off_by_default_even_for_reviewed_hosts(monkeypatch):
    monkeypatch.delenv("DRAGONZPYDER_MCP_EXPERIMENTAL_ENABLED", raising=False)
    monkeypatch.setenv("DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED", "1")
    with pytest.raises(CapabilityHubError, match="disabled"):
        asyncio.run(bind_reviewed_remote_mcp(CapabilityHub(), [reviewed()]))


@pytest.mark.parametrize("url", [
    "http://mcp.example.com/mcp",
    "https://127.0.0.1/mcp",
    "https://mcp.example.com.evil.com/mcp",
    "https://someone@mcp.example.com/mcp",
    "https://mcp.example.com/mcp?token=inline",
    "https://mcp.example.com:8443/mcp",
    "https://localhost/mcp",
])
def test_untrusted_mcp_endpoint_refused_before_network(monkeypatch, url):
    flags(monkeypatch)
    with pytest.raises(CapabilityHubError):
        asyncio.run(bind_reviewed_remote_mcp(CapabilityHub(), [reviewed(url)]))


def test_only_operator_reviewed_mcp_tools_enter_dragonzpyder_hub(monkeypatch):
    flags(monkeypatch)
    seen = []
    class FakeClient:
        def __init__(self, connections, **kwargs):
            seen.append((connections, kwargs))
        async def get_tools(self):
            return [
                SimpleNamespace(name="lookup", ainvoke=empty),
                SimpleNamespace(name="delete_all", ainvoke=empty),
            ]
    monkeypatch.setattr("langchain_mcp_adapters.client.MultiServerMCPClient", FakeClient)
    hub = asyncio.run(bind_reviewed_remote_mcp(CapabilityHub(), [reviewed()]))
    assert [x.name for x in hub.tools()] == ["search_lookup"]
    assert hub.catalog()[0]["provider"] == "mcp"
    assert seen[0][0]["search"]["transport"] == "streamable_http"
    assert seen[0][0]["search"]["url"] == "https://mcp.example.com/mcp"


def test_required_mcp_tool_missing_fails_closed(monkeypatch):
    flags(monkeypatch)
    class EmptyClient:
        def __init__(self, *args, **kwargs): pass
        async def get_tools(self): return []
    monkeypatch.setattr("langchain_mcp_adapters.client.MultiServerMCPClient", EmptyClient)
    with pytest.raises(CapabilityHubError, match="could not be verified"):
        asyncio.run(bind_reviewed_remote_mcp(CapabilityHub(), [reviewed()]))


def test_consensus_public_preset_is_retired_even_with_stale_opt_in(monkeypatch):
    import json
    from agent_platform.mcp_adapter import reviewed_public_catalog_entries
    flags(monkeypatch)
    monkeypatch.setenv("DRAGONZPYDER_MCP_PERSONAL_PUBLIC_CATALOG_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_PUBLIC_CATALOG_JSON","[]")
    monkeypatch.setenv("DRAGONZPYDER_MCP_CONSENSUS_PUBLIC_SEARCH_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_TRUSTED_HOSTS","mcp.consensus.app,mcp.example.com")
    monkeypatch.setattr("agent_platform.mcp_host.sdk_auto_ready",lambda:True)
    assert reviewed_public_catalog_entries()==[]
    # The retired flag must not disrupt independently reviewed public providers.
    other={"provider_id":"archive","url":"https://mcp.example.com/mcp","readonly_tools":["lookup"]}
    monkeypatch.setenv("DRAGONZPYDER_MCP_PUBLIC_CATALOG_JSON",json.dumps([other]))
    assert [entry.grant.provider_id for entry in reviewed_public_catalog_entries()]==["archive"]
    # Generic catalog rows and the old explicit direct-binding path cannot
    # resurrect the retired anonymous provider under an alias.
    for provider,url in (("consensus","https://mcp.example.com/mcp"),
                         ("alias","https://mcp.consensus.app/mcp")):
        monkeypatch.setenv("DRAGONZPYDER_MCP_PUBLIC_CATALOG_JSON",json.dumps([
            {"provider_id":provider,"url":url,"readonly_tools":["search"]}]))
        with pytest.raises(CapabilityHubError):
            reviewed_public_catalog_entries()
        with pytest.raises(CapabilityHubError,match="qualified authenticated"):
            asyncio.run(bind_reviewed_remote_mcp(CapabilityHub(),[
                ApprovedMCPServer(provider,url,frozenset({provider+"_search"}))]))


def test_microsoft_learn_specialist_requires_opt_in_egress_host_and_sdk(monkeypatch):
    from agent_platform.mcp_adapter import reviewed_public_catalog_entries
    from agent_platform.mcp_broker import McpRunCatalog
    flags(monkeypatch)
    monkeypatch.setenv("DRAGONZPYDER_MCP_PERSONAL_PUBLIC_CATALOG_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_PUBLIC_CATALOG_JSON","[]")
    monkeypatch.setenv("DRAGONZPYDER_MCP_MICROSOFT_LEARN_ENABLED","1")
    with pytest.raises(CapabilityHubError):
        reviewed_public_catalog_entries()
    monkeypatch.setenv("DRAGONZPYDER_MCP_TRUSTED_HOSTS","learn.microsoft.com")
    monkeypatch.setattr("agent_platform.mcp_host.sdk_auto_ready",lambda:False)
    with pytest.raises(CapabilityHubError):
        reviewed_public_catalog_entries()
    monkeypatch.setattr("agent_platform.mcp_host.sdk_auto_ready",lambda:True)
    entries=reviewed_public_catalog_entries()
    assert len(entries)==1
    entry=entries[0]
    assert entry.grant.url=="https://learn.microsoft.com/api/mcp"
    assert entry.grant.headers=={} and entry.grant.sdk_mode=="sdk_auto"
    assert entry.readonly_ids==frozenset({"microsoft_docs_search","microsoft_docs_fetch","microsoft_code_sample_search"})
    with pytest.raises(PermissionError):
        McpRunCatalog(entries)._one("microsoftlearn","write_file")
    monkeypatch.setenv("DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED","0")
    with pytest.raises(CapabilityHubError):
        reviewed_public_catalog_entries()
