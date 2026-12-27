"""Python FastAPI gateway serving compiled, React-owned pages and API routes."""
import os
import asyncio
import re
from contextlib import asynccontextmanager
from http.cookiejar import CookieJar, DefaultCookiePolicy
from pathlib import Path

import httpx
from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import FileResponse, JSONResponse, Response, RedirectResponse, HTMLResponse, StreamingResponse

from backend.telemetry import EdgeTraceMiddleware,proxy_trace,signed_headers,drain as trace_drain,enabled as trace_enabled
from backend.voice import realtime
from backend.mesh import mesh
from backend.security import OPERLY
from backend.chat_demo import router as chat_router

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"  # Vite-built React pages and fingerprinted assets
API = os.getenv("DRAGONZPYDER_API_ORIGIN", "https://api.dragonzpyder.xyz").rstrip("/")
IDENTITY_PUBLIC_ORIGIN = "https://api.dragonzpyder.xyz"
CHAT_HOST = "chat.dragonspire.xyz"
CHAT_PATHS = {"/chat", "/chat/app.js", "/chat/app.css", "/demo/session",
              "/demo/login", "/demo/logout", "/demo/chat", "/healthz"}
# Clean public URLs; Vite uses HTML entry filenames only as internal build artifacts.
PUBLIC_PAGES = {"/": "/index.html", "/app": "/app.html", "/account": "/account.html", "/login": "/account.html"}
LEGACY_PAGE_ROUTES = {"/app.html": "/app", "/account.html": "/account"}
STATIC = {
    "/", "/index.html", "/app.html", "/account.html", "/account.css",
    "/app.css", "/companion.js", "/dictation.js",
    "/mesh.js", "/mesh.css", "/workspace.css", "/ui-v1.css", "/chat.html", "/privacy.html",
    "/terms.html", "/robots.txt", "/sitemap.xml", "/script.js",
    "/app.webmanifest", "/app-icon-192.png", "/app-icon-512.png",
    "/brand-icon.png", "/brand-logo.png", "/brand-operly.png", "/dz-mark.svg", "/favicon-16.png", "/favicon-32.png",
}
HOP_HEADERS = {"connection", "transfer-encoding", "content-length", "host",
               "content-encoding", "keep-alive", "upgrade", "proxy-connection"}


class _RejectUpstreamCookies(DefaultCookiePolicy):
    """A multi-user proxy must not keep any upstream user's cookies."""
    def set_ok(self, cookie, request):
        return False
    def return_ok(self, cookie, request):
        return False


def staging_release():
    # Staging readiness is not proof of isolation: require the separately
    # configured private API route and actual deployment SHA for acceptance.
    if os.getenv("RAILWAY_ENVIRONMENT_NAME") != "staging":
        return {}
    sha = os.getenv("RAILWAY_GIT_COMMIT_SHA", "")
    private = bool(re.fullmatch(r"https?://[a-z0-9-]+\.railway\.internal(?::[0-9]+)?", API))
    return {"staging_release": {"environment": "staging",
            "commit_sha": sha if re.fullmatch(r"[a-f0-9]{40}", sha) else None,
            "private_api_route": private}}


@asynccontextmanager
async def lifespan(app: FastAPI):
    jar = CookieJar(policy=_RejectUpstreamCookies())
    async with httpx.AsyncClient(follow_redirects=False, timeout=120.0, cookies=jar) as http:
        app.state.http = http
        writer=asyncio.create_task(trace_drain(http,API)) if trace_enabled() else None
        try:yield
        finally:
            if writer is not None:
                writer.cancel()
                await asyncio.gather(writer,return_exceptions=True)


app = FastAPI(title="DragonZpyder Web", docs_url=None, redoc_url=None,
              openapi_url=None, lifespan=lifespan)


async def admin_web_error(request,status,category):
    """Best-effort journal forwarding; never include path, query, IP or payload."""
    import logging
    if not (500<=status<=599 or status in (408,409,422,429)):
        return
    path=request.url.path
    if path=="/internal/admin/operations":
        return
    area="other"
    for prefix,value in (("/admin","admin"),("/dz/v2/personal/chat","chat"),("/dz/v2/personal/voice","voice"),
        ("/dz/v2/personal/workflows","workflows"),("/dz/v2/personal/goals","workflows"),
        ("/dz/internal/mcp","mcp"),("/dz/identity","identity"),("/dz/v2/personal/files","files"),("/app","web")):
        if path==prefix or path.startswith(prefix+"/"):
            area=value
            break
    logger=logging.getLogger("dragonzpyder.admin")
    logger.warning("admin_http_error service=web area=%s method=%s status=%s category=%s",area,request.method,status,category)
    secret=os.getenv("DRAGONZPYDER_ADMIN_TOKEN","")
    if len(secret)<40:
        return
    sha=os.getenv("RAILWAY_GIT_COMMIT_SHA","")
    deployment=os.getenv("RAILWAY_DEPLOYMENT_ID","")
    try:
        response=await request.app.state.http.post(API+"/internal/admin/error-event",
            json={"area":area,"method":request.method,"status":status,"category":category,
                  "deployed_sha":sha if re.fullmatch(r"[0-9a-f]{40}",sha) else None,
                  "deployment_id":deployment if re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",deployment) else None},
            headers={"authorization":"Bearer "+secret,"cookie":""},timeout=1,follow_redirects=False)
        if response.status_code!=200: logger.warning("admin_http_error forwarding_unconfirmed")
    except Exception:
        logger.warning("admin_http_error forwarding_unavailable")


@app.middleware("http")
async def secure_headers(request: Request, call_next):
    # A single Web deployment answers both the public site and the private
    # chat hostname. The latter exposes only its dedicated routes.
    host = (request.url.hostname or "").lower().rstrip(".")
    route = request.url.path
    is_chat = host == CHAT_HOST
    if is_chat and route in ("/", "/index.html"):
        return RedirectResponse("/chat", status_code=307)
    if is_chat and route not in CHAT_PATHS:
        return JSONResponse({"detail": "Not found"}, status_code=404)
    # The chat demo is not a public API on the main marketing website.
    if (route == "/chat" or route.startswith("/chat/") or route.startswith("/demo/")) and (
        not is_chat and not host.endswith(".up.railway.app")
    ):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    try:
        response = await call_next(request)
    except Exception:
        await admin_web_error(request,500,"unhandled_exception")
        raise
    if response.status_code>=400:
        await admin_web_error(request,response.status_code,"http_error")
    response.headers["x-content-type-options"] = "nosniff"
    response.headers["referrer-policy"] = "strict-origin-when-cross-origin"
    if is_chat or route == "/chat" or route.startswith(("/chat/", "/demo/")):
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; form-action 'self'; "
            "base-uri 'none'; frame-ancestors 'none'"
        )
    return response


app.add_middleware(EdgeTraceMiddleware)


@proxy_trace
async def proxy(request: Request, destination: str, rewrite_origin=False, upstream_path=None, *, proof_only=False):
    # Fixed trusted service origins; never proxy to a host provided by the browser.
    headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP_HEADERS|{"traceparent","tracestate","baggage","x-dz-trace-time","x-dz-trace-proof","x-dz-trace-signature"}}
    # Android also uses this proxy. Forward only explicit recognized
    # presentation context on chat routes; never infer Web from the route.
    # This marker is not authentication or a permission grant.
    client_surface = headers.pop("x-dz-client-surface", None)
    client_timezone = headers.pop("x-dz-client-timezone", "")
    if (destination == API and not proof_only and upstream_path and
            (upstream_path in ("/v2/personal/chat", "/v2/personal/chat/stream") or
             re.fullmatch(r"/v2/personal/voice/(?:sessions|openrouter)/[0-9a-f-]{36}/turn", upstream_path)) and
            len(client_timezone)<=80 and re.fullmatch(r"[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)*",client_timezone)):
        headers["x-dz-client-timezone"]=client_timezone
    if (destination == API and upstream_path in ("/v2/personal/chat", "/v2/personal/chat/stream")
            and not proof_only and client_surface in ("web", "android")):
        headers["x-dz-client-surface"] = client_surface
    if proof_only:
        # The migration verifier receives only its own challenge. Never relay
        # Operly credentials, active identity sessions, or bearer headers.
        headers = {k:v for k,v in headers.items() if k in ("accept","content-type","user-agent")}
        challenge = (request.cookies.get("__Host-dz_import_proof", "")
                     if upstream_path.startswith("/identity/v1/import-proof/") else "")
        headers["cookie"] = ("__Host-dz_import_proof=" + challenge
                             if re.fullmatch(r"[A-Za-z0-9_-]{32,128}", challenge) else "")
    else:
        # An explicit empty cookie header also prevents a client's cookie jar
        # from attaching a previous caller's cookies when no cookie was sent.
        # Never forward a native session to Operly or legacy cookies to the issuer.
        cookie_names = ({"__Host-dz_identity", "__Host-dz_csrf", "__Host-dz_provider",
                         "__Host-dz_discord_provider", "__Host-dz_mobile_provider"}
                        if destination == API and upstream_path else None)
        if cookie_names is not None:
            headers["cookie"] = "; ".join(part.strip() for part in headers.get("cookie", "").split(";")
                                          if part.strip().partition("=")[0] in cookie_names)
        elif destination == OPERLY:
            headers["cookie"] = "; ".join(part.strip() for part in headers.get("cookie", "").split(";")
                                          if not part.strip().partition("=")[0].startswith("__Host-dz_"))
        else:
            headers.setdefault("cookie", "")
    if rewrite_origin:
        # Transport may use Railway private DNS; identity expects its public issuer.
        # Native mutation routes validate browser Origin before reaching this proxy.
        origin = IDENTITY_PUBLIC_ORIGIN if upstream_path and destination == API else destination
        headers["origin"] = origin
        headers["referer"] = origin + "/"
    if destination==API:
        headers.update(signed_headers(request.method,upstream_path or request.url.path))
    if upstream_path and re.fullmatch(r"/v2/personal/voice/(?:sessions|openrouter)/[0-9a-f-]{36}/turn",upstream_path) and request.method=="POST":
        data=bytearray()
        async for chunk in request.stream():
            if len(data)+len(chunk)>7_700_000:
                return JSONResponse({"detail":"Voice utterance exceeds bound"},status_code=413,headers={"Cache-Control":"no-store"})
            data.extend(chunk)
        body=bytes(data)
    elif upstream_path and re.fullmatch(r"/v2/personal/files/[0-9a-f-]{36}/revisions",upstream_path) and request.method=="POST":
        data=bytearray()
        async for chunk in request.stream():
            if len(data)+len(chunk)>700000:
                return JSONResponse({"detail":"Revision request exceeds bounds"},status_code=413)
            data.extend(chunk)
        body=bytes(data)
    elif upstream_path == "/v2/personal/files" and request.method == "POST":
        data=bytearray()
        async for chunk in request.stream():
            if len(data)+len(chunk)>10*1024*1024:
                return JSONResponse({"detail":"Attachment exceeds 10 MiB"},status_code=413)
            data.extend(chunk)
        body=bytes(data)
    elif proof_only:
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > 12288:
                return JSONResponse({"detail":"Request too large"},status_code=413,
                                    headers={"Cache-Control":"no-store"})
        body = bytes(data)
    else:
        body = await request.body()
    voice_stream = bool(destination==API and not proof_only and request.method=="POST"
        and upstream_path and re.fullmatch(r"/v2/personal/voice/sessions/[0-9a-f-]{36}/speech/[0-9a-f-]{36}/[0-3]",upstream_path)
        and headers.get("x-dz-voice-stream")=="pcm-v1")
    if not voice_stream:
        headers.pop("x-dz-voice-stream",None)
    if upstream_path == "/v2/personal/chat/stream" or voice_stream:
        client = request.app.state.http
        try:
            outgoing = client.build_request(request.method, destination + upstream_path,
                                            headers=headers, content=body)
            streamed = await client.send(outgoing, stream=True)
        except httpx.HTTPError:
            return JSONResponse({"detail":{"message":"Agent stream unavailable"}}, status_code=502)
        if streamed.status_code != 200 or "text/event-stream" not in streamed.headers.get("content-type",""):
            try:
                return Response(content=await streamed.aread(), status_code=streamed.status_code,
                                media_type=streamed.headers.get("content-type","application/json"))
            finally:
                await streamed.aclose()
        async def body_stream():
            try:
                async for chunk in streamed.aiter_bytes():
                    yield chunk
            finally:
                await streamed.aclose()
        stream_headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"}
        if voice_stream and streamed.headers.get("x-dz-voice-stream")=="pcm-v1":
            stream_headers["x-dz-voice-stream"]="pcm-v1"
        return StreamingResponse(body_stream(), media_type="text/event-stream",
                                 headers=stream_headers)
    try:
        upstream = await request.app.state.http.request(
            request.method, destination + (upstream_path or request.url.path) +
            ("?" + request.url.query if request.url.query else ""),
            headers=headers, content=body)
    except httpx.HTTPError:
        return JSONResponse({"detail": {"code": "UPSTREAM_UNREACHABLE",
                                        "message": "DragonZpyder could not reach the upstream service.",
                                        "retryable": True}}, status_code=502)
    response_headers = [(k.encode(), v.encode()) for k, v in upstream.headers.multi_items()
                        if k.lower() not in HOP_HEADERS and k.lower() != "set-cookie"]
    response = Response(content=upstream.content, status_code=upstream.status_code,
                        headers=dict((k.decode(), v.decode()) for k, v in response_headers))
    # Headers must retain repeated Set-Cookie values for secure sessions.
    for cookie in upstream.headers.get_list("set-cookie"):
        if proof_only and not cookie.startswith("__Host-dz_import_proof="):
            if not (upstream_path == "/identity/v1/recovery/complete"
                    and cookie.startswith(("__Host-dz_identity=", "__Host-dz_csrf="))
                    and "max-age=0" in cookie.lower()):
                continue
        response.raw_headers.append((b"set-cookie", cookie.encode()))
    return response




@app.websocket("/dz/v2/personal/voice/sessions/{session_id}/recognition")
async def recognition_proxy(ws:WebSocket,session_id:str):
    # Exact same-origin path; do not expose a generic WebSocket proxy.
    import asyncio
    from websockets.asyncio.client import connect
    if (os.getenv("RAILWAY_ENVIRONMENT_NAME") not in ("development","test")
        or os.getenv("DRAGONZPYDER_FISH_STREAM_ASR_EVALUATION")!="1"
        or ws.url.hostname==CHAT_HOST or ws.url.query
        or ws.headers.get("origin")!="https://"+(ws.url.hostname or "").lower()
        or not re.fullmatch(r"[0-9a-f-]{36}",session_id)
        or not ws.cookies.get("__Host-dz_identity")):
        await ws.close(code=4403);return
    cookie="; ".join(part.strip() for part in ws.headers.get("cookie","").split(";")
                    if part.strip().partition("=")[0] in {"__Host-dz_identity","__Host-dz_csrf"})
    target=("wss://"+API[8:] if API.startswith("https://") else "ws://"+API[7:])+"/v2/personal/voice/sessions/"+session_id+"/recognition"
    tasks=[]
    await ws.accept()
    try:
        async with asyncio.timeout(310):
            async with connect(target,additional_headers={"cookie":cookie,**signed_headers("GET","/v2/personal/voice/sessions/"+session_id+"/recognition")},
                origin=IDENTITY_PUBLIC_ORIGIN,open_timeout=5,close_timeout=2,
                max_size=1024*1024,max_queue=8,compression=None,proxy=None) as upstream:
                async def upload():
                    while True:
                        message=await ws.receive()
                        if message["type"]=="websocket.disconnect":return
                        if message.get("bytes") is not None:
                            raw=message["bytes"]
                            if not 640<=len(raw)<=1280 or len(raw)%2:raise ValueError("Invalid audio")
                            await upstream.send(raw)
                        else:
                            text=message.get("text","")
                            if not 0<len(text)<=512:raise ValueError("Invalid control")
                            await upstream.send(text)
                async def download():
                    async for event in upstream:
                        if not isinstance(event,str):raise ValueError("Invalid voice response")
                        await ws.send_text(event)
                tasks=[asyncio.create_task(fn()) for fn in (upload,download)]
                done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                for task in done:task.result()
    except Exception:
        pass
    finally:
        for task in tasks:task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        try:await ws.close(code=1000)
        except Exception:pass


async def admin_auth_status(request: Request) -> str:
    """Resolve rights from an authenticated DragonZpyder browser session.

    Distinguish an expired/missing session from an authenticated non-admin.
    Neither a browser header nor a query string can elevate privileges.
    """
    allowed = {entry.strip().casefold() for entry in
               os.getenv("DRAGONZPYDER_ADMIN_EMAILS", "").split(",") if entry.strip()}
    if not allowed:
        return "forbidden"
    native = bool(request.cookies.get("__Host-dz_identity"))
    if not native and not (request.cookies.get("__Host-operly_session") or
            request.cookies.get("operly_session")):
        return "signin"
    target = API + "/identity/v1/me" if native else OPERLY + "/api/auth/me"
    origin = IDENTITY_PUBLIC_ORIGIN if native else OPERLY
    cookies = "; ".join(part.strip() for part in request.headers.get("cookie", "").split(";")
                        if (part.strip().startswith("__Host-dz_identity=") if native
                            else not part.strip().startswith("__Host-dz_")))
    try:
        response = await request.app.state.http.get(
            target,
            headers={"cookie": cookies,
                     "origin": origin, "referer": origin + "/",
                     "accept": "application/json"},
            timeout=10)
    except httpx.HTTPError:
        return "unavailable"
    if response.status_code in (401, 403):
        return "signin"
    if response.status_code != 200:
        return "unavailable"
    try:
        account = response.json()
        email = account.get("email", "") if isinstance(account, dict) else ""
        subject = account.get("id") if isinstance(account, dict) else None
        if native and isinstance(subject, str) and 1 <= len(subject) <= 160:
            request.state.admin_subject = subject
    except (ValueError, TypeError):
        return "unavailable"
    return "allowed" if isinstance(email, str) and email.casefold() in allowed else "forbidden"


def admin_notice(message: str, *, status_code: int) -> HTMLResponse:
    # Messages are server-authored constants; never interpolate user strings.
    page = ("""<!doctype html><html lang="en"><head><meta charset="utf-8">"""
            """<meta name="viewport" content="width=device-width,initial-scale=1">"""
            """<meta name="robots" content="noindex,nofollow">"""
            """<title>DragonZpyder Admin</title><style>"""
            """:root{color-scheme:dark}body{margin:0;background:#0c0e0d;color:#f1f2e9;"""
            """font:16px system-ui,sans-serif;display:grid;min-height:100vh;place-items:center}"""
            """main{max-width:520px;padding:32px}h1{font-size:32px;letter-spacing:-.04em}"""
            """p{color:#b5b9b1;line-height:1.7}a{color:#edb36a}"""
            """</style></head><body><main><p>DRAGONZPYDER / ADMIN</p>"""
            """<h1>Access not available</h1><p>""" + message +
            """</p><a href="/account">Open account settings and sign-in →</a>"""
            """</main></body></html>""")
    return HTMLResponse(page, status_code=status_code, headers={
        "cache-control": "no-store", "x-frame-options": "DENY",
        "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                   "base-uri 'none'; frame-ancestors 'none'",
    })


# Operator-only, bounded read adapters. No generic proxy, raw logs, provider
# payloads, workspace records or mutation capability.
ADMIN_RAILWAY_ENVIRONMENTS = {
    "DragonZpyder": "504c45f1-9d06-4f5e-8125-4865965c3a29",
    "Operly": "473285ce-62da-40b8-9f6c-d3ca40608f79",
}
ADMIN_RAILWAY_QUERY = """query Inventory($id: String!) {
  environment(id: $id) { name serviceInstances { edges { node {
    serviceId latestDeployment { id status }
  } } } }
}"""
ADMIN_TRAFFIC_QUERY = """query Traffic($id: String!) {
  httpLogs(deploymentId: $id, beforeLimit: 200) {
    timestamp method httpStatus edgeRegion totalDuration rxBytes txBytes path clientUa srcIp
  }
}"""



ADMIN_RAILWAY_PROJECTS = {
    "DragonZpyder": "56b446c0-a237-4c2c-8548-940d2bc02276",
    "Operly": "c1ea4f21-76b7-4830-8ee1-be1c825f18d5",
}
ADMIN_RAILWAY_NAMES = """query ServiceNames($id: String!) {
  project(id: $id) { services { edges { node { id name } } } }
}"""
ADMIN_RESOURCE_QUERY = """query Resources($environment: String!, $start: DateTime!, $end: DateTime!, $step: Int) {
  metrics(environmentId: $environment, startDate: $start, endDate: $end,
    sampleRateSeconds: $step, groupBy: [SERVICE_ID],
    measurements: [CPU_USAGE, MEMORY_USAGE_GB, DISK_USAGE_GB, NETWORK_RX_GB, NETWORK_TX_GB]) {
      measurement tags { serviceId } values { ts value }
  }
}"""
ADMIN_HTTP_METRIC_QUERY = """query RequestHistory($environment: String!, $service: String!, $start: DateTime!, $end: DateTime!, $step: Int) {
  httpMetrics(environmentId: $environment, serviceId: $service, startDate: $start, endDate: $end,
    stepSeconds: $step) { ts value }
  httpMetricsGroupedByStatus(environmentId: $environment, serviceId: $service, startDate: $start,
    endDate: $end, stepSeconds: $step) { statusCode samples { ts value } }
  httpDurationMetrics(environmentId: $environment, serviceId: $service, startDate: $start,
    endDate: $end, stepSeconds: $step) { ts p50 p90 p95 p99 }
}"""


def _admin_metric_samples(rows, keys=("ts", "value")):
    """Bound provider samples and drop non-numeric values and arbitrary fields."""
    import math
    result = []
    for row in rows[:200]:
        if not isinstance(row, dict) or not isinstance(row.get("ts"), (int, float)):
            continue
        item = {k: row[k] for k in keys if isinstance(row.get(k), (int, float)) and
                not isinstance(row[k], bool) and math.isfinite(row[k]) and row[k] >= 0}
        if "ts" in item:
            result.append(item)
    return sorted(result, key=lambda item: item["ts"])


def _admin_resource_summary(rows, names):
    allowed = {"CPU_USAGE", "MEMORY_USAGE_GB", "DISK_USAGE_GB", "NETWORK_RX_GB", "NETWORK_TX_GB"}
    result = []
    for row in rows[:500]:
        measurement = row.get("measurement")
        service = (row.get("tags") or {}).get("serviceId")
        if measurement not in allowed or service not in names:
            continue
        samples = _admin_metric_samples(row.get("values") or [])
        values = [v["value"] for v in samples if "value" in v]
        result.append({"service": names[service], "measurement": measurement,
            "current": values[-1] if values else None,
            "average": sum(values) / len(values) if values else None,
            "maximum": max(values) if values else None, "samples": samples})
    return result


async def _admin_service_names(client, project):
    raw = await _admin_railway(client, project, ADMIN_RAILWAY_NAMES, ADMIN_RAILWAY_PROJECTS[project])
    return {edge["node"]["id"]: edge["node"]["name"]
            for edge in raw["project"]["services"]["edges"][:100]}


def _admin_window(days):
    from datetime import datetime, timedelta, timezone
    end = datetime.now(timezone.utc)
    return {"start": (end - timedelta(days=days)).isoformat(), "end": end.isoformat(),
            "step": {1:900, 7:3600, 30:21600}[days]}


ADMIN_PUBLIC_HTTP_SERVICES = {"DragonZpyder": {"DragonZpyder Web", "DragonZpyder API"}, "Operly": {"Operly"}}


async def _admin_http_history(client, days, project="DragonZpyder"):
    names = await _admin_service_names(client, project)
    window = _admin_window(days)
    async def service_report(service_id, name):
        try:
            raw = await _admin_railway(client, project, ADMIN_HTTP_METRIC_QUERY,
                {**window, "environment": ADMIN_RAILWAY_ENVIRONMENTS[project], "service": service_id})
            samples = _admin_metric_samples(raw["httpMetrics"])
            status = {}
            for group in raw["httpMetricsGroupedByStatus"][:100]:
                code = group.get("statusCode")
                if isinstance(code, int) and 100 <= code <= 599:
                    status[str(code)] = sum(r.get("value", 0) for r in _admin_metric_samples(group.get("samples") or []))
            latency = _admin_metric_samples(raw["httpDurationMetrics"], ("ts", "p50", "p90", "p95", "p99"))
            return {"service": name, "state": "available", "requests": samples,
                "status_counts": status, "latency": latency,
                "total_requests": sum(r.get("value", 0) for r in samples) if samples else None}
        except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError, AttributeError):
            return {"service": name, "state": "unavailable"}
    import asyncio
    rows = [(i,n) for i,n in names.items() if n in ADMIN_PUBLIC_HTTP_SERVICES[project]]
    return {"project": project, "days": days, "window": window,
            "services": await asyncio.gather(*(service_report(i,n) for i,n in rows))}



def _admin_fields(row, keys):
    """Return bounded scalar fields only; never relay provider objects wholesale."""
    if not isinstance(row, dict):
        return {}
    return {key: (row[key][:250] if isinstance(row[key], str) else row[key])
            for key in keys if key in row and
            (row[key] is None or isinstance(row[key], (str, int, float, bool)))}


async def _admin_railway(client, project, query, identifier):
    key = os.getenv("DRAGONZPYDER_ADMIN_RAILWAY_" + project.upper() + "_TOKEN", "")
    if not key:
        raise RuntimeError("unconfigured")
    response = await client.post("https://backboard.railway.com/graphql/v2",
        json={"query": query, "variables": identifier if isinstance(identifier, dict) else {"id": identifier}},
        headers={"project-access-token": key, "cookie": ""},
        timeout=8, follow_redirects=False)
    response.raise_for_status()
    value = response.json()
    if value.get("errors") or not isinstance(value.get("data"), dict):
        raise ValueError("Railway response unavailable")
    return value["data"]


async def _admin_inventory(client, project):
    payload = await _admin_railway(client, project, ADMIN_RAILWAY_QUERY,
                                   ADMIN_RAILWAY_ENVIRONMENTS[project])
    names = await _admin_service_names(client, project)
    rows = payload["environment"]["serviceInstances"]["edges"]
    result = []
    for edge in rows[:100]:
        node = edge["node"]
        deployment = node.get("latestDeployment") or {}
        result.append({"service": names.get(node.get("serviceId"), node.get("serviceId")), "deployment": deployment.get("id"),
                       "status": deployment.get("status") or "NO_DEPLOYMENT"})
    return result


def _admin_client_classes(value):
    """Map untrusted client UA to bounded coarse classes; never emit the UA."""
    ua = value[:1024].lower() if isinstance(value, str) else ""
    if not ua:
        return "Unknown", "Unknown", "Unknown"
    if any(k in ua for k in ("bot", "crawler", "spider", "headless", "healthcheck")):
        return "Automation", "Unknown", "Bot / automation"
    if "android" in ua or "dalvik" in ua:
        os_name = "Android"
        device = "Phone" if "mobile" in ua else "Android (form factor unknown)"
    elif "ipad" in ua:
        os_name, device = "iPadOS", "Tablet"
    elif "iphone" in ua or "ipod" in ua:
        os_name, device = "iOS", "Phone"
    elif "windows" in ua:
        os_name, device = "Windows", "Desktop / laptop"
    elif "macintosh" in ua or "mac os x" in ua:
        os_name, device = "macOS", "Desktop / laptop"
    elif "cros" in ua:
        os_name, device = "ChromeOS", "Desktop / laptop"
    elif "linux" in ua:
        os_name, device = "Linux", "Unknown"
    else:
        os_name, device = "Unknown", "Unknown"
    if "okhttp" in ua or "dalvik" in ua:
        browser = "Native HTTP client"
    elif "edg/" in ua or "edga/" in ua or "edgios/" in ua:
        browser = "Edge"
    elif "opr/" in ua or "opera" in ua:
        browser = "Opera"
    elif "firefox/" in ua or "fxios/" in ua:
        browser = "Firefox"
    elif "chrome/" in ua or "crios/" in ua:
        browser = "Chrome"
    elif "safari/" in ua:
        browser = "Safari"
    else:
        browser = "Other / unknown"
    return device, os_name, browser


def _admin_traffic_summary(rows, reader=None):
    """Aggregate a bounded edge-log sample; neither raw paths nor IPs leave server."""
    from collections import Counter
    routes, regions, statuses = Counter(), Counter(), Counter()
    devices, operating_systems, browsers = Counter(), Counter(), Counter()
    countries, campaigns = Counter(), Counter()
    durations = []
    rx = tx = 0
    timestamps = []
    for row in rows[:200]:
        device, os_name, browser = _admin_client_classes(row.get("clientUa"))
        devices[device] += 1
        operating_systems[os_name] += 1
        browsers[browser] += 1
        countries[_admin_country(reader, row.get("srcIp"))] += 1
        raw_path = str(row.get("path", ""))
        campaigns[_admin_campaign(raw_path)] += 1
        path = raw_path.split("?", 1)[0]
        route = next((prefix for prefix in ("/api", "/v2", "/identity", "/admin", "/assets",
                    "/app", "/account", "/healthz") if path == prefix or path.startswith(prefix + "/")), 
                    "/" if path == "/" else "other")
        routes[route] += 1
        region = str(row.get("edgeRegion") or "unknown")
        regions[region if re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", region) else "unknown"] += 1
        status = row.get("httpStatus")
        statuses[str(status) if isinstance(status, int) and 100 <= status <= 599 else "unknown"] += 1
        for key, target in (("rxBytes", "rx"), ("txBytes", "tx")):
            n = row.get(key)
            if isinstance(n, int) and n >= 0:
                if target == "rx": rx += n
                else: tx += n
        duration = row.get("totalDuration")
        if isinstance(duration, (int, float)) and 0 <= duration < 86400000:
            durations.append(duration)
        timestamp = row.get("timestamp")
        if isinstance(timestamp, str):
            timestamps.append(timestamp[:40])
    durations.sort()
    return {"sample_requests": sum(routes.values()), "limit": 200,
            "first_timestamp": min(timestamps, default=None), "last_timestamp": max(timestamps, default=None),
            "routes": dict(routes), "edge_regions": dict(regions), "statuses": dict(statuses),
            "devices": dict(devices), "operating_systems": dict(operating_systems), "browsers": dict(browsers),
            "countries": dict(countries), "campaign_sources": dict(campaigns),
            "geo_state": "available" if reader is not None else "unconfigured",
            "received_bytes": rx, "sent_bytes": tx,
            "p95_duration_ms": durations[max(0, (95 * len(durations) + 99)//100 - 1)] if durations else None}


ADMIN_CONFIG_FLAGS = (
    "DRAGONZPYDER_AGENTS_ENABLED",
    "DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED",
    "DRAGONZPYDER_IDENTITY_HTTP_ENABLED",
    "DRAGONZPYDER_AGENT_HARNESS_V2",
    "DRAGONZPYDER_AGENT_USE_GATEWAY",
    "DRAGONZPYDER_AGENT_PARALLEL_GATEWAY_ENABLED",
    "DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED",
    "DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED",
    "DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED",
    "DRAGONZPYDER_FIRST_PARTY_COMPUTER_ENABLED",
    "DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED",
    "DRAGONZPYDER_FIRST_PARTY_STREAM_ENABLED",
    "DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED",
    "DRAGONZPYDER_EXECUTION_GRAPH_ENABLED",
    "DRAGONZPYDER_FIRST_PARTY_GOAL_MANAGEMENT_ENABLED",
    "DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED",
    "DRAGONZPYDER_NATIVE_MCP_OAUTH_ENABLED",
    "DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED",
    "DRAGONZPYDER_MCP_USER_CONNECTIONS_PRODUCTION_APPROVED",
    "DRAGONZPYDER_MCP_PROGRAMMATIC_READS_ENABLED",
    "DRAGONZPYDER_AGENT_QUICKJS_ENABLED",
    "DRAGONZPYDER_AGENT_MEDIA_ENABLED",
    "DRAGONZPYDER_FIRST_PARTY_WEB_CUTOVER_ENABLED",
    "DRAGONZPYDER_AGENT_WORKER_ALLOWED",
    "DRAGONZPYDER_WEB_MONITOR_ENABLED",
    "DRAGONZPYDER_OPERLY_TOOLS_ENABLED",
    "DRAGONZPYDER_PERSONAL_MEMORY_RECALL_ENABLED",
)
ADMIN_CONFIG_SERVICES = {
    "API": "7e498ab0-5b98-4868-ba41-95e05ca361aa",
    "Web": "da82b425-d5c2-417f-bd07-415c5e0602ac",
    "Worker": "ea5e5c21-8fee-40cd-aaaa-96a524b8d696",
}
ADMIN_MUTABLE = {
    "API": {"DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED",
            "DRAGONZPYDER_PERSONAL_MEMORY_RECALL_ENABLED"},
}
ADMIN_VARIABLE_QUERY = """query Variables($projectId: String!, $environmentId: String!, $serviceId: String) {
    variables(projectId: $projectId, environmentId: $environmentId, serviceId: $serviceId, unrendered: true)
}"""
ADMIN_VARIABLE_CHANGE = """mutation Change($input: VariableUpsertInput!) { variableUpsert(input: $input) }"""


def _admin_flag_state(value):
    return "unset" if value is None else "on" if value == "1" else "off" if value == "0" else "other"


def _admin_variable_ids(service):
    return {"projectId": ADMIN_RAILWAY_PROJECTS["DragonZpyder"],
            "environmentId": ADMIN_RAILWAY_ENVIRONMENTS["DragonZpyder"],
            "serviceId": ADMIN_CONFIG_SERVICES[service]}


async def _admin_desired_flags(client, service):
    raw = await _admin_railway(client, "DragonZpyder", ADMIN_VARIABLE_QUERY, _admin_variable_ids(service))
    variables = raw.get("variables")
    if not isinstance(variables, dict):
        raise ValueError("Variable data unavailable")
    # Never relay values, references, names outside the reviewed allowlist, or credentials.
    return {name: _admin_flag_state(variables.get(name)) for name in ADMIN_CONFIG_FLAGS}


async def _admin_configuration(request):
    import asyncio
    client = request.app.state.http
    async def desired(service):
        try:
            return {"state": "available", "flags": await _admin_desired_flags(client, service)}
        except (RuntimeError, httpx.HTTPError, ValueError, KeyError, TypeError):
            return {"state": "unavailable", "flags": {}}
    async def live():
        token = os.getenv("DRAGONZPYDER_ADMIN_TOKEN", "")
        if len(token) < 40:
            return None
        try:
            response = await client.get(API + "/internal/admin/config",
                headers={"authorization": "Bearer " + token, "cookie": ""}, timeout=8, follow_redirects=False)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError):
            return None
    runtime, *desired_states = await asyncio.gather(live(), *(desired(s) for s in ADMIN_CONFIG_SERVICES))
    return {"api_runtime": runtime, "desired": dict(zip(ADMIN_CONFIG_SERVICES, desired_states)),
            "web_runtime": {"flags": {k: _admin_flag_state(os.getenv(k)) for k in ADMIN_CONFIG_FLAGS},
                            "deployed_sha": os.getenv("RAILWAY_GIT_COMMIT_SHA")},
            "editable": {service: sorted(keys) for service, keys in ADMIN_MUTABLE.items()},
            "integration": {p: bool(os.getenv("DRAGONZPYDER_ADMIN_RAILWAY_" + p.upper() + "_TOKEN"))
                            for p in ADMIN_RAILWAY_PROJECTS}}


async def admin_config_change(request):
    """Explicit, narrow Railway desired-state change. No generic variable editor."""
    import hmac
    import json
    import logging
    from hashlib import sha256
    headers = {"cache-control": "no-store", "x-frame-options": "DENY"}
    def fail(message, status):
        return JSONResponse({"detail": message}, status_code=status, headers=headers)
    csrf = request.cookies.get("__Host-dz_csrf", "")
    supplied = request.headers.get("x-dz-csrf", "")
    if (not getattr(request.state, "admin_subject", None) or not request.cookies.get("__Host-dz_identity")
            or request.headers.get("origin") != "https://dragonzpyder.xyz"
            or not csrf or not supplied or not hmac.compare_digest(csrf, supplied)):
        return fail("Native administrator session and same-origin CSRF required", 403)
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        return fail("JSON required", 415)
    try:
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > 8192:
                return fail("Request too large", 413)
        item = json.loads(raw)
    except (ValueError, TypeError):
        return fail("Invalid JSON", 400)
    if isinstance(item, dict) and set(item) == {"provider", "confirm"} and item["confirm"] is True:
        return await _admin_register_mcp_provider(request, item["provider"], headers)
    if (not isinstance(item, dict) or set(item) != {"service", "flag", "expected", "enabled", "confirm"}
            or not isinstance(item["service"], str) or not isinstance(item["flag"], str)
            or item["flag"] not in ADMIN_MUTABLE.get(item["service"], set())
            or item["expected"] not in ("on", "off", "unset") or type(item["enabled"]) is not bool
            or item["confirm"] is not True):
        return fail("Unsupported configuration change", 400)
    service, flag = item["service"], item["flag"]
    actor = sha256(request.state.admin_subject.encode()).hexdigest()[:24]
    log = logging.getLogger("dragonzpyder.admin")
    try:
        current = await _admin_desired_flags(request.app.state.http, service)
        if current.get(flag) != item["expected"]:
            return fail("Configuration changed or is a reference; refresh before retrying", 409)
        value = "1" if item["enabled"] else "0"
        if flag == "DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED" and item["enabled"] and current.get("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED") != "on":
            return fail("Enable web search first", 409)
        if flag == "DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED" and not item["enabled"] and current.get("DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED") == "on":
            return fail("Disable web fetch first", 409)
        log.warning("Admin variable change requested actor=%s service=%s flag=%s previous=%s desired=%s", actor, service, flag, item["expected"], value)
        result = await _admin_railway(request.app.state.http, "DragonZpyder", ADMIN_VARIABLE_CHANGE,
                    {"input": {**_admin_variable_ids(service), "name": flag, "value": value}})
        if result.get("variableUpsert") is not True:
            return fail("Railway did not confirm change; inspect configuration", 502)
        log.warning("Admin variable change accepted actor=%s service=%s flag=%s desired=%s", actor, service, flag, value)
        return JSONResponse({"state": "accepted", "message": "Railway accepted desired configuration; deployment and runtime verification pending"}, headers=headers)
    except RuntimeError:
        return fail("Railway integration is not configured", 503)
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return fail("Railway outcome unknown; inspect configuration before retrying", 502)


async def _admin_register_mcp_provider(request, provider, headers):
    """Add one provider-specific Railway variable, not an arbitrary variable editor.

    API validates using the same registry parser. Registration changes desired
    deployment state, not live readiness. Secret values never enter this form.
    """
    import json
    import logging
    import re
    from hashlib import sha256

    def fail(message, status):
        return JSONResponse({"detail": message}, status_code=status, headers=headers)

    token = os.getenv("DRAGONZPYDER_ADMIN_TOKEN", "")
    if len(token) < 40:
        return fail("Admin API integration unavailable", 503)
    client = request.app.state.http
    try:
        validation = await client.post(API + "/internal/admin/mcp-provider/validate",
            json=provider, headers={"authorization": "Bearer " + token, "cookie": ""},
            timeout=8, follow_redirects=False)
        if validation.status_code == 409:
            return fail("Provider already registered or dedicated credential missing", 409)
        if validation.status_code == 400:
            return fail("Invalid provider configuration", 400)
        validation.raise_for_status()
        validated = validation.json()
        variable, config = validated["variable"], validated["config"]
        if (not isinstance(variable, str)
                or not re.fullmatch(r"DRAGONZPYDER_MCP_PROVIDER_[A-Z][A-Z0-9]{1,30}_JSON", variable)
                or not isinstance(config, dict)
                or variable != "DRAGONZPYDER_MCP_PROVIDER_" + config["provider_id"].upper() + "_JSON"):
            return fail("API validation response unavailable", 502)
        ids = _admin_variable_ids("API")
        raw = await _admin_railway(client, "DragonZpyder", ADMIN_VARIABLE_QUERY, ids)
        variables = raw.get("variables")
        if not isinstance(variables, dict):
            return fail("Desired configuration unavailable", 503)
        legacy = json.loads(variables.get("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON", "[]"))
        if not isinstance(legacy, list) or any(not isinstance(row, dict) for row in legacy):
            return fail("Existing provider registry cannot be verified", 409)
        if variable in variables or any(row.get("provider_id") == config["provider_id"] for row in legacy):
            return fail("Provider already present in desired configuration", 409)
        result = await _admin_railway(client, "DragonZpyder", ADMIN_VARIABLE_CHANGE,
            {"input": {**ids, "name": variable, "value": json.dumps(config, separators=(",", ":"))}})
        if result.get("variableUpsert") is not True:
            return fail("Railway did not confirm provider registration", 502)
        actor = sha256(request.state.admin_subject.encode()).hexdigest()[:24]
        logging.getLogger("dragonzpyder.admin").warning(
            "MCP provider registration accepted actor=%s provider=%s", actor, config["provider_id"])
        return JSONResponse({"state": "accepted",
            "message": "Railway accepted provider registration; API rollout and authenticated live discovery are pending."}, headers=headers)
    except RuntimeError:
        return fail("Railway integration is not configured", 503)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return fail("Registration outcome unavailable; inspect desired configuration before retrying", 502)


def _admin_git_headers():
    headers = {"accept": "application/vnd.github+json", "x-github-api-version": "2022-11-28",
               "cookie": "", "user-agent": "DragonZpyder-Admin"}
    token = os.getenv("DRAGONZPYDER_ADMIN_GITHUB_TOKEN", "")
    if token:
        headers["authorization"] = "Bearer " + token
    return headers


async def _admin_git(client, path, params=None):
    response = await client.get("https://api.github.com/repos/AaryanK/DragonZpyder" + path,
                                params=params, headers=_admin_git_headers(), timeout=8, follow_redirects=False)
    response.raise_for_status()
    return response.json()


async def _admin_repo_inventory(client):
    """Project GitHub's tracked-file tree, without downloading source contents."""
    from collections import Counter
    head = await _admin_git(client, "/commits/develop")
    sha = head.get("sha")
    if not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise ValueError("Unknown branch head")
    tree = await _admin_git(client, "/git/trees/" + sha, {"recursive": "1"})
    items = tree.get("tree")
    if not isinstance(items, list):
        raise ValueError("Tree unavailable")
    files, roots = [], Counter()
    for item in items:
        path = item.get("path")
        if item.get("type") != "blob" or not isinstance(path, str) or not 1 <= len(path) <= 500:
            continue
        roots[path.split("/", 1)[0] if "/" in path else "(root)"] += 1
        if len(files) < 6000:
            files.append({"path": path, "bytes": item.get("size") if isinstance(item.get("size"), int) else None})
    return {"head": sha, "files": files, "folders": dict(roots), "total_files": sum(roots.values()),
            "partial": bool(tree.get("truncated")) or sum(roots.values()) > len(files)}


async def _admin_deployment_details(client, project, rows):
    """Optional deployment metadata never makes basic inventory unavailable."""
    import asyncio
    sem = asyncio.Semaphore(4)
    async def one(row):
        if not row.get("deployment"):
            return row
        try:
            async with sem:
                data = await _admin_railway(client, project, """query Deployment($id: String!) {
                  deployment(id: $id) { id status createdAt meta }
                }""", row["deployment"])
            deployment = data["deployment"]
            meta = deployment.get("meta") or {}
            sha = meta.get("commitHash")
            row.update({"commit": sha if isinstance(sha,str) and re.fullmatch(r"[a-f0-9]{40}",sha) else None,
                        "created_at": deployment.get("createdAt"), "metadata_state": "available"})
        except (RuntimeError, httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            row["metadata_state"] = "unavailable"
        return row
    return await asyncio.gather(*(one(dict(row)) for row in rows[:30]))


async def _admin_overview(request):
    """Read-only independent provider coverage checks; zero paid inference."""
    import asyncio
    client = request.app.state.http
    async def check(name, action):
        try:
            value = await action()
            return {"source": name, "state": "available" if value is not None else "unavailable", "records": value}
        except RuntimeError:
            return {"source": name, "state": "unconfigured", "records": None}
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            return {"source": name, "state": "unavailable", "records": None}
    async def inventory(project):
        return len(await _admin_inventory(client, project))
    async def resources(project):
        names = await _admin_service_names(client, project)
        raw = await _admin_railway(client, project, ADMIN_RESOURCE_QUERY,
                  {**_admin_window(1), "environment": ADMIN_RAILWAY_ENVIRONMENTS[project]})
        return sum(bool(m["samples"]) for m in _admin_resource_summary(raw["metrics"], names))
    async def history(project):
        report = await _admin_http_history(client, 1, project)
        good = [s for s in report["services"] if s.get("state") == "available"]
        return sum(len(s.get("requests", [])) for s in good) if good else None
    async def recent():
        rows = await _admin_inventory(client, "DragonZpyder")
        service = next((s for s in rows if s["service"] == "DragonZpyder Web"), None)
        if not service or not service.get("deployment"):
            return None
        data = await _admin_railway(client, "DragonZpyder", ADMIN_TRAFFIC_QUERY, service["deployment"])
        return len(data["httpLogs"])
    async def repo():
        head = await _admin_git(client, "/commits/develop")
        return 1 if head.get("sha") else None
    async def activity():
        secret = os.getenv("DRAGONZPYDER_ADMIN_TOKEN", "")
        if len(secret) < 40:
            raise RuntimeError("unconfigured")
        r = await client.get(API + "/internal/admin/activity", params={"days": 7},
              headers={"authorization": "Bearer " + secret, "cookie": ""}, timeout=15, follow_redirects=False)
        r.raise_for_status()
        value = r.json()
        return sum(value.get(k, {}).get("state") == "available" for k in
                   ("identity", "requests", "daily", "conversations", "workflows", "goals", "memory", "request_owners"))
    return await asyncio.gather(
        check("DragonZpyder service inventory", lambda: inventory("DragonZpyder")),
        check("Operly service inventory", lambda: inventory("Operly")),
        check("DragonZpyder resource series", lambda: resources("DragonZpyder")),
        check("Operly resource series", lambda: resources("Operly")),
        check("DragonZpyder historical HTTP samples", lambda: history("DragonZpyder")),
        check("Operly historical HTTP samples", lambda: history("Operly")), check("Recent HTTP sample", recent),
        check("Repository branch head", repo), check("Native activity sources (of 8)", activity))


def _admin_geo_reader():
    """Optional local licensed country MMDB; never sends visitor IPs externally."""
    path = os.getenv("DRAGONZPYDER_ADMIN_GEOIP_DB", "")
    if not path:
        return None
    try:
        import maxminddb
        return maxminddb.open_database(path)
    except (ImportError, OSError, ValueError):
        return None


def _admin_country(reader, ip):
    if reader is None or not isinstance(ip, str):
        return "Unknown"
    try:
        import ipaddress
        if not ipaddress.ip_address(ip).is_global:
            return "Unknown"
        result = reader.get(ip) or {}
        code = (result.get("country") or {}).get("iso_code")
        return code if isinstance(code, str) and re.fullmatch(r"[A-Z]{2}", code) else "Unknown"
    except (ValueError, TypeError, OSError, AttributeError):
        return "Unknown"


def _admin_campaign(path):
    """Only fixed attribution classes; never return arbitrary campaign parameters."""
    from urllib.parse import urlsplit, parse_qs
    try:
        query = parse_qs(urlsplit(path[:2048]).query, max_num_fields=25)
        source = query.get("utm_source", [""])[0].lower()
        if source in {"google", "bing", "facebook", "instagram", "linkedin", "reddit", "youtube", "tiktok",
                      "discord", "chatgpt", "chatgpt.com", "thanksgiving", "newsletter"}:
            return source
        return "Other tagged source" if source else "Untagged / unknown"
    except (ValueError, TypeError):
        return "Untagged / unknown"


async def admin_operations(request: Request, *, service_actor: str | None = None):
    """Read limited operations metadata after the existing native admin check."""
    import asyncio
    import logging
    from datetime import datetime, timezone
    headers = {"cache-control": "no-store", "x-frame-options": "DENY"}
    if service_actor is None and (not request.cookies.get("__Host-dz_identity") or not getattr(request.state, "admin_subject", None)):
        return JSONResponse({"detail": "Native DragonZpyder administrator session required"},
                            status_code=403, headers=headers)
    source = request.query_params.get("source", "")
    if source not in {"railway", "traffic", "github", "langfuse", "activity", "resources", "traffic_history", "configuration", "overview", "repository"}:
        return JSONResponse({"detail": "Invalid operations source"}, status_code=400, headers=headers)
    client = request.app.state.http
    result = {"source": source, "retrieved_at": datetime.now(timezone.utc).isoformat()}
    try:
        if source == "overview":
            result["checks"] = await _admin_overview(request)
        elif source == "repository":
            result["repository"] = await _admin_repo_inventory(client)
        elif source == "configuration":
            result["configuration"] = await _admin_configuration(request)
        elif source in {"resources", "traffic_history"}:
            raw_days = request.query_params.get("days", "1")
            if raw_days not in {"1", "7", "30"}:
                return JSONResponse({"detail": "Invalid metric period"}, status_code=400, headers=headers)
            days = int(raw_days)
            if source == "resources":
                project = request.query_params.get("project", "DragonZpyder")
                if project not in ADMIN_RAILWAY_PROJECTS:
                    return JSONResponse({"detail": "Unknown project"}, status_code=400, headers=headers)
                names = await _admin_service_names(client, project)
                window = _admin_window(days)
                data = await _admin_railway(client, project, ADMIN_RESOURCE_QUERY,
                    {**window, "environment": ADMIN_RAILWAY_ENVIRONMENTS[project]})
                result.update({"project": project, "days": days, "window": window,
                    "metrics": _admin_resource_summary(data["metrics"], names)})
            else:
                project = request.query_params.get("project", "DragonZpyder")
                if project not in ADMIN_PUBLIC_HTTP_SERVICES:
                    return JSONResponse({"detail": "Unknown project"}, status_code=400, headers=headers)
                result["history"] = await _admin_http_history(client, days, project)
        elif source == "activity":
            days = request.query_params.get("days", "30")
            if not days.isdigit() or not 1 <= int(days) <= 90:
                return JSONResponse({"detail": "Invalid date range"}, status_code=400, headers=headers)
            token = os.getenv("DRAGONZPYDER_ADMIN_TOKEN", "")
            if len(token) < 40:
                raise RuntimeError("unconfigured")
            upstream = await client.get(API + "/internal/admin/activity", params={"days": days},
                headers={"authorization": "Bearer " + token, "cookie": ""}, timeout=15, follow_redirects=False)
            upstream.raise_for_status()
            result["activity"] = upstream.json()
        elif source == "railway":
            async def one(project):
                try:
                    return {"project": project, "state": "available", "services": await _admin_deployment_details(client, project, await _admin_inventory(client, project))}
                except RuntimeError:
                    return {"project": project, "state": "unconfigured", "services": []}
                except (httpx.HTTPError, ValueError, KeyError, TypeError):
                    return {"project": project, "state": "unavailable", "services": []}
            result["projects"] = await asyncio.gather(*(one(p) for p in ADMIN_RAILWAY_ENVIRONMENTS))
        elif source == "traffic":
            project = request.query_params.get("project", "DragonZpyder")
            if project not in ADMIN_PUBLIC_HTTP_SERVICES:
                return JSONResponse({"detail": "Unknown project"}, status_code=400, headers=headers)
            service_name = request.query_params.get("service", "DragonZpyder Web" if project == "DragonZpyder" else "Operly")
            if service_name not in ADMIN_PUBLIC_HTTP_SERVICES[project]:
                return JSONResponse({"detail": "Unknown public service"}, status_code=400, headers=headers)
            rows = await _admin_inventory(client, project)
            service = next((s for s in rows if s["service"] == service_name), None)
            if not service or not service.get("deployment"):
                raise ValueError("No public service deployment")
            data = await _admin_railway(client, project, ADMIN_TRAFFIC_QUERY, service["deployment"])
            reader = _admin_geo_reader()
            try:
                result["traffic"] = _admin_traffic_summary(data["httpLogs"], reader)
            finally:
                if reader is not None:
                    reader.close()
            result["scope"] = "Latest " + service_name + " deployment; recent bounded edge-log sample, not complete traffic."
        elif source == "github":
            gh = {"accept": "application/vnd.github+json", "x-github-api-version": "2022-11-28",
                  "cookie": "", "user-agent": "DragonZpyder-Admin"}
            token = os.getenv("DRAGONZPYDER_ADMIN_GITHUB_TOKEN", "")
            if token:
                gh["authorization"] = "Bearer " + token
            root = "https://api.github.com/repos/AaryanK/DragonZpyder"
            async def get(path, params):
                response = await client.get(root + path, params=params, headers=gh, timeout=8, follow_redirects=False)
                response.raise_for_status()
                return response.json()
            commits, prs, runs = await asyncio.gather(
                get("/commits", {"sha": "develop", "per_page": 20}),
                get("/pulls", {"state": "all", "sort": "updated", "direction": "desc", "per_page": 20}),
                get("/actions/runs", {"branch": "develop", "per_page": 20}))
            result["commits"] = [{"sha": c.get("sha"), "date": c.get("commit", {}).get("committer", {}).get("date")}
                                 for c in commits[:20]]
            result["pull_requests"] = [_admin_fields(p, ("number", "title", "state", "updated_at", "merged_at"))
                                       for p in prs[:20]]
            result["workflow_runs"] = [_admin_fields(r, ("id", "name", "status", "conclusion", "head_sha", "updated_at"))
                                      for r in runs["workflow_runs"][:20]]
        else:
            host = (os.getenv("DRAGONZPYDER_ADMIN_LANGFUSE_HOST") or os.getenv("LANGFUSE_BASE_URL") or "").rstrip("/")
            public = os.getenv("DRAGONZPYDER_ADMIN_LANGFUSE_PUBLIC_KEY") or os.getenv("LANGFUSE_PUBLIC_KEY", "")
            secret = os.getenv("DRAGONZPYDER_ADMIN_LANGFUSE_SECRET_KEY") or os.getenv("LANGFUSE_SECRET_KEY", "")
            if not public or not secret or not host:
                raise RuntimeError("unconfigured")
            if host not in {"https://cloud.langfuse.com", "https://us.cloud.langfuse.com",
                            "https://jp.cloud.langfuse.com", "https://hipaa.cloud.langfuse.com"}:
                raise ValueError("Unsupported Langfuse host")
            trace_id = request.query_params.get("trace", "")
            cursor = request.query_params.get("cursor", "")
            if (trace_id and not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", trace_id)) or (cursor and not re.fullmatch(r"[A-Za-z0-9_+/=-]{1,2048}", cursor)):
                return JSONResponse({"detail": "Invalid trace filter or cursor"}, status_code=400, headers=headers)
            params = {"fields": "core,basic,model,usage,metrics", "limit": 50}
            if trace_id: params["traceId"] = trace_id
            if cursor: params["cursor"] = cursor
            response = await client.get(host + "/api/public/v2/observations",
                params=params,
                auth=(public, secret), headers={"cookie": ""}, timeout=8, follow_redirects=False)
            response.raise_for_status()
            data = response.json()
            result["observations"] = [_admin_fields(row, ("id", "traceId", "parentObservationId", "type",
                "startTime", "endTime", "level", "model", "inputUsage", "outputUsage", "totalUsage",
                "totalCost", "latency", "timeToFirstToken")) for row in data["data"][:50]]
            next_cursor = data.get("meta", {}).get("cursor")
            result["next_cursor"] = next_cursor if isinstance(next_cursor, str) and re.fullmatch(r"[A-Za-z0-9_+/=-]{1,2048}", next_cursor) else None
            result["more_available"] = bool(result["next_cursor"])
    except RuntimeError:
        return JSONResponse({"detail": "Operations integration is not configured"}, status_code=503, headers=headers)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return JSONResponse({"detail": "Operations source unavailable"}, status_code=502, headers=headers)
    from hashlib import sha256
    actor = service_actor or sha256(request.state.admin_subject.encode()).hexdigest()[:24]
    logging.getLogger("dragonzpyder.admin").info("Operations metadata read source=%s actor=%s", source, actor)
    return JSONResponse(result, headers=headers)


async def admin_assistant_proxy(request: Request):
    """Native admin session, same-origin CSRF and independent service bearer."""
    import hmac
    import logging
    from hashlib import sha256
    headers={"cache-control":"no-store","x-frame-options":"DENY"}
    def fail(message,status):
        return JSONResponse({"detail":message},status_code=status,headers=headers)
    csrf=request.cookies.get("__Host-dz_csrf","")
    supplied=request.headers.get("x-dz-csrf","")
    if (not getattr(request.state,"admin_subject",None) or not request.cookies.get("__Host-dz_identity")
            or request.headers.get("origin")!="https://dragonzpyder.xyz"
            or not csrf or not supplied or not hmac.compare_digest(csrf,supplied)):
        return fail("Native administrator session and same-origin CSRF required",403)
    if request.headers.get("content-type","").split(";")[0].strip()!="application/json":
        return fail("JSON required",415)
    secret=os.getenv("DRAGONZPYDER_ADMIN_TOKEN","")
    if len(secret)<40:
        return fail("Admin assistant is not configured",503)
    raw=bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw)>100000:
            return fail("Question too large",413)
    actor=sha256(request.state.admin_subject.encode()).hexdigest()[:24]
    logging.getLogger("dragonzpyder.admin").info("Admin assistant requested actor=%s",actor)
    try:
        upstream=await request.app.state.http.post(API+"/internal/admin/assistant",
            content=bytes(raw),headers={"authorization":"Bearer "+secret,"x-dz-admin-actor":actor,
            "content-type":"application/json","cookie":"",
            **({"x-dz-client-timezone":request.headers["x-dz-client-timezone"]} if re.fullmatch(r"[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)*",request.headers.get("x-dz-client-timezone","")) and len(request.headers["x-dz-client-timezone"])<=80 else {})},timeout=95,follow_redirects=False)
    except httpx.HTTPError:
        return fail("Admin investigation could not be confirmed; no automatic retry",502)
    if upstream.status_code!=200:
        return fail("Admin investigation unavailable or incomplete",upstream.status_code)
    return Response(content=upstream.content,media_type="application/json",headers=headers)


async def admin_operations_service(request: Request):
    """Fixed read-only callback used by the API admin assistant, not a browser API."""
    import hmac
    secret=os.getenv("DRAGONZPYDER_ADMIN_TOKEN","")
    actor=request.headers.get("x-dz-admin-actor","")
    if (request.method!="GET" or len(secret)<40
            or not hmac.compare_digest(request.headers.get("authorization",""),"Bearer "+secret)
            or not re.fullmatch(r"[a-f0-9]{24}",actor)):
        return JSONResponse({"detail":"Admin service authentication required"},status_code=403,headers={"cache-control":"no-store"})
    return await admin_operations(request,service_actor=actor)


async def native_admin_authority_service(request: Request):
    """Private role verifier using the same existing admin allowlist."""
    import hmac
    from hashlib import sha256
    secret=os.getenv("DRAGONZPYDER_ADMIN_TOKEN","")
    headers={"cache-control":"no-store","x-frame-options":"DENY"}
    if (request.method!="GET" or len(secret)<40 or
            not hmac.compare_digest(request.headers.get("authorization",""),"Bearer "+secret)
            or not request.cookies.get("__Host-dz_identity")):
        return JSONResponse({"detail":"Administrator authority denied"},status_code=403,headers=headers)
    status=await admin_auth_status(request)
    subject=getattr(request.state,"admin_subject",None)
    if status!="allowed" or not isinstance(subject,str) or not 1<=len(subject)<=160:
        return JSONResponse({"detail":"Administrator authority denied"},status_code=403,headers=headers)
    return JSONResponse({"actor":sha256(subject.encode()).hexdigest()[:24]},headers=headers)


async def admin_route(request: Request):
    if request.method != "GET" and not (request.method == "POST" and request.url.path in {"/admin/api/config","/admin/api/assistant"}):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    status = await admin_auth_status(request)
    if status != "allowed":
        if request.url.path == "/admin":
            if status == "signin":
                # Fixed same-origin target; no user-controlled return URL.
                return RedirectResponse("/account?next=%2Fadmin", status_code=303,
                                        headers={"cache-control": "no-store"})
            if status == "forbidden":
                return admin_notice(
                    "The signed-in DragonZpyder account is not on the administrator allowlist. "
                    "Switch to an authorised account and try again.", status_code=403)
            return admin_notice(
                "The identity service is temporarily unavailable. Please try again.",
                status_code=503)
        return JSONResponse({"detail": "Administrator sign-in required" if status == "signin"
                             else "Administrator access denied" if status == "forbidden"
                             else "Account verification unavailable"},
                            status_code=401 if status == "signin" else
                                        403 if status == "forbidden" else 503,
                            headers={"cache-control": "no-store"})
    if request.url.path == "/admin":
        target = DIST / "admin.html"
        if not target.is_file():
            return JSONResponse({"detail": "Admin frontend not built"}, status_code=503)
        return FileResponse(target, media_type="text/html",
                            headers={"cache-control": "no-store", "x-frame-options": "DENY"})
    if request.url.path == "/admin/api/assistant":
        if request.method != "POST":
            return JSONResponse({"detail":"Method not allowed"},status_code=405)
        return await admin_assistant_proxy(request)
    if request.url.path == "/admin/api/config":
        if request.method != "POST":
            return JSONResponse({"detail": "Method not allowed"}, status_code=405)
        return await admin_config_change(request)
    if request.url.path == "/admin/api/operations":
        return await admin_operations(request)
    secret = os.getenv("DRAGONZPYDER_ADMIN_TOKEN", "")
    if len(secret) < 40:
        return JSONResponse({"detail": "Admin usage gateway is not configured"},
                            status_code=503)
    params = request.query_params
    if request.url.path == "/admin/api/evidence":
        import logging
        from hashlib import sha256
        from uuid import UUID
        if not request.cookies.get("__Host-dz_identity") or not getattr(request.state, "admin_subject", None):
            return JSONResponse({"detail": "Native administrator session required"}, status_code=403,
                                headers={"cache-control": "no-store"})
        view = params.get("view", "coverage")
        if view not in {"catalog", "recent", "request", "conversation", "coverage", "tools", "workflows", "product", "incidents", "hatchet", "resources", "costs", "capabilities", "live", "delivery", "alerts", "invoices", "analytics", "errors", "error_group", "mcp", "owner_ops", "owner_requests", "frontend_sessions", "frontend_session", "service_traces", "service_trace"}:
            return JSONResponse({"detail": "Invalid evidence view"}, status_code=400)
        forwarded = {"view": view}
        if view in {"request","frontend_session"}:
            key="request_id" if view=="request" else "session_id"
            try:
                forwarded[key] = str(UUID(params.get(key, "")))
            except ValueError:
                return JSONResponse({"detail": "Invalid request UUID"}, status_code=400)
        if view=="service_trace":
            value=params.get("trace_id","")
            if not re.fullmatch("[0-9a-f]{32}",value):return JSONResponse({"detail":"Invalid trace ID"},status_code=400)
            forwarded["trace_id"]=value
        if view == "conversation":
            try:
                forwarded["conversation_id"]=str(UUID(params.get("conversation_id","")))
            except ValueError:
                return JSONResponse({"detail":"Invalid conversation UUID"},status_code=400)
            for key in ("offset","snapshot"):
                if params.get(key):
                    if len(params[key])>40:return JSONResponse({"detail":"Invalid conversation filter"},status_code=400)
                    forwarded[key]=params[key]
        if view == "recent":
            for key in ("start", "end", "conversation_id", "offset"):
                value = params.get(key)
                if value:
                    if len(value)>36:
                        return JSONResponse({"detail":"Invalid recent request filter"},status_code=400)
                    forwarded[key] = value
        if view == "error_group":
            for key in ("family","outcome","code"):
                value=params.get(key)
                if not value or len(value)>80 or not re.fullmatch(r"[a-z][a-z0-9_]*",value):
                    return JSONResponse({"detail":"Invalid callback failure group"},status_code=400)
                forwarded[key]=value
        if view == "owner_requests":
            ref=params.get("owner_reference","")
            if not re.fullmatch(r"[0-9a-f]{24}",ref):
                return JSONResponse({"detail":"Invalid owner reference"},status_code=400,headers={"cache-control":"no-store"})
            forwarded["owner_reference"]=ref
        actor = sha256(request.state.admin_subject.encode()).hexdigest()[:24]
        logging.getLogger("dragonzpyder.admin").info("Operational evidence read view=%s actor=%s", view, actor)
        try:
            upstream = await request.app.state.http.get(
                API + "/internal/admin/evidence", params=forwarded,
                headers={"authorization": "Bearer " + secret, "cookie": ""},
                timeout=20, follow_redirects=False)
        except httpx.HTTPError:
            return JSONResponse({"detail": "Evidence service unavailable"}, status_code=502,
                                headers={"cache-control": "no-store"})
        if upstream.status_code != 200:
            return JSONResponse({"detail": "Evidence source unavailable"}, status_code=upstream.status_code,
                                headers={"cache-control": "no-store"})
        return Response(content=upstream.content, status_code=200, media_type="application/json",
                        headers={"cache-control": "no-store"})

    if request.url.path=="/admin/api/investigations":
        from hashlib import sha256
        from uuid import UUID
        if not request.cookies.get("__Host-dz_identity") or not getattr(request.state,"admin_subject",None):
            return JSONResponse({"detail":"Native administrator session required"},status_code=403,headers={"cache-control":"no-store"})
        forwarded={}
        if "id" in params:
            try: forwarded["id"]=str(UUID(params["id"]))
            except ValueError: return JSONResponse({"detail":"Invalid investigation ID"},status_code=400)
        actor=sha256(request.state.admin_subject.encode()).hexdigest()[:24]
        try:
            upstream=await request.app.state.http.get(API+"/internal/admin/investigations",params=forwarded,
                headers={"authorization":"Bearer "+secret,"x-dz-admin-actor":actor,"cookie":""},timeout=15,follow_redirects=False)
        except httpx.HTTPError:
            return JSONResponse({"detail":"Investigation archive unavailable"},status_code=502,headers={"cache-control":"no-store"})
        return Response(content=upstream.content,status_code=upstream.status_code,media_type="application/json",headers={"cache-control":"no-store"})

    if request.url.path=="/admin/api/observations":
        forwarded={}
        for key in ("request_id","start","end","app","before_at","before_id"):
            value=params.get(key)
            if value:
                if len(value)>80:
                    return JSONResponse({"detail":"Invalid observation filter"},status_code=400)
                forwarded[key]=value
        try:
            upstream=await request.app.state.http.get(API+"/internal/admin/observations",
                params=forwarded,
                headers={"authorization":"Bearer "+secret,"cookie":""},timeout=20,follow_redirects=False)
        except httpx.HTTPError:
            return JSONResponse({"detail":"Observation service unavailable"},status_code=502)
        return Response(content=upstream.content,status_code=upstream.status_code,
            media_type="application/json",headers={"cache-control":"no-store"})
    # Narrowly copy validated filters; never construct target URLs from user input.
    days = params.get("days", "30")
    app = params.get("app", "")
    if not days.isdigit() or not 1 <= int(days) <= 90:
        return JSONResponse({"detail": "Invalid date range"}, status_code=400)
    if app and not re.fullmatch(r"[a-z0-9_-]{2,60}", app):
        return JSONResponse({"detail": "Invalid app filter"}, status_code=400)
    try:
        upstream = await request.app.state.http.get(
            API + "/internal/admin/usage",
            params={"days": days, **({"app": app} if app else {})},
            headers={"authorization": "Bearer " + secret}, timeout=20)
    except httpx.HTTPError:
        return JSONResponse({"detail": "Usage data service unavailable"}, status_code=502)
    return Response(content=upstream.content, status_code=upstream.status_code,
                    media_type="application/json", headers={"cache-control": "no-store"})

app.include_router(chat_router)


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "service": "dragonzpyder-web"}


def native_web_session(request: Request) -> bool:
    # A cookie is a routing hint, never authentication. The API verifies it.
    return bool(request.cookies.get("__Host-dz_identity"))


@app.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
async def dispatch(path: str, request: Request):
    route = "/" + path
    if route == "/tests":
        if request.method != "GET":
            return JSONResponse({"detail": "Method not allowed"}, status_code=405)
        status = await admin_auth_status(request)
        if status != "allowed" or not getattr(request.state, "admin_subject", None):
            return admin_notice("A native administrator session is required.", status_code=403)
        target = DIST / "admin.html"
        if not target.is_file():
            return JSONResponse({"detail": "Test frontend not built"}, status_code=503)
        return FileResponse(target, media_type="text/html",
                            headers={"cache-control": "no-store", "x-frame-options": "DENY"})
    if route == "/internal/admin/operations":
        return await admin_operations_service(request)
    if route == "/internal/admin/native-authority":
        return await native_admin_authority_service(request)
    if route in {"/admin", "/admin/api/usage", "/admin/api/operations", "/admin/api/config", "/admin/api/observations", "/admin/api/evidence", "/admin/api/assistant", "/admin/api/investigations"}:
        return await admin_route(request)
    # First-party identity, native chat and browser-only MCP routes terminate
    # at DragonZpyder API. No wildcard /internal proxy: browsers must never
    # reach the model gateway's service-token-bearing private routes.
    if route == "/dz/status" and request.method == "GET":
        return JSONResponse({"web_cutover_enabled":
            os.getenv("DRAGONZPYDER_FIRST_PARTY_WEB_CUTOVER_ENABLED") == "1",
            **({"native_session_present": True} if native_web_session(request) else {}),
            **staging_release()},
            headers={"Cache-Control": "no-store"})
    if route == "/dz/recovery/status" and request.method == "GET":
        return JSONResponse({"enabled": os.getenv("DRAGONZPYDER_ACTIVE_RECOVERY_WEB_ENABLED") == "1"},
                            headers={"Cache-Control":"no-store"})
    if route == "/dz/import-proof/status" and request.method == "GET":
        return JSONResponse({"enabled": os.getenv("DRAGONZPYDER_IMPORT_PROOF_WEB_ENABLED") == "1"},
                            headers={"Cache-Control": "no-store"})
    if route == "/dz/import-proof/recovery/status" and request.method == "GET":
        return JSONResponse({"enabled": os.getenv("DRAGONZPYDER_IMPORT_PROOF_WEB_ENABLED") == "1"
            and os.getenv("DRAGONZPYDER_NATIVE_PENDING_RECOVERY_WEB_ENABLED") == "1"},
            headers={"Cache-Control":"no-store"})
    if route.startswith("/dz/"):
        if os.getenv("RAILWAY_ENVIRONMENT_NAME") == "staging" and not staging_release()["staging_release"]["private_api_route"]:
            return JSONResponse({"detail":"Staging native API must use an explicitly configured private route"},status_code=503,headers={"Cache-Control":"no-store"})
        native = route[3:]
        proof_routes = {
            "/identity/v1/import-proof/password",
            "/identity/v1/import-proof/google/start",
            "/identity/v1/import-proof/google/complete",
        }
        if os.getenv("DRAGONZPYDER_NATIVE_PENDING_RECOVERY_WEB_ENABLED") == "1":
            proof_routes.update({"/identity/v1/import-proof/recovery/start",
                                 "/identity/v1/import-proof/recovery/complete"})
        if native.startswith("/identity/v1/recovery/"):
            if (native not in {"/identity/v1/recovery/start","/identity/v1/recovery/complete"}
                    or request.method != "POST" or os.getenv("DRAGONZPYDER_ACTIVE_RECOVERY_WEB_ENABLED") != "1"):
                return JSONResponse({"detail":"Not found"},status_code=404,headers={"Cache-Control":"no-store"})
            if request.headers.get("origin") != "https://" + (request.url.hostname or "").lower():
                return JSONResponse({"detail":"Origin rejected"},status_code=403,headers={"Cache-Control":"no-store"})
            if request.url.query:
                return JSONResponse({"detail":"Unexpected query"},status_code=400,headers={"Cache-Control":"no-store"})
            return await proxy(request, API, rewrite_origin=True, upstream_path=native, proof_only=True)
        if native.startswith("/identity/v1/import-proof/"):
            if (native not in proof_routes or request.method != "POST"
                    or os.getenv("DRAGONZPYDER_IMPORT_PROOF_WEB_ENABLED") != "1"):
                return JSONResponse({"detail": "Not found"}, status_code=404,
                                    headers={"Cache-Control": "no-store"})
            if request.headers.get("origin") != "https://" + (request.url.hostname or "").lower():
                return JSONResponse({"detail": "Origin rejected"}, status_code=403,
                                    headers={"Cache-Control": "no-store"})
            if request.url.query:
                return JSONResponse({"detail":"Unexpected query"},status_code=400,headers={"Cache-Control":"no-store"})
            return await proxy(request, API, rewrite_origin=True, upstream_path=native, proof_only=True)
        permitted = (
            native.startswith("/v2/personal/")
            or native in (
                "/identity/v1/password/login",
                "/identity/v1/logout",
                "/identity/v1/me",
                "/identity/v1/avatar",
                "/identity/v1/provider/google/start",
                "/identity/v1/provider/google/complete",
                "/identity/v1/provider/google/signup",
                "/identity/v1/provider/discord/start",
                "/identity/v1/provider/discord/callback",
                "/identity/v1/mobile/capabilities",
                "/identity/v1/mobile/google/start",
                "/identity/v1/mobile/google/callback",
                "/identity/v1/mobile/google/redeem",
                "/identity/v1/mobile/discord/start",
                "/identity/v1/mobile/discord/callback",
                "/identity/v1/mobile/discord/redeem",
            )
            or native.startswith("/internal/mcp/")
        )
        if not permitted:
            return JSONResponse({"detail": "Not found"}, status_code=404)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            # Reject cross-site browser mutation *before* re-authoring the
            # Origin header for the private first-party API.
            expected = "https://" + (request.url.hostname or "").lower()
            if request.headers.get("origin") != expected:
                return JSONResponse({"detail": "Origin rejected"}, status_code=403)
        return await proxy(request, API, rewrite_origin=True, upstream_path=native)
    if route.startswith("/api/"):
        # Native cutover must never silently re-enter the old Operly runtime.
        if os.getenv("DRAGONZPYDER_FIRST_PARTY_WEB_CUTOVER_ENABLED") == "1" or native_web_session(request):
            return JSONResponse({"detail": {"code": "LEGACY_OPERLY_ROUTE_RETIRED",
                "message": "Use DragonZpyder's first-party API and optional MCP connections."}},
                status_code=410)
        # Compatibility only until explicitly approved native cutover.
        return await proxy(request, OPERLY, rewrite_origin=True)
    if route.startswith("/internal/v1/"):
        return await proxy(request, API)
    if route == "/companion/realtime":
        if os.getenv("DRAGONZPYDER_FIRST_PARTY_WEB_CUTOVER_ENABLED") == "1" or native_web_session(request):
            return JSONResponse({"detail": "First-party voice authorization not ready"}, status_code=503)
        return await realtime(request)
    if route.startswith("/mesh/"):
        if os.getenv("DRAGONZPYDER_FIRST_PARTY_WEB_CUTOVER_ENABLED") == "1" or native_web_session(request):
            return JSONResponse({"detail": "First-party Mesh authorization not ready"}, status_code=503)
        return await mesh(request)
    if request.method in ("GET", "HEAD") and route in LEGACY_PAGE_ROUTES:
        query = ("?" + request.url.query) if request.url.query else ""
        return RedirectResponse(LEGACY_PAGE_ROUTES[route] + query,
                                status_code=308, headers={"cache-control": "no-store"})

    # Public event page; exact routes, no authentication or user data.
    if request.method in ("GET", "HEAD") and route in ("/thanksgiving", "/thanksgiving/start", "/thanksgiving/android"):
        if route == "/thanksgiving":
            return HTMLResponse("<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>DragonZpyder</title><style>*{box-sizing:border-box}body{margin:0;background:#131313;color:#f8f4ed;font-family:system-ui,sans-serif;min-height:100vh;display:grid;place-items:center}main{width:100%;max-width:1800px;padding:6vw;text-align:center}h1{font-weight:500;letter-spacing:-.04em;font-size:clamp(42px,6vw,128px);line-height:1.08;margin:0 0 1rem}strong{color:#ffc78f;font-weight:650}p{font-size:clamp(19px,2.3vw,42px);margin:0 0 1rem;color:#d8d2c9}.display{display:grid;grid-template-columns:1.5fr 1fr;align-items:center;gap:5vw;text-align:left}.qr{text-align:center}.qr svg{width:min(34vw,62vh);max-width:100%;border-radius:12px;display:block;margin:0 auto 1rem}.qr p{font-size:clamp(18px,2vw,42px);margin:0}.choices{max-width:470px}.choices h1{font-size:44px;margin-bottom:2rem}.choice{display:flex;align-items:center;gap:18px;text-align:left;text-decoration:none;color:#f8f4ed;padding:22px;border:1px solid #49433e;border-radius:12px;margin:12px 0;font-size:23px;font-weight:600}.choice:hover,.choice:focus-visible{border-color:#ffc78f}.choice svg{width:38px;height:38px;flex:none}.small{font-size:16px;color:#aaa}.small a{color:#ffc78f}@media(max-width:700px){.display{grid-template-columns:1fr;text-align:center;gap:36px}.qr svg{width:min(70vw,360px)}main{padding:8vw}}</style><body><main class=\"display\"><div><h1>Enjoy the turkey.</h1><p>Sponsored by <strong>DragonZpyder</strong></p></div><div class=\"qr\"><a href=\"/thanksgiving/start\" aria-label=\"Choose your platform\"><svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 41 41\" role=\"img\" aria-label=\"Scan to choose Web or Android\" shape-rendering=\"crispEdges\"><rect width=\"41\" height=\"41\" fill=\"white\"/><path d=\"M4 4h1v1h-1zM5 4h1v1h-1zM6 4h1v1h-1zM7 4h1v1h-1zM8 4h1v1h-1zM9 4h1v1h-1zM10 4h1v1h-1zM12 4h1v1h-1zM16 4h1v1h-1zM17 4h1v1h-1zM18 4h1v1h-1zM21 4h1v1h-1zM25 4h1v1h-1zM26 4h1v1h-1zM30 4h1v1h-1zM31 4h1v1h-1zM32 4h1v1h-1zM33 4h1v1h-1zM34 4h1v1h-1zM35 4h1v1h-1zM36 4h1v1h-1zM4 5h1v1h-1zM10 5h1v1h-1zM12 5h1v1h-1zM14 5h1v1h-1zM17 5h1v1h-1zM18 5h1v1h-1zM22 5h1v1h-1zM23 5h1v1h-1zM24 5h1v1h-1zM30 5h1v1h-1zM36 5h1v1h-1zM4 6h1v1h-1zM6 6h1v1h-1zM7 6h1v1h-1zM8 6h1v1h-1zM10 6h1v1h-1zM12 6h1v1h-1zM13 6h1v1h-1zM14 6h1v1h-1zM16 6h1v1h-1zM17 6h1v1h-1zM18 6h1v1h-1zM24 6h1v1h-1zM25 6h1v1h-1zM27 6h1v1h-1zM30 6h1v1h-1zM32 6h1v1h-1zM33 6h1v1h-1zM34 6h1v1h-1zM36 6h1v1h-1zM4 7h1v1h-1zM6 7h1v1h-1zM7 7h1v1h-1zM8 7h1v1h-1zM10 7h1v1h-1zM18 7h1v1h-1zM19 7h1v1h-1zM20 7h1v1h-1zM22 7h1v1h-1zM23 7h1v1h-1zM24 7h1v1h-1zM26 7h1v1h-1zM27 7h1v1h-1zM28 7h1v1h-1zM30 7h1v1h-1zM32 7h1v1h-1zM33 7h1v1h-1zM34 7h1v1h-1zM36 7h1v1h-1zM4 8h1v1h-1zM6 8h1v1h-1zM7 8h1v1h-1zM8 8h1v1h-1zM10 8h1v1h-1zM12 8h1v1h-1zM13 8h1v1h-1zM14 8h1v1h-1zM15 8h1v1h-1zM16 8h1v1h-1zM17 8h1v1h-1zM19 8h1v1h-1zM20 8h1v1h-1zM26 8h1v1h-1zM27 8h1v1h-1zM30 8h1v1h-1zM32 8h1v1h-1zM33 8h1v1h-1zM34 8h1v1h-1zM36 8h1v1h-1zM4 9h1v1h-1zM10 9h1v1h-1zM15 9h1v1h-1zM17 9h1v1h-1zM19 9h1v1h-1zM20 9h1v1h-1zM21 9h1v1h-1zM22 9h1v1h-1zM23 9h1v1h-1zM25 9h1v1h-1zM28 9h1v1h-1zM30 9h1v1h-1zM36 9h1v1h-1zM4 10h1v1h-1zM5 10h1v1h-1zM6 10h1v1h-1zM7 10h1v1h-1zM8 10h1v1h-1zM9 10h1v1h-1zM10 10h1v1h-1zM12 10h1v1h-1zM14 10h1v1h-1zM16 10h1v1h-1zM18 10h1v1h-1zM20 10h1v1h-1zM22 10h1v1h-1zM24 10h1v1h-1zM26 10h1v1h-1zM28 10h1v1h-1zM30 10h1v1h-1zM31 10h1v1h-1zM32 10h1v1h-1zM33 10h1v1h-1zM34 10h1v1h-1zM35 10h1v1h-1zM36 10h1v1h-1zM15 11h1v1h-1zM17 11h1v1h-1zM19 11h1v1h-1zM20 11h1v1h-1zM22 11h1v1h-1zM27 11h1v1h-1zM4 12h1v1h-1zM7 12h1v1h-1zM8 12h1v1h-1zM9 12h1v1h-1zM10 12h1v1h-1zM11 12h1v1h-1zM12 12h1v1h-1zM13 12h1v1h-1zM14 12h1v1h-1zM15 12h1v1h-1zM18 12h1v1h-1zM20 12h1v1h-1zM21 12h1v1h-1zM27 12h1v1h-1zM28 12h1v1h-1zM29 12h1v1h-1zM32 12h1v1h-1zM34 12h1v1h-1zM35 12h1v1h-1zM36 12h1v1h-1zM5 13h1v1h-1zM8 13h1v1h-1zM9 13h1v1h-1zM16 13h1v1h-1zM17 13h1v1h-1zM19 13h1v1h-1zM21 13h1v1h-1zM23 13h1v1h-1zM24 13h1v1h-1zM25 13h1v1h-1zM27 13h1v1h-1zM32 13h1v1h-1zM33 13h1v1h-1zM34 13h1v1h-1zM35 13h1v1h-1zM4 14h1v1h-1zM5 14h1v1h-1zM6 14h1v1h-1zM10 14h1v1h-1zM13 14h1v1h-1zM16 14h1v1h-1zM17 14h1v1h-1zM19 14h1v1h-1zM20 14h1v1h-1zM24 14h1v1h-1zM26 14h1v1h-1zM27 14h1v1h-1zM30 14h1v1h-1zM32 14h1v1h-1zM33 14h1v1h-1zM34 14h1v1h-1zM35 14h1v1h-1zM36 14h1v1h-1zM4 15h1v1h-1zM5 15h1v1h-1zM7 15h1v1h-1zM8 15h1v1h-1zM9 15h1v1h-1zM11 15h1v1h-1zM12 15h1v1h-1zM13 15h1v1h-1zM16 15h1v1h-1zM17 15h1v1h-1zM20 15h1v1h-1zM22 15h1v1h-1zM23 15h1v1h-1zM25 15h1v1h-1zM26 15h1v1h-1zM29 15h1v1h-1zM30 15h1v1h-1zM31 15h1v1h-1zM34 15h1v1h-1zM35 15h1v1h-1zM4 16h1v1h-1zM5 16h1v1h-1zM7 16h1v1h-1zM8 16h1v1h-1zM9 16h1v1h-1zM10 16h1v1h-1zM11 16h1v1h-1zM13 16h1v1h-1zM15 16h1v1h-1zM17 16h1v1h-1zM19 16h1v1h-1zM21 16h1v1h-1zM23 16h1v1h-1zM25 16h1v1h-1zM27 16h1v1h-1zM28 16h1v1h-1zM30 16h1v1h-1zM35 16h1v1h-1zM4 17h1v1h-1zM7 17h1v1h-1zM9 17h1v1h-1zM13 17h1v1h-1zM16 17h1v1h-1zM17 17h1v1h-1zM18 17h1v1h-1zM21 17h1v1h-1zM22 17h1v1h-1zM23 17h1v1h-1zM24 17h1v1h-1zM25 17h1v1h-1zM28 17h1v1h-1zM31 17h1v1h-1zM33 17h1v1h-1zM34 17h1v1h-1zM5 18h1v1h-1zM7 18h1v1h-1zM10 18h1v1h-1zM12 18h1v1h-1zM14 18h1v1h-1zM18 18h1v1h-1zM19 18h1v1h-1zM22 18h1v1h-1zM23 18h1v1h-1zM24 18h1v1h-1zM26 18h1v1h-1zM28 18h1v1h-1zM30 18h1v1h-1zM6 19h1v1h-1zM7 19h1v1h-1zM9 19h1v1h-1zM12 19h1v1h-1zM13 19h1v1h-1zM14 19h1v1h-1zM15 19h1v1h-1zM16 19h1v1h-1zM18 19h1v1h-1zM20 19h1v1h-1zM24 19h1v1h-1zM26 19h1v1h-1zM29 19h1v1h-1zM31 19h1v1h-1zM33 19h1v1h-1zM34 19h1v1h-1zM36 19h1v1h-1zM6 20h1v1h-1zM7 20h1v1h-1zM9 20h1v1h-1zM10 20h1v1h-1zM14 20h1v1h-1zM15 20h1v1h-1zM16 20h1v1h-1zM19 20h1v1h-1zM26 20h1v1h-1zM27 20h1v1h-1zM28 20h1v1h-1zM29 20h1v1h-1zM30 20h1v1h-1zM31 20h1v1h-1zM32 20h1v1h-1zM33 20h1v1h-1zM4 21h1v1h-1zM6 21h1v1h-1zM8 21h1v1h-1zM9 21h1v1h-1zM14 21h1v1h-1zM17 21h1v1h-1zM19 21h1v1h-1zM21 21h1v1h-1zM23 21h1v1h-1zM24 21h1v1h-1zM30 21h1v1h-1zM32 21h1v1h-1zM34 21h1v1h-1zM36 21h1v1h-1zM6 22h1v1h-1zM10 22h1v1h-1zM11 22h1v1h-1zM12 22h1v1h-1zM13 22h1v1h-1zM14 22h1v1h-1zM18 22h1v1h-1zM19 22h1v1h-1zM20 22h1v1h-1zM21 22h1v1h-1zM22 22h1v1h-1zM23 22h1v1h-1zM25 22h1v1h-1zM26 22h1v1h-1zM27 22h1v1h-1zM30 22h1v1h-1zM31 22h1v1h-1zM33 22h1v1h-1zM34 22h1v1h-1zM36 22h1v1h-1zM5 23h1v1h-1zM6 23h1v1h-1zM7 23h1v1h-1zM8 23h1v1h-1zM11 23h1v1h-1zM12 23h1v1h-1zM13 23h1v1h-1zM16 23h1v1h-1zM23 23h1v1h-1zM26 23h1v1h-1zM28 23h1v1h-1zM29 23h1v1h-1zM30 23h1v1h-1zM32 23h1v1h-1zM33 23h1v1h-1zM34 23h1v1h-1zM4 24h1v1h-1zM6 24h1v1h-1zM7 24h1v1h-1zM9 24h1v1h-1zM10 24h1v1h-1zM11 24h1v1h-1zM15 24h1v1h-1zM17 24h1v1h-1zM18 24h1v1h-1zM20 24h1v1h-1zM22 24h1v1h-1zM23 24h1v1h-1zM25 24h1v1h-1zM26 24h1v1h-1zM31 24h1v1h-1zM33 24h1v1h-1zM4 25h1v1h-1zM5 25h1v1h-1zM8 25h1v1h-1zM12 25h1v1h-1zM13 25h1v1h-1zM16 25h1v1h-1zM17 25h1v1h-1zM21 25h1v1h-1zM27 25h1v1h-1zM32 25h1v1h-1zM4 26h1v1h-1zM6 26h1v1h-1zM7 26h1v1h-1zM10 26h1v1h-1zM12 26h1v1h-1zM15 26h1v1h-1zM16 26h1v1h-1zM22 26h1v1h-1zM23 26h1v1h-1zM24 26h1v1h-1zM25 26h1v1h-1zM27 26h1v1h-1zM28 26h1v1h-1zM29 26h1v1h-1zM30 26h1v1h-1zM32 26h1v1h-1zM34 26h1v1h-1zM35 26h1v1h-1zM36 26h1v1h-1zM4 27h1v1h-1zM6 27h1v1h-1zM8 27h1v1h-1zM11 27h1v1h-1zM15 27h1v1h-1zM16 27h1v1h-1zM17 27h1v1h-1zM18 27h1v1h-1zM19 27h1v1h-1zM21 27h1v1h-1zM22 27h1v1h-1zM23 27h1v1h-1zM24 27h1v1h-1zM26 27h1v1h-1zM28 27h1v1h-1zM31 27h1v1h-1zM32 27h1v1h-1zM34 27h1v1h-1zM35 27h1v1h-1zM36 27h1v1h-1zM4 28h1v1h-1zM5 28h1v1h-1zM6 28h1v1h-1zM8 28h1v1h-1zM9 28h1v1h-1zM10 28h1v1h-1zM11 28h1v1h-1zM13 28h1v1h-1zM14 28h1v1h-1zM15 28h1v1h-1zM20 28h1v1h-1zM22 28h1v1h-1zM24 28h1v1h-1zM27 28h1v1h-1zM28 28h1v1h-1zM29 28h1v1h-1zM30 28h1v1h-1zM31 28h1v1h-1zM32 28h1v1h-1zM33 28h1v1h-1zM35 28h1v1h-1zM12 29h1v1h-1zM14 29h1v1h-1zM16 29h1v1h-1zM17 29h1v1h-1zM18 29h1v1h-1zM19 29h1v1h-1zM20 29h1v1h-1zM21 29h1v1h-1zM22 29h1v1h-1zM25 29h1v1h-1zM26 29h1v1h-1zM28 29h1v1h-1zM32 29h1v1h-1zM34 29h1v1h-1zM35 29h1v1h-1zM4 30h1v1h-1zM5 30h1v1h-1zM6 30h1v1h-1zM7 30h1v1h-1zM8 30h1v1h-1zM9 30h1v1h-1zM10 30h1v1h-1zM12 30h1v1h-1zM16 30h1v1h-1zM18 30h1v1h-1zM19 30h1v1h-1zM20 30h1v1h-1zM21 30h1v1h-1zM23 30h1v1h-1zM27 30h1v1h-1zM28 30h1v1h-1zM30 30h1v1h-1zM32 30h1v1h-1zM34 30h1v1h-1zM4 31h1v1h-1zM10 31h1v1h-1zM12 31h1v1h-1zM14 31h1v1h-1zM18 31h1v1h-1zM21 31h1v1h-1zM22 31h1v1h-1zM25 31h1v1h-1zM26 31h1v1h-1zM27 31h1v1h-1zM28 31h1v1h-1zM32 31h1v1h-1zM33 31h1v1h-1zM34 31h1v1h-1zM35 31h1v1h-1zM4 32h1v1h-1zM6 32h1v1h-1zM7 32h1v1h-1zM8 32h1v1h-1zM10 32h1v1h-1zM12 32h1v1h-1zM13 32h1v1h-1zM15 32h1v1h-1zM16 32h1v1h-1zM17 32h1v1h-1zM18 32h1v1h-1zM19 32h1v1h-1zM20 32h1v1h-1zM21 32h1v1h-1zM25 32h1v1h-1zM26 32h1v1h-1zM27 32h1v1h-1zM28 32h1v1h-1zM29 32h1v1h-1zM30 32h1v1h-1zM31 32h1v1h-1zM32 32h1v1h-1zM36 32h1v1h-1zM4 33h1v1h-1zM6 33h1v1h-1zM7 33h1v1h-1zM8 33h1v1h-1zM10 33h1v1h-1zM12 33h1v1h-1zM13 33h1v1h-1zM15 33h1v1h-1zM18 33h1v1h-1zM20 33h1v1h-1zM22 33h1v1h-1zM25 33h1v1h-1zM26 33h1v1h-1zM27 33h1v1h-1zM29 33h1v1h-1zM31 33h1v1h-1zM36 33h1v1h-1zM4 34h1v1h-1zM6 34h1v1h-1zM7 34h1v1h-1zM8 34h1v1h-1zM10 34h1v1h-1zM15 34h1v1h-1zM17 34h1v1h-1zM18 34h1v1h-1zM19 34h1v1h-1zM23 34h1v1h-1zM25 34h1v1h-1zM26 34h1v1h-1zM27 34h1v1h-1zM28 34h1v1h-1zM31 34h1v1h-1zM32 34h1v1h-1zM33 34h1v1h-1zM35 34h1v1h-1zM36 34h1v1h-1zM4 35h1v1h-1zM10 35h1v1h-1zM14 35h1v1h-1zM15 35h1v1h-1zM16 35h1v1h-1zM17 35h1v1h-1zM23 35h1v1h-1zM24 35h1v1h-1zM26 35h1v1h-1zM27 35h1v1h-1zM29 35h1v1h-1zM30 35h1v1h-1zM31 35h1v1h-1zM32 35h1v1h-1zM33 35h1v1h-1zM34 35h1v1h-1zM35 35h1v1h-1zM36 35h1v1h-1zM4 36h1v1h-1zM5 36h1v1h-1zM6 36h1v1h-1zM7 36h1v1h-1zM8 36h1v1h-1zM9 36h1v1h-1zM10 36h1v1h-1zM12 36h1v1h-1zM13 36h1v1h-1zM14 36h1v1h-1zM18 36h1v1h-1zM19 36h1v1h-1zM21 36h1v1h-1zM23 36h1v1h-1zM27 36h1v1h-1zM28 36h1v1h-1zM31 36h1v1h-1zM32 36h1v1h-1z\" fill=\"black\"/></svg></a><p>Scan to learn more</p></div></main></body></html>", headers={"Cache-Control": "no-store"})
        if route == "/thanksgiving/start":
            return HTMLResponse("<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>DragonZpyder</title><style>*{box-sizing:border-box}body{margin:0;background:#131313;color:#f8f4ed;font-family:system-ui,sans-serif;min-height:100vh;display:grid;place-items:center}main{width:100%;max-width:1800px;padding:6vw;text-align:center}h1{font-weight:500;letter-spacing:-.04em;font-size:clamp(42px,6vw,128px);line-height:1.08;margin:0 0 1rem}strong{color:#ffc78f;font-weight:650}p{font-size:clamp(19px,2.3vw,42px);margin:0 0 1rem;color:#d8d2c9}.display{display:grid;grid-template-columns:1.5fr 1fr;align-items:center;gap:5vw;text-align:left}.qr{text-align:center}.qr svg{width:min(34vw,62vh);max-width:100%;border-radius:12px;display:block;margin:0 auto 1rem}.qr p{font-size:clamp(18px,2vw,42px);margin:0}.choices{max-width:470px}.choices h1{font-size:44px;margin-bottom:2rem}.choice{display:flex;align-items:center;gap:18px;text-align:left;text-decoration:none;color:#f8f4ed;padding:22px;border:1px solid #49433e;border-radius:12px;margin:12px 0;font-size:23px;font-weight:600}.choice:hover,.choice:focus-visible{border-color:#ffc78f}.choice svg{width:38px;height:38px;flex:none}.small{font-size:16px;color:#aaa}.small a{color:#ffc78f}@media(max-width:700px){.display{grid-template-columns:1fr;text-align:center;gap:36px}.qr svg{width:min(70vw,360px)}main{padding:8vw}}</style><body><main class=\"choices\"><h1>Select your platform</h1><a class=\"choice\" href=\"/\"><svg viewBox=\"0 0 48 48\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.5\" aria-hidden=\"true\"><circle cx=\"24\" cy=\"24\" r=\"19\"/><ellipse cx=\"24\" cy=\"24\" rx=\"9\" ry=\"19\"/><path d=\"M5 24h38M8 14h32M8 34h32\"/></svg>Website</a><a class=\"choice\" href=\"https://github.com/AaryanK/DragonZpyder/releases/download/thanksgiving-2026-android-beta/DragonZpyder-beta.apk\"><svg viewBox=\"0 0 48 48\" aria-hidden=\"true\"><g fill=\"#a4c639\" stroke=\"#a4c639\" stroke-width=\"2\" stroke-linecap=\"round\"><path d=\"M5 30a19 19 0 0 1 38 0Z\"/><path d=\"m12 15-4-7m28 7 4-7\"/></g><circle cx=\"16\" cy=\"24\" r=\"2\" fill=\"#131313\"/><circle cx=\"32\" cy=\"24\" r=\"2\" fill=\"#131313\"/></svg>Android application</a></main></body></html>", headers={"Cache-Control": "no-store"})
        try:
            async with httpx.AsyncClient(timeout=5, follow_redirects=False) as client:
                response = await client.get("https://api.github.com/repos/AaryanK/DragonZpyder/releases?per_page=10", headers={"Accept": "application/vnd.github+json"})
                response.raise_for_status()
                for release in response.json():
                    if release.get("draft"):
                        continue
                    for asset in release.get("assets", []):
                        url = asset.get("browser_download_url", "")
                        if asset.get("name", "").lower().endswith(".apk") and url.startswith("https://github.com/AaryanK/DragonZpyder/releases/download/"):
                            return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            pass
        return HTMLResponse("<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>DragonZpyder</title><style>*{box-sizing:border-box}body{margin:0;background:#131313;color:#f8f4ed;font-family:system-ui,sans-serif;min-height:100vh;display:grid;place-items:center}main{width:100%;max-width:1800px;padding:6vw;text-align:center}h1{font-weight:500;letter-spacing:-.04em;font-size:clamp(42px,6vw,128px);line-height:1.08;margin:0 0 1rem}strong{color:#ffc78f;font-weight:650}p{font-size:clamp(19px,2.3vw,42px);margin:0 0 1rem;color:#d8d2c9}.display{display:grid;grid-template-columns:1.5fr 1fr;align-items:center;gap:5vw;text-align:left}.qr{text-align:center}.qr svg{width:min(34vw,62vh);max-width:100%;border-radius:12px;display:block;margin:0 auto 1rem}.qr p{font-size:clamp(18px,2vw,42px);margin:0}.choices{max-width:470px}.choices h1{font-size:44px;margin-bottom:2rem}.choice{display:flex;align-items:center;gap:18px;text-align:left;text-decoration:none;color:#f8f4ed;padding:22px;border:1px solid #49433e;border-radius:12px;margin:12px 0;font-size:23px;font-weight:600}.choice:hover,.choice:focus-visible{border-color:#ffc78f}.choice svg{width:38px;height:38px;flex:none}.small{font-size:16px;color:#aaa}.small a{color:#ffc78f}@media(max-width:700px){.display{grid-template-columns:1fr;text-align:center;gap:36px}.qr svg{width:min(70vw,360px)}main{padding:8vw}}</style><body><main class=\"choices\"><h1>Android download</h1><p class=\"small\">No public APK is available from the official release feed right now.</p><a class=\"choice\" href=\"https://github.com/AaryanK/DragonZpyder/releases\">Check official releases</a><a class=\"choice\" href=\"/\">Open website</a></main></body></html>", status_code=503, headers={"Cache-Control": "no-store"})

    if route=="/push-sw.js" and request.method in ("GET","HEAD"):
        return Response("""self.addEventListener('push',event=>{event.waitUntil(self.registration.showNotification('DragonZpyder', {body:'Scheduled work has a recorded update. Open your workspace to check.',icon:'/app-icon-192.png',tag:'dz-workflow-update',data:{path:'/app'}}));});
self.addEventListener('notificationclick',event=>{event.notification.close();event.waitUntil((async()=>{const windows=await self.clients.matchAll({type:'window',includeUncontrolled:true});for(const client of windows){if(new URL(client.url).origin===self.location.origin&&new URL(client.url).pathname==='/app'){await client.focus();return;}}await self.clients.openWindow('/app');})());});""",media_type="text/javascript",headers={"Cache-Control":"no-store","Service-Worker-Allowed":"/"})

    file_route = PUBLIC_PAGES.get(route, route)
    if request.method in ("GET", "HEAD") and route.startswith("/assets/"):
        # Only serve hashed assets emitted by Vite, never arbitrary files.
        assets = (DIST / "assets").resolve()
        target = (DIST / route.lstrip("/")).resolve()
        if target.is_relative_to(assets) and target.is_file():
            return FileResponse(target, headers={"cache-control": "public, max-age=31536000, immutable"})
    if request.method in ("GET", "HEAD") and file_route in STATIC:
        if file_route in ("/index.html", "/app.html", "/account.html",
                          "/app.webmanifest", "/app-icon-192.png", "/app-icon-512.png",
                          "/brand-icon.png", "/brand-logo.png", "/brand-operly.png", "/dz-mark.svg", "/favicon-16.png", "/favicon-32.png"):
            target = DIST / file_route.lstrip("/")
            if not target.is_file():
                return JSONResponse({"detail": {"code": "FRONTEND_UNAVAILABLE",
                                               "message": "React build is unavailable."}},
                                    status_code=503, headers={"cache-control": "no-store"})
        else:
            target = ROOT / file_route.lstrip("/")
        if target.is_file():
            media_types = {".html": "text/html", ".js": "text/javascript", ".css": "text/css",
                           ".xml": "application/xml", ".txt": "text/plain",
                           ".webmanifest": "application/manifest+json", ".png": "image/png", ".svg": "image/svg+xml"}
            return FileResponse(target, media_type=media_types.get(target.suffix),
                                headers={"cache-control": "no-store" if target.suffix in
                                         (".html", ".js", ".css") else "public, max-age=300"})
    if request.method in ("GET","HEAD") and not route.startswith(("/api/","/dz/","/internal/","/mesh/","/assets/")) and "text/html" in request.headers.get("accept",""):
        return HTMLResponse("""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Page not found · DragonZpyder</title><style>body{font:16px system-ui,sans-serif;margin:0;min-height:100vh;display:grid;place-items:center;background:#171717;color:#f6f3ef}main{max-width:480px;padding:32px}img{width:48px;height:48px}h1{font-size:38px;letter-spacing:-.04em;margin:24px 0 12px}p{color:#c5c0bc;line-height:1.6}a{display:inline-block;color:#ffc69e;margin:12px 16px 0 0}a:focus-visible{outline:2px solid #ffc69e;outline-offset:4px}@media(prefers-color-scheme:light){html:not([data-theme="dark"]) body{background:#faf8f5;color:#222}html:not([data-theme="dark"]) p{color:#57504b}html:not([data-theme="dark"]) a{color:#a53708}}html[data-theme="light"] body{background:#faf8f5;color:#222}html[data-theme="light"] p{color:#57504b}html[data-theme="light"] a{color:#a53708}main{width:min(480px,calc(100% - 64px));box-sizing:border-box;border:1px solid #ff713833;border-radius:24px;background:linear-gradient(135deg,#ff71380c,transparent);box-shadow:0 20px 70px #ff713812}a{padding:10px 14px;border:1px solid currentColor;border-radius:10px;text-decoration:none}</style><script>try{const t=localStorage.getItem("dragonzpyder:workspace-theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch{}</script></head><body><main><img src="/brand-icon.png" alt="DragonZpyder"><p>404 · Page not found</p><h1>This page isn't available.</h1><p>The address may have changed or the page no longer exists.</p><a href="/">Home</a><a href="/app">Open workspace</a></main></body></html>""",status_code=404,headers={"Cache-Control":"no-store"})
    return JSONResponse({"detail": {"code": "NOT_FOUND", "message": "Page not found."}}, status_code=404)
