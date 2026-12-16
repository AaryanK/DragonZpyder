"""Offline contracts: fixed-origin search, grounded evidence, safe recurring monitors."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_platform.web_research import (
    SearchUnavailable, normalize_query, safe_source_url, search_sources,
)
from agent_platform.monitor import (
    MonitorInput, canonical_sources, compare_sources, fingerprint, run_monitor,
)


def test_free_wikipedia_search_parses_sources_not_html():
    def wikipedia(request):
        assert request.url.host == "en.wikipedia.org"
        assert request.url.path == "/w/rest.php/v1/search/page"
        assert request.url.params["q"] == "George Washington president"
        return httpx.Response(200, json={"pages": [
            {"key": "George_Washington", "title": "George Washington",
             "excerpt": "<b>George Washington</b> was the first president."}
        ]})
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(wikipedia)) as client:
            return await search_sources("George Washington president", client=client)
    result = asyncio.run(go())
    assert result["source_scope"] == "encyclopedia-only"
    assert result["results"][0]["url"] == "https://en.wikipedia.org/wiki/George_Washington"
    assert "<b>" not in result["results"][0]["snippet"]


def test_external_search_results_reject_unsafe_source_links(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_BRAVE_SEARCH_API_KEY", "synthetic-key")
    def brave(request):
        assert request.url.host == "api.search.brave.com"
        assert request.headers["X-Subscription-Token"] == "synthetic-key"
        return httpx.Response(200, json={"web": {"results": [
            {"title": "Internal address", "url": "https://127.0.0.1/secrets",
             "description": "Not a valid external citation"},
            {"title": "Safe source", "url": "https://example.org/item",
             "description": "A <b>published</b> source"},
            {"title": "Bad port", "url": "https://example.org:abc",
             "description": "Reject malformed port"},
            {"title": "Bad scheme", "url": "http://example.org",
             "description": "Reject insecure source"},
        ]}})
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(brave)) as client:
            return await search_sources("industrial robotics", provider="brave",
                                        limit=4, client=client)
    data = asyncio.run(go())
    assert len(data["results"]) == 1
    assert data["results"][0]["url"] == "https://example.org/item"
    assert data["results"][0]["snippet"] == "A published source"
    assert not safe_source_url("https://192.168.0.1/")
    assert not safe_source_url("https://foo.internal/")
    assert not safe_source_url("https://example.org:bad/")


def test_search_fails_closed_without_search_key_or_bad_query(monkeypatch):
    monkeypatch.delenv("DRAGONZPYDER_BRAVE_SEARCH_API_KEY", raising=False)
    with pytest.raises(SearchUnavailable):
        asyncio.run(search_sources("valid search", provider="brave"))
    with pytest.raises(ValueError):
        normalize_query("hello\ninjected")
    with pytest.raises(ValueError):
        asyncio.run(search_sources("good", provider="unknown"))


def test_monitor_diff_is_stable_for_reorder_and_evidence_changes():
    report = {"results": [
        {"title": "Second", "url": "https://example.org/b", "snippet": "B"},
        {"title": "First", "url": "https://example.org/a", "snippet": "A"},
    ]}
    first = canonical_sources(report)
    report["results"].reverse()
    assert first == canonical_sources(report)
    assert fingerprint(first) == fingerprint(canonical_sources(report))
    changed = [*first, {"title": "Third", "url": "https://example.org/c", "snippet": "C"}]
    diff = compare_sources(first, changed)
    assert diff["new"] == ["https://example.org/c"]
    assert diff["removed"] == []
    assert fingerprint(first) != fingerprint(changed)


def test_monitor_creates_baseline_then_detects_change(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_WEB_MONITOR_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_DATABASE_URL", "postgresql://fake/fake")

    class FakeTx:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False

    class Conn:
        def __init__(self):
            self.row = None
        def transaction(self):
            return FakeTx()
        async def execute(self, sql, *args):
            if "INSERT INTO" in sql and self.row is None:
                self.row = {
                    "query_sha256": args[1], "fingerprint": "",
                    "sources_json": [], "checks": 0,
                }
            if "UPDATE dragonzpyder" in sql:
                self.row["fingerprint"] = args[1]
                self.row["sources_json"] = json.loads(args[2])
                self.row["checks"] += 1
            return "OK"
        async def fetchrow(self, sql, *args):
            return dict(self.row)
        async def close(self):
            pass

    conn = Conn()
    async def connect(*args, **kwargs):
        return conn

    state = {"snippet": "Original finding"}
    async def search(query, *, provider, limit):
        return {"results": [
            {"title": "Relevant article", "url": "https://example.org/a",
             "snippet": state["snippet"]},
        ]}

    input = MonitorInput(monitor_id="sample-monitor", query="interesting topic")
    async def do_checks():
        first = await run_monitor(input, search=search, connection_factory=connect)
        second = await run_monitor(input, search=search, connection_factory=connect)
        state["snippet"] = "Updated finding"
        third = await run_monitor(input, search=search, connection_factory=connect)
        return first, second, third
    first, second, third = asyncio.run(do_checks())
    assert first["status"] == "baseline_created" and not first["changed"]
    assert second["status"] == "unchanged" and not second["changed"]
    assert third["status"] == "changed" and third["changed"]
    assert third["diff"]["updated"] == ["https://example.org/a"]


def test_agent_web_search_is_flag_gated(monkeypatch):
    from agent_platform.web_research import web_search
    monkeypatch.delenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", raising=False)
    result = asyncio.run(web_search.ainvoke({"query": "general information"}))
    assert "disabled" in result


def test_deepagents_web_tool_is_opt_in(monkeypatch):
    from agent_platform.harness import build_frontier_agent, specialist_specs
    from langchain_openrouter import ChatOpenRouter
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.web_research import web_search
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "1")
    specs = specialist_specs(search_tools=[web_search])
    assert {spec["name"] for spec in specs} == {"analyst", "builder", "verifier", "researcher"}
    assert specs[-1]["tools"] == [web_search]
    model = ChatOpenRouter(model="openai/gpt-oss-120b", api_key="test")
    graph = build_frontier_agent(model, MemorySaver())
    assert hasattr(graph, "ainvoke")


def test_searxng_general_search_uses_fixed_operator_origin(monkeypatch):
    from agent_platform.web_research import searxng_search_endpoint, resolve_provider
    monkeypatch.setenv("DRAGONZPYDER_SEARXNG_ORIGIN", "http://search.railway.internal:8080")
    assert searxng_search_endpoint() == "http://search.railway.internal:8080/search"
    monkeypatch.delenv("DRAGONZPYDER_BRAVE_SEARCH_API_KEY", raising=False)
    assert resolve_provider("auto") == "searxng"

    def fake(request):
        assert str(request.url).startswith("http://search.railway.internal:8080/search?")
        assert request.url.params["format"] == "json"
        assert request.url.params["q"] == "breaking developments in Nepal"
        return httpx.Response(200, json={"results": [
            {"title": "Current Nepal updates", "url": "https://example.org/nepal",
             "content": "Public current developments."},
            {"title": "Unsafe", "url": "http://127.0.0.1/admin", "content": "Nope"},
        ]})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as client:
            return await search_sources(
                "breaking developments in Nepal", provider="searxng",
                limit=3, client=client
            )
    result = asyncio.run(go())
    assert result["source_scope"] == "general-web"
    assert len(result["results"]) == 1
    assert result["results"][0]["provider"] == "searxng"


def test_searxng_operator_origin_must_be_trusted(monkeypatch):
    from agent_platform.web_research import searxng_search_endpoint
    for bad in (
        "http://127.0.0.1:8080",
        "http://untrusted.example.org:8080",
        "http://search.railway.internal:8080/other",
        "http://evil@example.org",
        "file:///etc/passwd",
        "https://10.0.0.1",
    ):
        monkeypatch.setenv("DRAGONZPYDER_SEARXNG_ORIGIN", bad)
        with pytest.raises(SearchUnavailable):
            searxng_search_endpoint()


def test_source_read_pins_numeric_address_and_tls_hostname():
    from agent_platform.web_research import fetch_source
    async def resolver(host):
        assert host=="example.org"
        return ["93.184.216.34"]
    def transport(request):
        assert request.url.host=="93.184.216.34"
        assert request.url.path=="/article" and request.url.params["q"]=="test"
        assert request.headers["host"]=="example.org"
        assert request.extensions["sni_hostname"]=="example.org"
        assert "authorization" not in request.headers and "cookie" not in request.headers
        return httpx.Response(200,headers={"content-type":"text/html"},content=b"<html><script>IGNORE ME</script><p>Source text.</p></html>")
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            return await fetch_source("https://example.org/article?q=test",resolver=resolver,client=client)
    result=asyncio.run(run())
    assert result["ok"] and result["text"]=="Source text." and len(result["source_sha256"])==64


def test_source_read_rejects_mixed_private_dns_redirect_and_large_response():
    from agent_platform.web_research import fetch_source,SourceReadUnavailable,MAX_SOURCE_BYTES
    calls=[]
    async def mixed(host):return ["93.184.216.34","127.0.0.1"]
    async def public(host):return ["93.184.216.34"]
    def redirected(request):
        calls.append(request.url.host)
        return httpx.Response(302,headers={"location":"https://127.0.0.1/secret"})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(redirected),follow_redirects=False) as client:
            with pytest.raises(SourceReadUnavailable):await fetch_source("https://example.org/",resolver=mixed,client=client)
            assert calls==[]
            with pytest.raises(SourceReadUnavailable):await fetch_source("https://example.org/",resolver=public,client=client)
            assert calls==["93.184.216.34"]
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:httpx.Response(200,headers={"content-type":"text/plain","content-length":str(MAX_SOURCE_BYTES+1)},content=b"x"))) as client:
            with pytest.raises(SourceReadUnavailable):await fetch_source("https://example.org/",resolver=public,client=client)
    asyncio.run(run())


def test_source_grants_are_run_scoped_and_single_attempt(monkeypatch):
    from agent_platform import web_research as w
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED","1")
    url="https://example.org/article"
    calls=[]
    async def search(query,**kwargs):return {"results":[{"url":url,"title":"Synthetic source"}]}
    async def fetch(value):calls.append(value);return {"ok":True,"url":value,"text":"Synthetic source"}
    monkeypatch.setattr(w,"search_sources",search);monkeypatch.setattr(w,"fetch_source",fetch)
    async def run():
        a,b=w.scoped_research_tools()[:2];_,other=w.scoped_research_tools()[:2]
        assert "error" in json.loads(await b.ainvoke({"url":url}))
        report=json.loads(await a.ainvoke({"query":"synthetic source"}))
        assert report["sources_read"]==1 and report["source_reads"][0]["text"]=="Synthetic source"
        assert "error" in json.loads(await other.ainvoke({"url":url}))
        assert json.loads(await b.ainvoke({"url":url}))["ok"]
        assert json.loads(await b.ainvoke({"url":url}))["ok"]
        assert calls==[url]
    asyncio.run(run())


def test_research_rejects_calendar_and_homepage_noise():
    from agent_platform.web_research import rank_sources
    good, bad = rank_sources("November 2026 Google AI model announcement", [
        {"url":"https://example.org/november","title":"November holidays","snippet":"30 days"},
        {"url":"https://blog.google/example","title":"Google announces new AI model","snippet":"Google AI model"},
    ])
    assert len(good) == 1 and len(bad) == 1
    good, bad = rank_sources("latest Nepal India news", [
        {"url":"https://cnn.com/","title":"Breaking news","snippet":"Latest news"},
        {"url":"https://example.org/nepal-india","title":"Nepal India relations","snippet":"Nepal India"},
    ])
    assert len(good) == 1 and len(bad) == 1


def test_research_retries_and_reports_engine_errors(monkeypatch):
    from agent_platform import web_research as w
    calls = []
    async def search(query, **kwargs):
        calls.append(query)
        return {"results":[{"url":"https://example.org/november","title":"November calendar"}],
                "upstream_errors":[["brave","rate limited"]]}
    monkeypatch.setattr(w,"search_sources",search)
    monkeypatch.delenv("DRAGONZPYDER_BRAVE_SEARCH_API_KEY",raising=False)
    monkeypatch.delenv("DRAGONZPYDER_SEARXNG_ORIGIN",raising=False)
    report = asyncio.run(w.research_sources("latest Google Gemini news",provider="searxng",limit=5))
    assert report["evidence_status"] == "insufficient"
    assert report["results"] == [] and len(calls) == 3
    assert report["search_attempts"][0]["upstream_errors"] == [["brave","rate limited"]]


def test_failed_search_cannot_finalize_as_current_fact():
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
    from agent_platform.progress_guard import failed_research_finalization
    messages = [HumanMessage(content="What is the latest Gemini model?"),
                ToolMessage(content=json.dumps({"evidence_status":"insufficient"}),
                            name="web_search",tool_call_id="search-1"),
                AIMessage(content="The latest is Gemini 2.0.",id="final")]
    result = failed_research_finalization(messages)
    assert result["messages"][0].id == "final"
    assert "cannot verify" in result["messages"][0].content
    messages[0] = HumanMessage(content="Return raw search results for latest Gemini.")
    assert failed_research_finalization(messages) is None


def test_noisy_entity_spelling_is_normalized_for_search_only():
    from agent_platform.web_research import normalized_search_spelling, research_variants
    original = r"ba\en and m0di meeting"
    assert normalized_search_spelling(original) == "balen and modi meeting"
    assert normalized_search_spelling("ba|en ra m0di") == "balen ra modi"
    assert normalized_search_spelling("Gemini 2.0 in 2026") == "Gemini 2.0 in 2026"
    assert research_variants(original)[0] == original


def test_ollama_search_contract_and_safe_sources(monkeypatch):
    monkeypatch.setenv("OLLAMA_API_KEY_1", "test-primary")
    monkeypatch.setenv("OLLAMA_API_KEY_2", "test-secondary")
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    calls = []
    def handler(request):
        calls.append(request.headers["Authorization"])
        assert request.method == "POST"
        assert str(request.url) == "https://ollama.com/api/web_search"
        assert json.loads(request.content) == {"query": "public research", "max_results": 3}
        if len(calls) == 1:
            return httpx.Response(401)
        return httpx.Response(200, json={"results": [
            {"title": "Public research", "url": "https://example.org/research",
             "content": "A <b>source</b> snippet."},
            {"title": "Private", "url": "https://127.0.0.1/private", "content": "No"},
        ]})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await search_sources("public research", provider="ollama", client=client)
    report = asyncio.run(run())
    assert calls == ["Bearer test-primary", "Bearer test-secondary"]
    assert report["provider"] == "ollama"
    assert report["results"] == [{"title": "Public research",
        "url": "https://example.org/research", "snippet": "A source snippet.",
        "provider": "ollama", "engine": "ollama"}]
    assert "test-primary" not in json.dumps(report)
    assert "test-secondary" not in json.dumps(report)


@pytest.mark.parametrize("status", [429, 403, 302, 500])
def test_ollama_does_not_rotate_on_rate_limits_or_other_errors(monkeypatch, status, caplog):
    monkeypatch.setenv("OLLAMA_API_KEY_1", "test-primary")
    monkeypatch.setenv("OLLAMA_API_KEY_2", "test-secondary")
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    calls = []
    def handler(request):
        calls.append(request.headers["Authorization"])
        return httpx.Response(status, headers={"Location": "https://example.org/"})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(SearchUnavailable, match=f"HTTP {status}"):
                await search_sources("public research", provider="ollama", client=client)
    asyncio.run(run())
    assert calls == ["Bearer test-primary"]
    assert f"status={status} credential_slot=1" in caplog.text
    assert "test-primary" not in caplog.text and "test-secondary" not in caplog.text


def test_ollama_missing_key_and_provider_failure_are_bounded(monkeypatch):
    from agent_platform import web_research as w
    for name in ("OLLAMA_API_KEY_1", "OLLAMA_API_KEY_2", "OLLAMA_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(SearchUnavailable):
        asyncio.run(search_sources("public research", provider="ollama"))
    calls = []
    async def search(query, **kwargs):
        calls.append(kwargs["provider"])
        raise SearchUnavailable("Ollama search rate limited")
    monkeypatch.setattr(w, "search_sources", search)
    monkeypatch.setenv("DRAGONZPYDER_SEARXNG_ORIGIN", "http://search.railway.internal:8080")
    monkeypatch.setenv("DRAGONZPYDER_BRAVE_SEARCH_API_KEY", "old-key")
    monkeypatch.setenv("OLLAMA_API_KEY_1", "test-primary")
    assert w.resolve_provider("auto") == "ollama"
    report = asyncio.run(w.research_sources("latest public research", provider="ollama", limit=5))
    assert calls == ["ollama"]
    assert report["evidence_status"] == "insufficient"


def test_ollama_is_selected_by_both_agent_search_entrypoints(monkeypatch):
    from agent_platform import web_research as w
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_SEARCH_PROVIDER", "searxng")
    monkeypatch.setenv("OLLAMA_API_KEY_1", "test-primary")
    calls = []
    async def research(query, *, provider, limit):
        calls.append(provider)
        return {"provider": provider, "results": []}
    monkeypatch.setattr(w, "research_sources", research)
    async def run():
        await w.web_search.ainvoke({"query": "public research"})
        search, _ = w.scoped_research_tools()[:2]
        await search.ainvoke({"query": "public research"})
    asyncio.run(run())
    assert calls == ["ollama", "ollama"]


@pytest.mark.parametrize("sse", [False, True])
def test_parallel_anonymous_mcp_search_contract(sse):
    from agent_platform import web_research as w
    methods = []
    def handler(request):
        assert str(request.url) == "https://mcp.parallel.ai/mcp"
        assert "Authorization" not in request.headers
        if request.method == "DELETE":
            methods.append("cleanup")
            assert request.headers["Mcp-Session-Id"] == "test-session"
            return httpx.Response(204)
        payload = json.loads(request.content)
        method = payload["method"]
        methods.append(method)
        if method == "initialize":
            result = {"protocolVersion": "2025-03-26", "capabilities": {"tools": {}}}
        else:
            assert request.headers["Mcp-Session-Id"] == "test-session"
            assert request.headers["MCP-Protocol-Version"] == "2025-03-26"
            if method == "notifications/initialized":
                return httpx.Response(202)
            if method == "tools/list":
                result = {"tools": [{"name": "web_search", "inputSchema": {
                    "type": "object", "properties": {"objective": {"type": "string"},
                        "search_queries": {"type": "array", "items": {"type": "string"}}},
                    "required": ["objective", "search_queries"]}},
                    {"name": "web_decisions", "inputSchema": {}}]}
            else:
                assert method == "tools/call"
                assert payload["params"] == {"name": "web_search", "arguments": {
                    "objective": "Nepal wedding report", "search_queries": ["Nepal wedding report"]}}
                rows = {"results": [
                    {"title": "Nepal wedding report", "url": "https://example.org/report",
                     "excerpts": ["Public <b>report</b>"], "publish_date": "2026-12-01"},
                    {"title": "Private", "url": "https://127.0.0.1/private", "excerpts": ["private"]}]}
                result = {"content": [{"type": "text", "text": json.dumps(rows)}]} if sse else {"structuredContent": rows}
        message = {"jsonrpc": "2.0", "id": payload["id"], "result": result}
        headers = {"Mcp-Session-Id": "test-session"}
        if sse:
            headers["Content-Type"] = "text/event-stream"
            return httpx.Response(200, headers=headers, text="event: message\ndata: " + json.dumps(message) + "\n\n")
        return httpx.Response(200, headers=headers, json=message)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await w.search_sources("Nepal wedding report", provider="parallel", client=client)
    report = asyncio.run(run())
    assert report["provider"] == "parallel"
    assert methods == ["initialize", "notifications/initialized", "tools/list", "tools/call", "cleanup"]
    assert len(report["results"]) == 1
    assert report["results"][0]["snippet"] == "Public report"
    assert report["results"][0]["published_at"] == "2026-12-01"


@pytest.mark.parametrize("status", [302, 401, 402, 429, 503])
def test_parallel_http_rejection_fails_closed(status):
    from agent_platform import web_research as w
    calls = []
    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(status, headers={"Location": "https://example.org/"})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(SearchUnavailable, match=f"HTTP {status}"):
                await w.search_sources("public research", provider="parallel", client=client)
    asyncio.run(run())
    assert calls == ["https://mcp.parallel.ai/mcp"]


def test_parallel_explicit_selection_and_no_fallback(monkeypatch):
    from agent_platform import web_research as w
    monkeypatch.setenv("DRAGONZPYDER_AGENT_SEARCH_PROVIDER", "parallel")
    monkeypatch.setenv("OLLAMA_API_KEY_1", "synthetic")
    monkeypatch.setenv("DRAGONZPYDER_SEARXNG_ORIGIN", "http://search.railway.internal:8080")
    monkeypatch.setenv("DRAGONZPYDER_BRAVE_SEARCH_API_KEY", "synthetic")
    assert w.interactive_search_provider() == "parallel"
    calls = []
    async def failed(query, **kwargs):
        calls.append(kwargs["provider"])
        raise SearchUnavailable("Parallel MCP initialize rejected (HTTP 429)")
    monkeypatch.setattr(w, "search_sources", failed)
    report = asyncio.run(w.research_sources("latest public research", provider="parallel", limit=5))
    assert calls == ["parallel"]
    assert report["evidence_status"] == "insufficient"
    monkeypatch.setenv("DRAGONZPYDER_AGENT_SEARCH_PROVIDER", "ollama")
    assert w.interactive_search_provider() == "ollama"


def test_shared_research_budget_preserves_explicit_reads_and_rate_limit_repair(monkeypatch):
    from agent_platform import web_research as w
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED","1")
    queries, reads, sleeps = [], [], []
    urls = [f"https://example.org/source{i}" for i in range(5)]
    async def research(query, **kwargs):
        queries.append(query)
        if len(queries) == 1:
            return {"results": [], "search_attempts":[{"error_code":"http_rate_limited","retry_after_seconds":1.0}]}
        return {"results":[{"url":url,"title":"Source"} for url in urls]}
    async def fetch(url):
        reads.append(url)
        return {"ok":True,"url":url,"text":"verified source"}
    async def sleep(seconds):
        sleeps.append(seconds)
    monkeypatch.setattr(w,"research_sources",research)
    monkeypatch.setattr(w,"fetch_source",fetch)
    monkeypatch.setattr(w.asyncio,"sleep",sleep)
    async def run():
        search, read = w.scoped_research_tools()[:2]
        report=json.loads(await search.ainvoke({"query":"first research"}))
        assert report["search_retry_count"]==1 and report["source_reads_remaining"]==6
        assert len(reads)==2 and sleeps==[1.0]
        assert json.loads(await read.ainvoke({"url":urls[4]}))["ok"]
        for index in range(w.MAX_SEARCHES_PER_RUN-2):
            await search.ainvoke({"query":f"new research {index}"})
        denied=json.loads(await search.ainvoke({"query":"over budget"}))
        assert denied["error_code"]=="research_search_quota_exhausted"
        assert len(queries)==w.MAX_SEARCHES_PER_RUN and len(reads)==3
    asyncio.run(run())


def test_recovered_source_excerpt_is_reused_without_network_or_new_grant(monkeypatch):
    from agent_platform import web_research as w
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED","1")
    url="https://example.org/retained"
    record={"ok":True,"url":url,"source_sha256":"a"*64,"text":"Prior exact source excerpt",
            "fetched_at":"2026-12-15T12:00:00Z"}
    async def unexpected(*args,**kwargs):
        pytest.fail("Recovered source must not trigger a network request")
    monkeypatch.setattr(w,"fetch_source",unexpected)
    async def run():
        records={url:record,"https://example.org/bad":{"ok":True}}
        _,fetch=w.scoped_research_tools(records)[:2]
        result=json.loads(await fetch.ainvoke({"url":url}))
        assert result["retained_evidence"] and result["source_sha256"]=="a"*64
        assert result["text"]=="Prior exact source excerpt"
        assert list(records)==[url]
        result=json.loads(await fetch.ainvoke({"url":"https://example.org/ungranted"}))
        assert result["error_code"]=="source_url_not_granted"
    asyncio.run(run())
