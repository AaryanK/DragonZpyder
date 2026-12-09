"""Tests for bounded, read-only evidence views."""
import asyncio
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from admin_evidence import _read, _safe, REQUEST, WORKFLOWS


def test_serialization_and_truncation():
    ident = uuid4()
    now = datetime.now(timezone.utc)
    report = _safe([{"id": ident, "when": now, "missing": None}, {"id": uuid4()}], 1)
    assert report == {"state": "available", "rows": [
        {"id": str(ident), "when": now.isoformat(), "missing": None}], "truncated": True}


def test_missing_source_is_not_zero():
    @asynccontextmanager
    async def broken():
        raise RuntimeError("private connection details")
        yield
    result = asyncio.run(_read(broken, REQUEST, uuid4()))
    assert result == {"state": "unavailable", "rows": [], "truncated": False}


def test_reads_are_read_only_and_parameterized():
    ident = uuid4()
    class Connection:
        @asynccontextmanager
        async def transaction(self, *, readonly):
            assert readonly is True
            yield
        async def fetch(self, sql, *args):
            assert sql == REQUEST
            assert args == (ident,)
            return []
    @asynccontextmanager
    async def connect():
        yield Connection()
    assert asyncio.run(_read(connect, REQUEST, ident)) == {
        "state": "available", "rows": [], "truncated": False}


def test_sensitive_payloads_not_selected():
    assert "response," not in REQUEST
    assert "owner_id," not in REQUEST
    assert "failure_report IS NOT NULL" in WORKFLOWS
    assert "r.owner_id=w.owner_id" in WORKFLOWS


def test_tool_projection_is_bounded_and_excludes_raw_event_payload():
    from admin_evidence import TOOL_EVENTS, TOOL_SUMMARY, TOOL_COVERAGE
    assert "WHERE r.request_id=$1" in TOOL_EVENTS
    assert "LIMIT 513" in TOOL_EVENTS
    assert "LIMIT 1000" in TOOL_SUMMARY and "LIMIT 1000" in TOOL_COVERAGE
    assert "owner_id, request_id, call_id, tool" in TOOL_SUMMARY
    assert "returned AND NOT failed" in TOOL_SUMMARY
    assert "outcome_unconfirmed" in TOOL_SUMMARY
    assert "SELECT e.event" not in TOOL_EVENTS
    assert "at_snapshot_limit" in TOOL_COVERAGE


def test_admin_evidence_requires_admin_token_and_valid_filters(monkeypatch):
    from fastapi.testclient import TestClient
    import main
    import admin_evidence
    admin, runtime = "A"*48, "R"*48
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN", admin)
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_TOKEN", runtime)
    async def fake(ledger, view, request_id):
        return {"view": view, "request_id": str(request_id)}
    monkeypatch.setattr(admin_evidence, "evidence", fake)
    route = "/internal/admin/evidence"
    with TestClient(main.app) as client:
        assert client.get(route).status_code == 401
        assert client.get(route, headers={"authorization": "Bearer "+runtime}).status_code == 401
        headers = {"authorization": "Bearer "+admin}
        assert client.post(route, headers=headers).status_code == 405
        assert client.get(route+"?view=invalid", headers=headers).status_code == 400
        assert client.get(route+"?view=request&request_id=invalid", headers=headers).status_code == 400
        response = client.get(route+"?view=tools", headers=headers)
        assert response.status_code == 200
        assert response.json()["view"] == "tools"
        assert response.headers["cache-control"] == "no-store"


def test_real_postgres_tool_projection():
    import json
    import os
    import asyncpg
    import pytest
    from admin_evidence import TOOL_EVENTS, TOOL_SUMMARY, TOOL_COVERAGE
    dsn = os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("Requires disposable CI PostgreSQL")
    async def scenario():
        db = await asyncpg.connect(dsn)
        request_id = uuid4()
        try:
            # Temporary table shadows public table on this isolated connection;
            # no mutation of any existing persistent schema or records.
            await db.execute("""CREATE TEMP TABLE dz_first_party_chat_requests
                (owner_id text, request_id uuid, created_at timestamptz DEFAULT now(),
                 progress_events jsonb)""")
            events = [
                {"type":"tool_status","sequence":1,"id":"a","name":"search","status":"dispatched"},
                {"type":"tool_status","sequence":2,"id":"a","name":"search","status":"returned","elapsed_ms":50,"private":"do not expose"},
                {"type":"tool_status","sequence":3,"id":"b","name":"search","status":"failed","elapsed_ms":100},
                {"type":"tool_status","sequence":4,"id":"c","name":"search","status":"dispatched"},
                {"type":"plan_status","sequence":5,"items":[{"title":"private"}]},
            ]
            await db.execute("INSERT INTO dz_first_party_chat_requests(owner_id,request_id,progress_events) VALUES ($1,$2,$3::jsonb)",
                             "test",request_id,json.dumps(events))
            observed=await db.fetch(TOOL_EVENTS,request_id)
            assert len(observed)==4
            assert "private" not in str(observed)
            summary=await db.fetchrow(TOOL_SUMMARY)
            assert summary["observed_calls"]==3 and summary["dispatch_observed"]==2
            assert summary["returned"]==1 and summary["reported_failed"]==1
            assert summary["outcome_unconfirmed"]==1 and summary["timed_calls"]==2
            coverage=await db.fetchrow(TOOL_COVERAGE)
            assert coverage["sampled_requests"]==1 and coverage["with_tool_events"]==1
            await db.execute("INSERT INTO dz_first_party_chat_requests(owner_id,request_id,progress_events) VALUES ($1,$2,'[]')",
                             "other",request_id)
            assert not await db.fetch(TOOL_EVENTS,request_id)
        finally:
            await db.close()
    asyncio.run(scenario())
