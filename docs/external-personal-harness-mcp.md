# External Personal harness MCP (draft)

## Scope
Disabled by default. This PR adds a stateless Streamable HTTP JSON transport
at `/v2/personal/harness/mcp` and OAuth protected-resource metadata. The remote
client uses only an existing registered code+S256 PKCE client. No credentials,
session secret, user-supplied owner or arbitrary HTTP dispatch are accepted.
Reuse the identity issuer, account and credential revocation checks, provider
registry, capability hub, native file and memory tools, workflow receipts,
event catalogue, and computer admission. No second scheduler.

### Existing ownership and provider boundaries
- **Computer:** one separately gated shell or Python command, using the existing
  ComputerRun, allocation admission, budget and cleanup. Both use the same native computer API. No persistent external computer session or artifact transfer flow yet.
- **Files:** owner-scoped list and selected bounded inspection. File skills
  reuse file_profile; binary inspection stays in the isolated computer.
  A separate artifacts scope and operator gate reuse native text and document
  renderers with stable owner-bound request IDs and readback.
- **Memory:** explicit recall settings and recheck via native_memory_tools.
- **Apps:** selected account and reviewed read broker only; no mutation,
  automatic account grant, action approval or credential forwarding.
- **Workflows/events:** finite-workflow list/status/plan validation, event
  catalogue and status for existing cron/event IDs where ready. No activation
  or cancellation. Native scheduling uses browser session authority and
  existing durable trigger grants; OAuth is not a browser session.
- **Agent:** runtime readiness projection only. Agent execution still requires
  refactoring the ledger-backed first-party entry point to support a typed
  external authority that is not a voice or recovery authority.
- **Web, media, persistent filesystem and external write capabilities:**
  admission and metering/approval integration remain work items.

### Operator setup (staging only)
1. Apply and qualify existing identity and conversation storage migrations,
   including identity_credential_revocations. Configure existing issuer,
   signing keys, gates and restricted identity DB role.
2. Register exactly one OAuth client with a verified redirect URI and audience
   equal to the full HTTPS issuer origin plus the MCP route. Set
   DRAGONZPYDER_HARNESS_MCP_CLIENT_ID to that client ID. Never register another
   client with the same audience. Scope strings: harness:discover (required),
   harness:files, harness:memory, harness:apps, harness:workflows,
   harness:computer, harness:artifacts (optional and explicit). No generic identity/Operly tokens.
3. Enable DRAGONZPYDER_HARNESS_MCP_ENABLED=1 only in qualified staging.
   Computer and artifact creation have independent gates
   DRAGONZPYDER_HARNESS_MCP_COMPUTER_ENABLED=1 and
   DRAGONZPYDER_HARNESS_MCP_ARTIFACTS_ENABLED=1.
   Do not enable it on a public listing before isolation, metering, abuse and
   product-policy review. Existing issuer access tokens live at most five
   minutes. This initial resource does not advertise refresh or dynamic client
   registration, and exact OAuth interoperability with ChatGPT is unverified.
4. Apply gateway-level request and per-client/owner rate limits before any
   load testing or public traffic. Current broker per-run limits do not
   constitute cross-request distributed quotas. Keep ingress private until
   real multi-tenant load, revoked grant, unknown effect and SDK checks pass.
5. Verify authenticated MCP initialize, tools/list, schema discovery, exact
   capability invocations and errors with two separate real test identities.
   Do not publish a guessed URL or claim a successful schedule from validation.

### Follow-up production admission requirements
- Add a server-owned OAuth consent grant ID and revocation/renewal lifecycle for
  durable workflow creation. Integrate the existing scheduler's exact plan
  digest and grant checks instead of supplying a browser session hash. Include
  recurring/event admission, exact approvals, limits and immutable receipts.
- Add agent workflow and direct execution support through the same authorization
  context and ledger, not arbitrary internal service credentials.
- Reuse existing typed file transfer, computer Python and skills tools with
  persistent owner-scoped run identity, bounded outputs and cleanup.
- Qualify end-to-end client registration/OAuth discovery/PKCE, token refresh,
  actual tool calls, tenant isolation and load against existing infrastructure.
  Full harness and thousands of scheduled workflows are not qualified.
- Then update existing private plugin with actual verified endpoint, auth mode and
  scopes; separate public directory review from deployment.

Unit tests cover JWT audience/type/scope/expiry and transport dispatch fences.
They do not establish real OAuth consent, database isolation, computer,
workflow execution, live MCP SDK or production scale. The SDK 1.29.0 in-process transport test
covers initialize/list/call with mocked authorization and capability bindings.
