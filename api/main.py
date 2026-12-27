"""DragonZpyder's private, OpenAI-compatible model gateway (FastAPI).

The gateway authenticates backend callers; Operly remains responsible for
organisation, workspace, and user permissions. It never trusts browser cookies.
"""
import asyncio
import json
import logging
import hmac
import math
import os
import re
import time
from uuid import UUID, uuid4
from contextlib import asynccontextmanager, nullcontext
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from observability import setup_telemetry, shutdown_telemetry, inference_span, span_trace_id
from usage_ledger import ledger, token_usage
from provider_gateway import provider_request
from agent_platform.gateway_protocol import (validate_agent_body, validate_agent_response, AgentProtocolError,
                                            MAX_AGENT_TOOLS, REQUEST_SHAPE_CODE, MAX_AGENT_REQUEST_BYTES)
from agent_platform.router import router as agent_router
from agent_platform import native_api_events
from identity.router import router as identity_public_keys_router
from identity.http_bridge import router as identity_http_bridge_router
from identity.browser_authorize import router as identity_browser_authorize_router
from identity.login_http import router as identity_login_router
from identity.provider_http import router as identity_provider_router
from identity.mobile_provider import router as identity_mobile_router
from identity.pending_proof_http import router as identity_pending_proof_router
from identity.native_recovery_http import router as native_recovery_router
from identity.active_recovery_http import router as active_recovery_router
from identity.relying_party_status import router as relying_party_status_router
from agent_platform.personal_bridge import router as operly_personal_bridge_router
from agent_platform.first_party_chat import router as first_party_chat_router
from agent_platform.frontend_diagnostics import router as frontend_diagnostics_router
from agent_platform.personal_history_http import router as personal_history_router
from agent_platform.first_party_voice import router as first_party_voice_router, cleanup_expired_voice
from agent_platform.modular_voice import router as modular_voice_router, cleanup_expired_modular
from agent_platform.openrouter_voice import router as openrouter_voice_router, prepare_production_schema
from agent_platform.workspace_bridge import router as operly_workspace_bridge_router
from agent_platform.mcp_connection_http import router as mcp_connection_router
from agent_platform.openrouter_spend_guard import PaidTestBudgetError, require_paid_test_cap
from agent_platform.provider_pacing import AgentProviderPacer
from agent_platform.gateway_parent_budget import ParentBudgetGateway
from agent_platform.budget_reservations import BudgetExceeded

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_BYTES = 160_000
MODEL_PATTERN = re.compile(r"^[a-zA-Z0-9_.:/-]{3,100}$")


class GatewayError(Exception):
    def __init__(self, status: int, message: str, *, retry_after: int | None = None,
                 code: str | None = None):
        self.status = status
        self.message = message
        self.retry_after = retry_after
        self.code = code


class Runtime:
    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.hour_started = time.monotonic()
        self.calls = 0
        self.pending = 0
        self.concurrency = max(1, min(128, int(os.getenv("DRAGONZPYDER_API_CONCURRENCY", "12"))))

    async def charge(self) -> bool:
        async with self.lock:
            now = time.monotonic()
            if now - self.hour_started >= 3600:
                self.hour_started, self.calls = now, 0
            limit = max(1, min(1000, int(os.getenv("DRAGONZPYDER_RUNTIME_CALLS_PER_HOUR", "120"))))
            if self.calls >= limit:
                return False
            self.calls += 1
            return True

    async def enter(self) -> bool:
        async with self.lock:
            if self.pending >= self.concurrency:
                return False
            self.pending += 1
            return True

    async def leave(self) -> None:
        async with self.lock:
            self.pending = max(self.pending - 1, 0)


runtime = Runtime()
agent_pacer = AgentProviderPacer(concurrency=8 if os.getenv("RAILWAY_ENVIRONMENT_NAME") == "production" else 2, spacing_s=0.4)
parent_budget = ParentBudgetGateway()
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_telemetry()
    await ledger.open()
    await parent_budget.open()
    log.warning("Atomic parent-budget gateway status=%s",
                "ready" if parent_budget.active else "disabled")
    admin_trace_writer=None
    app.state.admin_records_ready=False
    if len(os.getenv("DRAGONZPYDER_ADMIN_TOKEN",""))>=40:
        try:
            from admin_records import prepare
            await prepare()
            app.state.admin_records_ready=True
            from service_telemetry import drain,enabled as trace_enabled
            if trace_enabled():admin_trace_writer=asyncio.create_task(drain())
        except Exception:
            log.warning("Admin records storage unavailable; ordinary API unaffected")
    agent_runtime = None
    mcp_pool = None
    try:
        if os.getenv('DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED') == '1':
            from agent_platform.mcp_connections import (require_gate, CredentialCipher,
                OAuthConnectionManager)
            import asyncpg
            require_gate()
            dsn = os.getenv('DRAGONZPYDER_MCP_DATABASE_URL', '')
            if not dsn.startswith(('postgres://', 'postgresql://')):
                raise RuntimeError('Dedicated MCP credential PostgreSQL is required')
            mcp_pool = await asyncpg.create_pool(dsn, min_size=1, max_size=5,
                                                  command_timeout=20)
            app.state.mcp_connections = OAuthConnectionManager(mcp_pool, CredentialCipher())
            # Test the real production launcher without OAuth data or credentials.
            # Failure does not take down unrelated chat; requests still fail closed.
            from agent_platform.mcp_network_boundary import run_operation
            try:
                async with asyncio.timeout(12):
                    check = await run_operation({'op':'check'})
                    if check != {'ready':True}:
                        raise RuntimeError('Invalid namespace attestation')
                log.info('MCP production namespace startup preflight passed')
                # Public metadata only; no client secret/token is used. Verify
                # the real transport, not just process namespace creation.
                from agent_platform.mcp_connections import reviewed_providers, discover_oauth
                from agent_platform.mcp_network_boundary import ReviewedOAuthTransport
                provider = reviewed_providers().get('github')
                if provider is not None:
                    async with asyncio.timeout(25):
                        async with httpx.AsyncClient(transport=ReviewedOAuthTransport(provider), trust_env=False, follow_redirects=False) as client:
                            metadata = await discover_oauth(provider, client)
                    if metadata.get('issuer') != provider.issuer:
                        raise RuntimeError('Invalid OAuth discovery attestation')
                    log.info('MCP production GitHub OAuth discovery preflight passed')
            except Exception as exc:
                log.warning('MCP production namespace startup preflight failed type=%s', type(exc).__name__)
        if os.getenv("DRAGONZPYDER_AGENTS_ENABLED") == "1":
            from agent_platform.runtime import AgentRuntime
            agent_runtime = AgentRuntime()
            await agent_runtime.start()
            app.state.agent_runtime = agent_runtime
        app.state.external_callers_ready=False
        if agent_runtime is not None and os.getenv("DRAGONZPYDER_EXTERNAL_CALLERS_ENABLED")=="1":
            try:
                from agent_platform.external_callers import prepare
                async with asyncio.timeout(10):
                    await prepare()
                app.state.external_callers_ready=True
            except Exception:
                log.warning("External caller API unavailable; native chat unaffected")
        app.state.external_workflows_ready=False
        if app.state.external_callers_ready:
            try:
                from agent_platform.external_workflows import prepare as prepare_external_workflows
                async with asyncio.timeout(10):
                    await prepare_external_workflows()
                app.state.external_workflows_ready=True
            except Exception:
                log.warning("External durable workflow storage unavailable")
        app.state.personal_memory_ready=False
        if (agent_runtime is not None and os.getenv("DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED")=="1"
                and os.getenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED")=="1"):
            try:
                from agent_platform.first_party_chat import _conversation_db
                from agent_platform.memory import prepare_native_memory
                async with asyncio.timeout(10):
                    async with _conversation_db() as db:
                        await prepare_native_memory(db)
                app.state.personal_memory_ready=True
                log.info("Personal memory storage ready")
            except Exception:
                log.warning("Personal memory storage unavailable; ordinary chat unaffected")
        app.state.personal_appearance_ready=False
        if (agent_runtime is not None and os.getenv("DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED")=="1"
                and os.getenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED")=="1"):
            try:
                from agent_platform.first_party_chat import _conversation_db
                from agent_platform.product_appearance import prepare_appearance
                async with asyncio.timeout(10):
                    async with _conversation_db() as db:
                        await prepare_appearance(db)
                app.state.personal_appearance_ready=True
            except Exception:
                log.warning("Personal appearance storage unavailable; ordinary chat unaffected")
        app.state.personal_projects_ready=False
        if (agent_runtime is not None and os.getenv("DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED")=="1"
                and os.getenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED")=="1"):
            try:
                from agent_platform.first_party_chat import _conversation_db, prepare_projects
                async with asyncio.timeout(10):
                    async with _conversation_db() as db:
                        await prepare_projects(db)
                app.state.personal_projects_ready=True
            except Exception:
                log.warning("Personal project storage unavailable; ordinary chat unaffected")
        app.state.personal_project_plans_ready=False
        if app.state.personal_projects_ready:
            try:
                from agent_platform.first_party_chat import _conversation_db
                from agent_platform.project_planning import prepare_project_plans
                async with asyncio.timeout(10):
                    async with _conversation_db() as db:
                        await prepare_project_plans(db)
                app.state.personal_project_plans_ready=True
            except Exception:
                log.warning("Project planning storage unavailable; existing projects unaffected")
        app.state.personal_conversation_layouts_ready=False
        if app.state.personal_projects_ready:
            try:
                from agent_platform.first_party_chat import _conversation_db, prepare_conversation_layouts
                async with asyncio.timeout(10):
                    async with _conversation_db() as db:
                        await prepare_conversation_layouts(db)
                app.state.personal_conversation_layouts_ready=True
            except Exception:
                log.warning("Conversation layout storage unavailable; project layouts unaffected")
        app.state.personal_shared_applications_ready=False
        if app.state.personal_projects_ready:
            try:
                from agent_platform.first_party_chat import _conversation_db, prepare_shared_applications
                async with asyncio.timeout(10):
                    async with _conversation_db() as db:
                        await prepare_shared_applications(db)
                app.state.personal_shared_applications_ready=True
            except Exception:
                log.warning("Independent shared application storage unavailable; other personal capabilities unaffected")
        app.state.personal_extensions_ready=False
        if app.state.personal_shared_applications_ready:
            try:
                from agent_platform.first_party_chat import _conversation_db, prepare_personal_extensions
                async with asyncio.timeout(10):
                    async with _conversation_db() as db:
                        await prepare_personal_extensions(db)
                app.state.personal_extensions_ready=True
            except Exception:
                log.warning("Personal extension registry unavailable; other capabilities unaffected")
        app.state.personal_named_workspaces_ready=False
        if app.state.personal_conversation_layouts_ready and os.getenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED")=="1":
            try:
                from agent_platform.first_party_chat import _conversation_db, prepare_named_workspaces
                async with asyncio.timeout(10):
                    async with _conversation_db() as db:
                        await prepare_named_workspaces(db)
                app.state.personal_named_workspaces_ready=True
            except Exception:
                log.warning("Named workspace storage unavailable; chat and existing layouts unaffected")
        app.state.personal_workspace_values_ready=False
        if app.state.personal_projects_ready and os.getenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED")=="1":
            try:
                from agent_platform.first_party_chat import _conversation_db, prepare_workspace_values
                async with asyncio.timeout(10):
                    async with _conversation_db() as db:
                        await prepare_workspace_values(db)
                app.state.personal_workspace_values_ready=True
            except Exception:
                log.warning("Workspace value storage unavailable; chat and layouts unaffected")
        async with httpx.AsyncClient(timeout=90.0, follow_redirects=False) as client:
            app.state.http = client
            if (os.getenv("RAILWAY_ENVIRONMENT_NAME") == "staging" and
                    os.getenv("DRAGONZPYDER_STAGING_PAID_TEST_CAP_USD") == "0.50"):
                try:
                    cap, remaining = await require_paid_test_cap(
                        client, os.getenv("OPENROUTER_API_KEY", "")
                    )
                except PaidTestBudgetError as error:
                    # This is a static, authored reason code: no key, provider
                    # payload, provider user ID or prompt is emitted.
                    log.warning("Staging OpenRouter cap preflight=%s", str(error))
                else:
                    log.warning(
                        "Staging OpenRouter cap preflight=verified limit_usd=%s remaining_usd=%s",
                        cap, remaining,
                    )
            await prepare_production_schema()
            if agent_runtime is not None and os.getenv("DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED")=="1":
                from agent_platform.conversation_titles import prepare as prepare_conversation_titles
                from agent_platform.first_party_chat import _conversation_db
                await prepare_conversation_titles(_conversation_db)
            from agent_platform.first_party_chat import prepare_execution_progress
            await prepare_execution_progress()
            from agent_platform.hatchet_cron import prepare as prepare_native_cron
            await prepare_native_cron()
            from agent_platform.hatchet_library_events import prepare as prepare_library_events
            await prepare_library_events()
            await native_api_events.start(app.routes, os.getenv("DRAGONZPYDER_AGENT_DATABASE_URL", ""))
            from agent_platform.computer_admission import prepare_sandbox_capacity_schema
            await prepare_sandbox_capacity_schema()
            from agent_platform.native_dag import prepare_dag_schema
            await prepare_dag_schema()
            voice_cleanup = asyncio.create_task(cleanup_expired_voice(client))
            modular_cleanup = asyncio.create_task(cleanup_expired_modular())
            try:
                yield
            finally:
                voice_cleanup.cancel()
                modular_cleanup.cancel()
                await asyncio.gather(voice_cleanup, modular_cleanup, return_exceptions=True)
    finally:
        if admin_trace_writer is not None:
            admin_trace_writer.cancel()
            await asyncio.gather(admin_trace_writer,return_exceptions=True)
        await native_api_events.close()
        if mcp_pool is not None:
            await mcp_pool.close()
        if agent_runtime is not None:
            await agent_runtime.close()
        await parent_budget.close()
        await ledger.close()
        shutdown_telemetry()


app = FastAPI(title="DragonZpyder API", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.include_router(identity_public_keys_router)
app.include_router(identity_http_bridge_router)
app.include_router(identity_browser_authorize_router)
app.include_router(identity_login_router)
app.include_router(identity_provider_router)
app.include_router(identity_mobile_router)
app.include_router(identity_pending_proof_router)
app.include_router(native_recovery_router)
app.include_router(active_recovery_router)
app.include_router(relying_party_status_router)
app.include_router(agent_router)
from agent_platform.external_callers import router as external_caller_router
app.include_router(external_caller_router)
from agent_platform.external_workflows import router as external_workflow_router
app.include_router(external_workflow_router)
app.include_router(operly_personal_bridge_router)
app.include_router(first_party_chat_router)
app.include_router(frontend_diagnostics_router)
from agent_platform.artifact_http import router as artifact_router
app.include_router(artifact_router)
app.include_router(personal_history_router)
app.include_router(first_party_voice_router)
app.include_router(modular_voice_router)
app.include_router(openrouter_voice_router)
app.state.provider_runtime = runtime
from agent_platform.native_workflows import router as native_workflows_router
app.include_router(native_workflows_router)
from agent_platform.hatchet_cron import router as native_cron_router
app.include_router(native_cron_router)
from agent_platform.hatchet_library_events import router as library_event_router
app.include_router(library_event_router)
app.include_router(operly_workspace_bridge_router)
app.include_router(mcp_connection_router)


@app.middleware("http")
async def headers(request: Request, call_next):
    # Only fixed Personal chat routes; no untrusted header or body identity.
    # This in-memory observation is persisted later only after owner admission.
    if request.method=="POST" and request.url.path in ("/v2/personal/chat","/v2/personal/chat/stream"):
        from agent_platform.request_trace import TraceEvents, enabled as structured_trace_enabled
        if structured_trace_enabled():
            request.state.dz_ingress_trace=TraceEvents()
            request.state.dz_ingress_trace.lifecycle("api_ingress","attempted")
    # Direct native/bridge calls bypass the browser proxy. Bound the JSON body
    # before FastAPI parses base64; require length framing for audio turns.
    if request.method=="POST" and re.fullmatch(r"/v2/personal/voice/(?:sessions|openrouter)/[0-9a-f-]{36}/turn",request.url.path):
        length=request.headers.get("content-length","")
        if request.headers.get("transfer-encoding") or not re.fullmatch(r"[0-9]{1,8}",length):
            return JSONResponse({"detail":"Voice turn requires bounded Content-Length"},status_code=411,headers={"cache-control":"no-store"})
        if int(length)>7_700_000:
            return JSONResponse({"detail":"Voice utterance exceeds bound"},status_code=413,headers={"cache-control":"no-store"})
    from admin_records import area_for,should_record,record,log_event
    eligible=request.url.path not in ("/internal/admin/error-event","/internal/admin/service-trace")
    async def observe_error(status,category):
        if not eligible or not should_record(status):
            return
        fields=("api",area_for(request.url.path),request.method,status,category)
        if getattr(request.app.state,"admin_records_ready",False):
            await record(*fields)
        else:
            # Preserve sanitized service-log evidence even if schema initialization
            # failed. Never attempt a database write when the journal is not ready.
            log_event(*fields)
    try:
        response = await call_next(request)
    except Exception:
        await observe_error(500,"unhandled_exception")
        raise
    await observe_error(response.status_code,"http_error")
    response.headers["x-content-type-options"] = "nosniff"
    response.headers["referrer-policy"] = "no-referrer"
    response.headers["cache-control"] = "no-store"
    # Do not grant credentialed browser CORS to the private inference API.
    response.headers["access-control-allow-origin"] = "null"
    return response


app.add_middleware(native_api_events.NativeApiEventMiddleware)
from service_telemetry import ServiceTraceMiddleware
app.add_middleware(ServiceTraceMiddleware)

def denied(status: int, message: str, *, code: str | None = None) -> JSONResponse:
    return JSONResponse({"error": {"message": message, "type": "dragonzpyder_inference_error", "code": code if code is not None else status}}, status_code=status)


def models() -> list[str]:
    raw = os.getenv("DRAGONZPYDER_RUNTIME_ALLOWED_MODELS", "openai/gpt-oss-120b")
    return list(dict.fromkeys(x for item in raw.split(",") if (x := item.strip()) and MODEL_PATTERN.fullmatch(x)))[:20]


def caller_identity(request: Request) -> str | None:
    """Derive the app ID from an operator-issued secret, never a browser header."""
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        return None
    bearer = header[7:]
    # A separately rotated token authenticates only the private agent
    # inference protocol. Do not grant provider, admin or legacy API access.
    dedicated_agent = os.getenv("DRAGONZPYDER_AGENT_GATEWAY_SERVICE_TOKEN", "")
    if (request.url.path.startswith("/internal/agent/v1/")
            and os.getenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED") == "1"
            and len(dedicated_agent) >= 40
            and hmac.compare_digest(bearer, dedicated_agent)):
        return "agent-runtime"
    legacy = os.getenv("DRAGONZPYDER_RUNTIME_TOKEN", "")
    if len(legacy) >= 32 and hmac.compare_digest(bearer, legacy):
        return "legacy"
    try:
        keys = json.loads(os.getenv("DRAGONZPYDER_APP_KEYS_JSON", "{}"))
    except ValueError:
        return None
    if not isinstance(keys, dict):
        return None
    for app_id, token in keys.items():
        if (isinstance(app_id, str) and re.fullmatch(r"[a-z0-9_-]{2,60}", app_id)
                and isinstance(token, str) and len(token) >= 32
                and hmac.compare_digest(bearer, token)):
            return app_id
    return None


def authorized(request: Request) -> bool:
    return caller_identity(request) is not None


def admin_authorized(request: Request) -> bool:
    secret = os.getenv("DRAGONZPYDER_ADMIN_TOKEN", "")
    header = request.headers.get("authorization", "")
    return (len(secret) >= 40 and header.startswith("Bearer ") and
            hmac.compare_digest(header[7:], secret))


def valid_body(value: Any) -> dict:
    if not isinstance(value, dict):
        raise GatewayError(400, "Invalid request")
    model = value.get("model")
    if not isinstance(model, str) or model not in models():
        raise GatewayError(403, "Selected model is not enabled by DragonZpyder")
    messages = value.get("messages")
    if not isinstance(messages, list) or not 1 <= len(messages) <= 24:
        raise GatewayError(400, "Invalid message count")
    sanitized = []
    total = 0
    for item in messages:
        if (not isinstance(item, dict) or item.get("role") not in
                ("system", "developer", "user", "assistant") or not isinstance(item.get("content"), str)):
            raise GatewayError(400, "Unsupported role or message content")
        content = item["content"]
        if len(content) > 30000:
            raise GatewayError(413, "Individual message is too long")
        total += len(content)
        sanitized.append({"role": item["role"], "content": content})
    if total > 100000:
        raise GatewayError(413, "Conversation exceeds model input budget")
    max_tokens = value.get("max_tokens", 1200)
    if type(max_tokens) is not int or not 1 <= max_tokens <= 4096:
        raise GatewayError(400, "Output token limit must be 1–4096")
    if any(value.get(k) for k in ("tools", "tool_choice", "stream")):
        raise GatewayError(400, "Tool calling and streaming require separate scoped APIs")
    temperature = value.get("temperature", 0.2)
    if type(temperature) not in (float, int) or not math.isfinite(temperature) or not 0 <= temperature <= 1.5:
        raise GatewayError(400, "Unsupported temperature")
    body = {"model": model, "messages": sanitized, "max_tokens": max_tokens,
            "temperature": temperature, "stream": False}
    if "response_format" in value:
        if value["response_format"] != {"type": "json_object"}:
            raise GatewayError(400, "Only json_object response format is supported")
        body["response_format"] = {"type": "json_object"}
    return body


@app.get("/healthz")
async def healthz():
    configured = bool(os.getenv("DRAGONZPYDER_RUNTIME_TOKEN") and os.getenv("OPENROUTER_API_KEY"))
    return JSONResponse({"service": "dragonzpyder-api", "status": "ready" if configured else "unconfigured"},
                        status_code=200 if configured else 503)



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


def admin_source_gates(root=None):
    """Index literal boolean gate references in the shipped API Python source.

    This is source inventory, not proof of reachability or functional health.
    Never return arbitrary source lines, environment values or credential names.
    """
    import ast
    from pathlib import Path
    root = Path(root) if root is not None else Path(__file__).resolve().parent
    paths = [root / "main.py"]
    for directory in ("agent_platform", "identity"):
        paths.extend(sorted((root / directory).rglob("*.py")))
    gates = {}
    for path in paths[:1200]:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1000000:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            name = node.value
            if not re.fullmatch(r"DRAGONZPYDER_[A-Z0-9_]{1,110}", name):
                continue
            if not name.endswith(("_ENABLED", "_APPROVED", "_ALLOWED", "_ENFORCED")):
                continue
            if any(x in name for x in ("TOKEN", "SECRET", "PASSWORD", "KEY")):
                continue
            places = gates.setdefault(name, [])
            if len(places) < 20:
                places.append({"path": "api/" + path.relative_to(root).as_posix(), "line": node.lineno})
    return [{"flag": name, "references": places,
             "runtime": ("on" if os.getenv(name) == "1" else "off" if os.getenv(name) == "0" else
                         "unset" if os.getenv(name) is None else "other")}
            for name, places in sorted(gates.items())]


def admin_runtime_config(request: Request):
    """Only report allowlisted non-secret booleans from this running process."""
    values = {}
    for name in ADMIN_CONFIG_FLAGS:
        value = os.getenv(name)
        values[name] = ("default_on" if name.endswith("PERSONAL_MEMORY_RECALL_ENABLED") else "unset") if value is None else (
            "on" if value == "1" else "off" if value == "0" else "other")
    return {"flags": values,
            "source_gates": admin_source_gates(),
            "deployed_sha": os.getenv("RAILWAY_GIT_COMMIT_SHA"),
            "dependencies": {name: bool(os.getenv(name)) for name in (
                "HATCHET_CLIENT_TOKEN", "DRAGONZPYDER_AGENT_DATABASE_URL",
                "DRAGONZPYDER_MCP_DATABASE_URL", "DRAGONZPYDER_MCP_FERNET_KEYS",
                "DRAGONZPYDER_SEARXNG_ORIGIN", "DRAGONZPYDER_BRAVE_SEARCH_API_KEY",
                "DRAGONZPYDER_MEMORY_DATABASE_URL", "DRAGONZPYDER_ARTIFACT_KEY_B64",
                "DRAGONZPYDER_COMPUTER_RUNNER_URL", "DRAGONZPYDER_NATIVE_DURABLE_MAX_USD")},
            "native_memory_storage_ready": bool(getattr(request.app.state, "personal_memory_ready", False)),
            "mcp_initialized": getattr(request.app.state, "mcp_connections", None) is not None,
            "agent_initialized": getattr(request.app.state, "agent_runtime", None) is not None}


async def admin_identity_activity(days: int):
    """Count visible non-test identities and live sessions; never select PII."""
    from identity.http_bridge import _identity_db
    try:
        async with asyncio.timeout(10):
            async with _identity_db() as db:
                async with db.transaction(readonly=True):
                    accounts = await db.fetchrow("""SELECT COUNT(*)::int AS total_accounts,
                        COUNT(*) FILTER (WHERE status='active' AND source_active)::int AS active_accounts,
                        COUNT(*) FILTER (WHERE status='pending')::int AS pending_accounts,
                        COUNT(*) FILTER (WHERE status='disabled')::int AS disabled_accounts,
                        COUNT(*) FILTER (WHERE identity_origin='native_google'
                          AND created_at >= now()-($1::int * interval '1 day'))::int AS native_signups
                        FROM identity_accounts WHERE identity_origin <> 'operator_test'""", days)
                    sessions = await db.fetchrow("""SELECT COUNT(*)::int AS live_sessions,
                        COUNT(DISTINCT s.subject)::int AS session_holders
                        FROM identity_browser_sessions s JOIN identity_accounts a ON a.subject=s.subject
                        WHERE a.identity_origin <> 'operator_test' AND a.status='active' AND a.source_active
                          AND s.revoked_at IS NULL AND s.expires_at > now()""")
        # Daily native signups are distinct from current account inventory.
        daily={"state":"unavailable","rows":[]}
        try:
            async with asyncio.timeout(5):
                async with _identity_db() as db:
                    async with db.transaction(readonly=True):
                        series=await db.fetch("""WITH days AS (
                          SELECT ((now() AT TIME ZONE 'UTC')::date-i) AS day
                          FROM generate_series(0,$1::int-1) AS g(i)
                        ), counts AS (
                          SELECT (created_at AT TIME ZONE 'UTC')::date AS day,count(*) AS native_signups
                          FROM identity_accounts WHERE identity_origin='native_google'
                          AND created_at>=(((now() AT TIME ZONE 'UTC')::date-($1::int-1))::timestamp AT TIME ZONE 'UTC')
                          GROUP BY 1
                        ) SELECT days.day::text AS day,coalesce(counts.native_signups,0) AS native_signups
                          FROM days LEFT JOIN counts USING(day) ORDER BY day""",days)
            daily={"state":"available","rows":[dict(r) for r in series]}
        except Exception:
            pass
        return {"state": "available", "accounts": dict(accounts), "sessions": dict(sessions),"daily_signups":daily}
    except Exception:
        return {"state": "unavailable", "accounts": None, "sessions": None}


async def admin_platform_activity(request: Request, days: int):
    """Bounded read-only product aggregates from authoritative native stores.

    Never query account credentials, conversation titles, messages, checkpoint
    state, tool arguments, memory contents, or encrypted payload escrow.
    Each source reports unavailability separately instead of inventing zeros.
    """
    from agent_platform.first_party_chat import _conversation_db, status as personal_status

    async def query_rows(sql, *args):
        try:
            async with asyncio.timeout(8):
                async with _conversation_db() as db:
                    async with db.transaction(readonly=True):
                        records = await db.fetch(sql, *args)
                        return {"state": "available", "rows": [dict(r) for r in records]}
        except Exception:
            # Do not leak DB errors, schemas, DSNs, or customer data.
            return {"state": "unavailable", "rows": []}

    def sandbox_policy_status():
        from agent_platform.computer_admission import ComputerAdmissionPolicy
        try:
            policy=ComputerAdmissionPolicy.from_environment()
            return {"maximum_session_usd":policy.maximum_session_usd,"owner_daily_usd":policy.owner_daily_usd,"global_daily_usd":policy.global_daily_usd,"exposure_mode":"outstanding" if policy.outstanding_only else "utc_daily"}
        except (KeyError,ValueError):
            return {"maximum_session_usd":None,"owner_daily_usd":None,"global_daily_usd":None}

    async def image_admission_status():
        from agent_platform.media_policy import media_provider_key,configured_operations,media_key_ceiling
        from agent_platform.key_budget import verify_key_budget
        model=configured_operations().get("image",("",None))[1]
        key,_=media_provider_key("image")
        if not model:
            return {"model":None,"approved":False,"reason":"image_model_unconfigured"}
        try:
            async with asyncio.timeout(8):
                report=await verify_key_budget(request.app.state.http,key,max_total=media_key_ceiling("image"))
        except Exception:
            report={"approved":False,"reason":"provider_budget_lookup_failed"}
        return {"model":model,**{k:report[k] for k in ("approved","reason","limit_usd","remaining_usd") if k in report}}

    # SQL is static and parameters are bounded by the caller. UTC bucketing.
    requests, daily, conversations, workflows, goals, legacy_graphs, memory, identity_activity, owners, sandbox_allocations,image_admission = await asyncio.gather(
        query_rows("""SELECT status, COUNT(*)::int AS count,
            COUNT(*) FILTER (WHERE cancel_requested)::int AS cancellation_requested
            FROM dz_first_party_chat_requests
            WHERE created_at >= now() - ($1::int * interval '1 day')
            GROUP BY status ORDER BY status""", days),
        query_rows("""SELECT to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS day,
            COUNT(*)::int AS requests,
            COUNT(DISTINCT owner_id)::int AS active_users,
            COUNT(*) FILTER (WHERE status='completed')::int AS completed
            FROM dz_first_party_chat_requests
            WHERE created_at >= now() - ($1::int * interval '1 day')
            GROUP BY 1 ORDER BY 1 LIMIT 91""", days),
        query_rows("""SELECT COUNT(*)::int AS active_conversations,
            COUNT(DISTINCT owner_id)::int AS conversation_owners
            FROM dz_first_party_conversations
            WHERE updated_at >= now() - ($1::int * interval '1 day')""", days),
        query_rows("""SELECT state, COUNT(*)::int AS count FROM dz_native_workflows
            WHERE updated_at >= now() - ($1::int * interval '1 day') OR state IN
            ('preparing','active','inflight','uncertain')
            GROUP BY state ORDER BY state""", days),
        # Legacy retirement inventory is intentionally all-time, including
        # old blocked/inflight rows. Never expose goal IDs or payloads.
        query_rows("""SELECT state, COUNT(*)::int AS count,
            MAX(updated_at)::text AS last_update
            FROM dz_personal_mcp_goals GROUP BY state ORDER BY state"""),
        query_rows("""SELECT state, COUNT(*)::int AS count,
            MAX(updated_at)::text AS last_update
            FROM dz_execution_graphs GROUP BY state ORDER BY state"""),
        query_rows("""SELECT COUNT(*)::int AS saved_entries,
            COUNT(DISTINCT owner_id)::int AS memory_owners,
            COUNT(*) FILTER (WHERE recall_in_chat)::int AS recall_enabled_entries
            FROM dz_personal_memory WHERE created_at >= now() - ($1::int * interval '1 day')""", days),
        admin_identity_activity(days),
        query_rows("""SELECT COUNT(DISTINCT owner_id)::int AS distinct_request_owners
            FROM dz_first_party_chat_requests WHERE created_at >= now() - ($1::int * interval '1 day')""", days),
        query_rows("""SELECT state,COUNT(*)::int AS count,
            COUNT(*) FILTER (WHERE sandbox_id IS NULL)::int AS missing_vm_id,
            COUNT(DISTINCT owner_id)::int AS owners,
            SUM(held_usd)::text AS held_usd
            FROM dz_computer_allocations
            WHERE quota_day=(now() AT TIME ZONE 'UTC')::date OR state IN ('reserved','active','uncertain')
            GROUP BY state ORDER BY state"""),
        image_admission_status(),
    )
    try:
        capabilities = await personal_status()
    except Exception:
        capabilities = None
    return {"days": days, "requests": requests, "daily": daily,
            "conversations": conversations, "workflows": workflows, "goals": goals,
            "legacy_graphs": legacy_graphs,
            "memory": memory, "identity": identity_activity, "request_owners": owners, "capabilities": capabilities,
            "sandbox_allocations":sandbox_allocations,"image_admission":image_admission,
            "sandbox_reservation_policy":sandbox_policy_status(),
            "runtime": {"usage_ledger_ready": bool(ledger.available),
                        "parent_budget_ready": bool(parent_budget.active),
                        "agent_runtime_initialized": getattr(request.app.state, "agent_runtime", None) is not None,
                        "memory_storage_ready": bool(getattr(request.app.state, "personal_memory_ready", False)),
                        "mcp_manager_initialized": getattr(request.app.state, "mcp_connections", None) is not None}}


# The documentation must be registered before the catch-all gateway.
from api_reference import install_api_docs
install_api_docs(app, admin_authorized)


@app.api_route("/{prefix:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"])
async def inference(prefix: str, request: Request):
    if (prefix.strip("/")=="internal/agent/v1/chat/completions"
            and request.method=="POST"
            and caller_identity(request)=="agent-runtime"
            and request.headers.get("x-dz-interaction-modality")=="voice"
            and not request.headers.get("x-dragonzpyder-parent-job-id")):
        # Bound the body before inspecting the requested SDK transport mode.
        raw_length=request.headers.get("content-length","")
        voice_limit = MAX_AGENT_REQUEST_BYTES if os.getenv("RAILWAY_ENVIRONMENT_NAME")=="production" else MAX_BYTES
        if raw_length.isdigit() and int(raw_length)<=voice_limit:
            raw=await request.body()
            if len(raw)<=voice_limit:
                try:decoded=json.loads(raw)
                except (ValueError,UnicodeDecodeError):decoded=None
                if isinstance(decoded,dict) and decoded.get("stream") is True:
                    from fastapi.responses import StreamingResponse
                    from agent_platform.gateway_stream import sdk_events
                    return StreamingResponse(
                        sdk_events(lambda sink: _inference(prefix,request,stream_sink=sink)),
                        media_type="text/event-stream",
                        headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})
    return await _inference(prefix,request)


async def _inference(prefix: str, request: Request, stream_sink=None):
    path = "/" + prefix
    # Admin accounting is a distinct service-to-service scope; the inference
    # token must NEVER confer admin privileges.
    if path == "/internal/agent/v1/decisions":
        if caller_identity(request)!="agent-runtime":
            return denied(403,"Agent runtime authentication required")
        return denied(410,"Experimental decision gateway retired")
    if path.startswith("/internal/agent/v1/media/"):
        if (caller_identity(request)!="agent-runtime" or
                os.getenv("DRAGONZPYDER_AGENT_MEDIA_ENABLED")!="1"):
            return denied(403,"Agent media capability unavailable")
        return await provider_request(request,path.removeprefix("/internal/agent/v1/media"),
                                      app_id="agent-media",runtime=runtime,agent_media=True)
    if path.startswith("/internal/provider/"):
        app_id = caller_identity(request)
        if app_id is None:
            return denied(401, "Service authentication required")
        return await provider_request(request, path.removeprefix("/internal/provider"),
                                      app_id=app_id, runtime=runtime)

    # Only the private agent runtime may inspect whether its actual GATEWAY
    # provider key has an immutable <=$0.50 cap. Never trust the lab's key.
    if path == "/internal/agent/v1/key-budget":
        if request.method != "GET":
            return denied(405, "Method not allowed")
        if (caller_identity(request) != "agent-runtime" or
                os.getenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED") != "1"):
            return denied(403, "Agent runtime authentication required")
        if os.getenv("DRAGONZPYDER_AGENT_PAID_TEST_MAX_KEY_LIMIT_USD") != "0.50":
            return denied(503, "Paid staging budget guard is not enabled")
        from agent_platform.key_budget import verify_key_budget
        report = await verify_key_budget(
            request.app.state.http, os.getenv("OPENROUTER_API_KEY", "")
        )
        return JSONResponse(report)

    # Create parent USD budgets only through the authenticated
    # gateway. No client can create an unmetered parallel job from a browser.
    if path == "/internal/agent/v1/parallel-budget":
        if request.method != "POST":
            return denied(405, "POST required")
        if (caller_identity(request) != "agent-runtime" or
                os.getenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED") != "1"):
            return denied(403, "Agent runtime authentication required")
        if not parent_budget.active:
            return denied(503, "Atomic parent budget gateway is disabled", code="durable_parent_budget_disabled")
        try:
            raw = await request.body()
            if len(raw) > 512:
                return denied(413, "Budget request too large")
            item = json.loads(raw)
            if not isinstance(item, dict) or set(item) != {"job_id", "ceiling_usd"}:
                return denied(400, "Invalid budget request")
            from agent_platform.key_budget import workflow_key_ceiling, verify_key_budget
            provider_cap = await verify_key_budget(
                request.app.state.http, os.getenv("OPENROUTER_API_KEY", ""),
                max_total=workflow_key_ceiling(),
            )
            if provider_cap.get("approved") is not True:
                log.warning("Parent budget admission denied reason=%s", provider_cap.get("reason"))
                return denied(503, "Provider hard cap not verified", code="durable_provider_cap_not_verified")
            from decimal import Decimal
            if Decimal(str(item["ceiling_usd"])) > Decimal(
                    str(provider_cap["remaining_usd"])):
                return denied(429, "Approved provider allowance below parent ceiling", code="durable_provider_allowance_insufficient")
            await parent_budget.create(job_id=item["job_id"],
                                       ceiling_usd=item["ceiling_usd"])
        except (ValueError, TypeError, KeyError, BudgetExceeded, json.JSONDecodeError):
            return denied(400, "Parent budget request rejected")
        except Exception:
            return denied(503, "Parent budget database unavailable")
        return JSONResponse({"status": "created", "job_id": item["job_id"],
                             "atomic_gateway_enforced": True})

    if path == "/internal/admin/service-trace":
        worker_token=os.getenv("DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN","")
        worker=len(worker_token)>=40 and hmac.compare_digest(request.headers.get("authorization",""),"Bearer "+worker_token)
        service="web" if admin_authorized(request) else "worker" if worker else None
        if service is None:return denied(403,"Dedicated telemetry producer required")
        if request.method!="POST":return denied(405,"POST required")
        from service_telemetry import persist,persist_health,enabled as trace_enabled
        if not trace_enabled() or not getattr(request.app.state,"admin_records_ready",False):
            return denied(503,"Service trace unavailable")
        try:
            raw=bytearray()
            async for chunk in request.stream():
                raw.extend(chunk)
                if len(raw)>128000:return denied(413,"Trace batch too large")
            item=json.loads(raw)
            if isinstance(item,dict) and set(item)=={"health"}:await persist_health(item["health"],service)
            else:await persist(item,service)
        except (ValueError,TypeError,AttributeError,KeyError):
            return denied(400,"Invalid trace batch")
        except Exception:return denied(503,"Trace persistence unavailable")
        return JSONResponse({"recorded":True})
    if path == "/internal/admin/error-event":
        if not admin_authorized(request):
            return denied(401,"Admin service authentication required")
        if request.method!="POST":
            return denied(405,"POST required")
        if not getattr(request.app.state,"admin_records_ready",False):
            return denied(503,"Error journal unavailable")
        from admin_records import record
        try:
            raw=bytearray()
            async for chunk in request.stream():
                raw.extend(chunk)
                if len(raw)>1024: return denied(413,"Error event too large")
            item=json.loads(raw)
            required={"area","method","status","category"}
            optional={"deployed_sha","deployment_id"}
            if not isinstance(item,dict) or not required<=set(item) or set(item)-required-optional:
                raise ValueError()
            if any(not isinstance(item[k],str) for k in ("area","method","category")) or type(item["status"]) is not int:
                raise ValueError()
            revision={k:item[k] for k in optional if k in item}
            if any(v is not None and not isinstance(v,str) for v in revision.values()):
                raise ValueError()
            saved=await record("web",item["area"],item["method"],item["status"],item["category"],**revision)
        except (ValueError,TypeError):
            return denied(400,"Invalid error event")
        return JSONResponse({"recorded":saved},status_code=200 if saved else 503)
    if path == "/internal/admin/investigations":
        if not admin_authorized(request):
            return denied(401,"Admin service authentication required")
        if request.method!="GET":
            return denied(405,"GET required")
        actor=request.headers.get("x-dz-admin-actor","")
        if not re.fullmatch(r"[a-f0-9]{24}",actor):
            return denied(403,"Trusted administrator actor required")
        try:
            ident=UUID(request.query_params["id"]) if "id" in request.query_params else None
        except ValueError:
            return denied(400,"Invalid investigation ID")
        from admin_records import investigations
        try:
            result=await investigations(actor,ident)
        except Exception:
            return denied(503,"Investigation archive unavailable")
        return JSONResponse(result,headers={"cache-control":"no-store"}) if result is not None else denied(404,"Investigation not found")

    if path == "/internal/admin/assistant":
        if not admin_authorized(request):
            return denied(401, "Admin service authentication required")
        if request.method != "POST":
            return denied(405, "POST required")
        actor=request.headers.get("x-dz-admin-actor","")
        if not re.fullmatch(r"[a-f0-9]{24}",actor):
            return denied(403,"Trusted administrator actor required")
        from agent_platform.admin_assistant import parse_question, investigate
        try:
            raw=bytearray()
            async for chunk in request.stream():
                raw.extend(chunk)
                if len(raw)>100000:
                    return denied(413,"Admin question too large")
            question,history=parse_question(raw)
        except (ValueError,TypeError,UnicodeDecodeError):
            return denied(400,"Invalid admin question")
        try:
            result=await investigate(request,ledger,actor,question,history)
        except TimeoutError:
            return denied(504,"Admin investigation timed out; no complete answer verified")
        except Exception:
            log.warning("Admin investigation unavailable")
            return denied(503,"Admin investigation unavailable")
        return JSONResponse(result,headers={"cache-control":"no-store"})

    if path == "/internal/admin/config":
        if not admin_authorized(request):
            return denied(401, "Admin service authentication required")
        if request.method != "GET":
            return denied(405, "Method not allowed")
        report = admin_runtime_config(request)
        try:
            from agent_platform.mcp_connections import reviewed_providers
            report["mcp_provider_registry"] = {"state": "available", "providers": [
                {"provider_id": p.provider_id, "description": p.description,
                 "registration": p.registration, "sdk_mode": p.sdk_mode,
                 "configured_reads": len(p.readonly_tools)}
                for p in sorted(reviewed_providers().values(), key=lambda item: item.provider_id)
            ]}
        except Exception:
            report["mcp_provider_registry"] = {"state": "unavailable", "providers": []}
        return JSONResponse(report, headers={"cache-control": "no-store"})

    if path == "/internal/admin/mcp-provider/validate":
        if not admin_authorized(request):
            return denied(401, "Admin service authentication required")
        if request.method != "POST":
            return denied(405, "POST required")
        from agent_platform.mcp_connections import dynamic_provider_config, reviewed_providers, ConnectionDenied
        try:
            raw = bytearray()
            async for chunk in request.stream():
                raw.extend(chunk)
                if len(raw) > 8192:
                    return denied(413, "Provider configuration too large")
            variable, config = dynamic_provider_config(json.loads(raw))
            if config["provider_id"] in reviewed_providers():
                return denied(409, "Provider ID already registered; existing providers are not overwritten")
            secret_name = config.get("client_secret_env")
            if secret_name and not os.getenv(secret_name):
                return denied(409, "Configure the dedicated provider client-secret variable on the API first")
        except (ValueError, TypeError, KeyError, ConnectionDenied):
            return denied(400, "Invalid MCP provider configuration")
        return JSONResponse({"variable": variable, "config": config},
                            headers={"cache-control": "no-store"})

    if path == "/internal/admin/evidence":
        if not admin_authorized(request):
            return denied(401, "Admin service authentication required")
        if request.method != "GET":
            return denied(405, "Method not allowed")
        view = request.query_params.get("view", "coverage")
        if view not in {"catalog", "recent", "request", "conversation", "coverage", "tools", "workflows", "product", "incidents", "hatchet", "resources", "costs", "capabilities", "live", "delivery", "alerts", "invoices", "analytics", "errors", "error_group", "mcp", "owner_ops", "owner_requests", "frontend_sessions", "frontend_session", "service_traces", "service_trace"}:
            return denied(400, "Invalid evidence view")
        origin_id = None
        if view in {"request","frontend_session"}:
            try:
                origin_id = UUID(request.query_params.get("request_id" if view=="request" else "session_id", ""))
            except ValueError:
                return denied(400, "Invalid request UUID")
        from admin_evidence import evidence, recent_filters, conversation_filters, callback_group_filters, owner_operation_reference_filters
        options = {}
        if view == "conversation":
            try:
                options["filters"]=conversation_filters(request.query_params)
            except (ValueError,TypeError,OverflowError):
                return denied(400,"Invalid conversation filters")
        if view == "recent":
            try:
                options["filters"] = recent_filters(request.query_params)
            except (ValueError, OverflowError):
                return denied(400, "Invalid recent request filters")
        if view == "error_group":
            try:
                options["filters"] = callback_group_filters(request.query_params)
            except (ValueError,TypeError):
                return denied(400,"Invalid callback failure group")
        if view == "owner_requests":
            try:
                options["filters"]=owner_operation_reference_filters(request.query_params)
            except (ValueError,TypeError):
                return denied(400,"Invalid owner reference")
        if view=="service_trace":
            from service_telemetry import hex_id
            if not (trace_ref:=hex_id(request.query_params.get("trace_id"),32)):return denied(400,"Invalid trace ID")
            options["filters"]=trace_ref
        if view=="mcp": options["request"]=request
        return JSONResponse(await evidence(ledger, view, origin_id, **options),
                            headers={"cache-control": "no-store"})

    if path == "/internal/admin/activity":
        if not admin_authorized(request):
            return denied(401, "Admin service authentication required")
        if request.method != "GET":
            return denied(405, "Method not allowed")
        raw_days = request.query_params.get("days", "30")
        if not raw_days.isdigit() or not 1 <= int(raw_days) <= 90:
            return denied(400, "Invalid days range")
        return JSONResponse(await admin_platform_activity(request, int(raw_days)),
                            headers={"cache-control": "no-store"})

    if path == "/internal/admin/usage":
        if not admin_authorized(request):
            return denied(401, "Admin service authentication required")
        if request.method != "GET":
            return denied(405, "Method not allowed")
        raw_days = request.query_params.get("days", "30")
        if not raw_days.isdigit() or not 1 <= int(raw_days) <= 90:
            return denied(400, "Invalid days range")
        app_id = request.query_params.get("app")
        if app_id and not re.fullmatch(r"[a-z0-9_-]{2,60}", app_id):
            return denied(400, "Invalid app name")
        summary = await ledger.summary(days=int(raw_days), app_id=app_id)
        return JSONResponse(summary) if summary else denied(503, "Usage ledger not configured")

    if path == "/internal/admin/observations":
        if not admin_authorized(request):
            return denied(401,"Admin service authentication required")
        if request.method!="GET":
            return denied(405,"Method not allowed")
        from usage_ledger import observation_filters
        try:
            filters=observation_filters(request.query_params)
        except (ValueError,OverflowError):
            return denied(400,"Invalid observation filters")
        evidence=await ledger.observations(limit=500,**filters)
        return JSONResponse(evidence,headers={"cache-control":"no-store"}) if evidence is not None else denied(503,"Usage ledger unavailable")

    agent_protocol = path == "/internal/agent/v1/chat/completions"
    personal_protocol = path == "/internal/personal/v1/chat/completions"
    if not (agent_protocol or personal_protocol or path.startswith("/internal/v1/") or path.startswith("/v1/")):
        return JSONResponse({"error": {"message": "Unknown DragonZpyder API route"}}, status_code=404)
    if personal_protocol:
        # Dedicated service credential, distinct from Operly, legacy and agent
        # bearer credentials. No browser or user-supplied identity is accepted.
        bearer = request.headers.get("authorization", "")
        expected = os.getenv("DRAGONZPYDER_PERSONAL_BACKEND_TOKEN", "")
        if (os.getenv("DRAGONZPYDER_PERSONAL_GATEWAY_ENABLED") != "1"
                or len(expected) < 40):
            return denied(503, "Personal inference gateway disabled")
        if not (bearer.startswith("Bearer ") and
                hmac.compare_digest(bearer[7:], expected)):
            return denied(401, "Personal service authentication required")
        app_id = "personal-core"
    else:
        app_id = caller_identity(request)
        if app_id is None:
            return denied(401, "Service authentication required")
    if agent_protocol and (
        app_id != "agent-runtime" or
        os.getenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED") != "1"
    ):
        return denied(403, "Agent gateway is disabled for this caller")
    route = "/v1/chat/completions" if (agent_protocol or personal_protocol) else path.removeprefix("/internal")
    if request.method == "GET" and route == "/v1/health":
        return {"service": "dragonzpyder-inference",
                "status": "ready" if os.getenv("OPENROUTER_API_KEY") else "unconfigured",
                "models": len(models()), "usage_ledger": ledger.available,
                 "paid_test_cap_guard": os.getenv("DRAGONZPYDER_STAGING_PAID_TEST_CAP_USD") == "0.50",
                 "atomic_parent_budget_ready": parent_budget.active}
    if request.method == "GET" and route == "/v1/models":
        return {"object": "list", "data": [{"id": model, "object": "model",
                                            "owned_by": "dragonzpyder"} for model in models()]}
    if request.method != "POST" or route != "/v1/chat/completions":
        return denied(405, "Unsupported inference endpoint")
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        return denied(415, "JSON request required")
    if not os.getenv("OPENROUTER_API_KEY"):
        return denied(503, "Inference provider is not configured")
    if (agent_protocol or personal_protocol) and not ledger.available:
        return denied(503, "Metered inference requires persistent usage accounting")
    if not ledger.available and ledger.required:
        return denied(503, "Usage accounting unavailable")
    if not await runtime.enter():
        return JSONResponse({"error": {"message": "API is busy; retry shortly"}}, status_code=503,
                            headers={"retry-after": "2"})

    request_id = str(uuid4())
    started = time.monotonic()
    body = None
    provider_response = None
    served_model = None
    generation_id = None
    failure_code = None
    status = "error"
    response = None
    # Parent identities are supplied only by the already-authenticated
    # agent-runtime caller; reservations are made by this gateway.
    parent_job_id = request.headers.get("x-dragonzpyder-parent-job-id") if agent_protocol else None
    from agent_platform.inference_telemetry import read_correlation,span_correlation
    correlation=read_correlation(request.headers,trusted=agent_protocol and app_id=="agent-runtime")
    parent_reserved = False
    parent_finalized = False
    try:
        with inference_span(request, app_id, "unknown", request_id) as span:
            trace_id = span_trace_id(span) or request_id.replace("-", "")
            span_correlation(span,correlation)
            try:
                expanded_agent = (agent_protocol and app_id == "agent-runtime" and parent_job_id is None
                                  and os.getenv("RAILWAY_ENVIRONMENT_NAME") == "production")
                request_limit = MAX_AGENT_REQUEST_BYTES if expanded_agent else MAX_BYTES
                if request.headers.get("content-length", "0").isdigit() and int(request.headers.get("content-length", "0")) > request_limit:
                    raise GatewayError(413, "Inference request payload exceeds byte budget", code=REQUEST_SHAPE_CODE if agent_protocol else None)
                chunks = bytearray()
                async for chunk in request.stream():
                    if len(chunks) + len(chunk) > request_limit:
                        raise GatewayError(413, "Inference request payload exceeds byte budget", code=REQUEST_SHAPE_CODE if agent_protocol else None)
                    chunks.extend(chunk)
                raw = bytes(chunks)
                del chunks
                try:
                    decoded = json.loads(raw)
                    if agent_protocol:
                        try:
                            body = validate_agent_body(
                                {**decoded,"stream":False} if stream_sink is not None else decoded, models(),
                                allow_native_images=(parent_job_id is None and correlation.get("agent_role")=="supervisor"
                                    and correlation.get("workflow_phase") is None
                                    and request.headers.get("x-dz-interaction-modality")!="voice"))
                            # Preserve the smaller evaluation and reserved-job
                            # envelopes. Production foreground capacity is not
                            # a grant to increase a paid parent's reservation.
                            if not expanded_agent and body["max_tokens"] > (4096 if parent_job_id is not None else 16384):
                                raise AgentProtocolError(400, "Output token limit exceeds scoped agent budget", code=REQUEST_SHAPE_CODE)
                        except AgentProtocolError as error:
                            # Log only bounded structural metadata, never message contents.
                            safe_roles = {"system", "developer", "user", "assistant", "tool"}
                            def safe_content_length(content):
                                if isinstance(content, str):
                                    return len(content)
                                if isinstance(content, list) and len(content) <= 12:
                                    return sum(len(block["text"]) for block in content
                                               if isinstance(block, dict) and isinstance(block.get("text"), str))
                                return None
                            shapes = [
                                ((item.get("role") if isinstance(item.get("role"), str) and item.get("role") in safe_roles else "other"),
                                 type(item.get("content")).__name__, safe_content_length(item.get("content")))
                                for item in decoded.get("messages", [])[:20]
                                if isinstance(item, dict)
                            ] if isinstance(decoded, dict) and isinstance(decoded.get("messages"), list) else []
                            raw_tools = decoded.get("tools") if isinstance(decoded, dict) else None
                            tool_count = len(raw_tools) if isinstance(raw_tools, list) else None
                            code = error.code or REQUEST_SHAPE_CODE
                            log.warning("Agent request shape rejection category=%s reason=%s tool_count=%s tool_limit=%d shapes=%s",
                                        code, error.message, tool_count, MAX_AGENT_TOOLS, shapes)
                            raise GatewayError(error.status, error.message, code=code) from None
                    else:
                        body = valid_body(decoded)
                        if personal_protocol:
                            allowlist = {
                                x.strip() for x in os.getenv(
                                    "DRAGONZPYDER_PERSONAL_ALLOWED_MODELS", ""
                                ).split(",") if x.strip()
                            }
                            if not allowlist or body["model"] not in allowlist:
                                raise GatewayError(403, "Personal model not approved")
                            if body["max_tokens"] > 768:
                                raise GatewayError(400, "Personal output limit exceeded")
                            # Enforce provider-side ceilings too: catalog-based
                            # model selection alone cannot cap endpoint prices.
                            body["provider"] = {
                                "sort": "price",
                                "max_price": {"prompt": 0.25, "completion": 1.5},
                                "data_collection": "deny",
                            }
                            body["usage"] = {"include": True}
                except (ValueError, UnicodeDecodeError):
                    raise GatewayError(400, "Invalid JSON request")
                span.set_attribute("gen_ai.request.model", body["model"])
                span.set_attribute("gen_ai.request.max_tokens", body["max_tokens"])
                if agent_protocol and os.getenv("DRAGONZPYDER_AGENT_PAID_TEST_MAX_KEY_LIMIT_USD"):
                    if os.getenv("DRAGONZPYDER_AGENT_PAID_TEST_MAX_KEY_LIMIT_USD") != "0.50":
                        raise GatewayError(503, "Invalid staging paid-test budget guard")
                    from agent_platform.key_budget import verify_key_budget
                    budget = await verify_key_budget(
                        request.app.state.http, os.getenv("OPENROUTER_API_KEY", "")
                    )
                    if budget.get("approved") is not True:
                        log.warning("Agent paid-test preflight denied reason=%s", budget.get("reason"))
                        raise GatewayError(503, "Provider-enforced $0.50 key cap not verified")
                # Staging paid-agent calls are refused unless the *actual*
                # provider key proves an upstream-enforced cap <= $0.50.
                # The upstream provider enforces the aggregate cap even across
                # gateway replicas/retries; our ledger remains observational.
                if agent_protocol and os.getenv("RAILWAY_ENVIRONMENT_NAME") == "staging":
                    if os.getenv("DRAGONZPYDER_STAGING_PAID_TEST_CAP_USD") != "0.50":
                        raise GatewayError(503, "Staging model test budget guard not enabled")
                    try:
                        key_limit, remaining = await require_paid_test_cap(
                            request.app.state.http,
                            os.environ["OPENROUTER_API_KEY"],
                        )
                    except PaidTestBudgetError as error:
                        log.warning(
                            "Paid agent request denied: provider $0.50 cap unverified reason=%s",
                            str(error),
                        )
                        raise GatewayError(503, "Provider $0.50 spending cap not verified") from None
                    log.warning(
                        "Paid agent provider cap verified limit_usd=%s remaining_usd=%s",
                        key_limit, remaining,
                    )
                # Opt-in atomic global admission shared across Railway replicas.
                # Preserve the existing ceiling and do not silently fall back
                # to per-process counters when PostgreSQL is unavailable.
                if agent_protocol and os.getenv("RAILWAY_ENVIRONMENT_NAME") == "production":
                    # Production agent admission uses monetary budgets and concurrency,
                    # not an hourly model-call counter. Staging retains its test quota.
                    admitted = True
                elif agent_protocol and os.getenv("DRAGONZPYDER_SHARED_AGENT_HOURLY_QUOTA") == "1":
                    hourly_limit = max(1, min(1000, int(os.getenv(
                        "DRAGONZPYDER_RUNTIME_CALLS_PER_HOUR", "120"
                    ))))
                    try:
                        admitted = await ledger.charge_agent_hour(hourly_limit)
                    except Exception:
                        raise GatewayError(503, "Shared inference quota unavailable") from None
                else:
                    admitted = await runtime.charge()
                if not admitted:
                    raise GatewayError(429, "DragonZpyder internal inference test quota reached")
                if parent_job_id is not None:
                    if not parent_budget.active:
                        raise GatewayError(503, "Parallel parent budget gateway is disabled")
                    # Recheck the same non-resetting provider hard cap on every
                    # paid parent dispatch, including production wakes.
                    from agent_platform.key_budget import workflow_key_ceiling, verify_key_budget
                    cap = await verify_key_budget(request.app.state.http, os.getenv("OPENROUTER_API_KEY", ""),
                                                  max_total=workflow_key_ceiling())
                    if cap.get("approved") is not True:
                        log.warning("Parent dispatch denied reason=%s", cap.get("reason"))
                        raise GatewayError(503, "Provider hard cap not verified")
                    try:
                        price_caps = await parent_budget.price_caps(body["model"],request.app.state.http)
                        reservation_args = dict(job_id=parent_job_id, request_id=request_id,
                            payload_bytes=len(raw), output_tokens=body["max_tokens"],price_caps=price_caps)
                        try:
                            await parent_budget.reserve(**reservation_args)
                        except BudgetExceeded as initial:
                            # Reconcile only an exhausted ceiling. This request
                            # has NOT been sent upstream; retrying reservation
                            # is not replaying inference or an external effect.
                            if str(initial)!="Shared parent USD budget exceeded":
                                raise
                            try:
                                resolved=await parent_budget.reconcile(job_id=parent_job_id,
                                    ledger=ledger,http=request.app.state.http,
                                    key=os.environ["OPENROUTER_API_KEY"])
                            except Exception:
                                resolved=0
                            if not resolved:
                                raise
                            log.info("Parent budget reconciled goal_id=%s holds=%d",parent_job_id,resolved)
                            await parent_budget.reserve(**reservation_args)
                        parent_reserved = True
                    except (ValueError, BudgetExceeded) as error:
                        # Only fixed categories; no user text or raw exception content.
                        reason = {
                            "Shared parent USD budget exceeded": "ceiling_exceeded",
                            "Missing authenticated parent budget": "missing_parent",
                            "Duplicate inference request; replay refused": "duplicate_request",
                            "Conflicting idempotency key": "idempotency_conflict",
                            "Inference request bounds invalid": "request_bounds",
                        }.get(str(error), "admission_invalid")
                        try:
                            accounting = await parent_budget.accounting_snapshot(parent_job_id)
                        except Exception:
                            accounting = {"available": False}
                        log.warning("Parent budget admission denied reason=%s goal_id=%s request_id=%s accounting=%s",
                                    reason, parent_job_id, request_id, accounting)
                        raise GatewayError(429, "Atomic parent inference budget unavailable") from None
                    # Routing price ceilings match the conservative reservation
                    # bound. Do not override the provider's tool requirements.
                    body.setdefault("provider", {})["max_price"] = {
                        "prompt": float(price_caps[0]), "completion": float(price_caps[1])
                    }
                    body["usage"] = {"include": True}
                try:
                    # Only the agent protocol receives local admission pacing.
                    # One upstream request per attempt; never automatically
                    # retry ambiguous HTTP timeouts or network failures.
                    async with (agent_pacer.slot() if agent_protocol else nullcontext()):
                        upstream_headers={"authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"],
                                          "HTTP-Referer": "https://dragonzpyder.xyz",
                                          "X-Title": "DragonZpyder Runtime",
                                          "X-DragonZpyder-Request-Id": request_id}
                        streamed_response=None
                        if (agent_protocol and app_id=="agent-runtime"
                                and request.headers.get("x-dz-interaction-modality")=="voice"
                                and parent_job_id is None):
                            # The internal SDK response remains atomic until tool
                            # validation and usage persistence finish. This first
                            # stage consumes upstream SSE without a second call.
                            from agent_platform.gateway_stream import read_completion_stream, StreamProtocolError
                            stream_body={**body,"stream":True,"usage":{"include":True}}
                            async with request.app.state.http.stream(
                                    "POST",OPENROUTER_URL,json=stream_body,headers=upstream_headers,
                                    **({"timeout": 290.0} if expanded_agent and body["max_tokens"] > 16384 else {"timeout": 110.0} if expanded_agent and body["max_tokens"] > 4096 else {})) as upstream:
                                if upstream.status_code==200:
                                    try:
                                        stream_diagnostics={}
                                        streamed_response=await read_completion_stream(upstream,on_text=stream_sink,diagnostics=stream_diagnostics)
                                        if stream_diagnostics["duplicate_finishes"]:
                                            log.info("Voice provider stream terminal normalized reason=agent_stream_duplicate_finish_normalized frames=%d duplicate_finishes=%d documented_usage_tails=%d request_id=%s origin_request_id=%s",
                                                stream_diagnostics["frames"],stream_diagnostics["duplicate_finishes"],stream_diagnostics["documented_usage_tails"],request_id,
                                                correlation.get("origin_request_id") or "unrecorded")
                                    except StreamProtocolError as stream_error:
                                        # Preserve known usage/IDs only; never log the rejected frame,
                                        # tool fragments or response body. A paid malformed response is
                                        # not a transport retry and never triggers a second inference.
                                        provider_response=stream_error.accounting or None
                                        generation_id=stream_error.accounting.get("id")
                                        served_model=stream_error.accounting.get("model")
                                        log.warning("Voice provider stream rejected reason=%s frames=%d finish_seen=%s tool_fragments_seen=%s tail_shape=%s request_id=%s origin_request_id=%s",
                                            stream_error.code,stream_error.frames,stream_error.finish_seen,stream_error.tool_fragments_seen,
                                            stream_error.tail_shape,request_id,correlation.get("origin_request_id") or "unrecorded")
                                        raise GatewayError(502,"Provider stream rejected before completion",code=stream_error.code) from None
                        else:
                            upstream = await request.app.state.http.post(
                                OPENROUTER_URL,json=body,headers=upstream_headers,
                                **({"timeout": 290.0} if expanded_agent and body["max_tokens"] > 16384 else {"timeout": 110.0} if expanded_agent and body["max_tokens"] > 4096 else {}))
                except httpx.HTTPError:
                    raise GatewayError(502, "Inference service unavailable")
                if upstream.status_code != 200:
                    log.warning("Inference upstream returned status %s request_id=%s",
                                upstream.status_code, request_id)
                    from agent_platform.gateway_protocol import PAYMENT_REQUIRED_CODE, PROVIDER_ACCESS_DENIED_CODE
                    access_denied = agent_protocol and upstream.status_code in (401, 403)
                    code = (402 if agent_protocol and upstream.status_code == 402 else
                            429 if upstream.status_code == 429 else 400 if upstream.status_code == 400 else 502)
                    delay = (
                        await agent_pacer.cooldown(upstream.headers.get("retry-after"))
                        if code == 429 and agent_protocol else None
                    )
                    if code == 429 and parent_reserved:
                        try:
                            await parent_budget.settle_known_rejection(
                                job_id=parent_job_id, request_id=request_id)
                            parent_finalized = True
                        except Exception:
                            pass  # Any ambiguous release remains held.
                    raise GatewayError(
                        code, "Inference budget or rate limit reached" if code == 429
                              else "Model provider requires payment or additional credit" if code == 402
                              else "Model provider denied access; check provider authorization and key spending limits" if access_denied
                              else "Model provider rejected the request",
                        retry_after=delay, code=PAYMENT_REQUIRED_CODE if code == 402 else PROVIDER_ACCESS_DENIED_CODE if access_denied else None,
                    )
                try:
                    provider_response = streamed_response if streamed_response is not None else upstream.json()
                    if isinstance(provider_response,dict):
                        raw_generation=provider_response.get("id")
                        if isinstance(raw_generation,str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}",raw_generation):
                            generation_id=raw_generation
                        raw_model=provider_response.get("model")
                        if isinstance(raw_model,str) and 0<len(raw_model)<=256:
                            served_model=raw_model
                    # A paid response can be unusable at the protocol layer.
                    # Settle the authoritative provider usage before validating
                    # the completion shape, rather than stranding its hold.
                    if parent_reserved:
                        try:
                            settled = await parent_budget.settle(
                                job_id=parent_job_id, request_id=request_id,
                                provider_response=provider_response)
                            if not settled:
                                log.warning("Parent budget settlement unresolved goal_id=%s request_id=%s",
                                            parent_job_id, request_id)
                        finally:
                            parent_finalized = True
                    if agent_protocol:
                        payload = validate_agent_response(
                            provider_response, body["model"], output_token_limit=body["max_tokens"],
                            allowed_tool_names=(set() if body.get("tool_choice") == "none" else {
                                tool["function"]["name"] for tool in body.get("tools", [])
                            }),
                        )
                    else:
                        choice = provider_response["choices"][0]
                        answer = choice["message"]["content"]
                        if not isinstance(answer, str):
                            raise ValueError("nontext")
                        if len(answer.encode("utf-8")) > 90000:
                            raise GatewayError(502, "Model response exceeded output size limit")
                        payload = {"id": str(provider_response.get("id") or ""),
                                   "object": "chat.completion",
                                   "model": str(provider_response.get("model") or body["model"]),
                                   "choices": [{"index": 0, "message": {"role": "assistant", "content": answer},
                                                "finish_reason": choice.get("finish_reason") or "stop"}]}
                        if "usage" in provider_response:
                            payload["usage"] = provider_response["usage"]
                except (ValueError, TypeError, KeyError, IndexError, AgentProtocolError) as error:
                    if agent_protocol and os.getenv("DRAGONZPYDER_AGENT_SHAPE_DIAGNOSTICS") == "1":
                        # Shape metadata only. No raw output, reasoning tokens,
                        # message content, request, tool arguments or provider keys.
                        choice = (provider_response.get("choices") or [None])[0] if isinstance(
                            provider_response, dict
                        ) else None
                        message = choice.get("message") if isinstance(choice, dict) else None
                        message = message if isinstance(message, dict) else {}
                        tools = message.get("tool_calls")
                        output = message.get("content")
                        finish = choice.get("finish_reason") if isinstance(choice, dict) else None
                        finish = finish if finish in {"stop", "length", "tool_calls", "content_filter"} else "other"
                        detail = getattr(error, "message", type(error).__name__)
                        log.warning(
                            "Agent provider shape rejected reason=%s "
                            "finish=%s content_type=%s content_chars=%d "
                            "tools_type=%s tools_count=%d has_reasoning=%s request_id=%s",
                            detail, finish, type(output).__name__,
                            len(output) if isinstance(output, str) else 0,
                            type(tools).__name__,
                            len(tools) if isinstance(tools, list) else 0,
                            bool(message.get("reasoning") or message.get("reasoning_details")),
                            request_id,
                        )
                    # Only preserve a fixed, gateway-authored truncation label.
                    from agent_platform.gateway_protocol import OUTPUT_LIMIT_CODE, TOOL_SELECTION_CODE, INVALID_TOOL_ARGUMENTS_CODE, TOOL_BATCH_CODE
                    if agent_protocol and isinstance(error, AgentProtocolError):
                        if error.code == OUTPUT_LIMIT_CODE:
                            raise GatewayError(502, "Model response stopped at output limit", code=OUTPUT_LIMIT_CODE) from None
                        if error.code == TOOL_SELECTION_CODE:
                            raise GatewayError(502, "Model tool selection rejected before dispatch", code=TOOL_SELECTION_CODE) from None
                        if error.code == INVALID_TOOL_ARGUMENTS_CODE:
                            raise GatewayError(502, "Invalid model tool arguments rejected before dispatch", code=INVALID_TOOL_ARGUMENTS_CODE) from None
                        if error.code == TOOL_BATCH_CODE:
                            raise GatewayError(502, "Model tool batch rejected before dispatch", code=TOOL_BATCH_CODE) from None
                    raise GatewayError(502, "Model provider returned unexpected content")
                served_model = served_model or body["model"]
                response = JSONResponse(payload)
                status = "ok"
            except GatewayError as error:
                if parent_reserved and not parent_finalized:
                    try:
                        await parent_budget.settle(job_id=parent_job_id,
                            request_id=request_id, provider_response=None)
                    except Exception:
                        pass  # Hold is never automatically released.
                    parent_finalized = True
                failure_code = error.code or str(error.status)
                if agent_protocol:
                    # Only authored validation labels; never record prompts or schemas.
                    log.warning("Agent gateway request rejected status=%s reason=%s request_id=%s",
                                error.status, error.message, request_id)
                response = denied(error.status, error.message, code=error.code)
                if error.retry_after is not None:
                    response.headers["retry-after"] = str(error.retry_after)
            except Exception as error:
                if parent_reserved and not parent_finalized:
                    try:
                        await parent_budget.settle(job_id=parent_job_id,
                            request_id=request_id, provider_response=None)
                    except Exception:
                        pass
                    parent_finalized = True
                log.exception("Unexpected inference exception request_id=%s type=%s", request_id, type(error).__name__)
                failure_code = "502"
                response = denied(502, "Inference service unavailable")

            duration_ms = max(0, int((time.monotonic() - started) * 1000))
            span.set_attribute("dragonzpyder.status", status)
            span.set_attribute("dragonzpyder.latency_ms", duration_ms)
            if served_model:
                span.set_attribute("gen_ai.response.model", served_model)
            usage = token_usage(provider_response)
            for key, attribute in (("input_tokens", "gen_ai.usage.input_tokens"),
                                   ("output_tokens", "gen_ai.usage.output_tokens"),
                                   ("total_tokens", "dragonzpyder.usage.total_tokens")):
                if usage[key] is not None:
                    span.set_attribute(attribute, usage[key])
            for field in ("cache_read_tokens","reasoning_tokens","provider_cost_usd"):
                if usage[field] is not None:
                    span.set_attribute("dragonzpyder."+field,str(usage[field]) if field=="provider_cost_usd" else usage[field])
            if isinstance(provider_response,dict) and isinstance(provider_response.get("provider"),str):
                span.set_attribute("dragonzpyder.served_provider",provider_response["provider"][:100])
            if failure_code:
                span.set_attribute("dragonzpyder.failure_code", failure_code)
            try:
                persisted = await ledger.record(
                    request_id=request_id, app_id=app_id, trace_id=trace_id,
                    requested_model=body["model"] if body else "invalid",
                    served_model=served_model, generation_id=generation_id,
                    status=status, duration_ms=duration_ms, response=provider_response,
                    request_payload=body, failure_code=failure_code,**correlation)
            except Exception:
                persisted = False
            if not persisted and ledger.required:
                response = denied(503, "Inference accounting failed; response withheld")
                span.set_attribute("dragonzpyder.accounting_failed", True)
            response.headers["x-dragonzpyder-trace-id"] = trace_id
            response.headers["x-dragonzpyder-request-id"] = request_id
            response.headers["x-dragonzpyder-audit"] = "persisted" if persisted else "unavailable"
            return response
    finally:
        await runtime.leave()
