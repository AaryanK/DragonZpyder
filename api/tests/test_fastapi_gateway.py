"""Contract checks for the migrated DragonZpyder internal API."""
import os
import sys
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from main import app, runtime

TOKEN = "t" * 40
HEADERS = {"Authorization": "Bearer " + TOKEN}
BODY = {"model": "openai/gpt-oss-120b", "messages": [{"role": "user", "content": "hi"}]}


def test_health_and_auth(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_TOKEN", TOKEN)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/v1/models").status_code == 401
        assert client.get("/v1/models", headers=HEADERS).json()["data"][0]["id"] == BODY["model"]
        assert client.get("/internal/v1/models", headers=HEADERS).status_code == 200
        assert client.get("/not-found").status_code == 404


def test_reject_unsafe_payloads(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_TOKEN", TOKEN)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    with TestClient(app) as client:
        h = {**HEADERS, "Content-Type": "application/json"}
        assert client.post("/internal/v1/chat/completions", json={**BODY, "tools": [{"type": "function"}]}, headers=h).status_code == 400
        assert client.post("/v1/chat/completions", json={**BODY, "model": "unknown"}, headers=h).status_code == 403
        assert client.post("/v1/chat/completions", content=b"no", headers=h).status_code == 400
        assert client.post("/v1/chat/completions", json={**BODY, "messages": [{"role": "tool", "content": "x"}]}, headers=h).status_code == 400


def test_no_browser_credentials_and_route_aliases(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_TOKEN", TOKEN)
    with TestClient(app) as client:
        assert client.get("/v1/models", headers={"Cookie": "session=fake"}).status_code == 401
        assert client.get("/v1/models", headers=HEADERS).headers["access-control-allow-origin"] == "null"
        assert client.get("/internal/v1/health", headers=HEADERS).status_code == 200
        assert client.post("/v1/chat/completions", headers=HEADERS).status_code == 415



@pytest.mark.parametrize(('environment','provider_limit'), [('', '0.50'), ('production', '3.00')])
def test_parallel_inference_parent_is_reserved_and_settled_at_real_gateway_route(monkeypatch, environment, provider_limit):
    """No paid provider; exercise authenticated FastAPI request to reservation."""
    import json
    from uuid import uuid4
    import main

    token="p"*44
    monkeypatch.setenv("DRAGONZPYDER_APP_KEYS_JSON",json.dumps({"agent-runtime":token}))
    monkeypatch.setenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED","1")
    monkeypatch.setenv("OPENROUTER_API_KEY","not-real")
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_ALLOWED_MODELS","openai/gpt-oss-120b")
    monkeypatch.delenv("DRAGONZPYDER_AGENT_PAID_TEST_MAX_KEY_LIMIT_USD",raising=False)
    monkeypatch.delenv("DRAGONZPYDER_STAGING_PAID_TEST_CAP_USD",raising=False)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME",environment)
    monkeypatch.delenv("DRAGONZPYDER_SHARED_AGENT_HOURLY_QUOTA", raising=False)
    if environment == "production":
        async def exhausted_hour():
            pytest.fail("Production must not consult the hourly call quota")
        monkeypatch.setattr(runtime, "charge", exhausted_hour)

    class Ledger:
        available=True
        required=True
        async def open(self): pass
        async def close(self): pass
        async def record(self,**kwargs): return True
    monkeypatch.setattr(main,"ledger",Ledger())

    calls=[]
    monkeypatch.setattr(main.parent_budget,"_catalog",None)
    monkeypatch.setattr(main.parent_budget,"_catalog_at",0.0)
    class Store:
        async def reserve(self,**kwargs):
            calls.append(("reserve",kwargs))
            return True
        async def settle(self,**kwargs):
            calls.append(("settle",kwargs))
            return True
    monkeypatch.setattr(main.parent_budget,"store",Store())
    class Upstream:
        status_code=200
        headers={}
        def json(self):
            return {"model":"openai/gpt-oss-120b","id":"fake-generation",
                "choices":[{"index":0,"message":{"role":"assistant",
                             "content":"offline test result"},"finish_reason":"stop"}],
                "usage":{"prompt_tokens":5,"completion_tokens":4,"cost":0.000003}}
    async def fake_post(*args,**kwargs):
        assert kwargs["json"]["provider"]["max_price"]=={
            "prompt":0.52,"completion":0.76}
        assert kwargs["json"]["usage"]=={"include":True}
        assert calls and calls[0][0]=="reserve"
        return Upstream()

    with TestClient(main.app) as client:
        monkeypatch.setattr(main.app.state.http,"post",fake_post)
        # Exercise real cap validation with a synthetic provider response.
        class CapResponse:
            status_code=200
            def json(self):
                return {"data":{"limit":provider_limit,"limit_remaining":"0.40","limit_reset":None}}
        async def fake_get(url, **kwargs):
            if url=="https://openrouter.ai/api/v1/models":
                class Catalog:
                    status_code=200
                    content=b"offline catalog"
                    def json(self):
                        return {"data":[{"id":"openai/gpt-oss-120b","pricing":{
                            "prompt":"0.00000026","completion":"0.00000038"}}]}
                return Catalog()
            assert url=="https://openrouter.ai/api/v1/key"
            return CapResponse()
        monkeypatch.setenv("OPENROUTER_API_KEY","synthetic-key-for-offline-tests-only")
        monkeypatch.setattr(main.app.state.http,"get",fake_get)
        job=str(uuid4())
        headers={"Authorization":"Bearer "+token,
                 "Content-Type":"application/json",
                 "X-DragonZpyder-Parent-Job-Id":job}
        body={"model":"openai/gpt-oss-120b",
              "messages":[{"role":"user","content":"Offline reservation test"}],
              "max_tokens":100, "stream":False}
        resp=client.post("/internal/agent/v1/chat/completions",
                         json=body,headers=headers)
    assert resp.status_code==200,resp.text
    assert [x[0] for x in calls]==["reserve","settle"]
    assert calls[0][1]["job_id"]==job
    assert calls[1][1]["actual_usd"]=="0.0000030000"


def test_service_auth_contract_keeps_browser_app_admin_and_agent_authority_separate(monkeypatch):
    import json
    import main
    from auth import service
    from starlette.requests import Request

    assert main.caller_identity is service.caller_identity
    assert main.admin_authorized is service.admin_authorized
    app_token, admin_token, agent_token, legacy_token = ("p" * 44, "a" * 44, "g" * 44, "l" * 44)
    monkeypatch.setenv("DRAGONZPYDER_APP_KEYS_JSON", json.dumps({"ai-mesh": app_token}))
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN", admin_token)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_SERVICE_TOKEN", agent_token)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_TOKEN", legacy_token)

    def req(path, bearer=None):
        headers = [(b"cookie", b"__Host-dz_identity=browser-session"),
                   (b"x-app-id", b"ai-mesh")]
        if bearer is not None:
            headers.append((b"authorization", ("Bearer " + bearer).encode()))
        return Request({"type": "http", "method": "POST", "scheme": "http",
                        "path": path, "server": ("localhost", 8080), "headers": headers})

    generic = "/internal/provider/chat/completions"
    private = "/internal/agent/v1/chat/completions"
    assert service.caller_identity(req(generic)) is None
    assert not service.admin_authorized(req(generic))
    assert service.caller_identity(req(generic, app_token)) == "ai-mesh"
    assert not service.admin_authorized(req(generic, app_token))
    assert service.caller_identity(req(generic, legacy_token)) == "legacy"
    assert not service.admin_authorized(req(generic, legacy_token))
    assert service.caller_identity(req(private, agent_token)) == "agent-runtime"
    assert service.caller_identity(req(generic, agent_token)) is None
    assert not service.admin_authorized(req(private, agent_token))
    assert service.caller_identity(req(generic, admin_token)) is None
    assert service.admin_authorized(req(generic, admin_token))
    monkeypatch.setenv("DRAGONZPYDER_APP_KEYS_JSON", "invalid-json")
    assert service.caller_identity(req(generic, app_token)) is None


def test_dedicated_agent_gateway_service_principal_is_route_scoped(monkeypatch):
    """Production agent identity must never authorize generic provider routes."""
    from starlette.requests import Request
    import main

    token = "private-agent-service-token-" + "x" * 48
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_SERVICE_TOKEN", token)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED", "1")
    monkeypatch.delenv("DRAGONZPYDER_APP_KEYS_JSON", raising=False)
    monkeypatch.delenv("DRAGONZPYDER_RUNTIME_TOKEN", raising=False)

    def identity(path, bearer):
        scope = {"type": "http", "method": "POST", "scheme": "http",
                 "path": path, "server": ("localhost", 8080),
                 "headers": [(b"authorization", ("Bearer " + bearer).encode())]}
        return main.caller_identity(Request(scope))

    assert identity("/internal/agent/v1/chat/completions", token) == "agent-runtime"
    assert identity("/internal/agent/v1/key-budget", token) == "agent-runtime"
    assert identity("/internal/provider/chat/completions", token) is None
    assert identity("/internal/v1/models", token) is None
    assert identity("/internal/agents/run", token) is None
    assert identity("/internal/agent/v1/chat/completions", token + "invalid") is None

    monkeypatch.setenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED", "0")
    assert identity("/internal/agent/v1/chat/completions", token) is None
    monkeypatch.setenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_SERVICE_TOKEN", "too-short")
    assert identity("/internal/agent/v1/chat/completions", "too-short") is None


def test_complete_api_reference_is_admin_scoped_and_covers_registered_routes(monkeypatch):
    from api_reference import METHODS, gateway_operations, registered_operations
    from fastapi.routing import APIRoute
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN", "a" * 44)
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_TOKEN", TOKEN)
    client = TestClient(app)
    assert client.get("/docs").status_code == 200
    assert client.get("/docs/openapi.json").status_code == 401
    assert client.get("/docs/openapi.json", headers=HEADERS).status_code == 401
    response = client.get("/docs/openapi.json", headers={"Authorization": "Bearer " + "a" * 44})
    assert response.status_code == 200
    schema = response.json()
    paths = schema["paths"]
    expected = {(r.path_format, m.lower()) for r in registered_operations(app)
                for m in r.methods or () if m.lower() in METHODS}
    assert len(expected) >= 95  # the included router inventory cannot silently disappear
    concrete = {(p, m) for p, ops in gateway_operations().items() for m in ops}
    actual = {(p, m) for p, ops in paths.items() for m in ops if m in METHODS}
    assert actual == expected | concrete
    assert schema["x-coverage"]["registered_http_operations"] == len(expected)
    assert schema["x-coverage"]["total_documented_operations"] == len(actual)
    assert paths["/.well-known/jwks.json"]["get"]["x-originally-hidden"]
    assert paths["/v2/personal/chat"]["post"]["security"] == [{"IdentityCookie": []}]
    assert {p["name"] for p in paths["/v2/personal/chat"]["post"]["parameters"] if p.get("required")} >= {"X-DZ-CSRF", "Origin"}
    assert paths["/internal/admin/usage"]["get"]["security"] == [{"AdminBearer": []}]
    assert paths["/v1/chat/completions"]["post"]["security"] == [{"ServiceBearer": []}]
    assert "a" * 44 not in response.text
    assert TOKEN not in response.text
    assert all(r.include_in_schema is False for r in app.routes
               if isinstance(r, APIRoute) and r.path in {"/docs", "/docs/openapi.json"})


def test_private_personal_gateway_rejects_legacy_auth_and_missing_ledger(monkeypatch):
    from main import app as gateway
    monkeypatch.setenv("DRAGONZPYDER_PERSONAL_GATEWAY_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_PERSONAL_BACKEND_TOKEN", "z" * 48)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.delenv("DRAGONZPYDER_USAGE_DATABASE_URL", raising=False)
    monkeypatch.setenv("DRAGONZPYDER_USAGE_REQUIRED", "0")
    data = {"model": "openai/gpt-oss-120b",
            "messages": [{"role": "user", "content": "hello"}]}
    with TestClient(gateway) as client:
        url = "/internal/personal/v1/chat/completions"
        assert client.post(url, json=data).status_code == 401
        assert client.post(url, json=data, headers={
            "Authorization": "Bearer " + "z" * 48,
        }).status_code == 503
        assert client.post("/internal/v1/chat/completions", json=data, headers={
            "Authorization": "Bearer " + "z" * 48,
        }).status_code == 401

def test_legacy_operly_json_completion_contract_on_canonical_gateway(monkeypatch):
    """Preserve the retired Node gateway's external JSON completion contract offline."""
    import main
    import httpx

    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_TOKEN", TOKEN)
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_ALLOWED_MODELS", BODY["model"])
    monkeypatch.setenv("OPENROUTER_API_KEY", "offline-provider-test-key")
    monkeypatch.setenv("DRAGONZPYDER_AGENTS_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_USAGE_REQUIRED", "0")
    monkeypatch.delenv("DRAGONZPYDER_USAGE_DATABASE_URL", raising=False)

    calls = []

    async def charge():
        return True

    async def post(url, *, json, headers):
        calls.append((url, json))
        assert url == main.OPENROUTER_URL
        assert headers["authorization"] == "Bearer offline-provider-test-key"
        assert json["response_format"] == {"type": "json_object"}
        assert json["stream"] is False
        assert json["max_tokens"] == 300
        return httpx.Response(200, json={
            "id": "offline-generation",
            "model": BODY["model"],
            "choices": [{"message": {"content": '{"ok":true}'}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 23, "completion_tokens": 4, "total_tokens": 27},
        })

    monkeypatch.setattr(runtime, "charge", charge)
    with TestClient(app) as client:
        monkeypatch.setattr(app.state.http, "post", post)
        payload = {**BODY, "response_format": {"type": "json_object"}, "max_tokens": 300}
        for route in ("/v1/chat/completions", "/internal/v1/chat/completions"):
            result = client.post(route, headers=HEADERS, json=payload)
            assert result.status_code == 200, result.text
            assert result.json()["choices"][0]["message"]["content"] == '{"ok":true}'
            assert result.json()["usage"]["total_tokens"] == 27
        assert client.post("/internal/v1/chat/completions", headers=HEADERS,
                           json={**payload, "stream": True}).status_code == 400
        assert client.get("/api/auth/sessions", headers=HEADERS).status_code == 404
    assert len(calls) == 2

def test_retired_decision_endpoint_cannot_dispatch_even_with_old_flag(monkeypatch):
    """Keep the compatibility rejection explicit and prohibit provider dispatch."""
    import main

    token = "retired-decision-test-token-" + "x" * 40
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_SERVICE_TOKEN", token)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_DECISION_SHADOW_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENTS_ENABLED", "0")

    async def unexpected_post(*args, **kwargs):
        pytest.fail("Retired decision route must not call a provider")

    with TestClient(main.app) as client:
        monkeypatch.setattr(main.app.state.http, "post", unexpected_post)
        route = "/internal/agent/v1/decisions"
        assert client.post(route, json={}).status_code == 403
        assert client.post(route, headers={"Authorization": "Bearer " + token},
                           json={}).status_code == 410

def test_native_browser_endpoint_contract_is_mounted():
    """Check actual mounted method/path pairs, including schema-hidden MCP routes."""
    # FastAPI >=0.137 retains included routers as a route tree. Use its
    # public resolved-route iterator, including routes omitted from OpenAPI.
    try:
        from fastapi.routing import iter_route_contexts
    except ImportError:
        routes = app.routes
    else:
        routes = iter_route_contexts(app.routes)
    mounted = {(method, route.path) for route in routes
               if getattr(route, "path", None) for method in (getattr(route, "methods", None) or ())}
    groups = {
        "/v2/personal": [
            ("GET", "/session"), ("GET", "/status"), ("GET", "/conversations"),
            ("GET", "/conversations/{conversation_id}/messages"),
            ("GET", "/conversations/{conversation_id}/workflow-results"),
            ("GET", "/archive/conversations"), ("GET", "/archive/conversations/{conversation_id}/messages"),
            ("POST", "/chat"), ("POST", "/chat/stream"), ("GET", "/requests/{request_id}"),
            ("POST", "/requests/{request_id}/cancel"), ("GET", "/computer/allocations"),
            ("GET", "/computer/sessions"), ("POST", "/computer/reclaim"), ("POST", "/computer/command"), ("POST", "/computer/browser-preview"),
            ("GET", "/memory"), ("POST", "/memory"), ("DELETE", "/memory/{memory_id}"),
            ("GET", "/appearance"), ("PATCH", "/appearance"),
            ("GET", "/projects"), ("POST", "/projects"), ("PATCH", "/projects/{project_id}"),
            ("DELETE", "/projects/{project_id}"), ("GET", "/projects/{project_id}/deletion-preview"), ("GET", "/projects/{project_id}/layout"), ("PATCH", "/projects/{project_id}/layout"), ("PUT", "/projects/{project_id}/conversations/{conversation_id}"),
            ("DELETE", "/projects/{project_id}/conversations/{conversation_id}"),
            ("GET", "/goals"), ("GET", "/goals/{goal_id}"), ("POST", "/goals/{goal_id}/cancel"),
            ("GET", "/workflows"), ("GET", "/workflows/{goal_id}"), ("POST", "/workflows/{goal_id}/cancel"),
            ("POST", "/workflows/{goal_id}/resume"), ("GET", "/workflows/{goal_id}/connector-grant"),
            ("POST", "/workflows/{goal_id}/connector-grant"), ("DELETE", "/workflows/{goal_id}/connector-grant"),
            ("GET", "/crons"), ("GET", "/crons/{cron_id}"), ("POST", "/crons/{cron_id}/cancel"),
            ("GET", "/event-subscriptions"), ("GET", "/event-subscriptions/{subscription_id}"),
            ("POST", "/event-subscriptions/{subscription_id}/confirm"),
            ("POST", "/event-subscriptions/{subscription_id}/cancel"),
            ("GET", "/files"), ("POST", "/files"), ("GET", "/files/{file_id}"),
            ("GET", "/files/{file_id}/editor"), ("POST", "/files/{file_id}/revisions"),
            ("POST", "/voice/sessions"), ("POST", "/voice/sessions/{session_id}/turn"),
            ("GET", "/voice/sessions/{session_id}/turn/{event_id}"),
            ("POST", "/voice/sessions/{session_id}/speech/{event_id}/{index}"),
            ("POST", "/voice/sessions/{session_id}/end"),
        ],
        "/internal/mcp": [
            ("GET", "/providers"), ("GET", "/connections"),
            ("POST", "/connections/{provider_id}/start"), ("DELETE", "/connections/{alias}"),
            ("GET", "/actions"), ("POST", "/actions/{action_id}/approve"),
            ("POST", "/actions/{action_id}/cancel"),
        ],
    }
    expected = {(method, prefix + path) for prefix, routes in groups.items() for method, path in routes}
    assert not (expected - mounted), sorted(expected - mounted)
    assert ("POST", "/v2/personal/voice/start") not in mounted
    assert ("POST", "/v2/personal/voice/modular/start") not in mounted

def test_native_status_staging_attestation_does_not_change_production_contract(monkeypatch):
    import asyncio
    from agent_platform.first_party_chat import status
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA", "a" * 40)
    assert asyncio.run(status())["staging_release"] == {"environment": "staging", "commit_sha": "a" * 40}
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    assert "staging_release" not in asyncio.run(status())


def test_production_foreground_large_payload_is_scoped_and_audited(monkeypatch):
    """A research-heavy agent can cross the old 160 KB boundary; other routes cannot."""
    import json
    import main
    from uuid import uuid4
    from agent_platform.gateway_protocol import MAX_AGENT_REQUEST_BYTES, REQUEST_SHAPE_CODE
    token="p"*44
    monkeypatch.setenv("DRAGONZPYDER_APP_KEYS_JSON",json.dumps({"agent-runtime":token}))
    monkeypatch.setenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED","1")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.setenv("OPENROUTER_API_KEY","synthetic-offline-test-key")
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_ALLOWED_MODELS",BODY["model"])
    monkeypatch.delenv("DRAGONZPYDER_AGENT_PAID_TEST_MAX_KEY_LIMIT_USD",raising=False)
    monkeypatch.delenv("DRAGONZPYDER_STAGING_PAID_TEST_CAP_USD",raising=False)
    receipts=[]
    calls=[]
    class Ledger:
        available=True
        required=True
        async def open(self): pass
        async def close(self): pass
        async def record(self,**kwargs):
            receipts.append(kwargs)
            return True
    class Upstream:
        status_code=200
        headers={}
        def json(self):
            return {"model":BODY["model"],"id":"offline-generation",
                    "choices":[{"message":{"role":"assistant","content":"Complete"},"finish_reason":"stop"}],
                    "usage":{"prompt_tokens":50000,"completion_tokens":10,"cost":0.001}}
    async def fake_post(*args,**kwargs):
        calls.append(kwargs)
        return Upstream()
    monkeypatch.setattr(main,"ledger",Ledger())
    with TestClient(main.app) as client:
        monkeypatch.setattr(main.app.state.http,"post",fake_post)
        h={"Authorization":"Bearer "+token}
        url="/internal/agent/v1/chat/completions"
        body={**BODY,"messages":[{"role":"system","content":"x"*170000},{"role":"user","content":"Build report"}],"max_tokens":32768}
        assert client.post(url,json=body,headers=h).status_code==200
        assert len(calls)==1 and calls[0]["json"]["max_tokens"]==32768
        parent={**h,"X-DragonZpyder-Parent-Job-Id":str(uuid4())}
        assert client.post(url,json=body,headers=parent).status_code==413
        small={**BODY,"max_tokens":32768}
        assert client.post(url,json=small,headers=parent).status_code==400
        over=client.post(url,json={**BODY,"messages":[{"role":"user","content":"x"*MAX_AGENT_REQUEST_BYTES}]},headers=h)
        assert over.status_code==413 and over.json()["error"]["code"]==REQUEST_SHAPE_CODE
        monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","staging")
        assert client.post(url,json=body,headers=h).status_code==413
        assert client.post(url,json=small,headers=h).status_code==400
        assert len(calls)==1
    assert any(r.get("failure_code")==REQUEST_SHAPE_CODE for r in receipts)


def test_personal_live_computer_probe_uses_only_owner_scoped_records(monkeypatch):
    import asyncio
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from uuid import UUID
    from agent_platform import first_party_chat, computer
    calls = []
    owner = "test-owner"
    run = UUID("00000000-0000-4000-8000-000000000001")
    async def auth(request, *, changing):
        assert changing is False
        return owner
    class DB:
        async def fetch(self, sql, subject, timeout):
            assert "WHERE owner_id=$1" in sql and subject == owner
            return [{"run_id":run, "owner_id":owner, "client_session_id":str(run),
                     "sandbox_id":"sandbox-one", "runtime_backend":"railway_vm",
                     "state":"active", "warm_until":None}]
    @asynccontextmanager
    async def db():
        yield DB()
    class Transport:
        async def status(self, sandbox_id, *, scope):
            calls.append((sandbox_id,scope.principal_id,scope.client_session_id))
            return {"id":sandbox_id,"state":"active","expires_at":"2026-12-13T12:00:00+00:00","secret":"never expose"}
    monkeypatch.setattr(first_party_chat,"_owner",auth)
    monkeypatch.setattr(first_party_chat,"_conversation_db",db)
    monkeypatch.setattr(computer.ScopedComputerTransport,"from_backend",classmethod(lambda cls, backend: Transport()))
    result=asyncio.run(first_party_chat.computer_sessions(SimpleNamespace()))
    assert calls==[("sandbox-one",owner,str(run))]
    assert result["sessions"][0]["live_verified"] is True
    assert result["sessions"][0]["live_state"]=="active"
    assert "secret" not in result["sessions"][0] and "sandbox_id" not in result["sessions"][0]


def test_personal_reclaim_is_owner_scoped_and_requires_mutation_auth(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from agent_platform import first_party_chat, computer, computer_admission
    async def auth(request, *, changing):
        assert changing is True
        return "test-owner"
    transport=object()
    async def reconcile(db, runner, *, owner_id, reclaim_idle):
        assert db is first_party_chat._conversation_db and runner is transport
        assert owner_id=="test-owner" and reclaim_idle is True
        return {"claimed":1,"confirmed":0}
    monkeypatch.setattr(first_party_chat,"_owner",auth)
    monkeypatch.setattr(computer.ScopedComputerTransport,"from_environment",classmethod(lambda cls:transport))
    monkeypatch.setattr(computer_admission,"reconcile_stale_allocations",reconcile)
    assert asyncio.run(first_party_chat.computer_reclaim(SimpleNamespace()))=={"claimed":1,"confirmed":0}


def test_personal_command_uses_admitted_owner_scope_and_bounded_runner(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from uuid import UUID
    from agent_platform import first_party_chat, computer, computer_run, computer_admission
    calls=[]
    async def auth(request, *, changing):
        assert changing is True
        return "test-owner"
    async def status():
        return {"computer_enabled":True}
    class Admission:
        def __init__(self, db, *, scope, run_id, policy):
            assert scope.principal_id=="test-owner" and scope.client_session_id==str(run_id)
    class Run:
        def __init__(self, transport, grant, *, admission, authorize, direct_process):
            assert grant.max_calls==1 and grant.deadline_seconds==90 and direct_process is False
            self.authorize=authorize
        async def execute(self, tool, args):
            await self.authorize()
            calls.append((tool,args))
            return {"ok":True,"stdout":"fixture","exit_code":0,"sandbox_id":"do-not-disclose"}
        async def close(self):
            calls.append("cleanup")
            return True
    monkeypatch.setattr(first_party_chat,"_owner",auth)
    monkeypatch.setattr(first_party_chat,"status",status)
    monkeypatch.setattr(computer.ScopedComputerTransport,"from_environment",classmethod(lambda cls:SimpleNamespace(personal_files=False)))
    monkeypatch.setattr(computer_admission.ComputerAdmissionPolicy,"from_environment",classmethod(lambda cls:object()))
    monkeypatch.setattr(computer_admission,"ComputerAdmission",Admission)
    monkeypatch.setattr(computer_run,"ComputerRun",Run)
    command=first_party_chat.ComputerCommandInput(command_id=UUID("00000000-0000-4000-8000-000000000001"),command="printf fixture")
    receipt=asyncio.run(first_party_chat.computer_command(command,SimpleNamespace()))
    assert calls==[("terminal.exec",{"command":"printf fixture","cwd":".","timeout_seconds":30}),"cleanup"]
    assert receipt["stdout"]=="fixture" and receipt["cleanup_confirmed"] is True
    assert "sandbox_id" not in receipt


def test_personal_live_computer_status_probes_dispatched_namespace_without_recorded_id(monkeypatch):
    import asyncio
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from uuid import UUID
    from agent_platform import first_party_chat, computer
    owner = "test-owner"
    run = UUID("00000000-0000-4000-8000-000000000004")
    backend = "namespace:" + "a"*32
    expected = computer.namespace_allocation_id(computer.ComputerScope("personal", owner, str(run)), backend)
    async def auth(request, *, changing):
        assert changing is False
        return owner
    class DB:
        async def fetch(self, sql, subject, timeout):
            assert subject == owner and "dispatch_started IS TRUE" in sql
            return [{"run_id":run,"client_session_id":str(run),"sandbox_id":None,
                     "runtime_backend":backend,"state":"reserved","warm_until":None}]
    @asynccontextmanager
    async def db():
        yield DB()
    class Transport:
        async def status(self, sandbox_id, *, scope):
            assert sandbox_id==expected and scope.principal_id==owner
            return {"id":sandbox_id,"state":"running"}
    monkeypatch.setattr(first_party_chat,"_owner",auth)
    monkeypatch.setattr(first_party_chat,"_conversation_db",db)
    monkeypatch.setattr(computer.ScopedComputerTransport,"from_backend",classmethod(lambda cls, backend:Transport()))
    result=asyncio.run(first_party_chat.computer_sessions(SimpleNamespace()))
    assert result["sessions"][0]["live_state"]=="running"
    assert result["sessions"][0]["live_verified"] is True
    assert "sandbox_id" not in result["sessions"][0]


def test_native_visual_input_requires_correlated_foreground_supervisor(monkeypatch):
    import base64
    import json
    from io import BytesIO
    from uuid import uuid4
    from PIL import Image
    import httpx
    import main
    from agent_platform.inference_telemetry import origin_headers

    token="v"*44
    model="test/vision-active"
    monkeypatch.setenv("DRAGONZPYDER_APP_KEYS_JSON",json.dumps({"agent-runtime":token}))
    monkeypatch.setenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED","1")
    monkeypatch.setenv("OPENROUTER_API_KEY","not-real")
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_ALLOWED_MODELS",model)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.delenv("DRAGONZPYDER_AGENT_PAID_TEST_MAX_KEY_LIMIT_USD",raising=False)
    monkeypatch.delenv("DRAGONZPYDER_STAGING_PAID_TEST_CAP_USD",raising=False)
    requests=[]
    charges=[]
    async def record(**event):
        charges.append(event)
        return True
    def upstream(req):
        requests.append(json.loads(req.content))
        return httpx.Response(200,json={"id":"gen-fixture","model":model,
            "choices":[{"message":{"role":"assistant","content":"red"},"finish_reason":"stop"}],
            "usage":{"prompt_tokens":42,"completion_tokens":1,"total_tokens":43,"cost":0.000001}})
    buf=BytesIO()
    Image.new("RGB",(2,2),"red").save(buf,format="PNG")
    parts=[{"type":"text","text":"Describe"},{"type":"image_url","image_url":{"url":"data:image/png;base64,"+base64.b64encode(buf.getvalue()).decode()}}]
    body={"model":model,"messages":[{"role":"user","content":parts}],"max_tokens":100}
    headers={"Authorization":"Bearer "+token}
    origin=origin_headers("fixture-owner",uuid4())
    with TestClient(app) as client:
        monkeypatch.setattr(main.ledger,"pool",object())
        monkeypatch.setattr(main.ledger,"record",record)
        client.app.state.http=httpx.AsyncClient(transport=httpx.MockTransport(upstream))
        path="/internal/agent/v1/chat/completions"
        try:
            for h in [headers,{**headers,**origin,"X-DZ-Agent-Role":"builder"},
                      {**headers,**origin,"X-DZ-Workflow-Phase":"0"},
                      {**headers,**origin,"X-DZ-Interaction-Modality":"voice"},
                      {**headers,**origin,"X-DragonZpyder-Parent-Job-Id":str(uuid4())}]:
                assert client.post(path,json=body,headers=h).status_code==400
            assert not requests
            result=client.post(path,json=body,headers={**headers,**origin})
            assert result.status_code==200,result.text
            assert requests[0]["messages"][0]["content"]==parts
            assert requests[0]["model"]==model
            assert charges[-1]["origin_request_id"]==origin["X-DZ-Origin-Request"]
        finally:
            monkeypatch.setattr(main.ledger,"pool",None)


def test_voice_gateway_accepts_compatible_tail_and_records_malformed_no_replay(monkeypatch,caplog):
    import json
    import httpx
    import main
    import logging
    from uuid import uuid4
    from agent_platform.inference_telemetry import origin_headers

    caplog.set_level(logging.INFO)
    key="v"*44
    model="test/voice-tail"
    monkeypatch.setenv("DRAGONZPYDER_APP_KEYS_JSON",json.dumps({"agent-runtime":key}))
    monkeypatch.setenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED","1")
    monkeypatch.setenv("OPENROUTER_API_KEY","not-real")
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_ALLOWED_MODELS",model)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.delenv("DRAGONZPYDER_AGENT_PAID_TEST_MAX_KEY_LIMIT_USD",raising=False)
    monkeypatch.delenv("DRAGONZPYDER_STAGING_PAID_TEST_CAP_USD",raising=False)
    paid_attempts=[]; charges=[]
    async def record(**event):
        charges.append(event)
        return True
    def upstream(req):
        paid_attempts.append(json.loads(req.content))
        def frame(choice):
            return {"id":"gen-fixture","model":model,"choices":[choice]}
        frames=[frame({"index":0,"delta":{"role":"assistant"},"finish_reason":None}),
                frame({"index":0,"delta":{"content":"Valid answer."},"finish_reason":"stop","native_finish_reason":"stop"})]
        delta={"content":"","role":"assistant"} if len(paid_attempts)==1 else {"content":"PRIVATE MALFORMED TAIL","role":"assistant"}
        frames.append({**frame({"index":0,"delta":delta,"finish_reason":"stop","native_finish_reason":"stop"}),
                       "usage":{"prompt_tokens":6,"completion_tokens":3,"total_tokens":9}})
        # Failure preserves only usage that was observed before rejection.
        if len(paid_attempts)>1:frames.insert(-1,{"choices":[],"usage":{"prompt_tokens":6,"completion_tokens":3,"total_tokens":9}})
        body="".join("data: "+json.dumps(frame)+"\n\n" for frame in frames)+"data: [DONE]\n\n"
        return httpx.Response(200,content=body,headers={"content-type":"text/event-stream"})
    origin=origin_headers("fixture-owner",uuid4())
    headers={"Authorization":"Bearer "+key,"X-DZ-Interaction-Modality":"voice",**origin}
    body={"model":model,"messages":[{"role":"user","content":"Hello"}],"max_tokens":100}
    with TestClient(app) as client:
        monkeypatch.setattr(main.ledger,"pool",object())
        monkeypatch.setattr(main.ledger,"record",record)
        client.app.state.http=httpx.AsyncClient(transport=httpx.MockTransport(upstream))
        path="/internal/agent/v1/chat/completions"
        try:
            good=client.post(path,json=body,headers=headers)
            assert good.status_code==200,good.text
            assert good.json()["choices"][0]["message"]["content"]=="Valid answer."
            assert good.headers["x-dragonzpyder-audit"]=="persisted"
            assert charges[-1]["response"]["usage"]["total_tokens"]==9
            assert "agent_stream_duplicate_finish_normalized" in caplog.text and "duplicate_finishes=1" in caplog.text and "documented_usage_tails=1" in caplog.text
            assert origin["X-DZ-Origin-Request"] in caplog.text
            bad=client.post(path,json=body,headers=headers)
            assert bad.status_code==502,bad.text
            assert bad.json()["error"]["code"]=="agent_stream_post_finish_data"
            assert len(paid_attempts)==2 and all(p["stream"] is True for p in paid_attempts)
            assert charges[-1]["failure_code"]=="agent_stream_post_finish_data"
            assert charges[-1]["origin_request_id"]==origin["X-DZ-Origin-Request"]
            assert charges[-1]["response"]["usage"]["total_tokens"]==9
            assert "tail_shape=" in caplog.text and "PRIVATE MALFORMED TAIL" not in str(charges[-1]["response"])+caplog.text+bad.text
        finally:
            monkeypatch.setattr(main.ledger,"pool",None)


def test_personal_console_cancel_exact_owned_dispatched_scope_and_no_cold_wake_for_unknown(monkeypatch):
    import asyncio
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from uuid import uuid4
    from agent_platform import first_party_chat, computer
    command_id=uuid4()
    calls=[]
    async def auth(request,*,changing):
        assert changing is True
        return "owner-fixture"
    async def status():
        return {"computer_enabled":True,"computer_shell_cancellation_enabled":True}
    class DB:
        row=None
        async def fetchrow(self,query,owner,rid):
            assert "owner_id=$1" in query and owner=="owner-fixture" and rid==command_id
            return self.row
    db=DB()
    @asynccontextmanager
    async def connect(): yield db
    class Transport:
        personal_files=True
        async def cancel_personal_shell(self,*,scope,shell_id):
            calls.append((scope,shell_id))
            assert scope.principal_id=="owner-fixture" and scope.client_session_id==str(command_id)
            assert shell_id==str(command_id)
            return {"state":"cancelled","cancelled":True,"cleanup_confirmed":True,"execution_id":str(uuid4())}
    def from_backend(cls,backend):
        assert backend=="namespace:"+"a"*32
        return Transport()
    monkeypatch.setattr(first_party_chat,"_owner",auth)
    monkeypatch.setattr(first_party_chat,"status",status)
    monkeypatch.setattr(first_party_chat,"_conversation_db",connect)
    monkeypatch.setattr(computer.ScopedComputerTransport,"from_backend",classmethod(from_backend))
    payload=first_party_chat.ComputerCommandCancelInput(command_id=command_id)
    assert asyncio.run(first_party_chat.computer_command_cancel(payload,SimpleNamespace()))["state"]=="not_active"
    assert not calls
    db.row={"runtime_backend":"namespace:"+"a"*32,"client_session_id":str(command_id),"state":"reserved","dispatch_started":False}
    assert asyncio.run(first_party_chat.computer_command_cancel(payload,SimpleNamespace()))["state"]=="not_active"
    assert not calls
    db.row["dispatch_started"]=True
    assert asyncio.run(first_party_chat.computer_command_cancel(payload,SimpleNamespace()))["state"]=="cancelled"
    assert len(calls)==1
