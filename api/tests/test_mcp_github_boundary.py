"""Offline contract tests for the production GitHub namespace route."""
import asyncio
import base64
import json
import socket

import httpx
import pytest

from agent_platform import mcp_github_boundary as b
from agent_platform import mcp_connections as c
from agent_platform import mcp_broker as broker
from agent_platform import mcp_host as host


def grant(names=frozenset({"get_file_contents"}), **kwargs):
    return broker.McpGrant("github",b.GITHUB_URL,frozenset({"api.githubcopilot.com"}),
                           {"Authorization":"Bearer synthetic-test-only"},names,**kwargs)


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
        b._oauth_target(method,url)


@pytest.mark.parametrize("ip",["127.0.0.1","10.0.0.1","169.254.169.254",
                               "::1","fd00::1","::ffff:8.8.8.8"])
def test_reject_any_private_or_mapped_dns_answer(monkeypatch,ip):
    family=socket.AF_INET6 if ":" in ip else socket.AF_INET
    monkeypatch.setattr(socket,"getaddrinfo",lambda *a,**kw:[
        (socket.AF_INET,socket.SOCK_STREAM,6,"",("8.8.8.8",443)),
        (family,socket.SOCK_STREAM,6,"",(ip,443)),
    ])
    with pytest.raises(b.BoundaryDenied):
        b._answers("github.com")


def test_grant_does_not_allow_mutations_or_unreviewed_primitives():
    with pytest.raises(b.BoundaryDenied):
        b._grant_payload(grant(frozenset({"create_issue"})))
    with pytest.raises(b.BoundaryDenied):
        b._grant_payload(grant(sdk_mode="sdk_auto"))
    with pytest.raises(b.BoundaryDenied):
        b._grant_payload(grant(primitive_kind="resource",primitive_id="file://secret"))


def test_production_gate_rejects_missing_boundary_and_other_external_modes(monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    for flag in ("DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED",
                 "DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED",
                 "DRAGONZPYDER_MCP_USER_CONNECTIONS_PRODUCTION_APPROVED"):
        monkeypatch.setenv(flag,"1")
    monkeypatch.delenv("DRAGONZPYDER_MCP_GITHUB_NAMESPACE_ENABLED",raising=False)
    with pytest.raises(c.ConnectionDenied):
        c.require_gate()
    monkeypatch.setenv("DRAGONZPYDER_MCP_GITHUB_NAMESPACE_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_APPROVED_ACTIONS_ENABLED","1")
    with pytest.raises(c.ConnectionDenied):
        c.require_gate()


def test_only_github_provider_in_namespace_mode(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_MCP_GITHUB_NAMESPACE_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_GITHUB_APP_MCP_ENABLED","1")
    monkeypatch.setenv("DZ_GITHUB_APP_CLIENT_ID","test-client")
    monkeypatch.setenv("DZ_GITHUB_APP_CLIENT_SECRET","synthetic-secret")
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON","[]")
    assert set(c.reviewed_providers())=={"github"}
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON",json.dumps([{
        "provider_id":"other","mcp_url":"https://other.example/mcp",
        "issuer":"https://other.example","readonly_tools":["lookup"],"client_id":"x"}]))
    with pytest.raises(c.ConnectionDenied):
        c.reviewed_providers()


def test_http_transport_preserves_only_reviewed_headers_and_never_direct_dials(monkeypatch):
    calls=[]
    async def run(payload):
        calls.append(payload)
        return {"status":200,"headers":[["content-type","application/json"]],
                "body":base64.b64encode(b'{"ok":true}').decode()}
    monkeypatch.setattr(b,"run_operation",run)
    async def exercise():
        async with httpx.AsyncClient(transport=b.GitHubOAuthTransport()) as http:
            response=await http.post("https://github.com/login/oauth/access_token",
                data={"code":"test-only"},headers={"Cookie":"not-allowed","Accept":"application/json"})
            assert response.json()=={"ok":True}
            assert not any(k.lower()=="cookie" for k,v in calls[0]["headers"])
            with pytest.raises(b.BoundaryDenied):
                await http.get("https://example.com/")
            assert len(calls)==1
    asyncio.run(exercise())


def test_broker_and_probe_route_through_boundary_without_fallback(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_MCP_GITHUB_NAMESPACE_ENABLED","1")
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
    monkeypatch.delenv("DRAGONZPYDER_MCP_GITHUB_NAMESPACE_ENABLED",raising=False)
    with pytest.raises(b.BoundaryDenied):
        asyncio.run(b.run_operation({"op":"discover"}))
