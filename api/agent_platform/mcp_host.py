"""Version-aware SDK boundary for the existing DragonZpyder MCP broker.

No JSON-RPC implementation, new credentials store or second agent runtime.
The legacy LangChain adapter remains the default; a reviewed manifest may opt
into the official SDK 2.x path after dependency/environment qualification.
Discovery is not permission. Optional callbacks/extensions are not advertised.
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from importlib.metadata import PackageNotFoundError, version
import json
import os
from urllib.parse import urlsplit

LEGACY = "legacy_adapter"
MODERN = "sdk_auto"
SDK_MODES = frozenset({LEGACY, MODERN})
PROTOCOL_VERSIONS = frozenset({"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25", "2026-07-28"})
MAX_PAGES = 12
MAX_ITEMS = 500
MAX_SCHEMA_BYTES = 32000
MAX_RESULT_BYTES = 512000
MAX_OPERATION_SECONDS = 30
# SSE bounds and transport signatures were introduced in SDK 2.3.0.
# Qualify each upgrade explicitly rather than advertising unknown releases.
MODERN_SDK_VERSION = "2.3.0"


class McpHostUnavailable(RuntimeError):
    """Sanitized host error; do not expose provider response or credentials."""


def sdk_version():
    try:
        return version("mcp")
    except PackageNotFoundError:
        return None


def sdk_auto_ready():
    installed=sdk_version()
    return (os.getenv("DRAGONZPYDER_MCP_SDK_AUTO_ENABLED")=="1"
            and os.getenv("DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED")=="1"
            and installed == MODERN_SDK_VERSION)


def _wire(value):
    if hasattr(value,"model_dump"):
        return value.model_dump(mode="json",by_alias=True,exclude_none=True)
    if isinstance(value,dict):
        return value
    raise McpHostUnavailable("Unsupported MCP result shape")


def _size(value):
    try:
        return len(json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode())
    except (TypeError,ValueError,RecursionError):
        raise McpHostUnavailable("Invalid MCP JSON payload") from None


def profile(protocol_version,capabilities,*,backend):
    """Return a safe capability matrix, not remote instructions or permission."""
    if protocol_version not in PROTOCOL_VERSIONS:
        raise McpHostUnavailable("Unqualified MCP protocol revision")
    caps=_wire(capabilities)
    # Fixed keys only: never disclose arbitrary capability names/metadata, server
    # instructions or provider strings, which could include private credentials.
    def has(key):
        return isinstance(caps.get(key),dict)
    def flag(key,sub):
        return has(key) and caps[key].get(sub) is True
    ext=caps.get("extensions")
    extensions=ext if isinstance(ext,dict) else {}
    known_extensions=("io.modelcontextprotocol/tasks","io.modelcontextprotocol/ui",
                      "io.modelcontextprotocol/enterprise-managed-authorization")
    return {
        "protocol_version":protocol_version,"backend":backend,
        "advertised":{"tools":has("tools"),"resources":has("resources"),"prompts":has("prompts"),
            "tool_list_changed":flag("tools","listChanged") or flag("tools","list_changed"),
            "resource_list_changed":flag("resources","listChanged") or flag("resources","list_changed"),
            "prompt_list_changed":flag("prompts","listChanged") or flag("prompts","list_changed"),
            "resource_subscriptions":flag("resources","subscribe"),
            "logging":has("logging"),"completions":has("completions"),
            "extensions":[k for k in known_extensions if k in extensions]},
        "host_enabled":{"reviewed_read_tools":has("tools"),"resources":False,"prompts":False,
            "subscriptions":False,"elicitation":False,"sampling":False,"roots":False,
            "tasks":False,"apps":False,"unattended_mutations":False},
    }


def _approved_origin(url):
    p=urlsplit(url)
    if p.scheme!="https" or not p.hostname or p.port not in (None,443) or p.username or p.password or p.fragment or p.query:
        raise McpHostUnavailable("Remote MCP origin not approved")
    return p.scheme,p.hostname.lower(),p.port or 443


@asynccontextmanager
async def open_sdk_client(grant):
    """Use SDK negotiation on an already reviewed, authorized HTTPS endpoint.

    The production egress firewall remains mandatory; application-origin
    checks alone do not protect against DNS rebinding. Never forward credentials
    to another origin or advertise callbacks. The SDK may follow same-origin redirects.
    """
    if not sdk_auto_ready():
        raise McpHostUnavailable("Modern MCP SDK or egress qualification unavailable")
    from .mcp_broker import _connection
    _connection(grant)
    origin=_approved_origin(grant.url)
    try:
        import httpx2 as httpx
        from mcp import Client
        from mcp.client.streamable_http import streamable_http_client
    except ImportError:
        raise McpHostUnavailable("Modern MCP SDK unavailable") from None
    async def check_request(request):
        p=request.url
        if (p.scheme,p.host.lower(),p.port or 443)!=origin:
            raise McpHostUnavailable("Cross-origin MCP request blocked")
    try:
        async with httpx.AsyncClient(headers=dict(grant.headers),follow_redirects=False,
                trust_env=False,timeout=httpx.Timeout(20.0,connect=5.0),
                event_hooks={"request":[check_request]},
                limits=httpx.Limits(max_connections=4,max_keepalive_connections=2)) as http:
            transport=streamable_http_client(grant.url,http_client=http,max_sse_event_size=MAX_RESULT_BYTES)
            async with Client(transport,mode="auto",read_timeout_seconds=20.0,
                    input_required_max_rounds=0) as client:
                profile(client.protocol_version,client.server_capabilities,backend=MODERN)
                yield client
    except McpHostUnavailable:
        raise
    except Exception:
        raise McpHostUnavailable("Modern MCP connection or operation unsuccessful") from None


async def list_approved(client,allowed):
    """Bound pagination, validate exact approved names, never auto-authorize."""
    selected={}
    seen=set()
    cursors=set()
    cursor=None
    total=0
    for _ in range(MAX_PAGES):
        page=await client.list_tools(cursor=cursor,cache_mode="bypass")
        for item in page.tools:
            total+=1
            if total>MAX_ITEMS:
                raise McpHostUnavailable("MCP discovery item limit exceeded")
            name=item.name
            if name not in allowed:
                continue
            if name in seen:
                raise McpHostUnavailable("Duplicate approved MCP tool name")
            seen.add(name)
            schema=item.input_schema
            if not isinstance(schema,dict) or _size(schema)>MAX_SCHEMA_BYTES:
                raise McpHostUnavailable("MCP tool schema exceeds bound")
            from jsonschema.validators import validator_for
            validator_for(schema).check_schema(schema)
            selected[name]=(schema,str(item.description or "")[:4000])
        cursor=page.next_cursor
        if cursor is None:
            return selected
        if not isinstance(cursor,str) or len(cursor)>1024 or cursor in cursors:
            raise McpHostUnavailable("Invalid MCP pagination cursor")
        cursors.add(cursor)
    raise McpHostUnavailable("MCP discovery page limit exceeded")


def normalize_result(result):
    raw=_wire(result)
    if raw.get("isError") is True or raw.get("is_error") is True:
        raise McpHostUnavailable("MCP provider reported tool failure")
    # No task/continuation/elicitation result is treated as completed.
    if raw.get("resultType",raw.get("result_type","complete"))!="complete":
        raise McpHostUnavailable("MCP response requires unsupported continuation")
    if _size(raw)>MAX_RESULT_BYTES:
        raise McpHostUnavailable("MCP result exceeds host bound")
    content=raw.get("content")
    if not isinstance(content,list):
        raise McpHostUnavailable("Invalid MCP content")
    # Binary/UI resources need their own authorized renderer/artifact boundary.
    # Preserve text and structured JSON only in this increment.
    if any(not isinstance(block,dict) or block.get("type")!="text" or not isinstance(block.get("text"),str) for block in content):
        raise McpHostUnavailable("MCP content requires unsupported host handler")
    out={"content":[{"type":"text","text":b["text"]} for b in content]}
    structured=raw.get("structuredContent",raw.get("structured_content"))
    if structured is not None:
        if not isinstance(structured,dict):
            raise McpHostUnavailable("Invalid MCP structured content")
        out["structuredContent"]=structured
    return out


class ModernTool:
    """Small broker-compatible binding; all wire operations use official SDK."""
    def __init__(self,grant,name,schema,description):
        self._grant=grant
        self._remote_name=name
        self.name=name
        self.args_schema=schema
        self.description=description
        self.response_format="content"
    async def ainvoke(self,arguments):
        from .mcp_broker import schema_digest,validate_arguments
        validate_arguments(self,arguments)
        async with asyncio.timeout(MAX_OPERATION_SECONDS):
            async with open_sdk_client(self._grant) as client:
                live=await list_approved(client,frozenset({self._remote_name}))
                if self._remote_name not in live or schema_digest(live[self._remote_name][0])!=schema_digest(self.args_schema):
                    raise McpHostUnavailable("MCP schema changed before invocation")
                return normalize_result(await client.call_tool(self._remote_name,arguments))


async def modern_discover(grant):
    async with asyncio.timeout(MAX_OPERATION_SECONDS):
        async with open_sdk_client(grant) as client:
            if not profile(client.protocol_version,client.server_capabilities,backend=MODERN)["advertised"]["tools"]:
                raise McpHostUnavailable("MCP server did not advertise tools")
            selected=await list_approved(client,grant.capability_ids)
    return [ModernTool(grant,name,schema,description) for name,(schema,description) in selected.items()]


async def probe_grant(grant):
    """One explicit owner-authorized probe, not global background discovery."""
    from .mcp_broker import _connection
    config=_connection(grant)
    if grant.sdk_mode==MODERN:
        async with asyncio.timeout(MAX_OPERATION_SECONDS):
            async with open_sdk_client(grant) as client:
                return profile(client.protocol_version,client.server_capabilities,backend=MODERN)
    from langchain_mcp_adapters.client import MultiServerMCPClient
    async with asyncio.timeout(MAX_OPERATION_SECONDS):
        try:
            client=MultiServerMCPClient({grant.provider_id:config})
            # Use upstream session lifecycle; no hand-written handshake.
            async with client.session(grant.provider_id,auto_initialize=False) as session:
                info=await session.initialize()
            raw=_wire(info)
            return profile(raw.get("protocolVersion",raw.get("protocol_version")),raw.get("capabilities",{}),backend=LEGACY)
        except Exception:
            raise McpHostUnavailable("Legacy MCP capability probe unsuccessful") from None
