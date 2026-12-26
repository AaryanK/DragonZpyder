"""Provider-independent MCP external network boundary, disabled by default.

The API retains durable credentials and authorization. A fixed, bounded operation runs
in an unprivileged Bubblewrap network namespace. The only outbound path is a
per-operation Unix socket relay with exact TLS authority and DNS/IP pinning.
No application DB, environment secrets, arbitrary shell, or additional writable mounts are
made available to the child. This is not a general-purpose network sandbox.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import http.server
import ipaddress
import json
import logging
import os
import re
from pathlib import Path
import select
import signal
import socket
import socketserver
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit

import httpx

MODERN_PYTHON = "/opt/dz-mcp-sdk2/bin/python"
GITHUB_URL = "https://api.githubcopilot.com/mcp"
MAX_INPUT = 128_000
from .mcp_artifact_binding import MAX_ARTIFACT_WIRE_BYTES,operation_input_limit
MAX_OUTPUT = 256_000
MAX_APP_OUTPUT = 2 * 1024 * 1024

def _output_limit(operation):
    return MAX_APP_OUTPUT if operation.get("op")=="app_resource" else MAX_OUTPUT

MAX_HTTP = 65_536
PROXY = "http://127.0.0.1:18443"
APP = Path(__file__).resolve().parents[1]
_slots = asyncio.Semaphore(2)
log = logging.getLogger(__name__)
_READY = b"DZ_MCP_NAMESPACE_READY\n"


class BoundaryDenied(RuntimeError):
    pass


class ProviderOperationFailure(BoundaryDenied):
    """Only fixed, locally classified failure categories cross the runner."""
    def __init__(self, category):
        self.category=category if category in public_failure_categories() else "child_rejected"
        super().__init__("Restricted provider operation failed")


def enabled():
    return os.getenv("DRAGONZPYDER_MCP_NAMESPACE_ENABLED") == "1"


def remote_runner_enabled():
    return os.getenv("DRAGONZPYDER_MCP_REMOTE_RUNNER_ENABLED") == "1"


def modern_available():
    return enabled() and (remote_runner_enabled() or Path(MODERN_PYTHON).is_file())


def _json(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()


def _b64(data):
    return base64.b64encode(data).decode("ascii")


def _unb64(data):
    return base64.b64decode(data, validate=True)


def _answers(host, allowed_hosts):
    if host not in allowed_hosts:
        raise BoundaryDenied("Unreviewed authority")
    answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not answers or len(answers) > 32:
        raise BoundaryDenied("Invalid DNS answers")
    for family, _, _, _, addr in answers:
        ip = ipaddress.ip_address(addr[0])
        if (family not in (socket.AF_INET, socket.AF_INET6)
                or not ip.is_global or ip.is_multicast or ip.is_reserved
                or getattr(ip, "ipv4_mapped", None) is not None):
            raise BoundaryDenied("Non-public DNS answer")
    return answers


def _pipe(a, b):
    deadline = time.monotonic() + 45
    for _ in range(4096):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        ready, _, _ = select.select((a, b), [], [], min(remaining, 10))
        if not ready:
            return
        for src in ready:
            data = src.recv(65536)
            if not data:
                return
            (b if src is a else a).sendall(data)


class _BoundedThreads(socketserver.ThreadingMixIn):
    daemon_threads = True
    block_on_close = False

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def handle_error(self, request, address):
        pass


class _RelayHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def setup(self):
        self.request.settimeout(8)
        super().setup()

    def log_message(self, *args):
        pass

    def do_CONNECT(self):
        host, sep, port = self.path.rpartition(":")
        if not sep or port != "443" or host not in self.server.allowed_hosts:
            self.send_error(403)
            return
        upstream = None
        try:
            for family, kind, proto, _, addr in _answers(host, self.server.allowed_hosts):
                s = socket.socket(family, kind, proto)
                s.settimeout(4)
                try:
                    s.connect(addr)
                    upstream = s
                    break
                except OSError:
                    s.close()
            if upstream is None:
                raise BoundaryDenied("Upstream unavailable")
        except (OSError, BoundaryDenied):
            self.send_error(502)
            return
        self.close_connection = True
        with upstream:
            self.send_response_only(200, "Connection established")
            self.end_headers()
            try:
                _pipe(self.connection, upstream)
            except OSError:
                pass


class _Relay(_BoundedThreads, socketserver.UnixStreamServer):
    def __init__(self, path, allowed_hosts):
        self.allowed_hosts = frozenset(allowed_hosts)
        self.slots = threading.BoundedSemaphore(4)
        super().__init__(path, _RelayHandler)


class _BridgeHandler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(8)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as upstream:
            upstream.settimeout(8)
            upstream.connect("/relay/relay.sock")
            _pipe(self.request, upstream)


class _Bridge(_BoundedThreads, socketserver.TCPServer):
    def __init__(self):
        self.slots = threading.BoundedSemaphore(4)
        super().__init__(("127.0.0.1", 18443), _BridgeHandler)


def _start(server):
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval":0.1}, daemon=True)
    thread.start()
    return server


def _namespace_args(relay_dir, modern=False):
    uid, gid = os.getuid(), os.getgid()
    if uid == 0 or not Path("/usr/bin/bwrap").is_file():
        raise BoundaryDenied("Unprivileged namespace launcher unavailable")
    if modern and not modern_available():
        raise BoundaryDenied("Modern isolated SDK unavailable")
    extra = ["--ro-bind", "/opt/dz-mcp-sdk2", "/opt/dz-mcp-sdk2"] if modern else []
    interpreter = MODERN_PYTHON if modern else "/usr/local/bin/python3"
    return [
        "/usr/bin/bwrap", "--unshare-user", "--unshare-pid", "--unshare-net",
        "--unshare-ipc", "--unshare-uts", "--disable-userns", "--as-pid-1",
        "--die-with-parent", "--new-session", "--uid", str(uid), "--gid", str(gid),
        "--cap-drop", "ALL", "--clearenv",
        "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/sbin", "/sbin", "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib64", "/lib64",
        "--ro-bind", "/etc/passwd", "/etc/passwd", "--ro-bind", "/etc/group", "/etc/group",
        "--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache",
        "--ro-bind", "/etc/ssl/certs", "/etc/ssl/certs",
        "--ro-bind", str(APP / "agent_platform"), "/code/agent_platform",
        "--ro-bind", relay_dir, "/relay", "--proc", "/proc", "--dev", "/dev",
        *extra, "--tmpfs", "/tmp", "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin",
        "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
        "--setenv", "PYTHONPATH", "/code", "--remount-ro", "/", "--chdir", "/code",
        interpreter, "-m", "agent_platform.mcp_network_boundary",
        "--child", os.readlink("/proc/self/ns/net"),
    ]


# Only fixed local error messages can be translated into diagnostics.
_CHILD_FAILURES = {
    "Modern MCP wire result validation failed": "wire_validation",
    "Modern MCP output schema validation failed": "output_schema",
    "Modern MCP structured content missing": "structured_missing",
    "Modern MCP protocol rejected tool call": "protocol_rejected",
    "Workspace MCP header mismatch": "header_mismatch",
    "Workspace MCP protocol version unsupported": "unsupported_protocol_version",
    "MCP provider reported tool failure": "provider_failure",
    "MCP provider returned an unsuccessful tool result": "provider_failure",
    "MCP content requires unsupported host handler": "unsupported_content",
    "Invalid MCP structured content": "wire_validation",
    "Calendar event list not returned": "calendar_events_not_returned",
    "Invalid MCP content": "wire_validation",
    "MCP result exceeds host bound": "result_bound",
    "Operation exceeds output bound": "result_bound",
    "MCP response requires unsupported continuation": "continuation",
    "Workspace approval capability required": "approval_required",
    "MCP arguments do not satisfy the advertised schema": "invalid_arguments",
    "MCP tool schema changed; describe again before invocation": "schema_changed",
    "MCP schema changed before invocation": "schema_changed",
    "MCP tool not advertised": "tool_unavailable",
    "Modern MCP tool call timed out": "provider_timeout",
    "Modern MCP HTTP authorization denied": "http_auth_denied",
    "Modern MCP HTTP endpoint not found": "http_not_found",
    "Modern MCP HTTP rate limited": "http_rate_limited",
    "Modern MCP HTTP client error": "http_client_error",
    "Modern MCP HTTP server error": "http_server_error",
    "Modern MCP HTTP redirect rejected": "http_redirect",
    "Modern MCP transport connection failed": "transport_connect",
    "Modern MCP transport timed out": "transport_timeout",
    "Modern MCP transport protocol failed": "transport_protocol",
    "Modern MCP connection or operation unsuccessful": "connection_failure",
    "Modern MCP tool call unsuccessful": "connection_failure",
}


_WIRE_FAILURE_CATEGORIES = frozenset({
    "http_auth_denied", "http_not_found", "http_rate_limited", "http_client_error",
    "http_server_error", "http_redirect", "transport_connect", "transport_timeout",
    "transport_protocol", "sdk_validation", "sdk_protocol", "child_import",
    "tool_unavailable", "endpoint_rejected", "child_rejected",
})


def public_failure_categories():
    return frozenset(_CHILD_FAILURES.values()) | _WIRE_FAILURE_CATEGORIES | {"provider_timeout","namespace_creation","launcher_permission","launcher_path_or_mount","launcher_version","unclassified_child_exit","approval_required"}


def child_failure(error):
    from .mcp_host import McpHostUnavailable
    from pydantic import ValidationError
    # SDK task groups may wrap the actual HTTP/protocol failure. Only traverse
    # bounded exception objects; never emit exception text, URLs or remote data.
    def classify(exc, depth=0):
        if depth >= 8:
            return "child_rejected"
        if isinstance(exc,ProviderOperationFailure):
            return exc.category
        if isinstance(exc, BaseExceptionGroup):
            categories = {classify(e, depth+1) for e in exc.exceptions[:16]}
            categories.discard("child_rejected")
            return next(iter(categories)) if len(categories)==1 else "child_rejected"
        # Modern MCP uses httpx2; legacy workers use httpx.
        families = {(t.__module__.split(".")[0],t.__name__) for t in type(exc).__mro__}
        def is_http(name):
            return ("httpx",name) in families or ("httpx2",name) in families
        if is_http("HTTPStatusError"):
            status = exc.response.status_code
            if status in (401,403): return "http_auth_denied"
            if status == 404: return "http_not_found"
            if status == 429: return "http_rate_limited"
            if 300 <= status < 400: return "http_redirect"
            if 400 <= status < 500: return "http_client_error"
            if 500 <= status < 600: return "http_server_error"
        if is_http("TimeoutException"): return "transport_timeout"
        if is_http("ConnectError") or is_http("ProxyError"): return "transport_connect"
        if is_http("TransportError"): return "transport_protocol"
        if isinstance(exc, ValidationError): return "sdk_validation"
        if isinstance(exc, ImportError): return "child_import"
        if type(exc).__module__ == "mcp.shared.exceptions" and type(exc).__name__ == "McpError":
            return "sdk_protocol"
        if type(exc) in (McpHostUnavailable, BoundaryDenied, ValueError, RuntimeError):
            fixed = _CHILD_FAILURES.get(str(exc))
            if fixed: return fixed
            if str(exc) == "No approved MCP tools were available": return "tool_unavailable"
            if str(exc) == "MCP endpoint is not explicitly approved": return "endpoint_rejected"
        if type(exc) is TimeoutError: return "provider_timeout"
        cause = exc.__cause__
        return classify(cause, depth+1) if cause is not None else "child_rejected"
    return classify(error)


def launcher_failure(stderr):
    """Fixed categories only: never log child stderr, request data or credentials."""
    data = stderr.lower()
    for category in sorted(set(_CHILD_FAILURES.values()) | _WIRE_FAILURE_CATEGORIES | {"provider_timeout"}):
        if b"DZ_MCP_CHILD_CATEGORY=" + category.encode() + b"\n" in stderr:
            return category
    for needles, category in (
        ((b"creating new namespace", b"new user namespace", b"unshare", b"uid map", b"gid map"), "namespace_creation"),
        ((b"operation not permitted", b"permission denied"), "launcher_permission"),
        ((b"can't find source path", b"no such file or directory", b"failed to mount"), "launcher_path_or_mount"),
        ((b"unrecognized option", b"unknown option"), "launcher_version"),
        ((b"modulenotfounderror", b"importerror"), "child_import"),
        ((b"dz_mcp_child_denied",), "child_rejected"),
    ):
        if any(needle in data for needle in needles):
            return category
    return "unclassified_child_exit"


async def _stderr_category(stream):
    prefix = bytearray()
    while chunk := await stream.read(4096):
        if len(prefix) < 4096:
            prefix.extend(chunk[:4096-len(prefix)])
    return launcher_failure(bytes(prefix))


def _log_remote_failure(operation, category, stage):
    # Use only reviewed Workspace identifiers and locally classified values.
    # Never record arguments, credentials, URLs, or arbitrary provider text.
    from .google_workspace_mcp import SERVICES
    raw = operation.get("grant") or {}
    provider = raw.get("provider_id")
    if provider not in {"google" + service for service in SERVICES}:
        provider = "other"
    # The isolated SDK/test runtime need not install the telemetry exporter.
    trace_id = "none"
    try:
        from opentelemetry.trace import get_current_span
        context = get_current_span().get_span_context()
        if context.is_valid:
            trace_id = f"{context.trace_id:032x}"
    except ImportError:
        pass
    log.warning("MCP signed execution host operation failed op=%s category=%s stage=%s provider=%s trace_id=%s",
                operation["op"], category, stage, provider, trace_id)


async def run_operation(operation):
    """No retry/fallback. Secrets enter the child only through its private stdin."""
    if not enabled():
        raise BoundaryDenied("MCP namespace disabled")
    if operation.get("op") == "check":
        hosts = set()
        modern = False
    elif operation.get("op") == "oauth":
        _oauth_target(operation["method"], operation["url"], operation["policy"])
        hosts = {urlsplit(operation["url"]).hostname}
        modern = False
    else:
        raw = operation["grant"]
        hosts = {_public_host(raw["url"])}
        modern = raw["sdk_mode"] == "sdk_auto"
    output_limit = _output_limit(operation)
    payload = _json(operation)
    if len(payload) > operation_input_limit(operation,MAX_INPUT):
        raise BoundaryDenied("Operation exceeds input bound")
    if remote_runner_enabled():
        # The same fixed namespace implementation runs on the existing private
        # execution host. No direct network or local fallback on failure.
        from .computer import ScopedComputerTransport
        try:
            transport = ScopedComputerTransport.from_backend(
                "namespace:" + os.environ["DRAGONZPYDER_NAMESPACE_HOST_ID"])
            async with _slots:
                receipt = await transport.mcp_operation(operation)
            if receipt.get("ok") is False and receipt.get("error_code") in public_failure_categories():
                raise ProviderOperationFailure(receipt["error_code"])
            if receipt.get("ok") is not True or "value" not in receipt:
                raise BoundaryDenied("Remote namespace operation rejected")
            if len(_json(receipt["value"])) > output_limit:
                raise BoundaryDenied("Remote namespace response exceeds bound")
            return receipt["value"]
        except ProviderOperationFailure as exc:
            _log_remote_failure(operation, exc.category, "provider_receipt")
            raise
        except Exception as exc:
            category = child_failure(exc)
            if category == "child_rejected":
                category = "connection_failure"
            _log_remote_failure(operation, category, "signed_host_transport")
            raise ProviderOperationFailure(category) from None
    async with asyncio.timeout(48):
        async with _slots:
            with tempfile.TemporaryDirectory(prefix="dz-mcp-") as relay_dir:
                relay = _start(_Relay(str(Path(relay_dir) / "relay.sock"), hosts))
                proc = None
                diagnostic = None
                stage = "launch"
                try:
                    proc = await asyncio.create_subprocess_exec(
                        *_namespace_args(relay_dir, modern), stdin=asyncio.subprocess.PIPE,
                        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                        env={}, start_new_session=True,
                    )
                    diagnostic = asyncio.create_task(_stderr_category(proc.stderr))
                    stage = "preflight"
                    if await proc.stdout.readline() != _READY:
                        raise BoundaryDenied("Namespace did not attest readiness")
                    stage = "operation"
                    proc.stdin.write(payload)
                    await proc.stdin.drain()
                    proc.stdin.close()
                    result = await proc.stdout.read(output_limit + 1)
                    # StreamReader.read(n) may return less than n before EOF.
                    while len(result) <= output_limit:
                        chunk = await proc.stdout.read(output_limit + 1 - len(result))
                        if not chunk:
                            break
                        result += chunk
                    if len(result) > output_limit:
                        raise ProviderOperationFailure("result_bound")
                    if await proc.wait() != 0:
                        category=await asyncio.wait_for(asyncio.shield(diagnostic),timeout=1)
                        raise ProviderOperationFailure(category)
                    obj = json.loads(result)
                    if not isinstance(obj, dict) or obj.get("ok") is not True:
                        raise BoundaryDenied("Restricted provider operation failed")
                    return obj["value"]
                except ProviderOperationFailure:
                    raise
                except (BoundaryDenied, OSError, ValueError, KeyError):
                    log.warning("MCP restricted operation failed stage=%s", stage)
                    raise BoundaryDenied("Restricted provider operation failed") from None
                finally:
                    if proc is not None and proc.returncode is None:
                        with contextlib.suppress(ProcessLookupError):
                            os.killpg(proc.pid, signal.SIGKILL)
                        with contextlib.suppress(Exception):
                            await asyncio.shield(proc.wait())
                    if diagnostic is not None:
                        try:
                            category = await asyncio.wait_for(diagnostic, timeout=1)
                            if proc.returncode not in (0, None):
                                log.warning("MCP namespace exit stage=%s category=%s code=%s", stage, category, proc.returncode)
                        except (TimeoutError, asyncio.CancelledError):
                            diagnostic.cancel()
                    relay.shutdown()
                    relay.server_close()


def _public_host(url):
    from .mcp_connections import _safe_https, ConnectionDenied
    try:
        _safe_https(url)
    except (ConnectionDenied, ValueError):
        raise BoundaryDenied("Unreviewed HTTPS endpoint") from None
    return urlsplit(url).hostname


def oauth_policy(provider):
    # Only the server-side reviewed manifest establishes these authorities.
    return {"issuer": provider.issuer, "resource": provider.mcp_url,
            "provider_id": provider.provider_id, "client_id": provider.client_id}


def _oauth_target(method, url, policy):
    from .mcp_connections import _issuer_metadata_urls, _resource_metadata_urls, _same_origin
    issuer, resource = policy["issuer"], policy["resource"]
    from .google_workspace_mcp import is_google_workspace, TOKEN
    if is_google_workspace(policy["provider_id"], issuer, resource):
        # Google uses a cross-origin token endpoint. Admit only the exact
        # documented URL, for pinned Workspace providers; no general exception
        # to same-origin policy and no redirects or arbitrary credential targets.
        if method == "POST" and url == TOKEN:
            _public_host(url)
            return
        raise BoundaryDenied("Unreviewed Google Workspace OAuth operation")
    # Fixed, read-only GitHub App user-token introspection endpoints.
    # No arbitrary URL, query parameters, repo content or redirects.
    if (method == "GET" and policy["provider_id"] == "github"
            and issuer == "https://github.com/login/oauth" and resource == GITHUB_URL
            and re.fullmatch(r"https://api\.github\.com/user/installations(?:/[1-9][0-9]{0,18}/repositories)?\?per_page=5&page=[1-9][0-9]{0,5}",url)):
        _public_host(url.split("?",1)[0])
        return
    _public_host(url)
    _public_host(issuer)
    _public_host(resource)
    if method == "GET" and url in (*_issuer_metadata_urls(issuer), *_resource_metadata_urls(resource)):
        return
    if method == "POST":
        # The connection manager validates the exact token/registration/
        # revocation endpoint against pinned discovery before using it.
        try:
            _same_origin(url, issuer)
        except (PermissionError, ValueError):
            raise BoundaryDenied("OAuth endpoint escaped pinned issuer") from None
        return
    if (method == "DELETE" and policy["provider_id"] == "github"
            and issuer == "https://github.com/login/oauth" and resource == GITHUB_URL
            and re.fullmatch(r"[A-Za-z0-9._-]{1,128}", policy["client_id"])
            and url == f"https://api.github.com/applications/{policy['client_id']}/token"):
        return
    raise BoundaryDenied("Unreviewed OAuth operation")


class ReviewedOAuthTransport(httpx.AsyncBaseTransport):
    def __init__(self, provider):
        self.policy = oauth_policy(provider)

    async def handle_async_request(self, request):
        method, url = request.method, str(request.url)
        _oauth_target(method, url, self.policy)
        body = await request.aread()
        if len(body) > MAX_HTTP:
            raise BoundaryDenied("OAuth request too large")
        headers = [(k,v) for k,v in request.headers.multi_items()
                   if k.lower() in {"accept","content-type","authorization","user-agent","x-github-api-version"}]
        value = await run_operation({"op":"oauth","method":method,"url":url,
                                     "policy":self.policy,"headers":headers,"body":_b64(body)})
        return httpx.Response(value["status"], headers=value["headers"],
                              content=_unb64(value["body"]), request=request)


async def _oauth(operation):
    method, url = operation["method"], operation["url"]
    _oauth_target(method,url,operation["policy"])
    headers = operation["headers"]
    if any(k.lower() not in {"accept","content-type","authorization","user-agent","x-github-api-version"} for k,v in headers):
        raise BoundaryDenied("Unreviewed OAuth header")
    body = _unb64(operation["body"])
    if len(body)>MAX_HTTP:
        raise BoundaryDenied("OAuth request too large")
    async with httpx.AsyncClient(proxy=PROXY, trust_env=False, follow_redirects=False, timeout=10) as client:
        async with client.stream(method,url,headers=headers,content=body) as response:
            data=bytearray()
            async for chunk in response.aiter_bytes():
                data.extend(chunk)
                if len(data)>MAX_HTTP:
                    raise BoundaryDenied("OAuth response too large")
            # Body is already decoded; do not copy encoding/length or cookies.
            return {"status":response.status_code,
                    "headers":[(k,v) for k,v in response.headers.multi_items()
                               if k.lower() in {"content-type","www-authenticate","retry-after"}],
                    "body":_b64(data)}


def _grant_payload(grant, *, metadata_only=False):
    from .mcp_broker import _connection
    if metadata_only:
        _connection(grant, metadata_only=True)
    else:
        _connection(grant)
    host = _public_host(grant.url)
    headers=set(grant.headers)
    delegated=grant.provider_id=="operly" and host=="operly.dragonzpyder.xyz"
    external=grant.provider_id.startswith("ext_")
    if (host not in grant.allowed_hosts
            or headers not in (set(), {"Authorization"}, {"Authorization","X-Operly-Agent-Service"},
                               {"Authorization","X-Delegated-Service-Proof"})
            or ("X-Operly-Agent-Service" in headers and not delegated)
            or ("X-Delegated-Service-Proof" in headers and (not external or
                len(grant.headers["X-Delegated-Service-Proof"])<40))
            or ("Authorization" in headers and not grant.headers["Authorization"].startswith("Bearer "))):
        raise BoundaryDenied("External MCP grant denied")
    return {"provider_id":grant.provider_id,"url":grant.url,
            "headers":dict(grant.headers),"capabilities":sorted(grant.capability_ids),
            "sdk_mode":grant.sdk_mode,"primitive_kind":grant.primitive_kind,
            "primitive_id":grant.primitive_id}


class RestrictedTool:
    response_format = "content"
    def __init__(self, grant, data, *, audience="model"):
        self._grant=grant
        self._audience=audience
        self._remote_name=data["name"]
        self.name=self._remote_name
        self.args_schema=data["schema"]
        self.description=data["description"]

    async def ainvoke(self, arguments):
        from .mcp_broker import schema_digest
        return await run_operation({"op":"invoke","grant":_grant_payload(self._grant),
            "name":self._remote_name,"arguments":arguments,
            "digest":schema_digest(self.args_schema),**({"audience":"app"} if self._audience=="app" else {})})

    async def ainvoke_artifact_bound(self, arguments, artifact_bound=True):
        from .mcp_broker import schema_digest
        if self._audience!="model":
            raise BoundaryDenied("Artifact transport unavailable to app audience")
        return await run_operation({"op":"invoke","grant":_grant_payload(self._grant),
            "name":self._remote_name,"arguments":arguments,"artifact_bound":artifact_bound,
            "digest":schema_digest(self.args_schema)})


async def discover(grant,*,audience="model"):
    data=await run_operation({"op":"discover","grant":_grant_payload(grant),**({"audience":"app"} if audience=="app" else {})})
    return [RestrictedTool(grant,x,audience=audience) for x in data]


def as_langchain_tool(tool):
    """Expose existing signed delegation as a normal async LangChain tool."""
    from langchain_core.tools import StructuredTool, ToolException
    async def execute(**arguments):
        try:
            return await tool.ainvoke(arguments)
        except Exception:
            raise ToolException("Authorized MCP operation failed; no confirmed result") from None
    return StructuredTool.from_function(coroutine=execute,name=tool.name,
        args_schema=tool.args_schema,infer_schema=False,description=tool.description or tool.name,
        handle_tool_error=True)


async def advertised_catalog(grant):
    return await run_operation({"op":"catalog","grant":_grant_payload(grant, metadata_only=True)})


async def probe(grant):
    return await run_operation({"op":"probe","grant":_grant_payload(grant)})


async def primitive(grant):
    return await run_operation({"op":"primitive","grant":_grant_payload(grant)})


async def app_catalog(grant):
    return await run_operation({"op":"app_catalog","grant":_grant_payload(grant,metadata_only=True)})


async def app_read(grant, *, name, arguments):
    return await run_operation({"op":"app_read","grant":_grant_payload(grant),"name":name,"arguments":arguments})


async def app_resource(grant, *, tool_name):
    return await run_operation({"op":"app_resource","grant":_grant_payload(grant),
                                "tool_name":tool_name})


async def interactive(grant, payload, answers, *, artifact_bound=False):
    return await run_operation({"op":"interactive","grant":_grant_payload(grant),
                                "payload":payload,"answers":answers,
                                **({"name":payload["policy"]["tool"],"artifact_bound":artifact_bound} if artifact_bound else {})})


async def _mcp(operation):
    from .mcp_broker import (McpGrant, discover_granted_mcp_tools, input_schema,
                             invoke_granted_mcp_tool, tool_alias)
    from .mcp_host import probe_grant, read_granted_primitive, advertised_tool_catalog, read_reviewed_app_resource, app_resource_catalog, invoke_app_read
    raw=operation["grant"]
    grant=McpGrant(raw["provider_id"], raw["url"], frozenset({_public_host(raw["url"])}),
                   raw["headers"], frozenset(raw["capabilities"]), raw["sdk_mode"],
                   raw["primitive_kind"], raw["primitive_id"])
    _grant_payload(grant, metadata_only=operation["op"] in ("catalog","app_catalog"))
    audience=operation.get("audience","model")
    if audience not in ("model","app") or (audience=="app" and (grant.sdk_mode!="sdk_auto" or operation["op"] not in ("discover","invoke"))):
        raise BoundaryDenied("Invalid restricted tool audience")
    # No inherited proxy or gate flags. The official legacy adapter uses
    # HTTPX proxy environment; no direct-connect fallback is reachable.
    os.environ.update(HTTPS_PROXY=PROXY, HTTP_PROXY=PROXY, NO_PROXY="")
    if grant.sdk_mode == "sdk_auto":
        os.environ.update(DRAGONZPYDER_MCP_SDK_AUTO_ENABLED="1",
                          DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED="1",
                          DRAGONZPYDER_MCP_ISOLATED_CHILD="1")
    if operation["op"]=="catalog":
        return await advertised_tool_catalog(grant)
    if operation["op"]=="probe":
        return await probe_grant(grant)
    if operation["op"]=="primitive":
        return await read_granted_primitive(grant)
    if operation["op"]=="app_resource":
        return await read_reviewed_app_resource(grant,tool_name=operation["tool_name"])
    if operation["op"]=="app_catalog":
        return await app_resource_catalog(grant)
    if operation["op"]=="app_read":
        return await invoke_app_read(grant,name=operation["name"],arguments=operation["arguments"])
    if operation["op"]=="invoke" and grant.sdk_mode=="sdk_auto":
        from .mcp_host import modern_invoke
        outcome=await modern_invoke(grant,name=operation["name"],arguments=operation["arguments"],
                                    expected_schema_sha256=operation["digest"],**({"audience":"app"} if audience=="app" else {}),
                                    **({"artifact_bound":operation["artifact_bound"]} if "artifact_bound" in operation else {}))
        return outcome.result
    tools=await discover_granted_mcp_tools([grant],max_tools=len(grant.capability_ids),**({"audience":"app"} if audience=="app" else {}))
    if operation["op"]=="discover":
        rows=[]
        for name in sorted(grant.capability_ids):
            selected=[t for t in tools if t.name==tool_alias(grant.provider_id,name)]
            if len(selected)!=1:
                raise BoundaryDenied("Exact reviewed tool unavailable")
            schema=input_schema(selected[0])
            if len(_json(schema))>32000:
                raise BoundaryDenied("Schema exceeds bound")
            rows.append({"name":name,"schema":schema,"description":str(selected[0].description)[:4000]})
        return rows
    if operation["op"]=="interactive":
        from .mcp_interactive import invoke_round
        if len(tools)!=1:
            raise BoundaryDenied("Exact interactive tool unavailable")
        os.environ["DRAGONZPYDER_MCP_INTERACTIVE_ACTIONS_ENABLED"]="1"
        return await invoke_round(grant, tools[0], operation["payload"], operation["answers"],
                                  **({"artifact_bound":operation["artifact_bound"]} if "artifact_bound" in operation else {}))
    if operation["op"]=="invoke":
        outcome=await invoke_granted_mcp_tool(tools=tools,provider_id=grant.provider_id,
            capability_id=operation["name"],approved_ids=grant.capability_ids,
            arguments=operation["arguments"],expected_schema_sha256=operation["digest"],
            timeout_seconds=30)
        return outcome.result
    raise BoundaryDenied("Unknown operation")


async def _child(host_ns):
    if os.getuid()==0 or os.readlink("/proc/self/ns/net")==host_ns:
        raise BoundaryDenied("Namespace separation unavailable")
    with open("/proc/self/status") as f:
        if int(next(x.split()[1] for x in f if x.startswith("CapEff:")),16):
            raise BoundaryDenied("Namespace process has capabilities")
    if {name for _,name in socket.if_nameindex()}!={"lo"}:
        raise BoundaryDenied("Unexpected network interface")
    server=_start(_Bridge())
    try:
        # Credentials enter stdin only after namespace and relay readiness.
        sys.stdout.buffer.write(_READY)
        sys.stdout.buffer.flush()
        raw=sys.stdin.buffer.read(MAX_ARTIFACT_WIRE_BYTES+1)
        if len(raw)>MAX_ARTIFACT_WIRE_BYTES:
            raise BoundaryDenied("Operation exceeds bound")
        op=json.loads(raw)
        if len(raw)>operation_input_limit(op,MAX_INPUT):
            raise BoundaryDenied("Operation exceeds bound")
        value={"ready":True} if op.get("op")=="check" else await (_oauth(op) if op.get("op")=="oauth" else _mcp(op))
        data=_json({"ok":True,"value":value})
        if len(data)>_output_limit(op):
            raise BoundaryDenied("Operation exceeds output bound")
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
    finally:
        server.shutdown()
        server.server_close()


async def _runner_entry():
    """Fixed private executor entrypoint; never run inside a user Computer session."""
    if (os.getuid() != 10002 or os.getgid() != 10002
            or os.geteuid() != 10002 or os.getegid() != 10002
            or any(gid != 10002 for gid in os.getgroups()) or remote_runner_enabled()):
        raise BoundaryDenied("Invalid execution host identity")
    raw = sys.stdin.buffer.read(MAX_ARTIFACT_WIRE_BYTES + 1)
    if len(raw) > MAX_ARTIFACT_WIRE_BYTES:
        raise BoundaryDenied("Operation exceeds input bound")
    operation = json.loads(raw)
    if len(raw)>operation_input_limit(operation,MAX_INPUT):
        raise BoundaryDenied("Operation exceeds input bound")
    if not isinstance(operation, dict) or operation.get("op") not in {
        "check", "oauth", "discover", "invoke", "probe", "primitive", "interactive", "catalog", "app_resource", "app_catalog", "app_read"
    }:
        raise BoundaryDenied("Invalid execution host operation")
    try:
        value = await run_operation(operation)
        result = _json({"ok": True, "value": value})
    except Exception as exc:
        result = _json({"ok":False,"error_code":child_failure(exc)})
    if len(result) > _output_limit(operation):
        raise BoundaryDenied("Operation exceeds output bound")
    sys.stdout.buffer.write(result)
    sys.stdout.buffer.flush()


if __name__=="__main__":
    if sys.argv[1:] == ["--runner"]:
        try:
            asyncio.run(_runner_entry())
        except BaseException:
            raise SystemExit(1) from None
        raise SystemExit(0)
    if len(sys.argv)!=3 or sys.argv[1]!="--child":
        raise SystemExit(2)
    try:
        asyncio.run(_child(sys.argv[2]))
    except BaseException as error:
        # Fixed categories only; never provider data, tokens or exception details.
        sys.stderr.write("DZ_MCP_CHILD_CATEGORY=" + child_failure(error) + "\n")
        sys.stderr.write("DZ_MCP_CHILD_DENIED\n")
        raise SystemExit(1) from None
