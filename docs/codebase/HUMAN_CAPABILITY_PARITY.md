# Human-to-agent capability parity (source audit)

Initial audit: 6ce0c7b6fb86d6af8a38db3af4d5da7c51e5697c; reviewed static route inventory unchanged on rebased 5d42e7e44ad97dc9514979e5296086043fda813e.
This is an inspection, not proof of production behavior. The companion JSON records each
static native Personal, MCP, Identity and external caller HTTP method, exact handler and
source path. A contract test detects new/changed routes missing a reviewed classification.
The classifications are intentionally conservative: partial (some narrower agent path),
gap (no equivalent general typed binding established), human/protocol (no model authority
implied), external contract (operator-configured service principal). They are an audit
inventory only; neither model nor router can use it as an authorization grant. It does
not enumerate dynamically mounted runtime routes, legacy Operly UI routes, client-only
actions or external provider schemas.

## Incremental native conversation coverage

The [current conversation/surface coverage matrix](../native-conversation-coverage.md) documents exact Personal navigation receipts, account appearance preview, bounded natural history recall and file quota as incremental source changes. The route inventory still deliberately records partial/gap classifications for broader lifecycle operations; browser dispatch does not prove rendering. No production acceptance is claimed.

## What is implemented and missing

| Area | Existing authoritative code | Remaining human-to-agent parity |
|---|---|---|
| Chat and recall | `first_party_chat.py`, `user_context.py`: owner-scoped title and consented bounded recent and partial-title user-text recall; this change hydrates checkpoint deltas and returns exact Web deep links | Search across older history and imported archive with explicit opt-in; exact citations, accessible choices for ambiguity; direct in-session navigation event rather than clickable handoff; Android native locator. |
| Tasks and workflows | `native_workflows.py`, `workflow_primitive.py`, `hatchet_cron.py`, `hatchet_library_events.py`: proposal, owner approval, durable run APIs | Same owner-authorized inspect, edit, disable, cancel, retry and run graph in conversational discovery, with verified state/readback. |
| Library and Computer | `artifact_http.py`, `computer.py`: scoped execution and delivery, browser library/editor/revisions | Search/filter metadata, version history, safe deletion/recovery, editor revisions, and authorized session health/reclaim via typed commands. |
| Connected apps and Approvals | `mcp_connection_http.py`, broker and actions: owner-bound discovery, reviewed schema, exact action proposal/approval | App status/readiness, scope review/reconnect, revoke and policy controls; explain permission needed. Consent and approval are user acts, never model tool self-approval. |
| Memory | `memory.py`, `user_context.py`: consented search and bounded recall | Browse, correct, forget, preference confirmations and settings, source attribution; explicit owner authorization. |
| Projects and shared applications | `first_party_chat.py`: owner CRUD, planning, membership, invitations, layout; shared app tools | Typed resource selection and authorized lifecycle, membership and precise edits; never widen membership or visibility. |
| Activity | Owner request telemetry and workflow results in `first_party_chat.py` | Agent-queryable request/goal diagnostics, owner-scoped filtered results; admin diagnostics remain a separate operator authority. |
| Customize and GenUI | `product_appearance.py`, `surfaces/registry.py`: tool and surface contracts, layout/values routes | Progressive discovery in reduced harness; validated surface actions, persistence/undo and equivalent Android/voice result semantics. |
| Settings and account | `identity/login_http.py` and Personal settings routes | Owner profile, locale, notifications, retention management with type-specific consent; auth/sign-out/recovery may remain human controls. |
| Billing | No financial subscription routes/provider contract found in audited native Personal/Identity source; push/event subscriptions are unrelated | Authoritative read, current plan and renewal date; exact quote, confirmation before charge/cancel, idempotent provider mutation and receipt. No model-generated billing state. |
| Integrating a platform | `external_callers.py`, `external_workflows.py`: fixed configured callers/service bearer, scoped tenant/subject and MCP grants. Identity protocol exists, docs admin restricted | Self-service owner-owned integration object, public API/MCP manifest, audience-scoped OAuth/credential binding, revocation and verification. No inbound remote harness MCP server or owner key creation endpoint found. ANTHIRA is a proposed external client, not a verified integration. |

Web local-only UI: menu navigation, composer editing, typing/dictation, clipboard/download,
camera/microphone permission, drag/resize/preview, widget interaction and browser focus are
surface actions, not platform data access. Some can be validated local commands; direct
human actions and standard browser confirmations remain accessible. Android/voice should
achieve equivalent outcomes using native bindings, not receive Web CSS or arbitrary URLs.
No browser-control, billing, grants or credential mutations were exercised in this audit.

## Capability evolution contract

One authoritative operation per resource/action, typed arguments and result/receipt,
owner/tenant scope derived server-side, policy/approval checked at execution, and
surface-specific affordance binding. The existing CapabilityHub is the run-local
authorized registry; surfaces registry binds product/surface/modality but is not itself
an authorization boundary. Existing WorkflowContract supplies effect and persistence
metadata but not universal UI coverage. Register each new human action against the
operation, or document why it is human-only/protocol/external. Lazy search compact
descriptions, describe only relevant reviewed schemas (do not flood greetings); reuse
the same operation across native UI, authorized chat, workflow and MCP when applicable.
Remote gateway credentials must never enter model context. Show a secure handoff to
the user or server-side handle, then verify scope through read-only probe. Missing
authorization remains denied, not an invitation to fallback through arbitrary HTTP.

The initial Web link slice intentionally leaves history consent, owner query and list
authorization intact. Clicking a reviewed, same-origin locator is the user's navigation
action. No automatic navigation, new model-supplied JS, URL opening outside the app,
or claimed success when an unlisted/stale conversation or non-unique message is absent.

## Verified recall repair

The prior raw saver tuple reader missed fresh Deep Agents DeltaChannel messages; actual graph state hydration retrieves them without inference. A disposable PostgreSQL 16.2 saver and metadata fixture verified exact recent and older title-matched owner excerpts after saver restart, current/foreign thread exclusion, no saved-memory entry and consent revocation. A real in-memory saver graph exercised the composite natural request through a scripted user-history tool call, including typed aggregate telemetry; not a live model benchmark. Candidate budget stays bounded: eight recent plus four additional title matches, six-second checkpoint-read window, optional separately bounded local embedding. Coverage is explicitly partial if candidates are unavailable or bounds reached; not an exhaustive searchable index. No raw query, historical text/title, message ID or owner enters the new telemetry boundaries.

Project deletion impact preview and exact confirmation remain human management controls; the native create/list capability cannot delete.


The frontend diagnostic consent and session/ingestion routes are human/protocol only and do not confer agent authority.
