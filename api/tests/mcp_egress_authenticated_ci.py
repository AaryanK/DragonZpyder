"""Real GitHub MCP read from the restricted CI namespace.

Credentials are either a short-lived GitHub Actions token or an explicitly
approved disposable scholarly API key, each supplied only to its own probe
via stdin. This does not test user OAuth or activate any application gate.
"""
import asyncio
import json
import os
import sys
import socket
import socketserver
import threading
from agent_platform.mcp_network_boundary import _pipe

import httpx

from agent_platform.mcp_broker import CatalogGrant, McpGrant, McpRunCatalog
from agent_platform.mcp_connections import ReviewedProvider, discover_oauth
from agent_platform.mcp_host import McpHostUnavailable, probe_grant, sdk_version, MODERN_SDK_VERSION

PROXY = "http://10.231.72.1:18443"


class LocalProxy(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.create_connection(('10.231.72.1',18443),timeout=8) as upstream:
            self.request.settimeout(8)
            upstream.settimeout(8)
            _pipe(self.request,upstream)


# Exact authored local error messages only; never print provider error text.
VALUE_FAILURES={
    "MCP tool schema changed; describe again before invocation":"schema_changed_before_dispatch",
    "MCP arguments do not satisfy the advertised schema":"arguments_invalid",
    "MCP input schema exceeds description bound":"description_schema_bound",
    "MCP tool input schema unavailable":"schema_unavailable",
    "Authorized MCP tool not discovered uniquely":"tool_not_unique",
    "Exact schema hash from describe_tool is required":"schema_digest_invalid",
    "MCP tool arguments exceed execution bound":"argument_bound",
}
def failure_code(exc):
    from agent_platform.mcp_network_boundary import child_failure
    if isinstance(exc,ValueError):
        return VALUE_FAILURES.get(str(exc),"unclassified_value_error")
    if isinstance(exc,McpHostUnavailable) and str(exc)=="MCP schema changed before invocation":
        return "schema_changed_before_dispatch"
    return child_failure(exc)


async def reviewed_engineering_read(catalog, *, forbidden_token=None):
    """Fixed synthetic read only; one fresh description after proven pre-dispatch drift.

    The broker and SDK each check the complete exact schema before invoking.
    A generic ValueError, provider exception, timeout or failed result cannot
    be retried here. This is not a production retry policy.
    """
    provider="microsoftlearn"
    tool="microsoft_docs_search"
    arguments={"query":"Azure Functions Python programming model"}
    for attempt in range(2):
        print("BEGIN Microsoft Learn exact schema discovery",flush=True)
        try:
            schema=await catalog.describe(provider,tool)
            assert schema["provider_id"]==provider and schema["tool_name"]==tool
            assert schema["permission"]=="reviewed_read_only"
            assert "query" in schema["input_schema"].get("properties",{})
            print("PASS Microsoft Learn exact live schema",flush=True)
        except Exception as exc:
            print("BLOCKED Microsoft Learn discovery:",failure_code(exc),flush=True)
            raise
        print("BEGIN Microsoft Learn exact read invocation",flush=True)
        from agent_platform.mcp_broker import _json_bytes
        import hashlib
        verified = []
        def verify_full_result(data,receipt):
            # Verify complete bytes inside this isolated trusted process, before
            # the model-facing display limit. Never log provider payloads.
            assert receipt["status"]=="completed", "engineering_receipt_status"
            assert receipt["provider_id"]==provider, "engineering_provider_identity"
            assert receipt["capability_id"]==tool, "engineering_tool_identity"
            assert receipt["schema_sha256"]==schema["schema_sha256"], "engineering_schema_identity"
            assert receipt["arguments_sha256"]==hashlib.sha256(_json_bytes(arguments)).hexdigest(), "engineering_arguments_identity"
            assert receipt["result_sha256"]==hashlib.sha256(data).hexdigest(), "engineering_result_identity"
            if forbidden_token:
                assert forbidden_token.encode("utf-8") not in data, "engineering_provider_isolation"
            serialized=data.decode("utf-8").lower()
            assert "https://learn.microsoft.com/" in serialized and "azure functions" in serialized, "engineering_content_oracle"
            verified.append((receipt, len(data)>32000,
                             data[:32000].decode("utf-8",errors="replace") if len(data)>32000 else json.loads(data)))
        try:
            result=await catalog.invoke(provider,tool,arguments,schema["schema_sha256"],
                                        _verify_full_result=verify_full_result)
        except Exception as exc:
            reason=failure_code(exc)
            print("BLOCKED Microsoft Learn invocation:",reason,flush=True)
            if attempt==0 and reason=="schema_changed_before_dispatch":
                print("RECHECK Microsoft Learn schema; previous read not dispatched",flush=True)
                continue
            raise
        print("BEGIN Microsoft Learn receipt verification",flush=True)
        assert len(verified)==1, "engineering_complete_evidence_missing"
        receipt,truncated,projection=verified[0]
        assert result["receipt"]==receipt, "engineering_receipt_projection_identity"
        assert result["result_truncated"] is truncated, "engineering_display_bound"
        assert result["result"]==projection, "engineering_projection_identity"
        print("PASS Microsoft Learn exact full receipt and bounded display projection",flush=True)
        print("PASS Microsoft Learn official engineering read and documentation evidence",flush=True)
        return schema,result
    raise AssertionError("Unreachable engineering qualification state")


async def main(token):
    modern = len(sys.argv)>1 and sys.argv[1]=='modern'
    if modern:
        # Same fixed loopback HTTP proxy interface used by the isolated child;
        # CI's outer namespace firewall permits only the test relay.
        server=socketserver.ThreadingTCPServer(('127.0.0.1',18443),LocalProxy)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        os.environ.update(DRAGONZPYDER_MCP_SDK_AUTO_ENABLED='1',
                          DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED='1',
                          DRAGONZPYDER_MCP_ISOLATED_CHILD='1')
    provider = ReviewedProvider.parse({
        "provider_id": "github",
        "mcp_url": "https://api.githubcopilot.com/mcp",
        "issuer": "https://github.com/login/oauth",
        "readonly_tools": ["get_file_contents", "issue_read"],
        "scheduled_tools": [],
        "requested_scopes": [],
        "registration": "pre_registered",
        "client_id": "discovery-only-placeholder",
        "token_endpoint_auth_method": "client_secret_post",
        "client_secret_env": "DZ_GITHUB_APP_CLIENT_SECRET",
        "sdk_mode": "legacy_adapter",
        "description": "Read explicitly authorized GitHub repository content and issues",
    })
    async with httpx.AsyncClient(proxy=PROXY, timeout=15,
                                 follow_redirects=False, trust_env=False) as http:
        response=await http.get("https://api.github.com/repos/AaryanK/DragonZpyder",
                                headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json"})
        assert response.status_code==200, "Authenticated REST fixture unavailable: HTTP "+str(response.status_code)
        assert response.json()["full_name"]=="AaryanK/DragonZpyder"
        print("PASS authenticated TLS fixture through restricted relay",flush=True)
        metadata = await discover_oauth(provider, http)
    assert metadata["issuer"] == provider.issuer
    print("PASS actual GitHub OAuth metadata through restricted relay", flush=True)

    # The actual legacy adapter uses the standard HTTP client proxy environment.
    # Kernel rules independently deny fallback direct connections.
    os.environ["HTTPS_PROXY"] = PROXY
    os.environ["HTTP_PROXY"] = PROXY
    os.environ["NO_PROXY"] = ""
    name = "get_file_contents"
    allowed = frozenset({name})
    grant = McpGrant("github", provider.mcp_url,
                     frozenset({"api.githubcopilot.com"}),
                     {"Authorization": "Bearer " + token}, allowed,
                     "sdk_auto" if modern else "legacy_adapter")
    # Separate SDK negotiation, schema discovery, and invocation. Only fixed
    # checkpoints and the host's bounded protocol/capability projection may be
    # logged; never provider exception text or response bodies.
    if modern:
        assert sdk_version() == MODERN_SDK_VERSION, "Unexpected modern SDK version"
        print("BEGIN modern SDK negotiation", flush=True)
        negotiated = await probe_grant(grant)
        assert negotiated["advertised"]["tools"], "MCP tools not advertised"
        print("PASS modern SDK negotiation and tools capability", flush=True)
    entries=[CatalogGrant(grant, allowed, "GitHub read qualification")]
    if modern:
        # Independently reviewed public engineering read in the same catalog.
        # GitHub credentials and repository contents are never passed to it.
        engineering_names=frozenset({"microsoft_docs_search"})
        entries.append(CatalogGrant(McpGrant("microsoftlearn","https://learn.microsoft.com/api/mcp",
            frozenset({"learn.microsoft.com"}),{},engineering_names,"sdk_auto"),
            engineering_names,"Official engineering documentation"))
    catalog = McpRunCatalog(entries)
    print("BEGIN "+grant.sdk_mode+" exact schema discovery", flush=True)
    schema = await catalog.describe("github", name)
    print("PASS "+grant.sdk_mode+" exact schema discovery", flush=True)
    print("BEGIN "+grant.sdk_mode+" exact read invocation", flush=True)
    result = await catalog.invoke("github", name, {
        "owner": "AaryanK", "repo": "DragonZpyder", "path": "AGENTS.md",
    }, schema["schema_sha256"])
    assert result["receipt"]["status"] == "completed"
    assert "DragonZpyder" in json.dumps(result["result"])
    print("PASS authenticated repository read via "+grant.sdk_mode+" catalog and restricted relay", flush=True)
    print("PASS receipt completed; no repository content or credential printed", flush=True)
    if modern:
        # Prove provider isolation and two real reads under one run catalog.
        try:
            await catalog.describe("microsoftlearn",name)
        except PermissionError:
            pass
        else:
            raise AssertionError("Cross-provider capability substitution accepted")
        technical_schema,technical=await reviewed_engineering_read(catalog, forbidden_token=token)
        assert result["receipt"]["provider_id"]=="github"
        assert result["receipt"]["schema_sha256"]==schema["schema_sha256"]
        assert technical["receipt"]["result_sha256"]!=result["receipt"]["result_sha256"]
        # Content and credential isolation were checked against the complete receipt above.
        print("PASS one run catalog: authenticated GitHub and independent Microsoft Learn read; exact provider isolation",flush=True)
        server.shutdown();server.server_close()


async def workspace_public():
    """Qualify actual unauthenticated tools/list, never user OAuth or tool execution."""
    from urllib.parse import urlsplit
    from agent_platform.google_workspace_mcp import endpoint, READ_TOOLS
    from agent_platform.mcp_host import advertised_tool_catalog, modern_discover
    from agent_platform.mcp_network_boundary import child_failure
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 18443), LocalProxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    os.environ.update(DRAGONZPYDER_MCP_SDK_AUTO_ENABLED="1",
                      DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED="1",
                      DRAGONZPYDER_MCP_ISOLATED_CHILD="1")
    services = ("gmail", "people", "docs", "sheets", "calendar", "drive")
    semaphore = asyncio.Semaphore(3)
    async def check(service):
        async with semaphore:
            try:
                url = endpoint(service)
                expected = READ_TOOLS[service][0]
                grant = McpGrant("google"+service, url, frozenset({urlsplit(url).hostname}),
                                 {}, frozenset({expected}), "sdk_auto")
                catalog = await advertised_tool_catalog(grant)
                assert expected in {x["name"] for x in catalog}
                tools = await modern_discover(grant)
                assert len(tools) == 1 and tools[0].name == expected
                print("PASS Google Workspace public discovery:", service, flush=True)
                return True
            except Exception as exc:
                print("BLOCKED Google Workspace public discovery:", service, child_failure(exc), flush=True)
                return False
    try:
        outcomes = await asyncio.gather(*(check(service) for service in services))
        if not all(outcomes):
            raise SystemExit(1)
    finally:
        server.shutdown()
        server.server_close()


async def specialist_public(token=None):
    """Execute one official scholarly read through the existing broker.

    Anonymous probe by default. An explicitly authorized disposable CI API
    key may be passed on stdin only. No user OAuth, personal query or account
    actions. Validate returned paper metadata independently of the receipt.
    """
    from agent_platform.mcp_adapter import reviewed_public_catalog_entries
    server=socketserver.ThreadingTCPServer(("127.0.0.1",18443),LocalProxy)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    os.environ.update(
        DRAGONZPYDER_MCP_SDK_AUTO_ENABLED="1",DRAGONZPYDER_MCP_ISOLATED_CHILD="1",
        DRAGONZPYDER_MCP_EXPERIMENTAL_ENABLED="1",
        DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED="1",
        DRAGONZPYDER_MCP_PERSONAL_PUBLIC_CATALOG_ENABLED="1",
        DRAGONZPYDER_MCP_CONSENSUS_PUBLIC_SEARCH_ENABLED="1",
        DRAGONZPYDER_MCP_TRUSTED_HOSTS="mcp.consensus.app",
        DRAGONZPYDER_MCP_PUBLIC_CATALOG_JSON="[]",
        HTTPS_PROXY=PROXY,HTTP_PROXY=PROXY,NO_PROXY="")
    if token:
        if not isinstance(token,str) or not 16<=len(token)<=4096 or any(c.isspace() for c in token):
            raise ValueError("Invalid isolated specialist credential")
        names=frozenset({"search"})
        # Official Consensus documentation supports a Bearer API key for
        # headless clients. Never put this key into public/production grants.
        grant=McpGrant("consensus","https://mcp.consensus.app/mcp",
            frozenset({"mcp.consensus.app"}),{"Authorization":"Bearer "+token},names,"sdk_auto")
        catalog=McpRunCatalog([CatalogGrant(grant,names,"Disposable authenticated scholarly qualification")])
    else:
        catalog=McpRunCatalog(reviewed_public_catalog_entries())
    print("BEGIN specialist exact schema discovery",flush=True)
    try:
        schema=await catalog.describe("consensus","search")
    except Exception:
        # A separate anonymous initialize probe is diagnostic only. It
        # cannot make a failed SDK/broker qualification pass or invoke tools.
        # Fixed origin, same restricted relay, no redirects, no credentials,
        # no body/headers emitted. Distinguish HTTP from SDK negotiation.
        try:
            async with httpx.AsyncClient(proxy=PROXY,timeout=10,
                                         follow_redirects=False,trust_env=False) as http:
                async with http.stream("POST","https://mcp.consensus.app/mcp",
                    headers={"Accept":"application/json, text/event-stream"},
                    json={"jsonrpc":"2.0","id":1,"method":"initialize",
                          "params":{"protocolVersion":"2025-11-25","capabilities":{},
                                    "clientInfo":{"name":"DragonZpyder CI","version":"1"}}}) as response:
                    mime=response.headers.get("content-type","").split(";",1)[0].strip().lower()
                    kind={"application/json":"json","text/event-stream":"sse"}.get(mime,"other")
                    print("SPECIALIST initialize HTTP status:",response.status_code,"content:",kind,flush=True)
                # Public OAuth resource metadata only. Do not follow an issuer
                # or register a client until an operator reviews its identity.
                from agent_platform.mcp_connections import _json_get,_safe_https,_scopes,_resource_metadata_urls,ConnectionDenied
                for metadata_url in _resource_metadata_urls("https://mcp.consensus.app/mcp"):
                    try:
                        metadata=await _json_get(http,metadata_url)
                        if metadata.get("resource")!="https://mcp.consensus.app/mcp":continue
                        issuers=metadata.get("authorization_servers",[])
                        if not isinstance(issuers,list) or not 1<=len(issuers)<=5:continue
                        pinned=[_safe_https(issuer) for issuer in issuers]
                        scopes=_scopes(metadata.get("scopes_supported",[]))
                        print("SPECIALIST protected-resource metadata:",json.dumps({"issuers":pinned,"scopes":scopes}),flush=True)
                        break
                    except (ConnectionDenied,ValueError,TypeError,httpx.HTTPError):
                        continue
                else:
                    print("SPECIALIST protected-resource metadata not verified",flush=True)
        except httpx.HTTPError as exc:
            from agent_platform.mcp_network_boundary import child_failure
            print("SPECIALIST initialize transport:",child_failure(exc),flush=True)
        raise
    print("PASS specialist exact schema discovery",flush=True)
    assert "query" in schema["input_schema"].get("properties",{})
    try:
        await catalog.describe("consensus","create_thread")
        raise AssertionError("Research mutation was admitted")
    except PermissionError:
        pass
    print("BEGIN specialist read invocation",flush=True)
    result=await catalog.invoke("consensus","search",{"query":"Effect of temperature on lithium ion battery capacity"},schema["schema_sha256"])
    assert result["receipt"]["status"]=="completed" and not result["result_truncated"]
    # The official SDK may return structured content or JSON text blocks.
    def find_papers(value,depth=0):
        if depth>5:return []
        if isinstance(value,dict):
            papers=value.get("papers")
            if isinstance(papers,list):return papers
            for key in ("structuredContent","content","text","data","result"):
                if key in value:
                    found=find_papers(value[key],depth+1)
                    if found:return found
        elif isinstance(value,list):
            for entry in value[:20]:
                found=find_papers(entry,depth+1)
                if found:return found
        elif isinstance(value,str) and len(value)<=32000:
            try:return find_papers(json.loads(value),depth+1)
            except (ValueError,TypeError):pass
        return []
    papers=find_papers(result["result"])
    assert papers and all(isinstance(p,dict) for p in papers)
    assert any(isinstance(p.get("title"),str) and p["title"].strip()
               and isinstance(p.get("url"),str) and p["url"].startswith("https://")
               for p in papers)
    print("PASS official Consensus specialist search, exact schema/receipt and independent paper metadata check",flush=True)
    server.shutdown();server.server_close()


async def engineering_public():
    """Official public Microsoft documentation: live schema, read and output oracle."""
    from agent_platform.mcp_adapter import reviewed_public_catalog_entries
    server=socketserver.ThreadingTCPServer(("127.0.0.1",18443),LocalProxy)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        os.environ.update(
            DRAGONZPYDER_MCP_SDK_AUTO_ENABLED="1",DRAGONZPYDER_MCP_ISOLATED_CHILD="1",
            DRAGONZPYDER_MCP_EXPERIMENTAL_ENABLED="1",
            DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED="1",
            DRAGONZPYDER_MCP_PERSONAL_PUBLIC_CATALOG_ENABLED="1",
            DRAGONZPYDER_MCP_MICROSOFT_LEARN_ENABLED="1",
            DRAGONZPYDER_MCP_TRUSTED_HOSTS="learn.microsoft.com",
            DRAGONZPYDER_MCP_PUBLIC_CATALOG_JSON="[]",
            HTTPS_PROXY=PROXY,HTTP_PROXY=PROXY,NO_PROXY="")
        catalog=McpRunCatalog(reviewed_public_catalog_entries())
        provider="microsoftlearn"
        tool="microsoft_docs_search"
        try:
            await catalog.describe(provider,"write_file")
        except PermissionError:
            pass
        else:
            raise AssertionError("Unreviewed engineering mutation was admitted")
        await reviewed_engineering_read(catalog)
    finally:
        server.shutdown();server.server_close()


if __name__ == "__main__":
    if len(sys.argv)>1 and sys.argv[1]=="engineering-public":
        try:
            asyncio.run(asyncio.wait_for(engineering_public(),timeout=75))
        except Exception as exc:
            from agent_platform.mcp_network_boundary import child_failure
            print("BLOCKED Microsoft Learn specialist:",type(exc).__name__,failure_code(exc),flush=True)
            raise SystemExit(1) from None
        raise SystemExit(0)
    if len(sys.argv)>1 and sys.argv[1] in ("specialist-public","specialist-authenticated"):
        try:
            specialist_token=sys.stdin.readline().strip() if sys.argv[1]=="specialist-authenticated" else None
            if sys.argv[1]=="specialist-authenticated" and not specialist_token:
                raise ValueError("Disposable specialist credential required")
            asyncio.run(asyncio.wait_for(specialist_public(specialist_token),timeout=75))
        except Exception as exc:
            from agent_platform.mcp_network_boundary import child_failure
            safe={"Modern MCP HTTP authorization denied":"http_auth_denied","Modern MCP HTTP rate limited":"http_rate_limited",
                  "Unqualified MCP protocol revision":"protocol_revision","Modern MCP HTTP endpoint not found":"http_not_found",
                  "Modern MCP connection or operation unsuccessful":"sdk_transport_or_operation",
                  "Modern MCP HTTP server error":"http_server_error","Modern MCP protocol rejected tool call":"sdk_protocol"}
            print("BLOCKED specialist public search:",type(exc).__name__,safe.get(str(exc),child_failure(exc)),flush=True)
            raise SystemExit(1) from None
        raise SystemExit(0)
    if len(sys.argv)>1 and sys.argv[1]=="workspace-public":
        asyncio.run(asyncio.wait_for(workspace_public(), timeout=150))
        raise SystemExit(0)
    token = sys.stdin.readline().strip()
    if not token:
        raise SystemExit("Missing ephemeral CI credential")
    try:
        asyncio.run(asyncio.wait_for(main(token), timeout=90))
    except Exception as exc:
        # Do not print exception messages, headers, raw bodies or tokens.
        # All values below are authored constants, not provider text. Exact
        # allowlisting prevents unknown or future error messages leaking data.
        reasons = {
            "Modern MCP SDK or egress qualification unavailable": "sdk_or_egress_gate",
            "Modern MCP SDK unavailable": "sdk_import",
            "Unqualified MCP protocol revision": "protocol_revision",
            "Cross-origin MCP request blocked": "origin_policy",
            "Modern MCP connection or operation unsuccessful": "sdk_transport_or_operation",
            "MCP server did not advertise tools": "tools_not_advertised",
            "MCP discovery item limit exceeded": "discovery_item_limit",
            "MCP discovery page limit exceeded": "discovery_page_limit",
            "MCP tool schema exceeds bound": "schema_bound",
            "MCP provider reported tool failure": "provider_tool_failure",
            "MCP content requires unsupported host handler": "unsupported_content",
            "MCP response requires unsupported continuation": "unsupported_continuation",
            "MCP schema changed before invocation": "schema_changed",
            "Modern MCP wire result validation failed": "wire_result_validation",
            "Modern MCP output schema validation failed": "output_schema_validation",
            "Modern MCP structured content missing": "structured_content_missing",
            "Modern MCP protocol rejected tool call": "protocol_rejected_call",
            "Modern MCP tool call timed out": "tool_call_timeout",
            "Modern MCP tool call unsuccessful": "tool_call_unclassified",
        }
        reason = reasons.get(str(exc), failure_code(exc)) if isinstance(exc, McpHostUnavailable) else failure_code(exc)
        print("BLOCKED:", type(exc).__name__, reason, flush=True)
        raise SystemExit(1) from None
