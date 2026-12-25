# Product-neutral intelligence runtime — proposed V4 refinement

**Status:** design review, 2026-12-25. Based on develop at `7b8ee8df8c83aa7b3fd53ac4d6a1cb8461e5f4f0`, the Dec 25 production QA, and the founder's direction. This proposal refines [Universal Harness V4](universal-harness-v4.md) and [platform ownership](platform-ownership.md); it does not change production, approve a deployment, authorize spend, or imply any proposed feature is live. The implementation must preserve the V4 boundaries and existing receipts. The two identity/client-onboarding questions in §10 are proposed defaults pending confirmation.

## 1. Decision and why

DragonZpyder is both a Personal product and the provider of an intelligence infrastructure. Those are distinct logical roles even if they currently run in one repository and deployment. Operly is a business product using the infrastructure; further first-party and third-party products should use the same contracts without adopting the DragonZpyder Personal UI, personal-memory database, conversation APIs, or business rules.

Keep one LangChain/Deep Agents + LangGraph execution harness, one durable Hatchet scheduler, the existing Postgres ledgers/checkpoints and object storage. Share admission, routing, capability invocation, workflow dispatch, receipts, metering, cancellation, recovery and observability. A product supplies its own identity mapping, policy, data and tools. A surface supplies presentation capabilities and may be absent. A user/session is not a tool authorization. A product name or client-supplied surface identifier never grants authority.

**Current gap observed in source and QA:** [build_computer_harness](../api/agent_platform/harness.py) accepts Computer, artifact transfer, MCP, research and workflow bindings, then filters model and execution tool names. Native memory/media/surface/shared-app tools cannot enter by that contract. [runtime.build_agent](../api/agent_platform/runtime.py) selects the reduced versus richer profile, and [foreground_recovery](../api/agent_platform/foreground_recovery.py) even gates media off under computer-only text admission. The [CapabilityHub](../api/agent_platform/capability_hub.py) already supports trusted bindings, schema exposure and workflow contracts, while [workflow_providers](../api/agent_platform/workflow_providers.py) binds Personal-specific capabilities again, with hardcoded Personal product/surface assumptions. [Workspace bridge](../api/agent_platform/workspace_bridge.py) hardcodes the Operly-specific endpoint, eager MCP discovery and independent workspace checkpoint namespace. [Native workflows](../api/agent_platform/native_workflows.py) currently import Personal ownership/conversation helpers and begin with a six-phase bound. These are useful foundations, not evidence for universal product readiness. Dec 25 native memory recall, native GenUI, native shared-app reading and speech failed while Computer and GitHub MCP worked. The source is consistent with the reported capability omission; do not infer that every provider or backend is broken.

### The distinction

```text
Clients:      Personal Web/Android/Voice | Operly Web/POS/agent API | Product X
                        | authenticated, versioned entrypoints |
Products:    Personal data/policy      | Operly tenant policy      | X policy
                    | trusted run context + capability descriptors |
Infrastructure:  execution admission -> common capability registry -> one harness
                      |        model gateway / tools / Computer        |
                      |        plans -> durable Hatchet execution      |
                      |        receipts -> telemetry + billing         |
Storage:           shared infrastructure metadata, isolated by scope;
                   product-owned business or private records stay with product
Surfaces:         negotiated renderer and ephemeral interaction adapter
                  (no surface is valid; a background worker has none)
```

This is a logical separation, not a mandate to create new microservices, databases, queues or workers. Use current infrastructure and existing state owners first.

| Layer | Owns | Must not own |
| --- | --- | --- |
| Shared runtime | scoped run admissions, inference/tools, compute, common artifacts and checkpoints, scheduling, receipt/authz coordination, cost | product-specific permissions/data schemas or UI definitions |
| Product / tenant | business or personal data, identity mapping, roles, subscriptions, tool/event registration, policy and tenant approvals | competing inference harness, scheduler or telemetry collector |
| Surface | renderer versions, client event types, input modality, interaction lifecycle, device/session-local presentation | persistent business authority, cross-product access or a false claim of completed physical effects |
| Provider | its authoritative records, tool implementation, schema versions, effect dispatch/idempotency, authoritative receipt or readback | widening caller grants or registering arbitrary executable code in the API |

## 2. Trusted run context and admission

The same context contract is created at authenticated ingress, propagated through the harness, and recreated at every durable wake from a persisted grant and current authoritative policy. Fields below are logical, not a proposal to accept arbitrary client JSON or immediately replace existing DB columns.

```text
RunContext v1 (server constructed)
    product_id, tenant_id, subject_id, acting_principal_id, principal_kind
    session_id? / service_client_id?, conversation_ref?, objective_id?, run_id
    parent_run_id?, workflow_id?, occurrence_id?, step_id?, attempt_id?
    surface_id?, renderer_versions, modality, surface_session_id?
    approved_capability_grant_ref, policy_version, consent/approval references
    allowed_resource_refs, data_access_scope, budget_reservation_ref
    deadline, cancellation_ref, trace_id, parent_operation_id
```

- Authenticate the caller using existing browser/identity or signed service/MCP pathways; map subjects to stable immutable scoped identifiers using the product's authority. Do not accept asserted product, tenant or user IDs from the LLM or a browser without verification. External service assertions need audience, issuer, expiry, signature/replay and tenant validation.
- Personal ingress uses the Personal adapter; Operly resolves business/workspace roles using its own authority and signs a scoped delegate. A direct Personal session does not create an Operly grant. A service account is distinct from an end-user actor; record who authorized both.
- Namespace **every** record, cache, thread, checkpoint, memory, artifact, approval, execution slot and event by the verified scope. Preserve existing Personal and workspace ID mapping on migration; never conflate identical local IDs in two products/tenants. Do not log credentials or raw policy tokens. Bind the same immutable principal and policy to all child runs; effective permissions and quotas only narrow.
- Admission checks product enrollment, active tenant and subject, permissions, exact approval, budget, cancellation and deadline. Capability binders recheck availability and authority at actual dispatch; discovery and schema selection create no authority. At a wake resolve live revocation and credential references; an expired browser session is not standing consent, and a persisted grant is not perpetual authority.
- Use a versioned, typed common result envelope: request accepted, awaiting consent, response delivered, operation outcome (not dispatched/returned/applied/unknown/failed), verified objective status, artifact receipts and structured errors. Response delivery is independent of task success. A capability can return useful partial work without claiming the objective passed.

**Migration:** add adapters around existing trusted ingress/context and owner-scoped DB paths; dual-read/compatibility where necessary. Do not perform a bulk namespace rewrite or remove current scope checks. Formalize one authorization boundary before routing a second real product through it. Negative tests include forged identities, repeated local IDs under two product/tenant namespaces, revoked role, expired grant, cross-product checkpoint and cross-tenant artifact retrieval.

## 3. One capability registration/resolution contract, not one universal tool list

Evolve the existing CapabilityHub and DurableCapabilityRegistry. Catalogs are tenant/scope constrained and may be cached as **non-secret metadata** by provider/schema version; invocation bindings are short-lived and constructed for a verified run. Do not cache bound credential-bearing tools between users, use raw provider schemas as authorization, or let an external provider label itself safe. The same descriptor is used in foreground chat, workflow proposal/discovery, phase admission, resume, direct API execution and audit. Product and surface adapters contribute capability descriptors at composition; the core does not switch on product names.

```text
CapabilityDescriptor v1
    fully qualified id (product/provider/name + version), label, short description
    typed input schema + digest, output schema + digest, artifact/evidence contract
    source_kind: shared_native | product | surface | connected_provider
    effects: pure | read | local_compute | publish | mutate | external_action
    resource/budget needs, time bounds, idempotency & reconciliation contract
    required grants / policy decision ref / approval class
    contexts: foreground | durable; lifecycle: persistent | live_surface
    modality and renderer constraints (optional); required surface protocol (optional)
    event descriptors (optional, typed and versioned)
    trusted binding factory / reviewed remote adapter reference (server only)
```

An example logical namespace is `personal.memory.search@1`, `operly.crm.customer.lookup@1`, `web.chart.render@1`, `provider.github.repository.read@1`. These are design examples, not currently advertised callable IDs. Product/provider identity comes from verified registration rather than naming alone. Use stable internal IDs and versions; never make the LLM or a schema alias the authority. Distinguish trusted declared effect from a remote schema annotation. Denied or unavailable capabilities emit a typed reason without leaking existence of resources belonging to another tenant.

### Provider integration with minimal friction

1. Register a product/service identity, verified policy/approval adapter and allowed capability provider endpoint(s). First-party Python bindings reuse trusted typed factories; remote products can implement MCP or a versioned signed HTTP adapter. Provide an SDK/manifest fixture generated from already reviewed application routes and schemas; discovery is not approval.
2. Register typed schemas/effect and event definitions; validate identifiers, shape, size, versions and ownership; review writable tools and network origins according to risk. Never map an arbitrary URL/function name/shell string from the model into a remote call. Signed requests, bounded timeouts, scoped tokens, TLS, egress allowlists and SSRF protections stay in existing broker/transport. No provider secret or access token reaches prompts, checkpoint or sandbox.
3. Resolve a capability and bind its current authorization just-in-time. One tool can be used by a user conversation or the durable engine **if** that exact contract supports the execution context and the grant allows it. A read-capable foreground connector is not automatically a scheduled write. Record stable operation IDs, exact schema version/digest and effect receipts. Surface actions require a live session or a declared persistent product operation.
4. Publish a catalog of capabilities with support levels/versions and typed events, not a hardcoded list of product-specific tool names. Permit schema drift detection and controlled upgrade; do not silently reinterpret an already approved plan. Provider revocation removes future eligibility, cancels or blocks affected scheduled steps safely and preserves historical receipts.
5. Run the same contract test pack with a fake provider (two isolated scopes), then an authenticated Operly staging provider, then a new small Product X fixture. Product X requires one new adapter/manifest and **zero edits** to harness, workflow executor or telemetry taxonomy for its own domain operation. It may use model inference without any products/tools registered beyond its authorized runtime scope.

### Model-facing primitives: target a small fixed vocabulary

Use a compact operation discriminant and strict typed arguments, not a giant free-form JSON mega-tool. Each invocation still validates the exact underlying schema. The number of model-visible schemas must not grow with number of registered products, MCP accounts, files or UI widgets. Keep optimized direct existing bindings where they demonstrably improve quality/latency; count and evaluate them.

| Primitive family | Intent / boundary |
| --- | --- |
| `capability` | search/list/describe an authorized descriptor; invoke or prepare/inspect a scoped action using exact ID and arguments; native memory/product state/GenUI helpers/shared apps/media/MCP all use this same registry. Reuse existing MCP and native handlers; preserve provider consent and approval envelopes. |
| `workflow` | discover capabilities/events usable durably, propose/confirm/inspect/cancel/run known plans; same registry, schedules and grants. No separate workflow tool per product. |
| `computer` | authorized isolated Python/shell/structured process execution via a typed union; lease and filesystem are scoped; no arbitrary remote calls. Existing direct Python and shell aliases or built-in native files may remain as optimized bindings over the same contract. |
| `files` | authorized artifact references/import/publish/readback and workspace paths, using existing immutable store and Deep Agents filesystem. Preserve low-latency built-in ls/read/write/edit if warranted; do not duplicate backend. |
| `web` | public search/fetch through existing separate scoped source reader and source grants; retain direct search/fetch aliases if benchmarked. |

Target ~5 **families**, not dogmatic five physical schemas. No independent `memory`, product-name-based or provider-name-based runtime primitive is required. The existing `mcp` primitive can remain as a compatibility alias during rollout; stable underlying operations remain audited. For conversational greeting/freeform work, a short capability family summary or no optional tools is sufficient. Do not synchronously query providers, wake a Computer, scan all memories or call a separate model to select tools on greetings. Bind cheap product/session metadata and check consent locally; discover lazily for actual tasks. In Personal, optional consented retrieval uses a compact bounded lookup when relevant; the data must not be injected wholesale. No intent heuristic can permanently remove an otherwise authorized capability: explicit discovery is always an available escape hatch. If tool execution says unavailable, continue independent work and accurately report the block. Failed Computer availability must only hide Computer-dependent tools; it cannot hide Personal memory, MCP, voice or native presentation.

## 4. Platform and surface separation

Product capability storage is not surface behavior. DragonZpyder Personal memory, projects, files, shared application data, account preferences and connected accounts have an authenticated owner; they are equally applicable to web, mobile, voice and headless API calls if policy permits. Operly has its own business records and policies, with no implied access to Personal records. Memory *implementation/state* is product owned; a common optional memory capability API can be hosted by the shared infrastructure but must bind a product-scoped consented store. No automatic memory across products.

Surface registry already records product, name, supported modality and tools. Extend it to negotiate supported presentation protocol/component versions and session lifecycle. A renderer may propose or apply a typed UI update; it must not grant product-level write authority. Where possible use semantic result objects (table, chart, document, CAD asset, workflow run, approval) with a common schema and alternative renderings. Web can render an editable native chart; Android can render an equivalent native chart or accessible text; headless clients receive typed JSON and files. Generation of a durable application/view model is distinct from showing an overlay on a specific live screen. Renderer acknowledgments are separate from durable state writes and tool effects.

A UI operation has explicit lifecycle:
- **Persisted product state** (e.g., authorized account accent): can be updated in a workflow without any live canvas; clients read the revision on next connect.
- **Persisted renderable view or artifact** (e.g., chart/desk layout for a project): can be produced by a durable run or headless client; surface renders supported representation later. Store a validated schema and data digest; block arbitrary scripts, reject incompatible schema or provide text/download fallback.
- **Live surface interaction** (e.g., open pane, scroll, focus or physically move a device control): may run only against an authenticated currently attached surface that advertises support; stale sessions cannot execute it. If no session exists the plan returns surface-unavailable or a clearly authorized waiting/deferred interaction with expiry. Do not mislabel an offline action as completed or silently replay it on a different device.

Surface loss cannot cancel an unrelated server-side workflow; app-specific interactions are present only when negotiated. Presence is not authorization. Example: “change my theme after two minutes, then back after five minutes” uses actual product preference writes under a durable authorized grant with exact revision checks and timing, not a pretend browser click. A scheduled UI focus animation is live-surface only. User choice and direct manual edits win on conflicting revision; do not override a newer setting without explicitly confirmed policy.

## 5. Durable workflow engine as a shared service

Reuse native workflow/provider registries, exact grant confirmation, PostgreSQL state/receipts, outbox and Hatchet worker. First decouple current Personal imports and scope assumptions through trusted adapters. Keep existing finite/cron/event plans and receipts readable. Only then generalize the plan (bounded versioned graph). The runtime, not the model, owns deterministic dispatch, timers, dependency state, transitions, cancellation and budget fences. Model phases choose bounded decisions and tools; deterministic tool steps validate input/output and effects.

- Immutable plan version/digest with typed trigger, step IDs, exact capability/schema versions, data bindings, artifact/quality acceptance, labels, limits, budget, retry policy, approval nodes and authorization scope. No storing credentials in a plan. Timezone and seconds-level display match actual UTC instants; delays are receipt-relative where declared. Preview/draft must accurately show scheduled and conditional effects. A plan is not activation, and activation isn't successful delivery.
- Event envelopes: producer identity, product/tenant/subject, event ID/type/version, resource and revision refs, committed timestamp, causation/correlation, parent run/occurrence/step/operation refs. Use transactional outbox or authenticated signed event ingress with deduplication and verifier checks. Separate committed business events from HTTP observations; a successful POST is not proof of state change. Product owns domain event truth; don't infer other tenants' actions or retrieve unauthorized payloads.
- Runtime graph: eligible steps start when dependencies are successfully and durably satisfied; branches evaluate a reviewed typed condition (including a bounded model classification with versioned output and independent acceptance), fan-out/fan-in is explicit, capped and budgeted; repeated occurrences have unique IDs, not arbitrary unbounded loops. Record skipped/blocked/missing artifact states. Parallel steps with independent scoped effects may execute concurrently; conflicting writes serialize or use resource revision fences; approval dependencies still gate. Child runs carry parent IDs, not independent schedulers. Respect current six-phase legacy limits until the next version passes tests.
- Retries: only definitive pre-dispatch refusals and safe/idempotent reads, or operations with verified idempotency and reconciliation. Reconcile on timeout/lost receipts; uncertainty blocks further side effects, preserving partial work. Never blindly retry an external send or write, consume unapproved budget, or spawn a replacement run with wider scope.
- Phase/output proof: same exact artifact receipt verification as foreground; verify required file bytes/digest plus task-specific semantic criteria where applicable. Persist partial artifact manifests and operational checkpoint refs, not local temporary paths. On restart, resume only the next ready step. Parent run links to child result and origin conversation/API receipts. Enforce scoped reads and event/loop limits.
- Visual run inspection is a client projection over the durable graph and events, not a separate source of truth. Web and Operly render the same graph model differently; each node exposes queued/running/waiting/approval/completed/blocked/failed/unknown, actual start/end/delay, cost and redacted receipt/evidence. Accessible text equivalent on non-visual surfaces.

Example: Operly “every time a new appointment is confirmed, classify it and generate a schedule; if overbooked, ask staff to approve a reschedule, then after two minutes send the confirmed update” uses Operly's committed event, tenant grants, business provider tools and the shared workflow/telemetry lifecycle. No Personal data, no GUI or Personal account requirement in the execution engine. A future product's unrelated invoice event should use the identical engine with its own approved contracts. Cross-product chains only with explicit independently validated grants for each hop and reference-scoped data sharing, never because two products share a human or infrastructure account.

## 6. First-party telemetry and metering

Extend existing [run telemetry](../api/agent_platform/run_telemetry.py), inference ledger, operation correlation, execution receipts and admin evidence; do not create a competing trace system. Runtime-owned diagnostic events must work for any adapter and any scheduled occurrence, including headless runs. Avoid relying on external provider export for task state. OpenTelemetry can remain a transport/compatibility option, but first-party receipt/usage store is authoritative. Retire Langfuse export only after native diagnostic and cost reconciliation gates are met and owner authorizes config changes. Do not turn off internal tracing together with an exporter.

```text
TelemetryEvent v1
  event_id, version, event_kind, event_time, monotonic_elapsed
  product_id, tenant_scope_ref, actor_scope_ref (opaque)
  trace_id, run_id, parent_run_id, request_id, workflow_id, occurrence_id
  step_id, operation_id, attempt_id, parent_operation_id
  capability_id/version, stage, outcome, sanitized_reason_code
  retryable?, effect_certainty, receipt_ref?, evidence_ref?, schema_digest?
  provider/model, measured token/resource totals, reservation/settlement refs
  latency (queue/readiness/dispatch/model/tool/storage/delivery)
```

Observation and authoritative result are distinct levels. Dedup stable operation+attempt IDs across nested callbacks and retries without flattening true child operations. Event receipts link to the actual source, schema digest, actor scope, affected resource ref and failure taxonomy, not secrets/raw model prompts or other tenant data. Retain first-party structured diagnosis of validation/policy/authz/provider/rate limit/model/transport/computer/artifact/approval/dependency/deadline/reconciliation failures; identify dispatch boundary and what is known or unconfirmed. Sanitize upstream errors. Approval waiting is not failure. Never log private model reasoning, connector credentials, raw input/output, full user records or indiscriminate stack traces in shared operator views. Any privileged troubleshooting access follows explicit tenant policy, audit and bounded retention.

Per-user/product/tenant costs reconcile actual gateway usage and platform resource settlements by authoritative origin, including background jobs with no conversation, child runs and tool providers. Show categories: inference, compute, external tool, storage/egress (when measurable), platform resource accounting, cost unknown. Allocate overhead separately and distinguish billed spend from estimates. A tenant sees its own scope; the operator sees appropriately aggregated health and authorized trace investigation. Verify no double-counting and no cross-tenant traces. Track p50/p95 time-to-first token, time-to-first tool, queue delay, readiness, tool latency, completion and cost per **verified successful task**, not merely inference duration. A message persisted isn't evidence that an external action, media output or workflow completed.

## 7. Computer and infrastructure quality (platform-owned, product-independent)

Keep existing isolation, resource grants, health/readiness and immutable publication contracts. Do not increase resource limits to cover logical race conditions. #435 and #436 are separate draft repairs from QA; merge/qualify them independently of this design, preserve rollback, then use their tests as a regression floor. Computer is lazily woken only when a task needs it; it sleeps when idle. Scope workspaces by tenant/run and artifact/readback manifests; cold start must restore only authorized published artifacts or checkpoints. The user's no-volume design is valid only when files are safely extracted into durable artifact storage. Record distinct resource, process, file, cleanup and uncertain-result receipts. Prohibit raw shell on API host, credential or network escalation via Computer.

Qualify and fix actual worker image with native LibreOffice convert/recalc/render tests, React+TypeScript build/dependency resolution, Chromium/WebGL, audio/video decode plus file readback, and CAD as applicable. Distinguish computer package presence from usable verified workflows. Load test simultaneous jobs using controlled CPU/memory budgets, separate user/workspace markers and known-answer artifacts; verify cancellation, failed dispatch, process cleanup, no orphan slots, resource caps, no artifact loss and safe restart. No provider secrets or customer data in tests.

Infrastructure resilience: confirm recoverable backup and isolated restore for each stateful volume and applicable object metadata/objects; define operator-approved RPO/RTO, restore procedure and routine verification. Existing QA found six Railway volumes without Railway backup/schedule; external backup unverified. No production deletion, limit increase or database consolidation before tested recovery, dependency/queue lag measurements and explicit authorization. Keep durable job/receipt and event state authoritative through failover. Assess workload and billed RAM/CPU, queue lag, idle-sleep, health checks, backpressure, connection pooling and database consolidation **after** backup qualification. Optimize costs with measured comparable workload; avoid adding a new service per provider/product. The December Railway spend-cap risk is separate from application correctness; do not raise cap or perform metered tests without owner authorization.

## 8. Implementation increments and gates

| Order | Pull-request scope / existing code to evolve | Exit evidence |
| --- | --- | --- |
| A | Release #435 and #436 safely; reconcile shared docs, exact deployed SHA, safe rollback. | Offline CI already green; actual cold sleep/wake, signed dispatch and mixed-file success/failure/download and independent storage readback still require verified staging/live qualification. |
| B | Common run context, product adapter, capability descriptor and registration/resolution. Extend `capability_hub.py`, `runtime.py`, trusted ingress; preserve old call profiles and grants, no DB scope rewrite. | Two synthetic products/tenants use same fake-model harness; forged product/surface, cross-scope ID, missing grant, provider drift and revoked user blocked. Product X adds manifest not core changes. |
| C | Unify reduced foreground binding and durable provider registry. Reconnect scoped Personal memory, shared apps, media and native presentation without expanding ambient tool set; reuse broker and existing workflow primitive. | Fresh memory create/recall/correct/revoke, native GenUI on web with equivalent Android/headless result, shared-table readback, TTS artifact decode and no other-product leakage. Simple greeting zero provider calls/Computer wake. Compare p50/p95 and tokens to pinned baseline. |
| D | Product-neutral workflow adapter, exact grants and typed events/lineage first, then versioned DAG with bounded parallelism/conditional steps. Preserve legacy plans and use same registry. | Known-answer deterministic+model phase, cross-step artifacts, event→child exact lineage; elapsed seconds, recurring runs, cancellation/restart/lost acknowledgment/revocation/duplicate event/parallel isolation. Real staging Operly provider read/write only with approved test fixture. |
| E | First-party trace envelope, scoped projections, native receipt/cost reconciliation; retire external export separately. | Each synthetic foreground, workflow, provider, Computer/media, approval and cancellation outcome traceable end-to-end from user to receipt with correct cost and no duplicate operations/cross-tenant exposure; compare failure diagnosis with old admin. |
| F | Worker image, capacity/cost/backup checks and resilience gates. | Real render/build/decoding and restore rehearsals, matched workload metrics and bounded cleanup, no state losses. |
| G | Operly and Product X integration + frontend parity/accessibility. | Consumer SDK/API can run without a Personal UI; equivalent result on Web/Android/headless; authorized tenant tools and event flows; nontechnical user can initiate, understand approval, edit/recover and inspect workflow. Dedicated physical device tests. |

Stages can be developed independently where dependency boundaries allow, but avoid competing runtimes and large speculative rewrites. B/C are the immediate architecture priority; telemetry IDs are part of B so D/E do not bolt them on late. No claim of production readiness merely from CI or a mock. Use synthetic fixtures, exact deployment revisions, real receipt evidence and controlled cost. Require precise before/after on the original failure cases (including long workflow artifact failure and MCP describe-denial), plus matched-model/fixture performance against the old reduced profile. Never regress simple-chat latency through eager connector discovery. Backward-compatible aliases and feature-gated ingress support rollback; no emergency removal of live dependencies.

## 9. What not to do

- Do not restore the old capability-rich profile wholesale, mount every tool, duplicate the harness per product or add product-specific switches to model selection. Do not turn an MCP operation into permission to call every connected app or use the Computer for broker bypass.
- Do not equate persistence with memory permission, surface presence with product login, service authentication with tenant authority, shared infrastructure with shared user data, or response delivered with task completed.
- Do not permit an arbitrary workflow tool without a declared durable execution/effect contract and current grant. Do not treat a successful HTTP request, text answer, model classification or downloaded file name as sufficient independent result verification.
- Do not enable a second telemetry store or new paid deployment solely for the architecture. Do not remove the legacy workflow path or trace exporter until exact migration acceptance/rollback criteria are met.
- Do not hardcode Operly as a special case indefinitely; qualify it first as an adapter for real product authority. Test a second arbitrary product fixture so the core is demonstrably generic.

## 10. Decisions for founder review

The proposed defaults deliberately preserve safety without blocking adapter design. They are not yet policy changes.

1. **Identity and scope:** one stable human identity may link their accounts, but Personal memories/files and each business's permissions remain isolated. Cross-product context sharing is explicit, resource scoped, revocable and audited. Confirm whether the desired experience differs.
2. **Headless product enrollment:** other products may authenticate their own service/tenant and map their end users without forcing each to create or open a Personal account; a product can optionally link identity when the human wants shared context. Confirm whether this is the intended public integration model.
3. **Billing and data boundary:** recommended product/tenant-level budgets with optional per-actor sublimits; authoritative product data remains in its product, infrastructure persists only scoped execution metadata/artifacts. Customer-visible telemetry is scoped to their product/tenant. Decide actual commercial billing/retention separately before public onboarding; these choices must not be wired as product-specific logic in the core.
4. **Surface delivery:** persist settings/views if declared durable; do not replay ephemeral UI commands onto a later device by default. Offer an explicitly authorized deferred interaction with target and expiry only when useful. Confirm if a different UX is intended.

**Immediate next engineering deliverable:** one compatibility adapter and shared descriptor resolution slice, proving Personal and a simulated arbitrary external product run the same foreground and durable admission path, without changing production behavior or adding a service. Then restore missing native capabilities through that contract, not new product branches.
