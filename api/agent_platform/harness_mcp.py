"""Stateless Streamable HTTP MCP adapter for the existing Personal harness.

Initial qualified surface is discovery and scoped reads; dangerous or
session-bound operations are not automatically exported from internal tools.
No independent scheduler, execution store or tenant identifier is accepted.
"""
from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from .harness_mcp_auth import PATH, SCOPES, authenticate, configuration
from .capability_hub import CapabilityHub

router = APIRouter(tags=["external-personal-harness"])
VERSION = "2025-06-18"
VERSIONS = {"2025-03-26", VERSION, "2025-11-25"}
MAX_BODY = 128 * 1024
MAX_RESULT = 128 * 1024


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Empty(Args):
    pass


class Query(Args):
    query: str = Field(default="", max_length=200)


class Page(Args):
    offset: int = Field(default=0, ge=0, le=10000, strict=True)
    limit: int = Field(default=20, ge=1, le=50, strict=True)


class Goal(Args):
    goal_id: UUID


class File(Args):
    file_id: UUID
    offset: int = Field(default=0, ge=0, le=10000000, strict=True)


class Profile(Args):
    filename: str = Field(min_length=1, max_length=180)


class Plan(Args):
    plan: dict


class AppRead(Args):
    connection_id: str = Field(pattern=r"^c[a-f0-9]{30}$")
    operation: str = Field(pattern=r"^(search_tools|describe_tool|invoke_tool|discover_mcp_context|read_mcp_context)$")
    arguments: dict = Field(default_factory=dict)


class TextArtifact(Args):
    request_id: UUID
    name: str = Field(min_length=1, max_length=180)
    content: str = Field(max_length=100000)
    content_type: str = Field(default="text/plain", max_length=100)


class DocumentArtifact(Args):
    request_id: UUID
    name: str = Field(min_length=1, max_length=180)
    kind: str = Field(pattern=r"^(pdf|docx|xlsx|pptx)$")
    specification: dict


class PythonCommand(Args):
    command_id: UUID
    code: str = Field(min_length=1, max_length=16000)
    timeout_seconds: int = Field(default=30, ge=1, le=30, strict=True)


class Command(Args):
    command_id: UUID
    command: str = Field(min_length=1, max_length=16000)
    timeout_seconds: int = Field(default=30, ge=1, le=30, strict=True)


@dataclass(frozen=True)
class Bound:
    name: str
    family: str
    description: str
    schema: type[Args]
    handler: object
    risk: str = "read_only"

    async def ainvoke(self, arguments):
        return await self.handler(self.schema.model_validate(arguments))

    def descriptor(self):
        return {"name": self.name, "family": self.family, "description": self.description,
                "inputSchema": self.schema.model_json_schema(), "risk": self.risk}


async def build_catalog(request, principal):
    """Rebind exact trusted handlers for this request; never retain authority."""
    from .first_party_chat import _enabled, _conversation_db, status
    _enabled()
    owner = principal.subject
    scopes = principal.scopes
    hub = CapabilityHub()

    async def reauthorize():
        if await authenticate(request) != principal:
            raise PermissionError("Harness authority changed")

    async def capabilities(_):
        # Only a bounded server readiness projection, not operator configuration.
        raw = await status()
        return {key: raw.get(key) is True for key in (
            "native_chat_enabled", "computer_enabled", "durable_workflows_enabled",
            "native_events_enabled", "native_cron_enabled")}

    async def skill(args):
        from .file_skills import file_profile
        return file_profile(args.filename)

    hub.register(provider="harness", risk="read_only", tools=[
        Bound("runtime_status", "agent", "Inspect enabled runtime families; not an agent execution grant.", Empty, capabilities),
        Bound("file_skill_profile", "skills", "Get the existing format-specific processing guidance.", Profile, skill)])

    if "harness:workflows" in scopes:
        from . import native_workflows, hatchet_cron, hatchet_library_events
        from .event_registry import discover
        async def workflows(args):
            async with _conversation_db() as db:
                rows = await db.fetch("""SELECT goal_id,state,next_sequence,updated_at
                    FROM dz_native_workflows WHERE owner_id=$1
                    ORDER BY updated_at DESC,goal_id DESC LIMIT $2 OFFSET $3""",
                    owner, args.limit + 1, args.offset)
            return {"workflows": [{"goal_id": str(r["goal_id"]), "state": r["state"],
                "completed_phases": r["next_sequence"], "updated_at": r["updated_at"].isoformat()}
                for r in rows[:args.limit]], "next_offset": args.offset + args.limit if len(rows)>args.limit else None}

        async def inspect(args):
            return await native_workflows.workflow_status(owner, args.goal_id)

        async def events(args):
            return {"events": discover(args.query)[:40], "registration_available": False}

        async def cron(args):
            return await hatchet_cron.status(owner, args.goal_id)

        async def subscription(args):
            return await hatchet_library_events.status(owner, args.goal_id)

        async def validate_plan(args):
            plan = native_workflows.WorkflowPlan.model_validate(args.plan)
            # Internal worker-authored context is never accepted as an external grant.
            if (plan.workspace_snapshot is not None or plan.origin_artifacts or plan.event_context
                    or plan.include_event_context or plan.event_file_inspection or plan.acceptance_version):
                raise ValueError("Server-only plan fields")
            native_workflows.validate_plan(plan)
            return {"valid_structure": True, "scheduled": False,
                    "plan_sha256": native_workflows.plan_digest(plan.model_dump(mode="json")),
                    "next_step": "Review and authorize using DragonZpyder's existing workflow UI; external durable grant not implemented."}

        items = [Bound("workflow_list", "workflows", "List owned finite workflow summaries.", Page, workflows),
                 Bound("workflow_inspect", "workflows", "Read owned workflow status and verified receipts.", Goal, inspect),
                 Bound("workflow_validate", "workflows", "Validate native plan structure only; never schedules or grants authority.", Plan, validate_plan),
                 Bound("event_discover", "events", "Find supported native event descriptors.", Query, events)]
        if hatchet_cron.ready():
            items.append(Bound("cron_inspect", "workflows", "Inspect an owned recurring workflow.", Goal, cron))
        if hatchet_library_events.ready():
            items.append(Bound("event_subscription_inspect", "events", "Inspect an owned event subscription.", Goal, subscription))
        hub.register(provider="workflows", risk="read_only", tools=items)

    if "harness:files" in scopes:
        from . import artifacts
        if artifacts.enabled():
            from .artifact_http import list_files_owned
            async def files(args):
                return await list_files_owned(owner, args.offset, args.limit)
            async def file_inspect(args):
                # Reuse the exact selected-artifact inspection tool, not a parser
                # or raw download of arbitrary binary data in the API process.
                from uuid import uuid4
                from .artifacts import native_tools
                bound = native_tools(_conversation_db, owner=owner,
                                     allowed_ids=[args.file_id], run_id=uuid4(), authorize=reauthorize)
                tool = next(t for t in bound if t.name == "inspect_attachment")
                return await tool.ainvoke({"file_id": str(args.file_id), "offset": args.offset})
            hub.register(provider="files", risk="read_only", tools=[
                Bound("files_list", "files", "List owned encrypted artifact metadata.", Page, files),
                Bound("file_inspect", "files", "Inspect a selected owned artifact in bounded text chunks.", File, file_inspect)])

    if ("harness:artifacts" in scopes
            and os.getenv("DRAGONZPYDER_HARNESS_MCP_ARTIFACTS_ENABLED") == "1"):
        from . import artifacts
        from uuid import NAMESPACE_URL, uuid5
        if artifacts.enabled():
            async def publish(operation, args):
                # Owner and request identity pin the same-run artifact IDs.
                # Original native renderer handles MIME, limits, quota and readback.
                run_id = uuid5(NAMESPACE_URL, "harness-artifact:" + owner + ":" + str(args.request_id))
                tools = artifacts.native_tools(_conversation_db, owner=owner, allowed_ids=[],
                                                run_id=run_id, authorize=reauthorize)
                item = next(t for t in tools if t.name == operation)
                return await item.ainvoke(args.model_dump(exclude={"request_id"}))
            async def text(args):
                return await publish("create_text_artifact", args)
            async def document(args):
                return await publish("create_document_artifact", args)
            hub.register(provider="artifact_creation", risk="local", tools=[
                Bound("create_text_artifact", "artifacts", "Create an owned text artifact with a stable request ID.", TextArtifact, text, "local"),
                Bound("create_document_artifact", "artifacts", "Render an owned native Office or PDF artifact with a stable request ID.", DocumentArtifact, document, "local")])

    if "harness:memory" in scopes and getattr(request.app.state, "personal_memory_ready", False):
        from .memory import native_memory_tools
        bound = native_memory_tools(owner=owner, db_factory=_conversation_db, authorize=reauthorize)
        async def memory(args):
            return await bound[0].ainvoke({"query": args.query})
        hub.register(provider="memory", risk="read_only", tools=[
            Bound("memory_search", "memory", "Search only recall-enabled saved memories.", Query, memory)])

    manager = getattr(request.app.state, "mcp_connections", None)
    if "harness:apps" in scopes and manager is not None:
        from .mcp_connections import require_gate
        from .mcp_managed_catalog import managed_catalog_tools
        async def apps(_):
            require_gate()
            return await manager.list_connections(owner)

        async def app_read(args):
            require_gate()
            # A fresh selected account catalogue; broker re-authorizes owner,
            # current scopes, contract and exact provider tool before invocation.
            bound = await managed_catalog_tools(manager=manager, owner=owner,
                selected_account_ids=[args.connection_id], authorize=reauthorize)
            item = next((t for t in bound if t.name == args.operation), None)
            if item is None:
                raise PermissionError("Read tool unavailable")
            params = dict(args.arguments)
            if args.operation != "search_tools":
                if "provider_id" in params and params["provider_id"] != args.connection_id:
                    raise PermissionError("Account scope mismatch")
                params["provider_id"] = args.connection_id
            if args.operation == "invoke_tool" and not params.get("schema_sha256"):
                raise ValueError("First describe the exact reviewed read tool")
            # No action preparation, automatic grant or mutation operation exposed.
            return await item.ainvoke(params)
        hub.register(provider="apps", risk="read_only", tools=[
            Bound("app_connections", "apps", "List owned authenticated connection metadata.", Empty, apps),
            Bound("app_read", "apps", "Discover and invoke exact reviewed read-only connected app tools.", AppRead, app_read)])

    if ("harness:computer" in scopes
            and os.getenv("DRAGONZPYDER_HARNESS_MCP_COMPUTER_ENABLED") == "1"
            and (await status()).get("computer_enabled")):
        from .first_party_chat import ComputerCommandInput, computer_command_owned
        async def shell(args):
            return await computer_command_owned(ComputerCommandInput.model_validate(args.model_dump()),
                                                owner, reauthorize)
        async def python(args):
            payload = ComputerCommandInput(command_id=args.command_id, command=args.code,
                                           timeout_seconds=args.timeout_seconds)
            return await computer_command_owned(payload, owner, reauthorize, operation="python.exec")
        hub.register(provider="computer", risk="local", tools=[
            Bound("computer_shell", "computer", "Run one explicitly requested isolated shell command. Stable command ID required; no blind retries.", Command, shell, "local"),
            Bound("computer_python", "computer", "Execute explicitly requested Python in the isolated computer. Stable command ID required; no blind retries.", PythonCommand, python, "local")])
    return hub


def discovery_tools(has_computer, has_python=False, has_artifacts=False):
    # Keep schemas tiny at initial discovery; exact capability schemas are on demand.
    def tool(name, description, schema, read_only):
        return {"name": name, "description": description, "inputSchema": schema,
                "annotations": {"readOnlyHint": read_only, "destructiveHint": not read_only,
                    "idempotentHint": read_only, "openWorldHint": True}}
    discovery = {"type": "object", "properties": {"family": {"type": "string", "maxLength": 40}},
                 "additionalProperties": False}
    invoke = {"type": "object", "properties": {"operation": {"type": "string", "maxLength": 80},
               "arguments": {"type": "object"}}, "required": ["operation", "arguments"], "additionalProperties": False}
    tools = [tool("harness_discover", "Discover currently authorized DragonZpyder capability schemas by family.", discovery, True),
             tool("harness_read", "Invoke an exact discovered read-only capability.", invoke, True)]
    if has_computer:
        tools.append(tool("harness_computer", "Execute an explicitly requested isolated computer command.", Command.model_json_schema(), False))
    if has_python:
        tools.append(tool("harness_python", "Execute explicitly requested isolated Python.", PythonCommand.model_json_schema(), False))
    if has_artifacts:
        tools.append(tool("harness_create_artifact", "Create an explicitly requested owned artifact with a stable request ID.", invoke, False))
    return tools


def json_response(payload, status=200):
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


def rpc_error(id_, code, message):
    return json_response({"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}})


def tool_result(value, *, error=False):
    packed = json.dumps(value, ensure_ascii=False, default=str, allow_nan=False)
    if len(packed.encode()) > MAX_RESULT:
        return {"content": [{"type": "text", "text": "Result exceeds the MCP response bound; narrow or paginate the request."}], "isError": True}
    return {"content": [{"type": "text", "text": packed}], "isError": error}


async def dispatch(request, principal, method, params):
    if method == "initialize":
        selected = params.get("protocolVersion")
        return {"protocolVersion": selected if isinstance(selected, str) and selected in VERSIONS else VERSION,
                "capabilities": {"tools": {}}, "serverInfo": {"name": "DragonZpyder Harness", "version": "0.1.0"}}
    if method == "ping":
        return {}
    if method not in {"tools/list", "tools/call"}:
        return None
    hub = await build_catalog(request, principal)
    bound = {t.name: t for t in hub.tools()}
    if method == "tools/list":
        return {"tools": discovery_tools("computer_shell" in bound, "computer_python" in bound,
                                        "create_text_artifact" in bound)}
    name = params.get("name")
    args = params.get("arguments", {})
    if not isinstance(args, dict):
        raise ValueError("Invalid tool arguments")
    if name == "harness_discover":
        family = args.get("family", "")
        if set(args) - {"family"} or not isinstance(family, str) or len(family)>40:
            raise ValueError("Invalid capability family")
        return tool_result({"capabilities": [t.descriptor() for t in bound.values() if not family or t.family == family],
                            "limitations": ["No external durable workflow activation", "No external agent execution", "No external app writes"]})
    if name == "harness_computer":
        item = bound.get("computer_shell")
        call_args = args
    elif name == "harness_python":
        item = bound.get("computer_python")
        call_args = args
    elif name == "harness_create_artifact":
        if set(args) != {"operation", "arguments"} or not isinstance(args["arguments"], dict):
            raise ValueError("Invalid artifact invocation")
        item = bound.get(args["operation"]) if args["operation"] in ("create_text_artifact", "create_document_artifact") else None
        call_args = args["arguments"]
    elif name == "harness_read":
        if set(args) != {"operation", "arguments"} or not isinstance(args["operation"], str) or not isinstance(args["arguments"], dict):
            raise ValueError("Invalid read invocation")
        item = bound.get(args["operation"])
        call_args = args["arguments"]
        if item is not None and item.risk != "read_only":
            item = None
    else:
        item = None
        call_args = {}
    if item is None:
        raise PermissionError("Capability not authorized")
    if await authenticate(request) != principal:
        raise PermissionError("Authority changed")
    result = await item.ainvoke(call_args)
    if await authenticate(request) != principal:
        raise PermissionError("Authority changed; don't replay an uncertain execution")
    return tool_result(result)


@router.get("/.well-known/oauth-protected-resource" + PATH, include_in_schema=False)
async def resource_metadata():
    issuer, resource, _ = configuration()
    return json_response({"resource": resource, "authorization_servers": [issuer],
                          "scopes_supported": sorted(SCOPES), "bearer_methods_supported": ["header"]})


@router.get("/.well-known/oauth-authorization-server", include_in_schema=False)
async def authorization_metadata():
    issuer, _, _ = configuration()
    return json_response({"issuer": issuer, "authorization_endpoint": issuer + "/identity/v1/authorize",
        "token_endpoint": issuer + "/identity/v1/token", "jwks_uri": issuer + "/.well-known/jwks.json",
        "response_types_supported": ["code"], "grant_types_supported": ["authorization_code"],
        "token_endpoint_auth_methods_supported": ["none"], "code_challenge_methods_supported": ["S256"],
        "scopes_supported": sorted(SCOPES)})


@router.post(PATH, include_in_schema=False)
async def mcp_http(request: Request):
    issuer, _, _ = configuration()
    origin = request.headers.get("origin")
    # The server is intended for backend MCP clients. No cross-origin browser session use.
    if origin is not None and origin != issuer:
        raise HTTPException(403, "Origin rejected")
    try:
        principal = await authenticate(request)
    except HTTPException as exc:
        if exc.status_code == 401:
            return JSONResponse({"error": "invalid_token"}, status_code=401,
                headers={"WWW-Authenticate": 'Bearer resource_metadata="' + issuer +
                         '/.well-known/oauth-protected-resource' + PATH + '"',
                         "Cache-Control": "no-store"})
        raise
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "JSON required")
    if "application/json" not in request.headers.get("accept", ""):
        raise HTTPException(406, "JSON response must be accepted")
    protocol = request.headers.get("mcp-protocol-version")
    if protocol is not None and protocol not in VERSIONS:
        raise HTTPException(400, "Unsupported MCP protocol version")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_BODY:
            raise HTTPException(413, "Request too large")
        raw.extend(chunk)
    try:
        message = json.loads(raw)
    except (UnicodeDecodeError, ValueError):
        return rpc_error(None, -32700, "Parse error")
    if (not isinstance(message, dict) or message.get("jsonrpc") != "2.0"
            or not isinstance(message.get("method"), str)
            or not isinstance(message.get("params", {}), dict)):
        return rpc_error(None, -32600, "Invalid request")
    if "id" not in message:
        # Never execute notifications, including mutating tool calls.
        return Response(status_code=202)
    id_ = message["id"]
    if type(id_) not in (str, int):
        return rpc_error(None, -32600, "Invalid request ID")
    try:
        async with asyncio.timeout(95):
            result = await dispatch(request, principal, message["method"], message.get("params", {}))
        if result is None:
            return rpc_error(id_, -32601, "Method not found")
    except (ValueError, PermissionError, HTTPException):
        if message["method"] == "tools/call":
            result = tool_result("Capability unavailable, invalid or unauthorized; do not retry an uncertain effect.", error=True)
        else:
            return rpc_error(id_, -32602, "Invalid or unauthorized request")
    except Exception:
        if message["method"] == "tools/call":
            result = tool_result("Execution outcome unconfirmed; inspect authoritative state before retrying.", error=True)
        else:
            return rpc_error(id_, -32603, "Internal error")
    return json_response({"jsonrpc": "2.0", "id": id_, "result": result})


@router.get(PATH, include_in_schema=False)
@router.delete(PATH, include_in_schema=False)
async def no_stream():
    configuration()
    return Response(status_code=405, headers={"Allow": "POST"})
