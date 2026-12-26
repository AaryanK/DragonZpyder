"""Usage attribution, tracing metadata and admin isolation tests."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
from fastapi.testclient import TestClient

from main import app, caller_identity, ledger
from usage_ledger import UsageLedger, digest, token_usage

LEGACY = "L" * 48
APP_KEY = "Q" * 48
ADMIN = "A" * 48
BODY = {"model": "openai/gpt-oss-120b",
        "messages": [{"role": "user", "content": "What is the Moon?"}]}


def test_token_usage_never_assumes_missing_is_zero():
    assert token_usage({}) == {
        "input_tokens": None, "output_tokens": None, "total_tokens": None,
        "cache_read_tokens": None, "reasoning_tokens": None,
        "provider_cost_usd": None}
    result = token_usage({"usage": {"prompt_tokens": 124, "completion_tokens": 38,
                                   "total_tokens": 162, "cost": 0.00003412,
                                   "prompt_tokens_details": {"cached_tokens": 12},
                                   "completion_tokens_details": {"reasoning_tokens": 2}}})
    assert result["input_tokens"] == 124
    assert result["cache_read_tokens"] == 12
    assert result["reasoning_tokens"] == 2
    assert str(result["provider_cost_usd"]) == "0.0000341200"


def test_opt_in_payload_encryption_and_digest():
    import base64
    import os
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    db = UsageLedger()
    db.encryption_key = b"m" * 32
    payload = {"messages": [{"role": "user", "content": "Confidential"}]}
    request_id = "ab12"
    sealed = db.encrypt(payload, {"content": "Private result"}, request_id)
    assert sealed is not None
    assert b"Confidential" not in sealed
    decoded = json.loads(AESGCM(db.encryption_key).decrypt(
        sealed[:12], sealed[12:], request_id.encode()))
    assert decoded["request"] == payload
    assert digest(payload) != digest({"messages": []})


def test_app_key_isolation_and_model_trace(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_TOKEN", LEGACY)
    monkeypatch.setenv("DRAGONZPYDER_APP_KEYS_JSON", json.dumps({"querypedia": APP_KEY}))
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN", ADMIN)
    monkeypatch.setenv("OPENROUTER_API_KEY", "mock-provider-key")
    events = []

    async def capture(**data):
        events.append(data)
        return True

    monkeypatch.setattr(ledger, "record", capture)

    def upstream(request):
        assert request.headers.get("authorization") == "Bearer mock-provider-key"
        assert request.headers.get("x-dragonzpyder-request-id")
        return httpx.Response(200, json={
            "id": "gen-moon", "model": "openai/gpt-oss-120b",
            "choices": [{"message": {"content": "The Moon is Earth's satellite."}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 22, "completion_tokens": 9, "total_tokens": 31,
                      "cost": 0.000009}}
        )

    with TestClient(app) as client:
        original = client.app.state.http
        client.app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(upstream))
        try:
            h = {"authorization": "Bearer " + APP_KEY}
            result = client.post("/internal/v1/chat/completions", json=BODY, headers=h)
            assert result.status_code == 200, result.text
            assert result.headers["x-dragonzpyder-audit"] == "persisted"
            assert len(result.headers["x-dragonzpyder-trace-id"]) == 32
            assert result.headers["x-dragonzpyder-request-id"] == events[0]["request_id"]
            assert events[0]["app_id"] == "querypedia"
            assert events[0]["generation_id"] == "gen-moon"
            assert events[0]["status"] == "ok"
            assert events[0]["response"]["usage"]["total_tokens"] == 31

            # A client-supplied app header cannot confer another application's identity.
            h2 = {"authorization": "Bearer " + LEGACY, "x-dragonzpyder-app": "querypedia"}
            result2 = client.post("/v1/chat/completions", json=BODY, headers=h2)
            assert result2.status_code == 200
            assert events[1]["app_id"] == "legacy"
            assert client.get("/internal/admin/usage",
                              headers={"authorization": "Bearer " + APP_KEY}).status_code == 401
        finally:
            client.app.state.http = original


def test_admin_scope_is_distinct(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_TOKEN", LEGACY)
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN", ADMIN)

    async def stub_summary(**args):
        return {"totals": {"calls": 10, "provider_cost_usd": None},
                "groups": [], **args}

    monkeypatch.setattr(ledger, "summary", stub_summary)
    with TestClient(app) as client:
        h = {"authorization": "Bearer " + ADMIN}
        assert client.get("/internal/admin/usage", headers=h).json()["totals"]["calls"] == 10
        assert client.get("/internal/admin/usage?days=0", headers=h).status_code == 400
        assert client.get("/internal/admin/usage?days=7&app=querypedia", headers=h).json()["app_id"] == "querypedia"
        assert client.get("/internal/admin/usage",
                          headers={"authorization": "Bearer " + LEGACY}).status_code == 401
        assert client.get("/v1/models", headers=h).status_code == 401
        assert client.get("/internal/admin/usage").status_code == 401


def test_admin_activity_requires_independent_service_token(monkeypatch):
    import main
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_TOKEN", LEGACY)
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN", ADMIN)
    async def activity(request, days):
        return {"days": days, "requests": {"state": "available", "rows": []}}
    monkeypatch.setattr(main, "admin_platform_activity", activity)
    with TestClient(app) as client:
        route = "/internal/admin/activity"
        assert client.get(route).status_code == 401
        assert client.get(route, headers={"authorization": "Bearer " + LEGACY}).status_code == 401
        h = {"authorization": "Bearer " + ADMIN}
        assert client.post(route, headers=h).status_code == 405
        assert client.get(route + "?days=91", headers=h).status_code == 400
        response = client.get(route + "?days=7", headers=h)
        assert response.status_code == 200 and response.json()["days"] == 7
        assert response.headers["cache-control"] == "no-store"


def test_admin_identity_aggregates_without_personal_fields(monkeypatch):
    import asyncio
    from contextlib import asynccontextmanager
    import main
    import identity.http_bridge as identity
    class DB:
        @asynccontextmanager
        async def transaction(self, **kwargs):
            assert kwargs == {"readonly": True}
            yield
        async def fetchrow(self, sql, *args):
            assert "operator_test" in sql
            assert "password_hash" not in sql and "email" not in sql
            if "identity_browser_sessions" in sql:
                assert "revoked_at IS NULL" in sql and "expires_at > now()" in sql
                return {"live_sessions": 3, "session_holders": 2}
            assert args == (7,)
            return {"total_accounts": 10, "active_accounts": 7, "pending_accounts": 2, "disabled_accounts": 1, "native_signups": 4}
        async def fetch(self, sql, *args):
            assert args == (7,)
            assert "identity_origin='native_google'" in sql and "AT TIME ZONE 'UTC'" in sql
            assert "email" not in sql and "password_hash" not in sql
            return [{"day":"2026-12-25","native_signups":2}]
    @asynccontextmanager
    async def database():
        yield DB()
    monkeypatch.setattr(identity, "_identity_db", database)
    result = asyncio.run(main.admin_identity_activity(7))
    assert result["daily_signups"]=={"state":"available","rows":[{"day":"2026-12-25","native_signups":2}]}
    assert result["accounts"]["total_accounts"] == 10
    assert result["sessions"]["session_holders"] == 2
    @asynccontextmanager
    async def unavailable():
        raise RuntimeError("private DB detail")
        yield
    monkeypatch.setattr(identity, "_identity_db", unavailable)
    assert asyncio.run(main.admin_identity_activity(7)) == {"state": "unavailable", "accounts": None, "sessions": None}


def test_runtime_configuration_only_reports_boolean_gates(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN", ADMIN)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_SEARXNG_ORIGIN","private-url")
    monkeypatch.delenv("DRAGONZPYDER_PERSONAL_MEMORY_RECALL_ENABLED",raising=False)
    retired = ("DRAGONZPYDER_PERSONAL_MCP_SCHEDULED_ENABLED", "DRAGONZPYDER_PERSONAL_GOAL_CONTROLLER_ENABLED", "DRAGONZPYDER_NATIVE_VOICE_ENABLED", "DRAGONZPYDER_NATIVE_VOICE_AGENT_ENABLED")
    for name in retired:
        monkeypatch.setenv(name, "1")
    with TestClient(app) as client:
        assert client.get("/internal/admin/config").status_code==401
        result=client.get("/internal/admin/config",headers={"authorization":"Bearer "+ADMIN})
        assert result.status_code==200
        assert result.json()["flags"]["DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED"]=="on"
        assert result.json()["flags"]["DRAGONZPYDER_PERSONAL_MEMORY_RECALL_ENABLED"]=="default_on"
        assert not set(retired).intersection(result.json()["flags"])
        assert "private-url" not in result.text and ADMIN not in result.text


def test_admin_source_gates_only_reports_safe_gate_names(tmp_path,monkeypatch):
    from main import admin_source_gates
    (tmp_path/"main.py").write_text('import os\na=os.getenv("DRAGONZPYDER_TEST_ENABLED")\nb=os.getenv("DRAGONZPYDER_SECRET_KEY_ENABLED")\nc=os.getenv("DRAGONZPYDER_API_TOKEN")\n')
    monkeypatch.setenv("DRAGONZPYDER_TEST_ENABLED","1")
    assert admin_source_gates(tmp_path)==[{"flag":"DRAGONZPYDER_TEST_ENABLED","references":[{"path":"api/main.py","line":2}],"runtime":"on"}]


def test_gateway_context_numeric_projection_without_payload_or_token_guesses():
    from usage_ledger import gateway_context_sizes
    payload={"model":"fixture","messages":[{"role":"system","content":"private instructions"},
        {"role":"user","content":"नेपाल \\n private user"},{"role":"assistant","content":None,
        "tool_calls":[{"id":"private","function":{"name":"x","arguments":"{}"}}]},
        {"role":"tool","content":"private tool result"},{"role":"other","content":"private"}],
        "tools":[{"type":"function","function":{"name":"fixture","parameters":{}}}],
        "max_tokens":1024}
    def size(v):
        return len(json.dumps(v,ensure_ascii=False,separators=(",",":")).encode("utf-8"))
    values=gateway_context_sizes(payload)
    assert values[0]==size(payload)
    assert values[1:6]==tuple(size(m) for m in payload["messages"])
    assert values[6]==size(payload["tools"])
    assert values[0]==sum(values[1:8])
    assert values[8]==1024
    assert all(type(n) is int for n in values)
    assert gateway_context_sizes(None)==(None,)*9
    assert gateway_context_sizes({"messages":[{"role":[],"content":float("nan")}]})==(None,)*9
    assert gateway_context_sizes({"messages":[],"max_tokens":10,"max_completion_tokens":20})[-1] is None


def test_usage_ledger_context_revision_persistence_and_owner_scoped_projection(monkeypatch):
    import asyncio
    import os
    import pytest
    import asyncpg
    from contextlib import asynccontextmanager
    from uuid import uuid4
    from usage_ledger import SCHEMA, gateway_context_sizes
    from admin_evidence import GATEWAY_CONTEXT_SIZES
    dsn=os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("Requires disposable CI PostgreSQL")
    async def run():
        db=await asyncpg.connect(dsn)
        try:
            # Temporary tables shadow the existing public schema for this connection.
            await db.execute(SCHEMA.replace("CREATE TABLE IF NOT EXISTS","CREATE TEMP TABLE IF NOT EXISTS"))
            class Pool:
                @asynccontextmanager
                async def acquire(self):
                    yield db
            ledger=UsageLedger()
            ledger.pool=Pool()
            origin,call,deploy=uuid4(),uuid4(),uuid4()
            monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA","a"*40)
            monkeypatch.setenv("RAILWAY_DEPLOYMENT_ID",str(deploy))
            payload={"model":"fixture","messages":[{"role":"user","content":"private text"}],"max_tokens":128}
            common=dict(app_id="agent",trace_id="b"*32,requested_model="fixture",served_model="fixture",
                        generation_id=None,status="ok",duration_ms=10,response={"usage":{"prompt_tokens":5,"completion_tokens":2}},
                        request_payload=payload,origin_request_id=str(origin),agent_role="supervisor")
            assert await ledger.record(request_id=str(call),origin_key="c"*64,**common)
            assert await ledger.record(request_id=str(uuid4()),origin_key="d"*64,**common)
            rows=await db.fetch(GATEWAY_CONTEXT_SIZES,"c"*64,origin)
            assert len(rows)==1 and rows[0]["model_call_id"]==call
            row=rows[0]
            assert row["normalized_request_bytes"]==gateway_context_sizes(payload)[0]
            assert row["provider_input_tokens"]==5 and row["reserved_output_tokens"]==128
            assert row["deployed_sha"]=="a"*40 and row["deployment_id"]==deploy
            assert row["measurement"]=="gateway_normalized_json"
            assert "private" not in str(row)
            assert not await db.fetch(GATEWAY_CONTEXT_SIZES,"c"*64,uuid4())
            assert await db.fetchval("SELECT encrypted_payload IS NULL FROM model_usage_events WHERE request_id=$1",call)
        finally:
            await db.close()
    asyncio.run(run())


def test_native_visual_inference_has_no_encrypted_raw_payload_capture():
    db=UsageLedger()
    db.encryption_key=b"m"*32
    body={"messages":[{"role":"user","content":[{"type":"text","text":"private prompt"},
        {"type":"image_url","image_url":{"url":"data:image/png;base64,private bytes"}}]}]}
    assert db.encrypt(body,{"content":"private result"},"image-request") is None
    assert digest(body)
