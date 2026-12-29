"""Signed transport adapter for the existing Operly Railway Sandbox Runner.

Not exposed as an agent tool. Tool invocation needs a trusted capability
delegate, current principal authorization, budget and approval enforcement.
"""
from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from service_trace_hooks import traced_operation

_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{3,160}$")
_SAFE_TOOL = re.compile(r"^[A-Za-z0-9_.-]{2,100}$")
# A credential-free liveness probe may have to wake a sleeping service and
# wait for startup qualification. This is not a signed execution retry.
COMPUTER_READINESS_MAX_SECONDS = 75


def canonical(method: str, path: str, timestamp: str, nonce: str, body: bytes) -> bytes:
    return (f"{method.upper()}\n{path}\n{timestamp}\n{nonce}\n").encode() + body


class AllocationCleanupConfirmed(RuntimeError):
    """A nonce-bound signed runner response attested destruction after bootstrap failure."""


class AllocationCleanupUnconfirmed(RuntimeError):
    """Signed bootstrap failure includes a VM ID that still needs reconciliation."""
    def __init__(self, sandbox_id, exit_code=None):
        super().__init__("Sandbox bootstrap cleanup unconfirmed")
        self.sandbox_id=sandbox_id
        self.exit_code=exit_code


class ComputerTransport:
    def __init__(self, *, base_url: str, token: str, signing_key: str):
        url = urlsplit(base_url)
        if url.scheme not in {"http", "https"} or not url.hostname or url.username:
            raise ValueError("Invalid runner origin")
        if url.scheme == "http" and not url.hostname.endswith(".railway.internal"):
            raise ValueError("Unencrypted public runner connections are forbidden")
        if url.path not in {"", "/"} or url.query or url.fragment:
            raise ValueError("Runner origin must not contain a path or query")
        if min(len(token), len(signing_key)) < 32 or token == signing_key:
            raise ValueError("Two separate strong runner credentials are required")
        self.origin = base_url.rstrip("/")
        self.token = token
        self.signing_key = signing_key.encode()

    @classmethod
    def from_environment(cls):
        return cls(
            base_url=os.environ["DRAGONZPYDER_COMPUTER_RUNNER_URL"],
            token=os.environ["DRAGONZPYDER_COMPUTER_RUNNER_TOKEN"],
            signing_key=os.environ["DRAGONZPYDER_COMPUTER_RUNNER_SIGNING_KEY"],
        )

    def _signature(self, value: bytes) -> str:
        return hmac.new(self.signing_key, value, hashlib.sha256).hexdigest()

    async def _call(self, method: str, path: str, payload: dict | None = None,
                    *, timeout: int = 30) -> dict:
        raw = (json.dumps(payload, separators=(",", ":")).encode()
               if payload is not None else b"")
        timestamp = str(int(time.time() * 1000))
        nonce = secrets.token_hex(16)
        headers = {
            "Authorization": "Bearer " + self.token,
            "X-Operly-Timestamp": timestamp,
            "X-Operly-Nonce": nonce,
            "X-Operly-Signature": self._signature(
                canonical(method, path, timestamp, nonce, raw)
            ),
            "Content-Type": "application/json",
        }
        from observability import operation_span,outbound_trace_headers
        with operation_span("computer.runner.call") as span:
            parent=outbound_trace_headers().get("traceparent")
            if parent:
                headers["traceparent"]=parent
                headers["X-DZ-Trace-Signature"]=self._signature(("dz-trace-v1\n"+nonce+"\n"+parent).encode())
            async with httpx.AsyncClient(
                timeout=timeout, follow_redirects=False, trust_env=False
            ) as http:
                response = await http.request(
                    method, self.origin + path, headers=headers, content=raw
                )
            span.set_attribute("http.response.status_code",response.status_code)
        signed_body = (f"{nonce}\n{response.status_code}\n".encode() + response.content
                       if path.startswith("/v2/computer/") else response.content)
        expected = self._signature(signed_body)
        actual = response.headers.get("X-Operly-Signature", "")
        if not hmac.compare_digest(expected, actual):
            raise RuntimeError("Runner response failed signature verification")
        # The optional receipt is independent of execution truth; invalid or
        # missing telemetry never changes signed response handling.
        try:
            from service_telemetry import event,enqueue
            receipt=response.headers.get("X-DZ-Runner-Trace","")
            proof=response.headers.get("X-DZ-Runner-Trace-Proof","")
            if parent and len(receipt)<=256 and hmac.compare_digest(proof,self._signature(
                    ("dz-runner-trace-v1\n"+nonce+"\n"+str(response.status_code)+"\n"+receipt).encode())):
                tid,pid,sid,kind,elapsed,sha,deploy=receipt.split(".")
                if parent[3:35]==tid and parent[36:52]==pid and kind in {"allocation","cleanup","cancel","status","operation","reconciliation","mcp"}:
                    item=event("computer",tid,sid,pid,"computer."+kind,"returned",
                               duration_ms=int(elapsed),status=response.status_code)
                    item.update(deployed_sha=sha or None,deployment_id=deploy or None)
                    enqueue(item)
                    encoded=response.headers.get("X-DZ-Runner-Resources","")
                    rproof=response.headers.get("X-DZ-Runner-Resources-Proof","")
                    if 0<len(encoded)<=4096 and hmac.compare_digest(rproof,self._signature(
                        ("dz-runner-resources-v1\n"+nonce+"\n"+str(response.status_code)+"\n"+receipt+"\n"+encoded).encode())):
                        from service_telemetry import enqueue_computer_health
                        enqueue_computer_health(json.loads(base64.urlsafe_b64decode(encoded+"="*(-len(encoded)%4))))
        except (ValueError,TypeError,AttributeError,KeyError,OverflowError):
            pass
        if method == "POST" and path == "/v2/computer/sessions" and response.status_code == 503:
            try:
                failure = response.json()
            except ValueError:
                failure = None
            if isinstance(failure, dict) and failure.get("allocation_cleanup_confirmed") is True:
                error=AllocationCleanupConfirmed("Sandbox bootstrap failed; cleanup confirmed")
                error.exit_code=failure.get("bootstrap_exit_code")
                raise error
            if isinstance(failure,dict) and isinstance(failure.get("allocation_id"),str) and _SAFE_ID.fullmatch(failure["allocation_id"]):
                raise AllocationCleanupUnconfirmed(failure["allocation_id"],failure.get("bootstrap_exit_code"))
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict):
            raise RuntimeError("Invalid runner response")
        return result

    async def create(
        self, *, client_session_id: str, workspace_id: str,
        principal_id: str, profile: str = "general", network_policy: str = "off",
    ) -> dict:
        # The existing runner is WORKSPACE-scoped. Personal sandboxes need a
        # separate signed authority contract rather than fake workspace IDs.
        if not all(_SAFE_ID.fullmatch(v) for v in (
            client_session_id, workspace_id, principal_id,
        )):
            raise ValueError("Signed workspace session identity is required")
        if profile not in {"general", "coding", "data", "browser"}:
            raise ValueError("Invalid sandbox profile")
        if network_policy not in {"off", "web"}:
            raise ValueError("Invalid sandbox network policy")
        return await self._call(
            "POST", "/v1/computer/sessions",
            {"clientSessionId": client_session_id, "workspaceId": workspace_id,
             "principalId": principal_id, "profile": profile,
             "networkPolicy": network_policy},
        )

    async def status(self, sandbox_id: str) -> dict:
        if not _SAFE_ID.fullmatch(sandbox_id):
            raise ValueError("Invalid sandbox ID")
        return await self._call("GET", f"/v1/computer/sessions/{sandbox_id}")

    async def execute_authorized(
        self, *, sandbox_id: str, tool_id: str, args: dict,
    ) -> dict:
        # This transport method must be called only by the trusted capability
        # gateway after a current permission and approval check.
        if not _SAFE_ID.fullmatch(sandbox_id) or not _SAFE_TOOL.fullmatch(tool_id):
            raise ValueError("Invalid computer operation")
        if not isinstance(args, dict):
            raise ValueError("Tool args must be an object")
        return await self._call(
            "POST", f"/v1/computer/sessions/{sandbox_id}/tools/{tool_id}", {"arguments": args}
        )

    async def destroy_authorized(self, sandbox_id: str) -> dict:
        if not _SAFE_ID.fullmatch(sandbox_id):
            raise ValueError("Invalid sandbox ID")
        return await self._call("DELETE", f"/v1/computer/sessions/{sandbox_id}")


SCOPED_TOOLS = frozenset({
    "terminal.exec", "python.exec", "files.list", "files.read", "files.write",
    "files.mkdir", "files.search", "git.status", "git.diff", "artifact.import",
    "artifact.export", "environment.info",
})


@dataclass(frozen=True)
class ComputerScope:
    """Construct only from trusted authenticated request/run state."""
    kind: str
    principal_id: str
    client_session_id: str
    workspace_id: str | None = None

    def __post_init__(self):
        def valid(value):
            return isinstance(value, str) and len(value) >= 4 and _SAFE_ID.fullmatch(value)
        if (self.kind not in {"personal", "workspace"}
                or not valid(self.principal_id) or not valid(self.client_session_id)
                or (self.kind == "personal" and self.workspace_id is not None)
                or (self.kind == "workspace" and not valid(self.workspace_id))):
            raise ValueError("Invalid scoped computer identity")

    def wire(self):
        return {"scopeKind": self.kind, "principalId": self.principal_id,
                "clientSessionId": self.client_session_id, "workspaceId": self.workspace_id}


def configured_computer_backend() -> str:
    """Operator-selected runtime; legacy VM routing remains cleanup-only after cutover."""
    choice = os.getenv("DRAGONZPYDER_COMPUTER_BACKEND", "railway_vm")
    if choice == "railway_vm":
        return choice
    host = os.getenv("DRAGONZPYDER_NAMESPACE_HOST_ID", "")
    if choice != "namespace" or not re.fullmatch(r"[0-9a-f]{32}", host):
        raise ValueError("Invalid computer backend configuration")
    return "namespace:" + host


def namespace_allocation_id(scope: ComputerScope, backend: str) -> str:
    """Stable name before dispatch; identical canonical field order to parseScope."""
    if not isinstance(scope, ComputerScope) or not re.fullmatch(r"namespace:[0-9a-f]{32}", backend):
        raise ValueError("Invalid namespace allocation scope")
    canonical_scope = {"scopeKind": scope.kind, "principalId": scope.principal_id,
                       "workspaceId": scope.workspace_id, "clientSessionId": scope.client_session_id}
    digest = hashlib.sha256(json.dumps(canonical_scope, separators=(",", ":")).encode()).hexdigest()
    return "ns-" + backend.split(":", 1)[1] + "-" + digest


class ScopedComputerTransport(ComputerTransport):
    """DragonZpyder v2 runner protocol, with nonce-bound signed responses.

    This is a control-plane transport, NOT a model tool or authorization
    service. Every operation requires the same trusted scope, including cleanup.
    """

    def __init__(self, *, base_url: str, token: str, signing_key: str, backend: str = "railway_vm"):
        if backend != "railway_vm" and (not re.fullmatch(r"namespace:[0-9a-f]{32}", backend)
                or not (urlsplit(base_url).hostname or "").endswith(".railway.internal")):
            raise ValueError("Namespace runner requires a pinned private Railway service")
        super().__init__(base_url=base_url, token=token, signing_key=signing_key)
        self.backend = backend
        self.personal_files = (backend.startswith("namespace:") and os.getenv("DRAGONZPYDER_COMPUTER_PERSISTENT_FILES_ENABLED") == "1")
        self.isolated_workspace = False

    @classmethod
    def from_environment(cls):
        return cls.from_backend(configured_computer_backend())

    @classmethod
    def from_backend(cls, backend: str):
        if backend == "railway_vm":
            prefix = "DRAGONZPYDER_COMPUTER_RUNNER_"
        elif (re.fullmatch(r"namespace:[0-9a-f]{32}", backend)
                and backend == "namespace:" + os.getenv("DRAGONZPYDER_NAMESPACE_HOST_ID", "")):
            prefix = "DRAGONZPYDER_NAMESPACE_RUNNER_"
        else:
            raise ValueError("Original namespace service unavailable")
        return cls(base_url=os.environ[prefix+"URL"], token=os.environ[prefix+"TOKEN"],
                   signing_key=os.environ[prefix+"SIGNING_KEY"], backend=backend)

    def for_backend(self, backend: str):
        # Legacy and new allocations are reconciled with their ORIGINAL
        # provider/host, even during rollout or rollback.
        return self if backend == self.backend else self.from_backend(backend)

    @traced_operation("computer.readiness")
    async def wait_until_ready(self, *, timeout: float) -> None:
        """Wake the pinned namespace runner with read-only probes before dispatch.

        Health is a liveness hint, never an authorization or execution receipt.
        Do not retry a signed allocation or command after an ambiguous response.
        """
        if not self.backend.startswith("namespace:"):
            return
        end = time.monotonic() + min(timeout, COMPUTER_READINESS_MAX_SECONDS)
        async with httpx.AsyncClient(follow_redirects=False, trust_env=False) as http:
            while (remaining := end - time.monotonic()) > 0:
                try:
                    response = await asyncio.wait_for(
                        http.get(self.origin + "/health", timeout=min(3, remaining)),
                        timeout=min(3, remaining),
                    )
                except (httpx.ConnectError, httpx.TimeoutException, httpx.RemoteProtocolError, TimeoutError):
                    # Only the credential-free health GET is retried.
                    pass
                else:
                    if response.status_code == 200:
                        data = response.json()
                        if (not isinstance(data, dict)
                                or data.get("service") != "dragonzpyder-sandbox-runner"
                                or data.get("protocol") != "scoped-v2"
                                or data.get("namespace_host_id") != self.backend.split(":", 1)[1]
                                or data.get("computer_runtime") is not True):
                            raise RuntimeError("Unexpected Computer health identity")
                        template = data.get("computer_template")
                        if data.get("ok") is True and isinstance(template, dict) and template.get("ready") is True:
                            return
                    elif response.status_code not in (502, 503, 504):
                        response.raise_for_status()
                        raise RuntimeError("Unexpected Computer health status")
                await asyncio.sleep(max(0, min(1, end - time.monotonic())))
        raise TimeoutError("Computer runner readiness not confirmed before dispatch")

    @traced_operation("computer.mcp")
    async def mcp_operation(self, operation: dict) -> dict:
        """Internal fixed MCP dispatch, never an agent Computer tool.

        The API has already checked current provider authority. Reuse the same
        private signed transport and nonce-bound response verification; no
        Computer scope, workspace lease, or user shell is involved.
        """
        from .mcp_artifact_binding import operation_input_limit
        if (not self.backend.startswith("namespace:")
                or type(operation) is not dict
                or operation.get("op") not in {"check", "oauth", "discover", "invoke",
                                               "probe", "primitive", "interactive", "catalog", "app_resource", "app_catalog", "app_read"}
                or len(json.dumps(operation, separators=(",", ":")).encode()) > operation_input_limit(operation)):
            raise ValueError("Invalid restricted MCP dispatch")
        path="/v2/computer/mcp-artifact-operation" if "artifact_bound" in operation else "/v2/computer/mcp-operation"
        return await self._call("POST", path, operation, timeout=55)

    async def create(self, *, scope: ComputerScope, profile: str = "general",
                     ttl_seconds: int = 900, long_commands: bool = False) -> dict:
        if (type(long_commands) is not bool or (long_commands and (self.durable_command_deadline_limit != 480 or not isinstance(scope, ComputerScope) or scope.kind != "personal" or ttl_seconds < 635))):
            raise ValueError("Long command allocation not approved")
        if (not isinstance(scope, ComputerScope)
                or profile not in {"general", "coding", "data"}
                or type(ttl_seconds) is not int or not 60 <= ttl_seconds <= 1800):
            raise ValueError("Invalid scoped computer allocation")
        result = await self._call("POST", "/v2/computer/sessions",
            {"scope": scope.wire(), "profile": profile, "networkPolicy": "off",
             "ttlSeconds": ttl_seconds, **({"personalFiles": False} if self.isolated_workspace and self.backend.startswith("namespace:") else {"personalFiles": True} if self.personal_files else {}),
             **({"longCommands": True} if long_commands else {})}, timeout=120)
        if (self.backend != "railway_vm" and (result.get("id") != namespace_allocation_id(scope, self.backend)
                or result.get("provider") != "railway-service" or result.get("isolation") != "railway_linux_namespace_v1")):
            raise RuntimeError("Namespace provider receipt mismatch")
        if long_commands and result.get("long_commands") is not True:
            raise RuntimeError("Long command allocation unconfirmed")
        if (self.personal_files and result.get("personal_files") is not True
                or not self.personal_files and result.get("personal_files") is True):
            raise RuntimeError("Personal filesystem mode unconfirmed")
        if (not isinstance(result.get("id"), str) or not _SAFE_ID.fullmatch(result["id"])
                or result.get("state") != "active" or result.get("private_network") is not False
                or result.get("network_policy") != "off"):
            raise RuntimeError("Scoped computer allocation not confirmed")
        return result

    @staticmethod
    def _session(sandbox_id, scope):
        if (not isinstance(sandbox_id, str) or not _SAFE_ID.fullmatch(sandbox_id)
                or not isinstance(scope, ComputerScope)):
            raise ValueError("Invalid scoped computer session")

    async def find_allocation(self, *, scope: ComputerScope) -> dict:
        if not isinstance(scope,ComputerScope):
            raise ValueError("Trusted scope required")
        result=await self._call("POST","/v2/computer/reconcile",{"scope":scope.wire()},timeout=30)
        matches=result.get("matches")
        if not isinstance(matches,list) or len(matches)>100:
            raise RuntimeError("Invalid allocation inventory receipt")
        if any(not isinstance(row,dict) or not isinstance(row.get("id"),str) or not _SAFE_ID.fullmatch(row["id"]) for row in matches):
            raise RuntimeError("Invalid allocation identity")
        return result

    async def confirm_absence(self, sandbox_id: str, *, scope: ComputerScope) -> bool:
        """Signed, exact-ID provider readback; never a live VM permission grant."""
        self._session(sandbox_id, scope)
        receipt = await self._call("POST", "/v2/computer/reconcile-absence",
            {"scope": scope.wire(), "sandboxId": sandbox_id}, timeout=30)
        return receipt.get("id") == sandbox_id and receipt.get("absent") is True

    async def status(self, sandbox_id: str, *, scope: ComputerScope) -> dict:
        self._session(sandbox_id, scope)
        return await self._call("POST", f"/v2/computer/sessions/{sandbox_id}/status",
                                {"scope": scope.wire()})

    @property
    def command_deadline_limit(self):
        return 120 if (self.backend.startswith('namespace:') and os.getenv('DRAGONZPYDER_COMPUTER_EXTENDED_COMMANDS_ENABLED') == '1') else 60

    @property
    def durable_command_deadline_limit(self):
        return 480 if (self.backend.startswith('namespace:') and os.getenv('DRAGONZPYDER_COMPUTER_DURABLE_LONG_COMMANDS_ENABLED') == '1') else self.command_deadline_limit

    async def execute_authorized(self, *, sandbox_id: str, scope: ComputerScope,
                                 tool_id: str, args: dict) -> dict:
        self._session(sandbox_id, scope)
        if (tool_id not in SCOPED_TOOLS or type(args) is not dict
                or "background" in args or "env" in args):
            raise ValueError("Invalid scoped computer operation")
        deadline = args.get("timeout_seconds", 30)
        if type(deadline) is not int or not 1 <= deadline <= self.durable_command_deadline_limit:
            raise ValueError("Invalid computer tool deadline")
        return await self._call("POST", f"/v2/computer/sessions/{sandbox_id}/tools/{tool_id}",
                                {"scope": scope.wire(), "arguments": args}, timeout=max(90, deadline+35))

    async def run_personal_process(self, *, scope: ComputerScope, tool_id: str, args: dict) -> dict:
        """One signed call: execute a process on the existing personal disk."""
        if (not self.personal_files or not isinstance(scope, ComputerScope)
                or scope.kind != "personal" or tool_id not in SCOPED_TOOLS
                or type(args) is not dict or "background" in args or "env" in args):
            raise ValueError("Invalid personal Computer process")
        deadline=args.get("timeout_seconds",30)
        if type(deadline) is not int or not 1<=deadline<=self.command_deadline_limit:
            raise ValueError("Invalid computer tool deadline")
        result=await self._call("POST","/v2/computer/process",
            {"scope":scope.wire(),"tool":tool_id,"arguments":args},timeout=max(120, deadline+45))
        if (result.get("id")!=namespace_allocation_id(scope,self.backend)
                or result.get("destroyed") is not True or result.get("personal_files") is not True
                or not isinstance(result.get("output"),dict)):
            raise RuntimeError("Personal process receipt unconfirmed")
        return result["output"]

    @traced_operation("computer.cancel")
    async def cancel_personal_shell(self, *, scope: ComputerScope, shell_id: str) -> dict:
        """Cancel only an exact signed, owner-scoped foreground execution."""
        if (not self.personal_files or not self.backend.startswith("namespace:")
                or not isinstance(scope, ComputerScope) or scope.kind != "personal"):
            raise ValueError("Personal shell cancellation not authorized")
        if not isinstance(shell_id, str) or str(UUID(shell_id)) != shell_id:
            raise ValueError("Invalid shell identifier")
        allocation_id = namespace_allocation_id(scope,self.backend)
        result=await self._call("POST",f"/v2/computer/sessions/{allocation_id}/cancel-shell",
                                {"scope":scope.wire(),"shell_id":shell_id},timeout=17)
        if not isinstance(result,dict) or set(result)-{"state","cancelled","cleanup_confirmed","execution_id"}:
            raise RuntimeError("Shell cancellation receipt invalid")
        state=result.get("state")
        if (state not in {"cancelled","already_completed","not_active","unconfirmed"}
                or type(result.get("cancelled")) is not bool or type(result.get("cleanup_confirmed")) is not bool
                or result["cancelled"] != (state=="cancelled")
                or result["cleanup_confirmed"] != (state in {"cancelled","already_completed"})):
            raise RuntimeError("Shell cancellation receipt inconsistent")
        execution_id=result.get("execution_id")
        if state in {"cancelled","already_completed"} or execution_id is not None:
            if not isinstance(execution_id,str) or str(UUID(execution_id))!=execution_id:
                raise RuntimeError("Shell cancellation execution identity unconfirmed")
        try:
            from service_telemetry import checkpoint
            checkpoint("computer.cancel","cancelled" if result["cancelled"] else "returned" if result["cleanup_confirmed"] else "unconfirmed")
        except Exception:
            # Optional tracing must not alter a verified cancellation receipt.
            pass
        return result

    async def destroy_authorized(self, sandbox_id: str, *, scope: ComputerScope) -> dict:
        self._session(sandbox_id, scope)
        return await self._call("POST", f"/v2/computer/sessions/{sandbox_id}/destroy",
                                {"scope": scope.wire()}, timeout=30)
