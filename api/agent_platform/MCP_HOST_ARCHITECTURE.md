# Universal MCP host architecture

MCP resource observation increment (2026-12-05): `mcp_resource_watches.py` provides owner-authenticated POST/GET `/v2/personal/mcp-resource-watches` and DELETE by watch ID. Explicitly choose a reviewed exact resource URI, connected account, 1–24 hour expiry and listen or poll mode. Modern listen uses SDK `client.listen(resource_subscriptions=[uri])`, checks the honored filter, refetches after acknowledgment and on an exact URI notification. Poll mode is explicit, not a silent fallback. Each bounded observation compares a successful text snapshot digest to the prior committed digest; failures leave the baseline intact. Existing Hatchet maintenance leases at most two watches per wake, rechecks original browser session and current account/provider scope, and atomically publishes a typed `mcp.resource.changed` watch ID/revision signal via the existing event outbox. No raw content, token or provider message enters the event. Source revocation cancels unclaimed subscriptions. This is sampled observation with bounded stream windows and reconnect refetch, not uninterrupted or replayable provider notification capture. Apply `20261205_mcp_resource_watches.sql` manually to the personal conversation/event DB, then qualify the SDK, egress, quotas and real listener before enabling `DRAGONZPYDER_MCP_RESOURCE_WATCHES_ENABLED`. Existing event workflows remain one-shot/session-bound. Watch UI, recurring grants, data handoff and full live qualification pending.

Signed external event source increment (2026-12-05): `external_event_ingress.py` adds owner-authenticated registration, one-time source secret, listing and revocation. A publisher sends only a canonical UUID `delivery_id` JSON body to POST `/v2/webhooks/sources/{source_id}` with `X-DZ-Webhook-Timestamp` (Unix seconds, ±300 seconds) and `X-DZ-Webhook-Signature: sha256=<hex>`. Sign the exact bytes `v1:<canonical-source-uuid>:<timestamp>:<raw-body>` using the returned hex secret as ASCII key bytes. Retry with the same delivery UUID and a fresh signed timestamp. A 202 acknowledges ingress, not execution; duplicate IDs never re-fire, including deliveries predating activation. Source identity, event name, owner and permissions are derived server-side. Existing event discovery exposes only active owned sources; draft/confirmation/claim require the exact source_id equality filter. Revocation cancels unclaimed subscriptions. Uses existing Hatchet outbox and session-bound one-shot execution. Apply `20261205_external_event_sources.sql` manually in the personal conversation/event database. Enable only after configured signing root, migration, edge request limits and live qualification. Root rotation invalidates all previous secrets; revoke and recreate affected sources. No GitHub/Shopify-specific webhook adapters, external payload handoff, recurring grants, MCP subscription transport, source UI or automatic retention yet.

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
