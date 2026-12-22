"""Observe completed first-party HTTP operations without endpoint publishers.

HTTP observations are intentionally not domain/transaction receipts. The
existing native event outbox and Hatchet dispatch own delivery and execution.
"""
from __future__ import annotations

import asyncio
import logging
import json
import re
from uuid import uuid4

from fastapi.routing import APIRoute

from . import event_registry

log = logging.getLogger(__name__)
_CAPTURE = "dz.native_api_event.capture"
_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
_pool = None


def eligible_path(path):
    """Policy boundary, not an endpoint-by-endpoint publisher allowlist."""
    if path.startswith("/v2/personal/"):
        # Authentication, health/telemetry, credential and trigger-discovery
        # traffic are not Personal business activity. Exclude retired aliases.
        relative = path.removeprefix("/v2/personal/")
        return not (
            relative in {"session", "status", "client-activity", "events"}
            or relative.startswith(("event-subscriptions", "voice/openrouter/", "voice/modular/"))
            or relative.endswith(("/telemetry", "/delivery-receipt", "/connector-grant"))
        )
    # This namespace is the first-party Apps browser adapter, not the general
    # internal service API. OAuth redirects/credentials are never observable.
    return path.startswith("/internal/mcp/connections") or path.startswith("/internal/mcp/actions")


def mounted_routes(routes):
    """Yield effective HTTP route metadata on eager and lazy FastAPI routers.

    Recent FastAPI versions keep included routers in the route table and
    materialize their effective prefixes lazily. Use their effective contexts
    (including hidden but eligible first-party Apps routes), not OpenAPI or
    request URL instances. Feature-detect to preserve eager-render versions.
    """
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
            continue
        contexts = getattr(route, "effective_route_contexts", None)
        if callable(contexts):
            for context in contexts():
                if isinstance(getattr(context, "original_route", None), APIRoute):
                    yield context


def matched_template(scope):
    """Use the trusted match's effective template, not user URL parameters."""
    original = scope.get("route")
    if not isinstance(original, APIRoute):
        return None
    context = scope.get("fastapi", {}).get("effective_route_context")
    if context is not None:
        if getattr(context, "original_route", None) is not original:
            return None
        return context.path
    return original.path


_METHOD_LABELS = {"GET":"Read", "POST":"Submit", "PUT":"Update", "PATCH":"Update", "DELETE":"Delete"}
_ROUTE_ACTIONS = frozenset("get read list create save update change patch put delete remove forget upload download open write submit cancel resume register unregister invite join start end turn confirm suggest install toggle apply reset rename revise assign unassign reclaim probe approve disconnect complete stop verify".split())


def _route_spec(route, method):
    """Derive discoverable language from trusted mounted route metadata.

    Only names, short explicit summaries and route templates are used, not
    request values or arbitrary endpoint docstrings. A fallback POST is merely
    a submission, not automatically a committed creation.
    """
    path = route.path
    personal = path.startswith("/v2/personal/")
    relative = path.removeprefix("/v2/personal/") if personal else path.removeprefix("/internal/mcp/")
    parts = [re.sub(r"[-_]+", " ", p) for p in relative.split("/") if p and not p.startswith("{")]
    category = (parts[0].capitalize() if parts else "Personal") if personal else "Connected applications"
    name = re.sub(r"[-_]+", " ", route.name).strip()
    summary = getattr(route, "summary", None)
    label = " ".join(summary.split())[:140] if isinstance(summary, str) and summary.strip() else name
    words = label.casefold().split()
    if not words or words[0] not in _ROUTE_ACTIONS:
        label = _METHOD_LABELS[method] + " " + (" ".join(parts) or "personal resource")
    elif len(words) == 1:
        label += " " + " ".join(p for p in parts if p.casefold() != words[0])
    label = label.strip()
    title = label[0].upper() + label[1:]
    description = (
        f"{title}. Observes a completed successful authenticated HTTP {method} {path} request. "
        "Does not establish a committed business outcome, UI gesture or background task completion."
    )
    if event_registry.supports_api_context(operation_type(method,path)):
        description += " Confirmed context-enabled subscriptions may receive classified resource metadata when available."
    if method == "GET":
        description += " Background retrieval or prefetching can also trigger this event."
    return event_registry.EventSpec("native_api", description, {"status_code": "integer"},
                                    title, category, tuple(dict.fromkeys((name, " ".join(parts), title))))


def configure_routes(routes):
    """Register actual mounted route templates, never caller-supplied paths.

    Method + route template is the stable default identity. Renaming a route
    requires a subscription migration or a preserved compatibility route.
    """
    specs = {}
    for route in mounted_routes(routes):
        if not eligible_path(route.path):
            continue
        if not route.include_in_schema and not route.path.startswith("/internal/mcp/"):
            continue
        for method in sorted(route.methods & _METHODS):
            event_type = operation_type(method, route.path)
            specs.setdefault(event_type, _route_spec(route, method))
    event_registry.set_api_events(specs)
    return specs


def operation_type(method, path):
    return f"api.{method.lower()}:{path}"


def record_authenticated_owner(request, owner):
    """Called only after the canonical session/CSRF resolver succeeds."""
    capture = getattr(request, "scope", {}).get(_CAPTURE)
    if capture is None:
        return
    if "owner" in capture and capture["owner"] != owner:
        capture["owner"] = None  # Ambiguous identities fail closed.
        capture.pop("request",None)
    else:
        capture["owner"] = owner
        # Keep only a request-local reference. FastAPI already parsed its body;
        # do not read or copy anything before an active context grant matches.
        capture["request"] = request


async def start(routes, dsn):
    """One small pool per API process; no connection setup on every request."""
    global _pool
    from . import hatchet_library_events as events
    if not events.ready():
        return
    try:
        import asyncpg
        async with asyncio.timeout(5):
            _pool = await asyncpg.create_pool(dsn, min_size=1, max_size=8,
                                              command_timeout=1)
        specs = configure_routes(routes)
        if not specs:
            raise RuntimeError("No eligible mounted HTTP operations")
        log.info("Native HTTP event observation ready operations=%d", len(specs))
    except Exception:
        await close()
        log.warning("Native HTTP event observation unavailable")


async def close():
    global _pool
    event_registry.set_api_events({})
    pool, _pool = _pool, None
    if pool is not None:
        try:
            async with asyncio.timeout(5):
                await pool.close()
        except Exception:
            pool.terminate()


async def context_requested(owner,event_type):
    """Read authoritative active confirmed context grants without a cache."""
    if _pool is None or not event_registry.supports_api_context(event_type):
        return False
    try:
        async with asyncio.timeout(1):
            async with _pool.acquire() as db:
                return bool(await db.fetchval("""SELECT EXISTS(SELECT 1 FROM dz_event_subscriptions
                    WHERE owner_id=$1 AND event_type=$2 AND state='active'
                    AND plan->>'include_event_context'='true'
                    AND activated_at<=clock_timestamp()
                    AND (expires_at IS NULL OR expires_at>clock_timestamp())
                    AND (max_runs IS NULL OR claimed_runs<max_runs))""",owner,event_type))
    except Exception:
        log.warning("Native HTTP event context lookup unavailable")
        return False


def observed_context(kind,capture,scope,body):
    """Only complete bounded JSON, never multipart, streaming or raw bytes."""
    from uuid import UUID
    context={}
    try:
        request=capture.get("request")
        raw=getattr(request,"_body",None)
        if isinstance(raw,bytes) and len(raw)<=32000 and request.headers.get("content-type","").split(";")[0].strip().lower()=="application/json":
            value=event_registry.project_context(json.loads(raw))
            if value:
                context["request"]=value
    except (ValueError,TypeError,RecursionError,UnicodeError):
        pass
    try:
        # Matched route parameters are framework-owned; not the raw URL.
        path={key:str(val) if isinstance(val,UUID) else val for key,val in scope.get("path_params",{}).items()}
        value=event_registry.project_context(path)
        if value:
            context["path_parameters"]=value
    except (ValueError,TypeError,RecursionError,UnicodeError):
        pass
    try:
        if isinstance(body,bytes) and len(body)<=32000:
            value=event_registry.project_context(json.loads(body))
            if value:
                context["response"]=value
    except (ValueError,TypeError,RecursionError,UnicodeError):
        pass
    try:
        return event_registry.validate_api_context(kind,context) or None
    except (ValueError,TypeError,RecursionError,UnicodeError):
        return None


async def emit(owner, event_type, status, context=None):
    """An indexed conditional insert: no subscription means no outbox row.

    Never cache a negative subscription result: a different replica may have
    just committed a confirmation. The shared DB is the authority. A retry of
    a delivered outbox ID is deduplicated by the existing event dispatcher.
    """
    from . import hatchet_library_events as events
    if _pool is None or not events.ready():
        return
    data={"status_code":status}
    if context is not None:
        data["context"]=event_registry.validate_api_context(event_type,context)
    event_registry.validate_data(event_type,data)
    occurrence = uuid4()
    try:
        async with asyncio.timeout(1):
            async with _pool.acquire() as db:
                event_id = await db.fetchval(
                    """INSERT INTO dz_event_outbox(event_id,owner_id,event_type,subject,data,event_lineage)
                    SELECT $1,$2,$3,$1,CASE WHEN $6::jsonb IS NOT NULL AND EXISTS (
                        SELECT 1 FROM dz_event_subscriptions WHERE owner_id=$2 AND event_type=$3 AND state='active'
                        AND plan->>'include_event_context'='true' AND activated_at<=clock_timestamp()
                        AND (expires_at IS NULL OR expires_at>clock_timestamp())
                        AND (max_runs IS NULL OR claimed_runs<max_runs)
                    ) THEN jsonb_build_object('status_code',$4::int,'context',$6::jsonb)
                    ELSE jsonb_build_object('status_code',$4::int) END,$5::uuid[]
                    WHERE EXISTS (
                        SELECT 1 FROM dz_event_subscriptions
                        WHERE owner_id=$2 AND event_type=$3 AND state='active'
                        AND activated_at<=clock_timestamp()
                        AND (expires_at IS NULL OR expires_at>clock_timestamp())
                        AND (max_runs IS NULL OR claimed_runs<max_runs)
                    ) ON CONFLICT DO NOTHING RETURNING event_id""",
                    occurrence, owner, event_type, status, list(events.current_event_lineage.get()),
                    json.dumps(context,ensure_ascii=False) if context is not None else None,
                )
    except Exception:
        # Metadata observation cannot change a completed business response.
        # A crash/unavailable DB before this write can lose the observation.
        log.warning("Native HTTP event outbox write unconfirmed")
        return
    if event_id is not None:
        try:
            # Existing durable retry path handles an unconfirmed immediate wake.
            async with asyncio.timeout(6):
                await events.flush_outbox(event_id)
        except Exception:
            log.warning("Native HTTP event wake unconfirmed")


class NativeApiEventMiddleware:
    """Observe only completed 2xx HTTP responses with a resolved first-party owner.

    Only a matching confirmed context grant permits a bounded JSON metadata
    projection. No raw headers, cookies, streaming bodies or credentials.
    Streaming failures cannot emit.
    """

    def __init__(self, app, *, publisher=None, context_lookup=None):
        self.app = app
        self.publisher = publisher
        self.context_lookup = context_lookup or context_requested

    async def __call__(self, scope, receive, send):
        publisher = self.publisher or (emit if _pool is not None else None)
        if (publisher is None or scope["type"] != "http"
                or scope.get("method") not in _METHODS
                or not scope.get("path", "").startswith(("/v2/personal/", "/internal/mcp/"))):
            return await self.app(scope, receive, send)
        capture = {}
        scope[_CAPTURE] = capture
        status = None
        completed = False
        json_response = False
        streamed = False

        async def observe(message):
            nonlocal status, completed, json_response, streamed
            if message["type"] == "http.response.start":
                status = message["status"]
                json_response=any(k.lower()==b"content-type" and v.split(b";")[0].strip().lower()==b"application/json"
                                  for k,v in message.get("headers",[]))
            if message["type"]=="http.response.body" and message.get("more_body",False):
                streamed=True
            # Deliver the original response unchanged, including streams.
            await send(message)
            if (message["type"] == "http.response.body"
                    and not message.get("more_body", False) and not completed):
                completed = True
                owner = capture.get("owner")
                template = matched_template(scope)
                if not owner or not template or not 200 <= (status or 0) < 300:
                    return
                kind = operation_type(scope["method"], template)
                if not event_registry.is_api_event(kind):
                    return
                try:
                    context=None
                    if (json_response and not streamed and event_registry.supports_api_context(kind)
                            and await self.context_lookup(owner,kind)):
                        context=observed_context(kind,capture,scope,message.get("body"))
                    if context is None:
                        await publisher(owner, kind, status)
                    else:
                        await publisher(owner, kind, status, context)
                except Exception:
                    log.warning("Native HTTP event observation unconfirmed")

        try:
            await self.app(scope, receive, observe)
        finally:
            scope.pop(_CAPTURE, None)
