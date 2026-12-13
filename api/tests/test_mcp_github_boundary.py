"""Offline contract tests for the production GitHub namespace route."""
import asyncio
import base64
import json
import socket

import httpx
import pytest

from agent_platform import mcp_network_boundary as b
from agent_platform import mcp_connections as c
from agent_platform import mcp_broker as broker
from agent_platform import mcp_host as host


def provider():
    return c.ReviewedProvider.parse({"provider_id":"github","mcp_url":b.GITHUB_URL,
        "issuer":"https://github.com/login/oauth","readonly_tools":["get_file_contents"],"client_id":"test"})


def grant(names=frozenset({"get_file_contents"}), **kwargs):
    return broker.McpGrant("github",b.GITHUB_URL,frozenset({"api.githubcopilot.com"}),
                           {"Authorization":"Bearer synthetic-test-only"},names,isolated=True,**kwargs)


@pytest.mark.parametrize("method,url",[
    ("GET","https://github.com/unknown"),
    ("GET","https://github.com.evil.example/.well-known/oauth-authorization-server/login/oauth"),
    ("GET","http://github.com/.well-known/oauth-authorization-server/login/oauth"),
    ("GET","https://github.com:444/.well-known/oauth-authorization-server/login/oauth"),
    ("GET","https://name@github.com/.well-known/oauth-authorization-server/login/oauth"),
    ("POST","https://github.com/login/oauth/access_token?extra=yes"),
    ("POST","https://api.github.com/applications/test/token"),
    ("DELETE","https://api.github.com/applications/test/grant"),
])
def test_reject_unreviewed_oauth_paths(method,url):
    with pytest.raises(b.BoundaryDenied):
        b._oauth_target(method,url,b.oauth_policy(provider()))


@pytest.mark.parametrize("ip",["127.0.0.1","10.0.0.1","169.254.169.254",
                               "::1","fd00::1","::ffff:8.8.8.8"])
def test_reject_any_private_or_mapped_dns_answer(monkeypatch,ip):
    family=socket.AF_INET6 if ":" in ip else socket.AF_INET
    monkeypatch.setattr(socket,"getaddrinfo",lambda *a,**kw:[
        (socket.AF_INET,socket.SOCK_STREAM,6,"",("8.8.8.8",443)),
        (family,socket.SOCK_STREAM,6,"",(ip,443)),
    ])
    with pytest.raises(b.BoundaryDenied):
        b._answers("github.com",{"github.com"})


def test_grant_preserves_exact_reviewed_tool_and_sdk():
    assert b._grant_payload(grant(frozenset({"create_issue"}),sdk_mode="sdk_auto"))["capabilities"]==["create_issue"]
    assert b._grant_payload(grant(sdk_mode="sdk_auto"))["sdk_mode"]=="sdk_auto"
    with pytest.raises((ValueError,PermissionError,b.BoundaryDenied)):
        b._grant_payload(grant(primitive_kind="resource",primitive_id="file://secret"))


def test_production_gate_rejects_missing_boundary(monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    for flag in ("DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED",
                 "DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED",
                 "DRAGONZPYDER_MCP_USER_CONNECTIONS_PRODUCTION_APPROVED"):
        monkeypatch.setenv(flag,"1")
    monkeypatch.delenv("DRAGONZPYDER_MCP_NAMESPACE_ENABLED",raising=False)
    with pytest.raises(c.ConnectionDenied):
        c.require_gate()
    monkeypatch.setenv("DRAGONZPYDER_MCP_NAMESPACE_ENABLED","1")
    c.require_gate()


def test_multiple_reviewed_providers_in_namespace_mode(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_MCP_NAMESPACE_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_GITHUB_APP_MCP_ENABLED","1")
    monkeypatch.setenv("DZ_GITHUB_APP_CLIENT_ID","test-client")
    monkeypatch.setenv("DZ_GITHUB_APP_CLIENT_SECRET","synthetic-secret")
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON","[]")
    assert set(c.reviewed_providers())=={"github"}
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON",json.dumps([{
        "provider_id":"other","mcp_url":"https://other.example/mcp",
        "issuer":"https://other.example","readonly_tools":["lookup"],"client_id":"x"}]))
    assert set(c.reviewed_providers())=={"github","other"}


def test_http_transport_preserves_only_reviewed_headers_and_never_direct_dials(monkeypatch):
    calls=[]
    async def run(payload):
        calls.append(payload)
        return {"status":200,"headers":[["content-type","application/json"]],
                "body":base64.b64encode(b'{"ok":true}').decode()}
    monkeypatch.setattr(b,"run_operation",run)
    async def exercise():
        async with httpx.AsyncClient(transport=b.ReviewedOAuthTransport(provider())) as http:
            response=await http.post("https://github.com/login/oauth/access_token",
                data={"code":"test-only"},headers={"Cookie":"not-allowed","Accept":"application/json"})
            assert response.json()=={"ok":True}
            assert not any(k.lower()=="cookie" for k,v in calls[0]["headers"])
            with pytest.raises(b.BoundaryDenied):
                await http.get("https://example.com/")
            assert len(calls)==1
    asyncio.run(exercise())


def test_broker_and_probe_route_through_boundary_without_fallback(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_MCP_NAMESPACE_ENABLED","1")
    calls=[]
    async def run(payload):
        calls.append(payload["op"])
        if payload["op"]=="discover":
            return [{"name":"get_file_contents","schema":{"type":"object"},"description":"Read"}]
        if payload["op"]=="invoke":
            return {"value":42}
        if payload["op"]=="probe":
            return {"backend":"legacy_adapter"}
        raise AssertionError("Unexpected operation")
    monkeypatch.setattr(b,"run_operation",run)
    async def exercise():
        g=grant()
        tools=await broker.discover_granted_mcp_tools([g])
        assert tools[0].name=="github_get_file_contents"
        result=await broker.invoke_granted_mcp_tool(tools=tools,provider_id="github",
            capability_id="get_file_contents",approved_ids=g.capability_ids,arguments={},
            expected_schema_sha256=broker.schema_digest(tools[0].args_schema))
        assert result.result=={"value":42}
        assert await host.probe_grant(g)=={"backend":"legacy_adapter"}
        assert calls==["discover","invoke","probe"]
    asyncio.run(exercise())


def test_disabled_runner_fails_closed(monkeypatch):
    monkeypatch.delenv("DRAGONZPYDER_MCP_NAMESPACE_ENABLED",raising=False)
    with pytest.raises(b.BoundaryDenied):
        asyncio.run(b.run_operation({"op":"discover"}))


def test_github_app_write_policy_does_not_invent_oauth_scopes(monkeypatch):
    from agent_platform.mcp_actions import policy_identity
    monkeypatch.setenv("DRAGONZPYDER_MCP_NAMESPACE_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_SDK_AUTO_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_GITHUB_APP_MCP_ENABLED","1")
    monkeypatch.setenv("DZ_GITHUB_APP_CLIENT_ID","test-client")
    monkeypatch.setenv("DZ_GITHUB_APP_CLIENT_SECRET","synthetic-secret")
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON","[]")
    p=c.reviewed_providers()["github"]
    assert p.sdk_mode=="sdk_auto"
    assert p.requested_scopes==()
    assert policy_identity(p,"push_files")["required_app_permissions"]==["contents:write"]
    assert policy_identity(p,"push_files")["required_scopes"]==[]
    with pytest.raises(c.ConnectionDenied):
        policy_identity(p,"delete_repository")


def test_anonymous_reviewed_grant_and_signed_operly_grant():
    g=broker.McpGrant("learn","https://learn.microsoft.com/api/mcp",
        frozenset({"learn.microsoft.com"}),{},frozenset({"microsoft_docs_search"}),isolated=True)
    assert b._grant_payload(g)["headers"]=={}
    g=broker.McpGrant("operly","https://operly.dragonzpyder.xyz/mcp",
        frozenset({"operly.dragonzpyder.xyz"}),
        {"Authorization":"Bearer synthetic","X-Operly-Agent-Service":"synthetic"},
        frozenset({"lookup"}),isolated=True)
    assert "X-Operly-Agent-Service" in b._grant_payload(g)["headers"]


@pytest.mark.parametrize("stderr,expected",[
    (b"bwrap: Creating new namespace failed: Operation not permitted", "namespace_creation"),
    (b"bwrap: Can't find source path /redacted", "launcher_path_or_mount"),
    (b"bwrap: unrecognized option", "launcher_version"),
    (b"ModuleNotFoundError: private details", "child_import"),
    (b"unrecognized provider content", "unclassified_child_exit"),
])
def test_launcher_error_classification_never_returns_raw_output(stderr,expected):
    assert b.launcher_failure(stderr)==expected


def test_remote_execution_uses_signed_host_and_never_falls_back(monkeypatch):
    from agent_platform.computer import ScopedComputerTransport
    monkeypatch.setenv("DRAGONZPYDER_MCP_NAMESPACE_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_REMOTE_RUNNER_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NAMESPACE_HOST_ID","a"*32)
    class Host:
        async def mcp_operation(self, op):
            assert op=={"op":"check"}
            return {"ok":True,"value":{"ready":True}}
    monkeypatch.setattr(ScopedComputerTransport,"from_backend",lambda backend:Host())
    def fail_local(*args,**kwargs):
        raise AssertionError("No local fallback")
    monkeypatch.setattr(b,"_namespace_args",fail_local)
    assert asyncio.run(b.run_operation({"op":"check"}))=={"ready":True}
    class FailedHost:
        async def mcp_operation(self, op):
            raise RuntimeError("synthetic remote failure")
    monkeypatch.setattr(ScopedComputerTransport,"from_backend",lambda backend:FailedHost())
    with pytest.raises(b.BoundaryDenied):
        asyncio.run(b.run_operation({"op":"check"}))


@pytest.mark.parametrize("method", ["client_secret_post", "client_secret_basic"])
def test_real_authlib_through_reviewed_transport_all_token_phases(monkeypatch, method):
    """Regression: exercise the production transport, not a native mock transport."""
    from authlib.integrations.httpx_client import AsyncOAuth2Client
    from urllib.parse import parse_qs
    from secrets import token_urlsafe
    credential = token_urlsafe(32)

    monkeypatch.setenv("DRAGONZPYDER_MCP_NAMESPACE_ENABLED", "1")
    calls = []
    async def run(op):
        calls.append(op)
        body = base64.b64encode(json.dumps({
            "access_token": "synthetic-access-token",
            "refresh_token": "synthetic-refresh-token",
            "token_type": "Bearer", "expires_in": 3600,
        }).encode()).decode()
        return {"status": 200, "headers": [["content-type", "application/json"]], "body": body}
    monkeypatch.setattr(b, "run_operation", run)

    async def exercise():
        async with AsyncOAuth2Client(
            client_id="test-client", client_secret=credential,
            token_endpoint_auth_method=method,
            redirect_uri="https://example.com/callback", trust_env=False,
            follow_redirects=False,
            **c._oauth_transport_kwargs(provider(), AsyncOAuth2Client),
        ) as oauth:
            url = "https://github.com/login/oauth/access_token"
            result = await oauth.fetch_token(url, code="synthetic-code",
                code_verifier="abcdefghijklmnopqrstuvwxyz1234567890abcde", resource=b.GITHUB_URL)
            assert result["access_token"] == "synthetic-access-token"
            refreshed = await oauth.refresh_token(url, refresh_token="synthetic-refresh-token",
                resource=b.GITHUB_URL)
            assert refreshed["access_token"] == "synthetic-access-token"
            await oauth.revoke_token("https://github.com/login/oauth/revoke",
                token="synthetic-refresh-token", token_type_hint="refresh_token")
    asyncio.run(exercise())
    assert len(calls) == 3
    for index, op in enumerate(calls):
        assert op["op"] == "oauth" and op["method"] == "POST"
        assert op["policy"]["issuer"] == "https://github.com/login/oauth"
        assert op["url"].startswith("https://github.com/login/oauth/")
        fields = parse_qs(base64.b64decode(op["body"]).decode())
        headers = dict(op["headers"])
        if method == "client_secret_post" and index < 2:
            assert fields["client_secret"] == [credential]
        else:
            # Authlib uses a separate revocation auth default (Basic).
            assert headers.get("authorization", "").startswith("Basic ")
            assert "client_secret" not in fields
    assert parse_qs(base64.b64decode(calls[0]["body"]).decode())["code"] == ["synthetic-code"]
    assert parse_qs(base64.b64decode(calls[1]["body"]).decode())["refresh_token"] == ["synthetic-refresh-token"]


def test_catalog_reaches_private_python_runner_dispatch(monkeypatch):
    """Exercise the actual runner entry, not just the Node route encoder."""
    import io
    from types import SimpleNamespace
    operation={"op":"catalog","grant":b._grant_payload(grant())}
    for name in ("getuid","geteuid","getgid","getegid"):
        monkeypatch.setattr(b.os,name,lambda:10002)
    monkeypatch.setattr(b.os,"getgroups",lambda:[10002])
    monkeypatch.delenv("DRAGONZPYDER_MCP_REMOTE_RUNNER_ENABLED",raising=False)
    output=io.BytesIO()
    monkeypatch.setattr(b.sys,"stdin",SimpleNamespace(buffer=io.BytesIO(json.dumps(operation).encode())))
    monkeypatch.setattr(b.sys,"stdout",SimpleNamespace(buffer=output))
    async def run(op):
        assert op==operation
        return [{"name":"new_tool","description":"New provider tool"}]
    monkeypatch.setattr(b,"run_operation",run)
    asyncio.run(b._runner_entry())
    assert json.loads(output.getvalue())=={"ok":True,"value":[{"name":"new_tool","description":"New provider tool"}]}



def test_child_failure_categories_are_sanitized():
    from agent_platform.mcp_host import McpHostUnavailable
    for message, category in b._CHILD_FAILURES.items():
        assert b.child_failure(McpHostUnavailable(message)) == category
        assert b.launcher_failure(b"DZ_MCP_CHILD_CATEGORY=" + category.encode() + b"\nDZ_MCP_CHILD_DENIED\n") == category
    assert b.child_failure(McpHostUnavailable("secret provider content")) == "child_rejected"
    assert b.launcher_failure(b"DZ_MCP_CHILD_CATEGORY=secret\nDZ_MCP_CHILD_DENIED\n") == "child_rejected"


def test_installation_metadata_routes_are_exact_read_only():
    policy=b.oauth_policy(provider())
    root="https://api.github.com/user/installations"
    for url in (root+"?per_page=5&page=1",root+"/42/repositories?per_page=5&page=2"):
        b._oauth_target("GET",url,policy)
        with pytest.raises(b.BoundaryDenied):
            b._oauth_target("POST",url,policy)
    for url in (root+"?per_page=100&page=1",root+"?per_page=5&page=0",
                root+"?per_page=5&page=1&extra=1",root+"/42/access_tokens?per_page=5&page=1",
                "https://api.github.com.evil.example/user/installations?per_page=5&page=1",
                root+"?per_page=5&page=1#fragment"):
        with pytest.raises(b.BoundaryDenied):
            b._oauth_target("GET",url,policy)
    with pytest.raises(b.BoundaryDenied):
        b._oauth_target("GET",root+"?per_page=5&page=1",{**policy,"provider_id":"other"})


def test_provider_access_projects_only_permission_metadata(monkeypatch):
    from unittest.mock import AsyncMock
    from types import SimpleNamespace
    alias="c"+"a"*30
    monkeypatch.setenv("DRAGONZPYDER_MCP_NAMESPACE_ENABLED","1")
    monkeypatch.setattr(c,"reviewed_providers",lambda:{"github":provider()})
    calls=[]
    async def get(url,headers):
        calls.append(url)
        assert headers["Authorization"]=="Bearer synthetic-test-only"
        if "/repositories?" not in url:
            return httpx.Response(200,json={"total_count":1,"installations":[{
                "id":42,"account":{"login":"example"},"repository_selection":"selected",
                "permissions":{"contents":"write","metadata":"read"},"secret":"never return"}]})
        return httpx.Response(200,json={"total_count":6,"repositories":[{
            "full_name":"example/allowed","private":True,"permissions":{"push":True,"admin":False},
            "temp_clone_token":"never return"}]})
    obj=SimpleNamespace(grant_catalog=AsyncMock(return_value=grant()),
        list_connections=AsyncMock(return_value=[{"connection_id":alias,"status":"active",
            "provider_id":"github","scopes":[],"automatic_chat":True,"automatic_actions":True}]),
        http=object(),_http=lambda p:SimpleNamespace(get=get))
    async def run():
        # Invoke the actual manager method using a synthetic authorized account.
        cls=next(v for v in vars(c).values() if isinstance(v,type) and
                 "inspect_provider_access" in v.__dict__)
        args={"owner":"owner-one","alias":alias,"authorized":True,"automatic_chat":True}
        first=await cls.inspect_provider_access(obj,**args)
        assert first["installations"][0]["repository_selection"]=="selected"
        assert first["installations"][0]["installation_permissions"]=={"contents":"write","metadata":"read"}
        assert "never return" not in json.dumps(first)
        assert first["next_page"] is None
        second=await cls.inspect_provider_access(obj,**args,installation_id=42)
        assert second["repositories"][0]["repository"]=="example/allowed"
        assert second["repositories"][0]["user_permissions"]=={"push":True,"admin":False}
        assert second["next_page"]==2
        assert "never return" not in json.dumps(second)
        assert obj.grant_catalog.call_args.kwargs["owner"]=="owner-one"
        assert len(calls)==2
    asyncio.run(run())


@pytest.mark.parametrize("first,repository,expected", [
    ({"status":"live","resource_access":"installation_inventory","installations":[],"total_count":0,"next_page":None}, None, "installation_required"),
    ({"status":"resource_discovery_denied_or_unavailable"}, None, "unknown"),
    ({"status":"live","resource_access":"installation_inventory","installations":[],"total_count":None,"next_page":None}, None, "unknown"),
    ({"status":"live","resource_access":"installation_inventory","installations":[{"installation_id":42}],"total_count":1,"next_page":None},
     {"status":"live","repositories":[{"repository":"example/repo"}],"total_count":1,"next_page":None}, "ready"),
    ({"status":"live","resource_access":"installation_inventory","installations":[{"installation_id":42}],"total_count":1,"next_page":None},
     {"status":"live","repositories":[],"total_count":0,"next_page":None}, "repository_access_required"),
    ({"status":"live","resource_access":"installation_inventory","installations":[{"installation_id":42}],"total_count":6,"next_page":2},
     {"status":"live","repositories":[],"total_count":0,"next_page":None}, "unknown"),
    ({"status":"live","resource_access":"installation_inventory","installations":[{"installation_id":42}],"total_count":1,"next_page":None},
     {"status":"resource_discovery_unavailable"}, "unknown"),
])
def test_github_setup_readiness(first, repository, expected):
    from unittest.mock import AsyncMock
    from types import SimpleNamespace
    from agent_platform.mcp_connection_http import _github_setup_status
    alias = "c" + "a"*30
    manager = SimpleNamespace(
        list_connections=AsyncMock(return_value=[{"connection_id":alias,"provider_id":"github","status":"active"}]),
        inspect_provider_access=AsyncMock(side_effect=[first] if repository is None else [first,repository]))
    result = asyncio.run(_github_setup_status(manager, "owner-one", alias))
    assert result["status"] == expected
    assert result["connection_id"] == alias
    assert all(call.kwargs["owner"] == "owner-one" and call.kwargs["alias"] == alias
               for call in manager.inspect_provider_access.call_args_list)


def test_github_setup_rejects_foreign_or_revoked_account():
    from unittest.mock import AsyncMock
    from types import SimpleNamespace
    from agent_platform.mcp_connection_http import _github_setup_status
    alias = "c" + "a"*30
    manager = SimpleNamespace(
        list_connections=AsyncMock(return_value=[{"connection_id":alias,"provider_id":"github","status":"revoked"}]),
        inspect_provider_access=AsyncMock())
    with pytest.raises(c.ConnectionDenied):
        asyncio.run(_github_setup_status(manager, "owner-one", alias))
    manager.inspect_provider_access.assert_not_awaited()


def test_wire_diagnostics_classify_nested_errors_without_remote_text():
    import httpx
    request = httpx.Request("POST", "https://example.com")
    for status, category in ((403, "http_auth_denied"), (404, "http_not_found"),
                             (429, "http_rate_limited"), (502, "http_server_error")):
        failure = httpx.HTTPStatusError("untrusted secret", request=request,
                                        response=httpx.Response(status, request=request))
        grouped = ExceptionGroup("untrusted group", [ExceptionGroup("nested", [failure])])
        assert b.child_failure(grouped) == category
        assert b.launcher_failure(b"DZ_MCP_CHILD_CATEGORY=" + category.encode() + b"\n") == category
    assert b.child_failure(httpx.ConnectError("untrusted secret", request=request)) == "transport_connect"
    assert b.child_failure(RuntimeError("untrusted secret")) == "child_rejected"
    assert b.child_failure(RuntimeError("No approved MCP tools were available")) == "tool_unavailable"
