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
import hashlib
import os
import re
from urllib.parse import urlsplit

LEGACY = "legacy_adapter"
MODERN = "sdk_auto"
SDK_MODES = frozenset({LEGACY, MODERN})
PROTOCOL_VERSIONS = frozenset({"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25", "2026-07-28"})
MAX_PAGES = 12
MAX_ITEMS = 500
MAX_SCHEMA_BYTES = 32000
MAX_RESULT_BYTES = 512000
MAX_APP_HTML_BYTES = 1024 * 1024
MAX_APP_WIRE_BYTES = 2 * 1024 * 1024
MAX_OPERATION_SECONDS = 30
# SSE bounds and transport signatures were introduced in SDK 2.3.0.
# Qualify each upgrade explicitly rather than advertising unknown releases.
MODERN_SDK_VERSION = "2.3.0"


class McpHostUnavailable(RuntimeError):
    """Sanitized host error; do not expose provider response or credentials."""


def _sdk_transport_failure(exc):
    """Preserve only bounded, locally classified SDK transport categories."""
    from .mcp_network_boundary import child_failure
    category = child_failure(exc)
    return McpHostUnavailable({
        "http_auth_denied": "Modern MCP HTTP authorization denied",
        "http_not_found": "Modern MCP HTTP endpoint not found",
        "http_rate_limited": "Modern MCP HTTP rate limited",
        "http_client_error": "Modern MCP HTTP client error",
        "http_server_error": "Modern MCP HTTP server error",
        "http_redirect": "Modern MCP HTTP redirect rejected",
        "transport_connect": "Modern MCP transport connection failed",
        "transport_timeout": "Modern MCP transport timed out",
        "transport_protocol": "Modern MCP transport protocol failed",
        "sdk_validation": "Modern MCP wire result validation failed",
        "sdk_protocol": "Modern MCP protocol rejected tool call",
    }.get(category, "Modern MCP connection or operation unsuccessful"))


def sdk_version():
    try:
        return version("mcp")
    except PackageNotFoundError:
        return None


def sdk_auto_ready():
    installed=sdk_version()
    return (os.getenv("DRAGONZPYDER_MCP_SDK_AUTO_ENABLED")=="1"
            and os.getenv("DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED")=="1"
            and (installed == MODERN_SDK_VERSION or __import__(__package__ + ".mcp_network_boundary", fromlist=["modern_available"]).modern_available()))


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


def valid_primitive_id(kind,value):
    """Only independently reviewed exact identifiers, not patterns or templates.

    URIs are opaque server-side resource names, never destinations for host HTTP.
    Exclude credential-bearing query strings and userinfo from reviewed IDs.
    """
    if not isinstance(value,str) or not value or len(value)>512:
        return False
    if kind=="prompt":
        return bool(re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}",value))
    if kind!="resource" or any(ord(ch)<33 or ord(ch)==127 or ch in "{}*<>\\" for ch in value):
        return False
    try:
        p=urlsplit(value)
        return bool(p.scheme and (p.netloc or p.path) and not p.username and not p.password
                    and not p.query and not p.fragment)
    except ValueError:
        return False


def _approved_origin(url):
    p=urlsplit(url)
    if p.scheme!="https" or not p.hostname or p.port not in (None,443) or p.username or p.password or p.fragment or p.query:
        raise McpHostUnavailable("Remote MCP origin not approved")
    return p.scheme,p.hostname.lower(),p.port or 443


def _single_host_failure(error):
    """Recover only one classified host error from SDK task-group wrapping."""
    depth = 0
    while isinstance(error, ExceptionGroup):
        if len(error.exceptions) != 1 or depth >= 8:
            return None
        error = error.exceptions[0]
        depth += 1
    return error if type(error) is McpHostUnavailable else None


class GoogleStatelessClient:
    """Pinned Workspace transport: bounded stateless JSON-RPC over existing egress.

    No session initialization, callback, notification, external URL, or replay.
    The same grant/schema checks and approval ledger used by the SDK remain in force.
    """
    protocol_version="2026-07-28"
    server_capabilities={"tools":{}}

    def __init__(self,http,grant,interactive):
        self.http=http
        self.grant=grant
        self.interactive=interactive
        self.session=self
        self.output_schemas={}

    async def rpc(self,method,params):
        from uuid import uuid4
        request_id=str(uuid4())
        if method not in ("server/discover","tools/list","tools/call"):
            raise McpHostUnavailable("Unapproved Workspace protocol method")
        if method!="server/discover":
            params={**params,"_meta":{
                "io.modelcontextprotocol/protocolVersion":self.protocol_version,
                "io.modelcontextprotocol/clientInfo":{"name":"DragonZpyder","version":"1.0"},
                "io.modelcontextprotocol/clientCapabilities":{"elicitation":{"form":{}}} if self.interactive else {}}}
        request={"jsonrpc":"2.0","id":request_id,"method":method,"params":params}
        headers={"Content-Type":"application/json","Accept":"application/json, text/event-stream",
                 "MCP-Protocol-Version":self.protocol_version,"Mcp-Method":method}
        if method=="tools/call":
            # Route only the exact signed tool identity already checked in call_tool.
            name=params["name"]
            if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}",name):
                raise McpHostUnavailable("MCP tool not advertised")
            headers["Mcp-Name"]=name
        async with self.http.stream("POST",self.grant.url,json=request,headers=headers) as response:
            # A modern protocol header rejection is an HTTP 400 JSON-RPC error.
            # Inspect only bounded JSON and exact known codes, never remote text.
            if response.status_code==400 and response.headers.get("content-type","").split(";")[0].strip().lower()=="application/json":
                diagnostic=bytearray()
                async for chunk in response.aiter_bytes():
                    diagnostic.extend(chunk)
                    if len(diagnostic)>16384:
                        break
                if len(diagnostic)<=16384:
                    try:
                        obj=json.loads(diagnostic)
                    except (ValueError,UnicodeError,RecursionError):
                        obj=None
                    if isinstance(obj,dict) and obj.get("jsonrpc")=="2.0" and obj.get("id")==request_id and isinstance(obj.get("error"),dict):
                        code=obj["error"].get("code")
                        if type(code) is int and code in (-32020,-32021,-32022,-32601,-32602):
                            self._result(obj,request_id)
            response.raise_for_status()
            content_type=response.headers.get("content-type","").split(";")[0].strip().lower()
            if content_type not in ("application/json","text/event-stream"):
                raise McpHostUnavailable("Invalid Workspace content type")
            buffer=bytearray()
            async for chunk in response.aiter_bytes():
                buffer.extend(chunk)
                if len(buffer)>MAX_RESULT_BYTES:
                    raise McpHostUnavailable("MCP result exceeds host bound")
                if content_type=="text/event-stream":
                    # A stateless response may keep the stream open after its result.
                    parts=bytes(buffer).replace(b"\r\n",b"\n").split(b"\n\n")
                    for event in parts[:-1]:
                        data=b"\n".join(line[5:].lstrip(b" ") for line in event.split(b"\n") if line.startswith(b"data:"))
                        if data:
                            obj=json.loads(data)
                            if isinstance(obj,dict) and obj.get("id")==request_id:
                                return self._result(obj,request_id)
            if content_type=="application/json":
                return self._result(json.loads(buffer),request_id)
            raise McpHostUnavailable("Workspace response missing matching result")

    @staticmethod
    def _result(obj,request_id):
        if not isinstance(obj,dict) or obj.get("jsonrpc")!="2.0" or obj.get("id")!=request_id:
            raise McpHostUnavailable("Invalid Workspace response identity")
        if "error" in obj:
            error=obj["error"]
            code=error.get("code") if isinstance(error,dict) else None
            if type(code) is not int: code=None
            raise McpHostUnavailable({-32020:"Workspace MCP header mismatch",
                -32021:"Workspace approval capability required",
                -32022:"Workspace MCP protocol version unsupported",
                -32601:"MCP tool not advertised",
                -32602:"MCP arguments do not satisfy the advertised schema"}.get(code,"Modern MCP protocol rejected tool call"))
        if not isinstance(obj.get("result"),dict):
            raise McpHostUnavailable("Invalid Workspace response result")
        return obj["result"]

    async def list_tools(self,*,cursor=None,cache_mode=None):
        from types import SimpleNamespace
        raw=await self.rpc("tools/list",{"cursor":cursor} if cursor is not None else {})
        if not isinstance(raw.get("tools"),list) or len(raw["tools"])>MAX_ITEMS:
            raise McpHostUnavailable("Invalid Workspace tool catalog")
        items=[]
        for t in raw["tools"]:
            if not isinstance(t,dict) or not isinstance(t.get("name"),str):
                raise McpHostUnavailable("Invalid Workspace tool metadata")
            if isinstance(t.get("outputSchema"),dict):
                self.output_schemas[t["name"]]=t["outputSchema"]
            items.append(SimpleNamespace(name=t["name"],description=t.get("description",""),
                input_schema=t.get("inputSchema"),meta=t.get("_meta")))
        return SimpleNamespace(tools=items,next_cursor=raw.get("nextCursor"))

    async def call_tool(self,name,arguments,*,allow_input_required=False,request_state=None,input_responses=None):
        if name not in self.grant.capability_ids:
            raise McpHostUnavailable("MCP tool outside signed grant")
        from .google_workspace_mcp import endpoint
        from .workspace_results import validate_calendar_arguments,validate_calendar_result,result_object
        calendar=self.grant.url==endpoint("calendar")
        if calendar:
            try:validate_calendar_arguments(name,arguments)
            except ValueError:raise McpHostUnavailable("MCP arguments do not satisfy the advertised schema") from None
        params={"name":name,"arguments":arguments}
        if request_state is not None:
            if not self.interactive or not input_responses:
                raise McpHostUnavailable("Workspace continuation not authorized")
            params.update(requestState=request_state,inputResponses={k:_wire(v) for k,v in input_responses.items()})
        raw=await self.rpc("tools/call",params)
        if raw.get("resultType")=="input_required":
            if not self.interactive or not allow_input_required:
                raise McpHostUnavailable("Workspace approval capability required")
            return raw
        if calendar and not raw.get("isError"):
            try:validate_calendar_result(name,raw)
            except ValueError as exc:
                if str(exc)=="Calendar event list not returned":
                    raise McpHostUnavailable("Calendar event list not returned") from None
                raise McpHostUnavailable("Invalid MCP structured content") from None
        schema=self.output_schemas.get(name)
        if schema and not raw.get("isError"):
            from jsonschema.validators import validator_for
            from referencing import Registry
            try:
                validator_for(schema)(schema,registry=Registry()).validate(result_object(raw))
            except Exception:
                raise McpHostUnavailable("Modern MCP output schema validation failed") from None
        return raw


def use_google_stateless_transport(grant, *, interactive_form=False):
    from .google_workspace_mcp import endpoint,SERVICES
    return grant.url in {endpoint(service) for service in SERVICES}


@asynccontextmanager
async def open_sdk_client(grant,*,interactive_form=False,metadata_only=False):
    """Use SDK negotiation on an already reviewed, authorized HTTPS endpoint.

    The production egress firewall remains mandatory; application-origin
    checks alone do not protect against DNS rebinding. Never forward credentials
    to another origin or advertise callbacks. The SDK may follow same-origin redirects.
    """
    if grant.isolated or not sdk_auto_ready() or sdk_version()!=MODERN_SDK_VERSION:
        raise McpHostUnavailable("Modern MCP SDK or egress qualification unavailable")
    from .mcp_broker import _connection
    if metadata_only:
        _connection(grant, metadata_only=True)
    else:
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
                **({"proxy":"http://127.0.0.1:18443"} if os.getenv("DRAGONZPYDER_MCP_ISOLATED_CHILD")=="1" else {}),
                event_hooks={"request":[check_request]},
                limits=httpx.Limits(max_connections=4,max_keepalive_connections=2)) as http:
            if use_google_stateless_transport(grant,interactive_form=interactive_form):
                # Google Workspace endpoints use stateless JSON-RPC. Ordinary
                # calls must not advertise elicitation or negotiate a session.
                # No fallback or replay after any tool call.
                client=GoogleStatelessClient(http,grant,interactive_form)
                # tools/list is independently supported by Workspace; do not
                # make optional server metadata discovery a prerequisite.
                yield client
                return
            transport=streamable_http_client(grant.url,http_client=http,max_sse_event_size=MAX_APP_WIRE_BYTES if grant.primitive_kind=="resource" and str(grant.primitive_id).startswith("ui://") else MAX_RESULT_BYTES)
            async def reject_callback(*args,**kwargs):
                raise McpHostUnavailable("Unapproved callback")
            options={"elicitation_callback":reject_callback} if interactive_form else {}
            async with Client(transport,mode="auto",read_timeout_seconds=20.0,
                    input_required_max_rounds=0,**options) as client:
                profile(client.protocol_version,client.server_capabilities,backend=MODERN)
                yield client
    except McpHostUnavailable:
        raise
    except ExceptionGroup as exc:
        classified = _single_host_failure(exc)
        if classified is not None:
            raise classified from None
        raise _sdk_transport_failure(exc) from None
    except Exception as exc:
        raise _sdk_transport_failure(exc) from None


def _ui_discovery(item, *, audience="model"):
    """Project only model visibility and a non-authoritative UI presence flag.

    UI resource identifiers remain opaque, never fetched or exposed to the
    model in this increment. A malformed explicit visibility fails closed.
    """
    meta = _wire(item).get("_meta") if hasattr(item,"model_dump") else getattr(item,"meta",None)
    if meta is None:
        return True, False
    if not isinstance(meta,dict):
        return False, False
    ui=meta.get("ui",{})
    if not isinstance(ui,dict):
        return False, False
    visibility=ui.get("visibility",["model","app"])
    if (not isinstance(visibility,list) or not visibility or
            any(v not in ("model","app") for v in visibility)):
        return False, False
    uri=ui.get("resourceUri",meta.get("ui/resourceUri"))
    legacy=meta.get("ui/resourceUri",uri)
    advertised=(uri==legacy and isinstance(uri,str) and uri.startswith("ui://")
                and valid_primitive_id("resource",uri))
    return audience in visibility, uri if advertised else None


async def list_approved(client,allowed,*,ui_discovery=None,ui_resources=None,audience="model"):
    """Bound pagination, validate exact approved names, never auto-authorize."""
    if audience not in ("model","app"):
        raise McpHostUnavailable("Invalid MCP tool audience")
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
            if allowed is not None and name not in allowed:
                continue
            if name in seen:
                raise McpHostUnavailable("Duplicate approved MCP tool name")
            seen.add(name)
            model_visible,app_advertised=_ui_discovery(item,audience=audience)
            if not model_visible:
                continue
            if ui_discovery is not None and app_advertised:
                ui_discovery.add(name)
            if ui_resources is not None and app_advertised:
                ui_resources[name]=app_advertised
            if allowed is None:
                # Metadata discovery does not depend on every schema being invocable.
                selected[name]=({},str(item.description or "")[:4000])
                continue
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
    # Some providers (including GitHub file reads) embed text directly in
    # ResourceContents. Treat it exactly as untrusted tool-returned text,
    # never dereference the URI or forward metadata to an active renderer.
    blocks=[]
    for block in content:
        if not isinstance(block,dict):
            raise McpHostUnavailable("MCP content requires unsupported host handler")
        if block.get("type")=="text" and isinstance(block.get("text"),str):
            blocks.append({"type":"text","text":block["text"]})
            continue
        resource=block.get("resource")
        if block.get("type")=="resource" and isinstance(resource,dict):
            uri=resource.get("uri")
            mime=resource.get("mimeType",resource.get("mime_type","text/plain"))
            media=mime.split(";",1)[0].strip().lower() if isinstance(mime,str) else ""
            allowed=(media.startswith("text/") and media not in {"text/html","text/javascript","text/css","text/xml-external-parsed-entity"}
                     or media in {"application/json","application/xml"} or media.endswith(("+json","+xml")))
            if (isinstance(uri,str) and 0<len(uri)<=4096 and not uri.lower().startswith("ui:")
                    and allowed and isinstance(resource.get("text"),str)
                    and "blob" not in resource):
                blocks.append({"type":"text","text":resource["text"]})
                continue
        raise McpHostUnavailable("MCP content requires unsupported host handler")
    out={"content":blocks}
    structured=raw.get("structuredContent",raw.get("structured_content"))
    if structured is not None:
        # SDK 2.x can return structured collections (e.g. GitHub branch lists).
        # Preserve them as data rather than imposing an object-only envelope.
        # The SDK validates the advertised output schema; the existing JSON,
        # size, continuation, and error checks still apply to the whole result.
        if not isinstance(structured,(dict,list)):
            raise McpHostUnavailable("Invalid MCP structured content")
        out["structuredContent"]=structured
    return out


async def _call_tool_once(client, name, arguments):
    """Use the SDK session directly: no automatic relist/resend or continuation.

    Classify failures without exposing server exception text, validation inputs,
    HTTP payloads, or credentials. Output validation remains in the SDK.
    """
    from pydantic import ValidationError
    try:
        return await client.session.call_tool(name, arguments)
    except McpHostUnavailable:
        raise
    except ValidationError:
        raise McpHostUnavailable("Modern MCP wire result validation failed") from None
    except TimeoutError:
        raise McpHostUnavailable("Modern MCP tool call timed out") from None
    except Exception as exc:
        # The pinned SDK exposes output-schema errors as RuntimeError, not a
        # dedicated type. Only classify its fixed prefixes; never return them.
        if type(exc) is RuntimeError and str(exc).startswith((
                "Invalid structured content returned by tool ",
                "Invalid schema for tool ",
        )):
            reason = "Modern MCP output schema validation failed"
        elif type(exc) is RuntimeError and str(exc).startswith("Tool ") and str(exc).endswith(
                " has an output schema but did not return structured content"):
            reason = "Modern MCP structured content missing"
        elif any(cls.__name__ == "MCPError" and cls.__module__ == "mcp.shared.exceptions"
                 for cls in type(exc).__mro__):
            reason = "Modern MCP protocol rejected tool call"
        else:
            raise _sdk_transport_failure(exc) from None
        raise McpHostUnavailable(reason) from None


class ModernTool:
    """Small broker-compatible binding; all wire operations use official SDK."""
    def __init__(self,grant,name,schema,description,*,verified_client=None,audience="model"):
        self._grant=grant
        self._remote_name=name
        self.name=name
        self.args_schema=schema
        self.description=description
        self.response_format="content"
        self._verified_client=verified_client
        self._audience=audience
    async def ainvoke(self,arguments):
        from .mcp_broker import schema_digest,validate_arguments
        validate_arguments(self,arguments)
        if self._verified_client is not None:
            # The enclosing operation has just discovered this exact schema
            # in this same live session. The broker checks the expected digest.
            return normalize_result(await _call_tool_once(self._verified_client,self._remote_name,arguments))
        async with asyncio.timeout(MAX_OPERATION_SECONDS):
            async with open_sdk_client(self._grant) as client:
                live=await list_approved(client,frozenset({self._remote_name}),audience=self._audience)
                if self._remote_name not in live or schema_digest(live[self._remote_name][0])!=schema_digest(self.args_schema):
                    raise McpHostUnavailable("MCP schema changed before invocation")
                return normalize_result(await _call_tool_once(client,self._remote_name,arguments))


async def advertised_tool_catalog(grant):
    """List server-advertised metadata, never invoke a tool or confer authority."""
    if grant.isolated:
        from .mcp_network_boundary import advertised_catalog
        return await advertised_catalog(grant)
    ui_discovery=set()
    if grant.sdk_mode==MODERN:
        async with asyncio.timeout(MAX_OPERATION_SECONDS):
            async with open_sdk_client(grant, metadata_only=True) as client:
                if not profile(client.protocol_version,client.server_capabilities,backend=MODERN)["advertised"]["tools"]:
                    return []
                tools=await list_approved(client,None,ui_discovery=ui_discovery)
        names=[{"name":name,"description":description[:300]} for name,(_,description) in tools.items()]
    else:
        from .mcp_broker import _connection
        from langchain_mcp_adapters.client import MultiServerMCPClient
        async with asyncio.timeout(MAX_OPERATION_SECONDS):
            client=MultiServerMCPClient({grant.provider_id:_connection(grant)})
            discovered=await client.get_tools()
        if len(discovered)>MAX_ITEMS:
            raise McpHostUnavailable("MCP discovery item limit exceeded")
        names=[{"name":t.name,"description":str(t.description or "")[:300]} for t in discovered]
    if len(names)>MAX_ITEMS or len({x["name"] for x in names})!=len(names):
        raise McpHostUnavailable("Invalid advertised tool catalog")
    if any(not re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}",x["name"]) for x in names):
        raise McpHostUnavailable("Invalid advertised tool name")
    secret=grant.headers.get("Authorization","")[7:]
    return [{"name":x["name"],"description":x["description"].replace(secret,"[redacted]") if secret else x["description"],
             **({"mcp_app_advertised":True} if x["name"] in ui_discovery else {})}
            for x in names if not secret or secret not in x["name"]]


async def modern_invoke(grant, *, name, arguments, expected_schema_sha256,audience="model",artifact_bound=False):
    """One SDK session and one live schema check per isolated invocation.

    Preserve the broker's grant, digest, argument, failure and receipt checks.
    No retry, direct transport fallback or reuse across users/operations.
    """
    from .mcp_broker import invoke_granted_mcp_tool, tool_alias, schema_digest
    if name not in grant.capability_ids:
        raise McpHostUnavailable("MCP tool outside signed grant")
    async with asyncio.timeout(MAX_OPERATION_SECONDS):
        async with open_sdk_client(grant) as client:
            selected=await list_approved(client,frozenset({name}),audience=audience)
            if name not in selected:
                raise McpHostUnavailable("MCP tool not advertised")
            schema,description=selected[name]
            # Compare the original digest before entering the broker. A plain
            # ValueError raised inside the real SDK context can be wrapped by
            # its task group and misclassified as a transport failure. Preserve
            # the existing typed pre-dispatch rejection; never adopt drift.
            if expected_schema_sha256 is not None and schema_digest(schema)!=expected_schema_sha256:
                raise McpHostUnavailable("MCP schema changed before invocation")
            tool=ModernTool(grant,name,schema,description,verified_client=client,audience=audience)
            tool.name=tool_alias(grant.provider_id,name)
            return await invoke_granted_mcp_tool(
                tools=[tool],provider_id=grant.provider_id,capability_id=name,
                approved_ids=grant.capability_ids,arguments=arguments,
                expected_schema_sha256=expected_schema_sha256,timeout_seconds=30,
                **({"artifact_bound":artifact_bound} if artifact_bound else {}))


async def modern_discover(grant,*,audience="model"):
    async with asyncio.timeout(MAX_OPERATION_SECONDS):
        async with open_sdk_client(grant) as client:
            if not profile(client.protocol_version,client.server_capabilities,backend=MODERN)["advertised"]["tools"]:
                raise McpHostUnavailable("MCP server did not advertise tools")
            selected=await list_approved(client,grant.capability_ids,audience=audience)
    return [ModernTool(grant,name,schema,description,audience=audience) for name,(schema,description) in selected.items()]


async def probe_grant(grant):
    """One explicit owner-authorized probe, not global background discovery."""
    from .mcp_broker import _connection
    config=_connection(grant)
    from .mcp_network_boundary import probe
    if grant.isolated:
        return await probe(grant)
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


async def read_granted_primitive(grant):
    """Read an exact reviewed resource or argument-free prompt via the SDK.

    No direct fetching of resource URIs, prompt execution, or automatic
    continuation. Provider text is untrusted data, not a privileged message.
    """
    from .mcp_broker import _connection
    _connection(grant)
    if grant.primitive_kind=="resource" and isinstance(grant.primitive_id,str) and grant.primitive_id.lower().startswith("ui:"):
        raise McpHostUnavailable("UI resources require a dedicated app host boundary")
    if grant.isolated:
        from .mcp_network_boundary import primitive
        return await primitive(grant)
    kind,identifier=grant.primitive_kind,grant.primitive_id
    if kind not in ("resource","prompt") or not valid_primitive_id(kind,identifier):
        raise McpHostUnavailable("Exact reviewed primitive grant required")
    async with asyncio.timeout(MAX_OPERATION_SECONDS):
        async with open_sdk_client(grant) as client:
            advertised=profile(client.protocol_version,client.server_capabilities,backend=MODERN)["advertised"]
            if not advertised["resources" if kind=="resource" else "prompts"]:
                raise McpHostUnavailable("Primitive not advertised")
            if kind=="resource":
                raw=_wire(await client.read_resource(identifier,cache_mode="bypass"))
            else:
                raw=_wire(await client.get_prompt(identifier,{}))
    if raw.get("resultType",raw.get("result_type","complete"))!="complete" or _size(raw)>MAX_RESULT_BYTES:
        raise McpHostUnavailable("Primitive result incomplete or oversized")
    if kind=="resource":
        items=raw.get("contents")
        if not isinstance(items,list) or not 1<=len(items)<=32:
            raise McpHostUnavailable("Unsupported resource contents")
        texts=[]
        for item in items:
            if (not isinstance(item,dict) or item.get("uri")!=identifier or
                    not isinstance(item.get("text"),str) or "blob" in item):
                raise McpHostUnavailable("Resource result outside exact text grant")
            texts.append(item["text"])
        result={"texts":texts}
    else:
        items=raw.get("messages")
        if not isinstance(items,list) or not 1<=len(items)<=32:
            raise McpHostUnavailable("Unsupported prompt messages")
        texts=[]
        for item in items:
            content=item.get("content") if isinstance(item,dict) else None
            if not isinstance(content,dict) or content.get("type")!="text" or not isinstance(content.get("text"),str):
                raise McpHostUnavailable("Prompt requires unsupported host content")
            texts.append(content["text"])
        # Deliberately discard all provider roles; never synthesize system or
        # assistant messages from a server's prompt.
        result={"texts":texts}
    return {"kind":kind,"identifier":identifier,"result":result,"untrusted_external_data":True}


async def read_reviewed_app_resource(grant, *, tool_name):
    """Host-internal fetch only; no tool, HTTP route or renderer exports this.

    Requires an exact reviewed resource grant and a fresh association with a
    model-visible tool on the same server. Never fetch ui:// over host HTTP.
    """
    from .mcp_broker import _connection
    _connection(grant)
    uri=grant.primitive_id
    if (grant.primitive_kind!="resource" or grant.sdk_mode!=MODERN
            or not isinstance(uri,str) or not uri.startswith("ui://")
            or not valid_primitive_id("resource",uri)
            or not isinstance(tool_name,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}",tool_name)):
        raise McpHostUnavailable("Exact reviewed MCP app resource grant required")
    if grant.isolated:
        from .mcp_network_boundary import app_resource
        return await app_resource(grant,tool_name=tool_name)
    async with asyncio.timeout(MAX_OPERATION_SECONDS):
        async with open_sdk_client(grant) as client:
            caps=profile(client.protocol_version,client.server_capabilities,backend=MODERN)["advertised"]
            if not caps["tools"] or not caps["resources"]:
                raise McpHostUnavailable("MCP app resource discovery unavailable")
            resources={}
            await list_approved(client,frozenset({tool_name}),ui_resources=resources)
            if resources.get(tool_name)!=uri:
                raise McpHostUnavailable("MCP app resource association changed")
            raw=_wire(await client.read_resource(uri,cache_mode="bypass"))
    if raw.get("resultType",raw.get("result_type","complete"))!="complete" or _size(raw)>MAX_APP_WIRE_BYTES:
        raise McpHostUnavailable("MCP app resource incomplete or oversized")
    items=raw.get("contents")
    if not isinstance(items,list) or len(items)!=1 or not isinstance(items[0],dict):
        raise McpHostUnavailable("Unsupported MCP app resource contents")
    item=items[0]
    mime=item.get("mimeType",item.get("mime_type"))
    html=item.get("text")
    if (item.get("uri")!=uri or not isinstance(mime,str)
            or mime.replace(" ","").lower()!="text/html;profile=mcp-app"
            or not isinstance(html,str) or not html.strip() or "blob" in item):
        raise McpHostUnavailable("Invalid MCP app resource identity or content type")
    encoded=html.encode("utf-8")
    secret=grant.headers.get("Authorization","")[7:]
    if len(encoded)>MAX_APP_HTML_BYTES or (secret and secret in html):
        raise McpHostUnavailable("MCP app resource exceeds host boundary")
    # Do not pass provider CSP, permissions, scripts or metadata as host
    # policy. HTML is still untrusted and must only reach an isolated view.
    return {"uri":uri,"mime_type":"text/html;profile=mcp-app","html":html,
            "sha256":hashlib.sha256(encoded).hexdigest(),"untrusted_external_data":True}


async def app_resource_catalog(grant):
    """Host-only association inventory, never added to model-facing metadata."""
    from .mcp_broker import _connection
    _connection(grant,metadata_only=True)
    if grant.sdk_mode!=MODERN:
        return []
    if grant.isolated:
        from .mcp_network_boundary import app_catalog
        return await app_catalog(grant)
    async with asyncio.timeout(MAX_OPERATION_SECONDS):
        async with open_sdk_client(grant,metadata_only=True) as client:
            caps=profile(client.protocol_version,client.server_capabilities,backend=MODERN)["advertised"]
            if not caps["tools"] or not caps["resources"]:
                return []
            resources={}
            await list_approved(client,None,ui_resources=resources)
    secret=grant.headers.get("Authorization","")[7:]
    return [{"tool_name":name,"resource_uri":uri} for name,uri in resources.items()
            if re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}",name) and not (secret and (secret in name or secret in uri))]


async def invoke_app_read(grant, *, name, arguments):
    """App-audience read via the existing exact grant/schema/result broker.

    Only the browser host issues this operation after validating the view and
    independently reviewed read policy. Provider annotations alone grant nothing.
    """
    from .mcp_broker import _connection, invoke_granted_mcp_tool, tool_alias, schema_digest
    _connection(grant)
    if grant.sdk_mode!=MODERN or grant.primitive_kind is not None or grant.capability_ids!=frozenset({name}):
        raise McpHostUnavailable("Exact MCP app read grant required")
    if grant.isolated:
        from .mcp_network_boundary import app_read
        return await app_read(grant,name=name,arguments=arguments)
    async with asyncio.timeout(MAX_OPERATION_SECONDS):
        async with open_sdk_client(grant) as client:
            selected=await list_approved(client,frozenset({name}),audience="app")
            if name not in selected:
                raise McpHostUnavailable("Tool unavailable to app audience")
            schema,description=selected[name]
            remote=ModernTool(grant,name,schema,description,verified_client=client)
            remote.name=tool_alias(grant.provider_id,name)
            result=await invoke_granted_mcp_tool(tools=[remote],provider_id=grant.provider_id,
                capability_id=name,approved_ids=grant.capability_ids,arguments=arguments,
                expected_schema_sha256=schema_digest(schema),timeout_seconds=30)
            from dataclasses import asdict
            from .mcp_managed_catalog import _redact
            return {"receipt":asdict(result.receipt),
                    "result":_redact(result.result,grant.headers.get("Authorization","")[7:])}
