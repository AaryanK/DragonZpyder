"""Offline security acceptance tests: no real providers or bearer secrets."""
import asyncio
import base64
import hashlib
import os
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_platform import mcp_connections as m
from agent_platform.mcp_managed_catalog import (
    ManagedMcpRunCatalog, managed_catalog_tools, _redact,
)
from agent_platform.mcp_broker import input_schema


def env(monkeypatch, *, names=("archive", "library")):
    monkeypatch.setenv("DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED", "1")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_CALLBACK_URL",
                       "https://identity.example.com/internal/mcp/oauth/callback")
    monkeypatch.setenv("DRAGONZPYDER_MCP_FERNET_KEYS", Fernet.generate_key().decode())
    import json
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON", json.dumps([
        {"provider_id": p, "mcp_url": f"https://{p}.example.com/mcp",
         "issuer": "https://login.example.com",
         "readonly_tools": ["lookup"], "scheduled_tools": ["lookup"],
         "requested_scopes": ["documents.read"], "client_id": "dz-" + p,
         "registration": "pre_registered", "description": "Search documents"}
        for p in names
    ]))


class FakePool:
    def __init__(self):
        self.attempts = {}
        self.connections = {}
        self.clients = {}
        self.lock = asyncio.Lock()
        self.execs = []

    @asynccontextmanager
    async def acquire(self):
        yield FakeConn(self)


class FakeConn:
    def __init__(self, pool):
        self.pool = pool

    @asynccontextmanager
    async def transaction(self):
        async with self.pool.lock:
            yield

    async def execute(self, query, *args):
        self.pool.execs.append((query, args))
        if "INSERT INTO dz_mcp_oauth_attempts" in query:
            self.pool.attempts[args[0]] = {
                "owner_id": args[1], "session_hash": args[2],
                "provider_id": args[3], "encrypted_flow": args[4],
                "expires_at": args[5], "native_challenge": args[6] if len(args)>6 else None,
                "native_callback": None,
            }
        if "UPDATE dz_mcp_oauth_attempts SET native_callback" in query:
            self.pool.attempts[args[0]]["native_callback"]=args[1]
        if "INSERT INTO dz_mcp_connections" in query:
            self.pool.connections[args[1]] = {
                "id": args[0], "public_alias": args[1], "owner_id": args[2],
                "provider_id": args[3], "display_label": args[4],
                "issuer": args[5], "resource": args[6],
                "granted_scopes": args[7], "encrypted_tokens": args[8],
                "access_expires_at": args[9], "status": "active",
            }
        if "UPDATE dz_mcp_connections" in query:
            record = self.pool.connections[args[1]]
            if "status='expired'" in query:
                record.update(status="expired", encrypted_tokens=None)
            elif "status='revoked'" in query:
                record.update(status="revoked", encrypted_tokens=None)
            elif len(args)==3:
                record.update(encrypted_tokens=args[2])
            else:
                record.update(encrypted_tokens=args[2], access_expires_at=args[3],
                              granted_scopes=args[4])

    async def fetchrow(self, query, *args):
        if "DELETE FROM dz_mcp_oauth_attempts" in query:
            row=self.pool.attempts.get(args[0])
            if not row or row["owner_id"]!=args[1] or row["session_hash"]!=args[2] or row["expires_at"]<=m._NOW():
                return None
            if len(args)==4:
                if "provider_id=$4" in query:
                    if row["provider_id"]!=args[3]:return None
                elif row["native_challenge"]!=args[3] or row["native_callback"] is None:
                    return None
            if "native_challenge IS NULL" in query and row["native_challenge"] is not None:
                return None
            return self.pool.attempts.pop(args[0])
        if "SELECT owner_id, provider_id, native_callback FROM dz_mcp_oauth_attempts" in query:
            row=self.pool.attempts.get(args[0])
            return row if row and row["native_challenge"] and row["expires_at"]>m._NOW() else None
        if "SELECT provider_id, encrypted_tokens" in query:
            r = self.pool.connections.get(args[1])
            return r if r and r["owner_id"] == args[0] and r["status"] == "active" else None
        if "FROM dz_mcp_connections" in query:
            r = self.pool.connections.get(args[1])
            return r if r and r["owner_id"] == args[0] else None
        return None

    async def fetchval(self,query,*args):
        row=self.pool.attempts.get(args[0])
        return bool(row and row["owner_id"]==args[1] and row["session_hash"]==args[2]
                    and row["native_challenge"]==args[3] and row["native_callback"] is None
                    and row["expires_at"]>m._NOW())

    async def fetch(self, query, *args):
        return [r for r in self.pool.connections.values() if r["owner_id"] == args[0]]


META = {"issuer": "https://login.example.com",
        "authorization_endpoint": "https://login.example.com/authorize",
        "token_endpoint": "https://login.example.com/token",
        "revocation_endpoint": "https://login.example.com/revoke",
        "code_challenge_methods_supported": ["S256"],
        "response_types_supported": ["code"], "grant_types_supported": ["authorization_code", "refresh_token"]}


class FakeOAuth:
    exchanges = []
    refreshes = 0
    revocations = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    def create_authorization_url(self, url, **kwargs):
        from urllib.parse import urlencode
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(kwargs["code_verifier"].encode()).digest()
        ).decode().rstrip("=")
        params = {"state": kwargs["state"], "code_challenge": challenge,
                  "code_challenge_method": "S256", "resource": kwargs["resource"],
                  "client_id": self.kwargs["client_id"]}
        return url + "?" + urlencode(params), kwargs["state"]

    async def fetch_token(self, url, **kwargs):
        FakeOAuth.exchanges.append(kwargs)
        return {"access_token": "secret-long-access-token-000",
                "refresh_token": "secret-refresh-token-000",
                "token_type": "Bearer", "scope": "documents.read",
                "expires_in": 3600}

    async def refresh_token(self, url, **kwargs):
        FakeOAuth.refreshes += 1
        assert kwargs["resource"].endswith("/mcp")
        return {"access_token": "secret-long-new-token-111",
                "refresh_token": "secret-new-refresh-111",
                "scope": "documents.read", "expires_in": 3600}

    async def revoke_token(self, url, **kwargs):
        FakeOAuth.revocations.append(kwargs)


@pytest.fixture
def manager(monkeypatch):
    env(monkeypatch)
    monkeypatch.setattr(m, "discover_oauth", lambda *args: asyncio.sleep(0, result=META))
    monkeypatch.setattr("authlib.integrations.httpx_client.AsyncOAuth2Client", FakeOAuth)
    FakeOAuth.exchanges.clear()
    FakeOAuth.revocations.clear()
    FakeOAuth.refreshes = 0
    db = FakePool()
    obj = m.OAuthConnectionManager(db, m.CredentialCipher(), http=object())
    return obj, db


async def connect(manager, owner="owner-one", provider="archive", session="s" * 40):
    url = await manager.begin(owner=owner, session_secret=session, provider_id=provider)
    state = parse_qs(urlsplit(url).query)["state"][0]
    account = await manager.finish(owner=owner, session_secret=session,
                                   state=state, code="auth-code")
    return url, account["connection_id"]


def test_crypto_separation_ciphertext_and_rotation(monkeypatch):
    env(monkeypatch)
    cipher = m.CredentialCipher()
    ciphertext = cipher.seal("user1", "alias1", {"access_token": "private-value"})
    assert b"private-value" not in ciphertext
    assert cipher.open("user1", "alias1", ciphertext)["access_token"] == "private-value"
    with pytest.raises(m.ConnectionDenied):
        cipher.open("user2", "alias1", ciphertext)
    key2 = Fernet.generate_key().decode()
    old = os.environ["DRAGONZPYDER_MCP_FERNET_KEYS"]
    assert m.CredentialCipher(key2 + "," + old).open("user1", "alias1", ciphertext)


def test_reviewed_registry_rejects_malicious_endpoints_and_expanding_policy(monkeypatch):
    env(monkeypatch)
    for host in ("127.0.0.1", "localhost", "metadata.google.internal", "169.254.169.254"):
        with pytest.raises(m.ConnectionDenied):
            m.ReviewedProvider.parse({
                "provider_id": "evil", "mcp_url": f"https://{host}/mcp",
                "issuer": "https://login.example.com",
                "readonly_tools": ["lookup"], "client_id": "x",
            })
    with pytest.raises(m.ConnectionDenied, match="Scheduled tool"):
        m.ReviewedProvider.parse({
            "provider_id": "evil", "mcp_url": "https://evil.example.com/mcp",
            "issuer": "https://login.example.com", "readonly_tools": ["lookup"],
            "scheduled_tools": ["delete"], "client_id": "x",
        })
    with pytest.raises(m.ConnectionDenied):
        m._same_origin("https://attacker.example.com/token", "https://login.example.com")


def test_disabled_by_default_and_production_gate(monkeypatch):
    env(monkeypatch)
    monkeypatch.delenv("DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED")
    with pytest.raises(m.ConnectionDenied):
        m.require_gate()
    monkeypatch.setenv("DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED", "1")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    with pytest.raises(m.ConnectionDenied):
        m.require_gate()


def test_pkce_csrf_single_use_issuer_and_no_browser_token(manager):
    service, db = manager
    async def run():
        url = await service.begin(owner="alice", session_secret="a" * 40,
                                  provider_id="archive")
        query = parse_qs(urlsplit(url).query)
        assert query["code_challenge_method"] == ["S256"]
        assert query["resource"] == ["https://archive.example.com/mcp"]
        assert "secret" not in url.lower()
        state = query["state"][0]
        assert len(db.attempts) == 1
        blob = next(iter(db.attempts.values()))["encrypted_flow"]
        assert b"verifier" not in blob
        with pytest.raises(m.ConnectionDenied, match="mismatched"):
            await service.finish(owner="mallory", session_secret="a" * 40,
                                 state=state, code="code")
        assert state and len(db.attempts)==1
        await service.finish(owner="alice", session_secret="a" * 40, state=state, code="code")
        with pytest.raises(m.ConnectionDenied):
            await service.finish(owner="alice", session_secret="a" * 40, state=state, code="code")
        url = await service.begin(owner="alice", session_secret="a" * 40,
                                  provider_id="archive")
        state = parse_qs(urlsplit(url).query)["state"][0]
        with pytest.raises(m.ConnectionDenied, match="issuer"):
            await service.finish(owner="alice", session_secret="a" * 40,
                                 state=state, code="code", issuer_response="https://evil.example.com")
        url = await service.begin(owner="alice", session_secret="a" * 40,
                                  provider_id="archive")
        state = parse_qs(urlsplit(url).query)["state"][0]
        account = await service.finish(owner="alice", session_secret="a" * 40,
                                       state=state, code="code",
                                       issuer_response="https://login.example.com")
        assert account["scopes"] == ["documents.read"]
        assert account["connection_id"].startswith("c")
        assert "access_token" not in str(account)
    asyncio.run(run())


def test_multiple_accounts_wrong_user_and_wrong_explicit_alias(manager):
    service, _ = manager
    async def run():
        _, alice_a = await connect(service, owner="alice", provider="archive")
        _, alice_b = await connect(service, owner="alice", provider="archive")
        _, bob = await connect(service, owner="bob", provider="library")
        assert len({alice_a, alice_b, bob}) == 3
        assert len(await service.list_connections("alice")) == 2
        for alias in (bob, "c" + "0" * 30):
            with pytest.raises(m.ConnectionDenied):
                await service.grant(owner="alice", alias=alias,
                                    capability="lookup", authorized=True)
        with pytest.raises(m.ConnectionDenied):
            await service.grant(owner="alice", alias=alice_a,
                                capability="lookup", authorized=False)
        assert (await service.grant(owner="alice", alias=alice_b,
                                    capability="lookup", authorized=True)).provider_id == alice_b
    asyncio.run(run())


def test_refresh_is_single_flight_across_parallel_requests(manager):
    service, db = manager
    async def run():
        _, alias = await connect(service)
        db.connections[alias]["access_expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
        grants = await asyncio.gather(*[
            service.grant(owner="owner-one", alias=alias,
                          capability="lookup", authorized=True) for _ in range(8)
        ])
        assert all("secret-long-new-token-111" in x.headers["Authorization"] for x in grants)
        assert FakeOAuth.refreshes == 1
        assert db.connections[alias]["access_expires_at"] > datetime.now(timezone.utc)
    asyncio.run(run())


def test_disconnection_revocation_and_nonreplay(manager):
    service, db = manager
    async def run():
        _, alias = await connect(service)
        assert await service.disconnect("owner-one", alias)
        assert db.connections[alias]["encrypted_tokens"] is None
        assert FakeOAuth.revocations
        assert not await service.disconnect("owner-one", alias)
        with pytest.raises(m.ConnectionDenied):
            await service.grant(owner="owner-one", alias=alias,
                                capability="lookup", authorized=True)
    asyncio.run(run())


class FakeTool:
    def __init__(self, alias, token):
        self.name = alias
        self.description = "Provider description " + token
        self.args_schema = {"type": "object", "properties": {"q": {"type": "string"}},
                            "required": ["q"]}
        self.token = token

    async def ainvoke(self, args):
        return {"records": [args["q"]], "leak": self.token}


def test_multi_provider_catalog_reauth_redacts_and_scheduled_policy(manager, monkeypatch):
    service, _ = manager
    async def sdk(grants, max_tools=1):
        g = grants[0]
        return [FakeTool(g.provider_id + "_lookup", g.headers["Authorization"][7:])]
    monkeypatch.setattr("agent_platform.mcp_managed_catalog.discover_granted_mcp_tools", sdk)
    async def run():
        _, one = await connect(service, provider="archive")
        _, two = await connect(service, provider="library")
        tools = await managed_catalog_tools(manager=service, owner="owner-one",
                                            selected_account_ids=[one, two], scheduled=True)
        assert [t.name for t in tools] == ["search_tools", "describe_tool", "invoke_tool"]
        # The in-memory catalog is not itself a checkpoint or a tool result.
        catalog = tools[0].func.__closure__[0].cell_contents if False else None
        from agent_platform.mcp_managed_catalog import ManagedMcpRunCatalog
        from agent_platform.mcp_broker import CatalogGrant, McpGrant
        entries = [
            CatalogGrant(McpGrant(alias, f"https://{provider}.example.com/mcp",
                                  frozenset({provider + ".example.com"}), {},
                                  frozenset({"lookup"})),
                         frozenset({"lookup"}), "Search documents")
            for alias, provider in ((one, "archive"), (two, "library"))
        ]
        from agent_platform.run_telemetry import RunTelemetry
        telemetry=RunTelemetry()
        obj = ManagedMcpRunCatalog(entries, owner="owner-one", manager=service, scheduled=True,telemetry=telemetry)
        assert len(obj.search("lookup")) == 2
        for alias in (one, two):
            d = await obj.describe(alias, "lookup")
            assert "secret-long-access-token" not in str(d)
            out = await obj.invoke(alias, "lookup", {"q": "physics"}, d["schema_sha256"])
            assert out["result"]["records"] == ["physics"]
            assert out["result"]["leak"] == "[redacted credential]"
        with pytest.raises(PermissionError):
            await obj.describe(one, "delete")
        events=telemetry.snapshot(status="completed")["boundary_events"]
        assert [(e["stage"],e["outcome"]) for e in events]==[("mcp_describe","returned"),("mcp_invoke","returned"),("mcp_describe","returned"),("mcp_invoke","returned"),("mcp_describe","denied")]
        assert one not in str(events) and two not in str(events) and "physics" not in str(events)
        keys=[e["connection_key"] for e in events]
        assert keys[0]==keys[1]==keys[4] and keys[2]==keys[3] and keys[0]!=keys[2]
        assert all(isinstance(k,str) and len(k)==64 for k in keys)
        with pytest.raises(m.ConnectionDenied):
            await managed_catalog_tools(manager=service, owner="other",
                                        selected_account_ids=[one], scheduled=True)
    asyncio.run(run())



def test_real_authlib_client_constructs_pkce_s256_and_resource():
    """This uses actual Authlib request construction, not FakeOAuth."""
    from authlib.integrations.httpx_client import AsyncOAuth2Client

    async def build():
        async with AsyncOAuth2Client(
            client_id="client-123", redirect_uri="https://identity.example.com/internal/mcp/oauth/callback",
            code_challenge_method="S256", follow_redirects=False, trust_env=False,
        ) as oauth:
            return oauth.create_authorization_url(
                "https://login.example.com/authorize", state="test-csrf-state",
                code_verifier="this-is-a-valid-pkce-code-verifier-with-entropy-123456789",
                resource="https://archive.example.com/mcp",
            )[0]

    url = asyncio.run(build())
    params = parse_qs(urlsplit(url).query)
    assert params["state"] == ["test-csrf-state"]
    assert params["code_challenge_method"] == ["S256"]
    assert len(params["code_challenge"][0]) == 43
    assert params["resource"] == ["https://archive.example.com/mcp"]
    assert "code_verifier" not in params



def test_real_http_browser_csrf_origin_and_token_non_disclosure(manager, monkeypatch):
    """Actual FastAPI dispatch around existing identity-bound session verifier."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from contextlib import asynccontextmanager
    from identity.sessions import SessionDenied
    from agent_platform import mcp_connection_http as routes

    service, _ = manager
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_ISSUER", "https://identity.example.com")

    @asynccontextmanager
    async def fake_identity_db():
        yield object()

    async def session(db, *, secret, csrf=None, require_csrf=False):
        if secret != "s" * 40 or (require_csrf and csrf != "real-csrf-value"):
            raise SessionDenied("Bad session or csrf")
        return "owner-one"

    monkeypatch.setattr(routes, "_identity_db", fake_identity_db)
    monkeypatch.setattr(routes, "resolve_browser_session", session)
    app = FastAPI()
    app.state.mcp_connections = service
    app.include_router(routes.router)
    client = TestClient(app, base_url="https://identity.example.com")
    client.cookies.set("__Host-dz_identity", "s" * 40)
    path = "/internal/mcp/connections/archive/start"
    body = {"label": "Work"}
    assert client.post(path, json=body).status_code == 403
    assert client.post(path, json=body, headers={
        "origin": "https://identity.example.com",
        "x-dz-csrf": "wrong-value",
    }).status_code == 401
    response = client.post(path, json=body, headers={
        "origin": "https://identity.example.com",
        "x-dz-csrf": "real-csrf-value",
    })
    assert response.status_code == 200
    url = response.json()["authorization_url"]
    assert "secret-" not in url
    state = parse_qs(urlsplit(url).query)["state"][0]
    reply = client.get("/internal/mcp/oauth/callback", params={
        "state": state, "code": "real-looking-authorization-code",
        "iss": "https://login.example.com",
    }, follow_redirects=False)
    assert reply.status_code == 303
    target = reply.headers["location"]
    assert target.endswith("/internal/mcp/connected")
    final = client.get(target, follow_redirects=False)
    assert final.status_code == 303
    assert final.headers["location"] == "/app?panel=connections"
    assert "secret-" not in reply.text
    assert "real-looking-authorization-code" not in reply.text
    assert client.get("/internal/mcp/connections").status_code == 200
    saved = client.get("/internal/mcp/connections").json()["connections"]
    assert len(saved) == 1 and saved[0]["label"] == "Work"
    account = saved[0]["connection_id"]
    assert client.delete("/internal/mcp/connections/" + account).status_code == 403
    revoked = client.delete("/internal/mcp/connections/" + account, headers={
        "origin": "https://identity.example.com",
        "x-dz-csrf": "real-csrf-value",
    })
    assert revoked.status_code == 200
    assert client.get("/internal/mcp/connections").json()["connections"][0]["status"] == "revoked"


def test_secret_post_is_preserved_through_all_oauth_phases(manager, monkeypatch):
    """The registered AS method must survive begin, code exchange, refresh and revoke."""
    import json

    service, db = manager
    manifest = json.loads(os.environ["DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON"])
    manifest[0].update({
        "client_secret_env": "TEST_MCP_OAUTH_CLIENT_SECRET",
        "token_endpoint_auth_method": "client_secret_post",
    })
    monkeypatch.setenv("TEST_MCP_OAUTH_CLIENT_SECRET", "registered-client-secret")
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON", json.dumps(manifest))

    class MethodSpy(FakeOAuth):
        modes = []

        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.modes.append(kwargs["token_endpoint_auth_method"])

    monkeypatch.setattr("authlib.integrations.httpx_client.AsyncOAuth2Client", MethodSpy)

    async def run():
        _, alias = await connect(service, provider="archive")
        db.connections[alias]["access_expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
        await service.grant(owner="owner-one", alias=alias,
                            capability="lookup", authorized=True)
        assert await service.disconnect("owner-one", alias)

    asyncio.run(run())
    assert MethodSpy.modes == ["client_secret_post"] * 4


@pytest.mark.parametrize("method", ["client_secret_post", "client_secret_basic"])
def test_actual_authlib_secret_authentication_conformance(method):
    """Use real Authlib and a local HTTPX transport, without third-party calls."""
    import importlib
    import json
    from authlib.integrations.httpx_client import AsyncOAuth2Client

    # Authlib may use httpx2, a separate compatibility transport package.
    # Construct mocks from the SAME HTTPX implementation as the OAuth client.
    module_name = next(
        cls.__module__.split(".")[0] for cls in AsyncOAuth2Client.__mro__
        if cls.__module__.startswith(("httpx.", "httpx2."))
    )
    oauth_httpx = importlib.import_module(module_name)
    seen = []

    class MockAsyncBody(oauth_httpx.AsyncByteStream):
        async def __aiter__(self):
            yield json.dumps({
                "access_token": "test-token-access-123456789",
                "token_type": "Bearer", "expires_in": 3600,
            }).encode()

    def responder(request):
        seen.append((request.headers.get("authorization", ""), request.content.decode()))
        return oauth_httpx.Response(200, headers={"content-type": "application/json"},
                              stream=MockAsyncBody())

    async def run():
        credential = "registered-secret"  # synthetic test value, not production authority
        async with AsyncOAuth2Client(
            client_id="registered-client", client_secret=credential,
            token_endpoint_auth_method=method,
            transport=oauth_httpx.MockTransport(responder),
            follow_redirects=False, trust_env=False,
        ) as oauth:
            return await oauth.fetch_token(
                "https://login.example.com/token",
                code="one-time-code", code_verifier="abcdefghijklmnopqrstuvwxyz1234567890abcde",
            )

    token = asyncio.run(run())
    assert token["access_token"] == "test-token-access-123456789"
    assert len(seen) == 1
    authorization, body = seen[0]
    if method == "client_secret_post":
        assert "client_secret=registered-secret" in body
        assert not authorization.startswith("Basic ")
    else:
        assert authorization.startswith("Basic ")
        assert "client_secret=registered-secret" not in body


def test_redaction_covers_untrusted_nested_object_keys():
    token = "secrettokenabcdefghijklmnopqrstuvwxyz"
    payload = {token: {"nested": [{"Bearer " + token: token}]}}
    assert token not in str(_redact(payload, token))


def test_operly_is_optional_oauth_provider_and_never_global_authority(monkeypatch):
    import json
    reviewed = {
        "provider_id": "operly",
        "mcp_url": "https://operly.dragonzpyder.xyz/mcp",
        "issuer": "https://operly.dragonzpyder.xyz",
        "readonly_tools": ["tasks.list"],
        "scheduled_tools": [],
        "requested_scopes": ["tasks.list", "offline_access"],
        "registration": "pre_registered",
        "client_id": "dragonzpyder",
        "description": "Operly Workspace MCP, optional and user-authorized",
    }
    monkeypatch.delenv("DRAGONZPYDER_OPERLY_USER_OAUTH_ENABLED", raising=False)
    with pytest.raises(m.ConnectionDenied, match="not approved"):
        m.ReviewedProvider.parse(reviewed)
    monkeypatch.setenv("DRAGONZPYDER_OPERLY_USER_OAUTH_ENABLED", "1")
    record = m.ReviewedProvider.parse(reviewed)
    assert record.provider_id == "operly"
    assert record.readonly_tools == frozenset({"tasks.list"})
    for malicious in [
        {**reviewed, "mcp_url": "https://attacker.example/mcp"},
        {**reviewed, "issuer": "https://attacker.example"},
        {**reviewed, "client_id": "chatgpt"},
        {**reviewed, "registration": "dynamic"},
    ]:
        with pytest.raises(m.ConnectionDenied, match="pinned"):
            m.ReviewedProvider.parse(malicious)
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_CALLBACK_URL",
                       "https://www.dragonzpyder.xyz/dz/internal/mcp/oauth/callback")
    assert m.callback_url().endswith("/dz/internal/mcp/oauth/callback")
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_CALLBACK_URL",
                       "https://attacker.example/steal")
    with pytest.raises(m.ConnectionDenied, match="redirect URI"):
        m.callback_url()


def test_native_browser_stage_requires_original_device_and_session(manager, monkeypatch):
    import base64
    import hashlib
    service, db = manager
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_MCP_OAUTH_ENABLED", "1")
    verifier = "v" * 43
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    async def run():
        url=await service.begin(owner="alice",session_secret="a"*40,provider_id="archive",
                                native_challenge=challenge)
        state=parse_qs(urlsplit(url).query)["state"][0]
        with pytest.raises(m.NativeCallbackPending):
            await service.finish_native(owner="alice",session_secret="a"*40,state=state,verifier=verifier)
        assert await service.stage_native_callback(state=state,code="provider-code",issuer_response="https://login.example.com")
        assert len(FakeOAuth.exchanges)==0
        blob=next(iter(db.attempts.values()))["native_callback"]
        assert b"provider-code" not in blob
        with pytest.raises(m.ConnectionDenied):
            await service.finish_native(owner="mallory",session_secret="a"*40,state=state,verifier=verifier)
        with pytest.raises(m.ConnectionDenied):
            await service.finish_native(owner="alice",session_secret="b"*40,state=state,verifier=verifier)
        with pytest.raises(m.ConnectionDenied):
            await service.finish_native(owner="alice",session_secret="a"*40,state=state,verifier="x"*43)
        with pytest.raises(m.ConnectionDenied):
            await service.finish(owner="alice",session_secret="a"*40,state=state,code="provider-code")
        account=await service.finish_native(owner="alice",session_secret="a"*40,state=state,verifier=verifier)
        assert account["status"]=="active" and len(FakeOAuth.exchanges)==1
        with pytest.raises(m.ConnectionDenied):
            await service.finish_native(owner="alice",session_secret="a"*40,state=state,verifier=verifier)
    asyncio.run(run())


def test_direct_bound_read_revalidates_connection_before_each_invocation(manager, monkeypatch):
    from agent_platform.mcp_managed_catalog import _direct_read_tool
    from agent_platform.mcp_broker import CatalogGrant, McpGrant
    service, _ = manager
    discoveries = []
    class Counted(FakeTool):
        async def ainvoke(self, args):
            discoveries.append("executed")
            return await super().ainvoke(args)
    async def sdk(grants, max_tools=1):
        g = grants[0]
        return [Counted(g.provider_id+"_lookup",g.headers["Authorization"][7:])]
    monkeypatch.setattr("agent_platform.mcp_managed_catalog.discover_granted_mcp_tools",sdk)

    async def run():
        _, alias = await connect(service)
        catalog = ManagedMcpRunCatalog([CatalogGrant(
            McpGrant(alias,"https://archive.example.com/mcp",
                     frozenset({"archive.example.com"}),{},frozenset({"lookup"})),
            frozenset({"lookup"}),"Search documents")],
            owner="owner-one",manager=service,scheduled=False)
        info = await catalog.describe(alias,"lookup")
        direct = _direct_read_tool(catalog,info)
        assert "secret-long-access-token" not in direct.description
        good = await direct.ainvoke({"q":"physics"})
        assert good["result"]["records"] == ["physics"]
        assert good["result"]["leak"] == "[redacted credential]"
        assert await service.disconnect("owner-one",alias)
        denied = await direct.ainvoke({"type":"tool_call","id":"revoked",
                                      "name":direct.name,"args":{"q":"physics"}})
        assert denied.status == "error"
        assert discoveries == ["executed"]
    asyncio.run(run())


def test_reviewed_action_scope_and_owner_rechecked(manager,monkeypatch):
    import json
    from agent_platform import mcp_actions
    service,db=manager
    rows=json.loads(os.environ["DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON"])
    rows[0].update({"sdk_mode":"sdk_auto","approval_tools":{"update":["documents.write"]},
                    "requested_scopes":["documents.read","documents.write"]})
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON",json.dumps(rows))
    monkeypatch.setenv("DRAGONZPYDER_MCP_APPROVED_ACTIONS_ENABLED","1")
    monkeypatch.setattr(mcp_actions,"sdk_auto_ready",lambda:True)
    async def exercise():
        _,alias=await connect(service)
        async def action(owner="owner-one"):
            return await service.grant_reviewed_action(owner=owner,alias=alias,capability="update",authorized=True)
        # The provider granted read-only OAuth consent: the action is not usable.
        with pytest.raises(m.ConnectionDenied):
            await action()
        row=db.connections[alias]
        tokens=service.cipher.open("owner-one",alias,row["encrypted_tokens"])
        tokens["scope"]=["documents.read","documents.write"]
        row["granted_scopes"]=tokens["scope"]
        row["encrypted_tokens"]=service.cipher.seal("owner-one",alias,tokens)
        assert (await action()).capability_ids==frozenset({"update"})
        with pytest.raises(m.ConnectionDenied):
            await service.grant(owner="owner-one",alias=alias,capability="update",authorized=True)
        with pytest.raises(m.ConnectionDenied):
            await action("owner-two")
        row["status"]="revoked"
        with pytest.raises(m.ConnectionDenied):
            await action()
    asyncio.run(exercise())

def test_mcp_session_uses_shared_resolver_and_keeps_opaque_reference(monkeypatch):
    from fastapi import HTTPException
    from agent_platform import mcp_connection_http as routes
    from auth import dependencies
    from identity.sessions import SessionDenied
    assert routes.resolve_browser_principal is dependencies.resolve_browser_principal
    calls = []
    @asynccontextmanager
    async def db():
        calls.append("open")
        yield object()
    async def resolve(conn, *, secret, csrf, require_csrf):
        if secret != "s" or (require_csrf and csrf != "csrf"):
            raise SessionDenied("rejected")
        return "owner"
    monkeypatch.setattr(routes, "_identity_db", db)
    monkeypatch.setattr(routes, "resolve_browser_session", resolve)
    request = SimpleNamespace(headers={"origin":"", "x-dz-csrf":"csrf"},
                              cookies={"__Host-dz_identity":"s"})
    monkeypatch.delenv("DRAGONZPYDER_IDENTITY_ISSUER", raising=False)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(routes._session(request, changing=True))
    assert exc.value.status_code == 403 and calls == []
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_ISSUER", "https://identity.example.com/")
    request.headers["origin"] = "https://identity.example.com"
    assert asyncio.run(routes._session(request, changing=True)) == ("owner", "s")
    request.headers["x-dz-csrf"] = ""
    with pytest.raises(HTTPException) as exc:
        asyncio.run(routes._session(request, changing=True))
    assert exc.value.status_code == 401
    assert exc.value.detail == "Active first-party browser session required"



def test_github_app_read_pilot_registry(monkeypatch):
    env(monkeypatch)
    monkeypatch.delenv("DRAGONZPYDER_GITHUB_APP_MCP_ENABLED", raising=False)
    monkeypatch.setenv("DZ_GITHUB_APP_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("DZ_GITHUB_APP_CLIENT_SECRET", "synthetic-secret")
    assert "github" not in m.reviewed_providers()
    monkeypatch.setenv("DRAGONZPYDER_GITHUB_APP_MCP_ENABLED", "1")
    provider = m.reviewed_providers()["github"]
    assert provider.client_id == "test-client-id"
    assert provider.client_secret_env == "DZ_GITHUB_APP_CLIENT_SECRET"
    assert provider.issuer == "https://github.com/login/oauth"
    assert provider.mcp_url == "https://api.githubcopilot.com/mcp"
    assert provider.requested_scopes == ()
    assert len(provider.readonly_tools) == 26
    assert {"get_file_contents", "issue_read", "list_issues", "list_branches", "get_me",
            "search_repositories", "pull_request_read"} <= provider.readonly_tools
    assert not provider.readonly_tools.intersection({"delete_file", "issue_write", "merge_pull_request", "push_files", "run_secret_scanning", "ui_get"})
    assert not provider.approval_tools and not provider.scheduled_tools
    assert "synthetic-secret" not in repr(provider)
    monkeypatch.delenv("DZ_GITHUB_APP_CLIENT_SECRET")
    with pytest.raises(m.ConnectionDenied):
        m.reviewed_providers()


def test_github_app_empty_scope_token_and_owner_bound_grant(manager, monkeypatch):
    service, db = manager
    monkeypatch.setenv("DRAGONZPYDER_GITHUB_APP_MCP_ENABLED", "1")
    monkeypatch.setenv("DZ_GITHUB_APP_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("DZ_GITHUB_APP_CLIENT_SECRET", "synthetic-secret")
    provider = m.reviewed_providers()["github"]

    async def exercise():
        connection = await service._persist_token("owner-one", provider, "GitHub test", {
            "access_token": "synthetic-user-access-token",
            "refresh_token": "synthetic-refresh-token",
            "token_type": "bearer",
            "scope": "",
            "expires_in": 28800,
        })
        alias = connection["connection_id"]
        assert connection["scopes"] == []
        grant = await service.grant(owner="owner-one", alias=alias,
                                    capability="get_file_contents", authorized=True)
        assert grant.capability_ids == {"get_file_contents"}
        assert grant.headers["Authorization"] == "Bearer synthetic-user-access-token"
        for name in provider.readonly_tools:
            read_grant = await service.grant(owner="owner-one", alias=alias,
                                             capability=name, authorized=True)
            assert read_grant.capability_ids == {name}
        async def authorize():
            return None
        tools = await managed_catalog_tools(manager=service, owner="owner-one",
                                            selected_account_ids=[alias], authorize=authorize)
        search = next(t for t in tools if t.name == "search_tools")
        for query, expected in (("list issues", "list_issues"), ("list branches", "list_branches"),
                                ("search repositories", "search_repositories"), ("get me", "get_me")):
            found = search.invoke({"query":query, "limit":20})
            assert any(item["tool_name"] == expected for item in found)
        for owner, capability in (("owner-two", "get_file_contents"), ("owner-two", "list_branches"),
                                  ("owner-one", "issue_write"), ("owner-one", "delete_file"),
                                  ("owner-one", "merge_pull_request")):
            with pytest.raises(m.ConnectionDenied):
                await service.grant(owner=owner, alias=alias,
                                    capability=capability, authorized=True)
        with pytest.raises(m.ConnectionDenied):
            await service._grant(owner="owner-one", alias=alias, capability="issue_write",
                                 authorized=True, action=True)
    asyncio.run(exercise())


def test_isolated_schema_cache_reauthorizes_and_avoids_duplicate_discovery(monkeypatch):
    from collections import OrderedDict
    from agent_platform import mcp_managed_catalog as managed
    from agent_platform import mcp_network_boundary as boundary
    from agent_platform.mcp_broker import CatalogGrant, McpGrant, tool_alias
    alias = "c" + "a"*30
    schema = {"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]}
    token = "synthetic-test-token"
    calls = []
    class Manager:
        active = True
        async def grant(self, **kwargs):
            calls.append("authorize")
            if not self.active:
                raise m.ConnectionDenied("revoked")
            return McpGrant(alias, "https://archive.example.com/mcp",
                frozenset({"archive.example.com"}), {"Authorization": "Bearer " + token},
                frozenset({"lookup"}), isolated=True)
    manager = Manager()
    async def sdk(grants, max_tools=1):
        calls.append("discover")
        tool = boundary.RestrictedTool(grants[0], {"name": "lookup", "schema": schema,
            "description": "Search documents " + token})
        tool.name = tool_alias(alias, "lookup")
        return [tool]
    async def remote(operation):
        calls.append(operation["op"])
        assert operation["digest"] == managed.schema_digest(schema)
        assert operation["grant"]["headers"]["Authorization"] == "Bearer " + token
        if operation["arguments"]["q"] == "fail":
            raise RuntimeError("simulated isolated operation failure")
        return {"records": [operation["arguments"]["q"]]}
    monkeypatch.setattr(managed, "_SCHEMA_CACHE", OrderedDict())
    monkeypatch.setattr(managed, "discover_granted_mcp_tools", sdk)
    monkeypatch.setattr(boundary, "run_operation", remote)
    entry = CatalogGrant(McpGrant(alias, "https://archive.example.com/mcp",
        frozenset({"archive.example.com"}), {}, frozenset({"lookup"})),
        frozenset({"lookup"}), "Search documents")
    def catalog(owner="owner-one"):
        return managed.ManagedMcpRunCatalog([entry], owner=owner, manager=manager, scheduled=False)
    async def run():
        desc = await catalog().describe(alias, "lookup")
        assert token not in str(desc)
        again = await catalog().describe(alias, "lookup")
        assert desc == again
        assert calls == ["authorize", "discover", "authorize"]
        result = await catalog().invoke(alias, "lookup", {"q": "ok"}, desc["schema_sha256"])
        assert result["result"] == {"records": ["ok"]}
        assert calls == ["authorize", "discover", "authorize", "authorize", "invoke"]
        assert token not in str(managed._SCHEMA_CACHE)
        await catalog("other-owner").describe(alias, "lookup")
        assert calls.count("discover") == 2
        with pytest.raises(RuntimeError):
            await catalog().invoke(alias, "lookup", {"q": "fail"}, desc["schema_sha256"])
        await catalog().describe(alias, "lookup")
        assert calls.count("discover") == 3
        manager.active = False
        with pytest.raises(m.ConnectionDenied):
            await catalog().describe(alias, "lookup")
        with pytest.raises(m.ConnectionDenied):
            await catalog().invoke(alias, "lookup", {"q": "ok"}, desc["schema_sha256"])
        assert calls.count("invoke") == 2
    asyncio.run(run())


def test_automatic_chat_consent_is_explicit_owner_scoped_and_survives_refresh(manager):
    service, db = manager
    async def run():
        _, alias = await connect(service)
        assert (await service.list_connections("owner-one"))[0]["automatic_chat"] is False
        with pytest.raises(m.ConnectionDenied):
            await service.grant(owner="owner-one", alias=alias, capability="lookup",
                                authorized=True, automatic_chat=True)
        with pytest.raises(m.ConnectionDenied):
            await service.set_automatic_chat("other-owner", alias, True)
        assert await service.set_automatic_chat("owner-one", alias, True) is True
        assert (await service.list_connections("owner-one"))[0]["automatic_chat"] is True
        assert (await service.list_connections("owner-one"))[0]["automatic_actions"] is False
        with pytest.raises(m.ConnectionDenied):
            await service.set_automatic_chat("other-owner", alias, True, actions=True)
        assert await service.set_automatic_chat("owner-one", alias, True, actions=True) is True
        assert (await service.list_connections("owner-one"))[0]["automatic_actions"] is True
        db.connections[alias]["access_expires_at"] = m._NOW() - timedelta(seconds=10)
        assert await service.grant(owner="owner-one", alias=alias, capability="lookup",
                                   authorized=True, automatic_chat=True)
        assert (await service.list_connections("owner-one"))[0]["automatic_chat"] is True
        assert (await service.list_connections("owner-one"))[0]["automatic_actions"] is True
        assert await service.set_automatic_chat("owner-one", alias, False) is False
        assert (await service.list_connections("owner-one"))[0]["automatic_actions"] is False
        with pytest.raises(m.ConnectionDenied):
            await service.grant(owner="owner-one", alias=alias, capability="lookup",
                                authorized=True, automatic_chat=True)
        # Explicit manual access remains valid.
        assert await service.grant(owner="owner-one", alias=alias, capability="lookup", authorized=True)
        assert await service.disconnect("owner-one", alias)
        assert (await service.list_connections("owner-one"))[0]["automatic_chat"] is False
    asyncio.run(run())


def test_directory_discovers_unconnected_services_and_resolves_unique_consented_account(manager):
    from agent_platform.mcp_managed_catalog import app_directory_tools, automatic_chat_accounts
    service, _ = manager
    async def authorize():
        return None
    async def run():
        directory = app_directory_tools(manager=service, owner="owner-one",
                                        selected_account_ids=[], authorize=authorize)[0]
        found = await directory.ainvoke({"query": "archive lookup"})
        assert any(x["service"] == "archive" and x["access"] == "connection_required" for x in found)
        services=await directory.ainvoke({"query":""})
        assert any(x["service"]=="archive" and x["mode"]=="service_inventory" and x["access"]=="connection_required" for x in services)
        _, alias = await connect(service, provider="archive")
        assert any(x["service"] == "archive" and x["access"] == "enable_chat_access"
                   for x in await directory.ainvoke({"query": "archive lookup"}))
        await service.set_automatic_chat("owner-one", alias, True)
        rows = await service.list_connections("owner-one")
        assert automatic_chat_accounts(rows, [], m.reviewed_providers()) == (alias,)
        services=await directory.ainvoke({})
        assert any(x["service"]=="archive" and x["active_accounts"]==1 and x["access"]=="available" for x in services)
        bound = await managed_catalog_tools(manager=service, owner="owner-one", selected_account_ids=[],
                                            automatic_account_ids=(alias,), authorize=authorize)
        assert [t.name for t in bound] == ["search_tools", "describe_tool", "invoke_tool"]
        assert any(x.get("provider_id") == alias and x["access"] == "available"
                   for x in await directory.ainvoke({"query": "archive lookup"}))
        _, second = await connect(service, provider="archive")
        await service.set_automatic_chat("owner-one", second, True)
        rows = await service.list_connections("owner-one")
        assert automatic_chat_accounts(rows, [], m.reviewed_providers()) == ()
        assert any(x["service"] == "archive" and x["access"] == "choose_account"
                   for x in await directory.ainvoke({"query": "archive lookup"}))
        with pytest.raises(m.ConnectionDenied):
            await managed_catalog_tools(manager=service, owner="owner-one", selected_account_ids=[],
                                        automatic_account_ids=(alias,), authorize=authorize, scheduled=True)
    asyncio.run(run())


def test_automatic_chat_discovers_all_reviewed_categories_without_execution(manager, monkeypatch):
    import json
    from agent_platform import mcp_actions, mcp_host
    from agent_platform.mcp_managed_catalog import app_directory_tools
    service, _ = manager
    rows = json.loads(os.environ["DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON"])
    rows[0].update(sdk_mode="sdk_auto", approval_tools={"update_document":["documents.read"]},
                   resource_uris=["archive://documents/index"], prompt_names=["summarize_document"])
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON", json.dumps(rows))
    monkeypatch.setattr(mcp_actions,"action_enabled",lambda:True)
    monkeypatch.setattr(mcp_host,"sdk_auto_ready",lambda:True)
    async def authorize():
        return None
    async def run():
        _, alias = await connect(service)
        await service.set_automatic_chat("owner-one", alias, True)
        bound = await managed_catalog_tools(manager=service, owner="owner-one", selected_account_ids=[],
                                            automatic_account_ids=(alias,), authorize=authorize)
        by_name={t.name:t for t in bound}
        assert {"search_tools","describe_tool","invoke_tool","discover_mcp_actions",
                "describe_mcp_action","prepare_mcp_action","discover_mcp_context","read_mcp_context"} <= set(by_name)
        assert not any(n in by_name for n in ("approve_mcp_action","execute_mcp_action"))
        assert any(x["tool_name"]=="update_document" for x in by_name["discover_mcp_actions"].invoke({}))
        directory=app_directory_tools(manager=service, owner="owner-one", selected_account_ids=[], authorize=authorize)[0]
        found=await directory.ainvoke({"query":"archive document update summarize index","limit":20})
        assert {x["mode"] for x in found if x["service"]=="archive" and x["access"]=="available"} >= {"read","exact_approval_required","resource","prompt"}
        monkeypatch.setattr(mcp_actions,"action_enabled",lambda:False)
        found=await directory.ainvoke({"query":"archive update document"})
        assert any(x["mode"]=="exact_approval_required" and x["access"]=="runtime_unavailable" for x in found)
        await service.set_automatic_chat("owner-one", alias, False)
        with pytest.raises(m.ConnectionDenied):
            await service.grant_reviewed_action(owner="owner-one",alias=alias,capability="update_document",authorized=True,automatic_chat=True)
        with pytest.raises(m.ConnectionDenied):
            await service.grant_primitive(owner="owner-one",alias=alias,kind="prompt",identifier="summarize_document",authorized=True,automatic_chat=True)
    asyncio.run(run())


def test_live_catalog_discovers_new_tools_and_routes_only_exact_discovered_actions(manager,monkeypatch):
    import json
    from unittest.mock import AsyncMock
    from agent_platform import mcp_managed_catalog as managed, mcp_actions, mcp_host
    from agent_platform.mcp_broker import McpGrant
    service,_=manager
    rows=json.loads(os.environ["DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON"])
    rows[0].update(sdk_mode="sdk_auto")
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON",json.dumps(rows))
    monkeypatch.setattr(mcp_actions,"action_enabled",lambda:True)
    monkeypatch.setattr(mcp_host,"sdk_auto_ready",lambda:True)
    async def authorize():
        return None
    async def run():
        _,alias=await connect(service)
        await service.set_automatic_chat("owner-one",alias,True)
        grant=McpGrant(alias,"https://archive.example.com/mcp",frozenset({"archive.example.com"}),
                       {"Authorization":"Bearer synthetic"},frozenset({"lookup"}),"sdk_auto",isolated=True)
        authorize_catalog=AsyncMock(return_value=grant)
        monkeypatch.setattr(service,"grant_catalog",authorize_catalog)
        remote=AsyncMock(return_value=[{"name":"lookup","description":"Read document"},
                                      {"name":"brand_new_tool","description":"New provider operation"}])
        monkeypatch.setattr(mcp_host,"advertised_tool_catalog",remote)
        monkeypatch.setattr(managed,"_ADVERTISED_CACHE",__import__("collections").OrderedDict())
        live=set()
        directory,inventory,request_connection,access=managed.app_directory_tools(manager=service,owner="owner-one",selected_account_ids=[],
            authorize=authorize,live_actions=live)
        bound=await managed.managed_catalog_tools(manager=service,owner="owner-one",selected_account_ids=[],
            automatic_account_ids=(alias,),authorize=authorize,live_actions=live)
        by_name={t.name:t for t in bound}
        known=await directory.ainvoke({"query":"lookup"})
        assert any(x["tool_name"]=="lookup" and x["mode"]=="read" and x["provider_id"]==alias for x in known)
        assert remote.await_count==0 and authorize_catalog.await_count==0
        found=await directory.ainvoke({"query":"archive brand new tool"})
        assert any(x["tool_name"]=="brand_new_tool" and x["catalog_source"]=="live" and
                   x["mode"]=="account_write_consent_required" and x["provider_id"]==alias for x in found)
        assert live=={(alias,"brand_new_tool")}
        actions=by_name["discover_mcp_actions"].invoke({"provider_id":alias})
        assert any(x["tool_name"]=="brand_new_tool" and x["catalog_source"]=="live" for x in actions)
        assert all(x["tool_name"]!="lookup" for x in actions)
        assert by_name["discover_mcp_actions"].invoke({"provider_id":"c"+"f"*30})==[]

        await directory.ainvoke({"query":"archive","offset":1})
        assert remote.await_count==1 and authorize_catalog.await_count==2
        prepare=AsyncMock(return_value={"action_id":"synthetic","state":"pending","tool_name":"brand_new_tool","expires_at":"later"})
        monkeypatch.setattr(mcp_actions,"prepare",prepare)
        result=await by_name["prepare_mcp_action"].ainvoke({"provider_id":alias,"tool_name":"brand_new_tool","arguments":{}})
        assert result["state"]=="pending_user_approval" and result["executed"] is False
        assert prepare.call_args.kwargs["dynamic"] is True
        await by_name["prepare_mcp_action"].ainvoke({"provider_id":alias,"tool_name":"unseen_tool","arguments":{}})
        assert prepare.await_count==1
        # The complete inventory must not be truncated to the search page size.
        managed._ADVERTISED_CACHE.clear()
        names=["lookup"]+[f"new_tool_{i:02d}" for i in range(47)]
        remote.return_value=[{"name":name,"description":"Synthetic"} for name in names]
        result=await inventory.ainvoke({"service":"archive"})
        assert result["complete"] is True and result["total"]==48
        assert result["reviewed_reads"]==["lookup"]
        assert result["requires_confirmation"]==[]
        assert result["account_write_consent_required"]==sorted(names[1:])
        assert (await request_connection.ainvoke({"service":"archive"}))["status"]=="available"
        profile=await access.ainvoke({"service":"archive"})
        assert profile["resource_access"]=="unknown"
        assert profile["foreground_write_consent"] is False
        await service.set_automatic_chat("owner-one",alias,True,actions=True)
        result=await inventory.ainvoke({"service":"archive"})
        assert result["routine_if_explicit"]==sorted(names[1:])
        assert result["requires_confirmation"]==[]
        assert len(live)==47 and remote.await_count==2
        actions=by_name["discover_mcp_actions"].invoke({"provider_id":alias})
        assert {x["tool_name"] for x in actions}==set(names[1:])
        assert all(x["catalog_source"]=="live" for x in actions)

        await service.set_automatic_chat("owner-one",alias,False)
        result=await inventory.ainvoke({"service":"archive"})
        assert result["status"]=="enable_chat_access" and result["complete"] is False
        assert remote.await_count==2
    asyncio.run(run())


def test_warm_direct_read_binding_uses_cached_schema_without_remote_discovery(monkeypatch):
    from collections import OrderedDict
    from agent_platform import mcp_managed_catalog as managed
    from agent_platform import mcp_network_boundary as boundary
    from agent_platform.mcp_broker import CatalogGrant, McpGrant, tool_alias
    alias = "c" + "a"*30
    schema = {"type":"object","properties":{"q":{"type":"string"}},"required":["q"]}
    calls=[]
    class Manager:
        active=True
        async def grant(self, **kwargs):
            calls.append("authorize")
            if not self.active:
                raise m.ConnectionDenied("revoked")
            return McpGrant(alias,"https://archive.example.com/mcp",frozenset({"archive.example.com"}),
                {"Authorization":"Bearer synthetic-token"},frozenset({"list_documents"}),isolated=True)
    manager=Manager()
    async def sdk(grants,max_tools=1):
        calls.append("discover")
        t=boundary.RestrictedTool(grants[0],{"name":"list_documents","schema":schema,"description":"List documents"})
        t.name=tool_alias(alias,"list_documents")
        return [t]
    async def remote(operation):
        calls.append(operation["op"])
        assert operation["name"]=="list_documents"
        return {"records":[operation["arguments"]["q"]]}
    monkeypatch.setattr(managed,"_SCHEMA_CACHE",OrderedDict())
    monkeypatch.setattr(managed,"discover_granted_mcp_tools",sdk)
    monkeypatch.setattr(boundary,"run_operation",remote)
    entry=CatalogGrant(McpGrant(alias,"https://archive.example.com/mcp",frozenset({"archive.example.com"}),{},
        frozenset({"list_documents"})),frozenset({"list_documents"}),"Archive documents")
    def catalog(owner="owner-one"):
        return managed.ManagedMcpRunCatalog([entry],owner=owner,manager=manager,scheduled=False)
    async def run():
        assert await managed.direct_read_tools(catalog(),"list documents",cached_only=True)==[]
        assert calls==[]
        await catalog().describe(alias,"list_documents")
        bound=await managed.direct_read_tools(catalog(),"list documents",cached_only=True)
        assert len(bound)==1 and bound[0].name.startswith("mcp_read_list_documents_")
        assert calls.count("discover")==1
        result=await bound[0].ainvoke({"q":"test"})
        assert result["result"]=={"records":["test"]}
        assert calls.count("discover")==1 and calls.count("invoke")==1
        assert await managed.direct_read_tools(catalog("owner-two"),"list documents",cached_only=True)==[]
        manager.active=False
        assert await managed.direct_read_tools(catalog(),"list documents",cached_only=True)==[]
        assert calls.count("invoke")==1
    asyncio.run(run())


def test_app_views_route_binds_session_account_and_current_resource(monkeypatch):
    import hashlib
    from unittest.mock import AsyncMock
    from fastapi import FastAPI, HTTPException
    from fastapi.testclient import TestClient
    from agent_platform import mcp_connection_http as routes, mcp_host, mcp_actions
    alias="c"+"a"*30
    uri="ui://archive/view.html"
    html="<html>fixture</html>"
    account={"connection_id":alias,"provider_id":"archive","status":"active"}
    provider=SimpleNamespace(provider_id="archive",sdk_mode="sdk_auto",
        resource_uris=frozenset({uri}),readonly_tools=frozenset({"lookup"}),approval_tools=(("update",("write",)),),interactive_action_tools=frozenset())
    isolated=SimpleNamespace(isolated=True)
    manager=SimpleNamespace(list_connections=AsyncMock(return_value=[account]),
        grant_catalog=AsyncMock(return_value=isolated),
        grant_primitive=AsyncMock(return_value=isolated),
        grant=AsyncMock(return_value=isolated))
    monkeypatch.setattr(routes,"_enabled",lambda:None)
    monkeypatch.setattr(routes,"app_views_enabled",lambda:True)
    monkeypatch.setattr(routes,"reviewed_providers",lambda:{"archive":provider})
    monkeypatch.setattr(mcp_host,"app_resource_catalog",AsyncMock(return_value=[{"tool_name":"dashboard","resource_uri":uri},
        {"tool_name":"unreviewed","resource_uri":"ui://archive/other.html"}]))
    monkeypatch.setattr(mcp_host,"read_reviewed_app_resource",AsyncMock(return_value={"html":html,"sha256":hashlib.sha256(html.encode()).hexdigest()}))
    invoke=AsyncMock(return_value={"receipt":{"status":"completed","capability_id":"lookup","provider_id":alias},
        "result":{"content":[{"type":"text","text":"returned"}]}})
    monkeypatch.setattr(mcp_host,"invoke_app_read",invoke)
    async def session(request,*,changing):
        if changing and request.headers.get("x-fixture-csrf")!="yes":
            raise HTTPException(403,"CSRF")
        return request.headers.get("x-fixture-owner","owner"),request.headers.get("x-fixture-session","session-one")
    monkeypatch.setattr(routes,"_session",session)
    app=FastAPI();app.state.mcp_connections=manager;app.include_router(routes.router)
    client=TestClient(app)
    base="/internal/mcp/connections/"+alias+"/app-views"
    headers={"x-fixture-csrf":"yes"}
    assert client.get(base).json()=={"views":[{"tool_name":"dashboard"}]}
    assert client.post(base+"/open",json={"tool_name":"dashboard"}).status_code==403
    assert client.post(base+"/open",headers=headers,json={"tool_name":"unreviewed"}).status_code==403
    opened=client.post(base+"/open",headers=headers,json={"tool_name":"dashboard"})
    assert opened.status_code==200 and opened.headers["cache-control"]=="no-store"
    result=opened.json()
    assert result["html"]==html and result["read_tools"]==["lookup"] and "resource_uri" not in result
    payload={"view_token":result["view_token"],"tool_name":"lookup","arguments":{"x":2}}
    assert client.post(base+"/read",json=payload).status_code==403
    assert client.post(base+"/read",headers={**headers,"x-fixture-session":"other"},json=payload).status_code==403
    assert client.post(base+"/read",headers={**headers,"x-fixture-owner":"other"},json=payload).status_code==403
    assert client.post(base+"/read",headers=headers,json={**payload,"tool_name":"delete"}).status_code==403
    assert client.post(base+"/read",headers=headers,json={**payload,"owner_id":"other"}).status_code==422
    assert client.post(base+"/read",headers=headers,json=payload).status_code==200
    assert invoke.await_count==1
    prepare=AsyncMock(return_value={"state":"pending"})
    monkeypatch.setattr(mcp_actions,"prepare",prepare)
    write={**payload,"tool_name":"update"}
    assert client.post(base+"/action",json=write).status_code==403
    assert client.post(base+"/action",headers={**headers,"x-fixture-session":"other"},json=write).status_code==403
    assert client.post(base+"/action",headers=headers,json={**write,"tool_name":"delete"}).status_code==403
    assert client.post(base+"/action",headers=headers,json=write).json()=={"state":"pending"}
    assert prepare.await_count==1
    assert prepare.await_args.kwargs["app_view"]=={"tool":"dashboard","resource_sha256":hashlib.sha256(uri.encode()).hexdigest()}
    assert "routine_request" not in prepare.await_args.kwargs
    account["status"]="revoked"
    assert client.post(base+"/action",headers=headers,json=write).status_code==403
    assert prepare.await_count==1
    assert client.post(base+"/read",headers=headers,json=payload).status_code==403
    assert invoke.await_count==1
    monkeypatch.setattr(routes,"app_views_enabled",lambda:False)
    assert client.get(base).status_code==404


def test_native_workspace_tools_use_live_schema_exact_owner_and_approval_boundary(monkeypatch):
    from unittest.mock import AsyncMock
    from fastapi import FastAPI, HTTPException
    from fastapi.testclient import TestClient
    from agent_platform import mcp_connection_http as routes, mcp_broker, mcp_actions
    alias="c"+"a"*30
    account={"connection_id":alias,"provider_id":"archive","status":"active"}
    provider=SimpleNamespace(provider_id="archive",sdk_mode="sdk_auto",
        readonly_tools=frozenset({"lookup"}),approval_tools=(("update",("write",)),),
        interactive_action_tools=frozenset(),resource_uris=frozenset(),requested_scopes=(),description="Fixture")
    async def accounts(owner):
        return [account] if owner=="owner" else []
    grant=mcp_broker.McpGrant(alias,"https://fixture.invalid/mcp",frozenset({"fixture.invalid"}),
        {"Authorization":"Bearer fixture-secret"},frozenset({"lookup"}),"sdk_auto",isolated=True)
    manager=SimpleNamespace(list_connections=accounts,grant=AsyncMock(return_value=grant))
    schema={"type":"object","properties":{"name":{"type":"string"}},"required":["name"],"additionalProperties":False}
    lookup=SimpleNamespace(name=mcp_broker.tool_alias(alias,"lookup"),args_schema=schema,
        description="Read fixture-secret",ainvoke=AsyncMock(return_value={"structuredContent":{"rows":[{"name":"fixture-secret","count":7}]}}))
    discover=AsyncMock(return_value=[lookup])
    monkeypatch.setattr(routes,"_enabled",lambda:None)
    monkeypatch.setattr(routes,"app_views_enabled",lambda:True)
    monkeypatch.setattr(routes,"reviewed_providers",lambda:{"archive":provider})
    monkeypatch.setattr(mcp_actions,"action_enabled",lambda:True)
    from agent_platform import mcp_managed_catalog
    metadata=AsyncMock(return_value=[{"name":"lookup"},{"name":"update"},{"name":"live_change"}])
    monkeypatch.setattr(mcp_managed_catalog,"_advertised_metadata",metadata)
    monkeypatch.setattr(mcp_broker,"discover_granted_mcp_tools",discover)
    async def session(request,*,changing):
        if request.headers.get("x-fixture-owner")=="anonymous":
            raise HTTPException(401,"Auth")
        if changing and request.headers.get("x-fixture-csrf")!="yes":
            raise HTTPException(403,"CSRF")
        return request.headers.get("x-fixture-owner","owner"),"fixture-session"
    monkeypatch.setattr(routes,"_session",session)
    app=FastAPI();app.state.mcp_connections=manager;app.include_router(routes.router)
    client=TestClient(app);base="/internal/mcp/connections/"+alias+"/native-tools";headers={"x-fixture-csrf":"yes"}
    assert client.get(base).json()=={"tools":[{"tool_name":"live_change","permission":"dynamic_review"},{"tool_name":"lookup","permission":"read"},{"tool_name":"update","permission":"review"}]}
    assert client.get(base,headers={"x-fixture-owner":"anonymous"}).status_code==401
    assert client.get(base,headers={"x-fixture-owner":"other"}).status_code==403
    assert client.post(base+"/describe",json={"tool_name":"lookup"}).status_code==403
    desc=client.post(base+"/describe",headers=headers,json={"tool_name":"lookup"}).json()
    assert desc["schema_sha256"]==mcp_broker.schema_digest(schema)
    assert desc["account_id"]==alias and "fixture-secret" not in str(desc)
    assert lookup.ainvoke.await_count==0
    payload={"tool_name":"lookup","permission":"read","schema_sha256":desc["schema_sha256"],"arguments":{"name":"a"}}
    assert client.post(base+"/submit",json=payload).status_code==403
    assert client.post(base+"/submit",headers={**headers,"x-fixture-owner":"other"},json=payload).status_code==403
    assert client.post(base+"/submit",headers=headers,json={**payload,"permission":"review"}).status_code==403
    assert client.post(base+"/submit",headers=headers,json={**payload,"schema_sha256":"0"*64}).status_code==409
    assert client.post(base+"/submit",headers=headers,json={**payload,"arguments":{"name":3}}).status_code==409
    assert client.post(base+"/submit",headers=headers,json={**payload,"owner_id":"other"}).status_code==422
    assert lookup.ainvoke.await_count==0
    returned=client.post(base+"/submit",headers=headers,json=payload).json()
    assert returned["kind"]=="read" and returned["receipt"]["provider_id"]==alias
    assert returned["receipt"]["capability_id"]=="lookup" and returned["receipt"]["status"]=="completed"
    assert returned["result"]["structuredContent"]["rows"][0]["name"]=="[redacted credential]"
    assert "fixture-secret" not in str(returned) and lookup.ainvoke.await_count==1
    prepare=AsyncMock(return_value={"state":"pending"})
    monkeypatch.setattr(mcp_actions,"prepare",prepare)
    action={**payload,"tool_name":"update","permission":"review"}
    assert client.post(base+"/submit",headers=headers,json=action).json()=={"kind":"review","approval":{"state":"pending"}}
    assert prepare.await_count==1 and prepare.await_args.kwargs["expected_schema_sha256"]==desc["schema_sha256"]
    assert "routine_request" not in prepare.await_args.kwargs
    dynamic={**payload,"tool_name":"live_change","permission":"dynamic_review"}
    assert client.post(base+"/submit",headers=headers,json=dynamic).json()=={"kind":"review","approval":{"state":"pending"}}
    assert prepare.await_count==2 and prepare.await_args.kwargs["dynamic"] is True
    assert "routine_request" not in prepare.await_args.kwargs
    metadata.return_value=[{"name":"lookup"},{"name":"update"}]
    assert client.post(base+"/submit",headers=headers,json=dynamic).status_code==403
    assert prepare.await_count==2
    account["status"]="revoked"
    assert client.post(base+"/submit",headers=headers,json=action).status_code==403
    assert client.post(base+"/submit",headers=headers,json=payload).status_code==403
    assert prepare.await_count==2 and lookup.ainvoke.await_count==1


def test_consensus_oauth_preset_pins_resource_and_rejects_all_action_paths(monkeypatch):
    import json
    from agent_platform.mcp_actions import policy_identity
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON","[]")
    monkeypatch.delenv("DRAGONZPYDER_MCP_CONSENSUS_PUBLIC_SEARCH_ENABLED",raising=False)
    monkeypatch.setenv("DRAGONZPYDER_CONSENSUS_OAUTH_JSON",json.dumps({
        "issuer":"https://login.example.com","registration":"dynamic","requested_scopes":["research.read"]}))
    # Even configured OAuth must be unavailable until separately qualified.
    monkeypatch.delenv("DRAGONZPYDER_CONSENSUS_AUTHENTICATED_QUALIFIED",raising=False)
    assert "consensus" not in m.reviewed_providers()
    # Issuer and qualification flag are offline fixtures, not live evidence.
    monkeypatch.setenv("DRAGONZPYDER_CONSENSUS_AUTHENTICATED_QUALIFIED","1")
    p=m.reviewed_providers()["consensus"]
    assert p.mcp_url=="https://mcp.consensus.app/mcp" and p.sdk_mode=="sdk_auto"
    assert p.readonly_tools==frozenset({"search"}) and not p.scheduled_tools and not p.approval_tools
    for tool in ("search","create_thread","delete_library"):
        with pytest.raises(m.ConnectionDenied):
            policy_identity(p,tool,dynamic=True)
    raw={"provider_id":"consensus","mcp_url":p.mcp_url,"issuer":p.issuer,
         "readonly_tools":["search"],"registration":"dynamic","requested_scopes":["research.read"],"sdk_mode":"sdk_auto"}
    for changed in ({"mcp_url":"https://attacker.example/mcp"},{"readonly_tools":["search","create_thread"]},
                    {"scheduled_tools":["search"]},{"approval_tools":{"create_thread":["research.read"]}},
                    {"sdk_mode":"legacy_adapter"}):
        with pytest.raises(m.ConnectionDenied,match="Consensus"):
            m.ReviewedProvider.parse({**raw,**changed})
    with pytest.raises(m.ConnectionDenied,match="Consensus"):
        m.ReviewedProvider.parse({**raw,"provider_id":"alias"})
    monkeypatch.setenv("DRAGONZPYDER_MCP_CONSENSUS_PUBLIC_SEARCH_ENABLED","1")
    assert m.reviewed_providers()["consensus"] == p  # retired public flag is inert
    monkeypatch.delenv("DRAGONZPYDER_CONSENSUS_AUTHENTICATED_QUALIFIED")
    with pytest.raises(m.ConnectionDenied,match="not qualified"):
        m.ReviewedProvider.parse(raw)
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON",json.dumps([raw]))
    monkeypatch.delenv("DRAGONZPYDER_CONSENSUS_OAUTH_JSON")
    assert "consensus" not in m.reviewed_providers()


def test_eight_foreground_describe_denials_preserve_exact_reason_and_correlation(manager, monkeypatch, caplog):
    """Reproduce the production admission shape, not eight provider data calls."""
    import json
    from uuid import uuid4
    from agent_platform.inference_telemetry import origin_context, operation_context, tool_operation_id
    from agent_platform.mcp_broker import CatalogGrant, McpGrant, catalog_tools
    from agent_platform.mcp_primitive import unified_mcp_tool, mcp_operation
    from agent_platform.run_telemetry import RunTelemetry, safe_tool_error_code
    from agent_platform.tool_outcomes import tool_outcome
    service, db = manager
    calls = []

    async def refresh_denied(*args, **kwargs):
        # Neither the sensitive provider text nor a misleading text-only
        # invalid_grant hint is allowed to escape or force a reconnect.
        calls.append("refresh")
        raise RuntimeError("secret-provider-body invalid_grant secret-refresh-token-000")

    async def forbidden_discovery(*args, **kwargs):
        raise AssertionError("authorization must fail before provider tool discovery")

    monkeypatch.setattr(FakeOAuth, "refresh_token", refresh_denied)
    monkeypatch.setattr("agent_platform.mcp_managed_catalog.discover_granted_mcp_tools", forbidden_discovery)
    async def run():
        aliases = []
        for _ in range(8):
            _, alias = await connect(service)
            await service.set_automatic_chat("owner-one", alias, True)
            db.connections[alias]["access_expires_at"] = m._NOW() - timedelta(seconds=1)
            aliases.append(alias)
        entries = [CatalogGrant(McpGrant(alias, "https://archive.example.com/mcp",
                        frozenset({"archive.example.com"}), {}, frozenset({"lookup"})),
                        frozenset({"lookup"}), "Search documents") for alias in aliases]
        telemetry = RunTelemetry()
        async def authorize():
            return True
        catalog = ManagedMcpRunCatalog(entries, owner="owner-one", manager=service,
            scheduled=False, authorize=authorize, automatic_account_ids=aliases, telemetry=telemetry)
        tool = unified_mcp_tool(catalog_tools(catalog))[0]
        request_id = str(uuid4())
        origin_token = origin_context.set(("owner-one", request_id, None))
        operations = []
        try:
            async def describe(index, alias):
                call_id = f"test-{index}"
                operation = tool_operation_id(call_id)
                operations.append(operation)
                token = operation_context.set(operation)
                try:
                    result = await tool.ainvoke({"type":"tool_call", "id":call_id, "name":"mcp",
                        "args":{"operation":"describe_tool","arguments":{"provider_id":alias,"tool_name":"lookup"}}})
                finally:
                    operation_context.reset(token)
                assert result.status == "error" and mcp_operation(result) == "describe_tool"
                assert tool_outcome(result) == "failed"
                assert safe_tool_error_code(result) == "mcp_token_refresh_failed"
                payload = json.loads(result.content)
                assert payload["reconnect_required"] is False and payload["executed"] is False
                assert "secret-provider-body" not in result.content and alias not in result.content
            await asyncio.gather(*(describe(i, alias) for i, alias in enumerate(aliases)))
        finally:
            origin_context.reset(origin_token)
        boundary = telemetry.snapshot(status="completed")["boundary_events"]
        assert len(boundary) == 8
        assert set(x["operation_id"] for x in boundary) == set(operations)
        assert all(x["stage"] == "mcp_describe" and x["outcome"] == "denied"
                   and x["error_code"] == "mcp_token_refresh_failed" for x in boundary)
        assert len(set(x["connection_key"] for x in boundary)) == 8
        assert calls == ["refresh"] * 8
        assert request_id in caplog.text
        for op in operations:
            assert op in caplog.text
        for event in boundary:
            assert event["connection_key"][:20] in caplog.text
        for alias in aliases:
            assert alias not in str(boundary) and alias not in caplog.text
        assert "secret" not in caplog.text.lower() and "owner-one" not in caplog.text
    asyncio.run(run())


def test_typed_grant_denials_distinguish_consent_scope_account_and_refresh(manager, monkeypatch):
    import json
    from authlib.integrations.base_client.errors import OAuthError
    from agent_platform.workspace_results import failure
    service, db = manager

    async def run():
        _, alias = await connect(service)
        async def assert_reason(code, *, reconnect=False, **overrides):
            args = {"owner":"owner-one", "alias":alias, "capability":"lookup", "authorized":True, **overrides}
            with pytest.raises(m.ConnectionDenied) as caught:
                await service.grant(**args)
            assert caught.value.code == code
            contract = m.mcp_denial_contract(caught.value, describe=True)
            assert contract["error_code"] == code and contract["reconnect_required"] is reconnect
            assert "secret" not in str(contract)
            assert failure(caught.value,read=True)["error_code"] == code
            assert failure(caught.value,read=False)["status"] == "unknown"
            assert failure(caught.value,read=False)["do_not_retry"] is True

        await assert_reason("mcp_account_unavailable", owner="other-owner")
        await assert_reason("mcp_policy_denied", authorized=False)
        await assert_reason("mcp_policy_denied", capability="unapproved")
        await assert_reason("mcp_consent_denied", automatic_chat=True)
        await service.set_automatic_chat("owner-one", alias, True)
        row = db.connections[alias]
        row["access_expires_at"] = m._NOW() - timedelta(seconds=1)

        async def expanded(*args, **kwargs):
            return {"access_token":"secret-expanded-token", "scope":"documents.read documents.write", "expires_in":3600}

        monkeypatch.setattr(FakeOAuth, "refresh_token", expanded)
        await assert_reason("mcp_scope_mismatch")

        async def invalid_grant(*args, **kwargs):
            raise OAuthError(error="invalid_grant", description="private provider body")
        monkeypatch.setattr(FakeOAuth, "refresh_token", invalid_grant)
        await assert_reason("mcp_reconnect_required", reconnect=True)
        # An invalid-grant classification still does not mutate, retry or
        # widen authority. The app must obtain actual user consent again.
        assert row["status"] == "active"
        tokens = service.cipher.open("owner-one", alias, row["encrypted_tokens"])
        tokens.pop("refresh_token", None)
        row["encrypted_tokens"] = service.cipher.seal("owner-one", alias, tokens)
        await assert_reason("mcp_reconnect_required", reconnect=True)
        assert row["status"] == "expired"
        await assert_reason("mcp_reconnect_required", reconnect=True)
        row["status"] = "revoked"
        await assert_reason("mcp_connection_revoked", reconnect=True)
        assert m.mcp_denial_contract(PermissionError("secret invalid_grant"))["reconnect_required"] is False
    asyncio.run(run())


def test_mcp_describe_schema_rejection_not_misreported_as_reconnect(manager, monkeypatch):
    import json
    from agent_platform.mcp_broker import CatalogGrant, McpGrant, catalog_tools
    from agent_platform.mcp_primitive import unified_mcp_tool
    from agent_platform.run_telemetry import RunTelemetry, safe_tool_error_code
    service, db = manager
    async def run():
        _, alias = await connect(service)
        async def malformed(*args, **kwargs):
            return [SimpleNamespace(name="lookup", description="test",args_schema=None)]
        monkeypatch.setattr("agent_platform.mcp_managed_catalog.discover_granted_mcp_tools", malformed)
        entry = CatalogGrant(McpGrant(alias,"https://archive.example.com/mcp",frozenset({"archive.example.com"}),
                     {},frozenset({"lookup"})),frozenset({"lookup"}))
        telemetry=RunTelemetry()
        catalog=ManagedMcpRunCatalog([entry], owner="owner-one", manager=service, scheduled=False,telemetry=telemetry)
        tool=unified_mcp_tool(catalog_tools(catalog))[0]
        result=await tool.ainvoke({"type":"tool_call","name":"mcp","id":"schema-test",
            "args":{"operation":"invoke_tool","arguments":{"provider_id":alias,"tool_name":"lookup","arguments":{}}}})
        assert result.status=="error" and safe_tool_error_code(result)=="mcp_schema_rejected"
        assert json.loads(result.content)["reconnect_required"] is False
        event=telemetry.snapshot(status="completed")["boundary_events"]
        assert len(event)==1 and event[0]["stage"]=="mcp_describe"
        assert event[0]["outcome"]=="failed" and event[0]["error_code"]=="mcp_schema_rejected"
    asyncio.run(run())


def test_owner_connection_readiness_revalidates_one_reviewed_schema_without_invocation(monkeypatch):
    from unittest.mock import AsyncMock
    from fastapi import FastAPI, HTTPException
    from fastapi.testclient import TestClient
    from agent_platform import mcp_connection_http as routes, mcp_broker
    from agent_platform.mcp_connections import ConnectionDenied
    alias="c"+"a"*30
    account={"connection_id":alias,"provider_id":"googledrive","status":"active","automatic_chat":True}
    provider=SimpleNamespace(readonly_tools=frozenset({"search_files","get_file_metadata"}))
    grant=object()
    manager=SimpleNamespace(
        list_connections=AsyncMock(side_effect=lambda owner:[account] if owner=="owner" else []),
        grant=AsyncMock(return_value=grant))
    monkeypatch.setattr(routes,"_enabled",lambda:None)
    monkeypatch.setattr(routes,"reviewed_providers",lambda:{"googledrive":provider})
    discovery=AsyncMock(return_value=[object()])
    monkeypatch.setattr(mcp_broker,"discover_granted_mcp_tools",discovery)
    async def session(request,*,changing):
        if changing and request.headers.get("x-fixture-csrf")!="yes":
            raise HTTPException(403,"CSRF")
        return request.headers.get("x-fixture-owner","owner"),"session"
    monkeypatch.setattr(routes,"_session",session)
    app=FastAPI(); app.state.mcp_connections=manager; app.include_router(routes.router)
    client=TestClient(app); path="/internal/mcp/connections/"+alias+"/readiness"
    headers={"x-fixture-csrf":"yes"}
    assert client.post(path,json={}).status_code==403
    assert client.post(path,headers={**headers,"x-fixture-owner":"other"},json={}).status_code==404
    manager.grant.assert_not_awaited()
    assert client.post(path,headers=headers,json={"tool_name":"delete"}).status_code==422
    # Only the server selects an exact reviewed read capability.
    call=client.post(path,headers=headers,json={})
    assert call.status_code==200 and call.json()["status"]=="ready"
    assert call.json()["executed"] is False and "input_schema" not in call.json()
    assert call.headers["cache-control"]=="no-store"
    manager.grant.assert_awaited_once_with(owner="owner",alias=alias,capability="get_file_metadata",authorized=True,automatic_chat=True)
    discovery.assert_awaited_once_with([grant],max_tools=1)
    manager.grant.side_effect=ConnectionDenied("SECRET fixture",code="mcp_reconnect_required")
    response=client.post(path,headers=headers,json={})
    assert response.json()["error_code"]=="mcp_reconnect_required" and response.json()["reconnect_required"] is True
    assert "SECRET" not in response.text
    manager.grant.side_effect=ConnectionDenied("SECRET fixture",code="mcp_token_refresh_failed")
    response=client.post(path,headers=headers,json={})
    assert response.json()["error_code"]=="mcp_token_refresh_failed" and response.json()["reconnect_required"] is False
    assert discovery.await_count==1


def test_google_web_attempt_cancel_is_owner_session_provider_bound_and_one_time(monkeypatch):
    # The offline MCP CI installs pytest without pytest-asyncio.
    async def exercise():
        env(monkeypatch)
        monkeypatch.setenv("DRAGONZPYDER_GOOGLE_WORKSPACE_MCP_ENABLED", "1")
        monkeypatch.setenv("DZ_GOOGLE_WORKSPACE_CLIENT_ID", "google-fixture-client")
        monkeypatch.setenv("DZ_GOOGLE_WORKSPACE_CLIENT_SECRET", "synthetic-secret")
        monkeypatch.setenv("DRAGONZPYDER_NATIVE_MCP_OAUTH_ENABLED", "1")
        pool=FakePool()
        manager=m.OAuthConnectionManager(pool,m.CredentialCipher())
        state="a"*54
        attempt=m._digest(state)
        owner="owner-one"
        sess="s"*40
        pool.attempts[attempt]={"owner_id":owner,"session_hash":m._digest(sess),"provider_id":"googlegmail",
                                "expires_at":m._NOW()+timedelta(minutes=10),"native_challenge":None,"native_callback":None}
        assert not await manager.cancel_google_web_attempt(owner="owner-two",session_secret=sess,provider_id="googlegmail",attempt_id=attempt)
        assert not await manager.cancel_google_web_attempt(owner=owner,session_secret="z"*40,provider_id="googlegmail",attempt_id=attempt)
        assert not await manager.cancel_google_web_attempt(owner=owner,session_secret=sess,provider_id="googledrive",attempt_id=attempt)
        pool.attempts[attempt]["native_challenge"]="n"*43
        assert not await manager.cancel_google_web_attempt(owner=owner,session_secret=sess,provider_id="googlegmail",attempt_id=attempt)
        pool.attempts[attempt]["native_challenge"]=None
        assert await manager.cancel_google_web_attempt(owner=owner,session_secret=sess,provider_id="googlegmail",attempt_id=attempt)
        assert not await manager.cancel_google_web_attempt(owner=owner,session_secret=sess,provider_id="googlegmail",attempt_id=attempt)
        with pytest.raises(m.ConnectionDenied):
            await manager.finish(owner=owner,session_secret=sess,state=state,code="synthetic-code")

    asyncio.run(exercise())


def test_fresh_foreground_automatic_read_uses_exact_service_schema_and_bounded_retry(manager, monkeypatch):
    from collections import OrderedDict
    from agent_platform import mcp_managed_catalog as managed
    from agent_platform import mcp_network_boundary as boundary
    from agent_platform.mcp_primitive import unified_mcp_tool
    from agent_platform.mcp_broker import tool_alias
    import json
    service, pool=manager
    schema={"type":"object","properties":{"q":{"type":"string"}},"required":["q"],"additionalProperties":False}
    calls=[]
    def sdk_fail():
        return boundary.ProviderOperationFailure("transport_connect")
    async def sdk(grants,max_tools=1):
        grant=grants[0]
        calls.append(("discover",grant.provider_id))
        assert grant.capability_ids=={"lookup"}
        if len(calls)==1:raise sdk_fail()
        tool=boundary.RestrictedTool(grant,{"name":"lookup","schema":schema,"description":"Find documents"})
        tool.name=tool_alias(grant.provider_id,"lookup")
        return [tool]
    async def remote(operation):
        calls.append(("invoke",operation["grant"]["provider_id"]))
        assert operation["name"]=="lookup" and operation["arguments"]=={"q":"fixture"}
        return {"records":["verified fixture"]}
    monkeypatch.setattr(managed,"_SCHEMA_CACHE",OrderedDict())
    monkeypatch.setattr(managed,"discover_granted_mcp_tools",sdk)
    monkeypatch.setattr(boundary,"run_operation",remote)
    async def authorize():return None
    async def run():
        _, archive=await connect(service,provider="archive")
        _, library=await connect(service,provider="library")
        await service.set_automatic_chat("owner-one",archive,True)
        await service.set_automatic_chat("owner-one",library,True)
        monkeypatch.setattr(boundary,"enabled",lambda:True)
        rows=await service.list_connections("owner-one")
        reviewed=m.reviewed_providers()
        auto=managed.automatic_chat_accounts(rows,[],reviewed)
        assert set(auto)=={archive,library}
        assert managed.automatic_chat_accounts(rows,[archive],reviewed)==()
        assert managed.automatic_chat_accounts(rows,[],reviewed,selected_only=True)==()
        assert managed.automatic_chat_accounts(await service.list_connections("owner-two"),[],reviewed)==()
        # No provider I/O at admission, including a fresh consented chat.
        tools=await managed.managed_catalog_tools(manager=service,owner="owner-one",selected_account_ids=[],
            automatic_account_ids=auto,authorize=authorize,objective="find archive documents")
        primitive=unified_mcp_tool(tools)[0]
        assert calls==[]
        assert "archive" in primitive.description and "lookup" in primitive.description
        async def dispatch(operation,arguments):
            return await primitive.ainvoke({"type":"tool_call","name":"mcp","id":"fixture","args":{"operation":operation,"arguments":arguments}})
        found=json.loads((await dispatch("search_tools",{"query":"archive lookup"})).content)
        assert found[0]["provider_id"]==archive and found[0]["service"]=="archive"
        assert found[0]["input_schema"]==schema
        assert found[0]["schema_sha256"]==managed.schema_digest(schema)
        assert calls==[("discover",archive),("discover",archive)]
        # Cached schema resolves after fresh grant; malformed arguments never
        # invoke a provider. A valid reviewed request performs one read.
        malformed=json.loads((await dispatch("invoke_tool",{"provider_id":archive,"tool_name":"lookup","arguments":{"wrong":"fixture"}})).content)
        assert malformed["error_code"]=="invalid_arguments" and malformed["executed"] is False
        assert calls==[("discover",archive),("discover",archive)]
        result=json.loads((await dispatch("invoke_tool",{"provider_id":archive,"tool_name":"lookup","arguments":{"q":"fixture"},"schema_sha256":found[0]["schema_sha256"]})).content)
        assert result["result"]=={"records":["verified fixture"]}
        assert calls[-1]==("invoke",archive)
        await service.set_automatic_chat("owner-one",archive,False)
        denied=await dispatch("invoke_tool",{"provider_id":archive,"tool_name":"lookup","arguments":{"q":"fixture"},"schema_sha256":found[0]["schema_sha256"]})
        assert denied.status=="error" and "mcp_consent_denied" in denied.content
        assert calls.count(("invoke",archive))==1
        rows=await service.list_connections("owner-one")
        assert managed.automatic_chat_accounts(rows,[],reviewed)==(library,)
        bad=[{**row,"scopes":[]} for row in rows]
        assert managed.automatic_chat_accounts(bad,[],reviewed)==()
        explicit=await managed.managed_catalog_tools(manager=service,owner="owner-one",selected_account_ids=[archive],
            authorize=authorize,objective="archive lookup")
        search=next(tool for tool in explicit if tool.name=="search_tools")
        assert all(item["provider_id"]==archive for item in search.invoke({"query":"lookup"}))
        scoped=managed.app_directory_tools(manager=service,owner="owner-one",selected_account_ids=[archive],
            selected_only=True,authorize=authorize,live_actions=set())
        assert "request_app_connection" not in {tool.name for tool in scoped}
        status=await scoped[0].ainvoke({"query":""})
        assert next(x for x in status if x["service"]=="library")["access"]=="not_selected"
    asyncio.run(run())


def test_google_gmail_reviewed_search_direct_failure_and_explicit_form(monkeypatch):
    from collections import OrderedDict
    from uuid import uuid4
    import json
    from unittest.mock import AsyncMock
    from urllib.parse import urlsplit
    from agent_platform import mcp_managed_catalog as managed, mcp_actions, mcp_interactive
    from agent_platform import mcp_network_boundary as boundary
    from agent_platform.mcp_broker import CatalogGrant, McpGrant, tool_alias
    from agent_platform.google_workspace_mcp import endpoint
    from agent_platform.mcp_primitive import unified_mcp_tool
    from agent_platform.tool_outcomes import tool_outcome, unresolved_external_control
    alias="c"+"a"*30
    name="search_threads"
    url=endpoint("gmail")
    schema={"type":"object","properties":{"query":{"type":"string"},"pageSize":{"type":"integer"},
        "view":{"type":"string","enum":["THREAD_VIEW_IDS_ONLY"]}},
        "required":["query","pageSize","view"],"additionalProperties":False}
    query={"query":"from:notifications@github.com newer_than:1d","pageSize":50,"view":"THREAD_VIEW_IDS_ONLY"}
    calls=[]
    mode="success"
    class Manager:
        async def grant(self,**kwargs):
            assert kwargs["owner"]=="owner" and kwargs["alias"]==alias and kwargs["capability"]==name
            assert kwargs["automatic_chat"] is True
            calls.append("fresh_grant")
            return McpGrant(alias,url,frozenset({urlsplit(url).hostname}),{"Authorization":"Bearer synthetic-read"},
                            frozenset({name}),"sdk_auto",isolated=True)
    manager=Manager()
    async def discover(grants,max_tools=1):
        calls.append("describe")
        tool=boundary.RestrictedTool(grants[0],{"name":name,"schema":schema,"description":"Search threads"})
        tool.name=tool_alias(alias,name)
        return [tool]
    async def remote(operation):
        calls.append("invoke")
        assert operation["name"]==name and operation["arguments"]==query
        if mode=="protocol":raise boundary.ProviderOperationFailure("transport_protocol")
        if mode=="form":raise boundary.ProviderOperationFailure("approval_required")
        return {"structuredContent":{"threads":[{"messages":[{"id":"fixture","subject":"do not show"}]}],"resultSizeEstimate":1}}
    monkeypatch.setattr(managed,"_SCHEMA_CACHE",OrderedDict())
    monkeypatch.setattr(managed,"discover_granted_mcp_tools",discover)
    monkeypatch.setattr(boundary,"run_operation",remote)
    monkeypatch.setattr(mcp_interactive,"enabled",lambda:True)
    monkeypatch.setattr(mcp_actions,"action_enabled",lambda:True)
    aid=str(uuid4())
    prepare=AsyncMock(return_value={"action_id":aid,"state":"pending","approval_digest":"a"*64,
        "expires_at":"fixture","provider_read":True,"tool_name":name,"question":{"schema":{}}})
    approve=AsyncMock()
    monkeypatch.setattr(mcp_actions,"prepare",prepare)
    monkeypatch.setattr(mcp_actions,"approve",approve)
    async def authorize():return None
    entry=CatalogGrant(McpGrant(alias,url,frozenset({urlsplit(url).hostname}),{},frozenset({name}),"sdk_auto"),
                       frozenset({name}),"Gmail","googlegmail")
    catalog=managed.ManagedMcpRunCatalog([entry],owner="owner",manager=manager,scheduled=False,
        authorize=authorize,automatic_account_ids=[alias],routine_request=(uuid4(),"Return only the approximate match count; no writes."),
        conversation_id=uuid4(),workspace_cards=[])
    primitive=unified_mcp_tool([*managed.catalog_tools(catalog)])[0]
    async def dispatch():
        return await primitive.ainvoke({"type":"tool_call","name":"mcp","id":"fixture","args":{"operation":"invoke_tool",
            "arguments":{"provider_id":alias,"tool_name":name,"arguments":query,"schema_sha256":managed.schema_digest(schema)}}})
    async def run():
        nonlocal mode
        result=await dispatch()
        assert tool_outcome(result)=="returned"
        assert json.loads(result.content)["operation_kind"]=="reviewed_read"
        assert catalog._workspace_cards==[]
        assert calls.count("invoke")==1
        prepare.assert_not_awaited();approve.assert_not_awaited()
        mode="protocol"
        calls.clear()
        result=await dispatch()
        failure=json.loads(result.content)
        assert failure["error_code"]=="transport_protocol" and failure["status"]=="failed"
        assert failure["operation_kind"]=="reviewed_read" and "action_id" not in failure
        assert tool_outcome(result)=="failed" and unresolved_external_control([result]) is None
        assert calls.count("invoke")==2 and calls.count("fresh_grant")==2
        prepare.assert_not_awaited();approve.assert_not_awaited()
        mode="form"
        calls.clear()
        result=await dispatch()
        pending=json.loads(result.content)
        assert pending["state"]=="pending_user_approval" and pending["provider_read"] is True
        assert unresolved_external_control([result])=="external_approval_required"
        assert calls.count("invoke")==1
        prepare.assert_awaited_once()
        assert prepare.await_args.kwargs["provider_read"] is True and prepare.await_args.kwargs["arguments"]==query
        approve.assert_not_awaited()  # existing provider form cannot be auto-answered
    asyncio.run(run())


def test_observed_read_failure_recovery_requires_exact_current_owner_scope(manager):
    from agent_platform.foreground_recovery import observed_reviewed_read_failure
    service,_=manager
    async def run():
        _,alias=await connect(service)
        await service.set_automatic_chat("owner-one",alias,True)
        scope={"selected":[],"automatic":[alias]}
        args={"provider_id":alias,"tool_name":"lookup","arguments":{"q":"fixture"}}
        value={"operation_kind":"reviewed_read","status":"failed","provider_id":alias,"tool_name":"lookup",
               "error_code":"transport_protocol"}
        async def observed(**kwargs):
            return await observed_reviewed_read_failure(service,**{"owner":"owner-one","scope":scope,"args":args,"value":value,**kwargs})
        assert await observed()
        assert not await observed(owner="wrong-owner")
        assert not await observed(scope={"selected":[],"automatic":[]})
        assert not await observed(value={**value,"action_id":"not-a-direct-read"})
        assert not await observed(args={**args,"tool_name":"send_message"},value={**value,"tool_name":"send_message"})
        await service.set_automatic_chat("owner-one",alias,False)
        assert not await observed()
    asyncio.run(run())

def test_google_finite_dag_grant_rechecks_exact_scope_and_denies_foreign_or_revoked(manager,monkeypatch):
    from agent_platform import google_workspace_mcp as google
    obj,pool=manager
    monkeypatch.setenv(google.ENABLE_ENV,"1")
    monkeypatch.setenv(google.CLIENT_ID_ENV,"test.apps.googleusercontent.com")
    monkeypatch.setenv(google.SECRET_ENV,"test-secret")
    monkeypatch.setenv(google.FINITE_DAG_READ_ENV,"1")
    owner="owner-one"
    alias="c"+"a"*30
    scope=google.SCOPE_PREFIX+"gmail.readonly"
    tokens={"access_token":"secret-test-access","refresh_token":"secret-test-refresh",
            "scope":[scope],"automatic_chat":True}
    row={"owner_id":owner,"public_alias":alias,"provider_id":"googlegmail",
        "issuer":google.ISSUER,"resource":google.endpoint("gmail"),"status":"active",
        "granted_scopes":[scope],"access_expires_at":m._NOW()+timedelta(hours=1),
        "encrypted_tokens":obj.cipher.seal(owner,alias,tokens)}
    pool.connections[alias]=row
    async def grant(name="get_message",who=owner):
        return await obj.grant(owner=who,alias=alias,capability=name,authorized=True,finite_dag_read=True)
    assert asyncio.run(grant()).capability_ids=={"get_message"}
    with pytest.raises(m.ConnectionDenied):
        asyncio.run(grant("list_drafts"))
    with pytest.raises(m.ConnectionDenied):
        asyncio.run(grant(who="owner-two"))
    row["granted_scopes"]=[google.SCOPE_PREFIX+"gmail.compose"]
    with pytest.raises(m.ConnectionDenied):
        asyncio.run(grant())
    row["granted_scopes"]=[scope]
    row["access_expires_at"]=m._NOW()-timedelta(seconds=10)
    calls=[]
    async def reduced_refresh(*args):
        calls.append(1)
        return dict(tokens,scope=[google.SCOPE_PREFIX+"gmail.compose"])
    monkeypatch.setattr(obj,"_refresh_locked",reduced_refresh)
    with pytest.raises(m.ConnectionDenied):
        asyncio.run(grant())
    assert len(calls)==1
    row["status"]="revoked"
    with pytest.raises(m.ConnectionDenied):
        asyncio.run(grant())
    assert len(calls)==1
