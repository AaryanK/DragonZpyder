"""No-network acceptance of a shared MCP template across independent providers."""
import asyncio
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_platform.mcp_broker import (
    CatalogGrant, McpGrant, McpRunCatalog, catalog_tools,
)
from agent_platform.mcp_adapter import reviewed_public_catalog_tools

SCHEMA = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "minLength": 1},
        "limit": {"type": "integer", "minimum": 1, "maximum": 5},
    },
    "required": ["query"],
    "additionalProperties": False,
}


def entry(provider, name="lookup", *, allowed=True):
    host = provider + ".example.com"
    return CatalogGrant(
        McpGrant(provider, "https://" + host + "/mcp", frozenset({host}),
                 {}, frozenset({name})),
        frozenset({name}) if allowed else frozenset(),
        "Search document archives",
    )


class FakeTool:
    description = "Find matching records."
    def __init__(self, provider, name, calls, schema, result):
        self.provider, self.name, self.calls = provider, name, calls
        self.args_schema, self.result = schema, result

    async def ainvoke(self, arguments):
        self.calls.append((self.provider, arguments))
        return self.result


@pytest.fixture
def sdk(monkeypatch):
    discoveries, calls = [], []
    state = {"schema": SCHEMA, "result": {"records": [1]}}
    class Client:
        def __init__(self, config):
            self.provider = next(iter(config))
            discoveries.append(self.provider)

        async def get_tools(self):
            return [FakeTool(self.provider, name, calls, state["schema"], state["result"])
                    for name in ("lookup", "get.item", "get_item", "GetRecord", "delete", "microsoft_docs_search")]
    monkeypatch.setattr("langchain_mcp_adapters.client.MultiServerMCPClient", Client)
    return discoveries, calls, state


def test_bounded_search_of_thousand_connections_does_not_discover_every_server(sdk):
    discoveries, calls, _ = sdk
    catalog = McpRunCatalog([entry("provider" + str(i)) for i in range(1000)])
    result = catalog.search("lookup", limit=20)
    assert len(result) == 20
    assert discoveries == calls == []
    assert [t.name for t in catalog_tools(catalog)] == [
        "search_tools", "describe_tool", "invoke_tool",
    ]


def test_foreground_search_does_not_rank_discarded_generic_candidates(monkeypatch):
    from agent_platform.mcp_managed_catalog import ManagedMcpRunCatalog
    from agent_platform import tool_relevance
    catalog=ManagedMcpRunCatalog([entry("archive")],owner="test",manager=object(),scheduled=False)
    def unnecessary(*args,**kwargs):
        raise AssertionError("Foreground search must not run discarded generic ranking")
    monkeypatch.setattr(tool_relevance,"rank_candidates",unnecessary)
    assert catalog.search("lookup")[0]["provider_id"]=="archive"
    with pytest.raises(ValueError,match="bounded MCP search query"):
        catalog.search(" ")
    with pytest.raises(ValueError,match="Invalid MCP search limit"):
        catalog.search("lookup",limit=True)


def test_shared_template_two_independent_providers_and_same_tool_name(sdk):
    discoveries, calls, _ = sdk
    catalog = McpRunCatalog([entry("archive"), entry("library")])
    async def run():
        for provider in ("archive", "library"):
            info = await catalog.describe(provider, "lookup")
            assert info["input_schema"] == SCHEMA
            result = await catalog.invoke(
                provider, "lookup", {"query": "physics"}, info["schema_sha256"],
            )
            assert result["receipt"]["provider_id"] == provider
            assert result["receipt"]["capability_id"] == "lookup"
            assert len(result["receipt"]["result_sha256"]) == 64
            assert result["result"] == {"records": [1]}
            assert result["objective_verified"] is False
    asyncio.run(run())
    assert discoveries == ["archive", "archive", "library", "library"]
    assert calls == [("archive", {"query": "physics"}), ("library", {"query": "physics"})]


def test_exact_identities_disambiguate_colliding_legacy_aliases(sdk):
    grant = entry("archive", "get.item").grant
    names = frozenset({"get.item", "get_item", "GetRecord"})
    catalog = McpRunCatalog([CatalogGrant(
        McpGrant(grant.provider_id, grant.url, grant.allowed_hosts, {}, names), names
    )])
    async def run():
        for name in sorted(names):
            info = await catalog.describe("archive", name)
            result = await catalog.invoke("archive", name, {"query": "q"}, info["schema_sha256"])
            assert result["receipt"]["capability_id"] == name
    asyncio.run(run())
    assert len(sdk[1]) == 3


def test_schema_changes_and_invalid_json_schema_arguments_do_not_execute(sdk):
    _, calls, state = sdk
    catalog = McpRunCatalog([entry("archive")])
    async def run():
        info = await catalog.describe("archive", "lookup")
        for bad in ({}, {"query": ""}, {"query": "q", "limit": 6},
                    {"query": "q", "limit": "2"}, {"query": "q", "extra": True}):
            with pytest.raises(ValueError):
                await catalog.invoke("archive", "lookup", bad, info["schema_sha256"])
        state["schema"] = {**SCHEMA, "required": ["query", "limit"]}
        with pytest.raises(ValueError, match="schema changed"):
            await catalog.invoke("archive", "lookup", {"query": "q"}, info["schema_sha256"])
    asyncio.run(run())
    assert calls == []


def test_unapproved_provider_or_tool_is_rejected_before_discovery(sdk):
    discoveries, calls, _ = sdk
    catalog = McpRunCatalog([entry("archive"), entry("library", allowed=False)])
    async def run():
        for provider, tool in (("unknown", "lookup"), ("archive", "delete"),
                               ("library", "lookup")):
            with pytest.raises(PermissionError):
                await catalog.describe(provider, tool)
            with pytest.raises(PermissionError):
                await catalog.invoke(provider, tool, {"query": "x"}, "a" * 64)
    asyncio.run(run())
    assert discoveries == calls == []


@pytest.mark.parametrize("result", [
    [{"type": "text", "text": '{"status":"waiting_for_approval"}'}],
    {"structuredContent": {"status": "denied"}},
    {"isError": True},
    '{"ok":false}',
])
def test_structured_mcp_failures_never_receive_completion_receipt(sdk, result):
    _, calls, state = sdk
    state["result"] = result
    catalog = McpRunCatalog([entry("archive")])
    async def run():
        info = await catalog.describe("archive", "lookup")
        with pytest.raises(RuntimeError, match="unsuccessful"):
            await catalog.invoke("archive", "lookup", {"query": "q"}, info["schema_sha256"])
    asyncio.run(run())
    assert len(calls) == 1


def test_manifest_catalog_requires_explicit_egress_and_operator_review(monkeypatch, sdk):
    for flag in ("DRAGONZPYDER_MCP_PERSONAL_PUBLIC_CATALOG_ENABLED",
                 "DRAGONZPYDER_MCP_EXPERIMENTAL_ENABLED",
                 "DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED"):
        monkeypatch.delenv(flag, raising=False)
    assert reviewed_public_catalog_tools() == []
    monkeypatch.setenv("DRAGONZPYDER_MCP_PERSONAL_PUBLIC_CATALOG_ENABLED", "1")
    with pytest.raises(RuntimeError, match="egress"):
        reviewed_public_catalog_tools()
    for flag in ("DRAGONZPYDER_MCP_EXPERIMENTAL_ENABLED",
                 "DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED"):
        monkeypatch.setenv(flag, "1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_TRUSTED_HOSTS", "archive.example.com,library.example.com")
    rows = [{"provider_id": p, "url": "https://" + p + ".example.com/mcp",
             "readonly_tools": ["lookup"]} for p in ("archive", "library")]
    monkeypatch.setenv("DRAGONZPYDER_MCP_PUBLIC_CATALOG_JSON", json.dumps(rows))
    tools = {t.name: t for t in reviewed_public_catalog_tools()}
    assert set(tools) == {"search_tools", "describe_tool", "invoke_tool"}
    assert len(tools["search_tools"].invoke({"query": "lookup"})) == 2
    assert sdk[0] == []
    rows[1]["url"] = "https://unreviewed.example.com/mcp"
    monkeypatch.setenv("DRAGONZPYDER_MCP_PUBLIC_CATALOG_JSON", json.dumps(rows))
    with pytest.raises(RuntimeError, match="Invalid reviewed"):
        reviewed_public_catalog_tools()


def test_actual_langchain_tool_message_preserves_structured_mcp_content():
    from langchain_core.tools import StructuredTool
    from agent_platform.mcp_broker import invoke_granted_mcp_tool
    async def lookup(query: str):
        return ([{"type": "text", "text": "found record"}],
                {"structured_content": {"records": [{"id": "record-1"}]}})
    tool = StructuredTool.from_function(
        coroutine=lookup, name="archive_lookup", description="Search records",
        response_format="content_and_artifact",
    )
    outcome = asyncio.run(invoke_granted_mcp_tool(
        tools=[tool], provider_id="archive", capability_id="lookup",
        approved_ids=frozenset({"lookup"}), arguments={"query": "test"},
    ))
    assert outcome.result["structuredContent"]["records"][0]["id"] == "record-1"
    assert outcome.receipt.started_at and outcome.receipt.finished_at
    assert len(outcome.receipt.schema_sha256) == 64


def test_actual_langchain_artifact_failure_is_not_success():
    from langchain_core.tools import StructuredTool
    from agent_platform.mcp_broker import invoke_granted_mcp_tool
    async def lookup(query: str):
        return ("pending", {"structured_content": {"status": "waiting_for_approval"}})
    tool = StructuredTool.from_function(
        coroutine=lookup, name="archive_lookup", description="Search records",
        response_format="content_and_artifact",
    )
    with pytest.raises(RuntimeError, match="unsuccessful"):
        asyncio.run(invoke_granted_mcp_tool(
            tools=[tool], provider_id="archive", capability_id="lookup",
            approved_ids=frozenset({"lookup"}), arguments={"query": "test"},
        ))


def test_normalized_ranker_handles_plural_camel_case_and_abstains_on_ambiguity():
    from agent_platform.tool_relevance import rank_candidates, direct_candidates
    entries = [("archive", "Document storage", ["listDocuments", "workflow.list"]),
               ("calendar", "Calendar", ["listEvents"])]
    assert rank_candidates("show my workflows", entries)[0].tool_name == "workflow.list"
    assert direct_candidates("list documents", entries)[0].tool_name == "listDocuments"
    assert direct_candidates("delete documents", entries) == []
    assert direct_candidates("hello there", entries) == []
    assert direct_candidates("list workflows", [
        ("one", "", ["workflow.list"]), ("two", "", ["workflow.list"])]) == []


def test_direct_prefetch_does_not_execute_or_remove_lazy_fallback():
    from agent_platform.mcp_managed_catalog import direct_read_tools

    class Catalog(McpRunCatalog):
        async def describe(self, provider_id, tool_name):
            raise RuntimeError("synthetic unavailable")
        async def invoke(self, *args, **kwargs):
            raise AssertionError("Prefetch must not execute")

    catalog = Catalog([entry("archive", "document.list")])
    assert asyncio.run(direct_read_tools(catalog, "list documents")) == []
    assert [t.name for t in catalog_tools(catalog)] == [
        "search_tools","describe_tool","invoke_tool"]


def test_kiwi_public_foreground_grant_uses_no_oauth_and_revokes(monkeypatch):
    from agent_platform.mcp_adapter import FIRST_PARTY_PUBLIC_FLAG, reviewed_public_catalog_entries
    from agent_platform.mcp_managed_catalog import ManagedMcpRunCatalog, managed_catalog_tools
    from agent_platform.mcp_broker import _connection
    from agent_platform.mcp_connections import ConnectionDenied
    monkeypatch.delenv("RAILWAY_ENVIRONMENT_NAME", raising=False)
    monkeypatch.setattr("agent_platform.mcp_network_boundary.enabled", lambda: False)
    for flag in (FIRST_PARTY_PUBLIC_FLAG, "DRAGONZPYDER_MCP_EXPERIMENTAL_ENABLED",
                 "DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED", "DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED"):
        monkeypatch.setenv(flag, "1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_TRUSTED_HOSTS", "mcp.kiwi.com")
    monkeypatch.setenv("DRAGONZPYDER_MCP_PUBLIC_CATALOG_JSON", json.dumps([{
        "provider_id": "kiwi", "url": "https://mcp.kiwi.com",
        "readonly_tools": ["search-flight"], "description": "Kiwi.com flight search",
    }]))
    entries = reviewed_public_catalog_entries(enabled_flag=FIRST_PARTY_PUBLIC_FLAG)
    class Manager:
        async def list_connections(self, owner):
            return []
        async def grant(self, **kwargs):
            raise AssertionError("Anonymous provider must not request OAuth credentials")
    calls = []
    async def authorize():
        calls.append("authorized")
    async def run():
        class PublicOnlyManager(Manager):
            async def list_connections(self, owner):
                raise AssertionError("Public-only setup must not read private inventory")
        tools = await managed_catalog_tools(manager=PublicOnlyManager(), owner="test",
            selected_account_ids=[], authorize=authorize, public_entries=entries)
        assert [t.name for t in tools] == ["search_tools", "describe_tool", "invoke_tool"]
        assert tools[0].invoke({"query": "flight"}) == [{"provider_id": "kiwi", "tool_name": "search-flight"}]
        from agent_platform.mcp_managed_catalog import app_directory_tools
        directory = {t.name:t for t in app_directory_tools(manager=Manager(), owner="test",
            selected_account_ids=[], authorize=authorize, live_actions=set(), public_entries=entries)}
        found = await directory["search_apps"].ainvoke({"query":"Kiwi flight"})
        assert any(row["service"] == "kiwi" and row["provider_id"] == "kiwi"
                   and row["authentication"] == "none" and row["access"] == "available" for row in found)
        inventory = await directory["list_app_tools"].ainvoke({"service":"kiwi"})
        assert inventory["reviewed_reads"] == ["search-flight"] and not inventory["complete"]
        assert (await directory["request_app_connection"].ainvoke({"service":"kiwi"}))["status"] == "available"
        calls.clear()
        catalog = ManagedMcpRunCatalog(entries, owner="test", manager=Manager(),
            scheduled=False, authorize=authorize, public_entries=entries)
        grant = await catalog._fresh_grant("kiwi", "search-flight")
        assert grant.headers == {} and _connection(grant)["url"] == "https://mcp.kiwi.com"
        assert calls == ["authorized"]
        with pytest.raises(PermissionError):
            await catalog._fresh_grant("kiwi", "feedback-to-devs")
        with pytest.raises(ConnectionDenied):
            await managed_catalog_tools(manager=Manager(), owner="test", selected_account_ids=[],
                authorize=authorize, public_entries=entries, scheduled=True)
        monkeypatch.delenv(FIRST_PARTY_PUBLIC_FLAG)
        with pytest.raises(PermissionError):
            await catalog._fresh_grant("kiwi", "search-flight")
    asyncio.run(run())


def test_public_root_endpoint_does_not_relax_credential_bearing_root():
    from agent_platform.mcp_broker import _connection
    grant = McpGrant("kiwi", "https://mcp.kiwi.com", frozenset({"mcp.kiwi.com"}),
                     {"Authorization": "Bearer synthetic"}, frozenset({"search-flight"}))
    with pytest.raises(ValueError, match="approved"):
        _connection(grant)

@pytest.mark.parametrize("drift_at",["broker","sdk"])
def test_ci_engineering_read_refreshes_only_proven_pre_dispatch_schema_drift(drift_at):
    from mcp_egress_authenticated_ci import reviewed_engineering_read
    from agent_platform.mcp_broker import _json_bytes, schema_digest
    from agent_platform.mcp_host import McpHostUnavailable
    import hashlib
    class Catalog:
        descriptions=0
        attempts=0
        dispatched=0
        async def describe(self,provider,tool):
            assert (provider,tool)==("microsoftlearn","microsoft_docs_search")
            self.descriptions+=1
            schema={"type":"object","properties":{"query":{"type":"string"}},"description":str(self.descriptions)}
            self.digest=schema_digest(schema)
            return {"provider_id":provider,"tool_name":tool,"permission":"reviewed_read_only",
                    "input_schema":schema,"schema_sha256":self.digest}
        async def invoke(self,provider,tool,arguments,digest,*,_verify_full_result):
            assert digest==self.digest
            self.attempts+=1
            if self.attempts==1:
                if drift_at=="broker":
                    raise ValueError("MCP tool schema changed; describe again before invocation")
                raise McpHostUnavailable("MCP schema changed before invocation")
            self.dispatched+=1
            data={"url":"https://learn.microsoft.com/example","title":"Azure Functions"}
            receipt={"status":"completed","provider_id":provider,"capability_id":tool,
                        "schema_sha256":digest,"arguments_sha256":hashlib.sha256(_json_bytes(arguments)).hexdigest(),
                        "result_sha256":hashlib.sha256(_json_bytes(data)).hexdigest()}
            _verify_full_result(_json_bytes(data),receipt)
            return {"receipt":receipt,"result":data,"result_truncated":False}
    catalog=Catalog()
    schema,result=asyncio.run(reviewed_engineering_read(catalog))
    assert catalog.descriptions==catalog.attempts==2
    assert catalog.dispatched==1
    assert result["receipt"]["schema_sha256"]==schema["schema_sha256"]


@pytest.mark.parametrize("failure",[ValueError("MCP arguments do not satisfy the advertised schema"),
                                    ValueError("untrusted provider content"),
                                    TimeoutError("unknown dispatched outcome")])
def test_ci_engineering_read_never_retries_unclassified_or_dispatched_failure(failure,capsys):
    from mcp_egress_authenticated_ci import reviewed_engineering_read
    class Catalog:
        attempts=0
        async def describe(self,provider,tool):
            return {"provider_id":provider,"tool_name":tool,"permission":"reviewed_read_only",
                    "input_schema":{"properties":{"query":{}}},"schema_sha256":"a"*64}
        async def invoke(self,*args,**kwargs):
            self.attempts+=1
            raise failure
    catalog=Catalog()
    with pytest.raises(type(failure)):
        asyncio.run(reviewed_engineering_read(catalog))
    assert catalog.attempts==1
    assert "untrusted provider content" not in capsys.readouterr().out


def test_full_evidence_verifier_preserves_exact_receipt_and_model_display_bound(sdk):
    from agent_platform.mcp_broker import _json_bytes
    import hashlib
    _,calls,state=sdk
    # Put the oracle beyond the display prefix; the full verifier must observe it.
    state["result"]={"a":"z"*40000,"z":"https://learn.microsoft.com/ Azure Functions"}
    catalog=McpRunCatalog([entry("microsoftlearn","microsoft_docs_search")])
    async def run():
        from mcp_egress_authenticated_ci import reviewed_engineering_read
        schema,result=await reviewed_engineering_read(catalog)
        assert result["result_truncated"] is True
        assert len(result["result"].encode("utf-8"))==32000
        assert "learn.microsoft.com" not in result["result"]
        assert result["receipt"]["result_sha256"]==hashlib.sha256(_json_bytes(state["result"])).hexdigest()
        assert len(calls)==1
        # Same full payload with an invalid oracle must remain a failed canary.
        state["result"]["z"]="unrelated provider data"
        with pytest.raises(AssertionError,match="engineering_content_oracle"):
            await reviewed_engineering_read(catalog)
        assert len(calls)==2
        state["result"]["z"]="https://learn.microsoft.com/ Azure Functions secret-token"
        with pytest.raises(AssertionError,match="engineering_provider_isolation"):
            await reviewed_engineering_read(catalog, forbidden_token="secret-token")
        assert len(calls)==3
        state["result"]["a"]="z"*600000
        with pytest.raises(ValueError,match="transport bound"):
            await reviewed_engineering_read(catalog)
        assert len(calls)==4
    asyncio.run(run())
