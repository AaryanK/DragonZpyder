"""GitHub read-pilot external network boundary, disabled by default.

The API retains credentials and authorization. A fixed, bounded operation runs
in an unprivileged Bubblewrap network namespace. The only outbound path is a
per-operation Unix socket relay with exact TLS authority and DNS/IP pinning.
No application DB, environment secrets, arbitrary shell, or other mounts are
made available to the child. This is not a general-purpose network sandbox.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import http.server
import ipaddress
import json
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

GITHUB_URL = "https://api.githubcopilot.com/mcp"
HOSTS = frozenset({"github.com", "api.githubcopilot.com", "api.github.com"})
READS = frozenset({"get_file_contents", "issue_read"})
MAX_INPUT = 128_000
MAX_OUTPUT = 256_000
MAX_HTTP = 65_536
PROXY = "http://127.0.0.1:18443"
APP = Path(__file__).resolve().parents[1]
_slots = asyncio.Semaphore(2)


class BoundaryDenied(RuntimeError):
    pass


def enabled():
    return os.getenv("DRAGONZPYDER_MCP_GITHUB_NAMESPACE_ENABLED") == "1"


def _json(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()


def _b64(data):
    return base64.b64encode(data).decode("ascii")


def _unb64(data):
    return base64.b64decode(data, validate=True)


def _answers(host):
    if host not in HOSTS:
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
        if not sep or port != "443" or host not in HOSTS:
            self.send_error(403)
            return
        upstream = None
        try:
            for family, kind, proto, _, addr in _answers(host):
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
    def __init__(self, path):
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


def _namespace_args(relay_dir):
    uid, gid = os.getuid(), os.getgid()
    if uid == 0 or not Path("/usr/bin/bwrap").is_file():
        raise BoundaryDenied("Unprivileged namespace launcher unavailable")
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
        "--tmpfs", "/tmp", "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin",
        "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
        "--setenv", "PYTHONPATH", "/code", "--remount-ro", "/", "--chdir", "/code",
        "/usr/local/bin/python3", "-m", "agent_platform.mcp_github_boundary",
        "--child", os.readlink("/proc/self/ns/net"),
    ]


async def run_operation(operation):
    """No retry/fallback. Secrets enter the child only through its private stdin."""
    if not enabled():
        raise BoundaryDenied("GitHub namespace disabled")
    payload = _json(operation)
    if len(payload) > MAX_INPUT:
        raise BoundaryDenied("Operation exceeds input bound")
    async with asyncio.timeout(48):
        async with _slots:
            with tempfile.TemporaryDirectory(prefix="dz-mcp-") as relay_dir:
                relay = _start(_Relay(str(Path(relay_dir) / "relay.sock")))
                proc = None
                try:
                    proc = await asyncio.create_subprocess_exec(
                        *_namespace_args(relay_dir), stdin=asyncio.subprocess.PIPE,
                        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                        env={}, start_new_session=True,
                    )
                    proc.stdin.write(payload)
                    await proc.stdin.drain()
                    proc.stdin.close()
                    result = await proc.stdout.read(MAX_OUTPUT + 1)
                    # StreamReader.read(n) may return less than n before EOF.
                    while len(result) <= MAX_OUTPUT:
                        chunk = await proc.stdout.read(MAX_OUTPUT + 1 - len(result))
                        if not chunk:
                            break
                        result += chunk
                    if len(result) > MAX_OUTPUT or await proc.wait() != 0:
                        raise BoundaryDenied("Restricted provider operation failed")
                    obj = json.loads(result)
                    if not isinstance(obj, dict) or obj.get("ok") is not True:
                        raise BoundaryDenied("Restricted provider operation failed")
                    return obj["value"]
                except (OSError, ValueError, KeyError) as exc:
                    raise BoundaryDenied("Restricted provider operation failed") from None
                finally:
                    if proc is not None and proc.returncode is None:
                        with contextlib.suppress(ProcessLookupError):
                            os.killpg(proc.pid, signal.SIGKILL)
                        with contextlib.suppress(Exception):
                            await asyncio.shield(proc.wait())
                    relay.shutdown()
                    relay.server_close()


def _oauth_target(method, url):
    p = urlsplit(url)
    if (p.scheme != "https" or p.hostname not in HOSTS or p.port not in (None,443)
            or p.username or p.password or p.query or p.fragment):
        raise BoundaryDenied("Unreviewed OAuth endpoint")
    allowed_get = {
        ("api.githubcopilot.com", "/.well-known/oauth-protected-resource/mcp"),
        ("api.githubcopilot.com", "/.well-known/oauth-protected-resource"),
        ("github.com", "/.well-known/oauth-authorization-server/login/oauth"),
        ("github.com", "/.well-known/openid-configuration/login/oauth"),
        ("github.com", "/login/oauth/.well-known/openid-configuration"),
    }
    allowed_post = {("github.com", "/login/oauth/access_token")}
    if (method == "DELETE" and p.hostname == "api.github.com"
            and re.fullmatch(r"/applications/[A-Za-z0-9._-]{1,128}/token", p.path)):
        return
    if (p.hostname, p.path) not in (allowed_get if method == "GET" else allowed_post if method == "POST" else set()):
        raise BoundaryDenied("Unreviewed OAuth operation")


class GitHubOAuthTransport(httpx.AsyncBaseTransport):
    async def handle_async_request(self, request):
        method, url = request.method, str(request.url)
        _oauth_target(method, url)
        body = await request.aread()
        if len(body) > MAX_HTTP:
            raise BoundaryDenied("OAuth request too large")
        headers = [(k,v) for k,v in request.headers.multi_items()
                   if k.lower() in {"accept","content-type","authorization","user-agent","x-github-api-version"}]
        value = await run_operation({"op":"oauth","method":method,"url":url,
                                     "headers":headers,"body":_b64(body)})
        return httpx.Response(value["status"], headers=value["headers"],
                              content=_unb64(value["body"]), request=request)


async def _oauth(operation):
    method, url = operation["method"], operation["url"]
    _oauth_target(method,url)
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


def _grant_payload(grant):
    if (grant.url != GITHUB_URL or grant.allowed_hosts != frozenset({"api.githubcopilot.com"})
            or grant.sdk_mode != "legacy_adapter" or grant.primitive_kind is not None
            or not grant.capability_ids or not grant.capability_ids <= READS
            or set(grant.headers) != {"Authorization"}
            or not grant.headers["Authorization"].startswith("Bearer ")):
        raise BoundaryDenied("GitHub read authority denied")
    return {"provider_id":grant.provider_id,"headers":dict(grant.headers),
            "capabilities":sorted(grant.capability_ids)}


class RestrictedTool:
    response_format = "content"
    def __init__(self, grant, data):
        self._grant=grant
        self._remote_name=data["name"]
        self.name=self._remote_name
        self.args_schema=data["schema"]
        self.description=data["description"]

    async def ainvoke(self, arguments):
        from .mcp_broker import schema_digest
        return await run_operation({"op":"invoke","grant":_grant_payload(self._grant),
            "name":self._remote_name,"arguments":arguments,
            "digest":schema_digest(self.args_schema)})


async def discover(grant):
    data=await run_operation({"op":"discover","grant":_grant_payload(grant)})
    return [RestrictedTool(grant,x) for x in data]


async def probe(grant):
    return await run_operation({"op":"probe","grant":_grant_payload(grant)})


async def _mcp(operation):
    from .mcp_broker import (McpGrant, discover_granted_mcp_tools, input_schema,
                             invoke_granted_mcp_tool, tool_alias)
    from .mcp_host import probe_grant
    raw=operation["grant"]
    grant=McpGrant(raw["provider_id"], GITHUB_URL, frozenset({"api.githubcopilot.com"}),
                   raw["headers"], frozenset(raw["capabilities"]))
    _grant_payload(grant)
    # No inherited proxy or gate flags. The official legacy adapter uses
    # HTTPX proxy environment; no direct-connect fallback is reachable.
    os.environ.update(HTTPS_PROXY=PROXY, HTTP_PROXY=PROXY, NO_PROXY="")
    if operation["op"]=="probe":
        return await probe_grant(grant)
    tools=await discover_granted_mcp_tools([grant],max_tools=len(grant.capability_ids))
    if operation["op"]=="discover":
        rows=[]
        for name in sorted(grant.capability_ids):
            selected=[t for t in tools if t.name==tool_alias(grant.provider_id,name)]
            if len(selected)!=1:
                raise BoundaryDenied("Exact GitHub tool unavailable")
            schema=input_schema(selected[0])
            if len(_json(schema))>32000:
                raise BoundaryDenied("Schema exceeds bound")
            rows.append({"name":name,"schema":schema,"description":str(selected[0].description)[:4000]})
        return rows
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
    raw=sys.stdin.buffer.read(MAX_INPUT+1)
    if len(raw)>MAX_INPUT:
        raise BoundaryDenied("Operation exceeds bound")
    op=json.loads(raw)
    server=_start(_Bridge())
    try:
        value=await (_oauth(op) if op.get("op")=="oauth" else _mcp(op))
        data=_json({"ok":True,"value":value})
        if len(data)>MAX_OUTPUT:
            raise BoundaryDenied("Operation exceeds output bound")
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
    finally:
        server.shutdown()
        server.server_close()


if __name__=="__main__":
    if len(sys.argv)!=3 or sys.argv[1]!="--child":
        raise SystemExit(2)
    try:
        asyncio.run(_child(sys.argv[2]))
    except BaseException:
        # Do not emit provider data, token or exception details.
        raise SystemExit(1) from None
