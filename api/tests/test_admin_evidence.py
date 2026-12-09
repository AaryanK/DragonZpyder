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
