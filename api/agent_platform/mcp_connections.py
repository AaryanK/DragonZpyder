"""Operator-reviewed, user-scoped OAuth connection lifecycle for MCP.

This module is NOT an MCP protocol client. MCP requests still pass through
mcp_broker and the upstream LangChain MCP adapter. Authentication uses Authlib;
the backend owns all credentials and never serializes them to agent state.
"""
from __future__ import annotations

import base64
from contextlib import asynccontextmanager
import hashlib
import ipaddress
import json
import os
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import httpx
from cryptography.fernet import Fernet, MultiFernet, InvalidToken

_ID = re.compile(r"^[a-z][a-z0-9_-]{1,30}$")
_TOOL = re.compile(r"^[A-Za-z0-9_.:-]{1,160}$")
_SHA = re.compile(r"^[a-f0-9]{64}$")
_MAX_METADATA = 32768
_NOW = lambda: datetime.now(timezone.utc)


# Fixed, locally produced categories only. Never expose raw provider text,
# connection aliases, credentials, or permission details about another owner.
MCP_DENIAL_HINTS = {
    "mcp_account_unavailable": "This selected app connection is unavailable. Check Connected Apps.",
    "mcp_connection_revoked": "This app connection was revoked. Connect it again to use it.",
    "mcp_policy_denied": "This capability is not permitted in the current request.",
    "mcp_consent_denied": "This app is not authorized for automatic use. Review its permissions in Connected Apps.",
    "mcp_scope_mismatch": "The current app permissions do not cover this operation. Review the granted permissions.",
    "mcp_token_refresh_failed": "We could not refresh this app connection. Try again later or review Connected Apps.",
    "mcp_reconnect_required": "The app's authorization is no longer usable. Reconnect it in Connected Apps.",
    "mcp_schema_rejected": "The app's current tool schema is unavailable or invalid. Describe the tool again.",
    "mcp_catalog_denied": "This tool is not in the authorized catalog for the current request.",
    "mcp_operation_quota_exhausted": "This request has reached its MCP operation allowance.",
}
MCP_RECONNECT_CODES = frozenset({"mcp_connection_revoked", "mcp_reconnect_required"})


class ConnectionDenied(PermissionError):
    """Fail-closed connection error with an optional producer-owned reason."""
    def __init__(self, message, *, code=None):
        super().__init__(message)
        self.code = code if isinstance(code, str) and code in MCP_DENIAL_HINTS else None


def mcp_denial_code(error):
    if isinstance(error, ConnectionDenied) and error.code in MCP_DENIAL_HINTS:
        return error.code
    return "permission_denied"


def mcp_denial_contract(error, *, describe=False):
    code = mcp_denial_code(error)
    result = {"status": "failed", "error_code": code,
              "message": MCP_DENIAL_HINTS.get(code, "MCP capability not authorized for this request."),
              "reconnect_required": code in MCP_RECONNECT_CODES,
              "retryable": False}
    if describe:
        # Metadata denial never performs the requested provider data operation.
        result["executed"] = False
    return result


class NativeCallbackPending(ConnectionDenied):
    pass


def native_mcp_enabled() -> bool:
    return os.getenv("DRAGONZPYDER_NATIVE_MCP_OAUTH_ENABLED") == "1"


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _safe_https(url: str, *, allow_path: bool = True) -> str:
    """Validate scheme and authority; network egress must ALSO be enforced."""
    if not isinstance(url, str) or not 8 < len(url) <= 2048:
        raise ConnectionDenied("Invalid reviewed HTTPS endpoint")
    p = urlsplit(url)
    host = (p.hostname or "").lower()
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ConnectionDenied("Literal IP endpoints are forbidden")
    if (p.scheme != "https" or p.port not in (None, 443) or not host
            or "." not in host or host == "localhost"
            or host.endswith((".localhost", ".internal", ".local", ".test"))
            or p.username or p.password or p.query or p.fragment
            or (not allow_path and p.path not in ("", "/"))):
        raise ConnectionDenied("Unapproved remote origin")
    return url


def _same_origin(url: str, issuer: str) -> str:
    _safe_https(url)
    a, b = urlsplit(url), urlsplit(issuer)
    if (a.scheme, a.hostname, a.port) != (b.scheme, b.hostname, b.port):
        raise ConnectionDenied("Authorization endpoint escapes pinned issuer")
    return url


def _scopes(value: str | list[str] | tuple[str, ...]) -> tuple[str, ...]:
    tokens = value.split() if isinstance(value, str) else value
    if (not isinstance(tokens, (tuple, list)) or len(tokens) > 32
            or any(not isinstance(s, str) or not re.fullmatch(r"[A-Za-z0-9:._/-]{1,100}", s)
                   for s in tokens)):
        raise ConnectionDenied("Invalid OAuth scopes")
    return tuple(dict.fromkeys(tokens))


@dataclass(frozen=True)
class ReviewedProvider:
    provider_id: str
    mcp_url: str
    issuer: str
    readonly_tools: frozenset[str]
    scheduled_tools: frozenset[str]
    requested_scopes: tuple[str, ...]
    registration: str
    client_id: str = ""
    client_secret_env: str = ""
    token_endpoint_auth_method: str = "none"
    client_id_metadata_url: str = ""
    description: str = ""
    sdk_mode: str = "legacy_adapter"
    resource_uris: frozenset[str] = frozenset()
    prompt_names: frozenset[str] = frozenset()
    approval_tools: tuple[tuple[str,tuple[str,...]],...] = ()
    interactive_action_tools: frozenset[str] = frozenset()
    app_permissions: tuple[tuple[str,tuple[str,...]],...] = ()
    routine_action_tools: frozenset[str] = frozenset()

    @classmethod
    def parse(cls, row: dict) -> "ReviewedProvider":
        if not isinstance(row, dict) or set(row) - {
            "provider_id", "mcp_url", "issuer", "readonly_tools", "scheduled_tools", "requested_scopes",
            "registration", "client_id", "client_secret_env", "token_endpoint_auth_method", "client_id_metadata_url",
            "description", "sdk_mode", "resource_uris", "prompt_names", "approval_tools", "interactive_action_tools", "app_permissions", "routine_action_tools",
        }:
            raise ConnectionDenied("Invalid reviewed provider manifest")
        provider_id = row["provider_id"]
        if not isinstance(provider_id, str) or not _ID.fullmatch(provider_id):
            raise ConnectionDenied("Invalid MCP provider ID")
        if provider_id == "operly":
            # Treat Operly as a user-connected external OAuth MCP provider,
            # NEVER as an implicit global business tool or trusted user.
            if os.getenv("DRAGONZPYDER_OPERLY_USER_OAUTH_ENABLED") != "1":
                raise ConnectionDenied("Operly user connection is not approved")
            if (row.get("mcp_url") != "https://operly.dragonzpyder.xyz/mcp"
                    or row.get("issuer") != "https://operly.dragonzpyder.xyz"
                    or row.get("registration", "pre_registered") != "pre_registered"
                    or row.get("client_id") != "dragonzpyder"):
                raise ConnectionDenied("Operly MCP issuer or OAuth client is not pinned")
        url = _safe_https(row["mcp_url"])
        issuer = _safe_https(row["issuer"])
        tools = row.get("readonly_tools", [])
        if (not isinstance(tools, list) or len(tools) > 40
                or any(not isinstance(t, str) or not _TOOL.fullmatch(t) for t in tools)
                or len(tools) != len(set(tools))):
            raise ConnectionDenied("Provider tools require independent read-only review")
        scheduled = row.get("scheduled_tools", [])
        if (not isinstance(scheduled, list) or len(set(scheduled)) != len(scheduled)
                or not set(scheduled) <= set(tools)):
            raise ConnectionDenied("Scheduled tool policy must be independently reviewed")
        mode = row.get("registration", "pre_registered")
        if mode not in ("pre_registered", "client_id_metadata", "dynamic"):
            raise ConnectionDenied("Unsupported client registration mechanism")
        client_id = row.get("client_id", "")
        metadata_url = row.get("client_id_metadata_url", "")
        secret_env = row.get("client_secret_env", "")
        if mode == "pre_registered" and (not isinstance(client_id, str) or not 1 <= len(client_id) <= 512):
            raise ConnectionDenied("Pre-registered OAuth client ID required")
        if mode == "client_id_metadata":
            _safe_https(metadata_url)
            if client_id or secret_env:
                raise ConnectionDenied("Metadata URL must be the client ID")
        if secret_env and (not isinstance(secret_env, str) or
                           not re.fullmatch(r"[A-Z][A-Z0-9_]{4,100}", secret_env)):
            raise ConnectionDenied("Invalid secret environment reference")
        auth_method = row.get("token_endpoint_auth_method",
                              "client_secret_basic" if secret_env else "none")
        if auth_method not in ("none", "client_secret_post", "client_secret_basic"):
            raise ConnectionDenied("Unsupported client authentication method")
        if mode == "client_id_metadata" and auth_method != "none":
            raise ConnectionDenied("Client metadata method cannot use a shared secret")
        description = row.get("description", "")
        if not isinstance(description, str) or len(description) > 500:
            raise ConnectionDenied("Invalid provider description")
        from .mcp_host import SDK_MODES,LEGACY,MODERN,valid_primitive_id
        sdk_mode=row.get("sdk_mode",MODERN if not tools else LEGACY)
        if not tools and (sdk_mode != MODERN or provider_id in {"github", "operly"}):
            raise ConnectionDenied("Discovery-only onboarding requires the modern third-party SDK")
        if not isinstance(sdk_mode,str) or sdk_mode not in SDK_MODES:
            raise ConnectionDenied("Unsupported MCP SDK mode")
        if (urlsplit(url).hostname or "").rstrip(".") == "mcp.consensus.app" and provider_id != "consensus":
            raise ConnectionDenied("Consensus endpoint requires its reviewed provider identity")
        if provider_id=="consensus":
            if os.getenv("DRAGONZPYDER_CONSENSUS_AUTHENTICATED_QUALIFIED") != "1":
                raise ConnectionDenied("Consensus authenticated connection is not qualified")
            # Official scholarly search is metered by the provider's account.
            # No thread creation, arbitrary live actions, or unattended grants.
            if (url!="https://mcp.consensus.app/mcp" or sdk_mode!=MODERN or tools!=["search"] or scheduled
                    or any(row.get(k) for k in ("approval_tools","interactive_action_tools","routine_action_tools","app_permissions","resource_uris","prompt_names"))
                    or secret_env not in ("","DZ_MCP_PROVIDER_CONSENSUS_CLIENT_SECRET")):
                raise ConnectionDenied("Consensus requires exact foreground search policy")
        primitives=[]
        for kind,field in (("resource","resource_uris"),("prompt","prompt_names")):
            values=row.get(field,[])
            if (not isinstance(values,list) or len(values)>40
                    or any(not valid_primitive_id(kind,v) for v in values)
                    or len(values)!=len(set(values)) or (values and sdk_mode!=MODERN)):
                raise ConnectionDenied("Invalid reviewed MCP primitive policy")
            primitives.append(frozenset(values))
        actions=row.get("approval_tools",{})
        if not isinstance(actions,dict) or len(actions)>40 or (actions and (sdk_mode!=MODERN or provider_id=="operly")):
            raise ConnectionDenied("Invalid reviewed action policy")
        app_permissions=row.get("app_permissions",{})
        if not isinstance(app_permissions,dict) or (app_permissions and (
                provider_id!="github" or url!="https://api.githubcopilot.com/mcp"
                or issuer!="https://github.com/login/oauth" or mode!="pre_registered"
                or auth_method!="client_secret_post" or not secret_env
                or not set(app_permissions)<=set(actions))):
            raise ConnectionDenied("Invalid provider application permissions")
        app_policy=[]
        action_policy=[]
        for name,scopes in actions.items():
            if not isinstance(name,str) or not _TOOL.fullmatch(name) or name in tools or not isinstance(scopes,list):
                raise ConnectionDenied("Action and read permissions must be disjoint")
            required=_scopes(scopes)
            app=app_permissions.get(name)
            if app is not None:
                if (required or not isinstance(app,list) or not app or len(app)>4
                        or any(p not in {"contents:write","issues:write","pull_requests:write"} for p in app)):
                    raise ConnectionDenied("Invalid GitHub App action permissions")
                app_policy.append((name,tuple(sorted(set(app)))))
            if (not required and app is None) or not set(required)<=set(_scopes(row.get("requested_scopes", []))):
                raise ConnectionDenied("Action requires reviewed OAuth scopes")
            action_policy.append((name,tuple(sorted(required))))
        interactive=row.get("interactive_action_tools",[])
        if (not isinstance(interactive,list) or len(interactive)>40 or any(not isinstance(x,str) for x in interactive)
                or len(interactive)!=len(set(interactive)) or not set(interactive)<=set(actions)):
            raise ConnectionDenied("Interactive actions require separate exact reviewed action policy")
        routine=row.get("routine_action_tools",[])
        if (not isinstance(routine,list) or any(not isinstance(x,str) for x in routine)
                or len(routine)!=len(set(routine)) or not set(routine)<=set(actions)
                or set(routine)&set(interactive)):
            raise ConnectionDenied("Routine actions require independently reviewed non-interactive policy")
        return cls(provider_id, url, issuer, frozenset(tools), frozenset(scheduled),
                   _scopes(row.get("requested_scopes", [])), mode,
                   client_id, secret_env, auth_method, metadata_url, description, sdk_mode,*primitives,tuple(sorted(action_policy)),frozenset(interactive),tuple(sorted(app_policy)),frozenset(routine))


def _oauth_transport_kwargs(provider, oauth_client_class=None):
    from .mcp_network_boundary import enabled, ReviewedOAuthTransport
    if not enabled():
        return {}
    boundary = ReviewedOAuthTransport(provider)
    if oauth_client_class is None:
        return {"transport": boundary}
    # Authlib can inherit httpx2.AsyncClient rather than httpx.AsyncClient.
    # Their response/stream classes are NOT interchangeable. Keep one
    # reviewed wire implementation, adapt only the client-facing types.
    import importlib
    module_name = next(
        (cls.__module__.split(".")[0] for cls in oauth_client_class.__mro__
         if cls.__module__.startswith(("httpx.", "httpx2."))), "httpx"
    )
    if module_name == "httpx":
        return {"transport": boundary}
    client_http = importlib.import_module(module_name)

    class AsyncBody(client_http.AsyncByteStream):
        def __init__(self, content):
            self.content = content

        async def __aiter__(self):
            yield self.content

    class CompatibleTransport(client_http.AsyncBaseTransport):
        async def handle_async_request(self, request):
            # Reconstruct a normal HTTPX request so the boundary continues to
            # enforce exactly the same method, origin, headers and body limits.
            raw = await request.aread()
            translated = httpx.Request(request.method, str(request.url),
                                       headers=list(request.headers.multi_items()),
                                       content=raw)
            response = await boundary.handle_async_request(translated)
            try:
                body = await response.aread()
                return client_http.Response(
                    response.status_code,
                    headers=list(response.headers.multi_items()),
                    stream=AsyncBody(body),
                )
            finally:
                await response.aclose()

        async def aclose(self):
            await boundary.aclose()

    return {"transport": CompatibleTransport()}


DYNAMIC_PROVIDER_ENV_PREFIX = "DRAGONZPYDER_MCP_PROVIDER_"


def dynamic_provider_config(row: dict) -> tuple[str, dict]:
    """Validate operator-managed configuration-only OAuth providers.

    Only dedicated client-secret references are allowed; no unattended or
    implicitly trusted read permissions are created by registration.
    """
    allowed = {"provider_id", "mcp_url", "issuer", "description", "registration",
               "client_id", "client_secret_env", "token_endpoint_auth_method",
               "client_id_metadata_url", "requested_scopes"}
    if not isinstance(row, dict) or set(row) - allowed:
        raise ConnectionDenied("Invalid dynamic provider configuration")
    pid = row.get("provider_id")
    if not isinstance(pid, str) or not re.fullmatch(r"[a-z][a-z0-9]{1,30}", pid) or pid in {"github", "operly"}:
        raise ConnectionDenied("Invalid or reserved dynamic provider ID")
    description = row.get("description")
    if not isinstance(description, str) or not description.strip():
        raise ConnectionDenied("Provider description required")
    expected_secret = "DZ_MCP_PROVIDER_" + pid.upper() + "_CLIENT_SECRET"
    secret_env = row.get("client_secret_env", "")
    if secret_env not in ("", expected_secret):
        raise ConnectionDenied("Only provider-specific client secrets may be referenced")
    mode = row.get("registration", "pre_registered")
    if (mode != "pre_registered" and (row.get("client_id") or secret_env)
            or mode != "client_id_metadata" and row.get("client_id_metadata_url")):
        raise ConnectionDenied("Incompatible OAuth registration fields")
    if not isinstance(row.get("requested_scopes", []), list):
        raise ConnectionDenied("Requested scopes must be a list")
    auth = row.get("token_endpoint_auth_method", "client_secret_basic" if secret_env else "none")
    if (secret_env and auth == "none") or (not secret_env and auth != "none"):
        raise ConnectionDenied("OAuth client authentication and credential reference must agree")
    normalized = dict(row)
    normalized["registration"] = mode
    normalized["token_endpoint_auth_method"] = auth
    parsed = ReviewedProvider.parse({**normalized, "sdk_mode": "sdk_auto"})
    if urlsplit(parsed.mcp_url).path in ("", "/"):
        raise ConnectionDenied("An exact MCP endpoint path is required")
    return DYNAMIC_PROVIDER_ENV_PREFIX + pid.upper() + "_JSON", normalized


def reviewed_providers() -> dict[str, ReviewedProvider]:
    """Admin-controlled only. User/model input cannot register server URLs."""
    raw = os.getenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON", "[]")
    if len(raw.encode()) > 300000:
        raise ConnectionDenied("Provider registry exceeds limit")
    rows = json.loads(raw)
    if not isinstance(rows, list) or len(rows) > 100:
        raise ConnectionDenied("Invalid operator registry")
    # Each provider has a separate variable; never rewrite the shared manifest.
    for key, value in sorted(os.environ.items()):
        if key.startswith(DYNAMIC_PROVIDER_ENV_PREFIX) and key.endswith("_JSON"):
            if len(value.encode()) > 8192:
                raise ConnectionDenied("Dynamic provider configuration exceeds limit")
            expected, config = dynamic_provider_config(json.loads(value))
            if key != expected:
                raise ConnectionDenied("Dynamic provider identity does not match configuration key")
            rows.append({**config, "sdk_mode": "sdk_auto"})
    if len(rows) > 100:
        raise ConnectionDenied("Invalid operator registry")
    # GitHub App user tokens carry installation/repository permissions, not
    # OAuth scopes. Expose independently reviewed foreground read operations.
    # Do not infer write grants from an empty scope or the app's registration.
    if os.getenv("DRAGONZPYDER_GITHUB_APP_MCP_ENABLED") == "1":
        client_id = os.getenv("DZ_GITHUB_APP_CLIENT_ID", "")
        if not client_id or not os.getenv("DZ_GITHUB_APP_CLIENT_SECRET", ""):
            raise ConnectionDenied("GitHub App credentials unavailable")
        from .mcp_network_boundary import enabled as namespace_enabled
        modern = namespace_enabled() and os.getenv("DRAGONZPYDER_MCP_SDK_AUTO_ENABLED")=="1"
        github_actions = {"create_or_update_file":["contents:write"],
                          "push_files":["contents:write"], "create_branch":["contents:write"],
                          "create_pull_request":["pull_requests:write"], "issue_write":["issues:write"]}
        rows.append({
            "provider_id": "github",
            "mcp_url": "https://api.githubcopilot.com/mcp",
            "issuer": "https://github.com/login/oauth",
            # Official GitHub MCP read operations, not arbitrary tool-name prefixes
            # or untrusted readOnlyHint annotations. Upstream still enforces the
            # current user token and repository/installation permissions.
            "readonly_tools": [
                "get_file_contents", "issue_read", "get_commit", "get_label",
                "get_latest_release", "get_me", "get_release_by_tag", "get_tag",
                "get_team_members", "get_teams", "list_branches", "list_commits",
                "list_issue_fields", "list_issue_types", "list_issues",
                "list_pull_requests", "list_releases", "list_repository_collaborators",
                "list_tags", "pull_request_read", "search_code", "search_commits",
                "search_issues", "search_pull_requests", "search_repositories", "search_users",
            ],
            "scheduled_tools": [],
            "requested_scopes": [],
            "registration": "pre_registered",
            "client_id": client_id,
            "client_secret_env": "DZ_GITHUB_APP_CLIENT_SECRET",
            "token_endpoint_auth_method": "client_secret_post",
            "sdk_mode": "sdk_auto" if modern else "legacy_adapter",
            "approval_tools": {name:[] for name in github_actions} if modern else {},
            "app_permissions": github_actions if modern else {},
            "routine_action_tools": ["create_or_update_file","push_files","create_branch","create_pull_request","issue_write"] if modern else [],
            "description": "Use authorized GitHub repositories and issues; routine requested changes can execute; other modifications require approval",
        })
    # The issuer and client registration must be reviewed against actual
    # protected-resource metadata. No guessed issuer or user-entered URL.
    consensus=os.getenv("DRAGONZPYDER_CONSENSUS_OAUTH_JSON","")
    if consensus and os.getenv("DRAGONZPYDER_CONSENSUS_AUTHENTICATED_QUALIFIED") == "1":
        if len(consensus.encode())>8192:
            raise ConnectionDenied("Consensus configuration exceeds bound")
        config=json.loads(consensus)
        allowed={"issuer","registration","client_id","client_secret_env","token_endpoint_auth_method","client_id_metadata_url","requested_scopes"}
        if not isinstance(config,dict) or set(config)-allowed or not config.get("issuer"):
            raise ConnectionDenied("Consensus OAuth requires reviewed issuer and client configuration")
        rows.append({**config,"provider_id":"consensus","mcp_url":"https://mcp.consensus.app/mcp",
            "readonly_tools":["search"],"scheduled_tools":[],"sdk_mode":"sdk_auto",
            "description":"Authorized scholarly literature search, subject to the connected account's usage allowance."})
    from .google_workspace_mcp import provider_rows
    rows.extend(provider_rows())
    if len(rows) > 100:
        raise ConnectionDenied("Invalid operator registry")
    # A previously configured Consensus account must disappear from the registry
    # until its authenticated user OAuth path is qualified by an operator.
    if os.getenv("DRAGONZPYDER_CONSENSUS_AUTHENTICATED_QUALIFIED") != "1":
        rows = [row for row in rows if not isinstance(row, dict) or row.get("provider_id") != "consensus"]
    providers = [ReviewedProvider.parse(row) for row in rows]
    if len({p.provider_id for p in providers}) != len(providers):
        raise ConnectionDenied("Duplicate reviewed provider")
    return {p.provider_id: p for p in providers}


def require_gate() -> None:
    if (os.getenv("DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED") != "1"
            or os.getenv("DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED") != "1"):
        raise ConnectionDenied("Third-party MCP connections are disabled", code="mcp_policy_denied")
    if (os.getenv("RAILWAY_ENVIRONMENT_NAME", "").lower() == "production"
            and os.getenv("DRAGONZPYDER_MCP_USER_CONNECTIONS_PRODUCTION_APPROVED") != "1"):
        raise ConnectionDenied("Third-party MCP production rollout is forbidden", code="mcp_policy_denied")
    if os.getenv("RAILWAY_ENVIRONMENT_NAME", "").lower() == "production":
        from .mcp_network_boundary import enabled
        if not enabled():
            raise ConnectionDenied("Production requires the qualified MCP namespace boundary", code="mcp_policy_denied")
        # Managed, anonymous reviewed, and signed Operly grants route through
        # the same namespace when configured; individual policies still apply.



@asynccontextmanager
async def _reuse_db(pool, current):
    """Use the caller's locked transaction to avoid exhausting the pool."""
    if current is not None:
        yield current
    else:
        async with pool.acquire() as conn:
            yield conn


class CredentialCipher:
    def __init__(self, keyring: str | None = None):
        raw = keyring if keyring is not None else os.getenv("DRAGONZPYDER_MCP_FERNET_KEYS", "")
        keys = [k.strip().encode("ascii") for k in raw.split(",") if k.strip()]
        if not keys:
            raise ConnectionDenied("MCP encryption keys are not configured")
        try:
            self._fernet = MultiFernet([Fernet(k) for k in keys])
        except (ValueError, base64.binascii.Error) as error:
            raise ConnectionDenied("Invalid MCP encryption keyring") from error

    def seal(self, owner: str, identity: str, data: dict) -> bytes:
        plaintext = json.dumps({"owner": owner, "identity": identity, "payload": data},
                               separators=(",", ":"), sort_keys=True).encode()
        return self._fernet.encrypt(plaintext)

    def open(self, owner: str, identity: str, ciphertext: bytes) -> dict:
        try:
            data = json.loads(self._fernet.decrypt(bytes(ciphertext)))
            if (data["owner"], data["identity"]) != (owner, identity) or not isinstance(data["payload"], dict):
                raise ValueError("Encrypted principal mismatch")
            return data["payload"]
        except (InvalidToken, ValueError, KeyError, TypeError, UnicodeError) as error:
            raise ConnectionDenied("Stored MCP credentials rejected", code="mcp_account_unavailable") from error


async def _json_get(client: httpx.AsyncClient, url: str) -> dict:
    _safe_https(url)
    async with client.stream("GET", url, headers={"Accept": "application/json"}) as response:
        if response.status_code != 200:
            raise ConnectionDenied("OAuth metadata is unavailable")
        body = bytearray()
        async for chunk in response.aiter_bytes():
            body.extend(chunk)
            if len(body) > _MAX_METADATA:
                raise ConnectionDenied("OAuth metadata exceeds bound")
    try:
        result = json.loads(body)
    except (ValueError, UnicodeError) as error:
        raise ConnectionDenied("Invalid OAuth metadata") from error
    if not isinstance(result, dict):
        raise ConnectionDenied("Invalid OAuth metadata")
    return result


def _resource_metadata_urls(resource: str) -> tuple[str, str]:
    p = urlsplit(resource)
    path = p.path.rstrip("/")
    return (
        urlunsplit((p.scheme, p.netloc, "/.well-known/oauth-protected-resource" + path, "", "")),
        urlunsplit((p.scheme, p.netloc, "/.well-known/oauth-protected-resource", "", "")),
    )


def _issuer_metadata_urls(issuer: str) -> tuple[str, str, str]:
    p = urlsplit(issuer)
    path = p.path.rstrip("/")
    return (
        urlunsplit((p.scheme, p.netloc, "/.well-known/oauth-authorization-server" + path, "", "")),
        urlunsplit((p.scheme, p.netloc, "/.well-known/openid-configuration" + path, "", "")),
        issuer.rstrip("/") + "/.well-known/openid-configuration",
    )


async def discover_oauth(provider: ReviewedProvider, client: httpx.AsyncClient) -> dict:
    """RFC 9728 + RFC 8414/OIDC discovery; exact issuer pinned by operator."""
    from .google_workspace_mcp import provider_is_google, authorization_metadata
    if provider_is_google(provider):
        return authorization_metadata()
    resource = None
    for url in _resource_metadata_urls(provider.mcp_url):
        try:
            candidate = await _json_get(client, url)
        except ConnectionDenied:
            continue
        if candidate.get("resource") == provider.mcp_url:
            resource = candidate
            break
    if (not resource or not isinstance(resource.get("authorization_servers"), list)
            or provider.issuer not in resource["authorization_servers"]):
        raise ConnectionDenied("MCP protected resource does not advertise pinned issuer")
    metadata = None
    for url in dict.fromkeys(_issuer_metadata_urls(provider.issuer)):
        try:
            candidate = await _json_get(client, url)
        except ConnectionDenied:
            continue
        if candidate.get("issuer") == provider.issuer:
            metadata = candidate
            break
    if not metadata or "S256" not in metadata.get("code_challenge_methods_supported", []):
        raise ConnectionDenied("Authorization server did not confirm PKCE S256")
    for key in ("authorization_endpoint", "token_endpoint"):
        if not isinstance(metadata.get(key), str):
            raise ConnectionDenied("Incomplete OAuth discovery")
        _same_origin(metadata[key], provider.issuer)
    for key in ("registration_endpoint", "revocation_endpoint"):
        if key in metadata:
            _same_origin(metadata[key], provider.issuer)
    if "code" not in metadata.get("response_types_supported", ["code"]):
        raise ConnectionDenied("OAuth code flow unsupported")
    if "authorization_code" not in metadata.get("grant_types_supported", ["authorization_code"]):
        raise ConnectionDenied("OAuth code grant unsupported")
    return metadata


class OAuthConnectionManager:
    """Server-only authority. Uses a dedicated PostgreSQL pool supplied by the app."""

    def __init__(self, pool, cipher: CredentialCipher, *, http=None):
        self.pool = pool
        self.cipher = cipher
        self.http = http  # injectable for offline tests

    def _http(self, provider):
        return self.http or httpx.AsyncClient(timeout=10, trust_env=False, follow_redirects=False, **_oauth_transport_kwargs(provider))

    async def _client_credentials(self, provider: ReviewedProvider, meta: dict, http, *, db=None) -> dict:
        if provider.registration == "pre_registered":
            secret = os.getenv(provider.client_secret_env, "") if provider.client_secret_env else ""
            if provider.client_secret_env and not secret:
                raise ConnectionDenied("Registered client secret is missing")
            return {"client_id": provider.client_id, "client_secret": secret,
                    "token_endpoint_auth_method": provider.token_endpoint_auth_method}
        if provider.registration == "client_id_metadata":
            return {"client_id": provider.client_id_metadata_url, "client_secret": "",
                    "token_endpoint_auth_method": "none"}
        endpoint = meta.get("registration_endpoint")
        if not endpoint:
            raise ConnectionDenied("Authorization server does not support dynamic registration")
        _same_origin(endpoint, provider.issuer)
        async with _reuse_db(self.pool, db) as conn:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(hashtext($1))", provider.provider_id)
                row = await conn.fetchrow(
                    "SELECT issuer, encrypted_client FROM dz_mcp_oauth_clients WHERE provider_id=$1",
                    provider.provider_id,
                )
                if row:
                    if row["issuer"] != provider.issuer:
                        raise ConnectionDenied("OAuth client issuer changed")
                    return self.cipher.open("client", provider.provider_id, row["encrypted_client"])
                response = await http.post(endpoint, json={
                    "client_name": "DragonZpyder",
                    "redirect_uris": [callback_url()],
                    "grant_types": ["authorization_code", "refresh_token"],
                    "response_types": ["code"],
                    "token_endpoint_auth_method": "none",
                    "scope": " ".join(provider.requested_scopes),
                }, headers={"Accept": "application/json"}, timeout=10)
                if response.status_code not in (200, 201) or len(response.content) > _MAX_METADATA:
                    raise ConnectionDenied("OAuth client registration rejected")
                result = response.json()
                if (not isinstance(result, dict) or not isinstance(result.get("client_id"), str)
                        or len(result["client_id"]) > 512
                        or result.get("token_endpoint_auth_method", "none") not in ("none", "client_secret_post", "client_secret_basic")):
                    raise ConnectionDenied("Invalid registered OAuth client")
                info = {"client_id": result["client_id"],
                        "client_secret": result.get("client_secret", ""),
                        "token_endpoint_auth_method": result.get("token_endpoint_auth_method", "none")}
                await conn.execute(
                    "INSERT INTO dz_mcp_oauth_clients(provider_id, issuer, encrypted_client) VALUES($1,$2,$3)",
                    provider.provider_id, provider.issuer,
                    self.cipher.seal("client", provider.provider_id, info),
                )
                return info

    async def begin(self, *, owner: str, session_secret: str, provider_id: str,
                    label: str = "", native_challenge: str | None = None,
                    automatic_chat: bool = False, automatic_actions: bool = False, requested_scopes=None) -> str:
        require_gate()
        if type(automatic_chat) is not bool or type(automatic_actions) is not bool or (automatic_actions and not automatic_chat):
            raise ConnectionDenied("Invalid chat consent")
        if native_challenge is not None and (not native_mcp_enabled() or not re.fullmatch(r"[A-Za-z0-9_-]{43}",native_challenge)):
            raise ConnectionDenied("Invalid native proof challenge")
        provider = reviewed_providers().get(provider_id)
        if not provider or not owner or len(session_secret) < 20 or len(label) > 80:
            raise ConnectionDenied("Invalid connection request")
        if provider.provider_id=="consensus" and automatic_actions:
            raise ConnectionDenied("Consensus is reviewed for foreground search only", code="mcp_policy_denied")
        from .google_workspace_mcp import provider_is_google
        scopes=provider.requested_scopes
        if requested_scopes is not None:
            if not provider_is_google(provider):raise ConnectionDenied("Scope selection unavailable for this provider")
            scopes=_scopes(requested_scopes)
            if not scopes or not set(scopes)<=set(provider.requested_scopes):raise ConnectionDenied("Invalid selected provider scopes")
        own = self.http is None
        http = self._http(provider)
        try:
            meta = await discover_oauth(provider, http)
            info = await self._client_credentials(provider, meta, http)
            state = secrets.token_urlsafe(40)
            verifier = secrets.token_urlsafe(64)
            from authlib.integrations.httpx_client import AsyncOAuth2Client
            async with AsyncOAuth2Client(
                client_id=info["client_id"], client_secret=info["client_secret"] or None,
                token_endpoint_auth_method=info.get("token_endpoint_auth_method", "none"),
                redirect_uri=callback_url(), scope=" ".join(scopes),
                code_challenge_method="S256", follow_redirects=False, trust_env=False,
                timeout=10,
                **_oauth_transport_kwargs(provider, AsyncOAuth2Client),
            ) as oauth:
                from .google_workspace_mcp import authorization_parameters
                url, _ = oauth.create_authorization_url(
                    meta["authorization_endpoint"], state=state, code_verifier=verifier,
                    **authorization_parameters(provider),
                )
            details = {"verifier": verifier, "issuer": provider.issuer,
                       "token_url": meta["token_endpoint"], "client": info,
                       "label": label or provider.provider_id, "automatic_chat": automatic_chat,
                       "automatic_actions": automatic_actions,
                       **({"requested_scopes":list(scopes)} if requested_scopes is not None else {})}
            async with self.pool.acquire() as db:
                values = (_digest(state), owner, _digest(session_secret), provider_id,
                          self.cipher.seal(owner, _digest(state), details), _NOW() + timedelta(minutes=10))
                if native_challenge is not None:
                    await db.execute(
                        """INSERT INTO dz_mcp_oauth_attempts
                           (state_hash, owner_id, session_hash, provider_id, encrypted_flow, expires_at, native_challenge)
                           VALUES($1,$2,$3,$4,$5,$6,$7)""", *values, native_challenge)
                else:
                    await db.execute(
                        """INSERT INTO dz_mcp_oauth_attempts
                           (state_hash, owner_id, session_hash, provider_id, encrypted_flow, expires_at)
                           VALUES($1,$2,$3,$4,$5,$6)""", *values)
            return url
        finally:
            if own:
                await http.aclose()

    async def cancel_google_web_attempt(self, *, owner: str, session_secret: str,
                                        provider_id: str, attempt_id: str) -> bool:
        """Invalidate exactly one pending same-session Google web OAuth attempt.

        The digest is a cancellation reference only, never an authorization
        credential. A callback that already atomically claimed the attempt wins;
        report unknown rather than authorizing a retry while it may be exchanging.
        """
        require_gate()
        from .google_workspace_mcp import provider_is_google
        provider = reviewed_providers().get(provider_id)
        if (not owner or not 20 <= len(session_secret) <= 128 or not provider
                or not provider_is_google(provider)
                or not re.fullmatch(r"[a-f0-9]{64}", attempt_id)):
            raise ConnectionDenied("Invalid pending OAuth attempt")
        native_filter = " AND native_challenge IS NULL"
        async with self.pool.acquire() as db:
            row = await db.fetchrow(
                """DELETE FROM dz_mcp_oauth_attempts WHERE state_hash=$1
                   AND owner_id=$2 AND session_hash=$3 AND provider_id=$4
                   AND expires_at>now()""" + native_filter + " RETURNING state_hash",
                attempt_id, owner, _digest(session_secret), provider_id)
        return row is not None

    async def finish(self, *, owner: str, session_secret: str, state: str,
                     code: str, issuer_response: str | None = None) -> dict:
        require_gate()
        if not owner or not 20 <= len(session_secret) <= 128 or not 30 <= len(state) <= 256:
            raise ConnectionDenied("Invalid OAuth callback binding")
        if not isinstance(code, str) or not 1 <= len(code) <= 4096:
            raise ConnectionDenied("Invalid OAuth authorization code")
        state_hash = _digest(state)
        async with self.pool.acquire() as db:
            # Invalid or cross-account callbacks must not consume valid state.
            native_filter = " AND native_challenge IS NULL" if native_mcp_enabled() else ""
            row = await db.fetchrow(
                """DELETE FROM dz_mcp_oauth_attempts WHERE state_hash=$1
                   AND owner_id=$2 AND session_hash=$3 AND expires_at>now()""" + native_filter +
                " RETURNING owner_id, session_hash, provider_id, encrypted_flow, expires_at",
                state_hash, owner, _digest(session_secret))
        if (not row or row["owner_id"] != owner or
                not secrets.compare_digest(row["session_hash"], _digest(session_secret)) or
                row["expires_at"] <= _NOW()):
            raise ConnectionDenied("OAuth callback expired or session mismatched")
        return await self._exchange_callback(owner, state_hash, row, code, issuer_response)

    async def stage_native_callback(self, *, state: str, code: str, issuer_response: str | None) -> bool:
        """Browser may stage an encrypted result, but cannot authorize an account."""
        require_gate()
        if not native_mcp_enabled() or not re.fullmatch(r"[A-Za-z0-9_-]{43,128}",state):
            return False
        if not isinstance(code,str) or not 1 <= len(code) <= 4096:
            raise ConnectionDenied("Invalid OAuth authorization code")
        state_hash = _digest(state)
        async with self.pool.acquire() as db:
            async with db.transaction():
                row = await db.fetchrow(
                    """SELECT owner_id, provider_id, native_callback FROM dz_mcp_oauth_attempts
                       WHERE state_hash=$1 AND native_challenge IS NOT NULL AND expires_at>now() FOR UPDATE""",
                    state_hash)
                if row is None:
                    return False
                provider=reviewed_providers().get(row["provider_id"])
                if not provider or (issuer_response and issuer_response!=provider.issuer):
                    raise ConnectionDenied("OAuth issuer rejected")
                if row["native_callback"] is not None:
                    raise ConnectionDenied("OAuth callback already staged")
                staged=self.cipher.seal(row["owner_id"],state_hash+":native",
                                        {"code":code,"issuer":issuer_response})
                await db.execute("UPDATE dz_mcp_oauth_attempts SET native_callback=$2 WHERE state_hash=$1",
                                 state_hash,staged)
        return True

    async def finish_native(self, *, owner: str, session_secret: str, state: str, verifier: str) -> dict:
        require_gate()
        if (not native_mcp_enabled() or not owner or not 20<=len(session_secret)<=128
                or not re.fullmatch(r"[A-Za-z0-9_-]{43,128}",state)
                or not re.fullmatch(r"[A-Za-z0-9_-]{43,128}",verifier)):
            raise ConnectionDenied("Invalid native OAuth proof")
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode().rstrip("=")
        state_hash=_digest(state)
        async with self.pool.acquire() as db:
            row=await db.fetchrow(
                """DELETE FROM dz_mcp_oauth_attempts WHERE state_hash=$1
                   AND owner_id=$2 AND session_hash=$3 AND native_challenge=$4
                   AND expires_at>now() AND native_callback IS NOT NULL
                   RETURNING owner_id, session_hash, provider_id, encrypted_flow, expires_at, native_callback""",
                state_hash,owner,_digest(session_secret),challenge)
            if row is None:
                pending=await db.fetchval(
                    """SELECT EXISTS(SELECT 1 FROM dz_mcp_oauth_attempts WHERE state_hash=$1
                       AND owner_id=$2 AND session_hash=$3 AND native_challenge=$4
                       AND expires_at>now() AND native_callback IS NULL)""",
                    state_hash,owner,_digest(session_secret),challenge)
                if pending:
                    raise NativeCallbackPending("Complete provider authorization in your browser")
                raise ConnectionDenied("Native OAuth proof expired or rejected")
        callback=self.cipher.open(owner,state_hash+":native",row["native_callback"])
        return await self._exchange_callback(owner,state_hash,row,callback["code"],callback.get("issuer"))

    async def _exchange_callback(self, owner, state_hash, row, code, issuer_response):
        provider = reviewed_providers().get(row["provider_id"])
        if not provider:
            raise ConnectionDenied("Provider no longer reviewed")
        details = self.cipher.open(owner, state_hash, row["encrypted_flow"])
        if details["issuer"] != provider.issuer or (issuer_response and issuer_response != provider.issuer):
            raise ConnectionDenied("OAuth issuer mix-up rejected")
        from .google_workspace_mcp import provider_is_google, TOKEN, token_parameters
        if provider_is_google(provider):
            if details["token_url"] != TOKEN:
                raise ConnectionDenied("Google OAuth token endpoint is not pinned")
        else:
            _same_origin(details["token_url"], provider.issuer)
        from authlib.integrations.httpx_client import AsyncOAuth2Client
        info = details["client"]
        async with AsyncOAuth2Client(
            client_id=info["client_id"], client_secret=info["client_secret"] or None,
            token_endpoint_auth_method=info["token_endpoint_auth_method"],
            redirect_uri=callback_url(), follow_redirects=False, trust_env=False,
            timeout=10,
            **_oauth_transport_kwargs(provider, AsyncOAuth2Client),
        ) as oauth:
            result = await oauth.fetch_token(
                details["token_url"], code=code, code_verifier=details["verifier"],
                **token_parameters(provider),
            )
        return await self._persist_token(owner, provider, details["label"], result,
                                         automatic_chat=details.get("automatic_chat") is True,
                                         automatic_actions=details.get("automatic_actions") is True,
                                         **({"requested_scopes":details["requested_scopes"]} if "requested_scopes" in details else {}))

    async def _persist_token(self, owner: str, provider: ReviewedProvider,
                             label: str, result: dict, *, automatic_chat: bool = False, automatic_actions: bool = False, requested_scopes=None) -> dict:
        if not isinstance(result, dict) or result.get("token_type", "Bearer").lower() != "bearer":
            raise ConnectionDenied("OAuth did not issue a bearer token")
        access = result.get("access_token")
        if not isinstance(access, str) or not 8 <= len(access) <= 8192:
            raise ConnectionDenied("OAuth bearer credential is invalid")
        requested=_scopes(requested_scopes) if requested_scopes is not None else provider.requested_scopes
        if not set(requested)<=set(provider.requested_scopes):raise ConnectionDenied("Provider policy changed")
        granted = _scopes(result.get("scope", list(requested)))
        if not set(granted) <= set(requested):
            raise ConnectionDenied("Provider expanded requested scopes")
        expiry = _token_expiry(result)
        identifier = uuid4()
        alias = "c" + identifier.hex[:30]
        payload = {"access_token": access, "refresh_token": result.get("refresh_token") or "",
                   "scope": list(granted), "automatic_chat": automatic_chat is True,
                   "automatic_actions": automatic_chat is True and automatic_actions is True}
        async with self.pool.acquire() as db:
            await db.execute(
                """INSERT INTO dz_mcp_connections
                   (id, public_alias, owner_id, provider_id, display_label, issuer,
                    resource, granted_scopes, encrypted_tokens, access_expires_at)
                   VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)""",
                identifier, alias, owner, provider.provider_id, label[:80],
                provider.issuer, provider.mcp_url, list(granted),
                self.cipher.seal(owner, alias, payload), expiry,
            )
        return {"connection_id": alias, "provider_id": provider.provider_id,
                "label": label[:80], "scopes": list(granted), "status": "active",
                 "automatic_chat": automatic_chat is True,
                 "automatic_actions": automatic_chat is True and automatic_actions is True}

    @staticmethod
    def connection_review_digest(alias,provider,label,scopes,status):
        import hashlib,json
        return hashlib.sha256(json.dumps([alias,provider,label,sorted(scopes),status],ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

    async def list_connections(self, owner: str) -> list[dict]:
        require_gate()
        async with self.pool.acquire() as db:
            rows = await db.fetch(
                """SELECT public_alias, provider_id, display_label, granted_scopes,
                          status, access_expires_at, encrypted_tokens
                   FROM dz_mcp_connections WHERE owner_id=$1 ORDER BY created_at DESC LIMIT 100""",
                owner,
            )
        return [{"connection_id": r["public_alias"], "provider_id": r["provider_id"],
                 "label": r["display_label"], "scopes": list(r["granted_scopes"]),
                 "status": r["status"],
                 "automatic_chat": self._automatic_chat(owner, r),
                 "automatic_actions": self._automatic_chat(owner, r, actions=True),
                 "expires_at": r["access_expires_at"].isoformat() if r["access_expires_at"] else None}
                for r in rows]


    def _automatic_chat(self, owner, row, *, actions=False):
        if row["status"] != "active" or not row["encrypted_tokens"] or (actions and row["provider_id"]=="consensus"):
            return False
        try:
            tokens=self.cipher.open(owner, row["public_alias"], row["encrypted_tokens"])
            return tokens.get("automatic_chat") is True and (not actions or tokens.get("automatic_actions") is True)
        except ConnectionDenied:
            return False

    async def set_automatic_chat(self, owner: str, alias: str, enabled: bool, *, actions: bool | None = None) -> bool:
        """Explicit owner/browser-only consent, kept in existing encrypted store."""
        require_gate()
        if not isinstance(alias, str) or not re.fullmatch(r"c[a-f0-9]{30}", alias) or type(enabled) is not bool or (actions is not None and type(actions) is not bool) or (actions and not enabled):
            raise ConnectionDenied("Invalid chat consent")
        async with self.pool.acquire() as db:
            async with db.transaction():
                row = await db.fetchrow(
                    """SELECT provider_id, encrypted_tokens FROM dz_mcp_connections
                       WHERE owner_id=$1 AND public_alias=$2 AND status='active' FOR UPDATE""",
                    owner, alias)
                if not row or not row["encrypted_tokens"] or row["provider_id"] not in reviewed_providers():
                    raise ConnectionDenied("Active reviewed account required")
                if row["provider_id"]=="consensus" and actions:
                    raise ConnectionDenied("Consensus is reviewed for foreground search only", code="mcp_policy_denied")
                tokens = self.cipher.open(owner, alias, row["encrypted_tokens"])
                tokens["automatic_chat"] = enabled
                if actions is not None or not enabled:
                    tokens["automatic_actions"] = enabled and actions is True
                await db.execute(
                    """UPDATE dz_mcp_connections SET encrypted_tokens=$3, updated_at=now()
                       WHERE owner_id=$1 AND public_alias=$2 AND status='active'""",
                    owner, alias, self.cipher.seal(owner, alias, tokens))
        return enabled

    async def disconnect(self, owner: str, alias: str, expected_digest=None) -> bool:
        """Immediately revoke local authority; attempt RFC 7009 revocation."""
        require_gate()
        if not isinstance(alias, str) or not re.fullmatch(r"c[a-f0-9]{30}", alias):
            raise ConnectionDenied("Invalid account ID")
        async with self.pool.acquire() as db:
            async with db.transaction():
                row = await db.fetchrow(
                    """SELECT provider_id, encrypted_tokens, display_label, granted_scopes, status
                       FROM dz_mcp_connections
                       WHERE owner_id=$1 AND public_alias=$2 AND status='active'
                       FOR UPDATE""", owner, alias,
                )
                if not row:
                    return False
                if expected_digest is not None:
                    import hmac
                    current=self.connection_review_digest(alias,row["provider_id"],row["display_label"],row["granted_scopes"],row["status"])
                    if not hmac.compare_digest(expected_digest,current):
                        raise ConnectionDenied("Account authorization changed; review again")
                tokens = self.cipher.open(owner, alias, row["encrypted_tokens"])
                await db.execute(
                    """UPDATE dz_mcp_connections SET status='revoked',
                       encrypted_tokens=NULL, revision=revision+1, revoked_at=now(),
                       updated_at=now() WHERE owner_id=$1 AND public_alias=$2""",
                    owner, alias,
                )
        # External revocation is best effort AFTER local transaction commits.
        # No future agent grant can use this connection even if AS is offline.
        provider = reviewed_providers().get(row["provider_id"])
        if provider:
            http = self._http(provider)
            own = self.http is None
            try:
                from .mcp_network_boundary import enabled as github_namespace_enabled
                if provider.provider_id == "github" and github_namespace_enabled():
                    # GitHub App user token revocation uses its documented REST
                    # endpoint, not necessarily RFC 7009 metadata. Local authority
                    # was already revoked, even if this remote request fails.
                    secret = os.getenv(provider.client_secret_env, "")
                    if not secret or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", provider.client_id):
                        raise ConnectionDenied("GitHub App revocation credentials unavailable")
                    response = await http.request("DELETE",
                        f"https://api.github.com/applications/{provider.client_id}/token",
                        auth=(provider.client_id, secret),
                        headers={"Accept":"application/vnd.github+json",
                                 "X-GitHub-Api-Version":"2026-03-10"},
                        json={"access_token":tokens["access_token"]})
                    if response.status_code != 204:
                        raise ConnectionDenied("GitHub remote revocation not confirmed")
                    return True
                meta = await discover_oauth(provider, http)
                revocation = meta.get("revocation_endpoint")
                if revocation:
                    info = await self._client_credentials(provider, meta, http)
                    from authlib.integrations.httpx_client import AsyncOAuth2Client
                    async with AsyncOAuth2Client(
                        client_id=info["client_id"],
                        client_secret=info["client_secret"] or None,
                        token_endpoint_auth_method=info["token_endpoint_auth_method"],
                        follow_redirects=False, trust_env=False, timeout=10,
                        **_oauth_transport_kwargs(provider, AsyncOAuth2Client),
                    ) as oauth:
                        await oauth.revoke_token(
                            revocation, token=tokens.get("refresh_token") or tokens["access_token"],
                            token_type_hint=("refresh_token" if tokens.get("refresh_token") else "access_token"),
                        )
            except Exception:
                # An opaque audit event may be emitted by the caller; never log
                # revoked credentials or silently claim upstream revocation.
                pass
            finally:
                if own:
                    await http.aclose()
        return True

    async def _refresh_locked(self, db, row, owner: str, alias: str,
                              tokens: dict, provider: ReviewedProvider) -> dict:
        refresh = tokens.get("refresh_token")
        if not refresh:
            await db.execute(
                """UPDATE dz_mcp_connections SET status='expired', encrypted_tokens=NULL,
                   revision=revision+1 WHERE owner_id=$1 AND public_alias=$2""", owner, alias)
            return None
        http = self._http(provider)
        own = self.http is None
        try:
            meta = await discover_oauth(provider, http)
            info = await self._client_credentials(provider, meta, http, db=db)
            from authlib.integrations.httpx_client import AsyncOAuth2Client
            async with AsyncOAuth2Client(
                client_id=info["client_id"], client_secret=info["client_secret"] or None,
                token_endpoint_auth_method=info["token_endpoint_auth_method"],
                follow_redirects=False, trust_env=False, timeout=10,
                **_oauth_transport_kwargs(provider, AsyncOAuth2Client),
            ) as oauth:
                from .google_workspace_mcp import token_parameters
                updated = await oauth.refresh_token(
                    meta["token_endpoint"], refresh_token=refresh,
                    **token_parameters(provider),
                )
        except Exception as error:
            # Fail closed, leave encrypted old credentials for a later transient
            # retry. Never retry an MCP tool invocation after uncertain effects.
            # The OAuth protocol's typed invalid_grant means the refresh
            # authorization is no longer usable. Generic transport and metadata
            # failures are not proof that consent needs to be renewed.
            from authlib.integrations.base_client.errors import OAuthError
            code = ("mcp_reconnect_required" if isinstance(error, OAuthError)
                    and error.error == "invalid_grant" else "mcp_token_refresh_failed")
            raise ConnectionDenied("OAuth token refresh unavailable", code=code) from error
        finally:
            if own:
                await http.aclose()
        granted = _scopes(updated.get("scope", tokens["scope"]))
        if not set(granted) <= set(row["granted_scopes"]):
            raise ConnectionDenied("OAuth refresh expanded scopes", code="mcp_scope_mismatch")
        automatic_chat = tokens.get("automatic_chat") is True
        automatic_actions = automatic_chat and tokens.get("automatic_actions") is True
        tokens = {"access_token": updated["access_token"],
                  "refresh_token": updated.get("refresh_token") or refresh,
                  "scope": list(granted), "automatic_chat": automatic_chat,
                  "automatic_actions": automatic_actions}
        expiry = _token_expiry(updated)
        await db.execute(
            """UPDATE dz_mcp_connections SET encrypted_tokens=$3, access_expires_at=$4,
               granted_scopes=$5, revision=revision+1, updated_at=now()
               WHERE owner_id=$1 AND public_alias=$2 AND status='active'""",
            owner, alias, self.cipher.seal(owner, alias, tokens), expiry, list(granted),
        )
        return tokens

    async def grant(self, *, owner: str, alias: str, capability: str,
                    authorized: bool, automatic_chat: bool = False, finite_dag_read: bool = False) -> "McpGrant":
        """Resolve live DB + OAuth authority for ONE separately approved tool read."""
        return await self._grant(owner=owner,alias=alias,capability=capability,authorized=authorized,
                                 automatic_chat=automatic_chat,finite_dag_read=finite_dag_read)

    async def grant_primitive(self,*,owner:str,alias:str,kind:str,identifier:str,authorized:bool,automatic_chat:bool=False):
        """Resolve a distinct reviewed resource/prompt grant; never authorizes tools."""
        from .mcp_host import valid_primitive_id,sdk_auto_ready
        if not sdk_auto_ready() or not valid_primitive_id(kind,identifier):
            raise ConnectionDenied("MCP primitive unavailable")
        return await self._grant(owner=owner,alias=alias,capability=identifier,authorized=authorized,primitive_kind=kind,automatic_chat=automatic_chat)

    async def grant_reviewed_action(self,*,owner,alias,capability,authorized,automatic_chat=False,foreground_action=False):
        """Trusted action service only: acquire live scope for discovery/exact approved dispatch."""
        from .mcp_actions import require_action_gate
        require_action_gate()
        return await self._grant(owner=owner,alias=alias,capability=capability,authorized=authorized,action=True,automatic_chat=automatic_chat,foreground_action=foreground_action)

    async def grant_catalog(self,*,owner,alias,authorized,automatic_chat=False):
        """Metadata-only caller uses the signed catalog operation, never invokes the anchor."""
        return await self._grant(owner=owner,alias=alias,capability=None,authorized=authorized,
                                 automatic_chat=automatic_chat,catalog=True)

    async def inspect_provider_access(self, *, owner, alias, authorized,
                                      automatic_chat=False, installation_id=None, page=1):
        """Read provider-supplied authority, not a local permission decision.

        The live account grant is owner-bound and refreshes credentials. For
        providers lacking resource introspection, retain explicit unknowns.
        Never return raw credentials or arbitrary provider response fields.
        """
        if type(page) is not int or not 1 <= page <= 999999 or (
                installation_id is not None and (type(installation_id) is not int
                or not 1 <= installation_id <= 9999999999999999999)):
            raise ConnectionDenied("Invalid access inventory page")
        grant=await self.grant_catalog(owner=owner,alias=alias,authorized=authorized,
                                       automatic_chat=automatic_chat)
        rows=await self.list_connections(owner)
        account=next((r for r in rows if r["connection_id"]==alias and r["status"]=="active"),None)
        if account is None:
            raise ConnectionDenied("Account no longer active")
        result={"service":account["provider_id"],"connection_id":alias,
                "granted_oauth_scopes":account["scopes"],
                "foreground_read_consent":account["automatic_chat"],
                "foreground_write_consent":account["automatic_actions"],
                "resource_access":"unknown",
                "note":"Scopes and advertised tools alone do not establish effective resource permissions. The provider enforces each invocation."}
        if account["provider_id"]!="github":
            return result
        from .mcp_network_boundary import enabled
        provider=reviewed_providers().get("github")
        if not enabled() or not grant.isolated or not provider:
            return {**result,"status":"resource_discovery_unavailable"}
        path="/user/installations" if installation_id is None else f"/user/installations/{installation_id}/repositories"
        url=f"https://api.github.com{path}?per_page=5&page={page}"
        http=self._http(provider)
        try:
            response=await http.get(url,headers={"Authorization":grant.headers["Authorization"],
                "Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"})
            if response.status_code != 200:
                return {**result,"status":"resource_discovery_denied_or_unavailable","provider_status":response.status_code}
            raw=response.json()
        except (ValueError,httpx.HTTPError,RuntimeError):
            return {**result,"status":"resource_discovery_unavailable"}
        finally:
            if self.http is None:
                await http.aclose()
        key="installations" if installation_id is None else "repositories"
        if not isinstance(raw,dict) or not isinstance(raw.get(key),list) or len(raw[key])>5:
            return {**result,"status":"resource_discovery_unavailable"}
        def text_field(value):
            return value[:256] if isinstance(value,str) else None
        def permissions(value, *, app=False):
            if not isinstance(value,dict):
                return {}
            return {k:v for k,v in value.items() if isinstance(k,str)
                    and re.fullmatch(r"[a-z_]{1,64}",k)
                    and (v in ("read","write","admin") if app else type(v) is bool)}
        items=[]
        for item in raw[key]:
            if not isinstance(item,dict):
                return {**result,"status":"resource_discovery_unavailable"}
            if installation_id is None:
                ident=item.get("id")
                if type(ident) is not int or ident<=0:
                    return {**result,"status":"resource_discovery_unavailable"}
                owner_info=item.get("account") or {}
                items.append({"installation_id":ident,"account":text_field(owner_info.get("login")) if isinstance(owner_info,dict) else None,
                    "repository_selection":item.get("repository_selection") if item.get("repository_selection") in ("all","selected") else "unknown",
                    "installation_permissions":permissions(item.get("permissions"),app=True),
                    "suspended":bool(item.get("suspended_at"))})
            else:
                name=text_field(item.get("full_name"))
                if not name:
                    return {**result,"status":"resource_discovery_unavailable"}
                items.append({"repository":name,"private":item.get("private") if type(item.get("private")) is bool else None,
                    "user_permissions":permissions(item.get("permissions")),
                    "archived":item.get("archived") if type(item.get("archived")) is bool else None})
        total=raw.get("total_count")
        total=total if type(total) is int and total>=0 else None
        more=(page*5<total) if total is not None else len(items)==5
        return {**result,"status":"live","resource_access":"installation_inventory",
                "source":"github_app_user_token","page":page,"next_page":page+1 if more and page<999999 else None,
                "total_count":total, key:items,
                "note":"Installation permissions, selected repositories and reported user permissions are separate facts. Public reads and branch rules may differ; absence from this page is not denial. Provider enforces effective access."}

    async def grant_dynamic_action(self,*,owner,alias,capability,authorized,automatic_chat=False,foreground_action=False):
        """Action service only: live-discovered exact schema and current account consent."""
        from .mcp_actions import require_action_gate
        require_action_gate()
        return await self._grant(owner=owner,alias=alias,capability=capability,authorized=authorized,
                                 automatic_chat=automatic_chat,dynamic_action=True,foreground_action=foreground_action)

    async def _grant(self,*,owner,alias,capability,authorized,primitive_kind=None,action=False,automatic_chat=False,
                     catalog=False,dynamic_action=False,foreground_action=False,finite_dag_read=False):
        require_gate()
        if not authorized:
            raise ConnectionDenied("DragonZpyder capability policy denied", code="mcp_policy_denied")
        if not isinstance(alias, str) or not re.fullmatch(r"c[a-f0-9]{30}", alias):
            raise ConnectionDenied("Invalid explicit account selection", code="mcp_catalog_denied")
        async with self.pool.acquire() as db:
            async with db.transaction():
                row = await db.fetchrow(
                    """SELECT provider_id, issuer, resource, granted_scopes, status,
                              encrypted_tokens, access_expires_at
                       FROM dz_mcp_connections
                       WHERE owner_id=$1 AND public_alias=$2 FOR UPDATE""",
                    owner, alias,
                )
                if not row:
                    # An unknown or cross-owner alias must never reveal whether
                    # a connection exists for a different principal.
                    raise ConnectionDenied("MCP account unavailable or revoked", code="mcp_account_unavailable")
                if row["status"] == "revoked":
                    raise ConnectionDenied("MCP account revoked", code="mcp_connection_revoked")
                if row["status"] == "expired":
                    raise ConnectionDenied("OAuth access expired; reconnect required", code="mcp_reconnect_required")
                if row["status"] != "active" or row["encrypted_tokens"] is None:
                    raise ConnectionDenied("MCP account unavailable or revoked", code="mcp_account_unavailable")
                provider = reviewed_providers().get(row["provider_id"])
                if (not provider or provider.mcp_url != row["resource"] or provider.issuer != row["issuer"]):
                    raise ConnectionDenied("MCP connection no longer approved", code="mcp_policy_denied")
                if provider.provider_id=="consensus" and (dynamic_action or action or primitive_kind or foreground_action):
                    raise ConnectionDenied("Consensus is reviewed for foreground search only", code="mcp_policy_denied")
                if catalog or dynamic_action:
                    from .mcp_network_boundary import enabled as namespace_enabled
                    if not namespace_enabled() or provider.provider_id=="operly":
                        raise ConnectionDenied("Live third-party catalog unavailable", code="mcp_policy_denied")
                    if catalog:
                        # A metadata request must never manufacture an executable tool grant.
                        # Keep the existing anchor for reviewed providers; new discovery-only
                        # providers carry an empty, catalog-only capability set.
                        capability=next(iter(sorted(provider.readonly_tools)), None)
                    elif (provider.sdk_mode!="sdk_auto" or not isinstance(capability,str)
                            or not _TOOL.fullmatch(capability)
                            or capability in provider.readonly_tools or capability in dict(provider.approval_tools)):
                        raise ConnectionDenied("Dynamic action unavailable", code="mcp_policy_denied")
                approved=(dict(provider.approval_tools) if action else provider.readonly_tools if primitive_kind is None else
                          provider.resource_uris if primitive_kind=="resource" else
                          provider.prompt_names if primitive_kind=="prompt" else frozenset())
                if (not (dynamic_action or catalog) and capability not in approved) or ((primitive_kind or action) and provider.sdk_mode!="sdk_auto"):
                    raise ConnectionDenied("MCP capability no longer approved", code="mcp_policy_denied")
                required=set(dict(provider.approval_tools).get(capability,())) if action else set()
                app_required=dict(provider.app_permissions).get(capability) if action else None
                if action and ((not required and not app_required) or not required<=set(row["granted_scopes"])):
                    raise ConnectionDenied("Required action scopes unavailable", code="mcp_scope_mismatch")
                from .google_workspace_mcp import scheduled_read_names
                if finite_dag_read and capability not in scheduled_read_names(provider, row["granted_scopes"], finite_dag=True):
                    raise ConnectionDenied("Finite DAG read scope unavailable", code="mcp_scope_mismatch")
                tokens = self.cipher.open(owner, alias, row["encrypted_tokens"])
                if automatic_chat and tokens.get("automatic_chat") is not True:
                    raise ConnectionDenied("Automatic chat access is not authorized", code="mcp_consent_denied")
                if foreground_action and (not (dynamic_action or (action and capability in provider.routine_action_tools)) or tokens.get("automatic_chat") is not True or tokens.get("automatic_actions") is not True):
                    raise ConnectionDenied("Foreground action consent unavailable", code="mcp_consent_denied")
                expires = row["access_expires_at"]
                if not expires or expires <= _NOW() + timedelta(seconds=60):
                    tokens = await self._refresh_locked(db, row, owner, alias, tokens, provider)
        if tokens is None:
            raise ConnectionDenied("OAuth access expired; reconnect required", code="mcp_reconnect_required")
        if finite_dag_read and capability not in scheduled_read_names(provider,tokens.get("scope",()),finite_dag=True):
            raise ConnectionDenied("Finite DAG read scope revoked or reduced", code="mcp_scope_mismatch")
        if automatic_chat and provider.requested_scopes and not set(tokens.get("scope",[])) & set(provider.requested_scopes):
            raise ConnectionDenied("No current reviewed provider scope for automatic access", code="mcp_scope_mismatch")
        if action and not required<=set(tokens.get("scope",[])):
            raise ConnectionDenied("Action scope revoked or reduced", code="mcp_scope_mismatch")
        # Import only here: no OAuth secret is serialized to a LangGraph state.
        from .mcp_broker import McpGrant
        from .mcp_network_boundary import enabled as namespace_enabled
        return McpGrant(
            provider_id=alias, url=provider.mcp_url,
            allowed_hosts=frozenset({urlsplit(provider.mcp_url).hostname}),
            headers={"Authorization": "Bearer " + tokens["access_token"]},
            capability_ids=frozenset({capability}) if primitive_kind is None and capability is not None else frozenset(),
            sdk_mode=provider.sdk_mode,primitive_kind=primitive_kind,
            primitive_id=capability if primitive_kind is not None else None,
            isolated=namespace_enabled(),
        )


def _token_expiry(token: dict) -> datetime:
    now = _NOW()
    try:
        if token.get("expires_in") is not None:
            seconds = int(token["expires_in"])
            if 0 < seconds <= 86400 * 365:
                return now + timedelta(seconds=seconds)
        if token.get("expires_at") is not None:
            epoch = float(token["expires_at"])
            expiry = datetime.fromtimestamp(epoch, timezone.utc)
            if now < expiry <= now + timedelta(days=365):
                return expiry
    except (ValueError, TypeError, OverflowError):
        pass
    return now + timedelta(minutes=5)


def callback_url() -> str:
    url = os.getenv("DRAGONZPYDER_MCP_OAUTH_CALLBACK_URL", "")
    _safe_https(url)
    if urlsplit(url).path not in ("/internal/mcp/oauth/callback",
                                  "/dz/internal/mcp/oauth/callback"):
        raise ConnectionDenied("OAuth redirect URI must match reviewed server callback")
    return url
