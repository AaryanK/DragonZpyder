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
