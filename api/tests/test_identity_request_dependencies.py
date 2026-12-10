"""Request authentication contract: no real provider, DB, or paid inference."""
import asyncio
import sys
from contextlib import asynccontextmanager
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from auth import dependencies as auth
from auth.dependencies import CurrentUser, resolve_browser_principal
from auth.principal import UserPrincipal
from identity.sessions import SessionDenied


ORIGIN = "https://api.dragonzpyder.xyz"


@pytest.fixture
def session(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_ISSUER", ORIGIN)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "test")
    db = object()
    calls = []

    @asynccontextmanager
    async def database():
        calls.append("open")
        yield db

    resolver = AsyncMock(return_value="server-owned-subject")
    monkeypatch.setattr(auth, "_identity_db", database)
    monkeypatch.setattr(auth, "resolve_browser_session", resolver)
    return SimpleNamespace(db=db, calls=calls, resolver=resolver)


def request(*, origin=ORIGIN, csrf="csrf", cookie="session"):
    return SimpleNamespace(
        headers={"origin": origin, "x-dz-csrf": csrf, "authorization": "Bearer ignored"},
        cookies={"__Host-dz_identity": cookie},
    )


def test_resolves_subject_only_and_requires_csrf_for_mutation(session):
    user = asyncio.run(resolve_browser_principal(request(), changing=True))
    assert user == UserPrincipal("server-owned-subject")
    assert user.is_authenticated is True
    assert not hasattr(user, "secret") and not hasattr(user, "csrf")
    with pytest.raises(FrozenInstanceError):
        user.subject = "another-user"
    session.resolver.assert_awaited_once_with(
        session.db, secret="session", csrf="csrf", require_csrf=True,
    )


def test_bad_origin_rejects_before_db(session):
    with pytest.raises(HTTPException) as denied:
        asyncio.run(resolve_browser_principal(
            request(origin="https://untrusted.example"), changing=True,
        ))
    assert denied.value.status_code == 403
    assert session.calls == []
    session.resolver.assert_not_awaited()


def test_read_does_not_require_origin_or_csrf(session):
    user = asyncio.run(resolve_browser_principal(
        request(origin="", csrf=""), changing=False,
    ))
    assert user.subject == "server-owned-subject"
    session.resolver.assert_awaited_once_with(
        session.db, secret="session", csrf=None, require_csrf=False,
    )


@pytest.mark.parametrize("reason", ["Invalid browser session", "Session expired or revoked", "CSRF mismatch"])
def test_denied_session_is_401(session, reason):
    session.resolver.side_effect = SessionDenied(reason)
    with pytest.raises(HTTPException) as denied:
        asyncio.run(resolve_browser_principal(request(), changing=True))
    assert denied.value.status_code == 401
    assert denied.value.detail == "Active DragonZpyder session required"


def test_db_failure_is_not_auth_success(session):
    session.resolver.side_effect = HTTPException(503, "Identity database unavailable")
    with pytest.raises(HTTPException) as denied:
        asyncio.run(resolve_browser_principal(request(), changing=False))
    assert denied.value.status_code == 503


def test_fastapi_dependency_checks_method_and_identity_gate(session, monkeypatch):
    app = FastAPI()

    @app.get("/read")
    async def read(user: CurrentUser):
        return {"subject": user.subject}

    @app.post("/write")
    async def write(user: CurrentUser):
        return {"subject": user.subject}

    with TestClient(app, base_url=ORIGIN) as client:
        client.cookies.set("__Host-dz_identity", "session")
        assert client.get("/read").json() == {"subject": "server-owned-subject"}
        assert session.resolver.await_args.kwargs["require_csrf"] is False
        assert client.post("/write").status_code == 403
        assert client.post("/write", headers={
            "origin": ORIGIN, "x-dz-csrf": "csrf",
        }).json() == {"subject": "server-owned-subject"}
        assert session.resolver.await_args.kwargs["require_csrf"] is True
        monkeypatch.setenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED", "0")
        assert client.get("/read").status_code == 404
        monkeypatch.setenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED", "1")
        monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
        monkeypatch.delenv("DRAGONZPYDER_IDENTITY_ALLOW_PRODUCTION", raising=False)
        assert client.get("/read").status_code == 503


def test_service_bearer_cannot_replace_browser_cookie(session):
    # Use the real existing resolver: an empty cookie must fail before SQL.
    from identity.sessions import resolve_browser_session
    with pytest.raises(HTTPException) as denied:
        asyncio.run(resolve_browser_principal(
            request(cookie=""), changing=False, session_resolver=resolve_browser_session,
        ))
    assert denied.value.status_code == 401

def test_mutation_fails_closed_without_configured_origin(session):
    with pytest.raises(HTTPException) as denied:
        asyncio.run(resolve_browser_principal(
            request(origin=""), changing=True, issuer_resolver=lambda: "",
        ))
    assert denied.value.status_code == 403
    assert session.calls == []
