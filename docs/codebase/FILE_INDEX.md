# Tracked file inventory

## Reduced Computer image

- [`.github/workflows/cpu-workstation.yml`](../../.github/workflows/cpu-workstation.yml) — Retain all security, persistence and real harness gates; run nine retained application resource probes and Chromium A/B.
- [`apps/sandbox_runner/Dockerfile.namespace`](../../apps/sandbox_runner/Dockerfile.namespace) — Remove Blender and CadQuery installations; retain Build123d, its separately named cadquery-ocp dependency, FreeCAD, OpenSCAD, Manifold3D and all other packages. Require both removed applications absent and retained CAD engines functional.
- [`apps/sandbox_runner/workstation_extended_qualification.mjs`](../../apps/sandbox_runner/workstation_extended_qualification.mjs) — Replace removed application probes with absence checks in the actual guest; keep Build123d, OCP, FreeCAD, mesh and other real execution oracles.
- [`apps/sandbox_runner/workstation_resource_benchmark.mjs`](../../apps/sandbox_runner/workstation_resource_benchmark.mjs) — Remove two unavailable workloads and Blender A/B; retain independent resource/cleanup evidence for all remaining application probes.
- [`apps/sandbox_runner/resource_telemetry.mjs`](../../apps/sandbox_runner/resource_telemetry.mjs) — Remove Blender from the cache advice allowlist; one bounded fixed Chromium range per idle epoch, existing inactivity and isolation gates unchanged. Keep historical process-family compatibility.
- [`apps/sandbox_runner/resource_telemetry.test.mjs`](../../apps/sandbox_runner/resource_telemetry.test.mjs) — Qualify single-target scheduling and failure bounds, explicitly reject removed Blender target.
- [`api/agent_platform/computer_capabilities.py`](../../api/agent_platform/computer_capabilities.py) — Advertise retained CAD engines rather than planning unavailable Blender/CadQuery workloads; no tool authority change.
- [`apps/sandbox_runner/README.md`](../../apps/sandbox_runner/README.md) — Document the reduced image, retained shared CAD dependency and qualification requirements.
- [`docs/codebase/IMPLEMENTATION.md`](../../docs/codebase/IMPLEMENTATION.md) — Describe reduced image, one-target advice and retained independent resource qualification.

## Candidate targeted cache advice and application resource benchmark

- [`.github/workflows/cpu-workstation.yml`](../../.github/workflows/cpu-workstation.yml) — Retain existing image, isolation, extended, persistent and harness gates; run all independent Python-interface probes and fixed warm/post-advice A/B pairs after existing checks, preserving eventual failure.
- [`api/service_telemetry.py`](../../api/service_telemetry.py) — Accept exact backward-compatible signed Computer resource profile and advice schema, active-file/CPU/I/O counters, fixed app families and deferred isolation stage. Reject arbitrary strings and out-of-range values; existing Admin producer evidence exposes the latest snapshots.
- [`api/tests/test_service_telemetry.py`](../../api/tests/test_service_telemetry.py) — Verify legacy and current authenticated health shapes, signed deltas, fixed tool/app names, bounded requested bytes and rejection of private output or unauthorized path fields.
- [`apps/sandbox_runner/Dockerfile.namespace`](../../apps/sandbox_runner/Dockerfile.namespace) — Copy the Debian LibreOffice package config/registry at build time to a fixed image path and check main registry presence; preserve software, credentials and isolation.
- [`apps/sandbox_runner/namespace_backend.mjs`](../../apps/sandbox_runner/namespace_backend.mjs) — Bind only immutable office package configuration read-only and profile actual namespace tool calls via the opt-in observer while preserving process root, cancellation, coordination and receipt semantics.
- [`apps/sandbox_runner/namespace_backend.test.mjs`](../../apps/sandbox_runner/namespace_backend.test.mjs) — Verify read-only specific LibreOffice configuration binding without generic /etc exposure; preserve namespace, authorization and deferred gate regressions.
- [`apps/sandbox_runner/resource_telemetry.mjs`](../../apps/sandbox_runner/resource_telemetry.mjs) — Replace unsupported cgroup writes with fixed Chromium/Blender root-owned read-only bounded advisory ranges, once per target per idle epoch. Add numeric cgroup CPU/I/O/active file and sampled workload resource observations, latest profiles and advice; no command/path disclosure.
- [`apps/sandbox_runner/resource_telemetry.test.mjs`](../../apps/sandbox_runner/resource_telemetry.test.mjs) — Test idle epoch, in-flight and activity fences, threshold, fixed target bounds, failure handling, cgroup counters, telemetry receipt/error transparency and output privacy.
- [`apps/sandbox_runner/server.mjs`](../../apps/sandbox_runner/server.mjs) — Use 90-second quiet period, idle epoch and existing active request/MCP/session fences; keep opt-in defaults and signed resource header ceiling, dropping optional profiles if oversized.
- [`apps/sandbox_runner/workstation_resource_benchmark.mjs`](../../apps/sandbox_runner/workstation_resource_benchmark.mjs) — Use the live-proven Python interface for eleven fixed workload oracles, including actual office PDF text/read-only registry and FreeCAD tolerance, with bounded CI-only failure detail, resource profiles, and two advisory cache A/B modes.
- [`apps/sandbox_runner/README.md`](../../apps/sandbox_runner/README.md) — Record targeted advice, flag defaults, live observations, limited scope and exact-image pending qualification.

## Exact harness-to-Computer qualification

- [`api/tests/test_harness_namespace_e2e.py`](../../api/tests/test_harness_namespace_e2e.py) — Credential-free actual graph, signed transport, namespace and PostgreSQL fixture qualification.

## Computer harness and graphical integration

- [`api/agent_platform/harness_storage.py`](../../api/agent_platform/harness_storage.py) — Separate conversation-local StateBackend, authorized owner-scoped StoreBackend and actual ComputerFilesystem with authenticated async routing.
- [`api/agent_platform/computer_browser_preview.py`](../../api/agent_platform/computer_browser_preview.py) — Render one bounded UTF-8 HTML source as fixed offline Chromium raster, reject navigation and malformed PNG.
- [`api/tests/test_computer_browser_preview.py`](../../api/tests/test_computer_browser_preview.py) — Verify owner authority, source revision, cleanup, PNG structure and publication readback.

## Lean Computer startup and bounded native document dispatch

- [`.github/workflows/cpu-workstation.yml`](../../.github/workflows/cpu-workstation.yml) — Run the full image qualification and an independent fresh container with the exact core startup profile; retain existing extended and persistent qualification.
- [`api/agent_platform/artifacts.py`](../../api/agent_platform/artifacts.py) — Revalidate the bound owner before resource-consuming document render, as well as publication authorization and byte readback.
- [`api/agent_platform/execution_contract.py`](../../api/agent_platform/execution_contract.py) — Derive the requested native text and bounded document tool names from explicit artifact requirements; no workspace mutation authority.
- [`api/agent_platform/first_party_chat.py`](../../api/agent_platform/first_party_chat.py) — Bind only requested native publication tools on ordinary authenticated reduced foreground requests, preserving artifact quota, quality evidence, recovery and attachment-send exclusions.
- [`api/agent_platform/harness.py`](../../api/agent_platform/harness.py) — Admit two trusted native publication families and give precise use guidance; preserve Computer for actual execution, workspace changes and unsupported specifications.
- [`api/tests/test_authoring_skills.py`](../../api/tests/test_authoring_skills.py) — Verify explicit PDF/DOCX/XLSX/PPTX relevance, mixed deliverables, and unrelated or repository requests.
- [`api/tests/test_harness_tool_acceptance.py`](../../api/tests/test_harness_tool_acceptance.py) — Run a real reduced graph using a local actual DOCX renderer without a Computer and verify structural evidence.
- [`apps/sandbox_runner/computer_tool.py`](../../apps/sandbox_runner/computer_tool.py) — Separate costly scientific package smoke imports from core offline qualification while checking system/application Python and shell-descendant network policy; retain full image probe and fail-closed interpreter checks.
- [`apps/sandbox_runner/namespace_backend.mjs`](../../apps/sandbox_runner/namespace_backend.mjs) — Select core probe at normal boot and full in dedicated qualification, record profile, preserve all namespace, browser, persistent disk, cleanup and rollback gates.
- [`apps/sandbox_runner/namespace_backend.test.mjs`](../../apps/sandbox_runner/namespace_backend.test.mjs) — Exercise both startup modes and confirm every mandatory stage fails closed on unconfirmed cleanup.
- [`apps/sandbox_runner/namespace_guest.py`](../../apps/sandbox_runner/namespace_guest.py) — Dispatch tightly bounded fixed core or full probe; preserve the verified PID, UID, namespace and cleanup receipt.
- [`apps/sandbox_runner/test_runtime_expansion.py`](../../apps/sandbox_runner/test_runtime_expansion.py) — Check core probe executes all three interpreter paths without scientific package smoke, full retains imports, and each subprocess failure denies readiness.

Local regression checks passed for the API/renderer/harness and runner unit suites. Exact image CI and production latency/cost verification remain pending. No new replicas, permission widening or sleep-mode changes.

## Low-cost text publication and voice admission

- [`api/agent_platform/execution_contract.py`](../../api/agent_platform/execution_contract.py) — Recognize explicit natural text-file deliverables and expose a scoped relevance predicate for native UTF-8 publication, not workspace edits.
- [`api/agent_platform/first_party_chat.py`](../../api/agent_platform/first_party_chat.py) — Bind the existing authorized native text publication tool for explicit ledger-backed foreground text deliverables; recheck current browser owner, retain ordinary computer and artifact grants.
- [`api/agent_platform/harness.py`](../../api/agent_platform/harness.py) — Admit only the existing create_text_artifact output binding in the reduced profile; instruct direct publication for standalone text and preserve Computer for real workspace work.
- [`api/agent_platform/openrouter_voice.py`](../../api/agent_platform/openrouter_voice.py) — Remove production daily voice-session-start caps by default, preserve staging 3/12 and configurable bounded overrides, active-session concurrency, expiry, authority and accounting.
- [`api/tests/test_authoring_skills.py`](../../api/tests/test_authoring_skills.py) — Cover natural explicit text-file relevance and exclusion of external repository and binary format tasks.
- [`api/tests/test_harness_tool_acceptance.py`](../../api/tests/test_harness_tool_acceptance.py) — Execute real reduced harness graph with synthetic native text publication and no Computer instance.
- [`api/tests/test_openrouter_voice.py`](../../api/tests/test_openrouter_voice.py) — Exercise uncapped production daily admission, positive caps, invalid overrides, staging protection, concurrent-session bounds and persistent closed-session readback in disposable PostgreSQL.


## Operational telemetry and incident evidence — 2026-12-27

- [`api/admin_evidence.py`](../../api/admin_evidence.py) — Expose cross-service producer health, incident candidates, checkpoint gaps and durable exact-trace DAG attempt evidence.
- [`api/agent_platform/computer.py`](../../api/agent_platform/computer.py) — Verify nonce-bound resource snapshot signature against the authenticated Computer receipt and enqueue its health independently.
- [`api/agent_platform/fish_voice_session.py`](../../api/agent_platform/fish_voice_session.py) — Measure ASR turn, observed language metadata, canonical inference, synthesis relay, socket delivery and client scheduling without speech content.
- [`api/agent_platform/native_dag.py`](../../api/agent_platform/native_dag.py) — Correlate DAG waves, claims and exact opaque node-attempt identifiers to the goal without changing scheduling or retries.
- [`api/agent_platform/surfaces/admin.py`](../../api/agent_platform/surfaces/admin.py) — Expose bounded incident and exact trace evidence through existing authorized admin tool; require evidence and qualify unknowns.
- [`api/main.py`](../../api/main.py) — Accept version-compatible authenticated producer health envelopes in the existing internal service trace ingress.
- [`api/observability.py`](../../api/observability.py) — Project reviewed DAG attempt reference and phase sequence onto the canonical service journal.
- [`api/service_telemetry.py`](../../api/service_telemetry.py) — Persist bounded producer epoch health; aggregate unique terminal spans, candidate missing terminals, and durable DAG dependencies and attempt intervals.
- [`api/tests/test_computer_readiness.py`](../../api/tests/test_computer_readiness.py) — Test nonce-bound signed Computer resource snapshot and reject tampering with synthetic receipts.
- [`api/tests/test_native_dag_postgres.py`](../../api/tests/test_native_dag_postgres.py) — Check actual durable DAG attempt projection and dependencies in the disposable PostgreSQL workflow fixture.
- [`api/tests/test_service_telemetry.py`](../../api/tests/test_service_telemetry.py) — Test bounded health metadata, unique measurement IDs, compatible event wire shape and PostgreSQL journal projections.
- [`apps/sandbox_runner/namespace_backend.mjs`](../../apps/sandbox_runner/namespace_backend.mjs) — Record existing namespace startup qualification stages and elapsed time without additional startup work.
- [`apps/sandbox_runner/package.json`](../../apps/sandbox_runner/package.json) — Include process resource telemetry tests in the existing Computer runner unit script.
- [`apps/sandbox_runner/server.mjs`](../../apps/sandbox_runner/server.mjs) — Sample running Computer resources locally and attach independently signed cached snapshot to genuine authenticated responses only.
- [`apps/sandbox_runner/resource_telemetry.mjs`](../../apps/sandbox_runner/resource_telemetry.mjs) — Read bounded proc and cgroup observations, safe process families, idle allocation counts and startup phase diagnostics.
- [`apps/sandbox_runner/resource_telemetry.test.mjs`](../../apps/sandbox_runner/resource_telemetry.test.mjs) — Exercise bounded process family aggregation, cgroup memory breakdown and startup records in synthetic fixtures.
- [`web/backend/telemetry.py`](../../web/backend/telemetry.py) — Publish Web exporter epoch health through existing bounded authenticated ingestion without extra Computer traffic.
- [`web/frontend/src/openrouter-voice.js`](../../web/frontend/src/openrouter-voice.js) — Acknowledge one server-issued audio receipt after Web Audio scheduling, not after confirmed audible playback.


- [`api/service_trace_hooks.py`](../../api/service_trace_hooks.py) — Lazy optional instrumentation for modules reused in SDK-only test/operator runtimes.

## Cross-service qualification follow-up

- [`.github/workflows/dragonzpyder-api.yml`](../../.github/workflows/dragonzpyder-api.yml) — Run service-journal regressions in regular and disposable PostgreSQL CI.
- [`.github/workflows/web.yml`](../../.github/workflows/web.yml) — Run Web edge trace regressions in Web CI.
- [`api/identity/http_bridge.py`](../../api/identity/http_bridge.py) — Allow isolated identity operator runtime without optional OTel installed.
- [`api/tests/test_service_telemetry.py`](../../api/tests/test_service_telemetry.py) — Verify journal SQL in temporary PostgreSQL schema, deduplication, exact goal link and ambiguous owner denial.

## Cross-service trace journal

- [`api/service_telemetry.py`](../../api/service_telemetry.py) — Metadata-only bounded trace queue, authenticated producer validation, seven-day indexed journal and ASGI checkpoints; no payload or authorization changes.
- [`api/admin_evidence.py`](../../api/admin_evidence.py) — Expose bounded exact trace, group and unique owner-linked request/goal evidence with missing-source semantics.
- [`api/admin_records.py`](../../api/admin_records.py) — Prepare additive trace journal alongside existing admin evidence schema.
- [`api/agent_platform/artifacts.py`](../../api/agent_platform/artifacts.py) — Trace create, read, describe and delete boundaries without content or authority changes.
- [`api/agent_platform/computer.py`](../../api/agent_platform/computer.py) — Measure readiness and MCP calls; admit remote runner receipt only after nonce-bound signature validation.
- [`api/agent_platform/first_party_chat.py`](../../api/agent_platform/first_party_chat.py) — Trace conversation DB scope and exact committed request admission; preserve root correlation.
- [`api/agent_platform/hatchet_cron.py`](../../api/agent_platform/hatchet_cron.py) — Observe background cron wake and propagate trusted worker trace.
- [`api/agent_platform/hatchet_library_events.py`](../../api/agent_platform/hatchet_library_events.py) — Observe event dispatch and propagate trusted worker trace.
- [`api/agent_platform/jobs.py`](../../api/agent_platform/jobs.py) — Observe background gateway job dispatch.
- [`api/agent_platform/mcp_managed_catalog.py`](../../api/agent_platform/mcp_managed_catalog.py) — Trace existing catalog discovery, describe and invocation without arguments.
- [`api/agent_platform/native_canary.py`](../../api/agent_platform/native_canary.py) — Trace existing native canary wake.
- [`api/agent_platform/native_dag.py`](../../api/agent_platform/native_dag.py) — Mark caught DAG node failures as failed spans, preserving existing attempt fences.
- [`api/agent_platform/native_workflows.py`](../../api/agent_platform/native_workflows.py) — Observe schedules, serial phases and worker maintenance/wake boundaries; retain scheduling links.
- [`api/agent_platform/openrouter_voice.py`](../../api/agent_platform/openrouter_voice.py) — Link reviewed voice lifecycle checkpoints to canonical request identity.
- [`api/agent_platform/operly_workflow_dispatch.py`](../../api/agent_platform/operly_workflow_dispatch.py) — Observe periodic Operly dispatch boundary, not external execution internals.
- [`api/agent_platform/web_research.py`](../../api/agent_platform/web_research.py) — Observe external research search and fetch boundaries without query or URLs.
- [`api/agent_platform/worker.py`](../../api/agent_platform/worker.py) — Start and stop independent background trace exporter.
- [`api/identity/http_bridge.py`](../../api/identity/http_bridge.py) — Observe restricted identity DB scope without storing credentials or queries.
- [`api/main.py`](../../api/main.py) — Install ASGI journal middleware, additive writer lifecycle, authenticated bounded producer ingestion and admin reads.
- [`api/observability.py`](../../api/observability.py) — Reuse actual OTel IDs for reviewed spans, configurable journal sampling and safe async boundary instrumentation.
- [`api/provider_gateway.py`](../../api/provider_gateway.py) — Use current trusted propagation context instead of arbitrary incoming parent headers.
- [`apps/sandbox_runner/server.mjs`](../../apps/sandbox_runner/server.mjs) — Return nonce-bound signed metadata receipt for authenticated runner calls; record response readiness, not client delivery.
- [`apps/sandbox_runner/trace_export.mjs`](../../apps/sandbox_runner/trace_export.mjs) — Include MCP runner operation in reviewed export categories.
- [`web/frontend/src/admin.jsx`](../../web/frontend/src/admin.jsx) — Add trace search, exact trace navigation and request-linked service observations.
- [`web/main.py`](../../web/main.py) — Install Web edge instrumentation, authenticated private propagation and independent exporter; reject forged parent headers.
- [`web/backend/telemetry.py`](../../web/backend/telemetry.py) — Bounded Web-owned edge and proxy span observations, private HMAC propagation and independent batch exporter.
- [`api/tests/test_service_telemetry.py`](../../api/tests/test_service_telemetry.py) — Synthetic tests of trace identity, metadata validation, parent proof, and ASGI streaming lifecycle.
- [`web/tests/test_service_telemetry.py`](../../web/tests/test_service_telemetry.py) — Synthetic test of Web-generated trace, signed handoff, and streaming observations.

## Foreground request lifecycle observation

- [`api/main.py`](../../api/main.py) — At exact foreground Personal chat/stream API entry, initialize optional privacy-minimal in-memory trace before route parsing; no request data, new network write or unauthorized durable trace.
- [`api/agent_platform/request_trace.py`](../../api/agent_platform/request_trace.py) — Add fixed lifecycle stages and fail-open duration recorder using existing monotonic collector and reviewed metadata projection; reuse existing event schema, limits and journal.
- [`api/agent_platform/first_party_chat.py`](../../api/agent_platform/first_party_chat.py) — Transfer early collector through authentication and foreground admission into existing owner-bound journal; measure preflight, ledger reservation, journal initialization, persistence and server response readiness. Accept bounded ordered optional browser first-event/result-available metrics in existing authenticated idempotent delivery receipt.
- [`api/admin_evidence.py`](../../api/admin_evidence.py) — Project two reviewed numeric client delivery checkpoints by existing exact unique request/owner scope; structured stages reuse shared allowlist. Older clients remain unknown.
- [`api/tests/test_first_party_request_ledger.py`](../../api/tests/test_first_party_request_ledger.py) — Exercise early admitted trace order and durations, no replay, owner-scoped delivery and invalid timing order with synthetic fixtures.
- [`api/tests/test_request_trace.py`](../../api/tests/test_request_trace.py) — Exercise monotonic lifecycle offsets, fixed stage privacy and fail-open recording without paid provider calls.
- [`api/tests/test_admin_evidence.py`](../../api/tests/test_admin_evidence.py) — Extend disposable PostgreSQL client timing projection fixture to assert first event and result receipt; live DB verification pending.
- [`web/frontend/src/workspace-controller.js`](../../web/frontend/src/workspace-controller.js) — Measure first adapter event and returned result on the same client monotonic clock as existing first delta and apply receipt; no extra network call or permission change.
- [`web/frontend/src/admin.jsx`](../../web/frontend/src/admin.jsx) — Add explicit per-attempt lifecycle coverage and separately displayed client-relative events, unknown for missing coverage; do not infer delivery or causality from server response readiness.

## Optional frontend session diagnostics

- [`api/agent_platform/frontend_diagnostics.py`](../../api/agent_platform/frontend_diagnostics.py) — Authenticate Personal owner and CSRF through existing resolver; default-off, server-issued sessions, typed metadata, bounded transactional admission and revocation, exact owner-linkage, existing worker retention.
- [`api/agent_platform/migrations/20261226_frontend_diagnostics.sql`](../../api/agent_platform/migrations/20261226_frontend_diagnostics.sql) — Manual additive conversation DB tables with strict enum/size constraints, scoped foreign key and bounded retention indexes; not applied.
- [`api/tests/test_frontend_diagnostics.py`](../../api/tests/test_frontend_diagnostics.py) — Synthetic API redaction/authorization, disposable PostgreSQL owner isolation, deduplication, request linkage, consent and retention; local two tests passed, PG CI pending.
- [`web/frontend/src/frontend-diagnostics.js`](../../web/frontend/src/frontend-diagnostics.js) — Client-side fixed-enum boot, render, navigation, HTTP result, error, pagehide events; server consent/session, bounded batches, no user content or URL capture.
- [`web/frontend/src/DiagnosticConsent.jsx`](../../web/frontend/src/DiagnosticConsent.jsx) — Native profile settings consent control; default unavailable, explicit toggle, revoke removes stored observations, readback required; no new tracking before consent.
- [`web/frontend/tests/frontend-diagnostics.spec.js`](../../web/frontend/tests/frontend-diagnostics.spec.js) — Mock browser opt-in/decline, reload, navigation, allowlisted failure, pagehide, responsive Admin timeline and exact request link.
- [`docs/frontend-session-diagnostics.md`](../../docs/frontend-session-diagnostics.md) — Privacy, operational limits, verification and rollback contract.


## Native platform capabilities

- [`docs/native-conversation-coverage.md`](../../docs/native-conversation-coverage.md) — Native conversation role/surface coverage and remaining action acceptance gates.

- [`api/agent_platform/personal_inventory.py`](../../api/agent_platform/personal_inventory.py) — Read-only task source metadata, per-source availability and conservative native inventory intent.

- [`api/agent_platform/capability_overview.py`](../../api/agent_platform/capability_overview.py) — Owner-scoped current capability configuration and consent overview, no provider probe or grant.
- [`api/agent_platform/platform_capabilities.py`](../../api/agent_platform/platform_capabilities.py) — Run-local typed native platform discovery/invocation, exact current authority and verified receipts.
- [`api/tests/test_project_deletion.py`](../../api/tests/test_project_deletion.py) — Owner-scoped deletion preview and authoritative transactional preservation tests.
- [`api/agent_platform/personal_projects.py`](../../api/agent_platform/personal_projects.py) — Shared owner-scoped Projects store, request identity and explicit naming intent.

## Reviewed human-to-agent capability parity

- [`docs/codebase/HUMAN_CAPABILITY_PARITY.json`](../../docs/codebase/HUMAN_CAPABILITY_PARITY.json) — Static exact route inventory with conservative reviewed parity dispositions.
- [`docs/codebase/HUMAN_CAPABILITY_PARITY.md`](../../docs/codebase/HUMAN_CAPABILITY_PARITY.md) — Source audit, boundaries and operation coverage contract.

## Structured request trace preview

- [`api/agent_platform/request_trace.py`](../../api/agent_platform/request_trace.py) — Bounded redacted semantic events, actual trace/span context and opaque operation/callback references.
- [`api/agent_platform/migrations/20261226_request_trace.sql`](../../api/agent_platform/migrations/20261226_request_trace.sql) — Manual append-only event ledger, scoped lookup and retention index.
- [`api/tests/test_request_trace.py`](../../api/tests/test_request_trace.py) — Provider-free graph, privacy, retry identity and disposable PostgreSQL trace qualification.
- [`docs/first-party-structured-trace.md`](../../docs/first-party-structured-trace.md) — Trace contract, opt-in rollout, retention and future product-neutral coverage.

## Native DAG preview

- [`api/agent_platform/native_dag.py`](../../api/agent_platform/native_dag.py) — Dependency-ready pure-tool node claims, receipts, retry and cancellation fences.
- [`api/agent_platform/migrations/20261225_native_dag.sql`](../../api/agent_platform/migrations/20261225_native_dag.sql) — Additive node and attempt ledger.
- [`api/agent_platform/migrations/20261226_native_dag_execution_intervals.sql`](../../api/agent_platform/migrations/20261226_native_dag_execution_intervals.sql) — Additive nullable measured execution interval evidence separate from lease times.
- [`api/tests/test_native_dag_postgres.py`](../../api/tests/test_native_dag_postgres.py) — Real PostgreSQL and ASGI concurrent fork/join, branch and lifecycle acceptance.
- [`docs/native-dag-preview.md`](../../docs/native-dag-preview.md) — Preview contract, rollout fence, limitations and generalized executor roadmap.

## Computer cold-start readiness regression

- [`api/tests/test_computer_readiness.py`](../../api/tests/test_computer_readiness.py) — Offline namespace wake, dispatch fence, timeout/revocation, and readiness telemetry regressions.

## Exact Computer publication receipt regression

- [`api/tests/test_exact_publication_receipts.py`](../../api/tests/test_exact_publication_receipts.py) — Current-turn exact-target publication, mixed-result failure, readback receipt shape and history boundaries.

## Native HTTP event observation additions

- [`api/agent_platform/native_api_events.py`](../../api/agent_platform/native_api_events.py) — Mounted route catalogue and derived discovery metadata, trusted HTTP observation, confirmed classified metadata projection and conditional existing outbox insertion.
- [`api/tests/test_native_api_events.py`](../../api/tests/test_native_api_events.py) — Synthetic automatic-route, authorization, response, context authorization and failure-isolation tests.

## Universal Personal workflow additions

- [`api/agent_platform/workflow_primitive.py`](../../api/agent_platform/workflow_primitive.py) — Single reduced Personal workflow control, capability/event discovery and exact returned event counts.
- [`api/agent_platform/workflow_state.py`](../../api/agent_platform/workflow_state.py) — Reviewed owner-bound resource count observations for durable conditions.

## PR 410 incident remediation additions

| File | Purpose | Evidence |
| --- | --- | --- |
| [`api/agent_platform/artifact_content_review.py`](../../api/agent_platform/artifact_content_review.py) | Independent reviewer tools and digest-bound artifact assessment and reconciliation. | CI qualification pending |
| [`api/agent_platform/artifact_corrections.py`](../../api/agent_platform/artifact_corrections.py) | Verifier-issued native and Office correction plans, immutable candidate publication. | CI qualification pending |
| [`api/agent_platform/migrations/20261215_artifact_content_reviews.sql`](../../api/agent_platform/migrations/20261215_artifact_content_reviews.sql) | Owner-scoped artifact content review receipts schema. | CI qualification pending |
| [`api/agent_platform/migrations/20261215_artifact_correction_plans.sql`](../../api/agent_platform/migrations/20261215_artifact_correction_plans.sql) | Durable encrypted artifact correction plans and candidate identity. | CI qualification pending |
| [`api/agent_platform/migrations/20261215_research_evidence.sql`](../../api/agent_platform/migrations/20261215_research_evidence.sql) | Owner, conversation and request-scoped research evidence storage. | CI qualification pending |
| [`api/agent_platform/migrations/20261216_research_answer_reviews.sql`](../../api/agent_platform/migrations/20261216_research_answer_reviews.sql) | Durable answer review receipts for exact objective recovery. | CI qualification pending |
| [`api/agent_platform/observed_limits.py`](../../api/agent_platform/observed_limits.py) | Runtime observation of configured and consumed execution limits. | CI qualification pending |
| [`api/agent_platform/office_layout_repair.py`](../../api/agent_platform/office_layout_repair.py) | Bounded content-preserving Office layout repair. | CI qualification pending |
| [`api/agent_platform/pdf_layout_repair.py`](../../api/agent_platform/pdf_layout_repair.py) | Conservative PDF page crop repair. | CI qualification pending |
| [`api/agent_platform/research_claim_review.py`](../../api/agent_platform/research_claim_review.py) | Exact-claim inventory validation and disposition coverage. | CI qualification pending |
| [`api/agent_platform/research_evidence_store.py`](../../api/agent_platform/research_evidence_store.py) | Fenced durable source and answer review persistence and recovery. | CI qualification pending |
| [`api/tests/test_incident_claim_inventory.py`](../../api/tests/test_incident_claim_inventory.py) | Regression cases for supported, contradictory and unresolved research claims. | CI qualification pending |
| [`api/tests/test_incident_completion.py`](../../api/tests/test_incident_completion.py) | Regression contracts for durable evidence, correction plans and telemetry limits. | CI qualification pending |

| Added path | Responsibility | Evidence |
| --- | --- | --- |
| [`PersonalMemoryContractTest.java`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/PersonalMemoryContractTest.java) | Verify native memory consent and exact review and readback contracts. | Android instrumentation qualification pending |
| [`TaskWorkspaceProfilesTest.java`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/TaskWorkspaceProfilesTest.java) | Verify native adaptive workspace profile selection. | Android instrumentation qualification pending |
| [`TaskWorkspaceProfiles.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/TaskWorkspaceProfiles.java) | Validated native task-workspace profiles and preferences. | Android qualification pending |
| [`workspace_pdf_preview.py`](../../api/agent_platform/workspace_pdf_preview.py) | Bound and store a provider-native PDF export as an internal same-run review artifact. | CI/live qualification pending |
| [`document_templates.py`](../../api/agent_platform/document_templates.py) | Define versioned server-owned professional template profiles and authoring skill discovery without accepting executable template paths. | CI/live qualification pending |
| [`office_visual_render.py`](../../api/agent_platform/office_visual_render.py) | Preflight Office packages in the isolated task environment and render bounded actual pages with a fresh LibreOffice profile. | CI/live qualification pending |
| [`workspace_authoring.py`](../../api/agent_platform/workspace_authoring.py) | Generate native styled Workspace content, charts and cards; enforce ordered batch bounds and structured formula admission. | CI/live qualification pending |
| [`workspace_local_formula.py`](../../api/agent_platform/workspace_local_formula.py) | Independently evaluate a bounded local workbook formula grammar and cross-sheet dependency graph. | Targeted smoke test; full CI pending |
| [`workspace_document_review.py`](../../api/agent_platform/workspace_document_review.py) | Source-bound bounded visual review, persisted media receipts, content-preserving layout repair and verified version publication. | CI/live qualification pending |
| [`workspace_cell_checks.py`](../../api/agent_platform/workspace_cell_checks.py) | Compare expected numeric values and formula identities with provider-calculated cells without evaluating remote expressions. | CI/live qualification pending |
| [`workspace_forecast.py`](../../api/agent_platform/workspace_forecast.py) | Build an editable scenario forecast with an independent numerical recurrence and dashboard assertions. | CI/live qualification pending |
| [`workspace_formula_security.py`](../../api/agent_platform/workspace_formula_security.py) | Restrict structured spreadsheet formulas to approved local functions and distinguish literal strings from formulas. | CI/live qualification pending |
| [`workspace_quality.py`](../../api/agent_platform/workspace_quality.py) | Validate native structures, planned content, bounded readbacks, formula errors and slide geometry without claiming pixel approval. | CI/live qualification pending |
| [`test_office_visual_render.py`](../../api/tests/test_office_visual_render.py) | Exercise hostile-package rejection and actual DOCX/XLSX/PPTX raster conversion using trusted offline fixtures. | CI/live qualification pending |
| [`test_workspace_quality.py`](../../api/tests/test_workspace_quality.py) | Exercise structural validation, provider resource envelopes, calculation assertions and structured formula safety. | CI/live qualification pending |
| [`workspace-authoring-qualification.md`](../../docs/workspace-authoring-qualification.md) | Native Workspace authoring acceptance and release evidence. | CI/live qualification pending |
| [`api/tests/test_execution_journal_revision.py`](../../api/tests/test_execution_journal_revision.py) | Dependency-light revision validation, migration and lost-ack regression. | Local focused checks; full CI pending |
| [`api/admin_metrics.py`](../../api/admin_metrics.py) | Bounded token attribution and MCP inventory; preserves unavailable data. | Qualification pending |
| [`api/admin_records.py`](../../api/admin_records.py) | Sanitized HTTP error journal and actor-scoped investigation archive. | Qualification pending |
| [`api/agent_platform/admin_assistant.py`](../../api/agent_platform/admin_assistant.py) | Metered read-only administrator investigations and evidence receipts. | Qualification pending |
| [`api/agent_platform/client_clock.py`](../../api/agent_platform/client_clock.py) | Validated device timezone and deterministic local-to-UTC resolution. | Qualification pending |
| [`api/agent_platform/surfaces/admin.py`](../../api/agent_platform/surfaces/admin.py) | Privileged admin-only read capability binding and bounded evidence. | Qualification pending |
| [`web/frontend/tests/admin-usability.spec.js`](../../web/frontend/tests/admin-usability.spec.js) | Admin command-center usability, error group drill-down and checkpoint UI regressions. | Qualification pending |
| [`ProjectPlanningContract.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/ProjectPlanningContract.java) | Native project planning and readback validation. | Android CI pending |
| [`ProjectPlanningContractTest.java`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/ProjectPlanningContractTest.java) | Project planning revision and exact receipt regressions. | Android CI pending |
| [`test_project_planning_postgres.py`](../../api/tests/test_project_planning_postgres.py) | Disposable PostgreSQL project-plan owner isolation, concurrency, reconnect and cascade tests. | Integrated CI pending |
| [`personal_execution_strategy.py`](../../api/agent_platform/personal_execution_strategy.py) | Explicit product-level reviewed model selection policy. | Synthetic regressions and live qualification pending |
| [`test_personal_execution_strategy.py`](../../api/tests/test_personal_execution_strategy.py) | Comparative evidence, opt-in and allowlist fixtures. | Regression execution pending |
| [`semantic_memory.py`](../../api/agent_platform/semantic_memory.py) | Bounded local embedding/lexical recall over authoritative memories. | Model provisioning and qualification pending |
| [`test_semantic_memory.py`](../../api/tests/test_semantic_memory.py) | Synthetic vector validation, consent filtering and fallback. | Regression execution pending |
| [`requirements-semantic-memory.txt`](../../api/requirements-semantic-memory.txt) | Optional local model dependencies. | Optional image build pending |
| [`project_planning.py`](../../api/agent_platform/project_planning.py) | Canonical project planning metadata, owner/revision and dependency graph checks. | Regression execution pending |
| [`ProjectPlanning.jsx`](../../web/frontend/src/ProjectPlanning.jsx) | Web project planning form and revision readback. | Browser qualification pending |
| [`test_project_planning.py`](../../api/tests/test_project_planning.py) | Synthetic cycle, ownership and revision fixtures. | Regression execution pending |
| [`NativeMcpReadContract.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/NativeMcpReadContract.java) | Android bounded reviewed MCP read inventory, schema and receipt validation. | Instrumentation pending |
| [`NativeMcpReadContractTest.java`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/NativeMcpReadContractTest.java) | Read-only policy, duplicate rejection and exact receipt tests. | Instrumentation pending |
| [`MCP_EGRESS_QUALIFICATION.md`](../../api/agent_platform/MCP_EGRESS_QUALIFICATION.md) | External MCP network boundary design and independent staging acceptance criteria. | Design only |
| [`mcp_network_boundary.py`](../../api/agent_platform/mcp_network_boundary.py) | Single opt-in provider-independent namespace boundary; exact OAuth and signed grants, both SDK generations. | CI/live qualification pending |
| [`test_mcp_github_boundary.py`](../../api/tests/test_mcp_github_boundary.py) | Offline DNS, grant, transport and gate regressions. | CI pending |
| [`mcp_github_boundary_live.py`](../../api/tests/mcp_github_boundary_live.py) | Credential-free live OAuth discovery through actual production transport. | Railway smoke pending |
| [`mcp_egress_railway_probe.py`](../../api/tests/mcp_egress_railway_probe.py) | One-shot Railway staging namespace and Unix socket relay feasibility probe; no credentials. | Pending live test |
| [`Dockerfile.mcp-egress-probe`](../../api/tests/Dockerfile.mcp-egress-probe) | Minimal image for disposable staging probe, not an application service. | Pending build |
| [`mcp_egress_authenticated_ci.py`](../../api/tests/mcp_egress_authenticated_ci.py) | Real GitHub metadata and restricted catalog reads; Microsoft Learn complete receipt, content and display-bound verification. | CI pending; not user OAuth |
| [`mcp_egress_ci_fixture.py`](../../api/tests/mcp_egress_ci_fixture.py) | Disposable CI canaries and pinned allowlisted HTTPS relay; not production proxy. | CI pending |
| [`mcp_egress_linux_canary.sh`](../../api/tests/mcp_egress_linux_canary.sh) | Linux namespace IPv4/IPv6 denial, enabled-provider reads and disabled Consensus admission. | CI pending |
| [`mcp_egress_probe.py`](../../api/agent_platform/mcp_egress_probe.py) | Operator-only controlled TCP canary probe; never certifies firewall enforcement. | Offline tests |
| [`test_mcp_egress_probe.py`](../../api/tests/test_mcp_egress_probe.py) | No-network tests for canary validation and inconclusive denial semantics. | CI pending |
| [`docs/codebase/LATEST_FINDINGS.md`](../../docs/codebase/LATEST_FINDINGS.md) | Dated engineering findings, observed failures and next capability-layer acceptance priorities. | Assessment; not runtime verification |
| [`schema_operator_test_manual.sql`](../../api/identity/schema_operator_test_manual.sql) | Explicit operator-only expiring Personal test identities, bounded provisioning, reserved identifiers and restrictive runtime RLS. | Reviewed |
| [`test_identity_operator_test_postgres.py`](../../api/tests/test_identity_operator_test_postgres.py) | Disposable real PostgreSQL login/CSRF/expiry/least-privilege tests preserving imported-user activation fences. | Reviewed |
| [`production_acceptance_probe.ts`](../../scripts/production_acceptance_probe.ts) | Private normal-auth production HTTP probe with fixed test cases, durable request readback and logout. | Reviewed |

Baseline: [`d38aa819af869c3b4f5d979939441b711324d3e5`](https://github.com/AaryanK/DragonZpyder/tree/d38aa819af869c3b4f5d979939441b711324d3e5) (develop, 2026-11-26). 427 pre-existing tracked files across 29 file-containing directories. All paths were enumerated from the complete Git tree. **Reviewed** means source or entrypoint inspected for the summary; **Indexed** means path-based navigation only, not a verified behavior claim. This is not a live deployment inventory. New documentation files in this PR are intentionally outside this baseline. Use [the implementation guide](IMPLEMENTATION.md) first.

## .

Root product contracts, environment example, packaging and operational documentation.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`.env.example`](../../.env.example) | Navigation hint: .env; source behavior not independently reviewed. | Indexed |
| [`.gitignore`](../../.gitignore) | Navigation hint: ; source behavior not independently reviewed. | Indexed |
| [`AGENTS.md`](../../AGENTS.md) | Documentation: AGENTS; check date and canonical status. | Indexed |
| [`OBSERVABILITY.md`](../../OBSERVABILITY.md) | Documentation: OBSERVABILITY; check date and canonical status. | Indexed |
| [`PYTHON_MIGRATION.md`](../../PYTHON_MIGRATION.md) | Documentation: PYTHON MIGRATION; check date and canonical status. | Indexed |
| [`README.md`](../../README.md) | Documentation: README; check date and canonical status. | Indexed |
| [`pyproject.toml`](../../pyproject.toml) | Thin Python client package metadata, setuptools source layout and dragonzpyder CLI entrypoint. | Reviewed |

## .github/workflows

CI and service-specific GitHub Actions workflows; inspect individual triggers before relying on coverage.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`ai-mesh.yml`](../../.github/workflows/ai-mesh.yml) | Workflow/configuration: ai mesh; inspect triggers, jobs and gates. | Indexed |
| [`ci.yml`](../../.github/workflows/ci.yml) | Workflow/configuration: ci; inspect triggers, jobs and gates. | Indexed |
| [`dragonzpyder-api.yml`](../../.github/workflows/dragonzpyder-api.yml) | Workflow/configuration: dragonzpyder api; inspect triggers, jobs and gates. | Indexed |
| [`operations-health-probes.yml`](../../.github/workflows/operations-health-probes.yml) | Scheduled no-cost public readiness and optional private/authenticated probes; deduplicated operator issue on failure, explicit opt-in for one paid manual chat check. | Reviewed; activation pending |
| [`mcp-connections.yml`](../../.github/workflows/mcp-connections.yml) | Workflow/configuration: mcp connections; inspect triggers, jobs and gates. | Indexed |
| [`web.yml`](../../.github/workflows/web.yml) | Workflow/configuration: web; inspect triggers, jobs and gates. | Indexed |

| [`thanksgiving-apk.yml`](../../.github/workflows/thanksgiving-apk.yml) | Publishes validated existing debug APK as a public Thanksgiving beta prerelease. | Reviewed |

## api

FastAPI inference/API composition, provider transport, ledgers, service images, staging and implementation packages.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`Dockerfile`](../../api/Dockerfile) | Non-root Python 3.12 FastAPI service image and Uvicorn entrypoint. Install DejaVu fonts. | Reviewed |
| [`Dockerfile.business-canary`](../../api/Dockerfile.business-canary) | Navigation hint: Dockerfile; source behavior not independently reviewed. | Indexed |
| [`Dockerfile.staging`](../../api/Dockerfile.staging) | Navigation hint: Dockerfile; source behavior not independently reviewed. Install DejaVu fonts. | Indexed |
| [`admin_hatchet.py`](../../api/admin_hatchet.py) | Bounded read-only configured-tenant Hatchet worker, slot, heartbeat, queue and task metrics with safe projections and per-source cache. | Reviewed; CI pending |
| [`admin_evidence.py`](../../api/admin_evidence.py) | Bounded read-only operational catalog, request correlation, fixed error-group drill-down and inference/tool observation projections; no customer content. | Reviewed; CI pending |
| [`api_reference.py`](../../api/api_reference.py) | Live administrator-scoped OpenAPI route inventory and self-contained documentation viewer. | Reviewed |
| [`main.py`](../../api/main.py) | FastAPI gateway composition root, lifespan, caller auth, inference dispatch and bounded admin native activity aggregates. Retired decision endpoint rejects authenticated calls. | Reviewed |
| [`observability.py`](../../api/observability.py) | Configures OpenTelemetry/Langfuse OTLP export and redacted inference spans; full encrypted payload storage is separate. | Reviewed |
| [`provider_gateway.py`](../../api/provider_gateway.py) | Scoped OpenRouter transport, operation classification, provider-key selection, metering and tracing, including opt-in production Fish S3 Pro synthesis. | Reviewed |
| [`requirements-agent.txt`](../../api/requirements-agent.txt) | Navigation hint: requirements agent; source behavior not independently reviewed. | Indexed |
| [`requirements.txt`](../../api/requirements.txt) | Navigation hint: requirements; source behavior not independently reviewed. | Indexed |
| [`staging.css`](../../api/staging.css) | Stylesheet: staging; inspect selectors and importing page. | Indexed |
| [`staging.js`](../../api/staging.js) | Navigation hint: staging; source behavior not independently reviewed. | Indexed |
| [`staging_app.py`](../../api/staging_app.py) | Password-gated staging smoke lab for agent, search, memory and Hatchet diagnostics; no workspace/computer grants. | Reviewed |
| [`staging_ui.html`](../../api/staging_ui.html) | Navigation hint: staging ui; source behavior not independently reviewed. | Indexed |
| [`usage_ledger.py`](../../api/usage_ledger.py) | Append-only PostgreSQL metering, normalized token/cost and daily latency aggregates, optional AES-GCM payload escrow; unknown cost is not zero. | Reviewed |

## api/agent_platform

Shared harness, runtime, capabilities, MCP, bridges, scheduling, budgets, memory, verification and evaluation.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`AGENT_HARNESS_V2.md`](../../api/agent_platform/AGENT_HARNESS_V2.md) | Documentation: AGENT HARNESS V2; check date and canonical status. | Indexed |
| [`AGENT_HARNESS_V3.md`](../../api/agent_platform/AGENT_HARNESS_V3.md) | Documentation: AGENT HARNESS V3; check date and canonical status. | Indexed |
| [`BENCHMARK_3_SCENARIOS.md`](../../api/agent_platform/BENCHMARK_3_SCENARIOS.md) | Documentation: BENCHMARK 3 SCENARIOS; check date and canonical status. | Indexed |
| [`BUSINESS_CANARY_FIVE_MINUTE_STAGING.md`](../../api/agent_platform/BUSINESS_CANARY_FIVE_MINUTE_STAGING.md) | Documentation: BUSINESS CANARY FIVE MINUTE STAGING; check date and canonical status. | Indexed |
| [`GOAL_CONTROLLER.md`](../../api/agent_platform/GOAL_CONTROLLER.md) | Documentation: GOAL CONTROLLER; check date and canonical status. | Indexed |
| [`LOCAL_COMPUTER_AUTONOMY.md`](../../api/agent_platform/LOCAL_COMPUTER_AUTONOMY.md) | Documentation: LOCAL COMPUTER AUTONOMY; check date and canonical status. | Indexed |
| [`MIGRATION_AUDIT_2026-11-19.md`](../../api/agent_platform/MIGRATION_AUDIT_2026-11-19.md) | Documentation: MIGRATION AUDIT 2026 11 19; check date and canonical status. | Indexed |
| [`OPERLY_BUSINESS_CANARY.md`](../../api/agent_platform/OPERLY_BUSINESS_CANARY.md) | Documentation: OPERLY BUSINESS CANARY; check date and canonical status. | Indexed |
| [`PERSONAL_GOALS.md`](../../api/agent_platform/PERSONAL_GOALS.md) | Documentation: PERSONAL GOALS; check date and canonical status. | Indexed |
| [`README.md`](../../api/agent_platform/README.md) | Documentation: README; check date and canonical status. | Indexed |
| [`REAL_LONG_HORIZON_STAGING.md`](../../api/agent_platform/REAL_LONG_HORIZON_STAGING.md) | Documentation: REAL LONG HORIZON STAGING; check date and canonical status. | Indexed |
| [`SHARED_WORKFLOW_DISPATCH.md`](../../api/agent_platform/SHARED_WORKFLOW_DISPATCH.md) | Documentation: SHARED WORKFLOW DISPATCH; check date and canonical status. | Indexed |
| [`TOOL_RUNTIME_ARCHITECTURE.md`](../../api/agent_platform/TOOL_RUNTIME_ARCHITECTURE.md) | Documentation: TOOL RUNTIME ARCHITECTURE; check date and canonical status. | Indexed |
| [`UNIVERSAL_MCP_CONNECTIONS.md`](../../api/agent_platform/UNIVERSAL_MCP_CONNECTIONS.md) | Documentation: UNIVERSAL MCP CONNECTIONS; check date and canonical status. | Indexed |
| [`UNIVERSAL_MCP_RUNTIME.md`](../../api/agent_platform/UNIVERSAL_MCP_RUNTIME.md) | Documentation: UNIVERSAL MCP RUNTIME; check date and canonical status. | Indexed |
| [`WEB_MONITORING.md`](../../api/agent_platform/WEB_MONITORING.md) | Documentation: WEB MONITORING; check date and canonical status. | Indexed |
| [`__init__.py`](../../api/agent_platform/__init__.py) | Navigation hint:   init  ; source behavior not independently reviewed. | Indexed |
| [`artifact_evidence.py`](../../api/agent_platform/artifact_evidence.py) | Matches successful writes to later reads of the latest exact virtual path; filenames alone are not evidence. | Reviewed |
| [`budget_reservations.py`](../../api/agent_platform/budget_reservations.py) | PostgreSQL AtomicBudgetStore and Decimal validation; transactional budget holds and unknown-cost reservations. | Reviewed |
| [`business_canary.py`](../../api/agent_platform/business_canary.py) | Navigation hint: business canary; source behavior not independently reviewed. | Indexed |
| [`business_canary_cli.py`](../../api/agent_platform/business_canary_cli.py) | Navigation hint: business canary cli; source behavior not independently reviewed. | Indexed |
| [`capability_hub.py`](../../api/agent_platform/capability_hub.py) | Run-scoped provider binding and model-led schema exposure; shared gateway ceiling. | Reviewed |
| [`conversation_titles.py`](../../api/agent_platform/conversation_titles.py) | Bounded local fallback and metered opportunistic first-objective conversation title summary, manual rename fence. | CI pending |
| [`computer.py`](../../api/agent_platform/computer.py) | Signed transport for existing Operly sandbox runner; bounded private namespace readiness probe before dispatch; not itself a bound agent tool. | Reviewed |
| [`delegation_trace.py`](../../api/agent_platform/delegation_trace.py) | Privacy-minimal LangChain callback measuring task invocation and overlap without prompts or outputs. | Reviewed |
| [`eval_runner.py`](../../api/agent_platform/eval_runner.py) | Navigation hint: eval runner; source behavior not independently reviewed. | Indexed |
| [`evaluation.py`](../../api/agent_platform/evaluation.py) | Navigation hint: evaluation; source behavior not independently reviewed. Independent benchmark profile aggregation. Exclude incomplete benchmark cost evidence. | Indexed |
| [`first_party_chat.py`](../../api/agent_platform/first_party_chat.py) | First-party Personal HTTP session, conversations, chat, streaming, request ledger, goal lookup and cancellation; resolves owner before execution and binds managed MCP tools. Recovers incomplete exact-turn evidence after classified provider failure. Verify explicit requested artifacts through owner-scoped readback. Configured model and observed provider costs. Research evidence reconciliation. Align production supersteps. Automatic ordinary tool binding. Explicit tool-intent routing. Current-run quality receipt response. | Reviewed |
| [`first_party_voice.py`](../../api/agent_platform/first_party_voice.py) | Historical realtime end and expiry cleanup only. | Reviewed |
| [`frontier_batch.py`](../../api/agent_platform/frontier_batch.py) | Navigation hint: frontier batch; source behavior not independently reviewed. | Indexed |
| [`frontier_stress.py`](../../api/agent_platform/frontier_stress.py) | Navigation hint: frontier stress; source behavior not independently reviewed. | Indexed |
| [`gateway_parent_budget.py`](../../api/agent_platform/gateway_parent_budget.py) | ParentBudgetGateway reserves a conservative ceiling before dispatch; ambiguous costs retain their hold. | Reviewed |
| [`gateway_context.py`](../../api/agent_platform/gateway_context.py) | Local canonical gateway preflight and bounded exact summary-history partitioning. | CI pending |
| [`gateway_client.py`](../../api/agent_platform/gateway_client.py) | Shared metered SDK client; bounded upstream summary invocation and deterministic local rejection. | CI pending |
| [`gateway_protocol.py`](../../api/agent_platform/gateway_protocol.py) | Validates bounded internal OpenAI-compatible tool-call request and response schemas; never executes tools. | Reviewed |
| [`voice_presentation.py`](../../api/agent_platform/voice_presentation.py) | Speech projection, phrase buffer and conservative conversational preview eligibility. | Implemented; verification pending |
| [`gateway_stream.py`](../../api/agent_platform/gateway_stream.py) | Assemble bounded upstream SSE, deliver provisional SDK text and withhold terminal tool calls/receipt until validated accounting. | Implemented; verification pending |
| [`harness.py`](../../api/agent_platform/harness.py) | Deep Agents construction, specialist prompts/specifications, virtual StateBackend and call/progress limits; accepts explicitly delegated tools. Bounded supervisor inference recovery and independent publication guidance. Avoid stacked retry middleware. Inference-only duplicate research compaction. Independent batched publication. Progressive authoring guidance. Scoped visual review. Quality feedback and visual denial. Format skill and PDF vision binding. | Reviewed |
| [`jobs.py`](../../api/agent_platform/jobs.py) | Hatchet task factories and API delegation for bounded internal agent jobs and ping. | Reviewed |
| [`key_budget.py`](../../api/agent_platform/key_budget.py) | Provider-enforced non-resetting OpenRouter per-key cap verification before paid staging tests. | Reviewed |
| [`live_operly_mcp_smoke.py`](../../api/agent_platform/live_operly_mcp_smoke.py) | Navigation hint: live operly mcp smoke; source behavior not independently reviewed. | Indexed |
| [`live_platform_tool_smoke.py`](../../api/agent_platform/live_platform_tool_smoke.py) | Navigation hint: live platform tool smoke; source behavior not independently reviewed. | Indexed |
| [`local_monitor.py`](../../api/agent_platform/local_monitor.py) | Worker-health monitor with local tools, policy decisions and PostgreSQL deduplication/history; no model or remote accounts. | Reviewed |
| [`local_monitor_cli.py`](../../api/agent_platform/local_monitor_cli.py) | Navigation hint: local monitor cli; source behavior not independently reviewed. | Indexed |
| [`local_tools.py`](../../api/agent_platform/local_tools.py) | Operator-defined read-only worker observations (memory/disk/time); not user's computer or arbitrary shell. | Reviewed |
| [`mcp_adapter.py`](../../api/agent_platform/mcp_adapter.py) | ApprovedMCPServer and reviewed remote bindings; allowlisted hosts/tools, retired anonymous Consensus, no arbitrary stdio or user endpoints. | Reviewed |
| [`mcp_interactive.py`](../../api/agent_platform/mcp_interactive.py) | Restricted modern form continuation adapter, typed answer validation and explicit round dispatch. | Pending qualification |
| [`mcp_host.py`](../../api/agent_platform/mcp_host.py) | Version-aware MCP host adapter, capability profile, bounded official SDK discovery and invocation. | Reviewed source; pending conformance |
| [`MCP_HOST_ARCHITECTURE.md`](../../api/agent_platform/MCP_HOST_ARCHITECTURE.md) | Protocol and provider-independent host requirements, existing code reuse and staged acceptance. | Architecture |
| [`mcp_actions.py`](../../api/agent_platform/mcp_actions.py) | Encrypted exact action approvals, owner-scoped claim and one-shot execution receipts. | Pending qualification |
| [`mcp_durable_grants.py`](../../api/agent_platform/mcp_durable_grants.py) | Explicit finite workflow MCP grants, immutable scoped read authorization, expiry and revocation. | Pending qualification |
| [`mcp_primitive.py`](../../api/agent_platform/mcp_primitive.py) | Reduced Personal model-facing MCP entry point over existing scope-bound broker operations; preserves schema and approval receipts. | Offline qualification; live acceptance pending |
| [`mcp_broker.py`](../../api/agent_platform/mcp_broker.py) | Provider-neutral grant-scoped discovery, schema validation, invocation receipts, lazy catalog tools, and trusted bounded complete-evidence verification. | Reviewed |
| [`mcp_connection_http.py`](../../api/agent_platform/mcp_connection_http.py) | Browser/native connection start, callback, completion, listing and disconnect routes; session/CSRF boundary. | Reviewed |
| [`mcp_connections.py`](../../api/agent_platform/mcp_connections.py) | Reviewed OAuth discovery and encrypted user connection lifecycle; unqualified Consensus omitted; not MCP protocol transport. | Reviewed |
| [`mcp_managed_catalog.py`](../../api/agent_platform/mcp_managed_catalog.py) | ManagedMcpRunCatalog rechecks account authorization and token freshness on describe/invoke without checkpoint credentials. | Reviewed |
| [`memory.py`](../../api/agent_platform/memory.py) | Native saved memory, consent settings, exact corrections, reviewed preference confirmation, bounded recall and optional Mem0 configuration; caller owns consent. | Implemented; live qualification pending |
| [`personal_knowledge.py`](../../api/agent_platform/personal_knowledge.py) | Bounded lexical/concept ranking, reviewed explicit preference candidates and conflict-aware preference projection. No external embeddings or transcript ingestion. | Implemented; live qualification pending |
| [`model_capabilities.py`](../../api/agent_platform/model_capabilities.py) | Fixed OpenRouter catalog preflight for advertised tool support and context size; live smoke still required. | Reviewed |
| [`monitor.py`](../../api/agent_platform/monitor.py) | Deterministic staging web monitor: normalize snapshots, compare sources, fingerprint and persist state across wakes. | Reviewed |
| [`native_canary.py`](../../api/agent_platform/native_canary.py) | Finite native-only scheduled LangChain tool canary with signed Personal scope and persisted receipts. | Reviewed |
| [`openrouter_spend_guard.py`](../../api/agent_platform/openrouter_spend_guard.py) | Strict provider cap preflight, rejecting missing, reset or excessive limits before model dispatch. | Reviewed |
| [`operly_broker.py`](../../api/agent_platform/operly_broker.py) | Verifies Operly wrapper context and uses short-lived opaque leases for remote read-only tools. | Reviewed |
| [`operly_mcp_client.py`](../../api/agent_platform/operly_mcp_client.py) | Upstream LangChain MCP adapter loads authorized Operly tools from validated URL, token and exact allowlist. | Reviewed |
| [`operly_readonly_tools.py`](../../api/agent_platform/operly_readonly_tools.py) | Scoped LangChain adapter for Operly Kernel search/execute broker; broker rechecks live authority. | Reviewed |
| [`operly_workflow_dispatch.py`](../../api/agent_platform/operly_workflow_dispatch.py) | Shared Hatchet pulse dispatch to governed Operly business executor; explicit cron provisioning and dispatch gate. | Reviewed |
| [`ops_benchmark.py`](../../api/agent_platform/ops_benchmark.py) | Navigation hint: ops benchmark; source behavior not independently reviewed. | Indexed |
| [`orchestration.py`](../../api/agent_platform/orchestration.py) | LangGraph StateGraph and Send fan-out for bounded independent investigation tracks and sanitized reports. | Reviewed |
| [`paid_tool_smoke.py`](../../api/agent_platform/paid_tool_smoke.py) | Navigation hint: paid tool smoke; source behavior not independently reviewed. | Indexed |
| [`persistent_graph.py`](../../api/agent_platform/persistent_graph.py) | Historical graph status, integrity verification and scoped cancellation only. | Reviewed |
| [`persistent_tool_canary.py`](../../api/agent_platform/persistent_tool_canary.py) | Bounded three-wake model-selected local-tool canary; validates actual tool calls and persisted result digest. | Reviewed |
| [`personal_bridge.py`](../../api/agent_platform/personal_bridge.py) | Private Operly signed-session Personal entry point, isolated thread key, scheduled reads and receipt reporting. Classifies typed provider timeout wrappers. Recover typed provider failure. Align production supersteps. | Reviewed |
| [`personal_goal_tools.py`](../../api/agent_platform/personal_goal_tools.py) | Historical Personal goal status and scoped cancellation only. | Reviewed |
| [`personal_history_http.py`](../../api/agent_platform/personal_history_http.py) | Gated read-only archive conversation/message endpoints; archived content never replayed into agents. | Reviewed |
| [`luna_benchmark.env.sh`](../../api/agent_platform/luna_benchmark.env.sh) | Explicit development-only shell profile for Luna native-harness benchmarking; no automatic activation. | Reviewed |
| [`personal_history_import.py`](../../api/agent_platform/personal_history_import.py) | Operator-only transcript export/prepare/seal/open/import with expected counts and approved owners; archive not a checkpoint. | Reviewed |
| [`progress_guard.py`](../../api/agent_platform/progress_guard.py) | Before-model middleware fingerprints current-turn tool actions and terminates repeated cycles as incomplete. Preserve complete first source receipt. Align production model ceilings. | Reviewed |
| [`provider_pacing.py`](../../api/agent_platform/provider_pacing.py) | Gateway-local admission pacing and capped Retry-After parsing; not cross-replica accounting. | Reviewed |
| [`router.py`](../../api/agent_platform/router.py) | Internal service-authenticated experimental /internal/agents/run route. | Reviewed |
| [`runtime.py`](../../api/agent_platform/runtime.py) | Model selection, LangGraph checkpoint runtime, model client, telemetry and result/termination summaries. Recover classified provider failures. Method and exact Computer publication receipt checks. Preflight reviewed candidate models. Eligible benchmark preflight. | Reviewed |
| [`scientific_oracles.py`](../../api/agent_platform/scientific_oracles.py) | Bounded deterministic Decimal numerical audits for quadratic gradient updates and trilinear interpolation; no dynamic code. | Reviewed |
| [`staging_smokes.py`](../../api/agent_platform/staging_smokes.py) | Navigation hint: staging smokes; source behavior not independently reviewed. | Indexed |
| [`synthetic_business_cron.py`](../../api/agent_platform/synthetic_business_cron.py) | Navigation hint: synthetic business cron; source behavior not independently reviewed. | Indexed |
| [`web_research.py`](../../api/agent_platform/web_research.py) | Bounded provider-specific search, query/excerpt normalization and source URL safety; external text untrusted. | Reviewed |
| [`worker.py`](../../api/agent_platform/worker.py) | Hatchet worker startup and conditional native workflow registration; legacy Personal wake, graph and controller registrations retired in review branch. | Reviewed |
| [`workspace_bridge.py`](../../api/agent_platform/workspace_bridge.py) | Signed Operly workspace delegation bridge; scoped MCP bearer excluded from model context. Recover exact-turn partial evidence on provider timeout. Align production supersteps. | Reviewed |

## api/agent_platform/benchmarks

Benchmark specifications and workload fixtures.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`LONG_HORIZON_MONITORING_ACCEPTANCE.md`](../../api/agent_platform/benchmarks/LONG_HORIZON_MONITORING_ACCEPTANCE.md) | Documentation: LONG HORIZON MONITORING ACCEPTANCE; check date and canonical status. | Indexed |
| [`WORKFLOW_CATALOG_100.md`](../../api/agent_platform/benchmarks/WORKFLOW_CATALOG_100.md) | Documentation: WORKFLOW CATALOG 100; check date and canonical status. | Indexed |
| [`local_autonomy_100.json`](../../api/agent_platform/benchmarks/local_autonomy_100.json) | Data/configuration fixture: local autonomy 100; inspect schema and consumers. | Indexed |

## api/agent_platform/evals

Evaluation fixtures and dated historical findings.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`FRONTIER_STRESS_REPORT.md`](../../api/agent_platform/evals/FRONTIER_STRESS_REPORT.md) | Documentation: FRONTIER STRESS REPORT; check date and canonical status. | Indexed |
| [`HOURLY_20261107_ATOMIC_BUDGET_PRIMITIVE.md`](../../api/agent_platform/evals/HOURLY_20261107_ATOMIC_BUDGET_PRIMITIVE.md) | Documentation: HOURLY 20261107 ATOMIC BUDGET PRIMITIVE; check date and canonical status. | Indexed |
| [`HOURLY_20261107_BUILDER_ROUTING.md`](../../api/agent_platform/evals/HOURLY_20261107_BUILDER_ROUTING.md) | Documentation: HOURLY 20261107 BUILDER ROUTING; check date and canonical status. | Indexed |
| [`HOURLY_20261107_FIRST_RUN.md`](../../api/agent_platform/evals/HOURLY_20261107_FIRST_RUN.md) | Documentation: HOURLY 20261107 FIRST RUN; check date and canonical status. | Indexed |
| [`HOURLY_20261107_PARALLEL_BUDGET_GATE.md`](../../api/agent_platform/evals/HOURLY_20261107_PARALLEL_BUDGET_GATE.md) | Documentation: HOURLY 20261107 PARALLEL BUDGET GATE; check date and canonical status. | Indexed |
| [`ORACLE_TRUST_BOUNDARY_FINDING_20261108.md`](../../api/agent_platform/evals/ORACLE_TRUST_BOUNDARY_FINDING_20261108.md) | Documentation: ORACLE TRUST BOUNDARY FINDING 20261108; check date and canonical status. | Indexed |
| [`ROUND1_20261107.md`](../../api/agent_platform/evals/ROUND1_20261107.md) | Documentation: ROUND1 20261107; check date and canonical status. | Indexed |
| [`baseline.json`](../../api/agent_platform/evals/baseline.json) | Data/configuration fixture: baseline; inspect schema and consumers. | Indexed |
| [`frontier_stress_v1.json`](../../api/agent_platform/evals/frontier_stress_v1.json) | Data/configuration fixture: frontier stress v1; inspect schema and consumers. | Indexed |

## api/agent_platform/migrations

SQL migrations for Personal goals/chat, request ledger, MCP and native voice/history. Manual scripts need separate authorization.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`20261121_personal_goal_receipts.sql`](../../api/agent_platform/migrations/20261121_personal_goal_receipts.sql) | SQL named for 20261121 personal goal receipts; inspect statements, transaction requirements and target database before use. | Indexed |
| [`20261122_first_party_chat.sql`](../../api/agent_platform/migrations/20261122_first_party_chat.sql) | SQL named for 20261122 first party chat; inspect statements, transaction requirements and target database before use. | Indexed |
| [`20261214_document_visual_pages.sql`](../../api/agent_platform/migrations/20261214_document_visual_pages.sql) | Additive source-bound document page evidence ledger; conversation DB migration. | Not applied; integration pending |
| [`20261205_mcp_action_approvals.sql`](../../api/agent_platform/migrations/20261205_mcp_action_approvals.sql) | Manual additive approval ledger in dedicated MCP credential database. | Pending qualification |
| [`20261205_mcp_durable_grants.sql`](../../api/agent_platform/migrations/20261205_mcp_durable_grants.sql) | Manual additive grant metadata on native workflow ledger in conversation DB. | Pending qualification |
| [`20261122_mcp_connections.sql`](../../api/agent_platform/migrations/20261122_mcp_connections.sql) | SQL named for 20261122 mcp connections; inspect statements, transaction requirements and target database before use. | Indexed |
| [`20261122_personal_mcp_goal_selections.sql`](../../api/agent_platform/migrations/20261122_personal_mcp_goal_selections.sql) | SQL named for 20261122 personal mcp goal selections; inspect statements, transaction requirements and target database before use. | Indexed |
| [`20261125_first_party_request_ledger.sql`](../../api/agent_platform/migrations/20261125_first_party_request_ledger.sql) | SQL named for 20261125 first party request ledger; inspect statements, transaction requirements and target database before use. | Indexed |
| [`20261125_native_mcp_oauth.sql`](../../api/agent_platform/migrations/20261125_native_mcp_oauth.sql) | SQL named for 20261125 native mcp oauth; inspect statements, transaction requirements and target database before use. | Indexed |
| [`20261125_native_voice.sql`](../../api/agent_platform/migrations/20261125_native_voice.sql) | SQL named for 20261125 native voice; inspect statements, transaction requirements and target database before use. | Indexed |
| [`20261125_personal_history_archive_manual.sql`](../../api/agent_platform/migrations/20261125_personal_history_archive_manual.sql) | SQL named for 20261125 personal history archive manual; inspect statements, transaction requirements and target database before use. | Indexed |
| [`operly_legacy_history_inventory_manual.sql`](../../api/agent_platform/migrations/operly_legacy_history_inventory_manual.sql) | SQL named for operly legacy history inventory manual; inspect statements, transaction requirements and target database before use. | Indexed |
| [`operly_personal_history_export_role_manual.sql`](../../api/agent_platform/migrations/operly_personal_history_export_role_manual.sql) | SQL named for operly personal history export role manual; inspect statements, transaction requirements and target database before use. | Indexed |
| [`operly_personal_history_inventory_manual.sql`](../../api/agent_platform/migrations/operly_personal_history_inventory_manual.sql) | SQL named for operly personal history inventory manual; inspect statements, transaction requirements and target database before use. | Indexed |

## api/agent_platform/reports

Historical execution evidence and investigations, not a deployment manifest.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`FIVE_FIXES_AND_F08_LIVE_REGRESSION_20261108.md`](../../api/agent_platform/reports/FIVE_FIXES_AND_F08_LIVE_REGRESSION_20261108.md) | Documentation: FIVE FIXES AND F08 LIVE REGRESSION 20261108; check date and canonical status. | Indexed |
| [`LIVE_LONGHORIZON_RESULTS_20261108.md`](../../api/agent_platform/reports/LIVE_LONGHORIZON_RESULTS_20261108.md) | Documentation: LIVE LONGHORIZON RESULTS 20261108; check date and canonical status. | Indexed |
| [`STAGING_TRACING_AND_LOOP_DEBUG_20261108.md`](../../api/agent_platform/reports/STAGING_TRACING_AND_LOOP_DEBUG_20261108.md) | Documentation: STAGING TRACING AND LOOP DEBUG 20261108; check date and canonical status. | Indexed |

## api/identity

First-party identity HTTP handlers, auth/session/token primitives, account migration and SQL schemas.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`MOBILE_OAUTH_RELEASE.md`](../../api/identity/MOBILE_OAUTH_RELEASE.md) | Documentation: MOBILE OAUTH RELEASE; check date and canonical status. | Indexed |
| [`__init__.py`](../../api/identity/__init__.py) | Navigation hint:   init  ; source behavior not independently reviewed. | Indexed |
| [`active_recovery_http.py`](../../api/identity/active_recovery_http.py) | Navigation hint: active recovery http; source behavior not independently reviewed. | Indexed |
| [`authorize_ui.css`](../../api/identity/authorize_ui.css) | Stylesheet: authorize ui; inspect selectors and importing page. | Indexed |
| [`authorize_ui.js`](../../api/identity/authorize_ui.js) | Navigation hint: authorize ui; source behavior not independently reviewed. | Indexed |
| [`browser_authorize.py`](../../api/identity/browser_authorize.py) | Browser authorization and consent UI, same-origin assets and Google sign-in page. | Reviewed |
| [`common_passwords.txt`](../../api/identity/common_passwords.txt) | Navigation hint: common passwords; source behavior not independently reviewed. | Indexed |
| [`consent.py`](../../api/identity/consent.py) | Session-bound single-use consent interaction for the exact registered OAuth request fields. | Reviewed |
| [`exchange.py`](../../api/identity/exchange.py) | Atomic authorization-code and refresh exchange with OIDC nonce; consumes code and creates refresh in one transaction. | Reviewed |
| [`grants.py`](../../api/identity/grants.py) | Server-side authorization-code and S256 PKCE grant validation and redemption. | Reviewed |
| [`http_bridge.py`](../../api/identity/http_bridge.py) | Identity database/gate helpers, POST authorization and token HTTP bridge. | Reviewed |
| [`importer.py`](../../api/identity/importer.py) | Strict authorized staging account/provider snapshot preparation and all-or-nothing import; no API or agent entrypoint. | Reviewed |
| [`issuer_google_ui.js`](../../api/identity/issuer_google_ui.js) | Navigation hint: issuer google ui; source behavior not independently reviewed. | Indexed |
| [`login_http.py`](../../api/identity/login_http.py) | Password login, logout, native profile lookup/update HTTP adapters. | Reviewed |
| [`mobile_provider.py`](../../api/identity/mobile_provider.py) | Native browser-provider start/callback/redeem with PKCE and ticket binding; provider capabilities. | Reviewed |
| [`native_recovery_http.py`](../../api/identity/native_recovery_http.py) | Navigation hint: native recovery http; source behavior not independently reviewed. | Indexed |
| [`native_signup.py`](../../api/identity/native_signup.py) | Explicit verified Google signup, reused by opt-in unified access; no email-based linking of Operly identities. | Reviewed |
| [`offline_transfer.py`](../../api/identity/offline_transfer.py) | Operator-only sealed encrypted packages across isolated production DB networks; private file handling and migration-role checks. | Reviewed |
| [`password_login.py`](../../api/identity/password_login.py) | Database-backed password login, indistinguishable failures, shared PostgreSQL rate limiting and PBKDF2-to-Argon2 upgrade. | Reviewed |
| [`passwords.py`](../../api/identity/passwords.py) | Pure email normalization, password policy, legacy PBKDF2 compatibility and Argon2id hash/verification. | Reviewed |
| [`pending_proof_http.py`](../../api/identity/pending_proof_http.py) | Navigation hint: pending proof http; source behavior not independently reviewed. | Indexed |
| [`pending_proofs.py`](../../api/identity/pending_proofs.py) | Checks migrated pending identity password or Google proof without granting session or activation. | Reviewed |
| [`pending_reconciliation.py`](../../api/identity/pending_reconciliation.py) | Operator-only read-only source/target reconciliation with keyed full-field snapshot receipts, not just counts. | Reviewed |
| [`production_import.py`](../../api/identity/production_import.py) | Operator-only scoped pending production identity import with independently approved inventory and count validation. | Reviewed |
| [`provider_challenges.py`](../../api/identity/provider_challenges.py) | Creates and consumes one-time browser-bound provider challenge state, binding and nonce. | Reviewed |
| [`provider_http.py`](../../api/identity/provider_http.py) | Browser Google/Discord challenge initiation and completion; explicit Google signup path; verifies state/nonce/binding before session. | Reviewed |
| [`providers.py`](../../api/identity/providers.py) | Validates Google ID tokens and Discord OAuth code exchange, looks up verified provider subject, never merges accounts by email. | Reviewed |
| [`reconciliation.py`](../../api/identity/reconciliation.py) | Fail-closed validation and reconciliation of authorized Operly identity exports; no database mutation or authentication. | Reviewed |
| [`recovery_delta.py`](../../api/identity/recovery_delta.py) | Plans and applies reviewed pending recovery additions; requires source-authority handoff/freeze before writes. | Reviewed |
| [`refresh.py`](../../api/identity/refresh.py) | Opaque hashed single-use refresh tokens, atomic rotation and family replay revocation. | Reviewed |
| [`relying_party_status.py`](../../api/identity/relying_party_status.py) | Navigation hint: relying party status; source behavior not independently reviewed. | Indexed |
| [`router.py`](../../api/identity/router.py) | JWKS and OIDC discovery routes. | Reviewed |
| [`schema_active_recovery_review.sql`](../../api/identity/schema_active_recovery_review.sql) | SQL named for schema active recovery review; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_bootstrap_manual.sql`](../../api/identity/schema_bootstrap_manual.sql) | SQL named for schema bootstrap manual; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_consent_staging.sql`](../../api/identity/schema_consent_staging.sql) | SQL named for schema consent staging; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_export_role_manual.sql`](../../api/identity/schema_export_role_manual.sql) | SQL named for schema export role manual; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_first_party_clients_staging.sql`](../../api/identity/schema_first_party_clients_staging.sql) | SQL named for schema first party clients staging; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_import_activation_review.sql`](../../api/identity/schema_import_activation_review.sql) | SQL named for schema import activation review; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_verified_google_import_activation.sql`](../../api/identity/schema_verified_google_import_activation.sql) | Owner-installed receipt-preserving Google import activation primitive. | Reviewed |
| [`schema_login_staging.sql`](../../api/identity/schema_login_staging.sql) | SQL named for schema login staging; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_migration_role_manual.sql`](../../api/identity/schema_migration_role_manual.sql) | SQL named for schema migration role manual; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_mobile_provider_manual.sql`](../../api/identity/schema_mobile_provider_manual.sql) | SQL named for schema mobile provider manual; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_native_google_signup.sql`](../../api/identity/schema_native_google_signup.sql) | SQL named for schema native google signup; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_native_pending_recovery_review.sql`](../../api/identity/schema_native_pending_recovery_review.sql) | SQL named for schema native pending recovery review; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_oauth_staging.sql`](../../api/identity/schema_oauth_staging.sql) | SQL named for schema oauth staging; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_provider_challenge_staging.sql`](../../api/identity/schema_provider_challenge_staging.sql) | SQL named for schema provider challenge staging; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_recovery_sync_role_manual.sql`](../../api/identity/schema_recovery_sync_role_manual.sql) | SQL named for schema recovery sync role manual; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_role_manual.sql`](../../api/identity/schema_role_manual.sql) | SQL named for schema role manual; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_sessions_staging.sql`](../../api/identity/schema_sessions_staging.sql) | SQL named for schema sessions staging; inspect statements, transaction requirements and target database before use. | Indexed |
| [`schema_staging.sql`](../../api/identity/schema_staging.sql) | SQL named for schema staging; inspect statements, transaction requirements and target database before use. | Indexed |
| [`sessions.py`](../../api/identity/sessions.py) | Opaque host-only browser sessions, active-account checks, CSRF validation and revocation. | Reviewed |
| [`source_inventory_manual.sql`](../../api/identity/source_inventory_manual.sql) | SQL named for source inventory manual; inspect statements, transaction requirements and target database before use. | Indexed |
| [`source_recovery_inventory_manual.sql`](../../api/identity/source_recovery_inventory_manual.sql) | SQL named for source recovery inventory manual; inspect statements, transaction requirements and target database before use. | Indexed |
| [`tokens.py`](../../api/identity/tokens.py) | RS256 SigningIdentity, PKCE helpers and issuer/token signing primitives; private signing keys never reach agent context. | Reviewed |


## api/tests

Backend contracts, regressions, PostgreSQL integration, and explicitly gated live tests.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`acceptance_computer.py`](../../api/tests/acceptance_computer.py) | Independent isolated-computer verification fixture; preserves actual export, publication readback and cleanup checks. | Test support; CI pending |
| [`acceptance_synthetic_business.py`](../../api/tests/acceptance_synthetic_business.py) | Synthetic business tools for offline graph acceptance; never bound in production. | Test support; CI pending |
| [`acceptance_subjective_monitoring.py`](../../api/tests/acceptance_subjective_monitoring.py) | Evidence-bound subjective recommendation contract exercised by offline tests; not a product execution path. | Test support; CI pending |
| [`test_admin_evidence.py`](../../api/tests/test_admin_evidence.py) | Read-only evidence projection, unavailable-state, serialization and tool bounds regression contracts. | Tests added; CI pending |
| [`test_agent_evaluation.py`](../../api/tests/test_agent_evaluation.py) | Test target: agent evaluation; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_core_harness_reliability_postgres.py`](../../api/tests/test_core_harness_reliability_postgres.py) | Real PostgreSQL saver restart, active receipt paging, isolation and dependency-wave continuation. | CI pending |
| [`test_conversation_titles.py`](../../api/tests/test_conversation_titles.py) | Synthetic title semantics, privacy, timing and manual-rename race qualification. | CI pending |
| [`test_core_harness_reliability.py`](../../api/tests/test_core_harness_reliability.py) | Synthetic oversized inference, actual SDK mock transport, context and retry regression tests. | CI pending |
| [`test_agent_gateway_protocol.py`](../../api/tests/test_agent_gateway_protocol.py) | Test target: agent gateway protocol; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_voice_presentation.py`](../../api/tests/test_voice_presentation.py) | Offline speech projection, modality fingerprint, phrase buffer and context preservation regression contracts. | Implemented; verification pending |
| [`test_gateway_stream.py`](../../api/tests/test_gateway_stream.py) | Offline fragmented-tool, usage, malformed/truncated SSE regression contracts. | Implemented; verification pending |
| [`test_agent_platform_contract.py`](../../api/tests/test_agent_platform_contract.py) | Test target: agent platform contract; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_agent_stack_integration.py`](../../api/tests/test_agent_stack_integration.py) | Test target: agent stack integration; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_agent_web_monitor.py`](../../api/tests/test_agent_web_monitor.py) | Test target: agent web monitor; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_artifact_evidence.py`](../../api/tests/test_artifact_evidence.py) | Test target: artifact evidence; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_budget_postgres_integration.py`](../../api/tests/test_budget_postgres_integration.py) | Test target: budget postgres integration; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_budget_reservations.py`](../../api/tests/test_budget_reservations.py) | Test target: budget reservations; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_capability_hub.py`](../../api/tests/test_capability_hub.py) | Run-scoped provider binding and model-led schema exposure; shared gateway ceiling. | Reviewed |
| [`test_fastapi_gateway.py`](../../api/tests/test_fastapi_gateway.py) | Test target: fastapi gateway; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_first_party_agent_stream.py`](../../api/tests/test_first_party_agent_stream.py) | Test target: first party agent stream; inspect assertions and fixtures for the exact contract. Covers bounded model retries and provider-timeout checkpoint recovery. Tests explicit artifact obligations. | Indexed |
| [`test_first_party_chat.py`](../../api/tests/test_first_party_chat.py) | Test target: first party chat; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_first_party_goal_management.py`](../../api/tests/test_first_party_goal_management.py) | Test target: first party goal management; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_first_party_request_ledger.py`](../../api/tests/test_first_party_request_ledger.py) | Test target: first party request ledger; inspect assertions and fixtures for the exact contract. Automatic capability fingerprint tests. | Indexed |
| [`test_first_party_request_ledger_postgres.py`](../../api/tests/test_first_party_request_ledger_postgres.py) | Test target: first party request ledger postgres; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_first_party_voice.py`](../../api/tests/test_first_party_voice.py) | Historical realtime end and expiry cleanup only. | Reviewed |
| [`test_frontier_batch.py`](../../api/tests/test_frontier_batch.py) | Test target: frontier batch; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_frontier_live_trust_boundary.py`](../../api/tests/test_frontier_live_trust_boundary.py) | Test target: frontier live trust boundary; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_frontier_stress.py`](../../api/tests/test_frontier_stress.py) | Test target: frontier stress; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_gateway_parent_budget.py`](../../api/tests/test_gateway_parent_budget.py) | Test target: gateway parent budget; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_harness_product_surface.py`](../../api/tests/test_harness_product_surface.py) | Test target: harness product surface; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_harness_tool_acceptance.py`](../../api/tests/test_harness_tool_acceptance.py) | Test target: harness tool acceptance; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_harness_v2.py`](../../api/tests/test_harness_v2.py) | Test target: harness v2; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_activation_postgres.py`](../../api/tests/test_identity_activation_postgres.py) | Test target: identity activation postgres; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_bootstrap_postgres.py`](../../api/tests/test_identity_bootstrap_postgres.py) | Test target: identity bootstrap postgres; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_browser_authorize.py`](../../api/tests/test_identity_browser_authorize.py) | Test target: identity browser authorize; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_browser_sessions.py`](../../api/tests/test_identity_browser_sessions.py) | Test target: identity browser sessions; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_consent.py`](../../api/tests/test_identity_consent.py) | Test target: identity consent; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_first_party_registry.py`](../../api/tests/test_identity_first_party_registry.py) | Test target: identity first party registry; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_http_bridge.py`](../../api/tests/test_identity_http_bridge.py) | Test target: identity http bridge; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_importer.py`](../../api/tests/test_identity_importer.py) | Test target: identity importer; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_jwks.py`](../../api/tests/test_identity_jwks.py) | Test target: identity jwks; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_mobile_provider.py`](../../api/tests/test_identity_mobile_provider.py) | Test target: identity mobile provider; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_native_recovery_http.py`](../../api/tests/test_identity_native_recovery_http.py) | Test target: identity native recovery http; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_native_recovery_postgres.py`](../../api/tests/test_identity_native_recovery_postgres.py) | Test target: identity native recovery postgres; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_native_signup.py`](../../api/tests/test_identity_native_signup.py) | Test target: identity native signup; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_oauth_grants.py`](../../api/tests/test_identity_oauth_grants.py) | Test target: identity oauth grants; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_offline_transfer.py`](../../api/tests/test_identity_offline_transfer.py) | Test target: identity offline transfer; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_oidc_exchange.py`](../../api/tests/test_identity_oidc_exchange.py) | Test target: identity oidc exchange; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_password_compat.py`](../../api/tests/test_identity_password_compat.py) | Test target: identity password compat; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_password_login.py`](../../api/tests/test_identity_password_login.py) | Test target: identity password login; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_pending_proof_http.py`](../../api/tests/test_identity_pending_proof_http.py) | Test target: identity pending proof http; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_pending_reconciliation.py`](../../api/tests/test_identity_pending_reconciliation.py) | Test target: identity pending reconciliation; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_personal_history_http.py`](../../api/tests/test_identity_personal_history_http.py) | Test target: identity personal history http; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_personal_history_import.py`](../../api/tests/test_identity_personal_history_import.py) | Test target: identity personal history import; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_postgres_integration.py`](../../api/tests/test_identity_postgres_integration.py) | Test target: identity postgres integration; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_production_import.py`](../../api/tests/test_identity_production_import.py) | Test target: identity production import; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_provider_challenges.py`](../../api/tests/test_identity_provider_challenges.py) | Test target: identity provider challenges; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_provider_http.py`](../../api/tests/test_identity_provider_http.py) | Test target: identity provider http; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_providers.py`](../../api/tests/test_identity_providers.py) | Test target: identity providers; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_reconciliation.py`](../../api/tests/test_identity_reconciliation.py) | Test target: identity reconciliation; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_recovery_delta.py`](../../api/tests/test_identity_recovery_delta.py) | Test target: identity recovery delta; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_refresh.py`](../../api/tests/test_identity_refresh.py) | Test target: identity refresh; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_relying_party_status.py`](../../api/tests/test_identity_relying_party_status.py) | Test target: identity relying party status; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_role_postgres.py`](../../api/tests/test_identity_role_postgres.py) | Test target: identity role postgres; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_identity_token_boundary.py`](../../api/tests/test_identity_token_boundary.py) | Test target: identity token boundary; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_key_budget.py`](../../api/tests/test_key_budget.py) | Test target: key budget; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_live_operly_mcp_smoke.py`](../../api/tests/test_live_operly_mcp_smoke.py) | Test target: live operly mcp smoke; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_live_platform_tool_smoke.py`](../../api/tests/test_live_platform_tool_smoke.py) | Test target: live platform tool smoke; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_local_autonomy_100.py`](../../api/tests/test_local_autonomy_100.py) | Test target: local autonomy 100; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_local_autonomy_100_postgres.py`](../../api/tests/test_local_autonomy_100_postgres.py) | Test target: local autonomy 100 postgres; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_local_monitor.py`](../../api/tests/test_local_monitor.py) | Test target: local monitor; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_local_monitor_postgres.py`](../../api/tests/test_local_monitor_postgres.py) | Test target: local monitor postgres; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_local_monitor_receipt_integrity.py`](../../api/tests/test_local_monitor_receipt_integrity.py) | Test target: local monitor receipt integrity; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_long_horizon_monitoring_acceptance.py`](../../api/tests/test_long_horizon_monitoring_acceptance.py) | Test target: long horizon monitoring acceptance; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_mcp_adapter.py`](../../api/tests/test_mcp_adapter.py) | Test target: mcp adapter; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_mcp_actions.py`](../../api/tests/test_mcp_actions.py) | Action policy, digest, model tool isolation and concurrent PostgreSQL approval regression tests. | Indexed |
| [`test_mcp_durable_grants.py`](../../api/tests/test_mcp_durable_grants.py) | Exact scoped workflow grant expiry, policy, concurrency and revocation tests. | Indexed |
| [`test_mcp_interactive.py`](../../api/tests/test_mcp_interactive.py) | Interactive manifest, form schema and answer validation contracts. | Indexed |
| [`test_mcp_host.py`](../../api/tests/test_mcp_host.py) | Offline SDK mode, capability negotiation, pagination, schema and receipt tests. | Indexed |
| [`test_mcp_host_sdk2.py`](../../api/tests/test_mcp_host_sdk2.py) | Pinned SDK real in-process HTTP protocol qualification. | Indexed |
| [`test_mcp_primitive.py`](../../api/tests/test_mcp_primitive.py) | Synthetic unified MCP dispatch, read schema, action redirect, authorization, and receipt regression. | Offline qualification |
| [`test_mcp_broker.py`](../../api/tests/test_mcp_broker.py) | Test target: mcp broker; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_mcp_connections.py`](../../api/tests/test_mcp_connections.py) | Test target: mcp connections; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_mcp_connections_postgres.py`](../../api/tests/test_mcp_connections_postgres.py) | Test target: mcp connections postgres; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_mcp_schedule_selection.py`](../../api/tests/test_mcp_schedule_selection.py) | Test target: mcp schedule selection; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_memory_database_reuse.py`](../../api/tests/test_memory_database_reuse.py) | Test target: memory database reuse; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_model_capabilities.py`](../../api/tests/test_model_capabilities.py) | Test target: model capabilities; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_native_canary.py`](../../api/tests/test_native_canary.py) | Test target: native canary; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_native_canary_postgres.py`](../../api/tests/test_native_canary_postgres.py) | Test target: native canary postgres; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_openrouter_spend_guard.py`](../../api/tests/test_openrouter_spend_guard.py) | Test target: openrouter spend guard; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_operly_business_canary.py`](../../api/tests/test_operly_business_canary.py) | Test target: operly business canary; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_operly_mcp_client.py`](../../api/tests/test_operly_mcp_client.py) | Test target: operly mcp client; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_operly_workflow_dispatch.py`](../../api/tests/test_operly_workflow_dispatch.py) | Test target: operly workflow dispatch; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_ops_benchmark.py`](../../api/tests/test_ops_benchmark.py) | Test target: ops benchmark; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_orchestration.py`](../../api/tests/test_orchestration.py) | Test target: orchestration; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_persistent_graph.py`](../../api/tests/test_persistent_graph.py) | Test target: persistent graph; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_persistent_graph_postgres.py`](../../api/tests/test_persistent_graph_postgres.py) | Test target: persistent graph postgres; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_persistent_tool_canary.py`](../../api/tests/test_persistent_tool_canary.py) | Test target: persistent tool canary; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_persistent_tool_canary_postgres.py`](../../api/tests/test_persistent_tool_canary_postgres.py) | Test target: persistent tool canary postgres; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_personal_goal_tools.py`](../../api/tests/test_personal_goal_tools.py) | Test target: personal goal tools; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_personal_mcp_bridge.py`](../../api/tests/test_personal_mcp_bridge.py) | Test target: personal mcp bridge; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_personal_mcp_checkpoint_postgres.py`](../../api/tests/test_personal_mcp_checkpoint_postgres.py) | Test target: personal mcp checkpoint postgres; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_personal_quota_checkpoint.py`](../../api/tests/test_personal_quota_checkpoint.py) | Test target: personal quota checkpoint; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_progress_guard.py`](../../api/tests/test_progress_guard.py) | Test target: progress guard; inspect assertions and fixtures for the exact contract. Tests native Command callback receipts. Tests method and source evidence. Production graph overhead tests. | Indexed |
| [`test_provider_gateway.py`](../../api/tests/test_provider_gateway.py) | Test target: provider gateway; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_provider_pacing.py`](../../api/tests/test_provider_pacing.py) | Test target: provider pacing; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_sandbox_math.py`](../../api/tests/test_sandbox_math.py) | Test target: sandbox math; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_scientific_oracles.py`](../../api/tests/test_scientific_oracles.py) | Test target: scientific oracles; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_shared_hourly_quota.py`](../../api/tests/test_shared_hourly_quota.py) | Test target: shared hourly quota; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_staging_lab.py`](../../api/tests/test_staging_lab.py) | Test target: staging lab; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_subjective_monitoring.py`](../../api/tests/test_subjective_monitoring.py) | Test target: subjective monitoring; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_synthetic_business_cron.py`](../../api/tests/test_synthetic_business_cron.py) | Test target: synthetic business cron; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_universal_mcp_catalog.py`](../../api/tests/test_universal_mcp_catalog.py) | Test target: universal mcp catalog; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_usage_audit.py`](../../api/tests/test_usage_audit.py) | Test target: usage audit; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_workflow_reference_contract.py`](../../api/tests/test_workflow_reference_contract.py) | Tests canonical step envelope discovery, pre-dispatch reference validation and conditional execution. | Regression coverage; CI pending |
| [`test_workflow_catalog_100.py`](../../api/tests/test_workflow_catalog_100.py) | Test target: workflow catalog 100; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_workspace_bridge.py`](../../api/tests/test_workspace_bridge.py) | Test target: workspace bridge; inspect assertions and fixtures for the exact contract. | Indexed |

## docs

Canonical architecture, ownership, identity phases, migration and security documentation.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`MERGE_READINESS_2026-11-19.md`](../../docs/MERGE_READINESS_2026-11-19.md) | Documentation: MERGE READINESS 2026 11 19; check date and canonical status. | Indexed |
| [`identity-import-checkpoint-2026-11-25.md`](../../docs/identity-import-checkpoint-2026-11-25.md) | Documentation: identity import checkpoint 2026 11 25; check date and canonical status. | Indexed |
| [`identity-verified-google-import-activation.md`](../../docs/identity-verified-google-import-activation.md) | Verified Google import activation rollout and rollback runbook. | Reviewed |
| [`identity-migration-plan.md`](../../docs/identity-migration-plan.md) | Documentation: identity migration plan; check date and canonical status. | Indexed |
| [`identity-offline-transfer.md`](../../docs/identity-offline-transfer.md) | Documentation: identity offline transfer; check date and canonical status. | Indexed |
| [`identity-phase-b.md`](../../docs/identity-phase-b.md) | Documentation: identity phase b; check date and canonical status. | Indexed |
| [`identity-phase-d.md`](../../docs/identity-phase-d.md) | Documentation: identity phase d; check date and canonical status. | Indexed |
| [`identity-phase-e.md`](../../docs/identity-phase-e.md) | Documentation: identity phase e; check date and canonical status. | Indexed |
| [`identity-phase-f.md`](../../docs/identity-phase-f.md) | Documentation: identity phase f; check date and canonical status. | Indexed |
| [`identity-phase-g.md`](../../docs/identity-phase-g.md) | Documentation: identity phase g; check date and canonical status. | Indexed |
| [`identity-phase-h.md`](../../docs/identity-phase-h.md) | Documentation: identity phase h; check date and canonical status. | Indexed |
| [`identity-phase-i.md`](../../docs/identity-phase-i.md) | Documentation: identity phase i; check date and canonical status. | Indexed |
| [`identity-phase-j.md`](../../docs/identity-phase-j.md) | Documentation: identity phase j; check date and canonical status. | Indexed |
| [`identity-phase-k.md`](../../docs/identity-phase-k.md) | Documentation: identity phase k; check date and canonical status. | Indexed |
| [`identity-production-pending-import.md`](../../docs/identity-production-pending-import.md) | Documentation: identity production pending import; check date and canonical status. | Indexed |
| [`one-login-operational-gates.md`](../../docs/one-login-operational-gates.md) | Documentation: one login operational gates; check date and canonical status. | Indexed |
| [`one-login-web.md`](../../docs/one-login-web.md) | Documentation: one login web; check date and canonical status. | Indexed |
| [`operly-optional-oauth-mcp.md`](../../docs/operly-optional-oauth-mcp.md) | Documentation: operly optional oauth mcp; check date and canonical status. | Indexed |
| [`personal-memory-consolidation.md`](../../docs/personal-memory-consolidation.md) | Documentation: personal memory consolidation; check date and canonical status. | Indexed |
| [`platform-ownership.md`](../../docs/platform-ownership.md) | Documentation: platform ownership; check date and canonical status. | Indexed |
| [`railway-secret-ownership-cutover.md`](../../docs/railway-secret-ownership-cutover.md) | Documentation: railway secret ownership cutover; check date and canonical status. | Indexed |
| [`security-baseline.md`](../../docs/security-baseline.md) | Documentation: security baseline; check date and canonical status. | Indexed |
| [`universal-harness-v4.md`](../../docs/universal-harness-v4.md) | Documentation: universal harness v4; check date and canonical status. | Indexed |

## engineering-reports

Dated engineering evidence, not an authoritative current state.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`2026-11-07-durable-unknown-cost-holds.md`](../../engineering-reports/2026-11-07-durable-unknown-cost-holds.md) | Documentation: 2026 11 07 durable unknown cost holds; check date and canonical status. | Indexed |
| [`2026-11-07-postgres-budget-concurrency.md`](../../engineering-reports/2026-11-07-postgres-budget-concurrency.md) | Documentation: 2026 11 07 postgres budget concurrency; check date and canonical status. | Indexed |
| [`2026-11-07-tool-call-replay-gateway.md`](../../engineering-reports/2026-11-07-tool-call-replay-gateway.md) | Documentation: 2026 11 07 tool call replay gateway; check date and canonical status. | Indexed |

## evals/real_world_intents

Real-world objective cases and acceptance definitions.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`CASES.md`](../../evals/real_world_intents/CASES.md) | Documentation: CASES; check date and canonical status. | Indexed |
| [`README.md`](../../evals/real_world_intents/README.md) | Documentation: README; check date and canonical status. | Indexed |
| [`cases.json`](../../evals/real_world_intents/cases.json) | Data/configuration fixture: cases; inspect schema and consumers. | Indexed |

## identity

Identity contract and schema foundation; implementation is under api/identity.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`README.md`](../../identity/README.md) | Documentation: README; check date and canonical status. | Indexed |

## identity/contracts

Machine-readable identity contract.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`oidc-v1.json`](../../identity/contracts/oidc-v1.json) | Data/configuration fixture: oidc v1; inspect schema and consumers. | Indexed |

## identity/migrations

Initial identity schema; compare with API identity schema variants.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`0001_identity_schema.sql`](../../identity/migrations/0001_identity_schema.sql) | SQL named for 0001 identity schema; inspect statements, transaction requirements and target database before use. | Indexed |

## legacy

Retirement boundary; no active legacy assistant should be restored.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`README.md`](../../legacy/README.md) | Documentation: README; check date and canonical status. | Indexed |

## scripts

Repository maintenance and validation scripts.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`check_no_secrets.py`](../../scripts/check_no_secrets.py) | Navigation hint: check no secrets; source behavior not independently reviewed. | Indexed |

## src/dragonzpyder

Thin Python client package, not the production agent runtime.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`__init__.py`](../../src/dragonzpyder/__init__.py) | Navigation hint:   init  ; source behavior not independently reviewed. | Indexed |
| [`cli.py`](../../src/dragonzpyder/cli.py) | Navigation hint: cli; source behavior not independently reviewed. | Indexed |
| [`client.py`](../../src/dragonzpyder/client.py) | Navigation hint: client; source behavior not independently reviewed. | Indexed |
| [`config.py`](../../src/dragonzpyder/config.py) | Navigation hint: config; source behavior not independently reviewed. | Indexed |
| [`tasks.py`](../../src/dragonzpyder/tasks.py) | Navigation hint: tasks; source behavior not independently reviewed. | Indexed |

## tests

Thin client and package/UX contract tests.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`test_client.py`](../../tests/test_client.py) | Test target: client; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_config.py`](../../tests/test_config.py) | Test target: config; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_p6_approval_ux.py`](../../tests/test_p6_approval_ux.py) | Test target: p6 approval ux; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_p6_send_flow.py`](../../tests/test_p6_send_flow.py) | Test target: p6 send flow; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_p8_waiting_reply_ux.py`](../../tests/test_p8_waiting_reply_ux.py) | Test target: p8 waiting reply ux; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_package_boundary.py`](../../tests/test_package_boundary.py) | Test target: package boundary; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_tasks.py`](../../tests/test_tasks.py) | Test target: tasks; inspect assertions and fixtures for the exact contract. | Indexed |

## web

FastAPI web gateway, styles and compatibility JavaScript; React source in frontend.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`Dockerfile`](../../web/Dockerfile) | Node 22 Vite build/test stage followed by non-root Python 3.12 FastAPI runtime. | Reviewed |
| [`Procfile`](../../web/Procfile) | Navigation hint: Procfile; source behavior not independently reviewed. | Indexed |
| [`README.md`](../../web/README.md) | Documentation: README; check date and canonical status. | Indexed |
| [`account.css`](../../web/account.css) | Stylesheet: account; inspect selectors and importing page. | Indexed |
| [`app.css`](../../web/app.css) | Stylesheet: app; inspect selectors and importing page. | Indexed |
| [`chat.html`](../../web/chat.html) | Navigation hint: chat; source behavior not independently reviewed. | Indexed |
| [`companion.js`](../../web/companion.js) | Navigation hint: companion; source behavior not independently reviewed. | Indexed |
| [`dictation.js`](../../web/dictation.js) | Navigation hint: dictation; source behavior not independently reviewed. | Indexed |
| [`image-progress.mjs`](../../web/image-progress.mjs) | Navigation hint: image progress; source behavior not independently reviewed. | Indexed |
| [`main.py`](../../web/main.py) | FastAPI compiled-page server, native API and compatibility proxy dispatch, admin protection, bounded read-only operations provider adapters and security headers. | Reviewed |
| [`mesh-picker.js`](../../web/mesh-picker.js) | Navigation hint: mesh picker; source behavior not independently reviewed. | Indexed |
| [`mesh.css`](../../web/mesh.css) | Stylesheet: mesh; inspect selectors and importing page. | Indexed |
| [`mesh.js`](../../web/mesh.js) | Navigation hint: mesh; source behavior not independently reviewed. | Indexed |
| [`package.json`](../../web/package.json) | Data/configuration fixture: package; inspect schema and consumers. | Indexed |
| [`privacy.html`](../../web/privacy.html) | Navigation hint: privacy; source behavior not independently reviewed. | Indexed |
| [`requirements.txt`](../../web/requirements.txt) | Navigation hint: requirements; source behavior not independently reviewed. | Indexed |
| [`robots.txt`](../../web/robots.txt) | Navigation hint: robots; source behavior not independently reviewed. | Indexed |
| [`script.js`](../../web/script.js) | Navigation hint: script; source behavior not independently reviewed. | Indexed |
| [`sitemap.xml`](../../web/sitemap.xml) | Navigation hint: sitemap; source behavior not independently reviewed. | Indexed |
| [`terms.html`](../../web/terms.html) | Navigation hint: terms; source behavior not independently reviewed. | Indexed |
| [`ui-v1.css`](../../web/ui-v1.css) | Stylesheet: ui v1; inspect selectors and importing page. | Indexed |
| [`workspace.css`](../../web/workspace.css) | Stylesheet: workspace; inspect selectors and importing page. | Indexed |

## web/backend

Web backend handlers for mesh, voice, chat demo and security.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`__init__.py`](../../web/backend/__init__.py) | Navigation hint:   init  ; source behavior not independently reviewed. | Indexed |
| [`chat_demo.py`](../../web/backend/chat_demo.py) | Password-gated multimodal Chat Lab: session, request limits, attachment processing and central inference calls. | Reviewed |
| [`mesh.py`](../../web/backend/mesh.py) | Personal-only model catalog/chat, attachment parsing and gated image/audio/video operations; per-process quotas are not financial controls. | Reviewed |
| [`security.py`](../../web/backend/security.py) | Shared same-origin, CSRF and Personal session checks for compatibility Mesh and realtime voice. | Reviewed |
| [`voice.py`](../../web/backend/voice.py) | Compatibility WebRTC SDP exchange using server-side Personal authorization and CSRF checks. | Reviewed |

## web/backend/static

Chat demo static assets; not canonical React templates.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`app.css`](../../web/backend/static/app.css) | Stylesheet: app; inspect selectors and importing page. | Indexed |
| [`app.js`](../../web/backend/static/app.js) | Navigation hint: app; source behavior not independently reviewed. | Indexed |
| [`index.html`](../../web/backend/static/index.html) | Navigation hint: index; source behavior not independently reviewed. | Indexed |

## web/frontend

React/Vite application, build/prerender and Playwright tests.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`PROTOTYPE-REVIEW.md`](../../web/frontend/PROTOTYPE-REVIEW.md) | Documentation: PROTOTYPE REVIEW; check date and canonical status. | Indexed |
| [`README.md`](../../web/frontend/README.md) | Documentation: README; check date and canonical status. | Indexed |
| [`UI-1-RELEASE.md`](../../web/frontend/UI-1-RELEASE.md) | Documentation: UI 1 RELEASE; check date and canonical status. | Indexed |
| [`account.html`](../../web/frontend/account.html) | Navigation hint: account; source behavior not independently reviewed. | Indexed |
| [`admin.html`](../../web/frontend/admin.html) | Read-only operations tabs and bounded provider metadata UI; existing usage retained. | Indexed |
| [`app.html`](../../web/frontend/app.html) | Navigation hint: app; source behavior not independently reviewed. | Indexed |
| [`index.html`](../../web/frontend/index.html) | Navigation hint: index; source behavior not independently reviewed. | Indexed |
| [`package.json`](../../web/frontend/package.json) | Data/configuration fixture: package; inspect schema and consumers. | Indexed |
| [`playwright.config.mjs`](../../web/frontend/playwright.config.mjs) | Navigation hint: playwright.config; source behavior not independently reviewed. | Indexed |
| [`vite.config.js`](../../web/frontend/vite.config.js) | Navigation hint: vite.config; source behavior not independently reviewed. | Indexed |

## web/frontend/scripts

Frontend build validation, prerender and desktop/markdown checks.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`check-build.mjs`](../../web/frontend/scripts/check-build.mjs) | Navigation hint: check build; source behavior not independently reviewed. | Indexed |
| [`prepare-desktop.mjs`](../../web/frontend/scripts/prepare-desktop.mjs) | Navigation hint: prepare desktop; source behavior not independently reviewed. | Indexed |
| [`prerender.mjs`](../../web/frontend/scripts/prerender.mjs) | Navigation hint: prerender; source behavior not independently reviewed. | Indexed |
| [`test-desktop.mjs`](../../web/frontend/scripts/test-desktop.mjs) | Navigation hint: test desktop; source behavior not independently reviewed. | Indexed |
| [`test-markdown.mjs`](../../web/frontend/scripts/test-markdown.mjs) | Navigation hint: test markdown; source behavior not independently reviewed. | Indexed |

## web/frontend/src

React source, UI components, runtime context, markdown and voice renderer.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`AccountTemplate.jsx`](../../web/frontend/src/AccountTemplate.jsx) | Navigation hint: AccountTemplate; source behavior not independently reviewed. | Indexed |
| [`HomeTemplate.jsx`](../../web/frontend/src/HomeTemplate.jsx) | Navigation hint: HomeTemplate; source behavior not independently reviewed. | Indexed |
| [`NativeMcpCenter.jsx`](../../web/frontend/src/NativeMcpCenter.jsx) | React first-party OAuth MCP connection UI; CSRF-protected requests and opaque selected aliases, never bearer credentials. | Reviewed |
| [`NativeFileLibrary.jsx`](../../web/frontend/src/NativeFileLibrary.jsx) | Owner-scoped artifact previews, structured editing, CSV/JSON/Markdown specialized modes, immutable revision publication and linked revision navigation. | CI pending |
| [`transcript-store.js`](../../web/frontend/src/transcript-store.js) | Framework-independent transcript, retained views, receipt validation and public execution evidence shared by controller and React. | CI pending |
| [`NativeTriggers.jsx`](../../web/frontend/src/NativeTriggers.jsx) | Owner-scoped recurring/event records, explicit draft activation/cancellation and workflow detail links using canonical API. | CI pending |
| [`BinaryArtifactPreview.jsx`](../../web/frontend/src/BinaryArtifactPreview.jsx) | Bounded browser-local binary artifact readback and read-only Office, PDF and ZIP views. | Reviewed source; pending integrated validation |
| [`PersonalTemplate.jsx`](../../web/frontend/src/PersonalTemplate.jsx) | React Personal workspace and composer; hides ordinary manual tool prerequisites only on advertised automatic-tool support. | Reviewed source; pending integrated validation |
| [`LuminousShell.jsx`](../../web/frontend/src/LuminousShell.jsx) | Independent V4 layout and welcome presentation; delegates navigation and chat actions to existing controller; no new transport or grants. | Source reviewed; browser validation pending |
| [`GenerativeUI.jsx`](../../web/frontend/src/GenerativeUI.jsx) | Bounded v1 declarative response widget validation, extraction, metrics, bars and local checklists; no execution or network access. | CI and live acceptance pending |
| [`LiveRecords.jsx`](../../web/frontend/src/LiveRecords.jsx) | Fixed owner-scoped read-only source projections for version-4 generated panels; explicit load, origin checks, bounded metadata and native navigation. | CI and live acceptance pending |
| [`WidgetState.jsx`](../../web/frontend/src/WidgetState.jsx) | Explicit receipt-scoped bounded in-tab widget memory; session isolation, no disk or backend persistence. | CI pending |
| [`McpActionReview.jsx`](../../web/frontend/src/McpActionReview.jsx) | Shared native and generated exact backend-owned MCP action approval and bounded provider-question review; no generated action authority. | CI and provider acceptance pending |
| [`VoiceOrb.jsx`](../../web/frontend/src/VoiceOrb.jsx) | React-owned voice interface/lifecycle and artwork renderer integration; visual canvas does not request microphone itself. | Reviewed |
| [`WorkspaceCenter.jsx`](../../web/frontend/src/WorkspaceCenter.jsx) | React account-scoped workspace center and same-origin API requests; includes native MCP UI. | Reviewed |
| [`WorkspaceControls.jsx`](../../web/frontend/src/WorkspaceControls.jsx) | Accessible modal focus and progressive-disclosure chat controls, command palette, capture/add menus and desktop install; delegates to existing adapters. | Reviewed |
| [`admin.css`](../../web/frontend/src/admin.css) | Operations console layout, responsive navigation and distribution bars. | Indexed |
| [`admin.jsx`](../../web/frontend/src/admin.jsx) | Admin control center; bounded error-group drill-down, request checkpoint evidence and log correlation anchors. | Indexed |
| [`main.jsx`](../../web/frontend/src/main.jsx) | React mount/hydrate entrypoint selecting page by route. | Reviewed |
| [`markdown.js`](../../web/frontend/src/markdown.js) | Navigation hint: markdown; source behavior not independently reviewed. | Indexed |
| [`pages.jsx`](../../web/frontend/src/pages.jsx) | React page selection and compatibility-adapter orchestration. | Reviewed |
| [`runtime.jsx`](../../web/frontend/src/runtime.jsx) | Shared transport, immutable workspace state and request consent. | Reviewed |
| [`workspace-controller.js`](../../web/frontend/src/workspace-controller.js) | Lifecycle-owned native request orchestration, recovery and compatibility bridges; automatic ordinary tools on supported backend versions. | Reviewed |
| [`workflow-fixtures.js`](../../web/frontend/src/workflow-fixtures.js) | Synthetic natural-language workflow fixtures and strict observed root tool-order oracle. | Reviewed |
| [`voice-canvas-renderer.js`](../../web/frontend/src/voice-canvas-renderer.js) | Navigation hint: voice canvas renderer; source behavior not independently reviewed. | Indexed |
| [`voice-orb.css`](../../web/frontend/src/voice-orb.css) | Stylesheet: voice orb; inspect selectors and importing page. | Indexed |
| [`workspace-center.css`](../../web/frontend/src/workspace-center.css) | Stylesheet: workspace center; inspect selectors and importing page. | Indexed |

## web/frontend/tests

Browser-level frontend regression specs.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`app-boot.spec.js`](../../web/frontend/tests/app-boot.spec.js) | Cold-render, session-aware route restoration, theme, viewport and recovery browser fixtures. | Fixture qualification |
| [`chat-editorial.spec.js`](../../web/frontend/tests/chat-editorial.spec.js) | Test target: chat editorial.spec; inspect assertions and fixtures for the exact contract. | Indexed |
| [`files-quota.spec.js`](../../web/frontend/tests/files-quota.spec.js) | Browser regression for exact single and bulk deletion, confirmation, failure recovery, and quota refresh. | Local Chromium passed |
| [`native-routing.spec.js`](../../web/frontend/tests/native-routing.spec.js) | Test target: native routing.spec; inspect assertions and fixtures for the exact contract. Automatic tool request and progress contract test. | Indexed |
| [`sso-login-entry.spec.js`](../../web/frontend/tests/sso-login-entry.spec.js) | Test target: sso login entry.spec; inspect assertions and fixtures for the exact contract. | Indexed |
| [`ui.spec.js`](../../web/frontend/tests/ui.spec.js) | Test target: ui.spec; inspect assertions and fixtures for the exact contract. | Indexed |
| [`voice-browser-fallback.spec.js`](../../web/frontend/tests/voice-browser-fallback.spec.js) | Test target: voice browser fallback.spec; inspect assertions and fixtures for the exact contract. | Indexed |
| [`voice-orb.spec.js`](../../web/frontend/tests/voice-orb.spec.js) | Test target: voice orb.spec; inspect assertions and fixtures for the exact contract. | Indexed |
| [`workspace-center.spec.js`](../../web/frontend/tests/workspace-center.spec.js) | Test target: workspace center.spec; inspect assertions and fixtures for the exact contract. | Indexed |

## web/tests

Web proxy, security, mesh and compatibility backend tests.

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`image-progress.test.mjs`](../../web/tests/image-progress.test.mjs) | Test target: image progress.test; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_admin_protection.py`](../../web/tests/test_admin_protection.py) | Test target: admin protection; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_chat_demo.py`](../../web/tests/test_chat_demo.py) | Test target: chat demo; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_fastapi_web.py`](../../web/tests/test_fastapi_web.py) | Test target: fastapi web; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_mesh_attachments.py`](../../web/tests/test_mesh_attachments.py) | Test target: mesh attachments; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_mesh_image_generation.py`](../../web/tests/test_mesh_image_generation.py) | Test target: mesh image generation; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_mesh_model_catalogue.py`](../../web/tests/test_mesh_model_catalogue.py) | Test target: mesh model catalogue; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_native_first_party_proxy.py`](../../web/tests/test_native_first_party_proxy.py) | Test target: native first party proxy; inspect assertions and fixtures for the exact contract. | Indexed |

## Documentation infrastructure introduced after the baseline

These paths are additional to the original 427 tracked files; the generated index enumerates the exact checkout rather than relying on this baseline.

- [`.github/README.md`](../../.github/README.md) — Local directory guide.
- [`.github/workflows/README.md`](../../.github/workflows/README.md) — Local directory guide.
- [`.github/workflows/codebase-docs.yml`](../../.github/workflows/codebase-docs.yml) — Documentation CI workflow.
- [`CODEBASE.md`](../../CODEBASE.md) — Codebase navigation documentation.
- [`api/README.md`](../../api/README.md) — Local directory guide.
- [`api/agent_platform/CODE_MAP.md`](../../api/agent_platform/CODE_MAP.md) — Local directory guide.
- [`api/agent_platform/benchmarks/README.md`](../../api/agent_platform/benchmarks/README.md) — Local directory guide.
- [`api/agent_platform/evals/README.md`](../../api/agent_platform/evals/README.md) — Local directory guide.
- [`api/agent_platform/migrations/README.md`](../../api/agent_platform/migrations/README.md) — Local directory guide.
- [`api/agent_platform/reports/README.md`](../../api/agent_platform/reports/README.md) — Local directory guide.
- [`api/identity/README.md`](../../api/identity/README.md) — Local directory guide.
- [`api/tests/README.md`](../../api/tests/README.md) — Local directory guide.
- [`docs/README.md`](../../docs/README.md) — Local directory guide.
- [`docs/codebase/CHANGES.md`](../../docs/codebase/CHANGES.md) — Codebase navigation documentation.
- [`docs/codebase/FILE_INDEX.md`](../../docs/codebase/FILE_INDEX.md) — Codebase navigation documentation.
- [`docs/codebase/IMPLEMENTATION.md`](../../docs/codebase/IMPLEMENTATION.md) — Codebase navigation documentation.
- [`docs/codebase/README.md`](../../docs/codebase/README.md) — Local directory guide.
- [`engineering-reports/README.md`](../../engineering-reports/README.md) — Local directory guide.
- [`evals/README.md`](../../evals/README.md) — Local directory guide.
- [`evals/real_world_intents/CODE_MAP.md`](../../evals/real_world_intents/CODE_MAP.md) — Local directory guide.
- [`identity/CODE_MAP.md`](../../identity/CODE_MAP.md) — Local directory guide.
- [`identity/contracts/README.md`](../../identity/contracts/README.md) — Local directory guide.
- [`identity/migrations/README.md`](../../identity/migrations/README.md) — Local directory guide.
- [`legacy/CODE_MAP.md`](../../legacy/CODE_MAP.md) — Local directory guide.
- [`scripts/README.md`](../../scripts/README.md) — Local directory guide.
- [`scripts/build_codebase_index.py`](../../scripts/build_codebase_index.py) — Documentation generation, enforcement or offline fixtures.
- [`scripts/check_codebase_docs.py`](../../scripts/check_codebase_docs.py) — Documentation generation, enforcement or offline fixtures.
- [`src/README.md`](../../src/README.md) — Local directory guide.
- [`src/dragonzpyder/README.md`](../../src/dragonzpyder/README.md) — Local directory guide.
- [`tests/README.md`](../../tests/README.md) — Local directory guide.
- [`tests/test_codebase_documentation.py`](../../tests/test_codebase_documentation.py) — Documentation generation, enforcement or offline fixtures.
- [`web/CODE_MAP.md`](../../web/CODE_MAP.md) — Local directory guide.
- [`web/backend/README.md`](../../web/backend/README.md) — Local directory guide.
- [`web/backend/static/README.md`](../../web/backend/static/README.md) — Local directory guide.
- [`web/frontend/CODE_MAP.md`](../../web/frontend/CODE_MAP.md) — Local directory guide.
- [`web/frontend/scripts/README.md`](../../web/frontend/scripts/README.md) — Local directory guide.
- [`web/frontend/src/README.md`](../../web/frontend/src/README.md) — Local directory guide.
- [`web/frontend/tests/README.md`](../../web/frontend/tests/README.md) — Local directory guide.
- [`web/tests/README.md`](../../web/tests/README.md) — Local directory guide.

## Inventory synchronization — V2 and Android additions

These entries reconcile paths added after the documented baseline; Indexed descriptions are navigation hints, not behavior certification.

- [`.github/workflows/android-apk.yml`](../../.github/workflows/android-apk.yml) — Indexed; inspect source or directory guide.
- [`.github/workflows/android-benchmark.yml`](../../.github/workflows/android-benchmark.yml) — Indexed; inspect source or directory guide.
- [`.github/workflows/android-release.yml`](../../.github/workflows/android-release.yml) — Indexed; inspect source or directory guide.
- [`android/.gitignore`](../../android/.gitignore) — Excludes generated Android vector asset, keeping SVG as versioned source.
- [`android/AGENTS.md`](../../android/AGENTS.md) — Indexed; inspect source or directory guide.
- [`android/QUALIFICATION.md`](../../android/QUALIFICATION.md) — Indexed; inspect source or directory guide.
- [`android/README.md`](../../android/README.md) — Indexed; inspect source or directory guide.
- [`android/RELEASE_GATES.md`](../../android/RELEASE_GATES.md) — Indexed; inspect source or directory guide.
- [`android/app/CODE_MAP.md`](../../android/app/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/build.gradle`](../../android/app/build.gradle) — Indexed; inspect source or directory guide.
- [`android/app/src/CODE_MAP.md`](../../android/app/src/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/CODE_MAP.md`](../../android/app/src/androidTest/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/CODE_MAP.md`](../../android/app/src/androidTest/java/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/CODE_MAP.md`](../../android/app/src/androidTest/java/xyz/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/CODE_MAP.md`](../../android/app/src/androidTest/java/xyz/dragonzpyder/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/android/AccountIsolationTest.java`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/AccountIsolationTest.java) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/android/AgentRequestLifecycleTest.java`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/AgentRequestLifecycleTest.java) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/android/CODE_MAP.md`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/android/MarkdownRendererTest.kt`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/MarkdownRendererTest.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/android/MediaPayloadTest.java`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/MediaPayloadTest.java) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/android/MobileOAuthStoreTest.java`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/MobileOAuthStoreTest.java) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/android/NativeChatStateTest.java`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/NativeChatStateTest.java) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/android/NativeNavigationDrawerTest.kt`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/NativeNavigationDrawerTest.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/android/NavigationAccessibilityTest.kt`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/NavigationAccessibilityTest.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/android/PendingAgentRequestStoreTest.java`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/PendingAgentRequestStoreTest.java) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/android/ProviderSignInUiTest.java`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/ProviderSignInUiTest.java) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/android/SecurePasswordFieldTest.java`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/SecurePasswordFieldTest.java) — Indexed; inspect source or directory guide.
- [`android/app/src/androidTest/java/xyz/dragonzpyder/android/SecureSessionStoreTest.java`](../../android/app/src/androidTest/java/xyz/dragonzpyder/android/SecureSessionStoreTest.java) — Indexed; inspect source or directory guide.
- [`android/app/src/benchmark/AndroidManifest.xml`](../../android/app/src/benchmark/AndroidManifest.xml) — Indexed; inspect source or directory guide.
- [`android/app/src/benchmark/CODE_MAP.md`](../../android/app/src/benchmark/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/benchmark/java/CODE_MAP.md`](../../android/app/src/benchmark/java/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/benchmark/java/xyz/CODE_MAP.md`](../../android/app/src/benchmark/java/xyz/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/benchmark/java/xyz/dragonzpyder/CODE_MAP.md`](../../android/app/src/benchmark/java/xyz/dragonzpyder/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/benchmark/java/xyz/dragonzpyder/android/BenchmarkChatActivity.kt`](../../android/app/src/benchmark/java/xyz/dragonzpyder/android/BenchmarkChatActivity.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/benchmark/java/xyz/dragonzpyder/android/CODE_MAP.md`](../../android/app/src/benchmark/java/xyz/dragonzpyder/android/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/main/AndroidManifest.xml`](../../android/app/src/main/AndroidManifest.xml) — Indexed; inspect source or directory guide.
- [`android/app/src/main/CODE_MAP.md`](../../android/app/src/main/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/CODE_MAP.md`](../../android/app/src/main/java/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/CODE_MAP.md`](../../android/app/src/main/java/xyz/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/CODE_MAP.md`](../../android/app/src/main/java/xyz/dragonzpyder/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/AgentFileRepository.kt`](../../android/app/src/main/java/xyz/dragonzpyder/android/AgentFileRepository.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/AgentRequestViewModel.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/AgentRequestViewModel.java) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/ApiRoutePolicy.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/ApiRoutePolicy.java) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/CODE_MAP.md`](../../android/app/src/main/java/xyz/dragonzpyder/android/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/ChatPresentationState.kt`](../../android/app/src/main/java/xyz/dragonzpyder/android/ChatPresentationState.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/DragonDesignTokens.kt`](../../android/app/src/main/java/xyz/dragonzpyder/android/DragonDesignTokens.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/DragonNavigationRow.kt`](../../android/app/src/main/java/xyz/dragonzpyder/android/DragonNavigationRow.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/GoogleCredentialLogin.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/GoogleCredentialLogin.java) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/MainActivity.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/MainActivity.java) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/MarkdownDocument.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/MarkdownDocument.java) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/MarkdownRenderer.kt`](../../android/app/src/main/java/xyz/dragonzpyder/android/MarkdownRenderer.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/MathMarkup.kt`](../../android/app/src/main/java/xyz/dragonzpyder/android/MathMarkup.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/MediaPayload.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/MediaPayload.java) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/MobileOAuthStore.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/MobileOAuthStore.java) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/NativeChatView.kt`](../../android/app/src/main/java/xyz/dragonzpyder/android/NativeChatView.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/NativeCommandPalette.kt`](../../android/app/src/main/java/xyz/dragonzpyder/android/NativeCommandPalette.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/NativeVoiceSession.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/NativeVoiceSession.java) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/NativeVoiceView.kt`](../../android/app/src/main/java/xyz/dragonzpyder/android/NativeVoiceView.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/NavigationGlyph.kt`](../../android/app/src/main/java/xyz/dragonzpyder/android/NavigationGlyph.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/PendingAgentRequestStore.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/PendingAgentRequestStore.java) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/SecurePasswordField.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/SecurePasswordField.java) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/SecureSessionStore.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/SecureSessionStore.java) — Indexed; inspect source or directory guide.
- [`android/app/src/main/java/xyz/dragonzpyder/android/SessionCookies.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/SessionCookies.java) — Indexed; inspect source or directory guide.
- [`android/app/src/main/res/CODE_MAP.md`](../../android/app/src/main/res/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/main/res/drawable/ic_logo.xml`](../../android/app/src/main/res/drawable/ic_logo.xml) — Indexed; inspect source or directory guide.
- [`android/app/src/main/res/values/dialog_themes.xml`](../../android/app/src/main/res/values/dialog_themes.xml) — Indexed; inspect source or directory guide.
- [`android/app/src/main/res/xml/camera_paths.xml`](../../android/app/src/main/res/xml/camera_paths.xml) — Indexed; inspect source or directory guide.
- [`android/app/src/test/CODE_MAP.md`](../../android/app/src/test/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/test/java/CODE_MAP.md`](../../android/app/src/test/java/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/test/java/xyz/CODE_MAP.md`](../../android/app/src/test/java/xyz/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/test/java/xyz/dragonzpyder/CODE_MAP.md`](../../android/app/src/test/java/xyz/dragonzpyder/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/test/java/xyz/dragonzpyder/android/CODE_MAP.md`](../../android/app/src/test/java/xyz/dragonzpyder/android/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/app/src/test/java/xyz/dragonzpyder/android/DesignContractTest.kt`](../../android/app/src/test/java/xyz/dragonzpyder/android/DesignContractTest.kt) — Indexed; inspect source or directory guide.
- [`android/app/src/test/java/xyz/dragonzpyder/android/MarkdownDocumentTest.java`](../../android/app/src/test/java/xyz/dragonzpyder/android/MarkdownDocumentTest.java) — Indexed; inspect source or directory guide.
- [`android/app/src/test/java/xyz/dragonzpyder/android/MathMarkupTest.kt`](../../android/app/src/test/java/xyz/dragonzpyder/android/MathMarkupTest.kt) — Indexed; inspect source or directory guide.
- [`android/benchmark/CODE_MAP.md`](../../android/benchmark/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/benchmark/build.gradle`](../../android/benchmark/build.gradle) — Indexed; inspect source or directory guide.
- [`android/benchmark/src/CODE_MAP.md`](../../android/benchmark/src/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/benchmark/src/main/AndroidManifest.xml`](../../android/benchmark/src/main/AndroidManifest.xml) — Indexed; inspect source or directory guide.
- [`android/benchmark/src/main/CODE_MAP.md`](../../android/benchmark/src/main/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/benchmark/src/main/java/CODE_MAP.md`](../../android/benchmark/src/main/java/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/benchmark/src/main/java/xyz/CODE_MAP.md`](../../android/benchmark/src/main/java/xyz/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/benchmark/src/main/java/xyz/dragonzpyder/CODE_MAP.md`](../../android/benchmark/src/main/java/xyz/dragonzpyder/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/benchmark/src/main/java/xyz/dragonzpyder/benchmark/CODE_MAP.md`](../../android/benchmark/src/main/java/xyz/dragonzpyder/benchmark/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/benchmark/src/main/java/xyz/dragonzpyder/benchmark/ReleaseBenchmarks.kt`](../../android/benchmark/src/main/java/xyz/dragonzpyder/benchmark/ReleaseBenchmarks.kt) — Indexed; inspect source or directory guide.
- [`android/build.gradle`](../../android/build.gradle) — Indexed; inspect source or directory guide.
- [`android/gradle.properties`](../../android/gradle.properties) — Indexed; inspect source or directory guide.
- [`android/prepare-brand.sh`](../../android/prepare-brand.sh) — Generates native Android VectorDrawable from canonical web SVG using Python stdlib; removes stale generated PNG, retains resource identifier.
- [`android/qualify-device.sh`](../../android/qualify-device.sh) — Indexed; inspect source or directory guide.
- [`android/run-benchmarks.sh`](../../android/run-benchmarks.sh) — Indexed; inspect source or directory guide.
- [`android/settings.gradle`](../../android/settings.gradle) — Indexed; inspect source or directory guide.
- [`android/tests/ApiRoutePolicyTest.java`](../../android/tests/ApiRoutePolicyTest.java) — Indexed; inspect source or directory guide.
- [`android/tests/CODE_MAP.md`](../../android/tests/CODE_MAP.md) — Indexed; inspect source or directory guide.
- [`android/tests/SessionCookiesTest.java`](../../android/tests/SessionCookiesTest.java) — Indexed; inspect source or directory guide.
- [`android/tests/check_native_alignment.py`](../../android/tests/check_native_alignment.py) — Indexed; inspect source or directory guide.
- [`android/tests/test_native_alignment.py`](../../android/tests/test_native_alignment.py) — Indexed; inspect source or directory guide.
- [`web/frontend/src/UiIcon.jsx`](../../web/frontend/src/UiIcon.jsx) — Presentation-only 24-unit vector icon component; accessible names belong to controls; used by PersonalTemplate and WorkspaceControls.
- [`web/frontend/src/dz-mark.svg`](../../web/frontend/src/dz-mark.svg) — Canonical flat DZ geometric monogram; two closed paths, even-odd D counter, transparent background, 64-unit viewBox; read by web and Android build scripts.
- [`web/frontend/src/operly-logo-pinned.png`](../../web/frontend/src/operly-logo-pinned.png) — Unmodified official pinned Operly PNG from DragonZpyder-Landing, verified at desktop build by upstream Git blob hash; never a generated placeholder.

- [`web/frontend/src/NativeGoals.jsx`](../../web/frontend/src/NativeGoals.jsx) — Owner-scoped native goal and workflow presentation, receipt-backed DAG analysis, and cancellation controls.

- [`web/frontend/src/ui-preferences.js`](../../web/frontend/src/ui-preferences.js) — Versioned, allowlisted browser-local theme, density, text size and reduced motion configuration; rejects arbitrary CSS and authority fields, preserves existing theme key.
- [`web/frontend/src/AppearanceSettings.jsx`](../../web/frontend/src/AppearanceSettings.jsx) — Account appearance controls apply validated local preferences immediately and expose storage failures; no account or agent permission mutation.
- [`web/frontend/src/design-tokens.css`](../../web/frontend/src/design-tokens.css) — Shared neutral/accent semantic tokens and bounded motion override, imported by Personal, account and admin entrypoints.

- [`api/identity/profile_avatar.py`](../../api/identity/profile_avatar.py) — Optional Google picture URL validation, verified-provider/owner-scoped storage and bounded same-origin image readback; no arbitrary URLs, redirects or user credentials sent upstream.
- [`api/identity/schema_google_avatar_manual.sql`](../../api/identity/schema_google_avatar_manual.sql) — Operator-only nullable profile picture column and column-level update grant; no account activation or provider authority changes.
- [`api/tests/test_identity_profile_avatar.py`](../../api/tests/test_identity_profile_avatar.py) — Offline tests for exact URL allowlist, no redirects, MIME/signature/byte bounds, flag and owner-link predicate.

## Universal harness integration additions

| File | Purpose / navigation | Evidence |
| --- | --- | --- |
| [`.github/workflows/scoped-sandbox-runner.yml`](../../.github/workflows/scoped-sandbox-runner.yml) | Check Node runner syntax, scoped protocol and PostgreSQL coordination tests without allocating live VMs. | Reviewed source; pending integrated validation |
| [`api/agent_platform/artifact_formats.py`](../../api/agent_platform/artifact_formats.py) | Render bounded PDF, DOCX, XLSX and PPTX outputs from validated structured data. Embedded Unicode font, bounded local formulas and cycle checking. Excel precision and blank-cell readback. Structured reports, charts and formula-value verification. Native structural quality inspection. | Reviewed source; pending integrated validation |
| [`api/agent_platform/artifact_http.py`](../../api/agent_platform/artifact_http.py) | Authenticated owner-scoped upload, list, download and deletion; only committed artifacts visible. | Reviewed source; pending integrated validation |
| [`api/agent_platform/artifact_object_store.py`](../../api/agent_platform/artifact_object_store.py) | Private encrypted S3-compatible bytes, conditional immutable writes and bounded reads. | Reviewed source; pending integrated validation |
| [`api/agent_platform/artifacts.py`](../../api/agent_platform/artifacts.py) | Owner-bound encrypted metadata/bytes, quotas, pending reconciliation, independent readback and idempotent publication. Safe renderer error codes. Per-filename renderer repair cap. Richer authoring schemas. Quality requirement gate and receipts. Format-aware file processing. | Reviewed source; pending integrated validation |
| [`api/agent_platform/computer_admission.py`](../../api/agent_platform/computer_admission.py) | Transactional per-owner/global VM exposure holds and unresolved cleanup fences. Reconcile undispatched reservations only. Atomic stale VM claims, periodic maintenance and operator capacity headroom. Provider dispatch fence and release of explicitly never-dispatched stale holds. Optional atomic idle lease and expiry/pressure reclamation. | Reviewed source; pending integrated validation |
| [`api/agent_platform/computer_artifacts.py`](../../api/agent_platform/computer_artifacts.py) | Import selected authorized files and publish verified VM exports to immutable storage. Same-run rendered-image review. Format-aware file processing. Verified import reuse and source-bound page vision. | Reviewed source; pending integrated validation |
| [`api/agent_platform/computer_capabilities.py`](../../api/agent_platform/computer_capabilities.py) | Model-facing computer tool descriptions and declared offline template inventory; operator A/B switch; no new authority. | Source reviewed; CI/live model experiment pending |
| [`api/agent_platform/computer_filesystem.py`](../../api/agent_platform/computer_filesystem.py) | Async Deep Agents file backend over the admitted workspace shared with Python, shell, and artifact transfer. | Reviewed |
| [`api/agent_platform/computer_run.py`](../../api/agent_platform/computer_run.py) | Lazy scoped VM allocation, per-call authority, deadlines, serialization and cleanup receipts. Separate undispatched reservations from remote allocation; bounded pre-dispatch capacity and namespace readiness waits. Select global or owner-specific stale VM reconciliation. Trusted pre-reservation and durable dispatch fence. Optional warm browser-conversation reuse preserves original lifetime and hold. | Reviewed source; pending integrated validation |
| [`api/agent_platform/execution_contract.py`](../../api/agent_platform/execution_contract.py) | Shared bounded execution and exact current-turn checkpoint identification. Explicit artifact requirements and delivery evidence; project unconfirmed publication separately from answer completion. Explicit method and source evidence. Production graph overhead budget. | Reviewed source; pending integrated validation |
| [`api/agent_platform/media_policy.py`](../../api/agent_platform/media_policy.py) | Validate selected inline image/audio bytes and approved model/modality payloads without arbitrary remote URLs. | Reviewed source; pending integrated validation |
| [`api/agent_platform/media_tools.py`](../../api/agent_platform/media_tools.py) | Bind scoped media tools to capped metered provider gateway, durable attempts and verified artifact publication. | Reviewed source; pending integrated validation |
| [`api/agent_platform/migrations/20261125_shared_artifacts.sql`](../../api/agent_platform/migrations/20261125_shared_artifacts.sql) | Create encrypted artifact metadata with pending, ready and deletion lifecycle. | Reviewed source; pending integrated validation |
| [`api/agent_platform/migrations/20261126_agent_media_attempts.sql`](../../api/agent_platform/migrations/20261126_agent_media_attempts.sql) | Persist exact media invocation IDs and metered gateway receipts. | Reviewed source; pending integrated validation |
| [`api/agent_platform/migrations/20261126_computer_admission.sql`](../../api/agent_platform/migrations/20261126_computer_admission.sql) | Persist durable VM exposure and cleanup states. | Reviewed source; pending integrated validation |
| [`api/agent_platform/migrations/20261126_native_workflows.sql`](../../api/agent_platform/migrations/20261126_native_workflows.sql) | Store immutable finite workflow plan, authority reference, due timestamp, phase cursor and receipts. | Reviewed source; pending integrated validation |
| [`api/agent_platform/workflow_chains.py`](../../api/agent_platform/workflow_chains.py) | Reviewed deterministic tool contracts, discovery, result bindings and bounded execution. | Reviewed source; pending integrated validation |
| [`api/agent_platform/native_admin.py`](../../api/agent_platform/native_admin.py) | Exact opt-in owner-bound native administrator read admission and isolated audit receipt. | CI pending |
| [`api/agent_platform/native_workflows.py`](../../api/agent_platform/native_workflows.py) | Hatchet finite phase dispatch through the common checkpointed harness with owner authority, shared model budget and no blind replay. Preserve provider failure reason without replay. Align production supersteps. Periodic authenticated sandbox maintenance. Capacity wait markers, second-level due times, authorized event context and isolated triggering-file inspection. | Reviewed source; pending integrated validation |
| [`api/agent_platform/workflow_conversation.py`](../../api/agent_platform/workflow_conversation.py) | Project owner-scoped committed workflow receipts into the originating chat and reconcile direct scheduling evidence without replay. | Reviewed source; CI pending |
| [`api/agent_platform/hatchet_cron.py`](../../api/agent_platform/hatchet_cron.py) | Hatchet-native cron registration and owner-scoped occurrence grants; reuse existing native executor. | Reviewed source; pending integrated validation |
| [`api/agent_platform/event_registry.py`](../../api/agent_platform/event_registry.py) | Registered typed event schemas, ranked intent discovery, explicit semantics, classified HTTP context and validated bounded predicates. | Reviewed source; pending integrated validation |
| [`api/agent_platform/hatchet_library_events.py`](../../api/agent_platform/hatchet_library_events.py) | Common native Hatchet event publisher, outbox and typed named-task wake, explicit context/delay subscription drafts and owner-scoped dispatch. | Reviewed source; pending integrated validation |
| [`api/agent_platform/execution_journal.py`](../../api/agent_platform/execution_journal.py) | Bounded append-only execution start, callback and writer-checkpoint observations; not execution authority. | Reviewed; CI pending |
| [`api/agent_platform/run_telemetry.py`](../../api/agent_platform/run_telemetry.py) | Privacy-minimal bounded callback for observed model/tool counts, latency and token usage; cost remains gateway-owned. Provider/artifact termination codes, namespace readiness and Command receipts. Count deduplicated observed sources. | Reviewed source; pending integrated validation |
| [`api/agent_platform/tool_outcomes.py`](../../api/agent_platform/tool_outcomes.py) | Classify observed native and external tool messages, distinguish unknown effects from successful results. Recognize failed web envelopes. | Reviewed source; pending integrated validation |
| [`api/agent_platform/tool_relevance.py`](../../api/agent_platform/tool_relevance.py) | Rank authorized metadata conservatively and abstain on ambiguous matching. | Reviewed source; pending integrated validation |
| [`api/tests/test_authoring_skills.py`](../../api/tests/test_authoring_skills.py) | Reviewed authoring skill and native artifact requirement regressions retained from retired routing tests. | Reviewed source; CI pending |
| [`api/tests/test_native_admin.py`](../../api/tests/test_native_admin.py) | Native administrator intent, role revalidation, isolation and chat/voice receipt tests. | CI pending |
| [`api/tests/test_native_harness_extensions.py`](../../api/tests/test_native_harness_extensions.py) | Exercise voice event idempotency, model escalation, media schema and generic workflow plan checks. Covers fallback, reservation cleanup, capacity waits and authority revocation. Tests global reconciliation routing. Approved builder route tests. Visual review scope tests. Benchmark approval and evidence tests. Missing cost benchmark test. Tests pre-reservation dispatch order. | Reviewed source; pending integrated validation |
| [`api/tests/test_native_workflows_postgres.py`](../../api/tests/test_native_workflows_postgres.py) | Test workflow phase recovery and media artifact readback using real PostgreSQL and scripted providers. Tests exclusive retry leases, early/delayed wakes and context grants. | Reviewed source; pending integrated validation |
| [`api/tests/test_hatchet_cron.py`](../../api/tests/test_hatchet_cron.py) | Offline Hatchet SDK mocks, explicit cron grants, occurrence fencing and cancellation tests. | Reviewed source; pending integrated validation |
| [`api/tests/test_hatchet_library_events.py`](../../api/tests/test_hatchet_library_events.py) | Offline common schema/filter, explicit confirmation, event provenance, ownership, replay, second-level timing and triggering-file handoff/inspection tests. | Reviewed source; pending integrated validation |
| [`api/tests/test_shared_artifacts.py`](../../api/tests/test_shared_artifacts.py) | Test deterministic document rendering, encrypted storage policy and object transport. Tests Unicode typography and local arithmetic. Decimal and retry isolation tests. Structured authoring and formula oracle tests. Structural quality tests. Format-aware file processing. PDF render and skill tests. | Reviewed source; pending integrated validation |
| [`api/tests/test_shared_artifacts_postgres.py`](../../api/tests/test_shared_artifacts_postgres.py) | Test real PostgreSQL isolation, immutable publication, object reconciliation and VM admission using simulated external services. Covers concurrent stale allocation claims and retained uncertain holds. Tests undispatched recovery. | Reviewed source; pending integrated validation |
| [`apps/sandbox_runner/README.md`](../../apps/sandbox_runner/README.md) | Navigation guide for isolated execution service and its gated protocol. OCR template contract. | Reviewed source; pending integrated validation |
| [`apps/sandbox_runner/Dockerfile.namespace`](../../apps/sandbox_runner/Dockerfile.namespace) | Dedicated Railway service image; no runtime Docker access | Source; live qualification pending |
| [`apps/sandbox_runner/dz_runtime.py`](../../apps/sandbox_runner/dz_runtime.py) | Image-owned system Chromium launcher, software WebGL option and native CAD paths | Source; real namespace qualification pending |
| [`apps/sandbox_runner/mcp_runner.mjs`](../../apps/sandbox_runner/mcp_runner.mjs) | Fixed private signed MCP host dispatch with distinct UID, limits and no user Computer session. | CI/live pending |
| [`apps/sandbox_runner/mcp_runner.test.mjs`](../../apps/sandbox_runner/mcp_runner.test.mjs) | Fixed-operation and bounded receipt regression tests. | CI pending |
| [`apps/sandbox_runner/namespace_entry.mjs`](../../apps/sandbox_runner/namespace_entry.mjs) | Fail-closed qualification and namespace-only entrypoint | Source; live qualification pending |
| [`apps/sandbox_runner/COMPUTER_RUNTIME_REFACTOR.md`](../../apps/sandbox_runner/COMPUTER_RUNTIME_REFACTOR.md) | Development refactor security, benchmark and acceptance matrix | Draft qualification |
| [`apps/sandbox_runner/multishell_qualification.mjs`](../../apps/sandbox_runner/multishell_qualification.mjs) | Exact-image ten-command, two-owner Linux namespace qualification | Credential-free CI |
| [`apps/sandbox_runner/namespace_backend.mjs`](../../apps/sandbox_runner/namespace_backend.mjs) | Bounded native Linux namespace execution and qualification | Source; live qualification pending |
| [`apps/sandbox_runner/namespace_guest.py`](../../apps/sandbox_runner/namespace_guest.py) | Private PID-1 guest supervisor and snapshot handling | Source; live qualification pending |
| [`apps/sandbox_runner/namespace_launch.py`](../../apps/sandbox_runner/namespace_launch.py) | Fixed parent-death watchdog launcher | Source; live qualification pending |
| [`apps/sandbox_runner/namespace_backend.test.mjs`](../../apps/sandbox_runner/namespace_backend.test.mjs) | Namespace policy and durable PostgreSQL fencing tests | Source; live qualification pending |
| [`apps/sandbox_runner/computer_tool.py`](../../apps/sandbox_runner/computer_tool.py) | Bound VM shell/Python output, file reads and exports; reject symlink traversal and clean process groups. | Reviewed source; pending integrated validation |
| [`apps/sandbox_runner/package-lock.json`](../../apps/sandbox_runner/package-lock.json) | Pin sandbox runner SDK, PostgreSQL client and transitive Node dependencies. | Reviewed source; pending integrated validation |
| [`apps/sandbox_runner/package.json`](../../apps/sandbox_runner/package.json) | Configure scoped runner Node package and tests. | Reviewed source; pending integrated validation |
| [`apps/sandbox_runner/scope.mjs`](../../apps/sandbox_runner/scope.mjs) | Validate immutable personal/workspace scope, lifetime, operation allowlist and argument bounds. | Reviewed source; pending integrated validation |
| [`apps/sandbox_runner/scope.test.mjs`](../../apps/sandbox_runner/scope.test.mjs) | Offline scope/protocol and disposable PostgreSQL multi-client coordination fixtures. | Reviewed source; pending integrated validation |
| [`apps/sandbox_runner/coordination.mjs`](../../apps/sandbox_runner/coordination.mjs) | Dedicated PostgreSQL replay ledger, persistent scoped operation claims and token-fenced completion. | Reviewed source; CI and live validation pending |
| [`apps/sandbox_runner/server.mjs`](../../apps/sandbox_runner/server.mjs) | Authenticate signed scoped VM requests, isolate networking, transfer bounded result files and apply shared or single-process coordination. English OCR template package. | Reviewed source; pending integrated validation |
| [`apps/sandbox_runner/trace_export.mjs`](../../apps/sandbox_runner/trace_export.mjs) | Optional authenticated runner operation span export with bounded queue and partial-success accounting. | Reviewed source; pending integrated validation |
| [`apps/sandbox_runner/server_ready.mjs`](../../apps/sandbox_runner/server_ready.mjs) | Start and warm runner with readiness checks and propagate known allocation cleanup outcomes. | Reviewed source; pending integrated validation |
| [`apps/README.md`](../../apps/README.md) | Navigation guide for isolated execution service and its gated protocol. | Reviewed source; pending integrated validation |

## Modular voice additions

| File | Purpose | Evidence |
| --- | --- | --- |
| [`api/agent_platform/modular_voice.py`](../../api/agent_platform/modular_voice.py) | Historical LiveKit room end and expiry cleanup only. | Reviewed |
| [`api/agent_platform/migrations/20261126_modular_voice.sql`](../../api/agent_platform/migrations/20261126_modular_voice.sql) | Extend native voice session ledger for modular transport, hashed room nonce and original session authority. | Reviewed |
| [`web/frontend/src/modular-voice.js`](../../web/frontend/src/modular-voice.js) | Connect and publish microphone, attach remote audio, receive room-scoped result events. | Reviewed |
| [`api/tests/test_modular_voice.py`](../../api/tests/test_modular_voice.py) | Historical LiveKit room end and expiry cleanup only. | Reviewed |

## OpenRouter-only voice additions

| File | Purpose | Evidence |
| --- | --- | --- |
| [`api/agent_platform/openrouter_voice.py`](../../api/agent_platform/openrouter_voice.py) | Browser-owned session admission, bounded mono PCM utterances, canonical chat ledger handoff, exact committed answer segments and replay fences. OpenRouter Whisper Turbo and Kokoro are reviewed fixed defaults. | Reviewed |
| [`api/agent_platform/migrations/20261126_openrouter_voice.sql`](../../api/agent_platform/migrations/20261126_openrouter_voice.sql) | Durable turn and per-segment attempt fences; no recordings or duplicated transcript storage. | Reviewed |
| [`web/frontend/src/openrouter-voice.js`](../../web/frontend/src/openrouter-voice.js) | Local AudioWorklet microphone capture, energy VAD with pre-roll, 16 kHz WAV resampling, bounded one-at-a-time turns, prefetch one committed speech segment and stop audio on interruption. | Reviewed |
| [`api/tests/test_openrouter_voice.py`](../../api/tests/test_openrouter_voice.py) | Offline WAV, modality, session authority, capped key, production Fish S3 Pro routing and redacted metering contracts. | Reviewed |
| [`test-workflow-fixtures.mjs`](../../web/frontend/scripts/test-workflow-fixtures.mjs) | Unit checks for workflow fixture generation, receipt order, recovery and incomplete traces. | Reviewed |
| [`web/frontend/scripts/test-openrouter-voice.mjs`](../../web/frontend/scripts/test-openrouter-voice.mjs) | Offline WAV encoding, silence/pause and short-noise detector checks. | Reviewed |
| [`live-acceptance.mjs`](../../web/frontend/scripts/live-acceptance.mjs) | Explicit staging-only real Chromium login, owner isolation, computer artifact and voice provider qualification runner; requires operator test accounts and exact release attestation. | Live run pending |


### Admin account analytics

The native admin activity report reads aggregate account states, native signup counts and unexpired session counts using the existing restricted identity database role in a read-only transaction, excluding operator test identities. Distinct request owners are counted across the selected interval, not by summing daily counts. Sessions are not devices or online presence; device/country/referral data are not provided by these stores. No new grants or credentials. CI and live data verification pending.


### Recent client distribution

Recent traffic now projects Railway clientUa to coarse device, OS and browser/client counts for the bounded deployment request sample. Unknown or ambiguous UA is explicitly classified; no raw UA or IP is emitted or stored. Request counts are not device or user counts. No country lookup or acquisition tracking; Railway edge region is not visitor country. Source field documented at https://docs.railway.com/cli/logs; credential-backed provider verification pending.


### Runtime configuration control

Admin Configuration compares reviewed source gate names with API/Web process state and Railway desired-state projection for API/Web/Worker. Existing admin token authenticates API read; native allowlist and same-origin CSRF protect a narrow API-only Railway upsert of web search, fetch, and native chat memory recall. Default-on memory recall retains existing consent and saved-memory management; no permission or budget bypass, no secret or arbitrary variable editor. Railway accepts desired state, not proof of rollout; process SHA and flags refreshed separately. Audit records go to server logs, not an immutable audit ledger. Worker live state and exhaustive repo-wide capability inventory remain pending. Existing project tokens are required on Web; no token creation or live configuration change performed.


### Operations overview and inventory

Add a first-page coverage overview with independent provider checks, GitHub develop tracked-tree inventory with filtering and pagination, optional deployed commit metadata, runtime API literal gate references, bounded campaign tags and optional local MMDB country lookup. Countries are coarse estimates from Railway edge logs, no external IP lookup or raw IP response; requires separately provisioned licensed MMDB path. No data mutation or paid inference by overview. Provider metadata is best effort and not proof of health. Source inventory is not exhaustive behavioral proof. CI and live checks pending.


Expand historic and recent HTTP analytics to selected public services in both DragonZpyder and Operly; fixed project/service allowlist, no arbitrary provider targets. Overview checks history separately for each. Tests cover rejection of unknown project and private service selections. Production verification pending.


| File | Responsibility | Status |
|---|---|---|
| [`api/agent_platform/inference_telemetry.py`](../../api/agent_platform/inference_telemetry.py) | Server-derived request correlation, model role/phase metadata and authenticated gateway trace attributes. Decision correlation. | Implemented; live validation pending |

| [`api/agent_platform/file_skills.py`](../../api/agent_platform/file_skills.py) | Format-aware processing registry and fixed isolated extraction program with source locations, bounds and honest limitations. Read/transform/generate/verify and fixed PDF rendering/OCR. | Reviewed source; pending integrated validation |

### V4 appearance increment
- [`api/agent_platform/product_appearance.py`](../../api/agent_platform/product_appearance.py) — owner-bound deterministic appearance storage, HTTP/tool contract and guidance.
- [`api/tests/test_product_appearance.py`](../../api/tests/test_product_appearance.py) — isolated contract fixtures.
- [`web/frontend/src/ProductAppearance.jsx`](../../web/frontend/src/ProductAppearance.jsx) — revisioned appearance read/write and validated React projection.

### Unified Personal context increment
- [`api/agent_platform/user_context.py`](../../api/agent_platform/user_context.py) — lazy scoped facade and model-safe projections.
- [`api/tests/test_user_context.py`](../../api/tests/test_user_context.py) — mock contract fixtures.

## api/auth — browser request authentication

| File | Purpose | Status |
| --- | --- | --- |
| [`api/auth/README.md`](../../api/auth/README.md) | Request authentication guide | CI pending |
| [`api/auth/__init__.py`](../../api/auth/__init__.py) | Principal package export | CI pending |
| [`api/auth/dependencies.py`](../../api/auth/dependencies.py) | Canonical cookie, Origin and CSRF resolution | CI pending |
| [`api/auth/principal.py`](../../api/auth/principal.py) | Immutable authenticated subject | CI pending |
| [`api/tests/test_identity_request_dependencies.py`](../../api/tests/test_identity_request_dependencies.py) | Browser principal regression tests | CI pending |

### Configuration-only MCP onboarding
- [`api/tests/test_dynamic_mcp_onboarding.py`](../../api/tests/test_dynamic_mcp_onboarding.py) — offline provider configuration, metadata-grant and discovery regression tests.
- [`docs/codebase/MCP_CONFIGURATION_ONBOARDING.md`](../../docs/codebase/MCP_CONFIGURATION_ONBOARDING.md) — configuration and rollout contract, limitations and qualification requirements.


### Web Surface / GenUI v7 responsibility update
Existing paths (no tracked-file additions): `api/agent_platform/harness.py`, `api/agent_platform/capability_hub.py`, `api/agent_platform/first_party_chat.py`, `web/main.py`, `web/frontend/src/GenerativeUI.jsx`, `web/frontend/src/WidgetState.jsx` implement scoped schema discovery and bounded composition. Existing harness, proxy and Playwright regressions cover scope/rendering; CI pending.

### Web artifact and evidence presentation update
`web/frontend/src/NativeFileLibrary.jsx`, `web/frontend/src/PersonalTemplate.jsx`, `web/frontend/tests/native-routing.spec.js`, `.github/workflows/web.yml`: HTML preview, evidence labels, owner-known file link normalization and Linux/Windows browser qualification; no new tracked paths. See change records for security boundaries and pending acceptance.

### Explicit surface and execution outcome update
Existing paths: `web/main.py`, `web/frontend/src/runtime.jsx`, `web/frontend/src/workspace-controller.js`, `api/agent_platform/first_party_chat.py`, `web/frontend/src/transcript-store.js`, `web/frontend/src/PersonalTemplate.jsx`, `web/frontend/src/GenerativeUI.jsx`, and existing API/Web/Playwright tests implement explicit surface routing and public outcome projection. No new files or runtime service.

### Self-hosted Web typography

- [`web/frontend/src/fonts/inter.ttf`](../../web/frontend/src/fonts/inter.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/inter-OFL.txt`](../../web/frontend/src/fonts/inter-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/manrope.ttf`](../../web/frontend/src/fonts/manrope.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/manrope-OFL.txt`](../../web/frontend/src/fonts/manrope-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/dmsans.ttf`](../../web/frontend/src/fonts/dmsans.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/dmsans-OFL.txt`](../../web/frontend/src/fonts/dmsans-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/outfit.ttf`](../../web/frontend/src/fonts/outfit.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/outfit-OFL.txt`](../../web/frontend/src/fonts/outfit-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/roboto.ttf`](../../web/frontend/src/fonts/roboto.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/roboto-OFL.txt`](../../web/frontend/src/fonts/roboto-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/opensans.ttf`](../../web/frontend/src/fonts/opensans.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/opensans-OFL.txt`](../../web/frontend/src/fonts/opensans-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/ibmplexsans.ttf`](../../web/frontend/src/fonts/ibmplexsans.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/ibmplexsans-OFL.txt`](../../web/frontend/src/fonts/ibmplexsans-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/lato.ttf`](../../web/frontend/src/fonts/lato.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/lato-OFL.txt`](../../web/frontend/src/fonts/lato-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/lora.ttf`](../../web/frontend/src/fonts/lora.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/lora-OFL.txt`](../../web/frontend/src/fonts/lora-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/ebgaramond.ttf`](../../web/frontend/src/fonts/ebgaramond.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/ebgaramond-OFL.txt`](../../web/frontend/src/fonts/ebgaramond-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/cinzel.ttf`](../../web/frontend/src/fonts/cinzel.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/cinzel-OFL.txt`](../../web/frontend/src/fonts/cinzel-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/jost.ttf`](../../web/frontend/src/fonts/jost.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/jost-OFL.txt`](../../web/frontend/src/fonts/jost-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/urbanist.ttf`](../../web/frontend/src/fonts/urbanist.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/urbanist-OFL.txt`](../../web/frontend/src/fonts/urbanist-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/plusjakartasans.ttf`](../../web/frontend/src/fonts/plusjakartasans.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/plusjakartasans-OFL.txt`](../../web/frontend/src/fonts/plusjakartasans-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/jetbrainsmono.ttf`](../../web/frontend/src/fonts/jetbrainsmono.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/jetbrainsmono-OFL.txt`](../../web/frontend/src/fonts/jetbrainsmono-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/firacode.ttf`](../../web/frontend/src/fonts/firacode.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/firacode-OFL.txt`](../../web/frontend/src/fonts/firacode-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/sourcecodepro.ttf`](../../web/frontend/src/fonts/sourcecodepro.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/sourcecodepro-OFL.txt`](../../web/frontend/src/fonts/sourcecodepro-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/notosans.ttf`](../../web/frontend/src/fonts/notosans.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/notosans-OFL.txt`](../../web/frontend/src/fonts/notosans-OFL.txt) — Original font license notice.
- [`web/frontend/src/fonts/notosansdevanagari.ttf`](../../web/frontend/src/fonts/notosansdevanagari.ttf) — Bundled upstream licensed font.
- [`web/frontend/src/fonts/notosansdevanagari-OFL.txt`](../../web/frontend/src/fonts/notosansdevanagari-OFL.txt) — Original font license notice.
- [`web/frontend/src/FontCatalog.js`](../../web/frontend/src/FontCatalog.js) — Web font catalog and provenance documentation.
- [`web/frontend/src/fonts/README.md`](../../web/frontend/src/fonts/README.md) — Web font catalog and provenance documentation.

### Surface registry

- [`api/agent_platform/surfaces/registry.py`](../../api/agent_platform/surfaces/registry.py) — Server-owned Surface declarations and scoped discovery.
- [`api/agent_platform/surfaces/web.py`](../../api/agent_platform/surfaces/web.py) — Server-owned Surface declarations and scoped discovery.
- [`api/tests/test_surface_registry.py`](../../api/tests/test_surface_registry.py) — Surface binding and lazy dependency regression tests.
- [`api/agent_platform/surfaces/__init__.py`](../../api/agent_platform/surfaces/__init__.py) — Server-owned Surface declarations and scoped discovery.
- [`api/agent_platform/surfaces/README.md`](../../api/agent_platform/surfaces/README.md) — Surface directory guide and dependency boundary.

- [`web/frontend/src/draft-storage.js`](../../web/frontend/src/draft-storage.js) — Tab-local account-scoped unsent text recovery; no attachment or permission persistence.

- [`web/frontend/src/WorkflowReview.jsx`](../../web/frontend/src/WorkflowReview.jsx) — Native exact workflow proposal review, layered dependency graph, local validated revision draft and confirmation control.

- [`web/frontend/package-lock.json`](../../web/frontend/package-lock.json) — npm-generated frontend dependency graph used by CI and production Docker.

- [`api/agent_platform/surfaces/android.py`](../../api/agent_platform/surfaces/android.py) — Native Android text presentation contract and lazy Surface discovery tool.

- [`web/frontend/src/workspace-layout.js`](../../web/frontend/src/workspace-layout.js) — Bounded layout and source verification helpers.
- [`web/frontend/src/shared-table-views.js`](../../web/frontend/src/shared-table-views.js) — Bounded ACL-authorized shared table draft projections, numeric analysis, chart pagination and exact successor write receipts.
- [`web/frontend/src/adaptive-workspace-policy.js`](../../web/frontend/src/adaptive-workspace-policy.js) — Bounded task evidence classification, reusable native account templates, independent feedback, required-panel selection and local presentation commands.
- [`web/frontend/src/workspace-ui-copy.js`](../../web/frontend/src/workspace-ui-copy.js) — Five-language bounded workspace layout control copy and direction.
- [`web/frontend/src/cad-box.js`](../../web/frontend/src/cad-box.js) — Analytic rectangular prism STEP generation and local kernel dimension acceptance predicate.
- [`web/frontend/src/extension-table.js`](../../web/frontend/src/extension-table.js) — Pure bounded extension table validation and exact-read cell edit staging.
- [`web/frontend/src/budget-state.js`](../../web/frontend/src/budget-state.js) — Bounded declarative budget schema, exact minor-unit scenario calculation and typed dataset projection.
- [`web/frontend/src/BudgetWorkspace.jsx`](../../web/frontend/src/BudgetWorkspace.jsx) — Native chat/docked budget editor with live comparisons, explicit atomic conversation save and recovery.
- [`web/frontend/src/budget-workspace.css`](../../web/frontend/src/budget-workspace.css) — Scoped responsive budget controls, charts and accessibility.
- [`web/frontend/src/component-contracts.js`](../../web/frontend/src/component-contracts.js) — Versioned catalog for existing GenUI types and safe placement policy; checked against server surface and renderers.
- [`web/frontend/src/spatial-mesh.js`](../../web/frontend/src/spatial-mesh.js) — Validated STL and 3DXML tessellations, assembly transforms and deterministic camera/gesture actions.
- [`web/frontend/src/cad-worker.js`](../../web/frontend/src/cad-worker.js) — Single-job, local Open CASCADE STEP tessellation worker with bounded output.
- [`web/frontend/src/SpatialArtifactPreview.jsx`](../../web/frontend/src/SpatialArtifactPreview.jsx) — Local Three.js mesh preview, metadata fallback and accessible display controls.
- [`web/frontend/src/WorkspaceDesk.jsx`](../../web/frontend/src/WorkspaceDesk.jsx) — Research desk presentation controller and trusted panels.

- [`web/frontend/src/native-mcp-controls.js`](../../web/frontend/src/native-mcp-controls.js) — Bounded live-schema form projection, typed local cross-provider handoff and verified receipt-derived result views.
- [`web/frontend/src/NativeMcpWorkspace.jsx`](../../web/frontend/src/NativeMcpWorkspace.jsx) — Native connected tool workbench and dockable GenUI tool components, explicit read/approval and scoped lifecycle.
- [`web/frontend/src/McpAppHost.jsx`](../../web/frontend/src/McpAppHost.jsx) — Official MCP Apps bridge, isolated view lifecycle and reviewed browser read actions.

### Google Workspace MCP provider increment
- [`api/agent_platform/google_workspace_mcp.py`](../../api/agent_platform/google_workspace_mcp.py) — Pinned opt-in Google service profiles and OAuth parameters; live qualification pending.
- [`api/tests/test_google_workspace_mcp.py`](../../api/tests/test_google_workspace_mcp.py) — Offline provider registry and token endpoint boundary tests.
- [`docs/codebase/GOOGLE_WORKSPACE_MCP_ROLLOUT.md`](../../docs/codebase/GOOGLE_WORKSPACE_MCP_ROLLOUT.md) — Deployment prerequisites and remaining qualification.


### Workflow capability contracts

- [`api/tests/test_workflow_capability_bindings.py`](../../api/tests/test_workflow_capability_bindings.py) — Provider-neutral execution and durable plan acceptance tests.
- [`docs/workflow-capability-resolution.md`](../../docs/workflow-capability-resolution.md) — Incremental capability migration and remaining qualification.

- [`api/agent_platform/external_callers.py`](../../api/agent_platform/external_callers.py) — Authenticated external MCP tool injection and request fencing.
- [`api/tests/test_external_callers.py`](../../api/tests/test_external_callers.py) — External caller configuration and isolation tests.

- [`api/agent_platform/workflow_providers.py`](../../api/agent_platform/workflow_providers.py) — Trusted durable provider composition and scoped reconstruction.

- [`api/agent_platform/external_workflows.py`](../../api/agent_platform/external_workflows.py) — Caller-owned renewable grant and durable workflow ledger adapter.
- [`api/tests/test_external_workflows.py`](../../api/tests/test_external_workflows.py) — Exact grant and external workflow scope regression tests.


### Reactive workspace foundation

- [`web/frontend/src/workspace-state.js`](../../web/frontend/src/workspace-state.js) — Bounded shared session-local numeric worksheet state with conversation and response scope.

- [`web/frontend/src/workbook-calc.js`](../../web/frontend/src/workbook-calc.js) — Bounded local arithmetic/SUM evaluation of retained native workbook specifications, without executing formula code.

- [`api/agent_platform/workspace_card_actions.py`](../../api/agent_platform/workspace_card_actions.py) — Owner-bound persisted source selection and fixed native card operations.
- [`api/agent_platform/workspace_results.py`](../../api/agent_platform/workspace_results.py) — Workspace result validation, fixed error categories and bounded native card projection.
- [`web/frontend/src/WorkspaceResultCards.jsx`](../../web/frontend/src/WorkspaceResultCards.jsx) — Native receipt-derived Gmail, Calendar and document presentation.

- [`web/frontend/scripts/test-workspace-runtime.mjs`](../../web/frontend/scripts/test-workspace-runtime.mjs) — Recursive layout, shared state, local gestures and spatial kernel tests.
- [`web/frontend/scripts/cad-test-cube.stp`](../../web/frontend/scripts/cad-test-cube.stp) — Test-only upstream OCCT STEP cube fixture.
- [`api/agent_platform/office_package_editor.py`](../../api/agent_platform/office_package_editor.py) — Bounded package-preserving Office field editor.

## Universal artifact and media interoperability

- [`api/agent_platform/mcp_artifact_binding.py`](../../api/agent_platform/mcp_artifact_binding.py) — Define reviewed provider-specific artifact binding and bounded Gmail attachment materialization.
- [`api/agent_platform/media_composition.py`](../../api/agent_platform/media_composition.py) — Provide deterministic FFmpeg probing, muxing and duration and decode validation.
- [`api/tests/test_cross_capability_media.py`](../../api/tests/test_cross_capability_media.py) — Exercise run-scoped artifact access, composition validation and inference recovery.
- [`api/tests/test_mcp_artifact_binding.py`](../../api/tests/test_mcp_artifact_binding.py) — Exercise reviewed attachment binding, immutable metadata and authority failures.
- [`apps/sandbox_runner/tests/mcp_artifact_transport.test.mjs`](../../apps/sandbox_runner/tests/mcp_artifact_transport.test.mjs) — Exercise private attachment route size, destination and action constraints.
- [`docs/codebase/UNIVERSAL_ARTIFACT_MEDIA_RECOVERY.md`](../../docs/codebase/UNIVERSAL_ARTIFACT_MEDIA_RECOVERY.md) — Capability design, limitations and qualification plan.
- [`apps/sandbox_runner/tests/README.md`](../../apps/sandbox_runner/tests/README.md) — Runner test directory guide.

- [`api/agent_platform/computer_workspace_recovery.py`](../../api/agent_platform/computer_workspace_recovery.py) — Private isolated workspace archive capture, validation and reconstruction.

- [`api/agent_platform/effect_reconciliation.py`](../../api/agent_platform/effect_reconciliation.py) — Exact-attempt proof registry, durable observations and native readback reconciliation.

- [`api/agent_platform/foreground_recovery.py`](../../api/agent_platform/foreground_recovery.py) — Authenticated foreground recovery worker, operation reconciliation, original capability ceilings and bounded successor dispatch.

## CPU workstation qualification

| File | Purpose | Evidence |
| --- | --- | --- |
| [`.github/workflows/cpu-workstation.yml`](../../.github/workflows/cpu-workstation.yml) | Build exact CPU workstation image and run credential-free media, runner and namespace qualification. | Candidate; CI and live qualification pending |
| [`api/agent_platform/video_review.py`](../../api/agent_platform/video_review.py) | Sample decoded video frames and bounded audio diagnostics with exact source digest and restricted demuxers. | Candidate; CI and live qualification pending |
| [`api/tests/test_workstation_video_review.py`](../../api/tests/test_workstation_video_review.py) | Test low frame rates, mismatched audio duration and rejection of disguised playlists. | Candidate; CI and live qualification pending |
| [`apps/sandbox_runner/workstation_extended_qualification.mjs`](../../apps/sandbox_runner/workstation_extended_qualification.mjs) | Exercise CAD, Blender, offline speech, web packages and multi-minute execution in a synthetic namespace. | Candidate; CI and live qualification pending |
| [`apps/sandbox_runner/persistent_recovery_qualification.mjs`](../../apps/sandbox_runner/persistent_recovery_qualification.mjs) | Confirm isolated owner disk recovery after interrupted execution and container restart. | Candidate; CI and live qualification pending |
| [`apps/sandbox_runner/test_runtime_expansion.py`](../../apps/sandbox_runner/test_runtime_expansion.py) | Credential-free shared interpreter, process diagnostics and resource policy unit tests. | Source; local unit tests passed |
| [`apps/sandbox_runner/workstation_qualification.mjs`](../../apps/sandbox_runner/workstation_qualification.mjs) | Verify CPU package imports, Cairo math rendering, LaTeX and decode inside a synthetic namespace. | Candidate; CI and live qualification pending |

- [`web/frontend/src/ProjectDeletionReview.jsx`](../../web/frontend/src/ProjectDeletionReview.jsx) — Explicit project deletion impact, current review confirmation and exact receipt.
- [`web/frontend/src/PersonalMemoryControls.jsx`](../../web/frontend/src/PersonalMemoryControls.jsx) — Account memory consent controls, digest-bound correction, explicit preference review; no silent storage or automatic execution.
- [`api/tests/test_personal_knowledge.py`](../../api/tests/test_personal_knowledge.py) — Two-owner memory, correction, consent, conflict and bounded history search fixtures.
- [`android/app/src/main/java/xyz/dragonzpyder/android/PersonalMemoryContract.java`](../../android/app/src/main/java/xyz/dragonzpyder/android/PersonalMemoryContract.java) — Native account memory settings, exact correction and readback receipt validation.

### Conversational voice runtime
- [`api/agent_platform/fish_key_budget.py`](../../api/agent_platform/fish_key_budget.py) — Provider key scope and credit admission.
- [`api/agent_platform/fish_realtime_protocol.py`](../../api/agent_platform/fish_realtime_protocol.py) — Bounded MessagePack media protocol.
- [`api/agent_platform/fish_realtime_transport.py`](../../api/agent_platform/fish_realtime_transport.py) — Metered WebSocket recognition and synthesis.
- [`api/agent_platform/fish_voice_discussion.py`](../../api/agent_platform/fish_voice_discussion.py) — Read-only conversation and semantic routing.
- [`api/agent_platform/fish_voice_policy.py`](../../api/agent_platform/fish_voice_policy.py) — Durable budget and encrypted context policy.
- [`api/agent_platform/fish_voice_preview.py`](../../api/agent_platform/fish_voice_preview.py) — Canonical conversational speech previews.
- [`api/agent_platform/fish_voice_progress.py`](../../api/agent_platform/fish_voice_progress.py) — Read-only execution progress projection.
- [`api/agent_platform/fish_voice_session.py`](../../api/agent_platform/fish_voice_session.py) — Authenticated recognition and speech orchestration.
- [`api/agent_platform/migrations/20261216_fish_voice_continuity.sql`](../../api/agent_platform/migrations/20261216_fish_voice_continuity.sql) — Enhanced voice context and budget schema.
- [`api/tests/test_fish_key_budget.py`](../../api/tests/test_fish_key_budget.py) — Provider budget regression cases.
- [`api/tests/test_fish_realtime_protocol.py`](../../api/tests/test_fish_realtime_protocol.py) — Protocol event regression cases.
- [`api/tests/test_fish_realtime_transport.py`](../../api/tests/test_fish_realtime_transport.py) — Transport and cancellation regression cases.
- [`api/tests/test_fish_voice_discussion.py`](../../api/tests/test_fish_voice_discussion.py) — Discussion concurrency regression cases.
- [`api/tests/test_fish_voice_policy.py`](../../api/tests/test_fish_voice_policy.py) — Policy and routing regression cases.
- [`docs/voice-conversational-rollout.md`](../../docs/voice-conversational-rollout.md) — Evaluation controls and release gates.

## Product-neutral runtime design proposal

- [`docs/product-neutral-runtime-design.md`](../../docs/product-neutral-runtime-design.md) — Review candidate for product/surface-neutral capability admission, provider integration, durable workflow/telemetry contract and staged qualification; no implementation or production claim.
