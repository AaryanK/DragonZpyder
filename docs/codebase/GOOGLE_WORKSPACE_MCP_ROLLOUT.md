# Google Workspace MCP provider rollout

This is a first implementation increment, disabled by default. It adds nine
pinned Google service profiles to the existing provider registry, using the
existing encrypted, owner-scoped connection store, broker, PKCE state and
signed network boundary. It does not add a new OAuth system or change the
identity Google login configuration.

## Operator configuration

- `DZ_GOOGLE_WORKSPACE_CLIENT_ID` and `DZ_GOOGLE_WORKSPACE_CLIENT_SECRET`:
  the separate Web application OAuth client marked for AI-powered agents.
- Enable the underlying Workspace APIs and MCP services in the Google project.
- Register the existing exact `DRAGONZPYDER_MCP_OAUTH_CALLBACK_URL` on that client.
- Configure Data Access scopes in Google Auth Platform using the service
  profiles in `agent_platform/google_workspace_mcp.py`. Confirm test-user
  eligibility and Google verification/publishing requirements before rollout.
- `DRAGONZPYDER_GOOGLE_WORKSPACE_MCP_ENABLED=1` is the opt-in switch; do not set
  it before qualification. The API and private execution host must run the same
  qualified revision. Do not bypass namespace/egress checks.

Each service connection requests its own documented scope set. The Google
profile uses the fixed Google authorization and token endpoints, PKCE and
offline access; the normal resource parameter and origin policy are unchanged
for all other providers. No blanket read-only, unattended or routine mutation
authorization is inferred for discovered actions. Existing consent and action
policies apply.

Google's OAuth client is shared between the nine service profiles. Disconnect
revokes local DragonZpyder authority; this increment intentionally does not
send provider-wide Google token revocation, which could affect other service
connections. Global grant revocation and its user-facing semantics need
qualification separately.

## Before enablement

- Run unit and integration CI; validate state, callback, refresh and token
  isolation on the actual signed execution host.
- Connect a real test account, check actual granted scopes and discovery for
  each enabled service; verify a second user cannot access its connections.
- Verify the supported MCP form elicitation continuation for sensitive actions;
  never silently bypass provider-required confirmation or switch to v1self.
- Verify inline connection UI, routine actions, user-visible failures and
  disconnect/reconnect; confirm no Google sign-in regression.
- Confirm Google OAuth verification and data-handling requirements (including
  Gmail restricted scopes). Do not infer public launch readiness from CI.

Google Maps is a separate API-key-backed integration. It needs secure
host-pinned key headers, billing/quotas and attribution compliance before
enablement; this PR does not activate Maps.

Reference: https://developers.google.com/workspace/guides/configure-mcp-servers
