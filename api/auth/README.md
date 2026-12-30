# Request authentication

**Status:** canonical browser principal extraction on the current cleanup branch, ported from PR #300; CI and deployment verification pending.

## Start here

The canonical resolver marks an authenticated subject in the request-local native HTTP observer only after successful session and required Origin/CSRF checks. This marker adds no authority and is ignored unless the eligible response completes successfully.

- [dependencies.py](dependencies.py): canonical cookie-to-principal resolver and FastAPI `CurrentUser` dependency.
- [principal.py](principal.py): immutable, subject-only authenticated user. No credentials, roles or delegated permissions.
- [service.py](service.py): private gateway app/agent/legacy bearer resolution and separate admin authentication, not a browser or OIDC principal. The gateway retains its route-specific policy.
- [identity/sessions.py](../identity/sessions.py): original authoritative DB-backed session creation, revocation and validation.
- [identity/http_bridge.py](../identity/http_bridge.py): identity gates, issuer and restricted database access.
- [identity/login_http.py](../identity/login_http.py): existing login, logout and profile routes.

Existing chat/voice/workflow routes that use [first_party_chat._owner](../agent_platform/first_party_chat.py) keep that compatibility interface. It preserves the original chat feature gates and delegates the cookie, Origin, CSRF and session checks here, returning the same subject string. The session endpoint and other identity HTTP routes are not migrated in this increment. No change to existing public paths, cookies, storage, session lifetime, database roles or grants.

## Use in a new browser endpoint

```python
from auth.dependencies import CurrentUser

@router.get("/example")
async def example(user: CurrentUser):
    return {"id": user.subject}
```

The dependency enforces the identity rollout/production gate. Mutating methods require Origin and CSRF; GET, HEAD, OPTIONS must be read-only. Existing domain-specific feature gates and resource-level authorization are still required. Do not use this dependency for service bearer, OIDC or delegated authority. Never construct a principal from a client body or model output. A principal identifies a caller, not a permission to access arbitrary resources.

## Data and security

Request → surface readiness → Origin/CSRF policy → opaque cookie → restricted identity DB → existing resolve_browser_session → immutable subject. The existing identity_accounts and identity_browser_sessions tables remain unchanged. Expired/revoked/disabled accounts fail closed; invalid sessions return 401, invalid mutation Origin 403. Infrastructure errors propagate. The new dependency stores no session secret on the principal. No auth middleware or implicit request.user has been added.

## Tests and rollout

```sh
pytest -q api/tests/test_identity_request_dependencies.py api/tests/test_first_party_chat.py api/tests/test_identity_browser_sessions.py
```

The first-party compatibility wrapper retains trusted in-process adapter seams used by existing tests. Tests cover method-based CSRF routing, bad Origin, session rejection, read behavior, immutable identity, missing cookie despite bearer, feature/production gating and infrastructure failure. Existing DB tests remain authoritative for SQL account checks. No deploy, DB changes, or paid inference.

First-party chat, identity status and MCP browser endpoints use the same request resolver. MCP preserves its separate feature gate and OAuth attempt binding; transaction-scoped identity consent, logout and profile operations continue using the same low-level identity session validator inside their existing transaction. No service/OIDC/delegated token authority is merged.
