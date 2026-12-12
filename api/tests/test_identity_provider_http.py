"""Provider HTTP paths: challenge state, linked account, disabled-by-default."""
import sys
from pathlib import Path
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import identity.provider_http as p
from identity.provider_challenges import ProviderChallenge
from identity.providers import ProviderProof, ProviderProofDenied
from identity.sessions import BrowserSession

ISSUER = "https://api.dragonzpyder.xyz"
app = FastAPI()
app.include_router(p.router)


def test_provider_routes_are_disabled_by_default(monkeypatch):
    monkeypatch.delenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED", raising=False)
    with TestClient(app, base_url=ISSUER) as c:
        assert c.post("/identity/v1/provider/google/start").status_code == 404
        assert c.get("/identity/v1/provider/discord/callback").status_code == 404


def test_google_start_and_verified_proof_links_same_account(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED", "1")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_ISSUER", ISSUER)
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_GOOGLE_CLIENT_ID", "synthetic-client")
    @asynccontextmanager
    async def fake_db():
        yield object()
    async def start(conn, *, provider):
        assert provider == "google"
        return ProviderChallenge("google", ("s" * 48), ("b" * 48), "google-nonce")
    async def consume(conn, *, provider, state, binding):
        assert (provider, state, binding) == ("google", ("s" * 48), ("b" * 48))
        return ProviderChallenge(provider, state, binding, "google-nonce")
    def proof(token, *, expected_nonce):
        assert expected_nonce == "google-nonce"
        return ProviderProof("google", "google-id", verified_email="different@example.test")
    async def find(conn, credential):
        assert credential.provider_subject == "google-id"
        return "existing-operly-id"
    async def session(conn, *, authenticated_subject):
        assert authenticated_subject == "existing-operly-id"
        return BrowserSession("opaque-session", "opaque-csrf", datetime.now(timezone.utc) + timedelta(days=7))
    monkeypatch.setattr(p, "_identity_db", fake_db)
    monkeypatch.setattr(p, "create_provider_challenge", start)
    monkeypatch.setattr(p, "consume_provider_challenge", consume)
    monkeypatch.setattr(p, "verify_google_identity_token", proof)
    monkeypatch.setattr(p, "find_login_account", find)
    monkeypatch.setattr(p, "create_browser_session", session)
    with TestClient(app, base_url=ISSUER) as c:
        first = c.post("/identity/v1/provider/google/start", headers={"Origin": ISSUER})
        assert first.status_code == 200
        assert first.json()["nonce"] == "google-nonce"
        assert "HttpOnly" in first.headers["set-cookie"]
        final = c.post("/identity/v1/provider/google/complete",
                       json={"state": ("s" * 48).ljust(40, "s"), "credential": "synthetic-id-token"},
                       headers={"Origin": ISSUER})
        assert final.status_code == 200
        assert final.json()["authenticated"] is True
        assert "__Host-dz_identity" in final.headers["set-cookie"]


def test_provider_start_checks_origin(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED", "1")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_ISSUER", ISSUER)
    with TestClient(app, base_url=ISSUER) as c:
        assert c.post("/identity/v1/provider/google/start", headers={"Origin": "https://evil.example"}).status_code == 403



def test_google_signup_uses_explicit_verified_proof_and_never_merges_email(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_GOOGLE_SIGNUP_ENABLED", "1")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_ISSUER", ISSUER)
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_GOOGLE_CLIENT_ID", "verified-client")
    @asynccontextmanager
    async def fake_db():
        yield object()
    async def start(conn, *, provider):
        return ProviderChallenge("google", ("s" * 48), ("b" * 48), "google-nonce")
    async def consume(conn, *, provider, state, binding):
        assert state == "s" * 48 and binding == "b" * 48
        return ProviderChallenge("google", state, binding, "google-nonce")
    def verified(token, *, expected_nonce):
        assert (token, expected_nonce) == ("id-token", "google-nonce")
        return ProviderProof("google", "verified-google-sub", "owner@example.test")
    async def signup(conn, proof):
        assert proof.provider_subject == "verified-google-sub"
        assert proof.verified_email == "owner@example.test"
        return "native-user-id"
    async def no_legacy_lookup(conn, proof):
        raise AssertionError("Signup cannot link to an existing Operly account")
    async def session(conn, *, authenticated_subject):
        assert authenticated_subject == "native-user-id"
        return BrowserSession("opaque-session", "opaque-csrf",
                              datetime.now(timezone.utc) + timedelta(days=7))
    monkeypatch.setattr(p, "_identity_db", fake_db)
    monkeypatch.setattr(p, "create_provider_challenge", start)
    monkeypatch.setattr(p, "consume_provider_challenge", consume)
    monkeypatch.setattr(p, "verify_google_identity_token", verified)
    monkeypatch.setattr(p, "register_native_google_account", signup)
    monkeypatch.setattr(p, "find_login_account", no_legacy_lookup)
    monkeypatch.setattr(p, "create_browser_session", session)
    with TestClient(app, base_url=ISSUER) as c:
        challenge = c.post("/identity/v1/provider/google/start",
                           headers={"Origin": ISSUER})
        assert challenge.status_code == 200
        assert challenge.json()["client_id"] == "verified-client"
        result = c.post("/identity/v1/provider/google/signup",
                        json={"state": "s" * 48, "credential": "id-token"},
                        headers={"Origin": ISSUER})
        assert result.status_code == 200
        assert result.json()["authenticated"] is True
        assert "__Host-dz_identity" in result.headers["set-cookie"]


def test_discord_browser_uses_same_origin_callback_and_isolated_cookie(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED", "1")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_ISSUER", ISSUER)
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_DISCORD_CLIENT_ID", "synthetic")
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_DISCORD_CLIENT_SECRET", "s" * 40)
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_DISCORD_REDIRECT_URI", p.DISCORD_BROWSER_CALLBACK)
    consumed = []
    @asynccontextmanager
    async def fake_db():
        yield object()
    async def start(conn, *, provider):
        assert provider == "discord"
        return ProviderChallenge(provider, "s" * 48, "b" * 48, None)
    async def consume(conn, *, provider, state, binding):
        assert provider == "discord"
        if state != "s" * 48 or binding != "b" * 48 or consumed:
            raise ProviderProofDenied("invalid or replayed")
        consumed.append(True)
        return ProviderChallenge(provider, state, binding, None)
    async def exchange(client, *, code, redirect_uri):
        assert code == "synthetic-code"
        assert redirect_uri == p.DISCORD_BROWSER_CALLBACK
        return ProviderProof("discord", "123456789012345678")
    async def find(conn, proof):
        assert proof.provider == "discord"
        return "existing-id"
    async def session(conn, *, authenticated_subject):
        assert authenticated_subject == "existing-id"
        return BrowserSession("opaque-session", "opaque-csrf", datetime.now(timezone.utc) + timedelta(days=7))
    monkeypatch.setattr(p, "_identity_db", fake_db)
    monkeypatch.setattr(p, "create_provider_challenge", start)
    monkeypatch.setattr(p, "consume_provider_challenge", consume)
    monkeypatch.setattr(p, "exchange_discord_oauth_code", exchange)
    monkeypatch.setattr(p, "find_login_account", find)
    monkeypatch.setattr(p, "create_browser_session", session)
    with TestClient(app, base_url=ISSUER) as c:
        started = c.post("/identity/v1/provider/discord/start", headers={"Origin": ISSUER})
        assert started.status_code == 200
        assert "__Host-dz_discord_provider=" in started.headers["set-cookie"]
        from urllib.parse import urlsplit, parse_qs
        assert parse_qs(urlsplit(started.json()["authorization_url"]).query)["redirect_uri"] == [p.DISCORD_BROWSER_CALLBACK]
        path = "/identity/v1/provider/discord/callback?state=" + "s" * 48 + "&code=synthetic-code"
        finished = c.get(path, follow_redirects=False)
        assert finished.status_code == 303 and finished.headers["location"] == "/app"
        assert "__Host-dz_identity=opaque-session" in finished.headers["set-cookie"]
        replay = c.get(path, follow_redirects=False)
        assert replay.status_code == 303 and replay.headers["location"].startswith("/login?")
        assert "__Host-dz_identity=" not in replay.headers["set-cookie"]


@pytest.mark.parametrize("endpoint", ["complete", "signup"])
@pytest.mark.parametrize("account", ["active", "new", "pending", "pending_legacy", "pending_denied", "disabled", "email_conflict"])
def test_unified_google_resolution_preserves_identity_boundaries(monkeypatch, endpoint, account):
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_GOOGLE_SIGNUP_ENABLED", "1")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_ISSUER", ISSUER)
    verified = ProviderProof("google", "verified-sub", "owner@example.test")
    calls = []
    class DB:
        async def fetchval(self, sql, *args):
            if "to_regprocedure" in sql:
                assert not args
                calls.append("activation_ready")
                return account != "pending_legacy"
            if "SELECT public.activate_verified_google_import" in sql:
                assert args == ("verified-sub",)
                calls.append("activate")
                return "original-id" if account == "pending" else None
            assert args == ("verified-sub",)
            for predicate in ("p.source='auth'", "p.login_eligible", "a.status='pending'",
                              "a.source_active", "a.identity_origin='operly_import'",
                              "a.source_operly_user_id=a.subject"):
                assert predicate in sql
            calls.append("pending_lookup")
            return account in ("pending", "pending_legacy", "pending_denied")
    @asynccontextmanager
    async def database():
        yield DB()
    async def consume(conn, *, provider, state, binding):
        assert (provider, state, binding) == ("google", "s"*48, "b"*48)
        return ProviderChallenge(provider, state, binding, "nonce")
    def verify(token, *, expected_nonce):
        assert (token, expected_nonce) == ("id-token", "nonce")
        calls.append("verify")
        return verified
    async def find(conn, proof):
        assert proof is verified
        calls.append("login")
        if account == "active":
            return "original-id"
        raise ProviderProofDenied("No active login")
    async def register(conn, proof):
        assert proof is verified
        calls.append("register")
        if account in ("disabled", "email_conflict"):
            raise ProviderProofDenied("Existing binding or email")
        assert account == "new"
        return "new-id"
    async def avatar(conn, subject, proof):
        assert proof is verified
    async def session(conn, *, authenticated_subject):
        calls.append(("session", authenticated_subject))
        return BrowserSession("opaque-session", "opaque-csrf", datetime.now(timezone.utc) + timedelta(days=7))
    monkeypatch.setattr(p, "_identity_db", database)
    monkeypatch.setattr(p, "consume_provider_challenge", consume)
    monkeypatch.setattr(p, "verify_google_identity_token", verify)
    monkeypatch.setattr(p, "find_login_account", find)
    monkeypatch.setattr(p, "register_native_google_account", register)
    monkeypatch.setattr(p, "save_google_avatar", avatar)
    monkeypatch.setattr(p, "create_browser_session", session)
    with TestClient(app, base_url=ISSUER) as client:
        client.cookies.set("__Host-dz_provider", "b"*48)
        response = client.post("/identity/v1/provider/google/" + endpoint,
                               headers={"Origin": ISSUER},
                               json={"state":"s"*48,"credential":"id-token","continue_with_google":True})
    assert calls[:2] == ["verify", "login"]
    if account == "active":
        assert response.status_code == 200 and response.json() == {"authenticated":True}
        assert calls == ["verify","login",("session","original-id")]
    elif account == "new":
        assert response.status_code == 200 and response.json() == {"authenticated":True}
        assert calls == ["verify","login","pending_lookup","register",("session","new-id")]
    elif account == "pending":
        assert response.status_code == 200 and response.json() == {"authenticated":True}
        assert calls == ["verify","login","pending_lookup","activation_ready","activate",("session","original-id")]
        assert "__Host-dz_identity=" in response.headers.get("set-cookie","")
    elif account == "pending_legacy":
        assert response.status_code == 200
        assert response.json() == {"authenticated":False,"status":"migration_required"}
        assert calls == ["verify","login","pending_lookup","activation_ready"]
        assert "__Host-dz_identity=" not in response.headers.get("set-cookie","")
    elif account == "pending_denied":
        assert response.status_code == 401
        assert calls == ["verify","login","pending_lookup","activation_ready","activate"]
        assert "__Host-dz_identity=" not in response.headers.get("set-cookie","")
    else:
        assert response.status_code == 401
        assert calls == ["verify","login","pending_lookup","register"]
        assert "__Host-dz_identity=" not in response.headers.get("set-cookie","")


def test_unified_consent_is_strict_boolean():
    from pydantic import ValidationError
    assert p.GoogleComplete(state="s"*48, credential="token").continue_with_google is False
    with pytest.raises(ValidationError):
        p.GoogleComplete(state="s"*48, credential="token", continue_with_google="true")
