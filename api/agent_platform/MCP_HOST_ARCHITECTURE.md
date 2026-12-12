# Universal MCP host architecture

Finite workflow approval wait increment (2026-12-05): an immutable phase may reference an exact existing MCP action ID in its originating conversation. The Hatchet executor checks the owner-bound encrypted receipt before inference/compute, persists a bounded wait using existing timed-wake and recovery leases, and resumes only after a provider response is recorded. It never approves or repeats the action. Expired, cancelled, uncertain, rejected and missing receipts block the phase. The feature is gated separately; recurring/event-generated plans and deterministic chains are excluded. No new sandbox or database migration. CI and successful end-to-end wake qualification remain pending.

Conversation-bound MCP receipt increment (2026-12-05): The authenticated first-party chat binds newly prepared actions to its conversation in the encrypted approval payload. A selected interactive account/tool catalog exposes `get_mcp_action_status` to read only the exact original conversation's owner-scoped receipt state. This does not grant execution, expose remote payloads, or resume automatically; it supports a subsequent user turn. Existing unbound approvals remain in Connected Apps. The existing owner-checked history and workflow-results polling responses now also carry a separate minimal action status projection; the web transcript deduplicates by action ID and replaces status in the originating conversation. This delivers status without model inference or checkpoint mutation. Automatic agent resumption and workflow pause/resume remain pending; no additional database migration. CI pending.

Interactive MCP forms increment (2026-12-05): `mcp_interactive.py` implements manual modern SDK multi-round-trip tool calls through the existing exact user-approved action ledger. Independently reviewed `interactive_action_tools` must be a subset of `approval_tools`; the separate interactive feature gate and all original approval/OAuth/egress gates apply. Each round is claimed before dispatch. Supported input-required responses are a single bounded form request with opaque nonempty server state and enum-string, boolean or bounded-integer fields. Encrypt the original arguments, exact provider/account/schema/description, question and opaque state; rotate the approval digest atomically and retain the original expiry. Only the question is exposed to the user approval UI, never the state. Send exact user-entered selections via the underlying SDK session with same tool and original arguments. No automatic SDK retry, model-generated answers, or permission widening. Max three questions within 15 minutes. URL/free-text/credential forms, direct legacy callbacks, sampling/roots and task extensions are not supported. Cancellation is local and does not undo earlier remote effects. No additional DB migration beyond the existing approval ledger; production activation, real-provider acceptance, native Android and chat/workflow continuation remain pending.

Durable connector grants increment (2026-12-05): `mcp_durable_grants.py` adds explicit expiring, owner-bound access for unstarted finite native MCP workflows, with frozen plan digest and selected exact scheduled-read tool IDs. The user reviews the plan and account scopes in workflow details, then authorizes a 1–720 hour grant. Approval fences the existing executor, preventing a race with an already-started phase. Each wake checks the grant and live active identity instead of relying on an open browser session; current account, provider, OAuth scopes and scheduled tool policy are rechecked by the broker. Expiry, revocation or a disabled grant gate fail closed; revocation requests workflow cancellation. Ordinary workflows retain original session-based authority. No automatic renewal, recurring or event-parent grants, unattended writes, initial attachments/workspace or computer. Manual conversation-DB migration and production qualification remain required.

Exact MCP action approval increment (2026-12-05): `mcp_actions.py` and a dedicated manual migration store encrypted, exact action drafts with an owner-bound digest and one-shot execution fence. A reviewed modern provider may declare `approval_tools` as exact tool names mapped to required OAuth scopes; these must be disjoint from reviewed reads and scheduled tools. The interactive catalog only discovers, describes and prepares actions. The existing browser session/CSRF-checked Connected Apps panel displays exact arguments and separately approves or rejects. The service claims once, rechecks authorization, provider identity, schema and arguments, and invokes the same MCP broker. A completed receipt confirms provider response, not verified external effect. Uncertain executions are never blindly replayed. Feature gated and not live-qualified. No unattended grants, MRTR/elicitation continuation, Android UI, or automatic retention cleanup yet. See the change record and tests for details.

The follow-up adds modern SDK exact, operator-reviewed resource URI and argument-free prompt grants via the same encrypted OAuth account manager. Interactive selected accounts may discover/read these with separate `discover_mcp_context` and `read_mcp_context` tools, using existing per-run quotas and live reauthorization; no wildcard URI, provider-directed network fetch, prompt execution, scheduled context access, or implicit tool authority. Only bounded text results are accepted and remote prompt roles discarded. Legacy/Operly tool paths unchanged. The synthetic SDK test now uses an explicit localhost Host allowlist with rebinding protection retained. CI/live qualification pending.

**2026-12-05 — DragonZpyder API first.** Operly and every other provider are optional consumers or suppliers. This is a roadmap plus the first implemented compatibility increment, not a claim of complete MCP conformance.

## Standards baseline

- [MCP 2026-07-28 specification](https://modelcontextprotocol.io/specification/2026-07-28): stateless protocol, negotiated version/features, multi-round-trip requests, subscriptions/listen, formal extensions.
- [MCP 2025-11-25 specification](https://modelcontextprotocol.io/specification/2025-11-25): maintain handshake-era compatibility, including older servers.
- [Official Python SDK](https://github.com/modelcontextprotocol/python-sdk/releases): v2.3.0 (2026-10-02) is the exact initial modern qualification target. The SDK's v2 transition changes Python type attributes, HTTP transport and callback lifecycle. Do not replace the existing adapter dependencies in production without integration tests.
- [Official SDK protocol negotiation](https://py.sdk.modelcontextprotocol.io/protocol-versions/), [subscriptions](https://py.sdk.modelcontextprotocol.io/client/subscriptions/), [transports](https://py.sdk.modelcontextprotocol.io/client/transports/), [migration](https://py.sdk.modelcontextprotocol.io/migration/).
- [MCP Tasks extension](https://modelcontextprotocol.github.io/ext-tasks/specification/2026-07-28/tasks.html): optional remote asynchronous operation protocol, not a replacement for Hatchet. Never assume an SDK release implements every extension.
- [MCP Apps](https://github.com/modelcontextprotocol/ext-apps) and [MCP authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization): optional features with separate host security policies.

## One host, several protocol adapters

    Chat / API / scheduled workflow / agent phase
                     |
       capability hub + existing MCP run catalog
                     |
        owner grants, policy, approvals, budgets
                     |
      mcp_broker.py (stable tool/receipt contract)
                     |
       mcp_host.py (SDK version/feature boundary)
          /                          \
    legacy adapter              official SDK 2.x
          \                          /
        reviewed transport + account credentials
                     |
          provider-independent MCP endpoint

Existing modules remain authoritative:
- mcp_connections.py and mcp_connection_http.py: reviewed endpoint, per-account OAuth lifecycle, PKCE, encrypted credential store, refresh and revocation.
- mcp_managed_catalog.py: selected account IDs, current live reauthorization, operation quotas, redacted receipts.
- mcp_broker.py: exact capability identity, schema digest, argument validation and invocation receipt.
- capability_hub.py and harness.py: per-run binding, progressive discovery; no global cache of authenticated tools.
- native_workflows.py / Hatchet: durable execution, cancellation, checkpoint/recovery and budgets.
- workflow_chains.py: reviewed deterministic action execution, not a second protocol engine.
- Event foundation (PR #282, not assumed merged): generic typed events and subscriptions, transactional publication and existing workflow dispatch.

Neither a provider's advertised capabilities nor readOnlyHint/idempotentHint annotations grant permission. No credential may enter a model prompt, application artifact, checkpoint, Hatchet input or browser-readable debug state.

## Current increment

Reviewed provider manifests support `sdk_mode=legacy_adapter` (default) or `sdk_mode=sdk_auto`. The latter requires existing authorization gates, `DRAGONZPYDER_MCP_SDK_AUTO_ENABLED=1`, qualified egress, and installed `mcp==2.3.0`. It uses the official SDK and its negotiation across compatible legacy and modern revisions. Existing SDK adapter remains the default with unchanged requirements; there is no automatic downgrade after an attempted tool execution, and no blanket dependency upgrade.

The current backend supports reviewed read-tool discovery/invocation plus the opt-in exact modern resource/prompt reads described above. Modern discovery is bounded to 12 pages/500 discovered entries, exact approved tool IDs, 32 KB input schema, 30-second operation and 512 KB normalized result (SSE event bound also enforced). The SDK handles protocol framing. No automatic continuation, server-triggered sampling/roots/elicitation, unreviewed resource reads, parameterized prompts, rich app/binary content, subscriptions or write operations are enabled by this increment. Unsupported result forms fail explicitly, not as successful receipts. Existing authorization rechecks remain in the managed catalog; review the legacy paths separately rather than declaring them all hardened by the modern adapter.

Authenticated POST `/internal/mcp/connections/{alias}/probe` accepts an exact independently approved read tool name and returns a capability profile. It uses current owner/session/CSRF verification, fresh OAuth grant, the selected SDK and a bounded handshake. Remote instructions and arbitrary metadata are not returned. Advertised and host-enabled features are separate. No endpoint creation is exposed to the model.

A real pinned SDK HTTP client/server conformance job is isolated from the production dependency graph. Run the legacy connection/security tests and modern qualification before rollout. Production deployment must additionally verify the complete dependency set, actual network controls, provider OAuth and real server behavior. Feature gates are not evidence of network isolation.

## Infrastructure backlog (all providers)

| Layer | Required capability | Existing integration | Current state |
|---|---|---|---|
| Transport | Remote Streamable HTTP, version negotiation | mcp_host / broker | Modern source added, qualification pending |
| Transport | Legacy HTTP+SSE for old providers | Existing adapter supports protocol library, host still restricts it | Separate security/compatibility work |
| Transport | Local stdio servers, executable/package/image pinning | Existing sandbox/computer service | Isolated connector runner needed; no subprocess in API |
| Registry | Reviewed provider metadata, versioned manifests, capability inventory and dynamic discovery | Existing provider manifests and per-run catalog | Read-only, bounded; persistent administrative registry and user-submitted review needed |
| Authentication | OAuth PKCE, client metadata/dynamic/pre-registration, refresh, revocation | Existing account manager | Existing reviewed provider implementation; actual provider qualification pending |
| Authentication | API-key/service credential vault, public/no-auth, enterprise managed auth, token exchange/mTLS where supported | Credential and policy boundary | Separate explicit credential types; no arbitrary secret headers |
| Primitives | Tools, input/output schemas, pagination, errors, receipts | Existing broker + modern adapter | Reviewed reads; result schema/content/size coverage needs further qualification |
| Primitives | Resources and templates, prompts and completion | SDK operations | Exact reviewed text resource and fixed prompt grants implemented; templates/completions, scheduled reads and richer content pending |
| Host interactions | Elicitation (form and URL), MRTR resume, approvals | Existing chat and approval surface | Persist encrypted/opaque continuation state, exact operation approval, expiration and cancellation |
| Host interactions | Legacy sampling and roots | Existing model gateway and isolated workspace | Deprecated protocol support only where required; meter sampling, expose only scoped roots, deny by default |
| Async | Tasks extension, remote job handles/progress/cancel | Hatchet and native workflow receipts | Versioned extension adapter; no blind restart of uncertain remote effects |
| Events | Negotiated subscriptions/listen, legacy resource notifications | Existing Hatchet and generic event infrastructure | Connection-scoped listener, revocation/reconnect, replay/dedup; integrate after event PR qualifies |
| Events | Signed webhooks, provider event APIs and polling fallback | Hatchet and existing monitor | Generic event gateway/adapters; MCP capability changes are not arbitrary business events |
| Rich UI | MCP Apps | Existing web and Android | Sandboxed separate origin/iframe, CSP, constrained host bridge, explicit app permissions, no token exposure |
| Content | Images/audio/files/embedded resources | Existing artifact and media runtime | Typed adapters with MIME/size limits, storage and safe rendering; no untrusted HTML execution |
| Safety | Write tools, argument-level approvals, least privilege, idempotency/effect verification | Existing grants/ledger and workflow executor | Explicit action policy and revocable unattended grants required |
| Production | Egress, tenant isolation, quotas, observability, cancellation, backpressure, audits | Existing trusted API/gateway | Verify actual egress proxy/IP/DNS enforcement, disable private-network access, bound payloads before parse; load and security testing |

## Integration contract

Provider review is separate from account consent. The operator (later developer marketplace review) registers endpoint provenance, SDK/transport profile, credential method, independently classified actions and resource scopes, supported events and subscription strategy. Runtime uses an opaque connection ID, exact primitive identity and current schema/version. The model never selects raw endpoint, authorization headers, shell command, tenant, or approval mode.

Any optional handler needs its own protocol compatibility matrix, policy, audit schema, cancellation behavior, and tests. A provider advertising an extension cannot cause the host to load arbitrary code or enable that extension. Support unknown capabilities as metadata for reviewed future adapters, not executable permissions.

Long-lived workflows store only owner-bound connection and capability references, revocable workflow grant and immutable plan; acquire fresh credentials and policy at each wake. An account disconnect or grant revocation prevents future access. A failure after a possible remote mutation is uncertain until reconciled by provider readback or an independent receipt; do not automatically replay.

Event adapters translate approved MCP resource notifications, webhook deliveries, feed observations and polling deltas to a common typed event envelope. Keep tokens and sensitive payloads off Hatchet. Validate signature/owner/source, deduplicate by occurrence, maintain cursor and expiration, and separate subscription traffic from short-lived tool calls. Use Hatchet for scheduling and dispatch, not one permanent LLM or per-user worker. Webhooks and provider event feeds remain essential even when the provider supplies MCP tools.

## Release gates and implementation order

1. Qualify existing legacy path and new official SDK compatibility path on a real synthetic server without cloud credentials.
2. Move to a tested compatible production dependency set (or isolate incompatible SDK runtime behind the same broker contract); preserve first-party chat, Android OAuth, Operly delegation and existing workflow behavior.
3. Implement reviewed resource/prompt primitives and safe rich-result adapters.
4. Implement scoped action policies, exact approval/MRTR continuation and cancellation; add independently revocable unattended grants. Never treat OAuth scope alone as write approval.
5. Qualify subscription listeners, connect the native event gateway, handle provider webhooks and polling, then exercise recurring and asynchronous workflows.
6. Add isolated stdio packaging and optional extension handlers (MCP Apps, Tasks, enterprise auth) after individual conformance/security tests.
7. Connect actual Google Workspace and GitHub providers through this framework. Provider OAuth registration, privacy disclosures, Google verification/app review, provider scopes and live credentials are deliberately deferred until the host is qualified.

Acceptance requires adversarial endpoints (redirects, DNS/IP bypass, oversized data, duplicate/schema changes, malicious instructions, unexpected callbacks), two owners and two providers with identical tool names, credential refresh/revocation, exact approval, retry/cancel/restart handling and verified event-driven cross-provider workflows. No production claim based only on mocked calls or a successful OAuth sign-in.


## Next provider qualification: Google Workspace (2026-12-12)

GitHub production write qualification succeeded with branch, code, tests and open PR. The current reliability pass adds model-facing provider authorization inspection. Use that same account-bound discovery contract for Google; the provider, not DragonZpyder, determines scopes and effective resource access. Existing architecture text describing the original read-only increment is historical, not the current feature inventory.

Official Google Workspace remote MCP services (Streamable HTTP):
- Drive: https://drivemcp.googleapis.com/mcp/v1
- Docs: https://docsmcp.googleapis.com/mcp/v1
- Sheets: https://sheetsmcp.googleapis.com/mcp/v1
- Slides: https://slidesmcp.googleapis.com/mcp/v1
- Gmail: https://gmailmcp.googleapis.com/mcp/v1
- Calendar: https://calendarmcp.googleapis.com/mcp/v1
- People: https://people.googleapis.com/mcp/v1
- Chat: https://chatmcp.googleapis.com/mcp/v1
- Tasks: https://tasksmcp.googleapis.com/mcp/v1

Implementation sequence: qualify Drive read access first, then Docs/Sheets/Slides, Gmail, Calendar/People; Chat/Tasks remain candidates. Register the exact official endpoints in the existing reviewed provider registry and use the existing encrypted account store, registry, broker, and native connection UX. Discover live tools and their actual scope requirements rather than duplicate them in a separate static integration. Do not imply that a Google identity login grants Workspace access.

Prerequisites and observed compatibility gaps:
- A Google Cloud project must enable the chosen product APIs and MCP services, with a multi-user web OAuth client configured for AI-powered agents and the existing DragonZpyder callback registered. Consent-screen, verification and administrator requirements depend on the requested scopes and audience. Personal-mode credentials are not a multi-user deployment.
- Google OAuth authorization and token endpoints may use different provider-owned origins. The existing same-origin issuer rule in mcp_connections.py and mcp_network_boundary.py needs a narrowly pinned provider-specific endpoint policy, not a general cross-origin relaxation. Confirm official discovery, offline refresh, token exchange resource semantics and revocation in a real qualification before registration.
- Google /mcp/v1 can require provider-driven form elicitation for sensitive operations. Reuse the existing interactive action path and qualify Google's actual continuation protocol, including UI, explicit decisions, cancellation and duplicate protection. Do not bypass provider review or introduce blanket per-action approvals for operations the provider permits. The /mcp/v1self fallback exposes a reduced surface and is not full qualification.
- The current connection manager is service-specific. Determine whether Google can support shared account consent across its servers without requesting excess scopes; retain independent service grants and incremental consent where the provider requires them. Never assume a Drive token grants Gmail access.

Acceptance: live account consent, refresh/revoke, service-specific scope reporting, selected resource restrictions where discoverable, read-only inventory, synthetic write-and-readback, provider-required approval/denial/resume, and multi-service orchestration. No credentials, provider registry flag, or production deployment enabled by this record.

Sources: https://developers.google.com/workspace/guides/configure-mcp-servers ; https://developers.google.com/workspace/guides/mcp-server-tools ; https://developers.google.com/workspace/guides/mcp-elicitation .
