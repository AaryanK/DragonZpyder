"""Native DragonZpyder browser proxy must be explicitly scoped and CSRF-safe."""
import sys
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main import app


def test_native_proxy_is_not_a_general_internal_gateway(monkeypatch):
    calls = []
    def handler(request):
        calls.append((request.method, str(request.url), request.headers.get("origin"),
                      request.headers.get("cookie"), request.headers.get("x-dz-client-surface")))
        return httpx.Response(
            200, json={"ok": True}, headers={"set-cookie": "__Host-dz_identity=opaque; Secure; Path=/; HttpOnly"},
        )
    with TestClient(app, base_url="https://www.dragonzpyder.xyz") as client:
        original = client.app.state.http
        client.app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            for path in (
                "/dz/internal/agents/run",
                "/dz/internal/agents/operly/personal/run",
                "/dz/internal/v1/chat/completions",
                "/dz/identity/v1/token",
            ):
                assert client.post(path).status_code == 404
            assert calls == []
            assert client.post(
                "/dz/v2/personal/chat", json={"message": "hello"},
                headers={"origin": "https://attacker.invalid"},
            ).status_code == 403
            assert calls == []
            ok = client.post(
                "/dz/v2/personal/chat",
                headers={"origin": "https://www.dragonzpyder.xyz",
                         "cookie": "__Host-dz_identity=opaque",
                         "x-dz-csrf": "csrf", "x-dz-client-surface": "android"},
                json={"message": "hello"},
            )
            assert ok.status_code == 200
            assert len(calls) == 1
            method, url, origin, cookie, surface = calls[0]
            assert surface == "android"
            for claimed, expected in (("web", "web"), ("unsupported", None), (None, None)):
                headers = {"origin":"https://www.dragonzpyder.xyz","x-dz-csrf":"csrf"}
                if claimed is not None:
                    headers["x-dz-client-surface"] = claimed
                assert client.post("/dz/v2/personal/chat",headers=headers,json={"message":"hello"}).status_code == 200
                assert calls[-1][-1] == expected
            assert method == "POST"
            assert url == "https://api.dragonzpyder.xyz/v2/personal/chat"
            assert origin == "https://api.dragonzpyder.xyz"
            assert "__Host-dz_identity=opaque" in cookie
            assert ok.headers["set-cookie"].startswith("__Host-dz_identity=")
        finally:
            client.app.state.http = original


def test_web_cutover_requires_explicit_flag(monkeypatch):
    monkeypatch.delenv("DRAGONZPYDER_FIRST_PARTY_WEB_CUTOVER_ENABLED", raising=False)
    with TestClient(app) as client:
        assert client.get("/dz/status").json() == {"web_cutover_enabled": False}
        monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_WEB_CUTOVER_ENABLED", "1")
        assert client.get("/dz/status").json() == {"web_cutover_enabled": True}


def test_native_cutover_never_uses_operly_mesh_voice_or_legacy_auth(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_WEB_CUTOVER_ENABLED", "1")
    upstream = []
    def handler(request):
        upstream.append(str(request.url))
        return httpx.Response(200, json={"ok": True})
    with TestClient(app, base_url="https://www.dragonzpyder.xyz") as client:
        original = client.app.state.http
        client.app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            for route in [
                "/api/auth/login", "/api/personal-agent/chat",
                "/api/personal-tools", "/api/agent/chat",
            ]:
                assert client.post(route).status_code == 410
            assert client.get("/mesh/models").status_code == 503
            assert client.get("/companion/realtime").status_code == 503
            assert upstream == [], "Native cutover must not contact legacy Operly."
            response = client.post("/dz/identity/v1/provider/google/start",
                headers={"origin": "https://www.dragonzpyder.xyz"})
            assert response.status_code == 200
            assert upstream == ["https://api.dragonzpyder.xyz/identity/v1/provider/google/start"]
        finally:
            client.app.state.http = original


def test_migration_proof_proxy_is_separately_gated_and_exact(monkeypatch):
    calls = []
    def handler(request):
        calls.append((request.method, str(request.url), request.headers.get("origin")))
        return httpx.Response(202,json={"status":"awaiting_review"})
    monkeypatch.delenv("DRAGONZPYDER_IMPORT_PROOF_WEB_ENABLED",raising=False)
    monkeypatch.delenv("DRAGONZPYDER_FIRST_PARTY_WEB_CUTOVER_ENABLED",raising=False)
    with TestClient(app,base_url="https://www.dragonzpyder.xyz") as client:
        original=client.app.state.http
        client.app.state.http=httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            root="/dz/identity/v1/import-proof"
            origin={"origin":"https://www.dragonzpyder.xyz"}
            assert client.get("/dz/import-proof/status").json()=={"enabled":False}
            assert client.post(root+"/password",headers=origin,json={}).status_code==404
            monkeypatch.setenv("DRAGONZPYDER_IMPORT_PROOF_WEB_ENABLED","1")
            assert client.get("/dz/import-proof/status").json()=={"enabled":True}
            assert client.get("/dz/status").json()=={"web_cutover_enabled":False}
            assert client.get(root+"/password").status_code==404
            assert client.post(root+"/approve",headers=origin).status_code==404
            assert client.post(root+"/password",headers={"origin":"https://evil.invalid"},json={}).status_code==403
            assert calls==[]
            assert client.post(root+"/password",headers=origin,json={}).status_code==202
            assert calls==[("POST","https://api.dragonzpyder.xyz/identity/v1/import-proof/password","https://api.dragonzpyder.xyz")]
        finally:
            client.app.state.http=original


def test_proof_proxy_never_relays_legacy_or_native_session_credentials(monkeypatch):
    calls=[]
    def handler(request):
        calls.append((request.headers.get("cookie"),request.headers.get("authorization"),
                      request.headers.get("x-csrf-token")))
        return httpx.Response(202,json={"status":"awaiting_review"},headers=[
            ("set-cookie","__Host-dz_import_proof="+"p"*48+"; Secure; Path=/; HttpOnly"),
            ("set-cookie","__Host-dz_identity=must-not-relay; Secure; Path=/; HttpOnly"),
        ])
    monkeypatch.setenv("DRAGONZPYDER_IMPORT_PROOF_WEB_ENABLED","1")
    with TestClient(app,base_url="https://www.dragonzpyder.xyz") as client:
        original=client.app.state.http
        client.app.state.http=httpx.AsyncClient(transport=httpx.MockTransport(handler),
                                                cookies=original.cookies.jar)
        try:
            path="/dz/identity/v1/import-proof/google/complete"
            origin={"origin":"https://www.dragonzpyder.xyz"}
            assert client.post(path+"?secret=x",headers=origin).status_code==400
            assert client.post(path,headers=origin,content=b"x"*12289).status_code==413
            response=client.post(path,headers={**origin,
                "cookie":"__Host-operly_session=legacy; __Host-dz_identity=native; __Host-dz_import_proof="+"a"*48,
                "authorization":"Bearer unwanted","x-csrf-token":"legacy-csrf"},json={})
            assert response.status_code==202
            assert calls==[("__Host-dz_import_proof="+"a"*48,None,None)]
            assert len(response.headers.get_list("set-cookie"))==1
            assert response.headers["set-cookie"].startswith("__Host-dz_import_proof=")
            assert list(client.app.state.http.cookies.jar)==[]
            client.cookies.clear()
            assert client.post(path,headers=origin,json={}).status_code==202
            assert calls[-1]==("",None,None)
        finally:
            client.app.state.http=original


def test_native_origin_is_public_issuer_even_on_private_transport(monkeypatch):
    import main
    monkeypatch.setattr(main,"API","http://dragonzpyder-api.railway.internal:8080")
    monkeypatch.setenv("DRAGONZPYDER_IMPORT_PROOF_WEB_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_ACTIVE_RECOVERY_WEB_ENABLED","1")
    calls=[]
    def handler(request):
        calls.append((str(request.url),request.headers.get("origin"),request.headers.get("referer")))
        return httpx.Response(200,json={"ok":True})
    with TestClient(app,base_url="https://dragonzpyder.xyz") as client:
        original=client.app.state.http
        client.app.state.http=httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            for path in ("/identity/v1/import-proof/password","/identity/v1/recovery/start",
                         "/identity/v1/password/login","/v2/personal/chat"):
                assert client.post("/dz"+path,headers={"origin":"https://evil.invalid"},json={}).status_code==403
                assert client.post("/dz"+path,headers={"origin":"https://dragonzpyder.xyz"},json={}).status_code==200
                assert calls[-1]==("http://dragonzpyder-api.railway.internal:8080"+path,
                    "https://api.dragonzpyder.xyz","https://api.dragonzpyder.xyz/")
            assert len(calls)==4
        finally:
            client.app.state.http=original


def test_native_session_routes_without_global_cutover(monkeypatch):
    monkeypatch.delenv("DRAGONZPYDER_FIRST_PARTY_WEB_CUTOVER_ENABLED", raising=False)
    with TestClient(app, base_url="https://dragonzpyder.xyz") as client:
        headers = {"cookie":"__Host-dz_identity=opaque; __Host-operly_session=legacy"}
        assert client.get("/dz/status", headers=headers).json() == {
            "web_cutover_enabled": False, "native_session_present": True}
        assert client.get("/api/auth/sessions", headers=headers).status_code == 410
        assert client.get("/mesh/models", headers=headers).status_code == 503


def test_discord_and_mobile_callbacks_relay_bound_cookies_without_legacy(monkeypatch):
    calls = []
    def handler(request):
        calls.append((request.url.path, request.headers.get("cookie")))
        return httpx.Response(303, headers={"location": "/app",
            "set-cookie": "__Host-dz_identity=opaque; Secure; Path=/; HttpOnly"})
    with TestClient(app, base_url="https://dragonzpyder.xyz") as client:
        original = client.app.state.http
        client.app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            headers = {"cookie": "__Host-dz_discord_provider=bound; __Host-dz_mobile_provider=mobile; __Host-operly_session=legacy"}
            for path in ("/identity/v1/provider/discord/callback", "/identity/v1/mobile/discord/callback"):
                response = client.get("/dz" + path, headers=headers, follow_redirects=False)
                assert response.status_code == 303 and response.headers["location"] == "/app"
                assert response.headers["set-cookie"].startswith("__Host-dz_identity=")
                assert calls[-1][0] == path
                assert "__Host-operly_session" not in calls[-1][1]
                assert "__Host-dz_discord_provider=bound" in calls[-1][1]
                assert "__Host-dz_mobile_provider=mobile" in calls[-1][1]
            assert client.post("/dz/identity/v1/provider/discord/start",
                               headers={"origin": "https://evil.invalid"}).status_code == 403
        finally:
            client.app.state.http = original

def test_native_capability_proxy_methods_preserve_origin_and_route(monkeypatch):
    calls = []
    def handler(request):
        calls.append((request.method, request.url.path, request.headers.get("origin")))
        return httpx.Response(200, json={"fixture": True})
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_WEB_CUTOVER_ENABLED", "1")
    identity = "00000000-0000-4000-8000-000000000001"
    routes = [
        ("GET", "/v2/personal/conversations/" + identity + "/workflow-results"),
        ("GET", "/v2/personal/crons"),
        ("POST", "/v2/personal/crons/" + identity + "/cancel"),
        ("GET", "/v2/personal/event-subscriptions"),
        ("POST", "/v2/personal/event-subscriptions/" + identity + "/confirm"),
        ("GET", "/v2/personal/files"),
        ("POST", "/v2/personal/files/" + identity + "/revisions"),
        ("POST", "/v2/personal/voice/sessions"),
        ("POST", "/v2/personal/voice/sessions/" + identity + "/end"),
        ("GET", "/v2/personal/computer/allocations"),
        ("GET", "/v2/personal/computer/sessions"),
        ("POST", "/v2/personal/computer/reclaim"),
        ("POST", "/v2/personal/computer/command"),
        ("POST", "/v2/personal/computer/command/cancel"),
        ("POST", "/v2/personal/computer/browser-preview"),
        ("GET", "/internal/mcp/actions"),
        ("POST", "/internal/mcp/actions/" + identity + "/approve"),
    ]
    with TestClient(app, base_url="https://www.dragonzpyder.xyz") as client:
        original = client.app.state.http
        client.app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            for method, path in routes:
                before = len(calls)
                if method != "GET":
                    assert client.request(method, "/dz" + path, headers={"origin": "https://evil.invalid"}).status_code == 403
                    assert len(calls) == before
                result = client.request(method, "/dz" + path, headers={
                    "origin": "https://www.dragonzpyder.xyz",
                    "cookie": "__Host-dz_identity=fixture",
                    "x-dz-csrf": "fixture",
                })
                assert result.status_code == 200
                assert len(calls) == before + 1
                assert calls[-1][:2] == (method, path)
                if method != "GET":
                    assert calls[-1][2] == "https://api.dragonzpyder.xyz"
        finally:
            client.app.state.http = original

def test_staging_status_and_native_proxy_fail_closed_on_public_api(monkeypatch):
    import main
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA", "a" * 40)
    monkeypatch.setattr(main, "API", "https://api.dragonzpyder.xyz")
    with TestClient(app, base_url="https://staging.dragonzpyder.xyz") as client:
        release = client.get("/dz/status").json()["staging_release"]
        assert release == {"environment": "staging", "commit_sha": "a" * 40, "private_api_route": False}
        assert client.get("/dz/v2/personal/status").status_code == 503
        monkeypatch.setattr(main, "API", "http://staging-api.railway.internal:8080")
        assert client.get("/dz/status").json()["staging_release"]["private_api_route"] is True
        monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
        assert "staging_release" not in client.get("/dz/status").json()


def test_retired_scheduler_and_voice_flags_not_advertised(monkeypatch):
    from main import ADMIN_CONFIG_FLAGS
    retired = ("DRAGONZPYDER_PERSONAL_MCP_SCHEDULED_ENABLED", "DRAGONZPYDER_PERSONAL_GOAL_CONTROLLER_ENABLED", "DRAGONZPYDER_NATIVE_VOICE_ENABLED", "DRAGONZPYDER_NATIVE_VOICE_AGENT_ENABLED")
    for name in retired:
        monkeypatch.setenv(name, "1")
    assert not set(retired).intersection(ADMIN_CONFIG_FLAGS)
