# Codebase change records

## Repository minimal architecture: foreground admission and receipt reconciliation

- `api/agent_platform/first_party_chat.py`: Share native relevance, readiness checks and owner/receipt binding arguments; construct common trusted graph arguments once while keeping voice read-only and distinct profile gates. Reuse exact recurring intent; keep separate workflow activation, original proposal, recovery claims and live owner/connector checks. Reconcile native responses with the first server-issued receipt per capability, common deterministic renderer and one native stream reset. Share durable status lookup and incomplete response transition; only finite 404 is definitive absence, not cron or event 404. Match required generated file metadata once without altering bounded owner-scoped readback and digest/revision checks.
- `api/tests/test_first_party_chat.py`: Five foreground projection regressions for missing native receipts and finite/cron/event owner-scoped status failures; verify the incomplete response and a single native/workflow reset instead of crediting model assertions.
- `api/tests/test_personal_knowledge.py`: Correct the real PostgreSQL history regression to use the reopened saver, not the closed original connection. Compare native hydrated messages to the actual graph snapshot and reject graph/model construction for settled history.
- `api/agent_platform/README.md`: Describe shared graph admission and status/receipt boundaries.
- `api/tests/README.md`: Describe the reopened delta checkpoint regression.
- `docs/codebase/IMPLEMENTATION.md`: Record the foreground flow and retained authorization fences.
- `docs/codebase/FILE_INDEX.md`: Update the existing foreground and history test inventory.

Verification: 1,523 offline regressions passed (22 skipped; 10 subtests passed), five added projection cases passed, and all 253 PostgreSQL CI-suite tests passed on fresh disposable PostgreSQL 16. OpenAPI serialization matches the parent exactly; Ruff selected checks and documentation tests passed. `_execute_chat` shrank from 1,451 to 1,419 lines, its module from 3,953 to 3,921; cumulative branch production API Python delta is −93 lines vs develop. No paid inference, production latency measurement, merge or deployment.

## Repository minimal architecture: model-free checkpoint reads and bounded context work

- `api/agent_platform/runtime.py`: Add one owner-thread-derived, read-only checkpoint projection. Use the installed Deep Agents state schemas and the same LangGraph asynchronous channel hydration primitive as graph snapshots, but hydrate only messages and, for interrupted artifact evidence, files. No graph compilation, model clients or tool construction for a stable snapshot. Never substitute raw saver channel values or implement a custom delta reducer. Live snapshots with pending writes retain existing full graph task-aware readback (reuse an already-bound graph when available); committed recovery deliberately does not apply pending task writes. If the dependency layout cannot provide the native primitive, retain graph-aware readback or fail closed for a committed recovery with pending writes. This relies on LangGraph's internal hydration API; its import/layout compatibility is guarded, and upgrades require the real checkpoint parity regressions.
- `api/agent_platform/first_party_chat.py`: After the existing authenticated conversation ownership check, history uses the model-free reader. Interrupted request recovery uses committed hydrated messages/files rather than raw saver values; the same exact request and advisory lock fences remain. Owner/consent-gated memory recall reuses the same projection. Reuse the server-local admission acceptance contract only if its original objective exactly matches the effective restored objective; select native output tools from its derived requirements only when the reduced profile can bind them.
- `api/agent_platform/foreground_recovery.py`: Under the existing conversation lock and revalidated recovery grant, read committed hydrated messages before exact lineage, reconciliation and duplicate-effect checks. No replay or new capability authority.
- `api/agent_platform/foreground_request_contract.py`: Exact server-derived normal/resume turn aliases are selected once, requiring exactly one matching human message with a string prompt and no later human turn; remove the second identical exact-position search and retain fail-closed recovery.
- `api/agent_platform/user_context.py`: Retire the redundant graph-only history materializer. The chat closure still checks owner and consent and uses the common native checkpoint reader; unavailable checkpoints cannot become memory evidence.
- `api/agent_platform/execution_contract.py`: Native publication family selection consumes already-derived artifact requirements, removes unused text-only predicate; no authorization or output-policy change.
- `api/agent_platform/progress_guard.py`: One action fingerprint implementation, with optional observed receipts for supervisor loops, hashes only the nine most recent valid calls in the existing 80-message window (the longest actual cycle comparator). Preserve action-only specialist comparison, changing receipt progress, and external-control guards. Cost prior history groups at most once and retain the same complete groups/active turn; skip full-list duplicate-research copies unless a receipt changes; avoid classifying tiny tool receipts that cannot qualify for paging.
- `api/agent_platform/harness_middleware.py`: Leave unchanged model requests untouched and avoid redundant message-list copies; skip action-step history scanning when the latest message is not a tool response. Keep exact model budget, receipt cache and middleware ordering.
- `api/tests/test_personal_knowledge.py`: Real Deep Agents/MemorySaver multi-turn delta hydration, filesystem delta, owner isolation, legacy full-value checkpoints, live pending writes versus committed recovery, and no model/graph construction on stable reads. Existing PostgreSQL consent/recall test now exercises the same reader.
- `api/tests/test_first_party_chat.py`: Assert history reader scope, existing database acquisition count, and exact admission-contract reuse versus recomputation for differing objectives.
- `api/tests/test_first_party_request_ledger_postgres.py`: Use a schema-valid checkpoint fixture bound to the exact synthetic owner/thread so the PostgreSQL recovery contract exercises the new reader.
- `api/tests/test_progress_guard.py`: Assert nine maximum hashes, distinct observed receipt progress, unchanged context identity, atomic incomplete groups and preservation of over-budget active turns.
- `api/tests/test_authoring_skills.py`: Verify the production requirements-to-tool mapping directly instead of the unused wrapper; keep negative relevance examples.

Verification: net 33 production API Python lines removed this increment (124 added, 157 deleted across eight files); whole cleanup branch net −61 versus develop e5a7d48. Matched 90-file provider-free regression parent 1,495 / candidate 1,498 passed, both 22 skipped and 10 subtests passed; changed-file unused/undefined-name lint and OpenAPI parity. Local no-provider microbenchmarks (seven batches, median): five-turn MemorySaver history read including full graph construction with a synthetic model on parent 80.9771 → 0.6985 ms; 40-call/65KB observation fingerprint cycle check 8.1470 → 2.0042 ms; 401-message history compaction 3.5606 → 0.2794 ms (same 121 retained messages). No model client creation included in parent benchmark; real database/production latency not measured. Disposable PostgreSQL tests require CI's DB fixture; no external inference, merge or deployment.

## Repository minimal architecture: bounded checkpoint projection and MCP discovery

- `api/agent_platform/first_party_chat.py`: Keep the initial owner check separate from checkpoint graph hydration; restore ready artifacts, exact ledger receipts and workflow results through one subsequent conversation connection (four acquisitions to two on the ledger-enabled history path, excluding unrelated identity/MCP operations). Preserve separate legacy-schema exception boundaries. Use the shared graph superstep limit.
- `api/agent_platform/chat_history_projection.py`: Group at most 100 artifact references per receipt in one pass rather than scan the same list for each artifact ID. Preserve insertion order, exact digest/unique delivery-state evidence, duplicate-request ambiguity and owner-scoped ready metadata.
- `api/agent_platform/execution_contract.py`: Check exact message identity before message type/content; avoid copying an extra current-turn suffix. Supersession, ambiguous IDs, unfinished tool calls and final checkpoint readback still fail closed.
- `api/agent_platform/mcp_broker.py`: Share bounded query validation without ranking.
- `api/agent_platform/mcp_managed_catalog.py`: Avoid executing and discarding generic ranking on managed foreground searches. Return exact workspace routes when they fill the limit; derive contact/calendar hints only when needed and in one route pass. Public-only catalog setup does not read private account inventory; selected/automatic accounts still refresh owner inventory and current consent, and live describe/invoke and approved actions retain independent current grants.
- `api/tests/test_first_party_chat.py`: Exact connection acquisition count; digest mismatch, duplicate matching evidence and artifact ordering.
- `api/tests/test_universal_mcp_catalog.py`: Public-only private-inventory exclusion, no discarded rank, invalid-query and limit fences.
- `api/tests/test_google_workspace_mcp.py`: Exact workspace routes short-circuit without ranking and preserve compound objective order.

Verification: 3 net production API Python lines removed (60 added, 63 deleted; whole cleanup branch net −28 versus develop e5a7d48). Provider-free 90-file regression: parent 1,493 passed / candidate 1,495 passed; both 22 skipped and 10 subtests passed. Local synthetic in-process median per call (seven batches per revision, no external I/O): exact turn selection (5,002 messages) 0.6071 → 0.5440 ms; artifact projection (200 receipts × 100 references) 144.5986 → 10.4275 ms; managed search (100 accounts × 20 reviewed names) 30.8508 → 16.5308 ms. These are stress-fixture measurements, not production end-to-end latency. Full graph snapshot hydration remains necessary for live pending writes and delta channels; no raw-checkpoint shortcut or new read-only graph introduced. No production deployment or inference.

## Repository minimal architecture: reuse final evidence and build only admitted account schemas

- `api/agent_platform/first_party_chat.py`: Derive the objective acceptance contract once and reuse its artifact requirements/structure in final acceptance. Use a single settled request-local research index across claim coverage, artifact and answer reviews, and aggregate disposition. Share the failure reconciliation/reset path; keep independent terminal conditions and notices. Recovery removes an overwritten pre-restoration structure calculation and reuses the same original objective criteria. Reduced account/shared-table tools are selected at construction; readiness, history consent, owner checks and full-profile order are preserved.
- `api/agent_platform/execution_contract.py`: Share exact artifact-kind and single-revision structural predicates between structure evidence and authoritative revision selection. Use the same expected metrics for all candidates, avoid repeated per-file prompt parsing and repeated delivery matching. Preserve same-revision digest requirements, boolean/numeric type checks, ambiguity rejection and separate draft handling.
- `api/agent_platform/runtime.py`: One current-turn tool-name/count projection for completed and interrupted reports. Full failure/approval counts remain independent of the bounded name lists; prior receipts are not current proof.
- `api/agent_platform/user_context.py`: Bind only server-selected account context schemas; optional history is still consent/readiness gated, and rename remains exact owner/conversation scoped.
- `api/agent_platform/workspace_state.py`: Construct no unselected shared-table write or durable list tool. Preserve exact full/selected tool contracts, principal revalidation, revision checks and readback.
- `api/agent_platform/web_research.py`: Allow reuse of the settled claim index and avoid answer normalization when there's no claim evidence; compress equivalent-claim representative paths without changing deterministic representatives/conflict propagation.
- `api/agent_platform/research_claim_review.py`: Reuse a trusted current synchronous claim index when validating inventories and aggregating disposition. Standalone validation derives current evidence; no cross-request cache.
- `api/agent_platform/artifact_content_review.py`: Final research review uses the same trusted index while retaining exact artifact digest, independent content qualification and claim validation.
- `api/tests/test_user_context.py`: Exact selected/full tool signatures, actual schema construction counts, no construction on empty or disabled history selection, read-only shared/durable parity and no authorization invocation during binding.
- `api/tests/test_incident_claim_inventory.py`: Count one index build for many receipts; verify reusable snapshot parity and fresh contradiction rejection.
- `api/tests/test_harness_v2.py`: One structural derivation, shared precomputed criteria, exact separate draft exclusion, digest mismatch and preferred-revision behavior.
- `api/tests/test_progress_guard.py`: Completed/interrupted reports share bounded current-turn receipt names, untruncated failure counts and pending approvals.

Verification: this increment removes 19 net production Python lines (153 added, 172 deleted across eight files); chat file 3,983 to 3,968, runtime 867 to 851. Whole branch net −25 production API Python lines vs develop e5a7d48. Matched 88-file provider-free regression: parent 1,439 passed, candidate 1,443 passed; both 22 skipped and 10 subtests passed. Normalized full OpenAPI identical (103 paths), exact full/reduced account and shared-table tool signatures identical, changed-source lint clean. Local alternating-process benchmark on actual functions (two runs per revision, median of run medians): selected account/shared-table schema setup, 13.716 to 7.546 ms (40 repetitions/process, seven schemas to four); research final coverage/validation/disposition, 30.537 to 3.009 ms (25 repetitions/process, 16 synthetic sources, 128 reviewed claims, eight inventories; 18 index builds to one); artifact criteria/delivery/structure/revision projection, 1.126 to 0.171 ms (40 repetitions/process, two explicit named deliverables, 30 synthetic candidates). All benchmark outputs, including tool schemas, identical. The initial benchmark fixture used mismatched manual requirements; corrected to derive actual obligations before reporting these numbers. These are local processing measurements, not real inference, PostgreSQL or production latency. Prior exact head e48e8e4 passed all ten workflows. Fresh exact-head CI required; no merge, deployment, metered inference or new permission.

## Repository minimal architecture: construct only selected tools and reuse foreground controls

- `api/agent_platform/computer_run.py`: Construct only selected Computer tool schemas for reduced chat; keep the full default, dynamic parallel shell/cancel pair, per-call admission and execution receipts. Snapshot the trusted profile once.
- `api/agent_platform/computer_artifacts.py`: Reduced chat binds only import/publication, not the unused inspector, PDF or office tool schemas. Preserve the same scoped artifact implementation and errors.
- `api/agent_platform/web_research.py`: Select the ordered visible research tool prefix before schema construction; reuse exact source/excerpt digest matching under the existing lock and evidence grant. Preserve both permissions and shared quotas.
- `api/agent_platform/artifacts.py`: Bind only requested reduced native output types, with the same schemas, renderers and validation/error handlers; reject unsupported selection and delivery-role combinations.
- `api/agent_platform/harness.py`: Use the selected factories while keeping full-profile schemas and tool order; reuse specialist middleware, trusted owner-pair checks and the supervisor/specialist limit map for enforcement and reporting.
- `api/agent_platform/runtime.py`: Avoid constructing specialist model clients when the existing single-agent, read-only voice or admin graph excludes them. Other profiles retain existing model configuration and validation.
- `api/agent_platform/first_party_chat.py`: Unify normal foreground predicates, live owner/authority binding, workflow readiness, exact workflow argument binding and cancellation polling. Skip artifact metadata connection only for a new conversation with no selected files; reuse one metadata connection otherwise. Evaluate explicit artifact intent and scheduling consent once. Preserve separate workflow admission, recovery boundaries, durable results, revalidation and error messages.
- `api/tests/test_harness_tool_acceptance.py`: Verify exact selected-versus-full tool schemas, descriptions, error flags and actual construction counts, including the parallel shell pair.
- `api/tests/test_first_party_chat.py`: Four metadata lookup cases distinguish new/existing conversations and selected/no selected files; assert exact read sets and database acquisition counts.
- `api/tests/test_agent_stack_integration.py`: Verify unused specialist clients are not constructed for admin, read-only voice or single-agent profiles.

Verification: 97 net production Python lines removed in this increment (203 added, 300 deleted). Foreground chat file 4,057 to 3,983 lines; harness 1,219 to 1,208. Full normalized application OpenAPI (103 paths) identical to the prior checkout. Provider-free regression: 1,135 passed, 73 skipped, nine disposable PostgreSQL cases deselected, 10 subtests passed; unused/undefined-name lint passed on the seven production files. Local alternating-process benchmark using the actual tool factories and reduced graph builder, synthetic model and transport, and memory checkpointer: median of two run medians for tool setup 41.77 to 12.75 ms (35 repetitions per process); graph construction 53.00 to 36.39 ms (25 per process). Representative setup builds seven visible schemas instead of 21 then discards none; all seven exposed schema/description snapshots matched. These are setup measurements, not provider inference, real database latency or production throughput. Prior head a93d3ea had nine successful workflows and a cancelled scoped-sandbox workflow; this increment needs fresh exact-head CI. No production merge, paid provider run, or deployment.

## Repository minimal architecture: separate Computer console and readiness from chat

- `api/agent_platform/computer_http.py`: Relocate six explicit Personal Computer HTTP handlers and request models. Shell and offline browser preview share one existing identity-bound scope, admission grant, one-dispatch settlement and cleanup implementation; preserve operation-specific deadlines, denial/uncertainty, namespace-only preview gate, digest and artifact publication readback.
- `api/agent_platform/personal_status.py`: Relocate existing status and readiness helpers without granting authority; Computer and admin no longer need the chat router for readiness.
- `api/agent_platform/first_party_chat.py`: Remove console HTTP and readiness implementations; chat now imports only its state, readiness and authority dependencies; no child router mounting.
- `api/agent_platform/workspace_http.py`: Declare the unchanged literal Personal prefix and tags; application root mounts directly.
- `api/main.py`: Mount chat, workspace and Computer independently at the existing public prefix and call canonical Personal readiness in admin.
- `docs/codebase/HUMAN_CAPABILITY_PARITY.json`: Move source locations for all 45 relocated handlers; preserve every reviewed method, path, classification and evidence. Intermediate CI exposed stale source inventory; corrected without weakening static coverage.
- `api/tests/test_computer_browser_preview.py`: Patch the actual Computer boundary and add five settlement tests including one dispatch, cleanup failures, distinct admission denial, unconfirmed execution and cancellation.
- `api/tests/test_fastapi_gateway.py`: Patch explicit Computer authority and readiness at their actual canonical modules; preserve gateway, auth and Computer regression assertions.
- `api/tests/test_native_harness_extensions.py`: Import explicit Computer endpoint at its canonical location; existing extension assertions retained.
- `api/tests/test_openrouter_voice.py`: Import shared status projection directly for voice availability regression.

Verification: Full normalized OpenAPI matches the pre-split application byte for byte (103 paths and all schema components); corrected route parity gate and focused tests 41 passed. Broader provider-free regression: 1,129 passed, 73 skipped, nine disposable-PostgreSQL cases deselected and 10 subtests passed. No new API operation, authority or production flag. Intermediate exact-head API CI failed on stale reviewed route inventory; independent MCP egress CI also reported proxy connection errors, which require fresh exact-head qualification. No production merge or deployment.

## Repository minimal architecture: Personal authority, workspace state and HTTP adapters

- `api/agent_platform/personal_dependencies.py`: New canonical Personal surface gate, authenticated browser owner, conversation DB context and owner-qualified conversation lookup. All four relocated implementations are unchanged; separate service, delegated and browser trust domains are preserved.
- `api/agent_platform/workspace_state.py`: Own workspace models, six schema/readiness bootstraps, projects/layouts, named configuration, shared data, extension manifests, revisioned dataset operations and tool factories. Collapse six identical privilege-check loops into one, preserving query order, fail-closed denial and advisory locks. No route registration.
- `api/agent_platform/workspace_http.py`: Own 39 existing workspace/project/extension/application HTTP operations with their original auth and readiness checks, and delegate to state. Router mounted at the same position and existing prefix; no new API contract.
- `api/agent_platform/first_party_chat.py`: Remove 1,429 lines of unrelated domain definitions from chat. Import canonical Personal dependencies and three tool factories, include workspace HTTP router at the former route position. Core chat, ledger, recovery and execution definitions unchanged.
- `api/admin_evidence.py`: Import conversation DB context directly from Personal dependencies for admin evidence; existing admin gate unchanged.
- `api/admin_records.py`: Use shared DB context for four existing bounded admin record operations, preserving retention/authorization.
- `api/service_telemetry.py`: Use the shared DB boundary for service-journal ingestion and readback; no telemetry contract changes.
- `api/main.py`: Lifespan calls workspace state bootstraps and canonical DB directly; keep all readiness flags, ordering, schema checks and route registration.
- `api/agent_platform/artifact_http.py`: Import Personal owner and DB directly; artifact route access checks unchanged.
- `api/agent_platform/computer_admission.py`: Use canonical conversation DB context for existing admission configuration; quota, scope and cleanup unchanged.
- `api/agent_platform/first_party_voice.py`: Historical voice teardown imports the shared auth and storage boundary; no route or provider change.
- `api/agent_platform/foreground_recovery.py`: Recovery imports storage directly; exact-turn reconciliation remains with the original owners.
- `api/agent_platform/frontend_diagnostics.py`: Owner and storage lookups import their actual dependency instead of chat; request diagnostics and bounds unchanged.
- `api/agent_platform/mcp_actions.py`: Four scoped approval/artifact lookups import shared DB directly; approval validation, identity, scopes and effect fencing unchanged.
- `api/agent_platform/mcp_connection_http.py`: Import DB and conversation-owner verification directly, retaining connection and reviewed action ownership.
- `api/agent_platform/modular_voice.py`: Historical voice lifecycle imports common Personal dependencies; no rollout or teardown change.
- `api/agent_platform/native_workflows.py`: Import owner, DB and conversation verification from the canonical dependency module; workflow dispatch and authorization unchanged.
- `api/agent_platform/openrouter_voice.py`: Use Personal dependencies for auth and storage; retain only genuine ChatInput/chat execution dependence on chat.
- `api/agent_platform/personal_history_http.py`: Import DB and principal checks directly, preserving history scope.
- `api/agent_platform/product_appearance.py`: Read canonical DeskLayout from workspace state without importing the HTTP chat router.
- `api/agent_platform/workflow_chains.py`: Read workspace models and reviewed workflow contracts directly from workspace state, no chat router import. Preserve typed schema and effect checks.
- `api/agent_platform/workflow_providers.py`: Directly bind six workspace contract/factory lookups to state; no HTTP registration or graph construction at import time.
- `api/tests/test_admin_evidence.py`: Patch actual shared DB factory in the existing admin journal PostgreSQL test.
- `api/tests/test_first_party_chat.py`: Patch the canonical dependency in owner-session regression; retain identity-only session and all chat assertions.
- `api/tests/test_first_party_request_ledger_postgres.py`: Use workspace state schema and workspace HTTP endpoints for native project interop, including distinct owner fixtures and duplicate create.
- `api/tests/test_harness_tool_acceptance.py`: Bind shared application tools and fixtures directly from state; existing graph tests unchanged.
- `api/tests/test_harness_v2.py`: Import workspace tool factories at canonical owner module; preserve names and schemas.
- `api/tests/test_identity_bootstrap_postgres.py`: Import conversation owner check at canonical location for actual PostgreSQL identity isolation.
- `api/tests/test_mcp_actions.py`: Patch actual DB dependency for exact reviewed attachment action.
- `api/tests/test_mcp_interactive.py`: Patch actual DB boundary for reviewed owner-bound card action source.
- `api/tests/test_native_dag_postgres.py`: Use workspace state project schema initializer in DAG fixture.
- `api/tests/test_native_workflows_postgres.py`: Reference canonical workspace state schemas, storage helpers, batches and tools for unchanged PostgreSQL concurrency/readback tests.
- `api/tests/test_product_appearance.py`: Use workspace state models and services. Add six schema privilege-order/failure tests and one cold-import dependency regression that verifies workflow contract lookup loads neither route nor chat/harness module.
- `api/tests/test_project_deletion.py`: Route through dedicated workspace HTTP endpoints and patch actual authority, state readiness and DB adapters; exact delete preview and ownership tests retained.
- `api/tests/test_workflow_reference_contract.py`: Bind and patch real workspace state factories/readback helpers for exact durable values tests.

Verification: All 208 original top-level function/class definitions exist exactly once; normalized ASTs unchanged except six schema bootstraps' shared privilege-check helper. Full app OpenAPI (103 paths, all methods and schema components) byte-equivalent after fixed Python hash seed JSON normalization. Import-only fresh-process experiment (same Python/dependencies, three runs each): workspace workflow contracts parent 617/465/539 ms vs candidate 425/416/461 ms; loaded modules 552 to 539, now neither chat router nor workspace HTTP nor harness imported. This is isolated import latency, not an end-to-end latency claim. Focused provider-free regression 164 passed, 1 skipped, 10 subtests; all six permission failure checks and import isolation verified. Identical 85-file broader offline suite: 1,109 parent vs 1,116 candidate passed (seven new cases); 73 skipped and nine unguarded disposable-PostgreSQL tests deselected on both. Those nine fail in both without DRAGONZPYDER_BUDGET_TEST_DSN and require the real database CI job. Previous exact PR #522 head 4646d16 passed all ten official workflows. Final exact-head CI and disposable PostgreSQL qualification required; no paid calls, deployed or production gate changes.

## Repository simplification: unused production API imports and bindings

- `api/admin_metrics.py`: Remove unused datetime/timezone imports; metric aggregation unchanged.
- `api/agent_platform/artifact_http.py`: Remove unused uuid4 and asyncpg imports; owner-bound artifact routes and existing database factory unchanged.
- `api/agent_platform/computer_admission.py`: Remove unused Decimal and ScopedComputerTransport imports; trusted grant, accounting and allocation checks unchanged.
- `api/agent_platform/external_callers.py`: Remove two unused local _redact imports; active redact_delegation behavior remains.
- `api/agent_platform/external_workflows.py`: Remove unused hmac, CallerProfile, ChainRejected, ChainOutcomeUnconfirmed and two local _redact imports; delegated authorization, failure handling, bearer redaction and workflow persistence unchanged.
- `api/agent_platform/file_skills.py`: Remove unused host json import; embedded sandbox skill programs remain byte-identical.
- `api/agent_platform/first_party_chat.py`: Discard unused ComputerAdmissionDenied exception binding; same duplicate/capacity rejection response.
- `api/agent_platform/fish_realtime_transport.py`: Remove unused asr_audio import; active ASR/TTS transport and protocol framing unchanged.
- `api/agent_platform/fish_voice_policy.py`: Remove unused sha256 and UUID imports; voice admission, limits and policy unchanged.
- `api/agent_platform/gateway_protocol.py`: Discard unused image-validation exception binding; same rejected-invalid-image behavior.
- `api/agent_platform/hatchet_library_events.py`: Remove unused datetime and timezone imports; event and outbox dispatch behavior unchanged.
- `api/agent_platform/jobs.py`: Discard unused HTTPError binding; same private API failure response.
- `api/agent_platform/local_monitor.py`: Remove unused timedelta import; monitor timestamps, polling and evidence unchanged.
- `api/agent_platform/mcp_actions.py`: Discard unused approval_view result, explicitly retaining the entire integrity-validation call before dispatch, including all failure boundaries.
- `api/agent_platform/mcp_connection_http.py`: Remove unused Header import; existing owner/session resolution, callback and HTTP routes unchanged.
- `api/agent_platform/mcp_durable_grants.py`: Remove unused UUID import; durable grant checks and scope unchanged.
- `api/agent_platform/media_tools.py`: Remove unused httpx import and publication-exception binding; same media admission, blocked state and publication receipt.
- `api/agent_platform/native_workflows.py`: Remove unused local artifacts import; active capture_artifact_inputs, scope enforcement and plan validation retained.
- `api/agent_platform/office_package_editor.py`: Remove unused BadZipFile import; existing package parsing and error handling retained.
- `api/agent_platform/personal_bridge.py`: Remove unused hashlib import; existing digest, auth and execution bridge behavior unchanged.
- `api/agent_platform/workspace_authoring.py`: Remove unused re import; authoring validation and output unchanged.
- `api/agent_platform/workspace_quality.py`: Remove unused re import; structural/quality validation unchanged.
- `api/identity/browser_authorize.py`: Remove unused urlencode import; identity authorization, PKCE and consent unchanged.
- `api/identity/password_login.py`: Remove unused dataclass, datetime and timezone imports; password checking and session issuance unchanged.
- `api/identity/passwords.py`: Remove unused os import; password hashing, validation and verification unchanged.
- `api/identity/tokens.py`: Remove unused json import; signing, token validation and parsing unchanged.
- `api/provider_gateway.py`: Remove unused OpenTelemetry extract import; active trace propagation and accounting unchanged.

Verification: repository-wide static unused-binding scan, cross-module qualified and imported name scan, and exact AST comparison of all 27 edited modules after removing only the 36 identified unused import names and five unused bindings. The MCP approval validation call remains executed; no external route, schema, scope, dependency version or live workflow changes. Ruff F401/F841 production API, Web backend and sandbox runner clean. Identical provider-free 97-file API suite on baseline and candidate: 1,529 passed, 34 environment-dependent skips, 10 subtests passed each. The merged Web frontend production build and 66/66 unit tests passed; existing Vite chunk-size warning remains.

## Repository simplification: align Android navigation regression with existing review route

- `android/app/src/androidTest/java/xyz/dragonzpyder/android/NativeNavigationDrawerTest.kt`: The old assertion expected Approvals to be absent whenever legacy actions were disabled, contradicting the existing native action review route added in 619b04b8 (December 15). Assert visibility and exactly one approval callback with no conversation selection, reopen the drawer, then retain independent Activity availability and selected-conversation search checks. No production UI, route, authorization or legacy action behavior changes.

Verification: original cleanup SHA b5d26eb Android APK instrumentation failed specifically on the obsolete Approvals absence assertion (32/33 passed; API 36); existing NativeChatView and MainActivity production paths are present on both original and current develop, independent of cleanup removals. Local Android SDK unavailable; require the complete APK workflow including both emulator configurations. Integrated #523 provider-free checks: 178 API/harness passed, 12 environment-dependent skipped; 36 Node runner passed, 4 PostgreSQL skipped; 17 Python runtime unit tests passed. Documentation gate and exact tree verification passed. Earlier pre-merge baseline-matched local offline suite: 1,566 vs 1,570 passing executions, 34 environment-dependent skips on each side (not unique case counts). No paid inference or deploy.

## Repository simplification: integrate landed Computer runtime (#523)

- `api/agent_platform/computer_contract.py`: Apply the incoming output-limit, launch-failure and confirmed-cancellation receipt classification to the extracted canonical implementation; preserve the fail-closed cancellation distinction when either marker is absent or false.
- `api/agent_platform/computer_run.py`: Merge the landed concurrent Personal shell, admission, cancellation, typed receipt, and tool-schema changes while preserving the shared contract compatibility aliases. No duplicate classifier or workspace path parser.
- `api/tests/test_computer_readiness.py`: Retain incoming regression cases and assert that all directly imported classifier consumers agree on output/launch failures, confirmed cancellation and unconfirmed cleanup.
- Both parent change histories and file inventory are retained. All remaining #523 runtime, storage, namespace, scoped admission, Web preview, and qualification changes are incorporated through the merge parent; no rollout flag or production deployment is changed.

Verification: exact incoming classifier AST, shared alias regression, merged-source index and documentation gate; provider-free regression and official image qualification required. Prior cleanup candidate b5d26eb passed nine of ten official workflows; Android APK failed its existing Approvals visibility assertion. That result is not qualification of the merged candidate.

## 2026-12-29 — Exact harness to namespace qualification

- `.github/workflows/cpu-workstation.yml`: Run a test-only actual signed Computer HTTP service and disposable PostgreSQL on an internal Docker network, retaining existing guest kernel and image qualification.
- `api/tests/test_harness_namespace_e2e.py`: Exercise real Deep Agents graph, HMAC transport, encrypted selected artifact staging, real shell and filesystem, independent published digest, fresh owner/foreign isolation and cleanup telemetry.

## 2026-12-29 — Computer harness, receipts, cancellation and graphical preview

- `.github/workflows/cpu-workstation.yml`: Exercise the exact bounded static Chromium program inside the credential-free workstation image and existing real namespace isolation workflow.
- `api/admin_evidence.py`: Project bounded stage-specific signed Computer error/cancellation evidence in owner-connected admin request views, without shell labels or content.
- `api/agent_platform/computer.py`: Send exact signed owner-scoped shell stop requests and validate cancellation receipt consistency, with correlated fixed cancel trace kind.
- `api/agent_platform/computer_artifacts.py`: Bind exact selected input digests and stage lazy per-run create-only workspace inputs; require byte readback.
- `api/agent_platform/computer_browser_preview.py`: Render one bounded UTF-8 HTML source as fixed offline Chromium raster, reject navigation and malformed PNG.
- `api/agent_platform/computer_run.py`: Constrain cancel authority to admitted child execution scope, wait on signed result, preserve typed evidence and existing shell budget.
- `api/agent_platform/first_party_chat.py`: Bind selected digest manifests before model Computer use; expose explicit owner console stop and offline Chromium preview, with authorization and cleanup fences.
- `api/agent_platform/foreground_recovery.py`: Classify shell cancellation in the existing Computer recovery boundary without speculative re-dispatch.
- `api/agent_platform/harness.py`: Route disjoint Personal storage roots and stage selected inputs before actual workspace tools; include conditional cancellation capability.
- `api/agent_platform/harness_storage.py`: Separate conversation-local StateBackend, authorized owner-scoped StoreBackend and actual ComputerFilesystem with authenticated async routing.
- `api/agent_platform/request_trace.py`: Validate stage-specific bounded numeric and enum Computer receipt metadata and opaque execution reference.
- `api/agent_platform/run_telemetry.py`: Normalize signed execution and cancellation diagnostics into correlated sanitized boundaries.
- `api/agent_platform/runtime.py`: Initialize opt-in durable Personal StoreBackend separately using existing trusted Postgres authority.
- `api/service_telemetry.py`: Validate previous and owner-group resource snapshot schemas; recognize signed fixed Computer cancel traces.
- `api/tests/test_admin_evidence.py`: Verify bounded owner-joined Computer receipt projection and rejection of untrusted metadata in PostgreSQL fixtures.
- `api/tests/test_computer_browser_preview.py`: Verify owner authority, source revision, cleanup, PNG structure and publication readback.
- `api/tests/test_computer_readiness.py`: Test exact admitted named shell cancellation, signed adapter validation and sibling continuation.
- `api/tests/test_fastapi_gateway.py`: Verify owner-scoped console cancel refuses undispatched commands without Computer wake and browser preview route registration.
- `api/tests/test_harness_tool_acceptance.py`: Exercise real harness storage routing, owner/revocation gates and selected digest staging before actual file operations.
- `api/tests/test_request_trace.py`: Test typed privacy-fenced Computer cancellation and error evidence.
- `api/tests/test_service_telemetry.py`: Verify resource sample exact schemas and reject identity leakage from telemetry.
- `apps/sandbox_runner/computer_tool.py`: Add descriptor-relative create-only staged attachment import with readback, refusing symlink and overwrite.
- `apps/sandbox_runner/multishell_qualification.mjs`: Exercise trusted PID 1 cancellation after real partial file write, verify descendants stopped and independent peer succeeds.
- `apps/sandbox_runner/namespace_backend.mjs`: Use private bounded framed supervisor control channel and exact scope-fenced named shell cancellation with terminal cleanup receipt.
- `apps/sandbox_runner/namespace_backend.test.mjs`: Exercise cross-owner and mismatched-shell cancellation rejection, delayed confirmed cleanup and unaffected concurrent peer.
- `apps/sandbox_runner/namespace_guest.py`: Read bounded length-prefixed request, monitor private cancel byte via pidfd or bounded fallback, reap descendants before typed receipt.
- `apps/sandbox_runner/scope.test.mjs`: Verify fixed cancellation trace kind and privacy-preserving export.
- `apps/sandbox_runner/server.mjs`: Expose signed exact-scope cancellation endpoint and correlate fixed runner cancellation operation.
- `apps/sandbox_runner/test_runtime_expansion.py`: Test framed request parsing, cancellation control wait, malformed frame and create-only selected file import.
- `apps/sandbox_runner/trace_export.mjs`: Allow fixed cancel operation in authenticated sanitized runner export.
- `apps/sandbox_runner/workstation_qualification.mjs`: Verify actual PNG dimensions and cleanup from exact static browser snapshot program in image CI.
- `docs/codebase/HUMAN_CAPABILITY_PARITY.json`: Record partial exact-owner console cancellation and offline static Chromium user capability parity.
- `web/frontend/src/PersonalTemplate.jsx`: Display verified offline graphical PNG and exact receipt-bound Stop action without aborting original command request.
- `web/frontend/src/admin.jsx`: Present typed shell cancellation separate from cleanup and display numeric diagnostics only when observed.
- `web/frontend/tests/native-routing.spec.js`: Exercise real browser fixture preview, feature-gated Stop, exact ID, and contradictory/unconfirmed receipt handling.
- `web/tests/test_native_first_party_proxy.py`: Verify narrow existing first-party proxy routes for owner Computer command stop and preview.

## 2026-12-29 — Computer runtime consolidation (development qualification)

- `.github/workflows/cpu-workstation.yml`: Add the exact-image credential-free ten-shell two-owner qualification without widening runtime or production limits.
- `api/agent_platform/computer_admission.py`: Derive opt-in parallel shell admission from existing owner and global budgets; normalize presentation labels out of replay identity.
- `api/agent_platform/computer_run.py`: Admit independent named foreground shell operations, fence duplicates, preserve existing default tool schema and wait for signed child cleanup.
- `api/agent_platform/run_telemetry.py`: Record fixed output-budget and launch failure categories without retaining user payloads.
- `api/tests/test_computer_readiness.py`: Exercise five independent admitted child leases, duplicate label rejection, cleanup waiting and structured failure classification.
- `apps/sandbox_runner/computer_tool.py`: Enforce namespace Landlock, protect helper receipts, bound both output pipes, and report advisory changed-source syntax diagnostics.
- `apps/sandbox_runner/coordination.mjs`: Add optional durable non-recycled owner UID mapping under transaction locks, with a reserved bounded sequence.
- `apps/sandbox_runner/namespace_backend.mjs`: Keep exact owner disk binding, stage opt-in physical identity allocation, generate command IDs and correlate process roots with resource samples.
- `apps/sandbox_runner/namespace_backend.test.mjs`: Check reserved UID range, fail-closed owner mode, and durable distinct owner UID allocation across PostgreSQL connections.
- `apps/sandbox_runner/namespace_guest.py`: Prepare a synthetic protected canary, verify it after all descendants exit and preserve typed pre-dispatch policy failure.
- `apps/sandbox_runner/namespace_launch.py`: Validate trusted physical identity, seal mount arguments in a memfd, and maintain fixed UID drop and parent-death watchdog.
- `apps/sandbox_runner/resource_telemetry.mjs`: Aggregate trusted allocation-root process RSS and CPU ticks with PID reuse checks and no owner or command disclosure.
- `apps/sandbox_runner/resource_telemetry.test.mjs`: Exercise anonymous grouped resource accounting and stale PID identity rejection.
- `apps/sandbox_runner/scope.mjs`: Accept only canonical UUID presentation labels on scoped foreground shell commands; retain authority and deadline validation.
- `apps/sandbox_runner/scope.test.mjs`: Reject invalid shell labels, other tool labels and unauthorized background activity.
- `apps/sandbox_runner/server.mjs`: Keep new physical UID policy operator opt-in and fail closed without owner disk support.
- `apps/sandbox_runner/test_runtime_expansion.py`: Test exact small output, bounded output flood, launch errno, sealed descriptors, syntax diagnostics and Landlock failure behavior.
- `apps/sandbox_runner/multishell_qualification.mjs`: Qualify ten concurrent independent namespaces, two physical UIDs, shared authorized workspaces, virtual UID, and selective timeout in disposable image CI.


## Repository simplification: obsolete broker, speech and Web wrappers

- `api/agent_platform/operly_broker.py`: Remove unreferenced verified_operly_wrapper_context (42 lines including separators). No route, call site, CLI or test imports it; the actual canary uses readonly_tools with its original trusted URL/lease validation, bounded discovery/invocation, provider-side live reauthorization and fail-closed result handling. No Operly authority or executable operation removed.
- `api/agent_platform/voice_presentation.py`: Remove unused speech_input and its only callee speech_phrases (21 lines). Preserve spoken_text, PhraseBuffer and the tested conservative provisional speech policy; actual provider and preview bindings unchanged.
- `web/backend/security.py`: Remove unused message_error wrapper and json import (5 lines). Shared actual same-origin, CSRF, Personal session and existing HTTPException responses unchanged.
- `web/tests/test_mesh_image_generation.py`: Isolate the mock provider's model catalogue cache with monkeypatch. Repository-order pytest previously failed because a prior mock populated the production-shaped module cache; CI's explicit order already passed. No production cache change.

Verification: repository-wide exact-name scan shows no remaining executable references to deleted helpers. All retained function/class ASTs in the three source modules identical. Ruff F401/F841 clean. API voice/Operly/harness regressions: 102 passed and one disposable-PostgreSQL case skipped both before and after. Web Python suite: original default discovery order 54 passed/1 failed (image catalogue); individual image test and CI order passed. After fixture isolation, 55/55 pass in both default discovery and exact CI order. No paid calls or production change. Explicit workflow registry compatibility projection reviewed_registry remains pending dependent-client retirement evidence.


## Repository simplification: unreachable Android compatibility UI

- `android/app/src/main/java/xyz/dragonzpyder/android/MainActivity.java`: Delete five unreferenced or transitively unreachable methods: startDiscordSignIn, startBrowserProvider, startLegacyDiscordSignIn, navRow and showHistory (56 lines). The current login/signup tests intentionally expose only Google; active conversation navigation uses NativeChatView/DragonNavigationRow and open. No manifest, OAuth intent entry, state/PKCE callback validation, redemption, account isolation, or navigation action changed.
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`: Remove the two package-private readiness probes browserProviderAvailable and discordMobileAvailable (13 lines) whose only callers were the deleted launch paths. Keep both first-party and legacy ticket redemption and all other route/authentication behavior.

Verification: repository-wide exact-name and reflection/XML callback search found no remaining executable references. Tree-sitter Java parses all tracked Android Java files; both edited classes parse before/after and every retained method/constructor/field declaration is byte-identical. Existing instrumented ProviderSignInUiTest asserts only Google visible on login/signup and only Discord callback registered; NativeNavigationDrawerTest covers the active drawer and conversation navigation. Existing two Python APK alignment fixture tests pass (not an APK build). Android SDK/Gradle and javac unavailable locally; exact-commit APK, lint, unit and both API 36/API 26 emulator tests must qualify in the existing Android APK PR workflow. No Android release, production flags or deployment.


## Repository simplification: private gateway service authentication boundary

- `api/auth/service.py`: Move exact caller_identity and admin_authorized implementations out of the composition root. Preserve route restriction and feature gate for the dedicated agent token, legacy and configured app resolution, length and constant-time checks, and independent admin secret. No browser, OIDC or delegated authority is inferred.
- `api/main.py`: Import the existing names for gateway routes and compatibility; delete the unused authorized(request) boolean wrapper, with no tracked executable references, registered route or import. Keep worker-specific checks, route gates, inference, admin API and error behavior unchanged.
- `api/tests/test_fastapi_gateway.py`: Add direct compatibility and trust-domain separation regression for spoofed client header/cookie, app and legacy bearers vs admin, dedicated agent route scope, separate admin bearer and malformed app configuration.

Verification: the two moved functions and every remaining main.py function/class/route AST are identical; the standalone service module imports without the gateway or browser identity resolver. Parent 134 passed/10 disposable-PostgreSQL skips; after 135 passed/same 10 skipped across eight gateway, identity/session, usage and admin suites. CI-required pytest-asyncio installed in disposable local test environment only. Ruff F401/F841 clean in new module. No credential, gate, endpoint, database, deployment or production setting changed; official CI pending.


## Repository simplification: shared Computer path and receipt contract

- `api/agent_platform/computer_contract.py`: Relocate exact physical workspace path normalization, fixed receipt error/hint classifications and the transfer failure exception. Canonical workspace_path replaces the private spelling while preserving return/error behavior; the module neither allocates nor accesses files.
- `api/agent_platform/computer_run.py`: Re-export old _path, receipt classification and failure class names, retain unchanged run/dispatch/tool definitions and diagnostic logger. Remove unused typing.Any import (no tracked consumers).
- `api/agent_platform/computer_artifacts.py`: Import receipt and path helpers directly; ComputerRun remains the authorized transport.
- `api/agent_platform/computer_filesystem.py`: Import receipt classifier directly; retain the admitted filesystem backend.
- `api/agent_platform/effect_reconciliation.py`: Import the path validator directly for reconciliation; no changed effect evidence or retry.
- `api/agent_platform/foreground_recovery.py`: Use the same validator directly in both recovery paths; owner, checkpoint and dispatch fencing remain unchanged.
- `api/agent_platform/media_composition.py`: Import the same validator without importing the run lifecycle; sandbox media program and bounds unchanged.
- `api/tests/test_computer_readiness.py`: Verify old imports and direct consumers share the same exact implementation/class identity.
- `.github/workflows/scoped-sandbox-runner.yml`: Include the new Computer contract path in the existing PR runner qualification filter; no change to isolation checks or deploy behavior.

Verification: parent 403 passed/12 disposable-PostgreSQL skipped; after move 404 passed/same 12 skipped (one new compatibility test), across ten Computer, artifact, media, workflow, gateway, ledger and harness suites. Three relocated definitions are AST-identical except the canonical path name; fixed maps and all other run definitions unchanged. Contract import loads neither lifecycle nor transport. Ruff F401/F841 clean in contract and run. Existing sandbox runner npm test: 32 passed/3 PostgreSQL-only skipped; Python runtime expansion: 8 passed. Preserve both configured namespace snapshot rollback and Railway-VM compatibility paths, which remain referenced and qualified by tests. No live allocation, deploy, or provider spend authorized. Exact-commit CI pending.


## Repository simplification: graph middleware ownership

- `api/agent_platform/harness_middleware.py`: Relocate seven unchanged factories for the run-local pure discovery cache, inference-only compaction, early gateway summary, correlated dispatch, adaptive output schedule, compact action step and bounded inference recovery. The module has no graph builder, checkpoint ownership or independent capability grants.
- `api/agent_platform/harness.py`: Keep the previous import names as compatibility exports; both graph builders, specialist middleware order, capability gates, configured budgets, retry and no-replay behavior are unchanged.
- `api/tests/test_harness_v2.py`: Verify all seven compatibility names resolve to their single implementation.

Verification: all seven moved function ASTs, both graph builders and all other existing definitions remain identical. The new module imports without loading the graph builder or Deep Agents. Ruff F401/F841 clean. Parent six provider-free suites: 150 passed; after relocation, 151 passed including the new compatibility test. Two additional parent PostgreSQL restart cases could not run without DRAGONZPYDER_BUDGET_TEST_DSN; exact-commit CI qualification pending. Harness builder 1,522 to 1,206 lines; moved code is not counted as deleted.


## Repository simplification: retire unused modular browser voice adapter

- `web/frontend/src/modular-voice.js`: Delete the unused 25-line LiveKit browser adapter. No tracked executable consumers, glob discovery, explicit build input or asset-copy path exists. Keep all canonical voice client paths and historical API teardown/expiry paths.
- `web/frontend/package.json`: Remove the direct livekit-client dependency; no remaining source imports it.
- `web/frontend/package-lock.json`: Regenerate the lock after removal; 209 to 195 package entries, removing the 14 orphaned entries, including livekit-client. No additions, retained package version, resolution or integrity changes; only the retained jose peer marker changes.

Verification: fresh npm ci, production build and 66/66 frontend tests pass; all 68 generated files have byte-identical SHA-256 manifests on the same local Node toolchain. npm ls confirms livekit-client is absent. Backend room reconciliation, historical schema/migrations and Python livekit-api remain untouched. Official browser CI and live device tests remain pending.


## Repository simplification: shared foreground request contract

- `api/agent_platform/foreground_request_contract.py`: Extract seven unchanged helpers for server-owned objective lineage, exact checkpoint turn identity, committed receipt projection and recovery quality evidence. No storage, authority or dispatch function moved; all existing validation and bounds remain.
- `api/agent_platform/first_party_chat.py`: Import the same helpers under their prior in-process names; preserve router paths, ledger SQL, checkpoint-derived recovery and response behavior.
- `api/agent_platform/foreground_recovery.py`: Import the shared objective/checkpoint validators directly rather than through the HTTP router. Existing advisory locking, owner checks, session revalidation, recovery proof and successor dispatch are unchanged.
- `api/tests/test_first_party_request_ledger.py`: Verify that compatibility aliases and foreground worker imports resolve to the single implementation while preserving all existing exact-request and recovery tests.

Verification: parent 187 passed / 21 disposable-PostgreSQL skipped; after relocation 188 passed / the same 21 skipped (one new alias test). All seven function ASTs are identical, and all other router nodes differ only by the shared import. The new contract imports without loading the HTTP router or recovery worker. Official exact-tree CI and PostgreSQL qualification pending.


## Repository simplification: dependency overlay and generated directories

- `.gitignore`: Ignore generated node_modules directories in all Node packages, including the 323 MB local frontend install. No tracked source or lockfile removed; dist and build remain ignored.
- `api/requirements-agent.txt`: Remove 14 exact duplicate package declarations already inherited through -r requirements.txt. Preserve the stricter Deep Agents floor and optional Mem0 declaration, all base constraints and feature gates. The unique expanded requirement set is identical before and after; no package is removed from the effective install.

Verification: normalized expanded declarations 47 to 33 with the exact same 33 unique constraints; pip dry-run resolves the overlay; git check-ignore confirms generated dependencies for frontend, web and sandbox runner. Web production build and 66 static/unit tests passed on the unchanged Web source before the ignore change (local Node 24; official CI uses its configured version).


## Repository simplification: unused execution-local bindings

- `api/agent_platform/computer_artifacts.py`: Remove five unused function-local imported names from selected-document qualification and durable repair. Keep the same module imports, renderer/repair dispatch, readbacks, authorization, storage and quality gates.
- `api/agent_platform/harness.py`: Remove the unused local stress-mode calculation in specialist_specs and redundant web_search import (scoped_research_tools remains). The actual supervisor stress-mode flag checks, model/tool budgets, research gate and specialist limits are unchanged.
- `api/agent_platform/mcp_managed_catalog.py`: Remove unused local UUID, IDS and result_object imports without changing the same-module imports, reviewed action schemas, approval, live account or result verification.

Verification: Ruff F401/F841 clean in all three touched files; identical 251 passed / 8 PostgreSQL-only skipped across seven harness, MCP and artifact regression suites before and after. No inference spend, production flag or deployment; official integrated CI and the skipped PostgreSQL cases remain pending.


## Repository simplification: duplicate retired goal documentation

- `api/agent_platform/GOAL_CONTROLLER.md`: Remove the byte-identical duplicate of `api/agent_platform/PERSONAL_GOALS.md`, which retains all five lines of historical compatibility guidance. Update both maintained navigation lists; keep prior dated change records intact. Exact tracked search found only inventory and historical-record references. No scheduling, goal, graph, migration or runtime code removed.


## Repository simplification: committed chat history projection

- `api/agent_platform/chat_history_projection.py`: Extract the four unchanged history projection helpers from first-party chat; preserve exact committed-request and answer ambiguity handling, bounded user-visible receipt data, ready-artifact allowlist and privacy filters. Inputs must already be owner-scoped; no authentication, DB access, inference, tool execution or authority added.
- `api/agent_platform/first_party_chat.py`: Keep the same native HTTP route, owner checks, ledger queries, calls and private compatibility names while delegating projection to the dedicated module.
- `api/tests/test_first_party_chat.py`: Assert the old module names are aliases of the new projection functions; retain existing exact-match, privacy, ready-file, progression and recovery fixtures.

Verification: 10 selected history cases passed on the parent checkout; AST equality of all four moved definitions and all other router nodes; 198 tests passed and one PostgreSQL-dependent case skipped across first-party chat, ledger, authentication dependencies and titles after the move. Full official CI and deployed qualification remain pending. No provider calls or production changes.



## Repository simplification: retired title-matching helpers

- `api/agent_platform/conversation_titles.py`: Remove the unreferenced private `_lexically_grounded` and its sole dependency `_topic_words`. Current title review uses the existing shape, length, normalization and privacy checks, not lexical overlap. Exact tracked-repository search found no outside callers (including tests, docs and configuration). No change to the active validation, ownership, metering or persistence fences.
- Verification: static AST equivalence after excluding the two removed definitions; focused provider-free title behavior and syntax checks; maintained documentation gate. Full API and PostgreSQL CI remain required before merge.

## Lean Computer startup and bounded native document dispatch

- `.github/workflows/cpu-workstation.yml`: Run the full image qualification and an independent fresh container with the exact core startup profile; retain existing extended and persistent qualification.
- `api/agent_platform/artifacts.py`: Revalidate the bound owner before resource-consuming document render, as well as publication authorization and byte readback.
- `api/agent_platform/execution_contract.py`: Derive the requested native text and bounded document tool names from explicit artifact requirements; no workspace mutation authority.
- `api/agent_platform/first_party_chat.py`: Bind only requested native publication tools on ordinary authenticated reduced foreground requests, preserving artifact quota, quality evidence, recovery and attachment-send exclusions.
- `api/agent_platform/harness.py`: Admit two trusted native publication families and give precise use guidance; preserve Computer for actual execution, workspace changes and unsupported specifications.
- `api/tests/test_authoring_skills.py`: Verify explicit PDF/DOCX/XLSX/PPTX relevance, mixed deliverables, and unrelated or repository requests.
- `api/tests/test_harness_tool_acceptance.py`: Run a real reduced graph using a local actual DOCX renderer without a Computer and verify structural evidence.
- `apps/sandbox_runner/computer_tool.py`: Separate costly scientific package smoke imports from core offline qualification while checking system/application Python and shell-descendant network policy; retain full image probe and fail-closed interpreter checks.
- `apps/sandbox_runner/namespace_backend.mjs`: Select core probe at normal boot and full in dedicated qualification, record profile, preserve all namespace, browser, persistent disk, cleanup and rollback gates.
- `apps/sandbox_runner/namespace_backend.test.mjs`: Exercise both startup modes and confirm every mandatory stage fails closed on unconfirmed cleanup.
- `apps/sandbox_runner/namespace_guest.py`: Dispatch tightly bounded fixed core or full probe; preserve the verified PID, UID, namespace and cleanup receipt.
- `apps/sandbox_runner/test_runtime_expansion.py`: Check core probe executes all three interpreter paths without scientific package smoke, full retains imports, and each subprocess failure denies readiness.

Local regression checks passed for the API/renderer/harness and runner unit suites. Exact image CI and production latency/cost verification remain pending. No new replicas, permission widening or sleep-mode changes.

## Low-cost text publication and voice admission

- `api/agent_platform/execution_contract.py`: Recognize explicit natural text-file deliverables and expose a scoped relevance predicate for native UTF-8 publication, not workspace edits.
- `api/agent_platform/first_party_chat.py`: Bind the existing authorized native text publication tool for explicit ledger-backed foreground text deliverables; recheck current browser owner, retain ordinary computer and artifact grants.
- `api/agent_platform/harness.py`: Admit only the existing create_text_artifact output binding in the reduced profile; instruct direct publication for standalone text and preserve Computer for real workspace work.
- `api/agent_platform/openrouter_voice.py`: Remove production daily voice-session-start caps by default, preserve staging 3/12 and configurable bounded overrides, active-session concurrency, expiry, authority and accounting.
- `api/tests/test_authoring_skills.py`: Cover natural explicit text-file relevance and exclusion of external repository and binary format tasks.
- `api/tests/test_harness_tool_acceptance.py`: Execute real reduced harness graph with synthetic native text publication and no Computer instance.
- `api/tests/test_openrouter_voice.py`: Exercise uncapped production daily admission, positive caps, invalid overrides, staging protection, concurrent-session bounds and persistent closed-session readback in disposable PostgreSQL.


## Operational telemetry and incident evidence — 2026-12-27

- `api/admin_evidence.py`: Expose cross-service producer health, incident candidates, checkpoint gaps and durable exact-trace DAG attempt evidence.
- `api/agent_platform/computer.py`: Verify nonce-bound resource snapshot signature against the authenticated Computer receipt and enqueue its health independently.
- `api/agent_platform/fish_voice_session.py`: Measure ASR turn, observed language metadata, canonical inference, synthesis relay, socket delivery and client scheduling without speech content.
- `api/agent_platform/native_dag.py`: Correlate DAG waves, claims and exact opaque node-attempt identifiers to the goal without changing scheduling or retries.
- `api/agent_platform/surfaces/admin.py`: Expose bounded incident and exact trace evidence through existing authorized admin tool; require evidence and qualify unknowns.
- `api/main.py`: Accept version-compatible authenticated producer health envelopes in the existing internal service trace ingress.
- `api/observability.py`: Project reviewed DAG attempt reference and phase sequence onto the canonical service journal.
- `api/service_telemetry.py`: Persist bounded producer epoch health; aggregate unique terminal spans, candidate missing terminals, and durable DAG dependencies and attempt intervals.
- `api/tests/test_computer_readiness.py`: Test nonce-bound signed Computer resource snapshot and reject tampering with synthetic receipts.
- `api/tests/test_native_dag_postgres.py`: Check actual durable DAG attempt projection and dependencies in the disposable PostgreSQL workflow fixture.
- `api/tests/test_service_telemetry.py`: Test bounded health metadata, unique measurement IDs, compatible event wire shape and PostgreSQL journal projections.
- `apps/sandbox_runner/namespace_backend.mjs`: Record existing namespace startup qualification stages and elapsed time without additional startup work.
- `apps/sandbox_runner/package.json`: Include process resource telemetry tests in the existing Computer runner unit script.
- `apps/sandbox_runner/server.mjs`: Sample running Computer resources locally and attach independently signed cached snapshot to genuine authenticated responses only.
- `apps/sandbox_runner/resource_telemetry.mjs`: Read bounded proc and cgroup observations, safe process families, idle allocation counts and startup phase diagnostics.
- `apps/sandbox_runner/resource_telemetry.test.mjs`: Exercise bounded process family aggregation, cgroup memory breakdown and startup records in synthetic fixtures.
- `web/backend/telemetry.py`: Publish Web exporter epoch health through existing bounded authenticated ingestion without extra Computer traffic.
- `web/frontend/src/openrouter-voice.js`: Acknowledge one server-issued audio receipt after Web Audio scheduling, not after confirmed audible playback.


## Optional telemetry dependency boundary

- `api/agent_platform/artifacts.py`: Keep telemetry optional in SDK-only runtimes; retain async call semantics and trusted propagation.
- `api/agent_platform/computer.py`: Keep telemetry optional in SDK-only runtimes; retain async call semantics and trusted propagation.
- `api/agent_platform/hatchet_cron.py`: Keep telemetry optional in SDK-only runtimes; retain async call semantics and trusted propagation.
- `api/agent_platform/hatchet_library_events.py`: Keep telemetry optional in SDK-only runtimes; retain async call semantics and trusted propagation.
- `api/agent_platform/jobs.py`: Keep telemetry optional in SDK-only runtimes; retain async call semantics and trusted propagation.
- `api/agent_platform/mcp_managed_catalog.py`: Keep telemetry optional in SDK-only runtimes; retain async call semantics and trusted propagation.
- `api/agent_platform/native_canary.py`: Keep telemetry optional in SDK-only runtimes; retain async call semantics and trusted propagation.
- `api/agent_platform/native_workflows.py`: Keep telemetry optional in SDK-only runtimes; retain async call semantics and trusted propagation.
- `api/agent_platform/operly_workflow_dispatch.py`: Keep telemetry optional in SDK-only runtimes; retain async call semantics and trusted propagation.
- `api/agent_platform/web_research.py`: Keep telemetry optional in SDK-only runtimes; retain async call semantics and trusted propagation.
- `api/tests/test_service_telemetry.py`: Keep telemetry optional in SDK-only runtimes; retain async call semantics and trusted propagation.
- `api/service_trace_hooks.py`: Keep telemetry optional in SDK-only runtimes; retain async call semantics and trusted propagation.

## W3C random ID propagation

- `api/service_telemetry.py`: Verify signed trace flags including W3C random ID flag; constrain worker token to native private endpoints and agent token to private agent execution.
- `api/agent_platform/jobs.py`: Propagate current trace to the already authenticated private agent job endpoint.
- `api/tests/test_service_telemetry.py`: Regression for W3C sampled/random worker parent and public route denial.

## Cross-service qualification follow-up

- `.github/workflows/dragonzpyder-api.yml`: Run service-journal regressions in regular and disposable PostgreSQL CI.
- `.github/workflows/web.yml`: Run Web edge trace regressions in Web CI.
- `api/identity/http_bridge.py`: Allow isolated identity operator runtime without optional OTel installed.
- `api/tests/test_service_telemetry.py`: Verify journal SQL in temporary PostgreSQL schema, deduplication, exact goal link and ambiguous owner denial.

## 2026-12-26 — Correlated cross-service observations

- `api/service_telemetry.py`: Metadata-only bounded trace queue, authenticated producer validation, seven-day indexed journal and ASGI checkpoints; no payload or authorization changes.
- `api/admin_evidence.py`: Expose bounded exact trace, group and unique owner-linked request/goal evidence with missing-source semantics.
- `api/admin_records.py`: Prepare additive trace journal alongside existing admin evidence schema.
- `api/agent_platform/artifacts.py`: Trace create, read, describe and delete boundaries without content or authority changes.
- `api/agent_platform/computer.py`: Measure readiness and MCP calls; admit remote runner receipt only after nonce-bound signature validation.
- `api/agent_platform/first_party_chat.py`: Trace conversation DB scope and exact committed request admission; preserve root correlation.
- `api/agent_platform/hatchet_cron.py`: Observe background cron wake and propagate trusted worker trace.
- `api/agent_platform/hatchet_library_events.py`: Observe event dispatch and propagate trusted worker trace.
- `api/agent_platform/jobs.py`: Observe background gateway job dispatch.
- `api/agent_platform/mcp_managed_catalog.py`: Trace existing catalog discovery, describe and invocation without arguments.
- `api/agent_platform/native_canary.py`: Trace existing native canary wake.
- `api/agent_platform/native_dag.py`: Mark caught DAG node failures as failed spans, preserving existing attempt fences.
- `api/agent_platform/native_workflows.py`: Observe schedules, serial phases and worker maintenance/wake boundaries; retain scheduling links.
- `api/agent_platform/openrouter_voice.py`: Link reviewed voice lifecycle checkpoints to canonical request identity.
- `api/agent_platform/operly_workflow_dispatch.py`: Observe periodic Operly dispatch boundary, not external execution internals.
- `api/agent_platform/web_research.py`: Observe external research search and fetch boundaries without query or URLs.
- `api/agent_platform/worker.py`: Start and stop independent background trace exporter.
- `api/identity/http_bridge.py`: Observe restricted identity DB scope without storing credentials or queries.
- `api/main.py`: Install ASGI journal middleware, additive writer lifecycle, authenticated bounded producer ingestion and admin reads.
- `api/observability.py`: Reuse actual OTel IDs for reviewed spans, configurable journal sampling and safe async boundary instrumentation.
- `api/provider_gateway.py`: Use current trusted propagation context instead of arbitrary incoming parent headers.
- `apps/sandbox_runner/server.mjs`: Return nonce-bound signed metadata receipt for authenticated runner calls; record response readiness, not client delivery.
- `apps/sandbox_runner/trace_export.mjs`: Include MCP runner operation in reviewed export categories.
- `web/frontend/src/admin.jsx`: Add trace search, exact trace navigation and request-linked service observations.
- `web/main.py`: Install Web edge instrumentation, authenticated private propagation and independent exporter; reject forged parent headers.
- `web/backend/telemetry.py`: Bounded Web-owned edge and proxy span observations, private HMAC propagation and independent batch exporter.
- `api/tests/test_service_telemetry.py`: Synthetic tests of trace identity, metadata validation, parent proof, and ASGI streaming lifecycle.
- `web/tests/test_service_telemetry.py`: Synthetic test of Web-generated trace, signed handoff, and streaming observations.

Local targeted API/Web tests and frontend build passed; PostgreSQL-dependent tests skipped locally. CI and production verification pending.

## 2026-12-26 — Foreground request lifecycle telemetry increment

- `api/main.py`: At exact foreground Personal chat/stream API entry, initialize optional privacy-minimal in-memory trace before route parsing; no request data, new network write or unauthorized durable trace.
- `api/agent_platform/request_trace.py`: Add fixed lifecycle stages and fail-open duration recorder using existing monotonic collector and reviewed metadata projection; reuse existing event schema, limits and journal.
- `api/agent_platform/first_party_chat.py`: Transfer early collector through authentication and foreground admission into existing owner-bound journal; measure preflight, ledger reservation, journal initialization, persistence and server response readiness. Accept bounded ordered optional browser first-event/result-available metrics in existing authenticated idempotent delivery receipt.
- `api/admin_evidence.py`: Project two reviewed numeric client delivery checkpoints by existing exact unique request/owner scope; structured stages reuse shared allowlist. Older clients remain unknown.
- `api/tests/test_first_party_request_ledger.py`: Exercise early admitted trace order and durations, no replay, owner-scoped delivery and invalid timing order with synthetic fixtures.
- `api/tests/test_request_trace.py`: Exercise monotonic lifecycle offsets, fixed stage privacy and fail-open recording without paid provider calls.
- `api/tests/test_admin_evidence.py`: Extend disposable PostgreSQL client timing projection fixture to assert first event and result receipt; live DB verification pending.
- `web/frontend/src/workspace-controller.js`: Measure first adapter event and returned result on the same client monotonic clock as existing first delta and apply receipt; no extra network call or permission change.
- `web/frontend/src/admin.jsx`: Add explicit per-attempt lifecycle coverage and separately displayed client-relative events, unknown for missing coverage; do not infer delivery or causality from server response readiness.

## 2026-12-26 — Recheck active action account in mixed DAG regression

- `api/agent_platform/native_dag.py`: Before node action binding, reject missing, revoked or unreviewed owner aliases, then reject pinned Google private effects.
- `api/tests/test_native_dag_postgres.py`: Supply the actual synthetic owner inventory contract for the exact non-Google action fixture; explicitly verify Google and revoked alias denials before action dispatch.

## 2026-12-26 — Reviewed Google finite DAG reads

- `api/agent_platform/google_workspace_mcp.py`: Define exact pinned service/name/scope policy, separate default-off finite DAG gate; keep recurring/background capability manifests unchanged.
- `api/agent_platform/mcp_connections.py`: Check finite Google read policy under owner/alias lock before credential refresh and again against refreshed scopes; deny foreign, revoked or reduced grants.
- `api/agent_platform/mcp_managed_catalog.py`: Admit exact finite reviewed reads only from authenticated current owner scope; keep reusable durable grants and foreground discovery independent; isolate schema cache modes.
- `api/agent_platform/native_dag.py`: Scope proposals to exact reviewed reads; reject Google writes until a dedicated private effect contract exists, recheck before dispatch and node execution.
- `api/agent_platform/native_workflows.py`: Apply finite MCP preflight to authenticated direct creation before scheduling.
- `api/agent_platform/first_party_chat.py`: Bind exact finite read catalog for explicit or unique opted-in accounts and recheck frozen confirmation before scheduling.
- `api/tests/test_google_workspace_mcp.py`: Verify pinned profiles, default-off finite scope, no recurring promotion, exact unique proposal selection/revocation.
- `api/tests/test_mcp_connections.py`: Verify actual owner-scoped grant denies unsupported, foreign, revoked and narrowed refresh scopes without provider calls.

## 2026-12-26 — Versioned native platform and bounded media DAG adapters

- `api/agent_platform/platform_capabilities.py`: Add versioned reviewed native capability descriptors and exact literal read/write adapters; reuse owner-scoped Projects, Tasks, Files services and stable private project identity.
- `api/agent_platform/native_dag.py`: Add separate default-off native/media flags, versioned descriptor validation, exact media artifact scope and workflow-wide maximum four paid media calls; preserve no replay and current lease authority.
- `api/agent_platform/native_workflows.py`: Restrict new native adapter to finite DAG mode; verify exact media input source receipt and expose accurate proposal guidance.
- `api/agent_platform/workflow_chains.py`: Surface inert native descriptor catalog and typed read/write contracts only to reviewed workflow discovery.
- `api/agent_platform/workflow_providers.py`: Bind trusted durable goal and exact output names only for DAG media; preserve serial binding defaults.
- `api/agent_platform/media_tools.py`: Enforce aggregate workflow media limit across node attempts under existing owner lock, recheck current lease/authority before gateway dispatch, reject unexpected output names before publication, retain exact input identity.
- `api/tests/test_native_dag_postgres.py`: Exercise explicit native write proposal and actual shared service receipts/cancel, synthetic metered media handoff and aggregate quota/lease denial without provider calls.
- `web/frontend/src/transcript-store.js`: Accept only correctly pinned finite mixed media scope matching actual tool names.
- `web/frontend/src/WorkflowReview.jsx`: Show exact native project action and metered media operation labels in the review card.
- `web/frontend/scripts/test-workflow-fixtures.mjs`: Verify correctly scoped server-pinned speech artifact review and mismatched media scope denial.
## 2026-12-26 — Exact Computer publication recovery and remote Calendar failure category

- `api/agent_platform/harness.py`: Instruct the Computer to confirm nonempty relative paths and byte sizes in the producing command and reconcile one missing export before retry, without extra preflight dispatch.
- `api/agent_platform/computer_artifacts.py`: Distinguish a verified missing-file export from an uncertain publication with a fixed safe recovery instruction and no storage success claim.
- `api/tests/test_computer_readiness.py`: Assert typed missing-file publication failure, no storage write, and safe guidance.
- `apps/sandbox_runner/mcp_runner.mjs`: Preserve the exact Calendar events-not-returned category from the restricted MCP runner and bounded diagnostics.
- `apps/sandbox_runner/mcp_runner.test.mjs`: Accept only the exact allowlisted category and deny additional private fields and unknown error categories.

No change to namespace qualification, persistent shared workspace or provider grants. The exact old Computer deployment is not evidence of the new startup path.

## 2026-12-26 — Propose exact unambiguous scheduled accounts without manual picker

- `api/agent_platform/native_dag.py`: Restrict candidate account inventory to authenticated current active records and exact reviewed scheduled tool names; automatic discovery is only a proposal ceiling.
- `api/agent_platform/native_workflows.py`: Revalidate proposal candidates and freeze only explicitly referenced account aliases; deny ambiguous or unavailable reads before scheduling.
- `api/agent_platform/first_party_chat.py`: Reuse authorized unique opted-in account discovery for schema-only scheduled proposals with fresh owner/account revalidation and no durable grant.
- `api/agent_platform/harness.py`: Remove only unreviewed foreground broker read schemas from the workflow discovery candidate projection when the mixed gate is active; actual foreground bindings remain unchanged.
- `api/tests/test_native_dag_postgres.py`: Verify proposal-only Gmail/Calendar account selection, manual restriction, ambiguity/revocation, exact action draft with zero scheduling, and actual broker disconnected account denial.
- `web/frontend/tests/native-routing.spec.js`: Assert ordinary natural prompt requires no manual MCP picker before showing the server-owned exact mixed-plan review.

## 2026-12-26 — Gated DAG one-shot inference and exact artifact handoff

- `api/agent_platform/capability_hub.py`: Add explicit metered inference effect classification; no continuation or blind replay of that effect.
- `api/agent_platform/native_dag.py`: Bind one bounded no-tool model response under the immutable parent gateway budget; independently verify declared artifact input and output identities and storage readback.
- `api/agent_platform/native_workflows.py`: Restrict inference to finite DAG mode and preserve explicit selected attachments only for gated handoff.
- `api/agent_platform/workflow_chains.py`: Define the reviewed typed workflow inference schema with literal instruction and data-only binding; discovery never grants the tool.
- `api/tests/test_native_dag_postgres.py`: Test gateway parent-budget binding without real inference, actual encrypted artifact readback and cross-owner denial in disposable PostgreSQL.
- `web/frontend/src/WorkflowReview.jsx`: Allow editing reviewed mixed graphs with explicitly declared artifact outputs.
- `web/frontend/src/transcript-store.js`: Accept exact finite mixed review metadata with bounded selected attachment IDs and server-pinned tool contracts.

Depends on the reviewed mixed DAG draft; separate default-off inference and artifact gates, no live calls or rollout.

## 2026-12-26 — Reviewed mixed-tool DAG increment

- `api/agent_platform/native_dag.py`: Add default-off reviewed mixed-node binding, attempt-scoped Computer isolation, current authority and fail-closed non-pure outcome handling.
- `api/agent_platform/native_workflows.py`: Preserve exact selected MCP accounts in reviewed DAG proposals; pin contracts and pass trusted worker binding context.
- `api/agent_platform/workflow_chains.py`: Serialize typed dependency data as bounded JSON and report separate mixed capability readiness to proposal discovery.
- `api/agent_platform/mcp_durable_grants.py`: Prevent a reviewed connector grant from being installed after any concurrent DAG attempt has been claimed.
- `api/tests/test_native_dag_postgres.py`: Test concurrent real managed MCP broker fixtures, owner isolation, reviewed native read routing and non-pure expired attempt fencing.
- `web/frontend/src/WorkflowReview.jsx`: Preserve graph review of mixed reviewed chains without claiming pure-only execution or treating proposal as a receipt.
- `web/frontend/src/transcript-store.js`: Accept server-pinned finite mixed DAG proposals with exact connector and Computer scope, while rejecting unpinned or substituted scopes client-side.
- `web/frontend/scripts/test-workflow-fixtures.mjs`: Cover correctly pinned mixed graph review acceptance and mismatched authority shape rejection.
- `web/frontend/tests/native-routing.spec.js`: Exercise natural chat request to server-authored mixed review, visible selected scope and actual dataflow before explicit confirmation.

No production flag, schema, service or budget change; mixed execution remains a staged draft.

## 2026-12-26 — Qualify compatible voice stream completion and typed failure receipts

- `api/agent_platform/gateway_stream.py`: Accept explicitly bounded zero-index terminal no-op and usage-only frames; reject duplicate finish, malformed/nonzero choices, post-finish payload and incomplete tool streams with fixed codes; preserve only bounded known accounting metadata on rejection, never raw content or reasoning.
- `api/agent_platform/gateway_protocol.py`: Define reviewed stream error vocabulary and classify only typed gateway envelopes.
- `api/main.py`: Translate rejected provider streams to a typed gateway error, retain known usage and correlate gateway and canonical request IDs, with no inference fallback/replay.
- `api/agent_platform/execution_contract.py`: Keep malformed paid streams outside transport retry and incomplete answer recovery.
- `api/agent_platform/run_telemetry.py`: Capture reviewed stream codes from the typed gateway envelope.
- `api/agent_platform/openrouter_voice.py`: Correlate transcription, canonical chat, speech admission and playback receipt using fixed checkpoint labels and canonical request IDs; no user content or secrets.
- `api/admin_evidence.py`: Project fixed provider-stream failure labels through existing diagnostic evidence.
- `web/frontend/src/admin.jsx`: Explain stream-specific failures and avoid blind replay recommendations.
- `api/tests/test_gateway_stream.py`: Qualify compatible tail, bounds, rejection, redaction and no-retry classifications.
- `api/tests/test_fastapi_gateway.py`: Exercise actual voice gateway endpoint with mock SSE and metering receipts.
- `api/tests/test_openrouter_voice.py`: Extend disposable PostgreSQL voice fixture through valid stream, speech, playback and rejected stream with no replay or TTS.
- `.github/workflows/dragonzpyder-api.yml`: Include focused stream tests in the normal API contract gate.

## 2026-12-26 — Causal native validation and request diagnosis

- `api/agent_platform/user_context.py`: Preserve source-level history, chat and context validation/availability/consent observations with fixed labels only; maintain owner authorization and previous validation bounds.
- `api/agent_platform/request_trace.py`: Add reviewed native validation stages, schema-field and rule vocabulary, typed native argument errors and safe Pydantic field projection.
- `api/agent_platform/run_telemetry.py`: Capture native validation receipts using exact existing operation IDs and allowlisted boundary metadata even when structured tracing is disabled.
- `api/admin_evidence.py`: Project reviewed native diagnostic codes and fixed field/rule/phase at the existing receipt boundary, filtering arbitrary stored text.
- `web/frontend/src/admin.jsx`: Highlight first observed issue per attempt or receipt, next step, capability decisions, response/client/objective distinctions and missing-evidence caveats.
- `api/tests/test_user_context.py`: Exercise real source and callback validation, operation correlation and redaction.
- `api/tests/test_admin_evidence.py`: Qualify safe stored validation projection in disposable PostgreSQL.
- `web/frontend/tests/admin-usability.spec.js`: Check customer-facing request evidence shows exact first native validation with distinct task disposition.
- `docs/first-party-structured-trace.md`: Document scoped order, fixed metadata and trace-off legacy behavior.

## 2026-12-26 — Simplify natural titles and capture privacy-bounded title diagnostics

- `api/agent_platform/conversation_titles.py`: Accept ordinary bounded semantic titles without topic-overlap rejection; preserve privacy, format and ownership checks, improve appearance fallback and record terminal title decisions.
- `api/agent_platform/execution_journal.py`: Add separately fenced optional title observation and validate safe candidate fields at persistence.
- `api/agent_platform/request_trace.py`: Register terminal title generation stage.
- `api/admin_evidence.py`: Project reviewed title metadata only; redact unexpected text at reading boundary.
- `api/tests/test_conversation_titles.py`: Verify natural titles, length, privacy and safe diagnostic capture.
- `api/tests/test_request_trace.py`: Qualify title request and owner fence, exact candidate projection and defense-in-depth redaction in existing disposable PostgreSQL fixture.
- `web/frontend/src/admin.jsx`: Show title outcome, candidate disposition, fallback, reason and duration alongside structured request trace.
- `web/frontend/tests/admin-usability.spec.js`: Exercise title candidate/fallback/reason, redaction and separate attempt counts within the request evidence page.
- `docs/first-party-structured-trace.md`: Document optional capture flag, privacy bounds, correlation and retention.
## 2026-12-26 — Reduce cold Computer startup without weakening readiness gates

- `apps/sandbox_runner/namespace_backend.mjs`: Combine the independent fresh-guest cross-user filesystem and actual Chromium localhost/screenshot tests in one empty namespace invocation, saving one launch while preserving the original owner snapshot and all network, descendant cleanup, handoff, rollback, concurrent-guest and persistent-disk checks. Require confirmed cleanup and successful helper receipts at each positive gate; log fixed stage names, outcomes and monotonic durations only.
- `apps/sandbox_runner/server.mjs`: Start serving only after coordination and full Computer namespace qualification; restrict MCP execution separately to its verified instance preflight. Do not delay already-qualified Computer serving for unrelated MCP startup. Keep signed authentication and replay fences before admission; a pending MCP gate never authorizes provider invocation.
- `apps/sandbox_runner/mcp_runner.mjs`: Bound authenticated startup wait to four seconds and eight waiters, reject timeout, cancellation and invalid readiness receipts before any user provider dispatch.
- `apps/sandbox_runner/namespace_backend.test.mjs`: Offline exact qualification sequence fixtures require both fresh filesystem separation and real browser check evidence, all six cleanup receipts, rollback and workspace handoff. Negative cases cannot proceed to subsequent probes.
- `apps/sandbox_runner/mcp_runner.test.mjs`: Prove delayed verified startup, bounded admission, aborted requests, timeout and invalid receipt handling.
- `api/agent_platform/first_party_chat.py`: Share one concise Computer progress reporter across direct child operations without changing any per-operation health, authority or dispatch gates.
- `api/agent_platform/computer_run.py`: Add request-local readiness message coalescing; no authority changes or synthetic success.
- `api/tests/test_computer_readiness.py`: Verify independent reporters emit short status messages once per request while preserving existing readiness fence regressions.

Scope: All runtime isolation probes still execute on every boot; no cache, forged build attestation, relaxed namespace policy, budget, image security or environment changes. Guest launches in the base qualification decrease from seven to six; the independent MCP preflight is off the Computer critical path. Offline tests are not Railway cold-start timings; the exact image CI and authorized production qualification remain required.
## 2026-12-26 — Preserve interaction during delayed identity and history at boot

- `web/frontend/src/PersonalTemplate.jsx`: Release the canonical V4 shell after a bounded pending-identity wait, applying only the generic pre-paint theme hint (no account data restoration). After authenticated appearance settles, an independent slow conversation history may not block local drafting or owner-bound product navigation. Keep secondary route restoration gated on the confirmed session, and show neutral opening-conversations status until initial selection settles or the user explicitly starts a chat. Preserve original delayed-hydration attachment/recovery/owner checks.

- `web/frontend/src/LuminousShell.jsx`: Disable owner-bound destinations while native identity is pending; local fresh-chat selection remains usable.
- `web/frontend/tests/native-routing.spec.js`: Retain all delayed hydration assertions and additionally verify Tasks is disabled until native identity resolves.

Fixes four browser regressions in the official Linux and Windows jobs by restoring the original interaction contract and extending the existing isolation assertion. No authentication, consent, provider or deployment changes.

## 2026-12-26 — Canonical V4 cold boot and safe native surface restoration

- `web/frontend/app.html`: Introduce a responsive, content-free first-paint scaffold with a readable status and slow-start recovery choices. Keep SSR content accessible with JavaScript disabled, and hide/inert the interactive root only while the bootstrap is pending. Use a validated theme-only tab hint or device/system preference for the scaffold; no account data, role, credentials, or permission cache.
- `web/frontend/src/PersonalTemplate.jsx`: Render V4 in both the anonymous server and first React render; explicit `?ui=v3` alone selects V3. Release scaffold after runtime, initial authorized chat selection, route surface and appearance settle; preserve session error focus. Persist only allowlisted native panel names in the URL and restore under current native session; preserve independent conversation locators.
- `web/frontend/src/ProductAppearance.jsx`: Remember only resolved light/dark paint mode in the current browser tab after accepting a server appearance receipt; clear on appearance/session teardown. The revisioned owner-scoped snapshot remains authoritative, no account snapshot stored or appearance mutation added.
- `web/frontend/src/ui-preferences.js`: Bounded tab-local light/dark paint hint; existing explicit local preference saves keep it synchronized. No new network request or permission.
- `web/frontend/src/runtime.jsx`: Initialize presentation-only bootstrap completion state to false in anonymous server and browser snapshots.
- `web/frontend/src/workspace-controller.js`: Mark first authorized conversation hydration complete independently of the approvals feed; release also on auth/error completion. No changes to existing retrieval, recovery, authorization, consent or scheduling logic.
- `web/frontend/src/pages.jsx`: Report adapter startup failure as a terminal boot outcome, allowing the existing session error and retry UI to appear.
- `web/frontend/scripts/check-build.mjs`: Assert canonical V4 static markup, no V3 welcome/sidebar path in normal prerender, and the readable loading status; existing controller-ID and asset checks retained.
- `web/frontend/playwright.config.mjs`: Include first-render regressions in the standard Linux and Windows browser suite.
- `web/frontend/tests/app-boot.spec.js`: Browser fixtures separately hold the compiled entry and account appearance, sample visible frames, verify V4 throughout, theme and desktop/mobile viewport, Activity refresh/new-tab URL allowlist, auth and appearance failures, rollback and no-JS fallback. Synthetic same-origin routes only, no data or permission mutations.

Scope: presentation and read-only route restoration; no new service call, production flag, schema migration, deployment, or metered inference. Broader retirement of the compatibility drawer/command events, legacy transport and shared CSS/DOM contracts needs independent parity evidence before removal. Local Vite production/prerender/desktop build and 63 Web static/unit checks passed; final browser fixtures and repository CI remain candidate qualification. Production live verification is pending.
## 2026-12-26 — Native conversation navigation, appearance, recall and storage

- `api/agent_platform/platform_capabilities.py`: Bind exact owner-authenticated foreground navigation targets and existing appearance editor preview/get plus native file quota through the existing `platform` primitive. These read/presentation receipts authorize no account mutation, arbitrary URL, role, grant or background effect.
- `api/agent_platform/first_party_chat.py`: Admit natural recall from saved facts and opted-in prior history separately; bind native account appearance and Web presentation for direct requests; suppress unrelated automatic Computer/MCP for exact native-only objectives, retain user-selected attachment/account/durable scope. Exact navigation and appearance preview response projections require real platform receipts and do not claim render confirmation.
- `api/agent_platform/foreground_recovery.py`: Record initial native-only scope consistently, suppress unrelated automatic authority and do not infer new capabilities on recovery.
- `api/agent_platform/harness.py`: Tell the reduced harness to use the exact reviewed platform methods for native surface actions, quota and appearance, to use bounded history tool inputs, and to keep unavailable capabilities distinct from missing evidence.
- `api/agent_platform/user_context.py`: Bound history search query/limit in the model-facing schema and return corrective validation messages before the handler. Preserve all owner, consent, bounded retrieval, source link and history checkpoint fences.
- `api/agent_platform/personal_inventory.py`: Recognize ordinary native storage/capacity questions without treating an external Drive or write objective as native read authority.
- `web/frontend/src/workspace-controller.js`: Accept exactly one fixed navigation receipt from the current request, current authenticated owner/session, still-viewing active conversation and visible chat; fixed same-origin destinations only, no stale or replayed response navigation. Recorded dispatch is not proof of actual rendering.
- `web/frontend/src/NativeFileLibrary.jsx`: Display authoritative account quota and remaining bytes/file slots; distinguish unavailable from zero, retain owner/session fence, classify 429 copy rejection as a capacity error rather than an uncertain write.
- `api/tests/test_first_party_chat.py`: Exercise natural prompt admission, actual native bindings, exact owner scope/revocation, denial of unbound targets and malformed history arguments.
- `api/tests/test_first_party_request_ledger_postgres.py`: Exercise native Settings navigation and appearance editor receipts through actual owner-specific foreground ledger/checkpoints with synthetic model; verify idempotent receipt readback, no stored appearance mutation, no cross-owner preference exposure, real native quota from the owner library ledger.
- `web/frontend/tests/native-routing.spec.js`: Authenticated browser fixture for exact current-request Settings navigation, stale/invalid/foreign destination denial, and real storage quota UI.

Gate: provider-free local regression plus official API/PostgreSQL and Web CI; production rollout and actual user prompt/provider qualification remain outstanding. No production flags, account state, provider calls, deployment or role changes. The UI shape and server grants do not prove every website action works conversationally. See [capability coverage and remaining gates](../native-conversation-coverage.md).
## 2026-12-26 — Simplify the Admin operational home without losing evidence

- `web/frontend/src/admin.jsx`: Maintain one route catalog, pin operator actions, progressively disclose secondary routes, search every catalog entry and expand active sections. Start Home with request/owner triage; load platform trends and connected source checks on explicit disclosure. Default owner/request queues to observed attention while keeping all snapshots, exact IDs, existing evidence and filters. Uncertain is not proven failure.
- `web/frontend/src/admin.css`: Compact the operational rail, quick actions, owner cards and responsive disclosure; preserve keyboard focus and mobile navigation without hiding destination routes.
- `web/frontend/tests/admin-usability.spec.js`: Exercise complete catalog discovery, keyboard section controls, lazy evidence reads, desktop/mobile layouts, retained state categories and exact request drilldown in Chromium against bounded synthetic snapshots.
- `docs/codebase/IMPLEMENTATION.md`: Record operational presentation and legacy retirement gates.

No new data collection, API contract, provider call, authorization change or rollout. Exact failure details remain in the existing request evidence destination.
## 2026-12-26 — Compact recorded Gmail and Calendar results in native chat

- `api/agent_platform/workspace_results.py`: Keep bounded provider-observed projections and existing exact HTTPS-host allowlists. Distinguish recorded email snippets and body excerpts. Add strictly typed empty-page and known reviewed-read denial/unavailable notices; suppress IDs-only Gmail content and absent/malformed result shapes. No query, credential, error message or account identifier in notices.
- `api/agent_platform/mcp_managed_catalog.py`: Capture a fixed read notice only after a reviewed endpoint/grant produced a known terminal provider failure, without altering the authorization, retry, dispatch or error outcome. No generation of notices from pre-admission failures or mutations.
- `api/tests/test_mcp_interactive.py`: Verify explicit empty arrays, denied/unavailable read classifications, IDs-only and unknown-result exclusion, action exclusion and snippet/body differentiation.
- `web/frontend/src/WorkspaceResultCards.jsx`: Reuse the authenticated request-bound Workspace cards in chat, native tool views and the research desk. Compact email list with local filter, single expanded returned excerpt and reviewed source links; Calendar Agenda/Day/Week with local date navigation, explicit browser timezone, date-only all-day handling and unzoned values kept unconfirmed. Counts and date filters refer only to returned records, never inbox totals, free/busy or live calendar coverage. No new provider queries, direct writes or implicit mark-as-read.
- `web/frontend/src/workspace-center.css`: Responsive, accessible result panel with shared theme variables, locally bundled service icons, long-text safety and compact touch-accessible navigation.
- `web/frontend/tests/native-routing.spec.js`: Browser fixtures through actual authenticated chat submission with request-bound provider data, no network writes from local previews or filters, no output for a blocked response, explicit empty/denied state, offset and all-day date boundaries, safe link and text rendering, mobile/desktop and theme checks.

This increment is presentation and trusted read-state reporting, not an embedded Gmail/Calendar replacement. Reopening a source uses its existing provider link; replies, sends, event creation or mutation continue to use independently authorized exact approval surfaces, since cards do not carry an actionable grant or schema identity. Unobserved provider failures and complete result pagination remain unverified. No live provider calls, external effects or deployment.
## 2026-12-26 — Review new human-only route inventory

- `docs/codebase/HUMAN_CAPABILITY_PARITY.json`: Review and classify additional native HTTP endpoints as human or runtime protocol only; no implicit model authority or permission change.

## 2026-12-26 — Clear memory controls and reviewed project deletion

- `.github/workflows/dragonzpyder-api.yml`: Include project deletion confirmation and isolated PostgreSQL contract tests in existing CI jobs.
- `api/agent_platform/first_party_chat.py`: Expose owner-scoped deletion impact and require a current digest-bound explicit confirmation for folder deletion.
- `api/agent_platform/personal_projects.py`: Snapshot exact owner membership and revision impact under project lock, block incoming dependencies and unknown cascades, verify retained conversations and committed deletion.
- `api/tests/test_fastapi_gateway.py`: Include the new project deletion preview API in the mounted route inventory.
- `api/tests/test_project_deletion.py`: Synthetic API auth and confirmation tests plus disposable PostgreSQL stale-review, isolation, unknown cascade and chat-preservation regression.
- `web/frontend/scripts/live-acceptance.mjs`: Use the reviewed deletion contract for explicit fixture cleanup; no live operation performed here.
- `web/frontend/src/PersonalMemoryControls.jsx`: Separate confirmed account permissions from optional preference summaries; explicitly save and read back consent, expose master recall pause.
- `web/frontend/src/PersonalTemplate.jsx`: Simplify saved memory records with search, review and explicit removal, and give project folders visible management and reviewed deletion.
- `web/frontend/src/ProjectDeletionReview.jsx`: Keyboard accessible impact preview with safe confirmation, stale review recovery and uncertain-write fencing.
- `web/frontend/src/design-tokens.css`: Responsive V4 memory and project management controls and readable impact review styles.
- `web/frontend/tests/native-routing.spec.js`: Browser fixture coverage for mobile recall permissions and safe project deletion with stale and blocked states.

Folder deletion now requires a fresh owner-scoped review; no chat or file deletion, no implicit removal of dependencies, and no automatic replay after unknown effects. Memory preserves existing consent and source navigation. No migration or live action.

## 2026-12-26 — Receipt-first interactive workflow and Activity inspector

- `web/frontend/src/WorkflowReview.jsx`: Add responsive bounded zoom, fit, orientation, keyboard/pointer panning and compact overview/minimap; label declared value, condition and order-only relationships without implying data transfer; retain plan editor and recorded state semantics.
- `web/frontend/src/NativeGoals.jsx`: Retain the established Activity overview, prioritize failed/blocked node details, add searchable status filters without removing graph topology, show safe diagnostic and next-step guidance, expected and actual recorded result, and genuine attempt/receipt evidence.
- `web/frontend/src/design-tokens.css`: Scoped compact responsive workbench, graph controls, statuses, layout, minimap and focus treatment.
- `web/frontend/tests/native-routing.spec.js`: Exercise fork/join lineage, failure guidance, filters, mobile pan, zoom, horizontal layout, fit, selection and screenshots without changing underlying scheduler semantics.
## 2026-12-26 — Native budget workbench and proposed media surface inventory

- `web/frontend/src/budget-state.js`: Define bounded budget rows, exact minor-unit calculation, scenario comparison and fixed typed dataset projection.
- `web/frontend/src/BudgetWorkspace.jsx`: Add chat-native editable categories, plan/scenario amounts, live totals/expense comparison, explicit reviewed save and conflict/readback UI.
- `web/frontend/src/budget-workspace.css`: Scoped responsive budget presentation and accessible controls, no model-specified scripts or styles.
- `web/frontend/src/workspace-state.js`: Expose verified revision and optional all-companion atomic batch fences; explicitly confirmed composite reload.
- `web/frontend/src/GenerativeUI.jsx`: Validate/register budget widget at bounded path-compatible placement, charge its render cost, retain local state and reuse existing docking.
- `web/frontend/src/component-contracts.js`: Register reviewed budget widget state and interaction metadata.
- `api/agent_platform/surfaces/web.py`: Mirror budget contract; focus discovery guidance; add explicitly non-executable versioned media/timecode action inventory.
- `api/tests/test_surface_registry.py`: Assert focused budget discovery, contract parity and no executable media action authority.
- `api/tests/test_native_workflows_postgres.py`: Qualify four typed budget datasets, all-or-nothing revision fences, exact readback and cross-owner/conversation denial.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Cover actual budget schema, exact amounts, scenarios, row addition/removal and hidden value rejection.
- `web/frontend/tests/native-routing.spec.js`: Exercise budget editing, comparison, confirmation, atomic save including unchanged companion datasets, reload, owner conversation and docked view state; mobile screenshot.
- `docs/workspace-authoring-qualification.md`: Distinguish implemented local budget, existing persistence and proposed future media action contract from unverified live capability.
- `docs/codebase/FILE_INDEX.md`: Index new budget modules and scoped CSS.

## 2026-12-26 — Qualify admin integration with native platform and history capabilities

- `.github/workflows/dragonzpyder-api.yml`: Combine both API test lists without dropping conversation-title, workflow, structured-trace and existing contract checks; include owner-only native admin authorization/revocation tests in normal CI.
- `api/agent_platform/request_trace.py`: Preserve new history retrieval/count/exposure stages and fixed platform/history tool identities and admission families through the optional structured trace. No user-specific dynamic names are exposed.
- `api/agent_platform/run_telemetry.py`: Review fixed native history tool family names alongside the platform primitive for bounded callback attribution.
- `api/admin_evidence.py`: Preserve known platform/history tool names and families in fixed legacy callback and error group projections; unknown dynamic labels remain redacted.
- `api/tests/test_request_trace.py`: Verify platform/history admission and retrieval markers survive the combined collector and evidence allowlists, without exposing arbitrary tool names.

Integrate #475 over exact combined native-capability candidate #476, preserving graph visuals, conversation title improvements, memory attribution, native workflow recovery and all source/document inventory. No feature flag activation, live trace migration, role change or deployment.

## 2026-12-26 — Read native scheduled tasks and recent files through platform

- `api/agent_platform/personal_inventory.py`: Conservative native list intent and bounded owner-scoped task metadata projection from the same finite workflow, recurring, event and legacy goal ledgers as Tasks UI. Explicit per-source availability/truncation, recorded status only, no provider IDs, session references, raw plan bodies, filters, inferred next cron wakes or mutations.
- `api/agent_platform/platform_capabilities.py`: Register read-only `personal.tasks.list` and `personal.files.list` on the existing progressively discoverable native platform primitive. Task sources can page separately; file listing accepts only bounded pagination, returns Library metadata not content, and never grants external account access.
- `api/agent_platform/artifacts.py`: Share bounded owner-scoped ready-file metadata service with native Library HTTP and platform inventory, without reading file bytes or object keys.
- `api/agent_platform/artifact_http.py`: Existing Library GET uses the shared metadata service and preserves its response and storage usage contract.
- `api/agent_platform/first_party_chat.py`: Admit the same platform primitive for relevant native task/file listing even without Projects readiness; maintain independent readiness and identity for each family, avoid unrelated MCP discovery for native-only inventory requests, do not substitute external Drive for unavailable native Library.
- `api/agent_platform/foreground_recovery.py`: Avoid unrelated automatic account discovery when the current authenticated request is native inventory-only.
- `api/agent_platform/harness.py`: Tell the reduced native harness to use platform list contracts before guessing task IDs or connected providers; qualify unavailable sources and file metadata.
- `api/tests/test_first_party_request_ledger_postgres.py`: Real disposable PostgreSQL finite/recurring/event/legacy records, own and foreign artifacts, exact live-style scheduled-tasks and recent-files prompts through the actual native foreground graph with synthetic model only. Verify all four sources, bounded metadata and pagination, cross-owner exclusion, no file-content read or MCP access, no scheduling, and explicit partial-source readiness.

No task or file mutation, new scheduler grant, actual provider call or production data access. Scope is metadata listing only, not task cancellation or file content.


## 2026-12-26 — Native Personal Projects through a stable platform capability

- `api/agent_platform/personal_projects.py`: Shared owner-bound Projects service for existing HTTP and native chat; preserve project lock, 100-project cap, identity conflict handling, exact committed readback and no external permission. Bind one stable create ID per authorized request and conservatively recognize a current-user explicit name or delegated name; vague, conditional and external-target requests cannot mutate native Projects.
- `api/agent_platform/platform_capabilities.py`: Introduce one interactive native `platform` discover/describe/invoke primitive with typed registered capabilities and server-owned scope. First family is Personal Projects list/create; separate readiness/read/write checks, explicit current-turn authorization, exact receipt and no arbitrary API path, owner ID, credential, schedule or implicit tool grant. Future platform functions register checked bindings, not new public primitive names.
- `api/agent_platform/first_party_chat.py`: Existing Projects GET/POST use shared service; native text requests admit platform only when pertinent, avoid unrelated app discovery for native-only project requests, preserve exact project receipt, give a plain-language naming clarification or truthful unconfirmed result, and prevent auto-recovery of unknown project mutations.
- `api/agent_platform/foreground_recovery.py`: Preserve selected accounts and avoid unrelated automatic MCP account discovery during native-only project admission.
- `api/agent_platform/harness.py`: Add trusted platform binding and native-first project guidance to reduced and standard Personal harnesses. No workflow, voice or external authority.
- `api/agent_platform/tool_outcomes.py`: Classify only trusted platform envelopes as native controlled outcomes; unknown effects stop subsequent inference rather than replaying.
- `api/agent_platform/run_telemetry.py`: Add fixed platform admission, callback and native failure family (no input names, owner IDs or project content in telemetry).
- `api/admin_evidence.py`: Project fixed platform admission and callback failure family in privileged evidence.
- `web/frontend/src/workspace-controller.js`: Invalidate project inventory only on exact current-session, request-matching confirmed native create receipt.
- `web/frontend/src/PersonalTemplate.jsx`: Refresh sidebar from the same owner-scoped Projects GET when a confirmed chat receipt arrives; do not fabricate a folder or issue a second mutation.
- `api/tests/test_first_party_request_ledger_postgres.py`: Synthetic model through actual foreground graph, two-turn vague/authorized project request, real PostgreSQL project service and HTTP list/create, owner isolation, no MCP discovery, verified receipt and replay, wrong name/owner/raw route/revocation controls.
- `web/frontend/tests/native-routing.spec.js`: Browser fixture for exact native receipt and real inventory refresh without a duplicate API POST. FE15 visual capture waits for the actual composer bottom-scroll state before screenshot (verified mobile hydration race; no baseline or threshold change).

Scope: this first typed platform family covers interactive creation and listing only. Rename, delete, assignment, planning, workflow trigger integration and additional platform families require separate reviewed contracts. No production project, account, provider or deployment change.


## 2026-12-26 — Honest DAG node status visuals and settled progress

- `api/agent_platform/native_workflows.py`: Read bounded owner-scoped node status counts for listed DAG goals within the same repeatable-read snapshot as the parent cursor. Return settled nodes only if the ledger matches the declared count and successful cursor; existing serial or unavailable historical ledgers retain safe legacy readback without inventing counts.
- `api/tests/test_native_dag_postgres.py`: Verify actual successful and skipped node totals through the owner-scoped ASGI list, including after DAG admission disable and a separate owner.
- `web/frontend/src/NativeGoals.jsx`: Distinguish settled nodes from successful receipts at top-level and in the detailed graph. Use a recorded future due time to label waiting while keeping canonical pending counts.
- `web/frontend/src/WorkflowReview.jsx`: Larger graph node slots, full accessible labels, explicit state legend, accessible horizontal diagram navigation and honestly destination-colored prerequisite edges; dashed blocked, skipped and not-started edges are not evidence of transfer.
- `web/frontend/src/design-tokens.css`: Preserve readable status labels under long titles and supply distinct green completed, blue running, amber waiting/approval, red failed/blocked and gray skipped/not started.
- `web/frontend/tests/native-routing.spec.js`: Verify colors, full status geometry and recorded state, 5/5 settled with 4 successes/1 skip, and desktop/mobile graph screenshots; await the real smooth composer scroll to settle before the unchanged fixed visual reference comparison.

## 2026-12-26 — Restore materialized owner-history recall and bounded multi-topic discovery

- `api/agent_platform/first_party_chat.py`: Replace raw checkpoint tuple message lookup with state hydration of the already constructed native graph; retain owner authentication and history opt-in and avoid model calls.
- `api/agent_platform/user_context.py`: Materialize DeltaChannel history, retain eight recent and up to four additional partial-title conversations; interleave bounded candidate reads and expose explicit unavailable/truncated coverage. Accept bounded compound questions without unbounded embedding input. Record only aggregate recall statistics.
- `api/agent_platform/harness.py`: Guide independent topic lookup and incomplete coverage explanation.
- `api/agent_platform/run_telemetry.py`: Fixed safe history retrieval, match/scan/unavailable/truncation counts and actual tool-message context exposure stages.
- `api/admin_evidence.py`: Allowlist aggregate history stages in retained request-boundary diagnostics.
- `web/frontend/src/admin.jsx`: Show history aggregates in Context / memory / attachments checkpoint section.
- `api/tests/test_personal_knowledge.py`: Real reduced Deep Agents graph with InMemorySaver and real PostgreSQL saver after restart; reproduce raw delta absence, exact composite facts, older source, consent recheck, cross-owner isolation, no saved-memory write, aggregate safe telemetry, no live provider.
- `docs/codebase/HUMAN_CAPABILITY_PARITY.md`: Reconcile reviewed 171-route inventory against current base and document bounded recall repair, remaining searchable-index gap.

Local isolated PostgreSQL 16.2 test passed; in-memory real graph scripted request and prior history tests passed; no production calls or account change.

## 2026-12-26 — Owner-scoped history links and reviewed capability parity inventory

- `api/agent_platform/first_party_chat.py`: Expose owner-authorized native user-message locators, recognize explicitly requested history navigation and admit bounded title fallback without broadening consent.
- `api/agent_platform/harness.py`: Bound title lookup in reduced foreground profile and guide exact link or ambiguity choice; no navigation claims.
- `api/agent_platform/user_context.py`: Project validated Web-only same-origin conversation/message locators from owner-scoped title and consented history retrieval; recheck title query authority before release.
- `api/tests/test_user_context.py`: Test exact owner title locator, surface restriction, malformed identifier and authority revocation.
- `api/tests/test_first_party_chat.py`: Test explicitly requested navigation admission intent.
- `api/tests/test_personal_knowledge.py`: Check consented semantic history candidate contains exact message locator.
- `api/tests/test_agent_platform_contract.py`: Require reviewed parity inventory for every static native Personal, MCP, identity and external-caller route.
- `web/frontend/src/workspace-controller.js`: Open explicitly selected listed owner conversation and focus exactly one matching user message; fail visibly for stale/unlisted or ambiguous locator.
- `web/frontend/src/PersonalTemplate.jsx`: Visible and keyboard-accessible target transcript highlight.
- `web/frontend/tests/native-routing.spec.js`: Synthetic native browser exact and unlisted deep-link regression.
- `docs/codebase/HUMAN_CAPABILITY_PARITY.json`: Pinned source inventory of 171 route methods and conservative reviewed dispositions.
- `docs/codebase/HUMAN_CAPABILITY_PARITY.md`: Evidence-based broad capability family parity audit, future contract and limitations.


## 2026-12-26 — General semantic conversation titles and one clarification

- `api/agent_platform/conversation_titles.py`: Live typed telemetry showed unexpected-name rejection for benign memory and project title requests, inference-unavailable for composite recall, and intentional sanitized-input exclusion for a private synthetic memory seed. Normalize title-case words grounded in any sanitized direct objective, use bounded Unicode-aware lexical grounding, preserve private/unknown-name denial, and allow meaningful semantic titles without a closed topical whitelist. Accept visible single text blocks, classify only safe gateway failure kinds, and use an asynchronous 192-token cap with no retry or tool binding. A short ambiguous first objective retains only its bounded sanitized seed for one clarification, clears it atomically afterward, and never reads memory/tool/assistant outputs for a title.
- `api/agent_platform/first_party_chat.py`: Pass the admitted combined clarification seed to the title job and use a fresh, unbound client on the same reviewed model and original owner/request metering after the primary response commits.
- `api/agent_platform/user_context.py`: Manual owner rename atomically clears the bounded refinement seed when its schema exists, preserving the legacy title fence during upgrades.
- `api/agent_platform/migrations/20261122_first_party_chat.sql`: Add nullable bounded-sanitized refinement context for new schemas; optional title startup migration upgrades existing installs without marking historical titles pending.
- `api/tests/test_conversation_titles.py`: Exact benign recall/project prompt controls, topic-independent title-case semantics, multilingual and sensitive controls, one follow-up refinement, unrelated follow-up exclusion, actual gateway payload, manual rename fence, and disposable legacy PostgreSQL schema upgrade.
- `.github/workflows/dragonzpyder-api.yml`: Include the title tests in API contract and disposable PostgreSQL runs so the existing semantic title suite is an actual merge gate.

## 2026-12-26 — Integrate founder operations, native admin authority and structured request trace

- `api/agent_platform/first_party_chat.py`: Resolve the integration overlap by recording the bounded request-admission metadata before choosing the existing owner-only native-admin, recovery or ordinary chat branch. No authority or role default changed.
- `api/agent_platform/request_trace.py`: Preserve reviewed discovery-entered, candidates-bound, candidates-merged and discovery-returned events introduced in #465. The optional structured trace remains opt-in/manual-schema.
- `api/admin_evidence.py`: Project reviewed fixed tool names on legacy callback evidence using the structured trace producer allowlist; unknown dynamic names remain hidden.
- `api/agent_platform/surfaces/admin.py`: Allow the existing authorized read-only diagnostic selector to narrow an exact request to structured trace evidence.
- `web/frontend/src/admin.jsx`: Add scoped structured request trace inspector (actual attempt IDs, ordinal order, exact parent operation/callback references, expandable safe fields, stage/tool/outcome filters). Unknown source remains explicit; no inferred cross-attempt links. Keep legacy request checkpoint evidence. Include structured identifiers in existing Railway log context without fetching logs.
- `web/frontend/src/admin.css`: Responsive trace timeline and safe readable event fields.
- `api/tests/test_request_trace.py`: Assert all discovery markers survive the combined allowlist with the actual workflow operation identity.
- `api/tests/test_admin_evidence.py`: Verify fixed actual callback name versus private dynamic tool on disposable PostgreSQL.
- `web/frontend/tests/admin-usability.spec.js`: Qualify scoped exact parent references, keyboard reveal, narrow viewport and legacy checkpoints.
- `web/tests/test_admin_protection.py`: Preserve both owner-reference fence and native-authority revocation tests during integration.

Integration combines exact #467, #469 and #470 over #465/#466; keeps all their individual change records. No production migration, role change, feature enablement, Railway access, merge to develop or deployment.

## 2026-12-26 — Conversational workflow builder handoff

- `web/frontend/src/WorkflowReview.jsx`: Project the exact generated workflow-review request into a human-readable, editable card showing objective, timing, dependencies, conditions and acceptance requirements. Preserve the original request verbatim behind explicit advanced disclosure; the agent still reviews an unchanged structured graph before any confirmation. Bind editor to originating identity and selection version. Present human step labels and guided optional branch controls; keep exact condition and deterministic tool graph in advanced disclosures.
- `web/frontend/src/transcript-store.js`: Parse only bounded canonical builder request strings for display and confirmation fencing; unrecognized input is rendered literally and raw original remains intact.
- `web/frontend/src/NativeGoals.jsx`: Capture workflow editor origin at the actual build/revise action; do not rebind to another chat on rendering.
- `web/frontend/src/PersonalTemplate.jsx`: Display the prepared card instead of raw technical textarea, with ordinary chat preserved and historical exact messages re-projected after reload.
- `web/frontend/src/workspace-controller.js`: Block confirming an older proposal while a newly edited workflow request is still staged.
- `web/frontend/src/design-tokens.css`: Provide responsive readable workflow cards and a bounded native edit dialog.
- `api/agent_platform/conversation_titles.py`: Exact workflow builder transport projects only its bounded human objective into existing privacy-aware title policy; raw tool values and phase details never enter extra title inference.
- `api/tests/test_conversation_titles.py`: Verify objective-only title grounding, sensitive objective handling and malformed transport fail-closed behavior.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Reject malformed/unrecognized display projections and assert exact builder/attachment parsing.
- `web/frontend/tests/native-routing.spec.js`: Exercise task-builder cards, explicit advanced exact text, phase conditions/timing, modal edit, persistence, unchanged submitted graph, fresh server review, confirmation scope and historical reload.

## 2026-12-26 — Qualify web workflow discovery before proposal

- `api/tests/test_first_party_request_ledger_postgres.py`: Exercise exact five-node foreground proposal after a real workflow discovery call when the web surface capability is admitted, using the real gateway client with mock responses, registry, native draft and checkpointer. Deployed-source CI reproduced HTTP 503 and the exact retained `internal_error/other` signature, with the actual discovery constructor raising `CapabilityHubError`. Direct-create control passed. Verify discover-before-create now succeeds while the explicit approval guard leaves zero scheduled workflows.

- `api/agent_platform/workflow_chains.py`: Merge independently authorized foreground and durable discovery candidates only when a duplicate has an identical reviewed contract and exact public/input schemas. Use the durable binding for schema discovery; unknown or incompatible overlap and duplicate within either source remain hard failures. Do not change the actual deterministic execution registry or grants.
- `api/agent_platform/workflow_primitive.py`: Use the reviewed merge only for universal discovery, record request/operation-correlated discovery stages, and convert a conflicting binding or unavailable authority into a safe tool failure without invoking any handler.
- `api/agent_platform/run_telemetry.py`: Recognize the fixed capability-hub error class rather than collapsing it to unknown.
- `api/admin_evidence.py`: Allowlist the capability-hub exception category in request-specific retained diagnostics.
- `api/tests/test_workflow_capability_bindings.py`: Real separate Web bindings deduplicate to the durable candidate for discovery only; actual execution still rejects duplicate names. Reject incompatible schema/contract, duplicates within either input and unreviewed overlaps. Verify a universal discovery conflict is a safe tool failure with no scheduler call.
## 2026-12-26 — Founder operations and owner-to-request diagnostics

- `api/admin_evidence.py`: Add rolling 30-day request-owner totals and bounded foreground receipt aggregates; exact per-request operation IDs deduplicate issue observations, unlinked rows are separate, retry chains use the latest recorded attempt outcome and missing receipts stay unknown. Owner identity remains internal and displayed references are keyed opaque aliases of the bounded top 100 owners. No private content. Review fixed workflow names rather than categorizing them as other. Workflow-phase and standalone receipts are excluded; returned retry does not prove task recovery.
- `api/main.py`: Add daily UTC native-registration counts separately from current account/session inventory. Extend existing service-admin read-only evidence with validated owner selectors only.
- `web/main.py`: Preserve native-admin fence and exact owner-reference forwarding; drop arbitrary identifiers and query fields.
- `web/frontend/src/admin.jsx`: Prioritize onboarding, recorded active-owner activity, geography and tagged HTTP sample attribution, owner reliability and owner→request→checkpoint navigation. Clearly distinguish sampled traffic from people. Surface latest failed journal callback, duration, exact error and checkpoint in request diagnosis; don't infer a join between journal attempt and operation IDs. Link to existing Railway anchors, not retrieved logs.
- `web/frontend/src/admin.css`: Responsive, readable operations cards and bounded owner drill-down including narrow-screen select controls.
- `api/tests/test_admin_evidence.py`: Synthetic alias, authorization scope, missing evidence and disposable PostgreSQL exact-operation/retry regression.
- `api/tests/test_usage_audit.py`: Check daily signup series uses only UTC grouped native registration counts.
- `web/tests/test_admin_protection.py`: Native admin and strict forwarding regression.
- `web/frontend/tests/admin-usability.spec.js`: Browser fixtures for owner drill-down, onboarding versus traffic, narrow-screen overflow, journal diagnosis and exact ID separation.

Scope: no new telemetry producer, raw Railway log retrieval, customer identity lookup, workflow-phase owner totals or production deployment. User-specific geography/source attribution is not collected by these stores. Production DB timing, authenticated release acceptance and broader CI qualification remain gates.

## 2026-12-26 — Owner-only administrator telemetry through native chat and voice

- `api/agent_platform/native_admin.py`: Opt in exactly one verified immutable owner subject via `DRAGONZPYDER_NATIVE_ADMIN_OWNER_ID` (unset by default). Reuse live native admin role and current session through a fixed role verifier; no authority from surface, prompt, bridge bearer, app tenant or model-selected tools. Safe receipt and fresh role-scoped archive reread.
- `web/main.py`: Private bearer-protected metadata-only verifier reuses existing administrator allowlist and native identity. Return only the pseudonymous actor, not account data or credentials.
- `api/agent_platform/admin_assistant.py`: Reuse isolated read-only admin graph, archive and owner request metering. Recheck authority during execution and before delivery; no personal history or checkpoint.
- `api/agent_platform/surfaces/admin.py`: Recheck role before every read and after results. Restrict native operations to activity/resources/traffic/deployment metadata; saved investigations omitted from native tool binding.
- `api/agent_platform/first_party_chat.py`: Explicit platform telemetry intent, normal ledger/lock/cancellation fence, no personal model/MCP/Computer/workflow/memory/attachment binding. No admin completion event. Personal history/replay retains a generic receipt; current authorized response presents isolated summary.
- `api/agent_platform/fish_voice_session.py`: Privileged voice intent goes to canonical read instead of speculative discussion; no privileged data in shared voice context; verify role before audio.
- `api/agent_platform/openrouter_voice.py`: Archived admin speech resolves exact actor-scoped investigation after live role rechecks, excludes bridge authority, revalidates before synthesis and playback.
- `api/tests/test_native_admin.py`: Intent, opt-in, wrong-owner/bridge denial, live revoke before and after reads, normal chat+voice response, exact archive speech retrieval, revoke/bridge denial before TTS, and safe persisted replay.
- `web/tests/test_admin_protection.py`: Actual private role endpoint checks bearer, native session and allowlist; actor-only output.

Rollout: independently verify the exact authenticated owner's immutable subject and review setting the API-only `DRAGONZPYDER_NATIVE_ADMIN_OWNER_ID`. No production role or environment change. No moderator grants or tenant global delegation. Existing canonical identity resolves an authenticated subject, not a moderator role; the existing Web allowlist is an owner/operator gate, not a granular RBAC grant table. Future product owner telemetry should bind an immutable product/tenant/subject principal and namespaced capability IDs (platform administration and tenant-local administration are distinct), explicit owner-issued scoped read grants, expiry/revocation, audited approvals and invocation receipts. Filter the source query server-side by tenant and permitted capability, revalidate on every API/MCP call and workflow occurrence; no wildcard inheritance or raw customer data. External MCP/API clients never inherit global administrator authority. Existing role-gated Admin archive retains full reports; personal history/replay intentionally shows only a generic receipt.


## 2026-12-26 — Structured privacy-minimal request trace preview

- `api/agent_platform/request_trace.py`: Bounded immutable semantic observations, actual OpenTelemetry context, opaque causal references, fixed categories and redacted numeric metadata/schema shape fingerprint.
- `api/agent_platform/migrations/20261226_request_trace.sql`: Explicit manual opt-in append-only owner-bound event ledger and retention index.
- `api/agent_platform/execution_journal.py`: Batch idempotent event writes alongside the existing journal; optional privilege readiness, seven-day bounded cleanup, no new execution authority.
- `api/agent_platform/run_telemetry.py`: Exact reviewed callback identity separate from family, returned-call correlation, native capability/context/selection/retry/boundary semantic observations.
- `api/agent_platform/harness.py`: Preserve actual operation references through dispatch and retry settlement, safe fixed diagnostics only; no additional tool or retry behavior.
- `api/agent_platform/gateway_client.py`: Redacted actual wire shape/size and preflight success/rejection, no raw prompt or provider tool schema in telemetry.
- `api/agent_platform/workflow_primitive.py`: Existing fixed workflow route markers also enter the bounded structured trace; discovery implementation unchanged.
- `api/agent_platform/first_party_chat.py`: Trace admitted scope, transformed representation, objective and request persistence independently; reuse existing maintenance for optional trace-only retention.
- `api/admin_evidence.py`: Operator-authorized unique request projection validates and bounds every event and scalar metadata field; no raw stored JSON.
- `api/tests/test_first_party_request_ledger.py`: Exact admitted ledger scope with final outcome and idempotent replay readback, no private representation in trace.
- `api/tests/test_request_trace.py`: Scripted real graph discovery and workflow-handler failure correlation, no implicit retry, redaction/cap/lost acknowledgment, typed model repair attempt/settlement, and optional real PostgreSQL migration/isolation/retention.
- `.github/workflows/dragonzpyder-api.yml`: Include trace fixtures in API unit and disposable PostgreSQL integration gates.

No live migration, flag, exporter or provider call. Preview coverage and limitations documented in docs/first-party-structured-trace.md.

## 2026-12-26 — Qualify exact foreground DAG proposal with PostgreSQL

- `api/tests/test_first_party_request_ledger_postgres.py`: Add an isolated no-provider regression for the five-node dependency proposal through the actual foreground request ledger, native authority SQL, DAG schema probe, reviewed exact draft persistence, actual PostgreSQL checkpointer, production-style gateway client with synthetic HTTP responses and public streaming callbacks. Verify approval-required result, exact draft integrity/readback, no native workflow registration or budget dispatch, and same-request replay without inference. The exact production-style synthetic path reaches approval with one model request (the unresolved approval guard ends the graph), so the historical production failure is not reproduced. Add an explicitly injected observer failure to exercise the safe trace and retained failure-kind projection before actual handler dispatch, and verify real execution-journal writes. No scheduling or retry authority changes, no production flag change.

- `api/agent_platform/workflow_primitive.py`: Emit fixed request/operation-correlated workflow stage markers at route, schema, observer and handler boundaries; safe exception category only when raised. Preserve existing validation, effect uncertainty and no-replay handling.
- `api/agent_platform/native_workflows.py`: Correlate actual authority verification, DAG readiness, plan validation and proposal callback return; do not assert scheduling.
- `api/agent_platform/first_party_chat.py`: Correlate durable exact draft write separately from handler return and retain the original allowlisted exception category when sanitizing a graph error.
- `api/agent_platform/run_telemetry.py`: Fixed safe exception-kind mapping, distinct from existing user-facing failure codes; never return arbitrary class names or text.
- `api/admin_evidence.py`: Project only reviewed failure-kind values on the existing unique-request, retained-failure fence.
- `web/frontend/src/admin.jsx`: Show the optional safe exception category in request-level diagnostic notes.

## 2026-12-26 — Preserve original failure diagnostics across incomplete checkpoint recovery

- `api/agent_platform/first_party_chat.py`: Fix diagnostic-write race when a status poll commits the exact incomplete checkpoint-recovery response before the original best-effort failure receipt is saved. The original owner/request and null-only failure evidence fence remains; normal completed results stay untouched, and no ledger status/response is changed. Preserve the typed graph exception classification before sanitizing the public HTTP response; log only request UUID and reviewed safe code, never raw exception arguments/messages/stack, prompts or credentials.
- `api/admin_evidence.py`: Project original retained failure evidence for completed-ledger, incomplete interrupted-recovery records as a distinct recovered failure source. Include allowlisted original failure codes and preserve task/response disposition independently. Deduplicate identical final/failure telemetry snapshots; ambiguous request identities remain fenced and no raw failure content is returned. Recent callback failure evidence includes the same recovered-incomplete case.
- `web/frontend/src/admin.jsx`: Label recovered-original failure diagnostics and fixed code without implying objective success or a confirmed external effect.
- `api/tests/test_admin_evidence.py`: Real PostgreSQL fixture asserts retained original evidence, recovered disposition separation, identical-telemetry dedup, normal success exclusion, ambiguous owner rejection and no private payload.
- `api/tests/test_first_party_request_ledger_postgres.py`: Real PostgreSQL fixture simulates checkpoint recovery winning before evidence write, original graph classification, no private text, duplicate receipt and wrong-owner protection, and normal completed exclusion. Apply both the request ledger and native workflow migrations in this disposable fixture because diagnostic coverage unions foreground, workflow phase and terminal workflow receipts.
- `api/tests/test_harness_tool_acceptance.py`: Reproduce valid finite five-node DAG proposal through actual reduced LangGraph/Deep Agents universal workflow tool, injected runtime and native handler with an inert server-authored exact review record, scoped readiness/identity fixtures and no provider, budget or scheduler effect.

Qualification: the deployed-source valid five-node synthetic model-call path returned a 4,349-byte exact draft, actual workflow ToolMessage and approval-required continuation; original production failure's model arguments and cause were unavailable, so this is a diagnostic repair, not an asserted execution repair. The reconstructed readback SQL passed its disposable PostgreSQL fixture before the executor reset. Additional late-race and regression assertions await exact revision CI after the local executor became read-only. No production rerun, flag change, merge or deployment.

## 2026-12-26 — Separate ordinary reviewed reads from external mutation approvals

- `api/agent_platform/mcp_managed_catalog.py`: Ordinary Google Workspace reviewed reads use the existing exact-grant direct read broker rather than automatically entering mutation approvals. Only a typed provider form requirement (or internal bound Workspace verification/PDF-preview receipt) uses the existing encrypted read-form continuation. Preserve explicit user approval for the provider question; no automatic answers. Transport protocol failure permits at most one bounded reviewed read retry, never a mutation or form-answer replay. Read failures are returned as typed failed reads, not unknown external actions.
- `api/agent_platform/mcp_actions.py`: A read-form failure records a rejected read with typed reason, not mutation uncertainty. Never replay claimed form answers. Project historical uncertain read rows as failed reads without rewriting ledger history, and expose a server-verified read marker in approval/conversation status and read-context labels. Genuine mutation uncertainty remains unchanged.
- `api/agent_platform/mcp_broker.py`: Return reviewed-read failure identity and diagnostic metadata on the read route only; preserve exact grant/schema and separate action handling.
- `api/agent_platform/workspace_results.py`: Include typed transport protocol failures in the reviewed-read transient category only. IDs-only Gmail searches do not generate content cards.
- `api/agent_platform/foreground_recovery.py`: Distinguish observed failed direct reads using recorded account scope, current owner consent and exact reviewed manifest. Integrity-checked failed read forms do not trigger mutation reconciliation. Failed forms remain non-replayable; real external writes retain their exact outcome fence.
- `web/frontend/src/McpActionReview.jsx`: Show provider-marked read failures as failed reads instead of uncertain mutations; retain warning and approval rules for genuine writes and non-replayable form responses.
- `api/tests/test_mcp_connections.py`: Exact synthetic Gmail search through the real reviewed broker and single MCP primitive: IDS-only, success without approval row, two bounded protocol errors with no mutation blocker, real approval-required fallback, scope/consent-gated recovery. No live data.
- `api/tests/test_mcp_actions.py`: Verify failed read form projection and historical read record distinction while preserving unknown mutation status and no replay.

Qualification: the expanded offline MCP contract, primitive and dynamic onboarding suite passes (245 tests, seven existing skips). The signed-in production request at 1078e781 surfaced a provider transport_protocol error after the previously unconditional read-form route; its exact upstream transport cause is not established. Source now separates read failures from mutation uncertainty, not a claim that the provider connection is fixed. No production account, data, permission, configuration or deployment changes.

## 2026-12-26 — Semantic title qualification and categorical diagnostics

- `api/agent_platform/conversation_titles.py`: Accept reviewed shared concept families in addition to literal lexical anchors. Earth's seasons, warm summers and cold winters map to the same subject, even when the user's question omits the word seasons. Preserve a specific local fallback for natural science and media/image/spreadsheet tasks, safe sentence case and limited public celestial possessives; normalize one balanced display wrapper without admitting arbitrary markdown or private names. Keep the approved 96-token, 12-second, post-response metered call and owner/request/fallback compare-and-set unchanged. Correlate fixed admission, inference, validation and CAS update outcomes to the original request ID without logging prompt, model output or title.
- `api/tests/test_conversation_titles.py`: Reproduce the exact synthetic live seasons question and plausible accurate paraphrases, verify unsafe private names/credentials and unrelated subjects remain rejected, qualify meaningful image and mixed-media fallback and verify private-safe outcome diagnostics plus manual rename fence.

Live evidence at deployed 1078e781: the first question completed and a second correlated model call returned successfully, but the title stayed General question. The previous literal-token gate rejects legitimate conceptual summaries of that exact question. Exact returned title/update reason was not available in retained diagnostics. This patch fixes the demonstrated rejection class and adds the missing causal evidence; live requalification remains required.

## 2026-12-26 — Fresh conversation integrity during hydration

- `web/frontend/src/workspace-controller.js`: Make explicit New chat and draft/attachment activity authoritative over passive history and recovery restoration. Fence stale transcript reads by session and selection, preserve immutable attachment request scope, and invalidate selection-owned state on identity changes.
- `web/frontend/src/runtime.jsx`: Expose workspace subscription for the controller to recognize composer intent synchronously.
- `web/frontend/src/WorkspaceControls.jsx`: Use human-readable provider names when the account label is a raw provider identifier; reject stale asynchronous screen capture completion after selection or session changes.
- `web/frontend/src/PersonalTemplate.jsx`: Fence asynchronous camera capture to the originating selection and session.
- `web/frontend/tests/native-routing.spec.js`: Delay identity, history, request recovery and actual file upload, asserting new-chat requests omit the old conversation ID and carry exactly the selected attachment.

## 2026-12-26 — Selected native text and visual input without Computer allocation

- `api/agent_platform/computer.py`: Bound unsigned namespace health startup probes at 75 seconds (no signed retry); retain pinned runtime identity and short individual GET deadlines.
- `api/agent_platform/computer_run.py`: Limit pre-dispatch readiness to remaining existing grant minus 15 seconds, fresh authorization after startup, cancellation and no replay, fixed phase progression and distinction of readiness timeout.
- `api/tests/test_computer_readiness.py`: Simulated 37-second cold readiness, hard 75-second cap, short-grant headroom, cancellation and unchanged allocation fencing.
- `api/agent_platform/artifacts.py`: Reviewed selected text MIME/extension allowlist, exact owner/file/hash/size readback, strict UTF-8/control rejection, independent valid text sources preserved when another selected source is malformed, complete 8 KiB direct context and bounded independent 256 KiB/4-call text reader. No arbitrary document parser, ambient file lookup or execution.
- `api/agent_platform/first_party_chat.py`: Scope text materialization to authenticated ledger-backed reduced text turns; recheck owner before and after read, bind selected-only fallback, retain direct input request-local and do not mint new recovery permissions.
- `api/agent_platform/gateway_client.py`: Attach complete selected text ephemerally at active supervisor inference wire boundary; validate combined image/text envelope and preserve viable modality with explicit fallback when over budget. No raw attachment bytes in graph message, telemetry or logs.
- `api/agent_platform/harness.py`: Admit only the scoped selected text reader independently of Computer liveness and prefer native input for ordinary reading; do not expose unrelated file or authoring tools.
- `api/agent_platform/run_telemetry.py`: Fixed attachment-context exposure outcome/count, no source bytes or identifiers.
- `api/admin_evidence.py`: Project the safe attachment-context exposure stage into existing correlated boundary evidence.
- `web/frontend/src/admin.jsx`: Include attachment-context exposure in the request context checkpoint inspector.
- `api/tests/test_first_party_chat.py`: Offline mixed PNG/CSV and text-only wire context, ephemeral reset, MIME/ID/byte/hash/authority/UTF-8/control/offset/call bounds, independent multimodal budget fallback.
- `api/tests/test_harness_tool_acceptance.py`: Actual reduced graph dispatch of scoped CSV reader while Computer is unavailable, no VM execution.

Production evidence at base 1078e781: a selected 28-byte CSV plus PNG triggered unnecessary Computer import and hit the 30-second readiness deadline before the sleeping runner qualified. Exact API failure 01:43:12.675 UTC; runner listened at 01:43:19.144 UTC. No production Computer budget, policy, sleep or resource changes. No PDF/table quality gate change. Native input injection is ephemeral; explicit text reader tool results retain the existing conversation tool-result semantics.

## 2026-12-26 — Native DAG rollout gates, coherent receipt readback and execution intervals

- `api/agent_platform/native_dag.py`: Scope startup preparation to the explicit API DAG flag and existing authorized conversation DB. Check reviewed native ledger prerequisites and catalog shape, DML rights, budget/worker/Hatchet configuration; only missing reviewed schema triggers bounded advisory-locked additive migrations. A failed probe or preparation leaves DAG unavailable without legacy disruption. Expose fixed readiness reasons and bounded attempt records. Persist measured server chain execution interval only while the attempt has a live lease and authorized settlement; expired/cancelled/historical no-evidence attempts retain unknown times. Derive one-way diagnostic attempt reference, never expose the internal lease token in owner status or new trace attributes.
- `api/agent_platform/native_workflows.py`: Perform owner-authorized DAG preflight before goal/budget/wake creation or new chat proposal; expose sole readiness boolean and fixed reason in list/detail. Read parent, node, receipt and bounded attempt data in one repeatable-read transaction, preserving consistent status during concurrent settlement. Existing serial plan hashes and default remain unchanged.
- `api/main.py`: Invoke the bounded optional DAG schema preparer after existing native storage preparation; flag-off performs no DB I/O, known permission or storage failure remains non-fatal to startup.
- `api/agent_platform/migrations/20261226_native_dag_execution_intervals.sql`: Add two nullable server-measured chain interval columns to reviewed node attempt ledger; no data rewrite, role/grant, new database, or destructive rollback.
- `api/tests/test_native_dag_postgres.py`: Isolated local/disposable PostgreSQL schema; fresh opt-in, upgrade, idempotency, disabled flags, permission denial, missing ledger preflight, coherent status while another connection commits, bounded hashed attempt references and actual intervals; real fork-join barrier, independent failure, retry expiry/replay, cancellation, global/owner caps, typed numeric smoke and wait semantics. Existing fixture mocks Hatchet dispatch and user authority, not PostgreSQL or the pure tool execution.
- `web/frontend/src/NativeGoals.jsx`: Explain fixed disabled-preview reasons; distinguish lease timestamps from actual attempt execution intervals, diagnostic references and measured microsecond overlap across nodes. Unknown execution remains unknown. Overlap is concurrent async chain execution, not multicore CPU parallelism.
- `web/frontend/tests/native-routing.spec.js`: Synthetic exact owner response verifies attempt references, microsecond intervals, no overlap before evidence and overlap after receipt refresh, preserving keyboard/mobile, current selection and old serial behavior.

Qualification: local disposable real PostgreSQL/API fixtures, frontend production build/static contracts and Chromium focused integration tests. No production flags, migrations, account data, paid inference or live Hatchet changes. See `docs/native-dag-preview.md` for explicit rollout/rollback and non-metered numerical fork/join acceptance plan.

## 2026-12-26 — Reviewed connected-app Settings visual reference

- `.github/workflows/web.yml`: Pin run 51876638666 at 653d644a after all 158 functional browser tests passed and all sixteen screenshots were reviewed. Apps/Settings and composer changes reflect automatic context, connection management and clearer scope controls; preserve all original pixel thresholds and comparison count.

## 2026-12-25 — First-objective conversation summaries

- `api/agent_platform/conversation_titles.py`: Commit a bounded, topic-oriented local fallback instead of prompt prefixes. Use an optional one-call, 96-token, 12-second, globally bounded asynchronous summary on the existing metered route with only sanitized first-objective input and strict title validation. Private/credential-shaped requests, greetings, schema or route unavailability do not launch an inference. Owner/session rechecks and request-bound compare-and-set protect manual renames and existing conversations.
- `api/agent_platform/first_party_chat.py`: Canonical creation, interrupted recovery and first meaningful foreground turn share title policy. Schedule optional agent summary only after the original ledger response is committed; never wait for it, discover new tools, or replay title generation on later turns.
- `api/agent_platform/user_context.py`: Manual owner rename atomically revokes a pending asynchronous title candidate, including matching placeholder or fallback titles.
- `api/agent_platform/migrations/20261122_first_party_chat.sql`: New installs initialize explicit pending and summary-request state; existing conversation rows default to immutable.
- `api/main.py`: Optional bounded additive title schema readiness; schema failure preserves deterministic safe titles and does not block chat.
- `web/frontend/src/workspace-controller.js`: No raw input in ephemeral navigation titles; read bounded owner-scoped live titles after an async summary without changing transcript, selected conversation or archived history.
- `api/tests/test_first_party_chat.py`: Verify canonical persisted title through the actual authenticated foreground entrypoint before graph inference.
- `api/tests/test_conversation_titles.py`: Synthetic Gmail and workflow summaries, private input exclusion, greeting deferral, bounded local work, followup immutability, async result fence and manual rename race.

No production migration, provider call or deployment was performed. The local topic fallback cannot express every question with model-level nuance; asynchronous summary is best-effort and intentionally skipped for sensitive or unsupported inputs. Manual user titles and existing historical names are never rewritten.

## 2026-12-25 — Connected app management in Settings and automatic chat scope

- `web/frontend/src/AccountTemplate.jsx`: Add a canonical owner-confirmed Connected apps Settings route and retain the normal Account section as a link to it; reuse the existing native manager and consent queue.
- `web/frontend/src/NativeMcpCenter.jsx`: Present scoped connection state, automatic read/change controls, read-only readiness, searchable authorization setup and revoked/expired history without chat selection on Settings. Preserve existing compatibility route and consent receipts.
- `web/frontend/src/runtime.jsx`: Share bounded owner-scoped catalog normalization and store optional restrictive text-chat account choices by owner and conversation in tab storage; never restore the old account-wide selection as a new chat's default.
- `web/frontend/src/workspace-controller.js`: Capture the explicit app mode/aliases along with the immutable request context; submit selected-only IDs including an empty list, otherwise omit overrides. Preserve restrictions on conversation binding/reopen, reset on New chat, and leave approved continuations to their existing server-bound authority.
- `web/frontend/src/PersonalTemplate.jsx`: Route chat app interaction to the distinct app-scope control, support the existing approval destination link and avoid advanced rail flash before routing resolves.
- `web/frontend/src/WorkspaceControls.jsx`: Show automatic app access by default and offer an optional only-chosen/none scope, not a permission grant; canonical Settings link and a read-only catalog lookup, keyboard dismissal and safe stale-state reporting.
- `web/frontend/src/workspace-center.css`: Make the Settings manager scroll in document flow, with responsive permission/history cards and a bounded keyboard-accessible chat scope popover.
- `web/frontend/tests/native-routing.spec.js`: Exercise canonical Settings, automatic request omission, selected-only exact and empty payloads, conversation and owner isolation, mobile geometry, provider permission checks and consent queue continuity from the compatibility route.

The server contract for mcp_connection_mode is qualified in the companion MCP change. No existing grant, backend authorization, voice policy, deployment or visual baseline is modified by this UI candidate.

## 2026-12-26 — Relevant foreground connected-app routing without per-chat selection

- `api/agent_platform/first_party_chat.py`: Introduce optional `mcp_connection_mode=automatic|selected_only`; default/empty automatic selection admits only active unique owner-consented foreground accounts. Explicit nonempty selection and selected-only mode restrict the account ceiling, including selected-only empty. Preserve previous automatic request fingerprints, keep live grant checks and existing voice/workflow authority separate.
- `api/agent_platform/foreground_recovery.py`: Record the same restrictive automatic admission ceiling and restore exact original mode during owner-bound recovery. Old snapshots retain the existing automatic default; recovery never widens scope.
- `api/agent_platform/mcp_connections.py`: Recheck current reviewed scope intersection on automatic grants after token refresh; reject missing/reduced scopes rather than treating connection status as proof of access.
- `api/agent_platform/mcp_broker.py`: Add a trusted non-secret service identifier to the run-scoped catalog; exact opaque aliases still bind dispatch.
- `api/agent_platform/mcp_managed_catalog.py`: Restrict explicit selections, revalidate automatic inventory and consent, present relevant reviewed read service/name pairs, and resolve only advertised/reviewed actions through the generic read redirect. Add one deadline-bounded transient metadata retry with fresh owner grant and sanitized error evidence; no mutation replay. Reject malformed args and changed schema before preparing interactive reads, retain exact digest through the isolated provider-read action path. Existing owner-keyed schema cache remains live-grant fenced.
- `api/agent_platform/mcp_primitive.py`: Preserve a single model-visible MCP primitive with a precise local relevant-read route hint. Resolve one clearly leading reviewed schema during search (not eager remote discovery on greetings), use digest on invoke, and return exact schema with structured invalid-argument failure without dispatching a provider operation.
- `api/agent_platform/tool_relevance.py`: Bounded provider-neutral lexical concepts and read-intent verbs rank already-authorized manifest reads, separating service labels from requested object; no authorization or provider inference.
- `api/tests/test_mcp_connections.py`: Exercise fresh automatic two-service foreground admission, no provider I/O before explicit read, exact service/schema, transport-connect retry, cached authorization, malformed args, single read, revoked consent, cross-owner, empty scope and restrictive selection cases.
- `api/tests/test_dynamic_mcp_onboarding.py`: Supply realistic owner-projected granted scopes in synthetic inventory fixtures; retain explicit dynamic action discovery and approval tests.
- `api/tests/test_google_workspace_mcp.py`: Rank all nine reviewed Google service manifests for natural email, calendar and Drive reads; no schema hint on greeting or mutation.
- `api/tests/test_first_party_chat.py`: Restore exact original selected-only connection mode across connection resume; preserve legacy automatic fingerprint while a restrictive mode has distinct identity.

Qualification: 241 offline MCP, primitive and dynamic onboarding tests passed, seven existing skips. Local ChatInput/connection-resume/fingerprint check uses the actual function in a clean Python environment. This is synthetic relevance and security qualification, not live provider latency or success evidence; no production provider, config, account or grant changes.

## 2026-12-26 — Keep Google cancellation regression executable in offline CI

- `api/tests/test_mcp_connections.py`: Run the same pending OAuth cancellation, owner/session/provider/native fencing and replay denial assertions inside `asyncio.run`, avoiding a dependency on pytest-asyncio that the MCP offline-contract workflow does not install. No production behavior or test assertions changed.
- `.github/workflows/web.yml`: Update the fixed visual reference to reviewed run 51870085779 at 6663c686 after all 158 functional browser tests and manual inspection of all sixteen before/after screenshots. Preserve the original comparison count and pixel thresholds; verify mobile core navigation and loaded composer catalog.

## 2026-12-25 — Resumable multi-service Google consent progression

- `web/frontend/src/NativeMcpCenter.jsx`: Preserve the reviewed per-service scope sets and progress in an owner-keyed, credential-free browser queue, reconcile verified owner connection receipts independently of cross-origin popup handles, explicitly open one consent per step, and retain completed/pending/stopped entries across reload/callback tabs. Display progress, next service, check, cancel, retry and skip. Retry only after a confirmed pending attempt cancellation or a definite pre-issuance refusal. Existing active connections never get disconnected by a batch.
- `web/frontend/src/workspace-center.css`: Present an accessible compact service-progress list with distinct completion and pending state.
- `api/agent_platform/mcp_connections.py`: Add atomic cancellation for one existing pending Google web OAuth attempt, bound to current owner, session, provider and hashed state. Native attempts cannot be cancelled via this path; already-claimed state yields unconfirmed cancellation, not permission to retry.
- `api/agent_platform/mcp_connection_http.py`: Return a one-way cancellation-only reference for Google browser start and add a CSRF-protected, authenticated cancellation endpoint. No new credential or raw state enters browser storage.
- `api/tests/test_mcp_connections.py`: Verify cross-owner, cross-session, cross-provider, native exclusion, single-use cancellation and callback replay denial with a synthetic pending row.
- `web/frontend/tests/native-routing.spec.js`: Exercise three reviewed services, closed/detached popup, verified completion before next explicit step, preserved exact scoped write selection across reload, denial/cancellation/retry, and no speculative second OAuth start.

Qualification is synthetic; live Google consent and the exact cause of the reported one-service production result remain unverified. The old popup reuse and popup.closed-dependent polling are concrete failure paths, not proof of the live cause. No live grant, provider or deployment changes.

## 2026-12-25 — Clear, least-privilege Google Workspace consent on Web

- `web/frontend/src/NativeMcpCenter.jsx`: Replace the cramped per-service OAuth setup with selectable service cards, plain-language permission intent, exact allowlisted read/write scope descriptions, explicit write-scope selection, a separate consent review and equality checking of the actual Google authorization URL. Switching back to read-only or deselecting a service removes draft write permissions. Inline new Google connections use the same selection before any OAuth start; current grants remain intact, and existing readiness/reconnect controls retain explicit user consent. The connection endpoint still validates provider scope subsets and rejects expanded grants. Connected account display distinguishes granted scopes from local foreground permissions.
- `web/frontend/src/workspace-center.css`: Scope compact service cards, readable logos, accessible controls and responsive consent review to Google setup; no shared global layout changes.
- `web/frontend/tests/native-routing.spec.js`: Synthetic DOM and exact API payload tests for nine service cards, narrow read-only, explicit selected writes, keyboard, 320/390/1365px, light/dark, no authorization until confirmed, no expanded redirect, preserved readiness and scoped reconnect.

Verification: local production frontend build and synthetic browser fixtures are the qualification boundary. No Google OAuth transaction, live-data access, provider grant mutation, Android changes, production configuration or deployment is part of this change. The Android legacy connect view still requires parity work.

## 2026-12-25 — Versioned dependency-ready native DAG preview

- `api/agent_platform/native_dag.py`: Concurrent reviewed pure chain waves; atomic capacity, per-node attempt leases, typed parent predicates/joins, branch-aware failure and cancellation. No external effects admitted.
- `api/agent_platform/migrations/20261225_native_dag.sql`: Additive per-node and per-attempt lifecycle tables, without modifying existing serial graph plans.
- `api/agent_platform/native_workflows.py`: Opt-in DAG plan and status schema, immutable historical serialization, existing budget/Hatchet/maintenance dispatch and owner cancellation.
- `api/agent_platform/workflow_conversation.py`: Owner-scoped failure projection identifies graph failure without treating the successful-node count as a serial phase position.
- `api/agent_platform/first_party_chat.py`: Include DAG mode in exact workflow proposal review; keep explicit confirmation.
- `api/tests/test_native_dag_postgres.py`: Test real disposable PostgreSQL and authenticated wake entrypoint with scripted authority/scheduler, overlapping real pure-tool execution, joins and failure/recovery/cancellation receipts.
- `.github/workflows/dragonzpyder-api.yml`: Include the DAG acceptance fixture in the real PostgreSQL integration gate.

Opt-in finite preview only. User-authorized native inference, connected MCP, artifact and Computer executors, alternative join policies, external callers and recurring/event DAGs remain follow-on qualification; no production migration or live Hatchet change.

## 2026-12-25 — Receipt-backed workflow execution graph and deterministic DAG preview editor

- `web/frontend/src/NativeGoals.jsx`: Route authenticated, owner-scoped workflow detail responses into the selected-node analysis view. Read only the server's DAG node states, attempt count, start/finish/due timestamps and safe error code; unknown evidence stays unknown. Show recorded outputs, successful/failed tool receipt summaries, artifact downloads, planned inputs and missing approval evidence distinctly. Serial runs retain explicit cursor/receipt labels, not invented parallel activity. Poll the selected run every five seconds while visible without clearing the current selection; guard response identity and abort stale requests. Use the server workflow-list DAG readiness boolean to expose the optional editor mode.
- `web/frontend/src/WorkflowReview.jsx`: Build a topological, layered dependency graph of up to twenty declared nodes with per-node receipt states, dependency edges colored by destination status, keyboard-focusable cards and internal scroll. Keep serial order explicit. Stage fresh review drafts only; validate dependencies, pure deterministic tool chains, parent condition shape, wait units, and incompatible fields for the finite DAG preview. Existing digest-bound proposals are never modified or scheduled by local edits.
- `web/frontend/src/design-tokens.css`: Add bounded responsive graph canvas, status text/edge coloration and focus controls, accessible node list, settled progress and readable selected detail layout.
- `web/frontend/src/transcript-store.js`: Reject unsupported execution modes and malformed finite DAG review topology, incompatible serial waits, missing parent conditions and unsupported scopes before presenting a confirmation. Server digest, plan contract and permission checks remain authoritative.
- `web/frontend/scripts/test-workflow-fixtures.mjs`: Add explicit trusted DAG proposal validation cases (valid, cyclic ordering, incomplete dependency, wrong condition type, incompatible wait, artifact and Computer scope).
- `web/frontend/tests/native-routing.spec.js`: Use authenticated synthetic owner responses to exercise legacy serial labels, actual layered fork/join edges, persisted running/completed/failed/blocked/skipped states, selected node timestamps/tool receipts and automatic refresh without selection loss, keyboard activation, narrow scrolling and validated fresh local editor proposal staging. Fixture is frontend-only, not evidence of real scheduler execution.

Qualification: local Vite production build, Web unit/static contracts and local Chromium fixture tests; actual backend PostgreSQL node leases/attempts, preview flag, scheduling/settlement and authorized end-to-end execution require the paired backend DAG release and independent live acceptance. No deployment or permission change; general model, Computer, MCP and recurring parallel execution are not advertised by this preview.

## 2026-12-25 — Keep long chat titles and core navigation reachable

- `web/frontend/src/PersonalTemplate.jsx`: Constrain the conversation header and give full-title tooltip plus existing rename access; preserve actual controls in a compact, keyboard-dismissable chat-action disclosure on narrow screens. Search, appearance, approvals and layout commands use the same existing handlers.
- `web/frontend/src/LuminousShell.jsx`: Keep six primary navigation destinations in a fixed mobile rail; expose advanced destinations in a separate bounded drawer with Escape, outside-click and navigation dismissal. Localize the chat-action disclosure and preserve desktop navigation behavior.
- `web/frontend/src/design-tokens.css`: Bound title, status and controls to the available workspace; wrap the header where necessary, preserve touch targets and prevent welcome content from being cut off when actual vertical space is short. Mobile advanced tools have their own scrolling region, not a scrolling primary rail.
- `web/frontend/tests/native-routing.spec.js`: Require the mocked app catalog and resolved Gmail logo before FE15 screenshot capture; assert long-title header bounds, overlap, accessible full title, rename, mobile drawer and fixed-rail geometry across widths, themes and localized large text.
- `web/frontend/tests/ui.spec.js`: Open the advanced navigation disclosure explicitly before exercising Computer on narrow displays. Existing chat, theme and sidebar assertions remain in place.

No authentication, capability grant, provider, deployment or visual reference change. Full CI visual comparison retains its existing threshold; screenshot changes require separate review.

## 2026-12-25 — Direct selected-image inference on the active metered model

- `api/agent_platform/first_party_chat.py`: Resolve only owner-selected PNG/JPEG/WebP bytes after trusted route modality discovery, owner revalidation, MIME and byte-budget checks. Bind transient input on ordinary foreground text, not recovery, worker or voice turns; avoid a duplicate specialist when direct input is available. Recognize hyphenated shared-application wording without widening mutation authority.
- `api/agent_platform/model_capabilities.py`: Check the active exact model's trusted catalog input modalities and tool support only when selected images need inspection, with fail-closed unavailable handling.
- `api/agent_platform/gateway_client.py`: Attach typed inline images only to the matching current user turn on the supervisor's metered route, outside graph state and summarization. Apply canonical wire budget and explicit fallback notice.
- `api/agent_platform/gateway_context.py`: Mirror the narrowly authorized native image gateway protocol in local preflight.
- `api/agent_platform/gateway_protocol.py`: Validate latest-user-only image blocks, inline MIME signatures, count and aggregate bytes and decoded image dimensions; reject remote URLs, historical or tool/assistant image content and unauthorized scopes.
- `api/main.py`: Enable typed input solely on authenticated correlated foreground agent supervisor gateway calls, never parent/workflow/voice routes.
- `api/usage_ledger.py`: Preserve metered usage/digest/structural evidence without retaining native image request/response payloads in optional encrypted audit captures.
- `api/agent_platform/harness.py`: Recognize native scope denial in the existing bounded admission guidance.
- `api/tests/test_first_party_chat.py`: Exercise authenticated foreground gateway-message shape, transient bytes, no greeting lookup and owner/MIME/budget/unsupported-route exclusions, plus hyphenated shared-app selection.
- `api/tests/test_agent_gateway_protocol.py`: Assert inline image shape, explicit scope, MIME and byte rejection and current-turn-only input.
- `api/tests/test_model_capabilities.py`: Check exact active model and advertised vision modality.
- `api/tests/test_usage_audit.py`: Assert no native visual input or derived result is retained in encrypted payload audit.
- `api/tests/test_fastapi_gateway.py`: Exercise the authenticated FastAPI gateway and synthetic provider response, rejecting uncorrelated, specialist, workflow, parent and voice requests.

The active route must advertise image input; unavailable routes do not trigger an unapproved route switch. Existing authorized specialist/Computer alternatives are distinguishable; large/unavailable images are not represented as inspected. Signed-in provider execution and routing metadata freshness remain deployment qualification gates.

## 2026-12-26 — Admin investigation desk and visual request diagnostics

- `api/admin_evidence.py`: Separate approval observations from mutually exclusive operation dispositions; an approval may coexist with an unconfirmed receipt without counting a failure. Count distinct exact harness dispatch markers by receipt scope, not nested callbacks or unlinked operations. Keep returned/failed/denied/approval/unknown/cancelled outcomes, MCP/Computer/native domain observations, missing IDs and missing dispatch markers separate. Recorded harness attempts are not verified provider effects or unique retries.
- `api/agent_platform/surfaces/admin.py`: Expose the new bounded tool activity summary through the existing read-only, authorized request evidence inspector. No new privilege or customer payload.
- `api/tests/test_admin_evidence.py`: Synthetic nested callback, dispatch-marker, denial, approval with unknown, domain and unlinked-observation regression.
- `web/frontend/src/admin.jsx`: Redesign home around a periodically refreshed, state-filtered request triage queue and operator actions; show source freshness and returned-page scope. Request diagnosis groups exact stage/reason evidence, offers specific next checks, separates model costs/tokens and harness dispatch counts, and presents a keyboard-operable visual checkpoint map with grouped observations, expandable journal/tool/model detail and existing Railway correlation anchors. Layout is conceptual; no causal DAG, real-time stream, successful external effect or fetched Railway logs inferred. Advanced navigation, authorized evidence and export retained.
- `web/frontend/src/admin.css`: Responsive triage desk, severity text/pills, checkpoint nodes, coverage strip, detail flow, compact mobile navigation and keyboard focus styles; no page-wide horizontal overflow intended.
- `web/frontend/tests/admin-usability.spec.js`: Exercise matching request triage, diagnosis and dispatch counts, deliberate disclosure of raw diagnostics, and keyboard checkpoint selection on desktop and 320/390px viewports.

No production deployment or real provider calls in this candidate. Existing API scope remains read-only; durable DAG graph rendering and live acceptance are separate gates.

## 2026-12-25 — Full integration qualification follow-up

- `api/tests/test_progress_guard.py`: Assert approval waits separately from failed or unknown tool outcomes, preserve actual graph stop after exactly one tool and one model call, and independently assert callback receipt categories.
- `web/frontend/src/operly-logo-pinned.png`: Vendor the actual 597701-byte official image from DragonZpyder-Landing commit 76009b2b88c46ae2e9e1d0cb543345a19f2ef71c, Git blob 46d62298df18aecc16aac9caf4e17475d080db5d.
- `web/frontend/scripts/prepare-desktop.mjs`: Read the pinned brand locally and retain fail-closed PNG signature, size and upstream blob verification.
- `web/frontend/scripts/test-desktop.mjs`: Assert byte identity with the pinned source, independent Git blob identity and successful PNG decode.
- `web/frontend/scripts/README.md`: Document the deterministic brand source and verification.
- `web/frontend/tests/native-routing.spec.js`: Assert the new outcome-first heading while preserving all prior conversation/artifact isolation checks.

The new approval semantics are covered by actual graph dispatch and callback assertions. The official brand is unchanged; an intermittent upstream HTTP 503 no longer blocks brand preparation. Full integration CI remains the release gate.

## 2026-12-25 — Integrate first-run app-readiness acceptance

- `web/frontend/src/NativeMcpCenter.jsx`: For a still-recorded active Google connection whose typed readiness result requires reconnect, require explicit confirmation before disconnecting old authorization and only then stage the exact provider for a fresh, non-automatic consent review. No automatic OAuth launch, silent grant widening or duplicate active connection.
- `web/frontend/src/PersonalTemplate.jsx`: Keep the new-account rail compact while conversation history hydrates so the first click does not race a layout flip. Existing users retain advanced tools and every authorized destination remains accessible.
- `web/frontend/tests/native-routing.spec.js`: Open the new advanced tools disclosure in the explicit Google connection readiness test, only when closed. Keep the same real metadata-only request and scoped reconnect assertions.

## 2026-12-25 — Chat-first personal onboarding and explicit draft confirmation

- `web/frontend/src/LuminousShell.jsx`: Outcome-oriented editable study, household, travel and work examples; verified empty-history accounts begin with Chat, Tasks and Files, and keep advanced destinations accessible under More tools. Translate core welcome and navigation text, including Russian, with local direction and labels.
- `web/frontend/src/workspace-controller.js`: Stage examples in the composer instead of dispatching; preserve existing drafts, stop offline sends, retain existing uncertain-delivery checks, and describe readiness in plain language.
- `web/frontend/src/PersonalTemplate.jsx`: Distinguish pending approval from failed tool calls; localized selected composer, status and recovery controls and explicit offline indication.
- `web/frontend/src/ProductAppearance.jsx`: Recognize Russian as a persisted surface locale.
- `web/frontend/src/AppearanceSettings.jsx`: Offer Russian in the locale selector and clarify the scope of translated controls.
- `api/agent_platform/product_appearance.py`: Accept Russian in the owner-scoped appearance validation schema; no authorization or provider change.
- `web/frontend/src/design-tokens.css`: Wrap long labels, use directional alignment, and make the advanced navigation disclosure keyboard-visible.
- `api/tests/test_product_appearance.py`: Check Russian is accepted by the owner-scoped appearance schema.
- `web/frontend/tests/native-routing.spec.js`: Exercise staged drafts, explicit send, navigation disclosure, local-language UI, offline draft retention and approval evidence; adjust existing tests to access advanced destinations explicitly.
- `web/frontend/tests/ui.spec.js`: Verify canonical outcome examples and capability-gated optional file/reminder examples and V3 rollback.

Qualification: local Vite production build, 60 Web unit/static tests, and appearance locale unit test passed. Five targeted Playwright fixtures passed using a local Chromium 158 fallback, including staged drafts and approval receipt, narrow Russian/offline recovery, Arabic appearance, navigation in both themes, and capability gating/V3 rollback. Authenticated live signup, comprehensive localization, mobile device/keyboard, voice, accessibility and nontechnical user study remain release gates.

## 2026-12-25 — Request outcomes, correlated operations and capability admission

- `api/admin_evidence.py`: Separate ledger persistence, acknowledged client delivery, verified objective completion and task disposition; preserve unknown evidence. Group retained failures/denials by exact recorded operation ID and receipt scope, count unlinked observations separately, and distinguish approval waits from failures. Project reviewed MCP denial codes and bounded native capability admission receipts; no raw provider text, customer content or credentials.
- `api/agent_platform/surfaces/admin.py`: Allow the existing authorized read-only admin assistant to narrow request inspection to correlated operation or capability admission evidence.
- `api/agent_platform/run_telemetry.py`: Add bounded, allowlisted native admission decisions with omissions and collector offsets; recognize workflow and event confirmations as approval rather than failure.
- `api/agent_platform/runtime.py`: Keep pending approval tool observations separate from failed tool counts in result and checkpoint reports; pending effects do not establish successful execution.
- `api/agent_platform/execution_contract.py`: Preserve pending approval counts and safe names in execution receipts without granting authority or claiming task completion.
- `web/frontend/src/admin.jsx`: Show request disposition, acknowledgment and objective evidence independently; display deduplicated correlated operations, original observation counts and native capability decisions; export exact recorded correlation anchors only, not retrieved Railway logs.
- `api/tests/test_admin_evidence.py`: Add operation deduplication, phase/receipt isolation, unknown/approval, bounded admission telemetry and disposable PostgreSQL projection tests.
- `web/frontend/tests/admin-usability.spec.js`: Add mocked request evidence regressions for pending approval and delivered response versus objective verification, eight correlated denials versus repeated callbacks/details and native capability decision display.

Local focused Python suites: 194 passed, two skipped, seven deselected (disposable PostgreSQL unavailable). Vite production build passed. Browser and PostgreSQL qualification and deployed signed-in acceptance remain release gates. Native capability producer is a separate coordinated change. Railway log links are correlation context, not log retrieval.

## 2026-12-25 — On-demand native capabilities in the reduced Personal chat profile

- `api/agent_platform/first_party_chat.py`: Select bounded native memory/history, shared application, selected-media and surface families only from the authenticated foreground objective and authorized attachment MIME metadata. Retain existing consent, readiness, owner, revision, per-operation metering and surface validation; do not acquire native capabilities during automatic recovery. Emit fixed per-family admission outcomes without user text or identifiers, and project native media artifacts even without Computer. Preserve approval-pending names separately for workflow receipt reconciliation and history.
- `api/agent_platform/harness.py`: Extend the existing single-agent reduced graph with only admitted native bindings, keep no-computer dispatch independent of Computer readiness, preserve Web/Android presentation contracts, enforce memory/history limits and media ambiguity/denial guard, and explain unavailable requested capabilities without implying permission. Greetings remain reduced.
- `api/tests/test_first_party_chat.py`: Bounded explicit-intent and verified attachment MIME routing regressions, including unrelated technical memory, negative shared mutation wording and ordinary greeting. Exercise the authenticated foreground chat entrypoint up to actual graph construction; confirm memory consent denial, no greeting memory read, shared read-only binding, and Web/Android surface admission.
- `api/tests/test_harness_tool_acceptance.py`: Real offline Deep Agents graph with owner-bound memory recheck, shared data read, fixture speech, Web schema and Android surface separation; assert exact tool exposure and no new greeting primitives.

This is a bounded foreground restoration, not a claim of general semantic memory inference, fully localized intent recognition, verified provider media, remote MCP repair, automatic recovery of new native effects or complete arbitrary GenUI support. No inference provider or live user data was used in local tests.

## 2026-12-25 — Explicit connected-app readiness and actionable recovery

- `api/agent_platform/mcp_connection_http.py`: Owner- and CSRF-bound metadata-only check uses one server-selected reviewed read capability, fresh grant and bounded schema discovery. No tool data invocation, raw schema/credential exposure, automatic checks or permission mutation. Typed denial contract distinguishes proven reconnect necessity from refresh/transport uncertainty.
- `api/tests/test_mcp_connections.py`: Route regression for owner/CSRF fences, arbitrary body rejection, exact reviewed schema check, typed denial/redaction and reconnect classification.
- `web/frontend/src/NativeMcpCenter.jsx`: Distinguish saved connection from live metadata verification; explicit check, human-readable fixed reasons, and scoped Google reconnect only when authorization is proven unusable. No provider result or automatic reauthorization.
- `web/frontend/tests/native-routing.spec.js`: Mocked browser regression for stale/unknown refresh, verified reconnect, consent preview and successful metadata check; no automatic request.

## 2026-12-25 — Typed MCP admission failures and correlated safe diagnostics

- `api/agent_platform/mcp_connections.py`: Define a fixed, producer-owned denial taxonomy; classify trusted account, policy, consent, scope, refresh and credential-expiry checkpoints. Only owner-scoped revoked/expired authorization or the typed OAuth invalid_grant protocol result permits a reconnect hint. Transport and metadata refresh errors remain failures, not proven revocation. Preserve all grant and scope fences.
- `api/agent_platform/mcp_broker.py`: Keep permission failures as failed ToolMessages while exposing structured, privacy-safe reason codes to the unified MCP client. Reject missing/invalid tool schemas with a distinct code; never dispatch after failed describe.
- `api/agent_platform/mcp_managed_catalog.py`: Persist operation boundary reason codes; log the same fixed category plus server-derived request, operation and trace IDs and non-secret connection reference. Keep generic provider/transport failures distinct from known permission failures. Carry the same typed error through direct reads and catalog discovery without retrying denials.
- `api/agent_platform/run_telemetry.py`: Allowlist fixed MCP failure codes; preserve detail from trusted MCP tool envelopes and typed permission exceptions, including direct read aliases. No raw exception text.
- `api/agent_platform/workspace_results.py`: Return typed local authorization reasons via existing directory/provider failure projection. For broader action failures retain unknown-effect and no-automatic-retry contract.
- `api/tests/test_mcp_connections.py`: Reproduce eight foreground describe denials; assert distinct operation and connection correlation, privacy-safe client payloads, no provider data-call or schema-discovery dispatch, accurate reconnect evidence, policy/scope/consent/revocation classification and schema rejection.

Local qualification: 123 offline tests passed, 8 skipped by existing fixture/dependency gates (MCP connections, broker, primitive, catalog, Google manifest, actions, dynamic onboarding, durable grants, schedule selection, harness acceptance). Actual Google authorization requires live retest; this change does not claim the previous eight denials' underlying cause or a restored connection.

## 2026-12-25 — Computer path contract and correlated failure receipts

- `api/agent_platform/computer_run.py`: Normalize the exact physical workspace alias (/workspace/work/<path>) to the same native relative target, reject other absolute paths/traversal and never search alternative paths. Classify trusted failed runner receipts into fixed existing diagnostic codes at the Computer execution boundary. Emit a safe API log with existing request/operation identity, path shape/depth and bounded exit/signal fields; no raw filename, command, stdout, stderr, or exception text. Preserve authorization, signed dispatch, cleanup and no uncertain replay.
- `api/agent_platform/computer_artifacts.py`: Preserve typed failed export receipts through the publisher without claiming delivery or mutating storage. Document the exact workspace-relative path contract, while leaving byte/hash/path and storage readback verification mandatory.
- `api/agent_platform/computer_filesystem.py`: Use fixed missing-file and permission error prefixes understood by existing virtual filesystem preflight, leaving the /workspace virtual mount and strict owner workspace scope unchanged.
- `api/tests/test_computer_readiness.py`: Regression tests for physical alias, nested relative path and path rejection; failed export and nonzero exit boundary/code/log correlation; no sensitive raw values; typed publisher failure without storage mutation; exact exported path verification and virtual filesystem missing-file projection.

This addresses the observed post-compute FileNotFoundError and previously unknown failure code; it does not reconstruct the unpublished original path or prove the exact cause of that failed live request. The log correlates API evidence to the admin request; safe paths are classified rather than logged verbatim. No production data, provider calls, policy changes or deployment.

## 2026-12-25 — Exact workflow timing in review and draft editor

- `web/frontend/src/transcript-store.js`: Validate the server's bounded seconds-or-minutes start and phase delays, reject conflicting values before confirmation, and expose exact singular/plural timing labels without modifying the frozen plan.
- `web/frontend/src/WorkflowReview.jsx`: Render second-precision start and interphase waits, retain exact seconds in draft graph revisions, and require an explicit value change before lossy unit conversion. Graph preparation remains a local unsent draft, never a schedule mutation.
- `web/frontend/scripts/test-workflow-fixtures.mjs`: Cover explicit 10-second start/wait, legacy minute starts, absolute timing, conflicting and out-of-range delays.
- `web/frontend/tests/native-routing.spec.js`: Browser regression for a 10-second workflow, exact edited second delay, and no submission when preparing a revised draft.

## 2026-12-25 — Keep admin error group controls usable in wide tables

- `web/frontend/src/admin.jsx`: Use a dedicated non-submitting group drill-down action with label on a separate row; same authenticated read-only query and selected group logic.
- `web/frontend/src/admin.css`: Preserve readable, clickable non-wrapping error-group button and label minimum width inside scrollable evidence table. Combined CI artifact showed a collapsed group cell and an over-tall, vertically wrapped action; no group network request was sent after click.
- `web/frontend/tests/admin-usability.spec.js`: Confirm button dimensions and actual group endpoint response before asserting matching records, then inspect exact request. Requalification required; no weakening of authorization or assertions.

## 2026-12-25 — Computer cold-start pre-dispatch readiness

- `api/agent_platform/computer.py`: Probe the existing private namespace runner health endpoint before allocation, bounded to 30 seconds by the caller's grant. Retry only the credential-free GET during transient unavailability; verify scoped-v2 namespace identity and template readiness. No allocation or command replay, new endpoint, or authorization inferred from unsigned health.
- `api/agent_platform/computer_run.py`: After existing admission and before dispatch fencing, wait for namespace readiness; recheck live authority afterwards. Failure releases the undispatched reservation using existing cleanup; preserve unknown effect handling after signed dispatch. Legacy and already warmed allocations keep their existing paths.
- `api/agent_platform/run_telemetry.py`: Record the readiness boundary and its bounded duration; classify failures at that boundary as admission with no allocation dispatched, rather than conflating a health timeout with a lost command receipt.
- `api/admin_evidence.py`: Include the readiness stage in the existing allowlisted boundary queries for foreground and durable failures. No raw error, request payload, credential or health response is recorded.
- `api/tests/test_computer_readiness.py`: Offline regressions for cold connection failure/503 then readiness, wrong host, time bound, dispatch ordering, revocation, cleanup and ambiguity fencing, and diagnostic projection. Twelve local tests passed; CI and actual Railway sleep/wake qualification are pending.

The Dec 25 production audit observed a ConnectError before the runner announced its listener. This candidate addresses that race without changing Railway capacity, idle sleep, data retention or spend policy. It cannot prove that every missing artifact was caused by cold startup, and liveness does not replace signed allocation or artifact receipts. No deployment or paid provider call.

## 2026-12-25 — Exact Computer artifact publication acceptance

- `api/agent_platform/runtime.py`: Reconcile each current-turn Computer publication against its exact in-memory tool call target (path, filename and media type) and the publisher's immutable readback metadata. A different output, a missing return or malformed receipt cannot clear an unconfirmed delivery. A later verified publication of the exact target can fulfill that output; failed attempts remain visible. No automatic replay, argument exposure, new authority, artifact mutation or change to the provider path.
- `api/agent_platform/execution_contract.py`: Project artifact-not-delivered as unconfirmed execution and objective requirements rather than independent answer or unknown objective success; preserve the distinct presentation and receipt fields.
- `api/tests/test_exact_publication_receipts.py`: Offline mixed success/failure, wrong target, exact recovery, malformed or missing receipts and history-isolation regression cases. Combined native harness, cross-capability media and scripted real LangGraph tool-loop suite passed 115 tests locally.

A successful tool return or stored response is not proof that every requested output reached durable storage. This is a candidate for the Dec 25 incomplete-delivery diagnosis, not a repair of the unknown original storage/cleanup cause. Actual download/readback and cold-start acceptance remain release gates. No paid tests or deployment.

## 2026-12-25 — Admin callback failure drill-down and request checkpoint evidence

- `api/admin_evidence.py`: Reuse the bounded 1,000 recent chat-receipt/256 callback sample for group totals and exact group-to-request drill-down. Count affected owner/request pairs, observed callbacks, unique correlated operation IDs within each group and callbacks lacking a correlation ID separately; an operation ID does not identify a retry attempt. Known families/codes are fixed allowlists; unknown codes stay unclassified. No owner ID, payload, raw provider text, credential or arbitrary SQL returned. Workflow-phase and non-callback failure groups remain separate/pending.
- `api/main.py`: Extend service-admin-authenticated read-only evidence view with strict fixed group validation and parameterized query; no mutation or expanded user scope.
- `web/main.py`: Forward only validated group selectors using the existing native-admin session fence and private service credential. No raw logs or arbitrary forwards.
- `web/frontend/src/admin.jsx`: Link failure groups to matching bounded request rows with operation/callback counts; reuse exact request inspection. Display request checkpoint evidence from existing journal, boundary, gateway and delivery sources, distinguishing unrecorded stages and relative vs persisted timestamps. Copy recorded UTC window, trace/model-call/deployment identifiers for Railway correlation; actual Railway log retrieval is not implemented. No inference or extra external request from the timeline.
- `api/tests/test_admin_evidence.py`: Filter and authorization tests plus isolated PostgreSQL fixture verifying duplicate callback correlation, unknown codes and matching requests. Local suite: 35 passed, seven disposable-Postgres tests skipped.
- `web/tests/test_admin_protection.py`: Native session guard, selector validation, exact upstream allowlist, bearer isolation and cache-control regression. Local targeted test passed.
- `web/frontend/tests/admin-usability.spec.js`: Mocked error group → matching request → checkpoint and log-context UI regression. Local Vite production build passed; Playwright launch unavailable (system Chromium binary missing; browser download failed). Browser/API real-Postgres CI and production validation pending.

Counts describe bounded observations, not exhaustive incidents or inferred root causes. A fresh group drill-down can shift as newer receipts arrive. Journal timestamps are writer receipt times; callback offsets are collector-relative. No new telemetry producer, database migration, live paid call or deployment. Later work: cross-workflow group coverage, actual correlated redacted Railway logs, owner-wide telemetry and context retrieval attribution.


## 2026-12-21 — Native event context and shared workflow acceptance

- `api/agent_platform/event_registry.py`: Describe opt-in classified JSON metadata for eligible Personal HTTP operations; bound depth, size and fields, exclude sensitive namespaces and reject unclassified data. Status-only observations and committed event schemas remain valid.
- `api/agent_platform/native_api_events.py`: Reuse trusted owner and successful matched route; check active owner/operation context grant before projecting cached JSON and matched path parameters. Recheck grant in conditional outbox insert; skip raw bodies, query, headers, non-JSON and streams; no per-route publisher or emission model call.
- `api/agent_platform/hatchet_library_events.py`: Confirm explicit context and seconds-delay fields in existing event drafts; deliver classified context only to opting-in subscriptions, strip it from processed outbox, preserve existing claim and lineage checks. Pin actual event-file inspection grant, avoid invented prose acceptance for whole-envelope deterministic artifact chains in new drafts.
- `api/agent_platform/native_workflows.py`: Use second-level relative starts and receipt-relative waits without altering legacy plan digests; persist first due instant before Hatchet dispatch. Expose server-authorized context to the agent as untrusted data and deterministic origin bindings. Use existing gated isolated parser for confirmed event files, require matching extraction digest/text, do not expose general computer tools to parser-only plans. Fix existing computer admission keyword and reject incompatible whole-envelope prose acceptance before execution.
- `api/agent_platform/hatchet_cron.py`: Prevent event-only context and parser grants from entering cron registrations.
- `api/agent_platform/workflow_primitive.py`: Advertise contextual native events and second-level delays through the same primitive; clarify artifact and exact-answer acceptance.
- `api/agent_platform/migrations/20261126_native_workflows.sql`: Idempotently ensure persisted first scheduled wake timestamp for all admission modes.
- `api/tests/test_native_api_events.py`: Synthetic confirmed context projection, owner and operation lookup, credential/unsupported-route exclusion, and unchanged response regression; all six local unittest cases passed.
- `api/tests/test_hatchet_library_events.py`: Verify claimed event file/occurrence handoff, conflicting seconds timing and matching extraction proof; source compiled, full dependency-backed suite pending.
- `api/tests/test_native_workflows_postgres.py`: Real database regressions for confirmed context grants, outbox redaction, event-relative scheduled wake and early wake fence; full PostgreSQL/Hatchet CI pending.

HTTP success is not a committed business receipt. Context is classified metadata rather than unrestricted JSON, available only when explicitly confirmed and present. Binary parsing remains gated and extraction is not OCR or full visual review. Existing blocked goals are not rewritten or blindly replayed.

## 2026-12-21 — Native event outbox wake transport repair

- `api/agent_platform/hatchet_library_events.py`: Production successful project requests reached the outbox and logged unconfirmed Hatchet event pushes; exact SDK exception cause was not captured by the previous warning. Submit only the opaque outbox ID through the already-registered typed native event task using the existing native workflow named-task dispatch contract. Retain historical Hatchet event-key registration for in-flight compatibility, outbox retry and acknowledgment state, owner/authority/filter/lineage checks and atomic per-subscription delivery claims. Emit bounded event-ID and exception-class diagnostics for submission/scheduling failures and HTTP status for unconfirmed private wake responses; never log exception text or payloads. No new publisher, workflow, worker, credential, or user tool.
- `api/tests/test_hatchet_library_events.py`: Offline typed-task submission regression asserts exact registered task and input validator, persisted sent receipt only after acknowledged submission, retry eligibility after an ambiguous send, and sanitized diagnostic output. Equivalent local isolated mock checks pass for successful and lost-ack submission; full graph/PostgreSQL/CI and live delivery qualification pending.


## 2026-12-21 — Intent-oriented native workflow event discovery

- `api/agent_platform/event_registry.py`: Keep exact registered types and typed filters; expose title, category, aliases and HTTP-versus-committed semantics. Rank ordinary trigger language using deterministic shared vocabulary, subject and phrase coverage, preferring committed events on equivalent relevance. Blank searches enumerate all; exact identifiers and technical prefixes remain supported. Ranking neither creates nor authorizes a subscription.
- `api/agent_platform/native_api_events.py`: Derive human-readable metadata from mounted route names, explicit short route summaries and path segments for current and future eligible operations. Describe HTTP success, including possible GET prefetch, without implying a resource ID, UI gesture, transaction receipt or background completion. No emitter, authorization, outbox or payload changes.
- `api/agent_platform/workflow_primitive.py`: Guide normal-language trigger discovery and exact event selection within the existing single tool, clarify ambiguous semantics and typed filters before confirmation, allow null/omitted/empty queries to enumerate, and return deterministic matched HTTP/business counts. No additional model-facing primitive or model invocation.
- `api/tests/test_native_api_events.py`: Test ten trigger phrases against exact registered HTTP and business types, including a future invoice route, full and prefix enumeration, metadata and filter boundaries. Existing 1,001-route growth and authenticated-success/failure tests remain. Five local unittest cases pass.
- `api/tests/test_harness_tool_acceptance.py`: Use actual event descriptor type keys in the offline four-primitive graph fixture, verify blank and null enumeration and exact matched event counts. Local syntax check passed; integration CI and live model/end-to-end event delivery qualification pending.


## 2026-12-21 — Native HTTP observer mounted-router exposure fix

- `api/agent_platform/native_api_events.py`: Discover effective included FastAPI route contexts (including nested prefixes and reviewed hidden Apps routes), and emit using the matching effective route template rather than the original unmounted route. Retain eager-router compatibility and authenticated-owner/registered-operation fences. Report a bounded operation count at startup and disable observation on an empty catalogue.
- `api/tests/test_native_api_events.py`: Nested included-router regression covers repeated mounting of the same endpoint, private namespace exclusion and exact emitted template identity. Local FastAPI 0.141.1 tests pass; production catalogue and workflow execution still require live readback.

## 2026-12-21 — Native HTTP observation test import bootstrap

- `api/tests/test_native_api_events.py`: Match the existing FastAPI contract suite setup by placing the checkout API root on the test import path before importing agent_platform. The failing CI job stopped at collection; no runtime authorization, event or delivery behavior is changed. Local root-directory unittest collection and all three tests passed; exact-head CI rerun required.

## 2026-12-21 — Subscription-driven native HTTP operation observation

- `api/agent_platform/native_api_events.py`: New automatically derived mounted route catalogue, canonical authenticated owner capture, final-success ASGI observer and bounded shared-DB conditional outbox write; no raw input/output data, no service-token inference, no network wake without a committed matching row. Existing Hatchet wake/retry remains responsible for delivery.
- `api/agent_platform/event_registry.py`: Merge generated operation descriptors with existing semantic descriptors; live registered operations are required for admission, historic persisted HTTP descriptors remain deliverable after route removal.
- `api/agent_platform/hatchet_library_events.py`: Dispatch validates trusted persisted historical HTTP metadata without requiring the route to remain live; existing claim, grants, filters and replay fences preserved.
- `api/auth/dependencies.py`: Record an owner marker only after the shared browser resolver passes authentication and mutation protection; no second auth or authority expansion.
- `api/main.py`: Initialize/close the observer with the existing API lifecycle and install a single ASGI middleware. Existing endpoints and event feature gates unchanged.
- `api/tests/test_native_api_events.py`: Synthetic route-growth, privacy, owner, error/stream and unchanged response regressions.
- `api/tests/test_native_workflows_postgres.py`: Test inactive/draft/active/cancelled subscriptions, cross-owner isolation, 200 concurrent batched observations and existing dispatch replay fencing against the CI PostgreSQL fixture.
- `.github/workflows/dragonzpyder-api.yml`: Include the offline HTTP observation regression in API CI.

Local: three synthetic test methods and syntax compilation passed; 50,000 synthetic ASGI calls per arm measured about 1.5 microseconds incremental observer cost with a stub publisher, excluding database and Hatchet. Full checkout/real database CI, live load, cross-replica runtime and deployment not verified.


## 2026-12-21 — Workflow primitive reconciliation with deployed #424 and #425

- `api/agent_platform/harness.py`: Preserve one workflow, one MCP, and the exact gated web tools simultaneously in the reduced Personal profile; workflow schema discovery sees reviewed underlying broker candidates without exposing them as graph tools. Shared scoped web bindings preserve source grants, persistence and quotas.
- `api/agent_platform/first_party_chat.py`: Pass both trusted workflow admission/observation callbacks and existing owner-scoped research state into the reduced harness; no new authority or flag.
- `api/tests/test_harness_tool_acceptance.py`: Retain both original branches' regressions and exercise all four model-facing primitives with a tool-free greeting and an indefinite native-event draft in a real offline graph. Discovery and approval fixtures do not activate a subscription.

Source integration and offline static checks only; combined exact-revision CI required. No new production flag or provider permission is introduced.

## 2026-12-21 — Persistent Personal trigger grants and reviewed run-now

- `api/agent_platform/first_party_chat.py`: Validates exact nullable limits, stores trusted grant/lineage columns, exposes the reviewed immediate cron action through the existing primitive, and renders accurate expiry receipts.
- `api/agent_platform/harness.py`: Guides the single model to propose unbounded recurring/event grants explicitly and distinguish a real run from simulation; specialist delegation remains disabled.
- `api/agent_platform/hatchet_cron.py`: Removes fixed registration/lifetime ceilings; uses nullable limits, normalized owner-scoped observation claims, paginated reads and idempotent authenticated run-now through ordinary occurrence dispatch.
- `api/agent_platform/hatchet_library_events.py`: Supports nullable grant lifetime/count, unique delivery claims, full matching subscription fan-out, outbox retry until processed and trusted event lineage cycle prevention; exact activation, owner scopes and revocation remain required.
- `api/agent_platform/mcp_durable_grants.py`: Routes trusted claimed persistent triggers through native grant authorization without widening MCP policy or mixing connector grant types.
- `api/agent_platform/migrations/20261126_native_workflows.sql`: Adds trusted parent grant kind and durable causal lineage columns to existing workflow records.
- `api/agent_platform/native_workflows.py`: Rechecks claimed parent, owner, session revocation and active account for persistent trigger phases; persists trusted lineage, propagates it while executing and clears it afterward.
- `api/agent_platform/workflow_primitive.py`: Adds a run operation for already-approved cron plans to the sole model-facing workflow tool; exact confirmation and discovery fences remain.
- `api/tests/test_first_party_request_ledger.py`: Tests exact finite and unlimited reviewed cron limits and invalid caps.
- `api/tests/test_hatchet_cron.py`: Exercises twelve occurrences, manual request replay, cross-owner denial, persistent grant and revocation with scripted scheduler.
- `api/tests/test_hatchet_library_events.py`: Verifies publisher lineage, recursive event suppression and persistent claimed dispatch with synthetic adapters.
- `api/tests/test_native_workflows_postgres.py`: Tests six matching unbounded subscriptions, deduplication, normalized observation keys, and real SQL parent/identity expiry, revocation and owner fences.
- `web/frontend/src/NativeTriggers.jsx`: Shows null lifetime/count truthfully, paginates owner records and reviews immediate real execution before authenticated POST; no claim of completion.
- `web/frontend/src/WorkflowReview.jsx`: Displays indefinite reviewed cron plans without misleading date or count strings.
- `web/frontend/src/transcript-store.js`: Accepts nullable approved cron limit fields while rejecting invalid finite values.
- `web/frontend/tests/native-routing.spec.js`: Exercises indefinite cron review and real-run confirmation with synthetic API and existing event/cancellation review.

Source increment only. Local syntax/structure checks; provider and CI qualification pending. Existing runtime queue, per-occurrence budget and external capability policies are unchanged.

## 2026-12-21 — Unified MCP and web/voice reconciliation (#424 and #425)

- `api/agent_platform/harness.py`: Bind one model-facing `mcp` primitive to authorized connected-app operations while retaining the two independently gated research primitives from #424; retain the unified prompt, source grants, Computer failure isolation and single-agent dispatch.
- `api/agent_platform/first_party_chat.py`: Avoid building discarded direct-read wrappers for the reduced profile; project the server-attached MCP operation when reporting tool outcomes. Owner, connection, approval and evidence bindings remain intact.
- `api/agent_platform/foreground_recovery.py`: Reconcile interrupted unified MCP calls using their exact nested operation and arguments; preserve original checkpoint call identity, operation metadata and existing uncertain-effect fences.
- `api/agent_platform/mcp_primitive.py`: Introduce the one `mcp(operation, arguments)` adapter over already bound reviewed broker tools; resolve an absent schema digest only for the exact reviewed read, preserve action redirects and approval receipts, reject unbound operations without dispatch.
- `api/agent_platform/run_telemetry.py`: Recognize the unified MCP family and extract fixed diagnostic codes from trusted server-attached operation metadata; do not expose provider data or credentials.
- `api/agent_platform/tool_outcomes.py`: Classify unified MCP read/write, connection, approval and unresolved-control receipts via the original operation, preserving fail-closed external control semantics.
- `api/tests/test_harness_tool_acceptance.py`: Exercise one MCP schema and zero greeting calls with flags off and on; run actual graph dispatch of MCP plus scoped search/fetch with no Computer, using offline fixtures.
- `api/tests/test_mcp_primitive.py`: Exercise exact read/schema resolution, authorization boundaries, action redirect, approval/connection receipts and unbound-operation rejection without live external calls.
- `.github/workflows/dragonzpyder-api.yml`: Enroll the new unified MCP receipt and authorization regression in the existing offline agent-stack CI test list.

Combined qualification: 156 API tests passed, 8 skipped, 10 browser voice unit tests passed, and the documentation/inventory gate passed. All provider fixtures are offline; authenticated provider and voice device acceptance remain separate. No new provider, privilege, dependency or staging configuration is introduced.

## 2026-12-21 — Personal web primitives and Fish MP3 response contract

- `api/agent_platform/harness.py`: Restores only `web_search` and `web_fetch` to the reduced Personal profile via the existing independently gated scoped research adapter. Preserves URL grants, shared quotas, no Computer network authority, and the single-agent allowlist. Research stays available after Computer admission or execution failure.
- `api/agent_platform/first_party_chat.py`: Passes already authorized, owner/conversation/request-bound retained research records and persistence callback to the reduced profile as on the existing rich profile.
- `api/provider_gateway.py`: On the existing production Fish OpenRouter route, validates the bounded MP3 response signature and normalizes a generic binary MIME type only for matching audio; invalid content is recorded as a failed generation and returns the existing committed-answer failure. No provider, transcription, authentication, quota, or fallback changes.
- `api/tests/test_harness_tool_acceptance.py`: Covers the exact allowlist with and without Computer, explicit search/fetch flags, search-returned URL grants, and cached source reuse. Mock search/read transport; no external calls.
- `api/tests/test_openrouter_voice.py`: Covers the integrated gateway's Fish request/rollback and MP3 MIME/invalid response behavior with offline mock transport; no paid provider calls.

Local qualification: 85 related API tests passed (one skipped), 34 additional chat/gateway/voice tests passed, and 10 browser voice unit tests passed. Documentation and source-index gates pass. All provider fixtures are offline. Production activation and authenticated provider/device acceptance are not established by these results.

## 2026-12-20 — CAD workstation and nonzero-exit diagnostics

- `apps/sandbox_runner/Dockerfile.namespace`: Pins the locally qualified Gordon interpolation dependency to 0.1.18, preventing the newer transitive release from importing unavailable OCP 8 collections against the required OCP 7.8 ABI.

- `apps/sandbox_runner/Dockerfile.namespace`: Installs compatible immutable CAD B-rep and mesh Boolean engines, provisions the offline browser helper, and gates the image build on actual CAD computations.
- `apps/sandbox_runner/dz_runtime.py`: Provides the system Chromium launch recipe and explicit software WebGL option; reports fixed native software paths without granting networking.
- `apps/sandbox_runner/computer_tool.py`: Adds the read-only Debian FreeCAD module path to the shared interpreter, configures offscreen Qt, and preserves a bounded stderr tail plus advisory failure category.
- `apps/sandbox_runner/namespace_backend.mjs`: Qualifies the shared Chromium launcher, exposes runtime guidance and logs finite process and helper failure categories without private command or output text.
- `apps/sandbox_runner/test_runtime_expansion.py`: Verifies fixed error categories, bounded stderr tails, offscreen configuration and Chromium helper options.
- `apps/sandbox_runner/workstation_extended_qualification.mjs`: Adds real isolated shell and Python CAD Boolean probes, STEP round trips, STL and GLB exports, WebGL and synthetic failure receipts.
- `api/agent_platform/computer_capabilities.py`: Aligns model-facing package, headless browser and native CAD guidance with the updated offline image.
- `api/agent_platform/computer_run.py`: Retains structured failure hints and a bounded stderr tail even when verbose output is truncated for the model.
- `api/agent_platform/harness.py`: Directs the reduced single-agent profile toward verified offline browser and CAD methods and away from retries of the same failed command.
- `api/agent_platform/run_telemetry.py`: Maps only allowlisted advisory nonzero-exit categories for trusted Python and shell error envelopes into request diagnostics.
- `api/admin_evidence.py`: Allows those fixed diagnostic categories in sanitized admin request exports without exposing raw process output.
- `api/tests/test_admin_evidence.py`: Covers allowlisted computer failure hints, unknown category fallback, and scope and error-status checks.

Local Python unit, scope, CAD Boolean and STEP round-trip tests passed. Existing CPU workstation CI builds and qualifies the actual namespace image; production remains unchanged until CI and authenticated qualification. No new network access, specialist delegation, or workspace entitlement.
## 2026-12-20 — Universal Personal workflow primitive and conditional polling

The reduced first-party text profile exposes one workflow tool for finite, bounded cron and native event registration, discovery, inspection, cancellation and existing exact confirmations. Existing schedulers, authorization, draft records and external/API compatibility remain; this is not a new queue or permission grant. Reduced finite plans are inert drafts because the real Computer filesystem is not the legacy virtual workspace snapshot. Background agent phases suppress specialist construction and task delegation while retaining authorized artifact and research capabilities. Deterministic cron polling can query a reviewed native/MCP/web capability and evaluate a boolean observation before any effects; false ends the single-phase occurrence and records a non-match without falsely verifying action acceptance or emitting workflow completion. Database observations use fixed owner-bound queries, not raw SQL. Native event and cron subscriptions remain bounded. Provider webhook adapters and indefinite renewable consent require subsequent qualification.

- `api/agent_platform/workflow_primitive.py`: Closed operation/kind routing over trusted existing handlers, schema discovery, runtime injection, exact confirmation and recovery route mapping. Unknown operations/arguments fail closed.
- `api/agent_platform/workflow_state.py`: Four reviewed owner-bound resource counts and schema-only discovery candidates; live authorization around reads.
- `api/agent_platform/workflow_providers.py`: Register and rebind the state observation capability in the existing durable registry.
- `api/agent_platform/workflow_chains.py`: Guard a single deterministic chain with a typed boolean read/pure monitor condition; no-match receipt, no downstream invocation; state count schema.
- `api/agent_platform/native_workflows.py`: Validate single-phase monitors, preserve old frozen plan digests, record non-match without claiming action acceptance, use nondelegating background agent.
- `api/agent_platform/harness.py`: Bind exactly one workflow primitive independent of Computer allocation; discover reviewed eligible tool candidates, remove task delegation from scoped background graph.
- `api/agent_platform/runtime.py`: Explicit single-agent background construction bypasses specialist model clients.
- `api/agent_platform/first_party_chat.py`: Restore authorized workflow candidates in reduced text profile, retain exact confirmation and receipt reconciliation, add owner-scoped event/cron control.
- `api/agent_platform/foreground_recovery.py`: Preserve durable scope in reduced text mode; classify universal operation against existing dispatch fence and safe read routes.
- `api/agent_platform/hatchet_library_events.py`: Extract existing owner-bound cancellation service for reuse by the primitive.
- `api/agent_platform/tool_outcomes.py`: Classify universal tool draft/approval and uncertain receipts conservatively.
- `api/agent_platform/run_telemetry.py`: Identify universal workflow and state observation in redacted telemetry.
- `api/tests/test_harness_tool_acceptance.py`: Real graph fixture asserts single visible schema, discovery, proposal and recovery route; test background construction never creates specialist clients.
- `api/tests/test_workflow_reference_contract.py`: Owner-specific database count, true/false conditional execution, rejection of effects before the observation, schema-only denial.

Follow-up — shared discovery and distinct occurrences:
- `api/agent_platform/capability_hub.py`: Reuses reviewed provider binding for on-demand discovery; unavailable providers can be omitted during discovery only, preserving strict runtime binding.
- `api/agent_platform/first_party_chat.py`: Reduced profile compiles proposals regardless of language-specific scheduling intent heuristics; exact confirmation remains mandatory. Discovers scoped native capability schemas through the existing registry and artifact bindings without exposing additional foreground tools.
- `api/agent_platform/workflow_primitive.py` and `api/agent_platform/harness.py`: Lazily discover registered provider and MCP action schemas through the same single visible workflow tool; no provider calls or grants are implied.
- `api/agent_platform/hatchet_library_events.py`: Grants one to ten matching events within the original 30-day/session boundary; each event claims a distinct delivery and immutable goal atomically, with owned inspection and conservative uncertain state.
- `api/agent_platform/hatchet_cron.py`: Persists a bounded digest-to-goal map for observation identities on the existing cron record; a different occurrence cannot claim the same identity, while same-goal recovery can resume.
- `api/agent_platform/workflow_chains.py` and `api/agent_platform/native_workflows.py`: Optional stable observation key, validated in the read prefix and claimed before effects; duplicate observation skips later steps. No raw result identity stored in cron metadata. Existing frozen-plan digests remain stable when optional fields are absent.
- `api/tests/test_hatchet_library_events.py`: Exercises the transaction-bound event delivery receipt.
- `api/tests/test_native_workflows_postgres.py`: Verifies concurrent duplicate wakes, run caps, owner isolation and persisted cron identity claims and recovery against PostgreSQL.
- `api/tests/test_workflow_reference_contract.py`: Covers duplicate observation skips and rejected late key references.
- `api/tests/test_harness_tool_acceptance.py`: Covers lazy discovery without adding model-facing schemas.
- `web/frontend/src/NativeTriggers.jsx`: Reviews the real typed filter array, displays the exact event run cap and original-session/30-day boundary, and requires a recognized bounded authorization before confirmation.
- `web/frontend/tests/native-routing.spec.js`: Reviews and activates a bounded recurring event against the backend-shaped filter list and explicit consent UI.

Verification: local Python compilation and diff checks; dependency-heavy graph, PostgreSQL and live production acceptance require CI and authorized rollout. An ambiguous event dispatch remains fenced, not silently replayed.

## 2026-12-20 — First-party MCP action routing and computer publication continuity

- First-party computer-only text requests collect committed artifact receipts even without native artifact tools. Older same-conversation published files can be rediscovered using exact digest-bound server-authored integrity-verified progress events in completed request receipts.
- The foreground managed MCP read primitives identify admitted actions and redirect to the existing action schema and preparation paths; discovery advertises the correct route. The read invocation path never dispatches a mutation or bypasses account consent, provider approval or schema validation.
- Regression coverage includes old streamed publication receipts, cross-conversation and cross-owner denial, incorrect digests, unconfirmed events and action routing without mutation dispatch. Specialist delegation and workflow exposure are unchanged.

- `api/agent_platform/first_party_chat.py`: Collect computer-generated publication receipts even when standalone native artifact tools are not bound.
- `api/agent_platform/artifacts.py`: Bind previously streamed publication metadata to a completed same-conversation request and exact artifact digest.
- `api/agent_platform/computer_artifacts.py`: Document the existing authenticated same-conversation import capability.
- `api/agent_platform/mcp_broker.py`: Safely identify action schema metadata and redirect attempted write calls to the separate approval-aware action path.
- `api/agent_platform/mcp_managed_catalog.py`: Bind foreground-only action redirects, advertise invocation routes and correctly classify configured approvals.
- `api/agent_platform/harness.py`: Give the reduced harness explicit read-versus-action tool selection instructions.
- `api/tests/test_harness_tool_acceptance.py`: Verify action routing never dispatches an action through the read primitive.
- `api/tests/test_shared_artifacts_postgres.py`: Verify previous streamed publication access and reject invalid digests and out-of-scope references.


## 2026-12-20 — Reduced harness MCP primitives

- `api/agent_platform/harness.py`: Allowlist authorized MCP discovery, read, action and context primitives independently of computer availability.
- `api/agent_platform/first_party_chat.py`: Bind existing scoped MCP catalog to the single-agent profile without restoring specialist or workflow tools.
- `api/agent_platform/foreground_recovery.py`: Record MCP account and public capability admission scope for reduced-profile recovery.

Existing broker authorization and action approval remain in force. Live acceptance remains pending.

## 2026-12-20 — Owner-specific artifact storage quotas

- `api/agent_platform/artifacts.py`: Enforces 1 GiB per owner and 10 GiB only for the exact authenticated subject configured in the server-side `DRAGONZPYDER_ARTIFACT_ADMIN_OWNER_ID` variable. Usage reporting and quota admission use the same entitlement; missing configuration fails closed to 1 GiB.
- `api/tests/test_shared_artifacts.py`: Checks ordinary and admin capacity boundaries, count limits, exact subject matching, missing configuration, and consistency between usage and enforcement.

The 10 MiB individual artifact and environment-specific file count limits are unchanged. Local source and targeted smoke checks passed; CI and authenticated production verification remain required.

## 2026-12-20 — Persistent computer mount initialization

- `apps/sandbox_runner/namespace_guest.py`: Accepts an already-mounted owner workspace directory without removing its contents, rejects non-directories, and classifies OS error subclasses with a sanitized diagnostic.
- `apps/sandbox_runner/test_runtime_expansion.py`: Checks that guest initialization preserves existing files in an authorized owner workspace.

The real restart qualification must pass before enabling persistent files in Railway production. The currently deployed transient workstation is unaffected.

## 2026-12-20 — RISC computer workstation expansion candidate

- `api/agent_platform/computer_run.py`: Normalizes isolated workspace cwd aliases, exposes first-command inventory, keeps structured process diagnostics and scopes continuation guidance to a single request.
- `api/agent_platform/harness.py`: Advertises the shared interpreter, installed capabilities, offline discovery and safe continuation.
- `api/agent_platform/run_telemetry.py`: Classifies process termination and confirmed recovery failures in request diagnostics.
- `api/admin_evidence.py`: Exposes the new allowlisted failure categories in exported request evidence.
- `apps/sandbox_runner/Dockerfile.namespace`: Adds immutable Python, JavaScript, Blender and offline speech packages and the build-generated package manifest.
- `apps/sandbox_runner/computer_tool.py`: Shares the application environment between shell and Python; records exit/signal/deadline evidence and admits local sockets only inside the isolated loopback namespace.
- `apps/sandbox_runner/namespace_guest.py`: Updates bounded resource ceilings, retains files after confirmed helper termination, and restores the prior snapshot on capture rejection.
- `apps/sandbox_runner/namespace_backend.mjs`: Reports inventory and sanitized failures, mounts the image-owned Debian Chromium launcher configuration read-only, and qualifies actual localhost/browser execution and snapshot rejection.
- `apps/sandbox_runner/namespace_backend.test.mjs`: Verifies the Chromium launcher configuration is mounted read-only without a generic host etc bind.
- `apps/sandbox_runner/workstation_qualification.mjs`: Checks shared imports and adjusted resource policy.
- `apps/sandbox_runner/workstation_extended_qualification.mjs`: Checks Blender, offline speech and web packages.
- `apps/sandbox_runner/test_runtime_expansion.py`: Tests shared interpreter path, exit and signal outcomes, deadlines, limits and the legacy offline policy.
- `apps/sandbox_runner/persistent_recovery_qualification.mjs`: Qualifies an interrupted synthetic 40 MiB write, owner isolation and recovery across disposable container restarts.
- `.github/workflows/cpu-workstation.yml`: Runs the new unit tests and real recovery probe in a disposable volume across container restarts.

Local stdlib unit and source syntax checks passed. Full CI image build, real namespace execution and production capacity remain unconfirmed. Production persistence, deployment and artifact transport bounds are unchanged.

## Fish S3 Pro via OpenRouter in production

- `api/provider_gateway.py`: Maps authenticated production Personal voice speech to Fish S3 Pro when the API flag is enabled. It fixes the upstream model and provider, uses the existing OpenRouter billing key, preserves MP3 playback, and records the provider attempt without exposing committed answer text in the ledger. Existing canonical authority, attempt fences and accounting govern dispatch. Provider failures use the existing committed-answer recovery.
- `api/tests/test_openrouter_voice.py`: Covers the exact OpenRouter request, flag off, staging isolation, server-derived origin requirement, audio and accounting receipts, and a provider failure without fallback.
- `api/README.md`, `docs/codebase/FILE_INDEX.md`, `docs/codebase/IMPLEMENTATION.md` and `docs/voice-conversational-rollout.md` describe the production switch, its scope, and rollback.

Offline gateway coverage uses synthetic audio and provider responses. Live acceptance requires an authenticated production voice turn and an S3 Pro accounting receipt.

## 2026-12-20 — Personal Computer harness and shared workspace

- `api/agent_platform/computer_filesystem.py`: implements the async Deep Agents backend over the admitted Computer run. It maps file operations under `/workspace` to runner-relative paths, fits inline text to bounded pages, and performs exact edits in a single scoped Computer operation.
- `api/agent_platform/harness.py`: composes one agent for the reduced profile, binds the six stock file tools and the four approved Computer tools, and checks the same allowlist at dispatch. LangGraph state remains separate from user files.
- `api/agent_platform/runtime.py`: selects the reduced profile before creating specialist model clients.
- `api/agent_platform/first_party_chat.py`: routes first-party text through the profile when enabled. It skips constructing unrelated tool groups, retains Computer admission and attachment handling, and avoids attributing older virtual drafts to the current remote file operations.
- `api/agent_platform/foreground_recovery.py`: records the profile in the recovery scope and treats its file tools as remote Computer operations when reconciling interrupted effects. Historical turns keep their original recovery scope.
- `api/requirements-agent.txt`: requires the Deep Agents version with the reviewed structured filesystem results and permission interface.
- `api/tests/test_harness_tool_acceptance.py`: adds an offline graph regression for exact tool exposure, one agent, path scope, and a file round trip between built-in tools and Python using a disposable fixture.

Python source compilation and the offline graph regression passed. Authenticated Computer and production qualification remain pending. Enable separately with `DRAGONZPYDER_FIRST_PARTY_COMPUTER_HARNESS=1` in the intended test environment.

## PR 411: exclude unqualified scholarly provider (2026-12-17)

- `api/agent_platform/mcp_adapter.py`: retire anonymous Consensus preset after observed HTTP 401. Ignore stale public opt-in, reject explicit generic public/direct bindings by ID or origin, and preserve other reviewed providers and enforced egress.
- `api/agent_platform/mcp_connections.py`: omit unqualified Consensus OAuth configuration from the registry, reject aliases for its exact host, and require explicit independently qualified authenticated OAuth opt-in; retain exact foreground search, account authorization and action denial. No production opt-in is set.
- `api/tests/test_mcp_adapter.py`: prove stale public flags do not expose Consensus or disrupt other providers and reject generic public/direct-binding aliases without network.
- `api/tests/test_mcp_connections.py`: prove unqualified OAuth is absent and direct policy parsing denied, while preserving exact reviewed foreground-only policy and alias rejection in synthetic qualified fixtures.
- `api/tests/mcp_egress_authenticated_ci.py`: verify non-admission in an isolated guest without credentials or network; keep an explicit authenticated-only live scholarly read with exact schema, receipt, mutation denial and paper oracle.
- `api/tests/mcp_egress_linux_canary.sh`: require admission-denial and all existing enabled provider/kernel checks. An explicitly requested disposable-key live scholarly failure remains fatal; otherwise report NOT_RUN_UNQUALIFIED, not success for the provider.
- `.github/workflows/mcp-connections.yml`: keep all jobs and mandatory enabled-provider checks, add public adapter regression to offline gate, distinguish opt-in live scholarly qualification from disabled-provider policy checks.
- No paid calls or deployment authorized. The live scholarly provider and real user OAuth remain unqualified; ordinary CI success validates only the candidate's disabled-provider boundary.


## PR 411 exact-revision CI remediation (2026-12-17)

- `api/admin_evidence.py`: reconstruct the malformed repeated SQL/module tails inherited from develop, retaining one read-only evidence function and the union of scoped-limit, invocation, allocation, operation and boundary diagnostics. Preserve existing owner correlation, bounded allowlists, parameterization and unavailable-state handling. Full-module compilation and complete query syntax parsing passed locally; database semantics remain subject to CI.
- `api/agent_platform/harness.py`: keep phase-aware output budgets while treating missing phase metadata as unknown rather than confirmed synthesis; preserve smaller explicit request limits and the configured provider ceiling. Existing bounded inference repair and serial retry are unchanged.
- `api/agent_platform/run_telemetry.py`: require a trusted error-status filesystem tool message before interpreting JSON diagnostic codes; ordinary file content cannot forge operational policy failures. Native broker diagnostics still retain known codes.
- `api/agent_platform/mcp_broker.py`: allow trusted synchronous qualification code to verify complete bytes and exact receipts before the unchanged 32,000-byte model-facing projection. Complete evidence above the existing transport bounds is rejected; grants, schema validation, dispatch and provider authorization are unchanged. The verifier is not exposed through agent tools.
- `api/tests/mcp_egress_authenticated_ci.py`: Microsoft Learn live canary verifies complete digest, exact schema, arguments, provider, capability, content oracle and GitHub credential isolation before checking the actual bounded catalog projection. Do not print payloads, accept truncated evidence or retry dispatched failures. Consensus authentication and all live qualification gates remain mandatory and unchanged.
- `api/tests/test_admin_evidence.py`: extend real PostgreSQL regression assertions for operation ID, redacted resource/error codes, configured scoped and observed invocation limits, in addition to existing request diagnostics.
- `api/tests/test_cross_capability_media.py`: verify unknown phase budgets, explicit lower ceilings, short synthesis and complex authoring budgets; reject false filesystem diagnostics while retaining trusted errors.
- `api/tests/test_universal_mcp_catalog.py`: exercise full-payload evidence beyond the model display prefix, correct digest, rejected content, credential isolation, hard transport bound, and existing pre-dispatch-only schema refresh/no retry rules.
- `api/tests/test_harness_v2.py`: replace the obsolete three-middleware count with an exact ordered assertion that includes correlation, failure-aware dispatch, observed model limit and existing finalization. Preserve all existing no-external-tool and virtual filesystem assertions.
- `api/tests/test_authoring_skills.py`: assert the existing same-revision structural gate reports the whole incomplete slide obligation and cannot combine complementary partial drafts; use digest-bound fixture evidence.
- `api/tests/test_shared_artifacts.py`: use a real circular workbook and spy on the current renderer entrypoint to prove the existing per-filename repair cap without bypassing validation or changing renderer code.
- No provider calls with paid credentials, deployment, or production configuration changes; Consensus returned HTTP 401 for anonymous initialize on the previous revision, and its manually authorized disposable credential remains a separate release blocker until live success is demonstrated.

## Incident remediation: actual execution limit observations
- First-party and internal execution bind the actual configured deadline and graph superstep cap to the request telemetry. Termination diagnostics report applicable configured values and elapsed execution time where observed; unknown recursion usage or scoped model/tool caps are not fabricated.

## Incident remediation: durable content review observations
- Persist exact generated-revision, original-objective, criterion-level review evidence in a separate owner/run-bound table, with cancellation-aware admission. Stale request recovery restores only matching structural receipts; truncated reviews cannot clear the gate.
- Restore verified source excerpt hashes from successful root-checkpoint receipts. Specialist results not yet persisted at interruption remain unconfirmed.
- Migration is repository-only and must be applied during authorized qualification; no live schema changes performed.

## Incident remediation — independent artifact content review
- `api/agent_platform/artifact_content_review.py`: existing verifier-only artifact content review tools bind original user criteria, exact generated bytes, digest and literal supporting excerpts; distinguish model review observations from semantic/factual proof.
- `api/agent_platform/artifacts.py`, `api/agent_platform/harness.py`: bind scoped read-only reviewer tools to the existing verifier subagent; root author cannot submit the review receipt. No additional model selection or gateway.
- `api/agent_platform/first_party_chat.py`, `api/agent_platform/execution_contract.py`: require criterion-level review evidence on explicit independent-review objectives, mark missing/rejected revisions unconfirmed and retain review evidence with exact artifact quality receipts.
- `api/agent_platform/tool_outcomes.py`: classify structured verification and preflight tool outcomes rather than treating failed transport envelopes as success.

## Incident remediation — pre-publication schema proof and source text verification
- `api/agent_platform/artifacts.py`: optional exact native render/readback preflight with bounded one-use per-run cache; independent quality requirements remain mandatory at publication.
- `api/agent_platform/web_research.py`, `api/agent_platform/first_party_chat.py`: verify exact excerpts against authorized already-read source text and digest, retain bounded quote hashes across recovery, expose aggregate observed proof separately from primary-source classification and factual validity.
- `api/agent_platform/harness.py`, `api/agent_platform/foreground_recovery.py`: guide preflight and source checks, allow safe read-only verification during recovery, use the actual gateway parent/environment ceiling rather than an inferred specialist ceiling.
- `api/agent_platform/run_telemetry.py`, `api/admin_evidence.py`: allowlist new bounded verification failure codes.

## Incident remediation — durable computer cleanup correlation
- `api/agent_platform/computer_admission.py`: add nullable exact-allocation cleanup stage/outcome timestamps, preserve lease CAS and confirmed-destruction rules; missing receipts remain unknown.
- `api/agent_platform/computer_run.py`: record personal child operation boundaries and opaque allocation IDs, without changing operation scope.
- `api/admin_evidence.py`: request-specific allocation history via exact owner/request or foreground-operation join; unrelated global stale allocation failures are not attributed to the request.

## Incident remediation — recovery controls and document preparation
- `api/agent_platform/first_party_chat.py`, `api/agent_platform/foreground_recovery.py`: extend cancellation and successor eligibility to typed unmet/rejected execution states while preserving the existing authority, checkpoint and lineage fences.
- `api/agent_platform/harness.py`, `api/agent_platform/capability_hub.py`: apply specialist correlation/strategy guards; promote only already-bound computer and attachment reads after typed virtual filesystem failures.
- `api/agent_platform/artifact_formats.py`, `api/agent_platform/artifacts.py`, `api/agent_platform/execution_contract.py`: bounded native layout repair before publication without changing source content or formula expectations; add PDF numeric claim comparison and exact-revision gate.

## Incident remediation — correlated dispatch and inference repair
- `api/agent_platform/inference_telemetry.py`, `api/agent_platform/run_telemetry.py`, `api/agent_platform/harness.py`: bind authorized tool calls to opaque operation IDs, capture real dispatch observations and inference retry attempt/reason/certainty, retain specialist telemetry and scoped output reservations. No change to provider permissions or billing ceilings.
- `api/agent_platform/progress_guard.py`: fence repeated permanent rejections including returned structured failure envelopes.
- `api/admin_evidence.py`: expose allowlisted operation/resource references and correlated boundary history.

## 2026-12-15 — Deterministic conversation diagnostics

- `api/admin_evidence.py`: exact conversation request index across retained history, fixed export cutoff, bounded pagination and source availability.
- `api/main.py`, `web/main.py`: allow only validated conversation UUID and pagination parameters under existing administrator authentication.
- `api/agent_platform/admin_assistant.py`, `api/agent_platform/surfaces/admin.py`: exact conversation inspection without inference, resume direct investigations through the same deterministic path.
- `web/frontend/src/admin.jsx`: conversation diagnostic index, bounded multi-request JSONL export with scope and partial-coverage manifest, and resume action for archived incomplete investigations.

No new administrative permissions or live configuration changes. Implementation only; no qualification run started.

## 2026-12-15 — Immutable objective acceptance and recovery progress

- `api/agent_platform/execution_contract.py`: derive immutable original-objective acceptance criteria, preserve explicit semantic directives, expose machine-observed and unresolved criteria separately from execution status, and handle numbered deliverables even when a creation verb begins the request.
- `api/agent_platform/first_party_chat.py`: persist acceptance criteria before dispatch and digest-bound progress in the normal and interrupted request ledger; carry prior progress through recovery.
- `api/agent_platform/foreground_recovery.py`: reject a changed stored objective acceptance contract rather than silently changing the task.

No semantic success is inferred from these projections. Implementation only; qualification deferred.

## 2026-12-15 — Phase-aware inference implementation

- `api/agent_platform/harness.py`: select output reservation from the current task phase, retaining the original model and cap; repair only pre-dispatch inference failures.
- `api/agent_platform/progress_guard.py`: block identical permanently rejected reads from the unchanged current checkpoint and return typed strategy guidance; no automatic fallback mutation or new authority.
- `api/agent_platform/capability_hub.py`: rank optional tool schemas using the active todo dependency and original user objective, excluding provider text.
- `api/agent_platform/run_telemetry.py`, `api/admin_evidence.py`: recognize the bounded strategy-change reason code.

Implementation pass only; qualification remains separate.

- `api/agent_platform/execution_contract.py`, `api/agent_platform/first_party_chat.py`, `api/tests/test_shared_artifacts.py`: observe explicitly requested interactive scenarios only when editable assumptions are linked to calculated values, projections and conditional guidance; distinguish emitted specifications from browser qualification, and add negative regression cases.

## 2026-12-15 — Exact recovery, progressive diagnostics and deliverable qualification

- `api/admin_records.py`: Keep administrator-scoped monotonic investigation checkpoints, final archive immutability and exact retry confirmation.
- `api/agent_platform/admin_assistant.py`: Archive initial and completed-read checkpoints; resume original incomplete investigation under the same administrator identity, with historical evidence labeled and bounded.
- `api/agent_platform/surfaces/admin.py`: Persist completed read projections before later inference.
- `api/agent_platform/run_telemetry.py`: Measure callback-visible serialized component bytes without retaining content or inventing token attribution.
- `api/tests/test_admin_evidence.py`: Cover context accounting privacy and incremental evidence checkpointing.
- `api/agent_platform/workspace_local_formula.py`: Expose private recalculated cell values to independent verification while retaining formula and operation limits.
- `api/agent_platform/artifact_formats.py`: Check formula-backed cash flow and break-even labels, actual input perturbations, static Office structural readback and exact labeled numeric claims across stored workbook and Office artifacts.
- `api/agent_platform/artifacts.py`: Bind virtual JSON authoring to its canonical digest and add authorized bounded cross-artifact numeric verification.
- `api/agent_platform/effect_reconciliation.py`: Reconcile workspace-backed document effects using exact source digest and independent readback.
- `api/agent_platform/foreground_recovery.py`: Allow eligible unmet objectives to recover within existing root bounds; classify only known pre-publication renderer rejections as not dispatched, reconcile designation and preserve authorization.
- `api/agent_platform/first_party_chat.py`: Require exact selected-revision evidence, reconcile numeric claims and full visual coverage, preserve qualification state on history and recovery.
- `api/agent_platform/execution_contract.py`: Derive additional explicit financial, numeric agreement and visual review obligations; do not credit ambiguous or insufficient revisions.
- `api/agent_platform/harness.py`: Guide digest-bound incremental authoring and actual assumption, cross-artifact and visual qualification.
- `api/agent_platform/computer_artifacts.py`: Collect structural readback from supported generated files and bind completed visual coverage to exact original/repaired bytes.
- `api/tests/test_shared_artifacts.py`: Real workbook/Office regression cases for sensitivity, disagreement and structural evidence.
- `api/tests/test_harness_v2.py`: Test conservative recovery classifications and exact revision visual acceptance.
- `api/tests/test_first_party_request_ledger_postgres.py`: Extend existing authenticated-worker successor test to unmet-objective recovery reasons.
- `web/frontend/src/PersonalTemplate.jsx`: Label unconfirmed revisions explicitly in response artifact cards; byte readback remains separate from acceptance.

No merge, deployment, Railway changes or alternate model routing. New checks are bounded evidence, not comprehensive semantic/factual approval. Fresh CI, actual hosted Luna task replay and live authenticated recovery/Office qualification remain required. Prior CI status must not be substituted for the current revision.

## 2026-12-15 — Incident-driven reliability remediation (draft PR #410)

- `api/admin_evidence.py`: Whitelist typed recovery, filesystem and tool-batch diagnostics.
- `api/agent_platform/admin_assistant.py`: Retain completed evidence at investigation deadline and handle exact identifier lookups without inference.
- `api/agent_platform/artifact_formats.py`: Expand bounded workbook formula capacity and strengthen generated workbook evidence.
- `api/agent_platform/artifacts.py`: Render incrementally drafted virtual-workspace JSON through the existing authorized native renderer.
- `api/agent_platform/capability_hub.py`: Shortlist optional schemas, retaining explicit discovery.
- `api/agent_platform/computer_admission.py`: Correlate cleanup diagnostics with allocation identity.
- `api/agent_platform/computer_artifacts.py`: Collect workbook recalculation and Office operation evidence.
- `api/agent_platform/execution_contract.py`: Classify rejected tool batches, parse saved deliverable obligations and select unambiguous structurally verified revisions.
- `api/agent_platform/first_party_chat.py`: Retain scoped source records and delivery evidence through continuation; distinguish authoritative revisions from drafts.
- `api/agent_platform/foreground_recovery.py`: Extend fenced recovery eligibility to typed inference rejection and recognize authorized native document generation.
- `api/agent_platform/gateway_protocol.py`: Return typed rejection for model tool batches exceeding the existing limit.
- `api/agent_platform/harness.py`: Recover oversized batches within existing bounds, guide incremental authoring, narrow tools and enforce virtual namespace preflight.
- `api/agent_platform/progress_guard.py`: Classify virtual namespace, permission and missing-file failures with authorized alternatives.
- `api/agent_platform/run_telemetry.py`: Retain sanitized typed diagnostic and delivery events.
- `api/agent_platform/runtime.py`: Recognize new delivery tool and inference recovery categories.
- `api/agent_platform/surfaces/admin.py`: Expose deterministic identifier lookups and retain completed investigation evidence.
- `api/agent_platform/surfaces/web.py`: Describe bounded reactive scenario decision panels using shared persistent controls.
- `api/agent_platform/tool_outcomes.py`: Recognize workspace-backed native authoring in tool outcome handling.
- `api/agent_platform/web_research.py`: Coordinate search/read budgets and retries; retain digest-bound source excerpts through objective recovery.
- `api/agent_platform/workspace_local_formula.py`: Support larger bounded formula workbooks using existing evaluator and dependency limits.
- `api/main.py`: Connect typed inference rejection to existing error handling.
- `api/tests/test_agent_gateway_protocol.py`: Cover oversized response rejection without dispatch.
- `api/tests/test_agent_web_monitor.py`: Cover shared retrieval limits, retries and retained evidence.
- `api/tests/test_capability_hub.py`: Cover task-relevant shortlist and explicit discovery.
- `api/tests/test_core_harness_reliability.py`: Cover bounded tool batch recovery and failure behavior.
- `api/tests/test_first_party_request_ledger_postgres.py`: Cover recovery eligibility using existing PostgreSQL fences.
- `api/tests/test_harness_v2.py`: Cover namespace preflight, numbered deliverables and competing revisions.
- `api/tests/test_shared_artifacts.py`: Cover incremental workspace specifications and real 36-month workbook formula recalculation after an assumption changes.
- `web/frontend/src/GenerativeUI.jsx`: Render safe ordered conditional scenario guidance using existing persistent scientific controls.

Scope: original six-workstream remediation document. Preserve Luna, existing authority, billing and cancellation fences, and the existing workspace architecture. No deployment, merge or Railway changes. Earlier revision f25abae passed API, PostgreSQL, identity, semantic-memory and general CI jobs; its documentation check lacked path-specific records. Later changes require fresh CI. Hosted Luna replay, real Office/runtime qualification, full semantic cross-artifact verification, restart/refresh recovery and the original performance targets remain unqualified. Structural and byte-integrity evidence is not semantic proof. Missing receipts remain fail-closed. The new scenario decision panel is illustrative and does not execute external actions.

## 2026-12-15 — Preserve typed modern MCP pre-dispatch schema rejection

- `api/agent_platform/mcp_host.py`: explicitly compare the caller's original schema digest inside the single-session modern invocation before entering the broker, raising the existing typed pre-dispatch error. This prevents an ordinary schema mismatch ValueError from being converted by the real SDK context into a generic transport failure; the broker still independently checks the digest and arguments. No replay, grant expansion or altered hash policy.
- `api/tests/test_mcp_host_sdk2.py`: cover wrong digest through the actual in-process official SDK HTTP transport, prove no invocation, then prove a matching digest succeeds. Update the session-count regression to require the typed rejection.

The preceding live revision a369f39 reported Microsoft Learn connection_failure after exact discovery in both combined and standalone probes. This change repairs a concrete classification defect that could cause that symptom; it does not establish that schema drift was the cause of every live failure. Consensus still requires approved credentials. No staging, merge or deployment.

## 2026-12-15 — Remove redundant live MCP schema discovery session

- `api/agent_platform/mcp_broker.py`: direct modern read catalog invokes the existing one-session SDK path after checking the exact read-only singleton grant. The original caller digest is still compared to the live input schema before dispatch; invalid arguments and true drift still fail. No new permissions, retry policy or isolated transport bypass. Legacy and namespace-isolated routing is unchanged.
- `api/tests/test_mcp_host_sdk2.py`: regression verifies a describe and invoke require only two live sessions, that real drift never dispatches, and unapproved names never open a session.
- `api/tests/mcp_egress_authenticated_ci.py`: distinguish incomplete result bounds and independent content-oracle failures from receipt failures without logging provider data.

The 8a9b0ac live run confirmed repeated schema drift before dispatch and a separate engineering assertion failure, with GitHub, Google Workspace discovery, kernel isolation, offline security and PostgreSQL lifecycle successful. This reduces the redundant discovery race; it does not establish that the upstream advertises a stable schema, nor bypass complete-payload verification. Consensus remains authentication-blocked. No Railway changes, merge, deployment or hosted Luna execution.


## 2026-12-15 — Isolated MCP repeatability and failure classification

- `api/tests/mcp_egress_authenticated_ci.py`: distinguish exact local pre-dispatch schema drift from argument/schema-bound and unknown failures, with sanitized stage diagnostics. A fixed, reviewed Microsoft Learn read may rediscover its exact schema once only after the broker or SDK proves the previous read was not dispatched. Require complete payload and matching account, capability, arguments, schema and result receipt hashes. No runtime retry or authorization change.
- `api/tests/mcp_egress_linux_canary.sh`: after kernel isolation succeeds, run every independent provider probe and retain all exit codes; every original qualification gate must still pass.
- `api/tests/test_universal_mcp_catalog.py`: regression coverage of broker/SDK schema drift, no repeat on invalid arguments or unknown outcomes, and sanitized logging.

The previous exact revision d175edf passed API, Web, documentation, general CI, CPU and Android benchmark contracts. Its original combined GitHub/Microsoft Learn probe passed; rerun failed with an unclassified ValueError after GitHub completed, before Microsoft Learn evidence. Exact original cause is unknown; this patch addresses a plausible pre-dispatch drift condition and improves repeatability diagnostics, not a declaration that the old failure was definitively schema drift. Anonymous Consensus remains HTTP 401; no credentials or Railway changes, no merge, no hosted Luna invocation, no Android parity change.

## 2026-12-15 — Exact multi-provider handoffs and explicitly metered Luna qualification

- `api/agent_platform/workflow_chains.py`, `api/tests/test_workflow_reference_contract.py`: require exact schema, account, tool, argument and full result hashes on fresh and recovered MCP reads before downstream bindings; reject truncated or modified data. Add synthetic cross-provider chain and rejection regressions. No new grant or replay authority.
- `api/tests/mcp_egress_authenticated_ci.py`, `api/tests/mcp_egress_linux_canary.sh`, `.github/workflows/mcp-connections.yml`: independently exercise authenticated GitHub and public Microsoft Learn in one run catalog, reject capability substitution and preserve the scholarly gate; optional manually approved isolated Consensus bearer-key test through the existing relay. Official auth documented at https://docs.consensus.app/consensus-mcp. No production/user key provisioned.
- `.github/workflows/dragonzpyder-api.yml`, `api/tests/test_agent_evaluation.py`: use Luna as primary hosted diagnostic, only on explicit workflow dispatch with dedicated protected environment, disposable DB and approved metered gateway. Extend independent synthetic task/file oracles and gateway-returned model metadata check. Qwen remains opt-in offline diagnostic, not a product release gate. Hosted acceptance remains mandatory outside ordinary CI; no claim of measured cost or production qualification.
- `api/agent_platform/personal_execution_strategy.py`, `api/tests/test_personal_execution_strategy.py`: conservatively classify unambiguous research/engineering/analysis/learning requests into the existing reviewed reasoning tier.
- `api/agent_platform/README.md`: operator invocation and credential-boundary documentation.

No Android parity work, deployment, Railway change or paid model/provider call. Actual hosted Luna execution and authenticated Consensus acceptance still require approved test credentials and successful live evidence.

## 2026-12-15 — Reviewed task learning and actual personalized routing

- `api/agent_platform/personal_knowledge.py`, `api/agent_platform/semantic_memory.py`: derive and consolidate explicit scoped preference identities without conflating domains, free-text facts or contradictions; suggest only recognized complete first-person statements.
- `api/agent_platform/memory.py`, `api/agent_platform/user_context.py`: reuse owner-bound native records for global/scoped projections; invalidate the whole profile if the source set changes during disclosure; enforce existing consent/revision and equivalent-source review.
- `api/agent_platform/first_party_chat.py`, `api/agent_platform/personal_execution_strategy.py`: resolve a confirmed execution preference for a conservatively matched task; abstain on conflicting scoped evidence. Explicit request overrides, model allowlist, benchmark gates, recovery and approval constraints remain unchanged.
- `web/frontend/src/PersonalMemoryControls.jsx`: show reviewed task-specific profiles and opt-in suggestion scope; no new automatic memory writes.
- `api/tests/test_personal_execution_strategy.py`, `api/tests/test_personal_knowledge.py`: cover scoped confirmation, equivalence, distinct domains, conflict abstention, source-set change and explicit strategy precedence.

No Android parity work, Railway changes, merge or live model execution. The latest MCP probe passed isolated network denial, authenticated GitHub reads with both SDKs and Microsoft Learn; Consensus returned HTTP 401 and unverified OAuth metadata, so specialist acceptance remains blocked. Luna gateway and full personalized scenario acceptance remain required.

## 2026-12-15 — Prioritized personal intelligence, mixed workspaces, MCP handoff and Luna diagnostic

- `api/agent_platform/personal_knowledge.py`: derive explicit task-scoped preference profiles separately from global preferences; preserve original record IDs, contradictions and existing consent.
- `api/agent_platform/user_context.py`: project both profiles from the same owner-bound recall set; recheck exact source content and recall before disclosure.
- `api/tests/test_personal_knowledge.py`: regression coverage for conflicting task preferences, owner isolation, opt-out and temporary-instruction exclusion.
- `web/frontend/src/adaptive-workspace-policy.js`: combine required native panels across mixed recorded result types; extend previews using existing layout editor without modifying saved profiles or response bindings.
- `web/frontend/src/native-mcp-controls.js`, `web/frontend/src/NativeMcpWorkspace.jsx`: stage actual typed cells from complete positional matrix results using existing reviewed cross-tool handoff; never dispatch automatically.
- `web/frontend/scripts/test-workspace-runtime.mjs`: mixed native workspace and typed matrix handoff regression cases.
- `api/tests/test_agent_evaluation.py`: explicit isolated Luna gateway diagnostic with real inference evidence, independent answer and checkpoint artifact readback oracles. No fabricated costs, routing approval or production qualification; existing offline diagnostic remains separate.
- `api/agent_platform/README.md`: operator-only Luna execution instructions and limitations.

No cross-device work, Railway mutation, merge, authorization expansion, inference/retry changes or paid invocation performed. Integrated tests and actual specialist/provider interoperability remain required.

## 2026-12-15 — Explicit integrated candidate change inventory

- `.github/workflows/android-apk.yml`: Run Android compile, emulator and native route/presentation qualification for the adaptive branch; results apply to the tested revision.
- `.github/workflows/mcp-connections.yml`: Include public specialist probe in the isolated MCP security qualification; authentication failures remain visible.
- `android/app/src/androidTest/java/xyz/dragonzpyder/android/NativeMcpReadContractTest.java`: Exercise exact native MCP read/action/continuation and review validation.
- `android/app/src/androidTest/java/xyz/dragonzpyder/android/PersonalMemoryContractTest.java`: Test explicit memory consent, source validation, correction and stale confirmation.
- `android/app/src/androidTest/java/xyz/dragonzpyder/android/ProjectPlanningContractTest.java`: Verify project planning and revision-bound readback.
- `android/app/src/androidTest/java/xyz/dragonzpyder/android/TaskWorkspaceProfilesTest.java`: Test native task-profile choice and preference validation.
- `android/app/src/main/java/xyz/dragonzpyder/android/ApiRoutePolicy.java`: Allow only exact first-party adaptive and memory review routes with the existing native realm boundary.
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`: Use existing authenticated request routes, exact plan/action/memory identities and post-write readback; reconcile upstream recovery/authoring client changes.
- `android/app/src/main/java/xyz/dragonzpyder/android/MainActivity.java`: Expose native project planning, task profiles, MCP action review/continuation, memory controls and explicit learning suggestions.
- `android/app/src/main/java/xyz/dragonzpyder/android/NativeChatView.kt`: Present native task-specific controls, reachable approvals and optional memory suggestions without automatic execution.
- `android/app/src/main/java/xyz/dragonzpyder/android/NativeMcpReadContract.java`: Validate native MCP tool input, exact action schema and reviewed provider response/continuation.
- `android/app/src/main/java/xyz/dragonzpyder/android/PersonalMemoryContract.java`: Validate explicit recall settings, memory records, preference suggestions and consolidated source identities.
- `android/app/src/main/java/xyz/dragonzpyder/android/ProjectPlanningContract.java`: Validate bounded project-plan fields, dependency identifiers and returned revision.
- `android/app/src/main/java/xyz/dragonzpyder/android/TaskWorkspaceProfiles.java`: Validate native adaptive task/workspace preferences.
- `android/tests/ApiRoutePolicyTest.java`: Test route allowlist and cross-realm rejection for new native controls.
- `api/Dockerfile`: Optional local semantic-memory provisioning using reviewed dependencies; no deployed activation is implied.
- `api/agent_platform/evaluation.py`: Compare paired independently verified task outcomes, memory correctness, cost and latency without claiming deployment qualification.
- `api/agent_platform/mcp_actions.py`: Enforce expected schema digest and current account action authority before preparation; preserve integrated recovery and operation bindings.
- `api/agent_platform/mcp_connection_http.py`: Expose bounded native schema/read/action controls through existing authenticated and isolated MCP authority.
- `api/agent_platform/mcp_managed_catalog.py`: Preserve explicit specialist read-only grants and native tool discovery restrictions together with upstream authoring and recovery.
- `api/agent_platform/memory.py`: Owner-scoped persistent memory, correction, explicit consent, source recheck and derived consolidation.
- `api/agent_platform/personal_execution_strategy.py`: Select eligible request-level model only using independently reviewed comparable evidence; no default change without opt-in.
- `api/agent_platform/personal_knowledge.py`: Derive explicit preferences, conflicts and conservative equivalence without destructive memory merging.
- `api/agent_platform/project_planning.py`: Persist owner-scoped project plans and derive transitive priority/deadline attention from explicit relationships.
- `api/agent_platform/user_context.py`: Retrieve bounded consented historical excerpts, project state and relevant approved memory through existing context interfaces.
- `api/requirements-semantic-memory.txt`: Declare optional local embedding dependencies, separate from default model inference.
- `api/tests/mcp_egress_ci_fixture.py`: Permit exact reviewed test destinations in the isolated synthetic MCP security fixture.
- `api/tests/mcp_egress_linux_canary.sh`: Exercise real namespace isolation and reviewed specialist access with existing egress rules.
- `api/tests/test_mcp_adapter.py`: Regression tests for opt-in exact specialist endpoints and fail-closed capability discovery.
- `api/tests/test_memory_database_reuse.py`: Verify reuse of existing personal memory storage and authoritative owner boundaries.
- `api/tests/test_personal_execution_strategy.py`: Validate paired benchmark gating, allowlist, explicit consent and safe default routing.
- `api/tests/test_project_planning_postgres.py`: Test real PostgreSQL project revisions, concurrency, owner isolation and persistent goal attention.
- `web/frontend/src/NativeMcpCenter.jsx`: Expose reviewed native connected-app tools and existing action-review controls.
- `web/frontend/src/NativeMcpWorkspace.jsx`: Render dockable native tool panels and explicit typed handoff without inventing provider grants.
- `web/frontend/src/PersonalMemoryControls.jsx`: Offer explicit account memory control, correction and reviewed preference suggestions.
- `web/frontend/src/ProjectPlanning.jsx`: Edit owner-scoped objectives, priorities, deadlines and dependencies with readback.
- `web/frontend/src/adaptive-workspace-policy.js`: Choose bounded task-native presentation using confirmed preferences and current source/lock constraints.
- `web/frontend/src/cad-box.js`: Author bounded analytic rectangular-prism STEP source and verify supported round-trip geometry.
- `web/frontend/src/extension-table.js`: Stage bounded shared-table changes with exact revision and authorization boundaries.
- `web/frontend/src/native-mcp-controls.js`: Validate native tool schema input and typed result/handoff presentation.
- `web/frontend/src/runtime.jsx`: Retain the integrated runtime while connecting adaptive presentation and persistent workspace controls.
- `web/frontend/src/shared-table-views.js`: Project the same validated shared application draft into records and numeric analysis with confirmed revision writes.
- `web/frontend/src/workspace-controller.js`: Reconcile adaptive workspace behavior with current controller and explicit save/readback contract.

Integrated CI is required at the reconciled revision. The local-model diagnostic failed its acceptance gate and the authenticated scholarly provider remains blocked; neither is certified by these records. No deployment or Railway configuration changes.

## 2026-12-15 — Integrated adaptive guidance and inventory correction

- `api/agent_platform/surfaces/web.py`: retain task-adaptive composition guidance at the initial bound Web surface, not only in the richer schema-discovery tool. Preserve explicit choices and the memory, source and authority boundaries.
- `docs/codebase/FILE_INDEX.md`: restore three missing Android source/test inventory links identified by integrated documentation CI. Verification pending.

## 2026-12-15 — Reconcile adaptive workspace with integrated develop

- `.github/workflows/dragonzpyder-api.yml`, `.github/workflows/mcp-connections.yml`, `android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`, `api/agent_platform/file_skills.py`, `api/agent_platform/first_party_chat.py`, `api/agent_platform/harness.py`, `api/agent_platform/mcp_actions.py`, `api/agent_platform/mcp_managed_catalog.py`, `api/agent_platform/native_workflows.py`, `api/agent_platform/runtime.py`, `api/main.py`, `api/tests/test_native_harness_extensions.py`, `api/tests/test_surface_registry.py`, `docs/codebase/FILE_INDEX.md`, `docs/codebase/IMPLEMENTATION.md`, `web/frontend/src/runtime.jsx`, `web/frontend/src/workspace-controller.js`: three-way reconciliation preserves both parent changes, including combined API test coverage, recovery-authority memory boundary, exact MCP schema fencing, durable write restrictions, and authoring/runtime contracts. Both parents retained; integrated validation required. Prior Android parity limitations and provider qualification gaps are not waived.

## 2026-12-15 — Admin command center integrated qualification

- `api/tests/test_execution_journal_revision.py`: Document observation-time revision, lost acknowledgement and schema initialization regressions.
- `api/tests/test_usage_audit.py`: Document gateway context accounting and owner-scoped deployment evidence regression with disposable PostgreSQL.
- `api/tests/test_harness_product_surface.py`: Compare shared tool names and schemas, not closure identity, and verify independent timezone bindings.
- `web/frontend/tests/admin-usability.spec.js`: Scope duplicate diagnostic labels to the intended inspector region or table without weakening assertions.
- `api/admin_evidence.py`, `api/agent_platform/first_party_chat.py`, `api/agent_platform/harness.py`, `api/agent_platform/hatchet_cron.py`, `api/agent_platform/hatchet_library_events.py`, `api/agent_platform/native_workflows.py`: Reconcile admin and timezone contracts with the merged recovery and bounded harness baseline; preserve callback error allowlist and existing recovery authorization.
- `.github/workflows/dragonzpyder-api.yml`, `api/tests/test_admin_evidence.py`, `docs/codebase/FILE_INDEX.md`: Preserve both test inventories, evidence tests and path inventory through integration.

## 2026-12-15 — Integrated artifact delivery regression fixture

- `api/tests/test_cross_capability_media.py`: Match the real artifact metadata contract by including the filename in the existing delivery-role fixture. Test that wrong-owner and wrong-run requests cannot update delivery roles, and that an internal authoring review candidate cannot be designated final but remains eligible for intermediate classification. The production publication guard is unchanged; no security check is removed. Requalify the combined revision.

## 2026-12-15 — Integrated objective, professional authoring and core harness qualification

Reconcile source heads #404 9c5138c0, #406 392d3106 and #409 ea066f72 on #407; preserve all source commits and unchanged develop. Their exact source revisions independently passed 6/6, 6/6 and 4/4 workflows respectively; this new combined tree requires its own CI.

- `api/agent_platform/mcp_actions.py`: Compose existing Workspace plan and preview fields with foreground recovery scope; retain PDF export reference-only projection and attachment echo redaction for other provider responses.
- `api/agent_platform/mcp_managed_catalog.py`: Pass both trusted authoring stage/read context and recovery scope to existing action admission, without changing grant or approval behavior.
- `api/agent_platform/foreground_recovery.py`: Include authoring plan digest, verification read context and preview run identity in exact recovery matching; first population after creation must retain the original plan digest. Preserve conservative handling of subsequent phases and uncertain writes.
- `api/tests/test_first_party_request_ledger.py`: Cover exact reuse, changed authoring plan requiring review and fresh verification reads after changed context or preview run.
- `.github/workflows/dragonzpyder-api.yml`: Reconcile the objective and core-harness regression inventories; preserve SDK and PostgreSQL qualification.
- `api/agent_platform/artifacts.py`, `api/agent_platform/computer_artifacts.py`, `api/agent_platform/execution_contract.py`, `api/agent_platform/harness.py`, `api/agent_platform/runtime.py`, `api/tests/test_mcp_actions.py`, `docs/codebase/FILE_INDEX.md`: Combine verified nonoverlapping source patches, preserving both objective recovery and authoring/harness changes.

No production merge, migration, deployment or real provider action was performed by this integration. Live authenticated and migration acceptance remain explicit release gates.

## 2026-12-15 — Foreground recovery admission and activation evidence

- `api/agent_platform/computer_admission.py`: Bind foreground process admission to original request and operation digest; persist return evidence and fence unresolved or already-dispatched prior non-read operations.
- `api/agent_platform/computer_run.py`: Bind per-operation Personal process admission before dispatch and persist the returned operation evidence before treating it as returned.
- `api/agent_platform/hatchet_cron.py`: Invoke the supplied foreground activation authorization hook before direct cron creation; leave draft preparation and existing grants in place.
- `api/agent_platform/hatchet_library_events.py`: Invoke the supplied activation authorization hook for event draft creation and exact subscription confirmation, preserving the existing confirmation path.
- `api/agent_platform/migrations/20261126_computer_admission.sql`: Add nullable foreground request, operation, return and effect digest fields and read-only classification to the existing allocation ledger.

Documentation reconciles the existing code on 3e9dd41e; no runtime or migration behavior changed. Fresh exact-head CI and authenticated recovery acceptance remain required.


## 2026-12-14 — Persistent Personal disk and workflow activation recovery

- `api/agent_platform/computer_admission.py`, `api/agent_platform/computer_run.py`: Persist request-linked, signed Personal process return digests; reject ambiguous or repeated mutations while allowing proven read-only operations.
- `api/agent_platform/foreground_recovery.py`: Reopen only the original authenticated Personal filesystem backend; reconcile exact file writes by signed byte readback and reconcile durable finite, cron and event identities against their existing scheduler ledgers.
- `api/agent_platform/first_party_chat.py`: Pin the actual Personal backend and workflow capability; persist immutable root activation claims and exact drafts; restore original workflow authority and project existing scheduler receipts.
- `api/agent_platform/native_workflows.py`, `api/agent_platform/hatchet_cron.py`, `api/agent_platform/hatchet_library_events.py`: Integrate the original activation grant into existing tool adapters, retaining explicit confirmation and original relative scheduling time.
- `api/agent_platform/migrations/20261125_first_party_request_ledger.sql`, `api/agent_platform/migrations/20261126_computer_admission.sql`: Add private request and process reconciliation columns.
- `api/tests/test_first_party_request_ledger.py`, `api/tests/test_first_party_request_ledger_postgres.py`: Exercise disk/backend proof, exact scheduler receipt and root claim isolation.
- `docs/codebase/UNIVERSAL_ARTIFACT_MEDIA_RECOVERY.md`: Document Personal disk and scheduler recovery boundaries.


## 2026-12-14 — Recovery admission ceiling and completion projection

- `api/agent_platform/first_party_chat.py`: Record the initial consent ceiling and narrow it to actual bound capabilities; preserve digest-bound native quality; distinguish completed execution from unverified semantics and scheduling.
- `api/agent_platform/foreground_recovery.py`: Capture current server capability consent before first dispatch.
- `api/tests/test_first_party_request_ledger.py`: Verify digest-bound native quality and reject fabricated semantic verification.
- `docs/codebase/UNIVERSAL_ARTIFACT_MEDIA_RECOVERY.md`: Document completion and admission semantics.


## 2026-12-14 — Recovery connection and native document receipts

- `api/agent_platform/foreground_recovery.py`: Recognize exact prior connection controls after the original account is explicitly authorized; reconcile known external completion receipts without re-dispatch.
- `api/agent_platform/effect_reconciliation.py`: Recover native document and spreadsheet publications from exact encrypted source specifications and matching immutable artifact readback.
- `api/tests/test_first_party_request_ledger.py`: Reject unrelated account expansion during recovery.
- `docs/codebase/UNIVERSAL_ARTIFACT_MEDIA_RECOVERY.md`: Document exact connection and native source proofs.


## 2026-12-14 — Foreground pre-dispatch fence

- `api/agent_platform/first_party_chat.py`: Atomically claim first graph dispatch and recover a server-reserved conversation before its first checkpoint only when no dispatch was possible.
- `api/agent_platform/foreground_recovery.py`: Admit exact never-dispatched recovery proof and check cancellation across all ancestors and the current successor.
- `api/agent_platform/migrations/20261125_first_party_request_ledger.sql`: Add a nullable dispatch fence so old rows remain unknown.
- `api/tests/test_first_party_request_ledger_postgres.py`: Assert one durable successor reservation under concurrent worker wakes.
- `docs/codebase/FILE_INDEX.md`: Index the foreground recovery module.
- `docs/codebase/UNIVERSAL_ARTIFACT_MEDIA_RECOVERY.md`: Document authoritative pre-dispatch recovery.


## 2026-12-14 — Recovery artifact lineage

- `api/agent_platform/artifacts.py`: Allow an exact authenticated recovery successor to read ready artifacts from its verified owner/conversation/ancestry, including intermediate work for reconstruction.
- `api/agent_platform/foreground_recovery.py`: Bind the successor, owner and conversation to the run-local trusted recovery context.
- `api/agent_platform/first_party_chat.py`: Preserve digest-bound native quality receipts and reconcile all bounded final candidates independently of the five selected attachments.
- `api/tests/test_first_party_request_ledger.py`: Cover same-lineage scope and reject foreign owners and successors.
- `docs/codebase/UNIVERSAL_ARTIFACT_MEDIA_RECOVERY.md`: Document recovered input versus final output scope.


## 2026-12-14 — Recovery capability reconciliation

- `api/agent_platform/foreground_recovery.py`: Restore a private server-pinned capability ceiling and same-objective lineage; reconcile exact action identities, native output digests and isolated computer cleanup; wait for explicit approval receipts.
- `api/agent_platform/first_party_chat.py`: Persist actual capability bindings, revalidate live session authority, and bind fresh isolated compute, metered media and scoped MCP to the existing foreground executor.
- `api/agent_platform/mcp_actions.py`: Reconcile encrypted prior action rows under the existing owner mutation lock; reuse exact completed receipts, block uncertain effects and require exact review for changed subsequent writes.
- `api/agent_platform/mcp_managed_catalog.py`: Carry recovery scope into existing action and reviewed read paths.
- `api/agent_platform/media_tools.py`: Enforce ancestry-wide paid media attempt and digest fences, preserving existing quota.
- `api/agent_platform/migrations/20261125_first_party_request_ledger.sql`: Bound automatic successor attempts per root.
- `api/tests/test_first_party_request_ledger.py`: Exercise exact action reuse, changed-argument review, capability ceiling and cleanup wait.
- `api/tests/test_first_party_request_ledger_postgres.py`: Retain original private session lookup through a deterministic successor.
- `docs/codebase/UNIVERSAL_ARTIFACT_MEDIA_RECOVERY.md`: Document capability-specific recovery limits and qualification.

No new scheduler, model retry middleware, or unattended arbitrary effect authority. Persistent personal filesystem replay and unknown external effects remain fenced.


## 2026-12-14 — Authenticated foreground recovery

- `api/agent_platform/foreground_recovery.py`: Reconcile exact checkpoint operations, recheck original browser-session authority, reserve a deterministic successor in the existing ledger, and dispatch restricted foreground work from the private worker.
- `api/agent_platform/first_party_chat.py`: Persist objective admission, isolate approval continuations, retain digest-bound evidence, bind original session reference privately, and restrict unattended capabilities and cancellation.
- `api/agent_platform/artifacts.py`: Bind native authoring quality receipts to published content digests.
- `api/agent_platform/execution_contract.py`: Record exact readback artifact IDs and digests for each explicit requirement.
- `api/agent_platform/mcp_actions.py`: Bind approval readback to its exact originating request.
- `api/agent_platform/migrations/20261125_first_party_request_ledger.sql`: Add private admission and bounded recovery fields without changing the terminal response invariant.
- `api/agent_platform/native_workflows.py`: Add worker-token-protected bounded foreground recovery wake using the existing Hatchet worker.
- `api/agent_platform/worker.py`: Register the opt-in foreground recovery wake.
- `api/tests/test_first_party_request_ledger.py`: Cover recovery proof, stable successor and capability isolation.
- `api/tests/test_first_party_request_ledger_postgres.py`: Cover admission persistence and terminal response invariant.
- `api/tests/test_mcp_actions.py`: Check origin-specific approval and its exact public control projection.
- `docs/codebase/UNIVERSAL_ARTIFACT_MEDIA_RECOVERY.md`: Document recovery scope and remaining qualification.

This default-off increment executes restricted foreground continuation, not arbitrary external effects or computer/media replay. Live worker restart, provider-specific effect verification and exact-head CI remain required.


## 2026-12-13 — Workstation and reliability branch reconciliation

- `api/agent_platform/computer_artifacts.py`: Preserve both newly merged workstation sampled visual review and digest-bound decoded-media publication, exact artifact scopes and bounded structural receipts. A matching review digest does not establish semantic quality.
- `api/agent_platform/harness.py`: Retain both merged workstation review guidance and explicit original objective, attachment and validation instructions.

Reconciled fixed branch heads against the current develop commit without discarding upstream paths. Fresh combined CI is required; CAD/GL tools remain deferred by the merged workstation scope change, not silently enabled.

## 2026-12-13 — Interrupted request objective recovery

- `api/agent_platform/first_party_chat.py`: Attach a bounded private server-owned original objective and ancestry to the exact human checkpoint message. The existing maintenance worker recovers it only from that turn, retains non-intermediate verified files and exact returned video quality receipts matched to stored digests, and strips the private continuation snapshot from status responses. No inference, external action, or permission is replayed by recovery.
- `api/tests/test_first_party_request_ledger.py`: Exercise LangChain message conversion, exact request identity and ancestry, rejection of untrusted or malformed objective metadata, and digest/receipt validation of recovered media.

These changes make interrupted objective evidence more complete, but do not authorize unattended re-execution of unresolved operations. Legacy checkpoints without server-owned objective metadata remain incomplete and are never assigned a fabricated original objective. Exact-head CI and real restart/provider acceptance remain required.

## 2026-12-13 — Required reliability test coverage and path-specific records

- `.github/workflows/dragonzpyder-api.yml`: Install and check FFmpeg/ffprobe before the agent tests, and explicitly run the cross-capability media, binary attachment binding, and dynamic onboarding regression suites. Previously the explicit CI selection omitted these suites.
- `api/agent_platform/mcp_interactive.py`: Carry exact scoped artifact binding descriptors through provider-driven interactive invocation and validate materialized arguments.
- `api/agent_platform/mcp_network_boundary.py`: Preserve the signed binary descriptor in isolated interactive operations without expanding ordinary input bounds.
- `api/agent_platform/media_tools.py`: Resolve prior published artifacts using trusted foreground scope, retaining explicit scheduled and voice grants.
- `api/tests/test_mcp_artifact_binding.py`: Exercise large binary forms, restricted identities and read-only Sent metadata verification without resending.
- `api/tests/test_shared_artifacts_postgres.py`: Exercise real owner/conversation/digest authorization, output discovery and cancellation in PostgreSQL.
- `apps/sandbox_runner/mcp_runner.mjs`: Admit exact pinned signed Workspace binary forms, preserving ordinary and app payload limits.
- `apps/sandbox_runner/tests/mcp_artifact_transport.test.mjs`: Verify acceptance of actual-sized binary forms and rejection of foreign identity, unreviewed policy and ordinary oversized requests.

Head 8199ebed passed API, general CI, scoped sandbox and isolated MCP checks, but failed the documentation gate because grouped path records did not match its one-path-per-line parser. Dedicated new suites were not all run. Fresh exact-head CI remains mandatory.

## 2026-12-13 — Digest-bound video quality and exact historical action receipts

- `api/agent_platform/media_composition.py`: Add an isolated video validation program using fixed container demuxers, source digest before/after decoding, positive decoded frame count, measured duration and a non-silent audio signal check. Extend narration-timed static storyboards to four minutes at 12 fps, retaining wall-clock and storage bounds. No claim of speech recognition or visual synchronization.
- `api/agent_platform/computer_artifacts.py`: Validate video before publication, enforce consistent filename/MIME, compare the validated digest with exported bytes, and retain structural receipts alongside independent storage readback.
- `api/agent_platform/first_party_chat.py`: Pass the trusted quality receipt collector to computer publication; recover digest-matched video validation receipts from settled continuation ancestry and show upper duration bounds correctly.
- `api/agent_platform/execution_contract.py`: Recognize explicit companion-output clauses after a direct creation request; require one exact published video to satisfy decode, non-silent audio when requested, and explicit duration-range obligations. Do not combine passing properties of different drafts.
- `api/agent_platform/mcp_actions.py`, `api/agent_platform/mcp_managed_catalog.py`: Allow exact historical action receipt lookup to rebuild current dynamic discovery only after encrypted record integrity, owner and conversation checks. No redispatch.
- `api/agent_platform/harness.py`: Distinguish decoded audio signal from verified spoken narration/caption quality and retain user requirements.
- `api/tests/test_cross_capability_media.py`: Real FFmpeg positive/negative fixtures for audible, silent, video-only and fake MP4; verify duration range, companion file and exact digest constraints.
- `api/tests/test_mcp_actions.py`: Verify historical receipt recovery, cross-owner/conversation denial before rediscovery and no duplicate mutation.

Local command smoke tests using actual FFmpeg confirmed positive frames and progress for three synthetic files and peak audio -17.7 dB versus -91 dB for silence. These are not exact-head CI, provider acceptance or full semantic QA. Exact-head CI required. Google Gmail MCP get_message provides attachment metadata; as of 2026-12-01, RAW attachment retrieval requires a separate Gmail REST attachment read. No new REST egress or production scopes were authorized.

## 2026-12-13 — Committed artifact continuity and provider-form attachment delivery

- `api/agent_platform/artifacts.py`: Authorize historical generated outputs only with exact owner, current accepted request, same conversation, settled publishing request and committed artifact digest; exclude intermediate assets. Expose bounded metadata without retrieving bytes.
- `api/agent_platform/first_party_chat.py`: Supply trusted foreground conversation scope to artifact, computer, media and MCP resolution, and bounded published metadata to the model independent of history compaction.
- `api/agent_platform/computer_artifacts.py`, `api/agent_platform/media_tools.py`: Carry optional trusted conversation scope through byte resolution while retaining existing explicit workflow/voice grants.
- `api/agent_platform/mcp_artifact_binding.py`: Bind authorized historical IDs; accept exact signed binary operations through pinned Google provider-driven forms while retaining aggregate and wire limits.
- `api/agent_platform/mcp_actions.py`: Materialize bound bytes only for the dispatch leg, retain reference-only approval state, redact echoed bytes, and record bounded exact Gmail Sent metadata readback after completed send. Readback denial or mismatch never reopens a completed mutation.
- `api/agent_platform/mcp_interactive.py`, `api/agent_platform/mcp_network_boundary.py`, `apps/sandbox_runner/mcp_runner.mjs`: Carry and validate the exact binary descriptor and signed connection/capability scope through provider approval legs. No blanket increase to ordinary request bounds.
- `api/agent_platform/mcp_managed_catalog.py`, `api/agent_platform/harness.py`: Explain authorized cross-turn artifact binding and distinguish verified Sent metadata from attachment byte equality and recipient inbox delivery.
- `api/agent_platform/workspace_results.py`: Match exact sent ID, labels, recipients, subject and attachment filename/MIME metadata without exposing those values in verification status.
- `api/tests/test_mcp_artifact_binding.py`, `api/tests/test_shared_artifacts_postgres.py`, `apps/sandbox_runner/tests/mcp_artifact_transport.test.mjs`: Cover large binary provider-form transport, rejected foreign/app scopes, historical artifact authorization, exact sent metadata and read denial without mutation replay.

Prior integrated revision 195cc96 passed all five workflows; all six Google public catalogs and both authenticated GitHub SDK reads passed isolation checks. New changes require exact-head CI and a real authorized Gmail attachment send/readback. Metadata verification does not prove bytes received or inbox delivery. The historical denial reason was not retained. No production deployment or external write was performed in this repair pass.


## 2026-12-13 — Objective reliability integration and precise recovery

- `api/agent_platform/mcp_managed_catalog.py`: Integrate #394's current-account action resolution before describe/prepare. Live metadata cache remains authority-rechecked; current exact schemas still gate dispatch.
- `api/tests/test_dynamic_mcp_onboarding.py`: Integrate cross-turn discovery, external-recipient, unknown-tool and revocation regressions.
- `api/admin_evidence.py`: Integrate #395 independent aggregate gateway coverage when application lookup cannot establish a unique correlation; retain newer develop transport implementation; expose missing advertised action code.
- `api/tests/test_admin_evidence.py`: Cover absent, unavailable and ambiguous application ledger correlation without leaking owner/call IDs.
- `api/observability.py`: Send the reviewed Langfuse ingestion version header.
- `apps/sandbox_runner/trace_export.mjs`: Send the same ingestion version header from the isolated runner.
- `api/agent_platform/first_party_chat.py`: Retain effective objective/selected artifacts through approval resumes; reject superseded continuation requests under the conversation lock; propagate reconciliation requirements from ancestors.
- `api/agent_platform/runtime.py`: Clear only an exact proven pre-dispatch failure after a subsequent observed matching action receipt; retain unresolved/uncertain effects.
- `api/agent_platform/execution_contract.py`: Keep objective status unconfirmed on an external action failure even when artifacts are verified.
- `api/agent_platform/run_telemetry.py`: Include missing advertised action in the closed diagnostic code set.
- `api/tests/test_cross_capability_media.py`: Cover exact matching, unrelated actions, reserved effects and approval ancestry.

Retain newer pinned Google routing implementation from develop rather than reintroducing superseded #395 transport. Original CI: #393 image build and isolation passed but Manim/PyAV encoder failed; #395 authenticated GitHub reads passed both SDKs, public Workspace discovery blocked five services. Latest integrated CI and real authorized attachment send/readback remain required. No production scope expansion or deployment.

## 2026-12-13 — Objective reliability and artifact continuity

- `api/admin_evidence.py`: Project closed failure categories in per-request callback evidence, excluding raw provider content.
- `api/agent_platform/execution_contract.py`: Require a native video artifact for direct video creation rather than treating HTML or audio as fulfillment.
- `api/agent_platform/first_party_chat.py`: Recover final artifacts across authenticated continuation ancestry, preserve original objective and exact routine action identity, and re-read recovered outputs.
- `api/agent_platform/run_telemetry.py`: Retain allowlisted operational failure categories only for trusted tool envelopes.
- `api/agent_platform/runtime.py`: Mark unresolved external action failures incomplete even when discovery succeeded.
- `api/agent_platform/workspace_results.py`: Distinguish local permission and action-policy denial from provider failures.
- `api/tests/test_cross_capability_media.py`: Exercise failed external actions, continuation ancestry, video format and diagnostic redaction.

Initial API and general CI passed; authenticated cross-provider acceptance, automatic recovery and remaining objective/effect reconciliation are outstanding.

## 2026-12-15 — Authoring ledger PostgreSQL regression fix

- `api/agent_platform/workspace_document_review.py`: Explicitly bind the source SHA-256 SQL parameter as text and cast to the ledger column type for insertion, preserving exact artifact identity and receipt predicates. Fixes the real PostgreSQL regression on head a25dd56c; no security checks removed.


## 2026-12-14 — Durable native document repair and integration regression

- `api/agent_platform/artifacts.py`: Reserve internal repair-candidate names, bind staging to a native source and deny final designation of unqualified intermediate candidates. Existing quota and encrypted storage remain in use.
- `api/agent_platform/computer_artifacts.py`: Bind visual requests to source and page identity; stage and qualify large native repair candidates across separately authorized review windows before publishing one immutable final copy.
- `api/agent_platform/workspace_document_review.py`: Reconcile durable page evidence with immutable source and returned media ledger receipts.
- `api/agent_platform/file_skills.py`: Expose continued review and repair procedures without adding grants.
- `api/tests/test_shared_artifacts.py`: Verify staged repair, incomplete coverage and deterministic final publication across runs with mocked storage and renderer transport.
- `api/tests/test_mcp_actions.py`: Exercise actual phased native Docs tool routing with synthetic provider responses; exercise durable page persistence and owner isolation in isolated PostgreSQL CI.
- `docs/workspace-authoring-qualification.md`: Record new staged repair and remaining release gates.

No production migration, merge, deployment, core inference, context or shared retry changes.

## 2026-12-14 — Expanded authoring qualification and defect-specific repairs

- `api/agent_platform/workspace_authoring.py`: Add phased native Docs tables and linear diagrams, page setup, adaptive slide grids and editable process connectors.
- `api/agent_platform/workspace_quality.py`: Verify native table skeletons, exact content, page layout and process connectors.
- `api/agent_platform/mcp_managed_catalog.py`: Guard native table fill behind exact provider skeleton readback.
- `api/agent_platform/workspace_local_formula.py`: Independently calculate bounded cross-sheet formulas, exact lookups, conditional aggregations and common finance functions; reject cycles and unverified semantics.
- `api/agent_platform/artifact_formats.py`: Use the workbook oracle and defect-specific wide-page and slide-reflow repairs.
- `api/agent_platform/workspace_document_review.py`: Track source-bound full-page coverage across authorized runs; choose safe repair strategies.
- `api/agent_platform/office_visual_render.py`: Include exact renderer profile in page evidence.
- `api/agent_platform/file_skills.py`: Include PDF renderer profile and deterministic raster diagnostics.
- `api/agent_platform/computer_artifacts.py`: Persist and resume bounded document review windows without changing grants.
- `api/agent_platform/migrations/20261214_document_visual_pages.sql`: Add isolated authoring page evidence table; migration not applied.
- `api/tests/test_workspace_quality.py`: Exercise table placement, adaptive layouts, defect classification and multi-window review.
- `api/tests/test_shared_artifacts.py`: Exercise expanded workbook formulas, wide repair and slide reflow.
- `docs/workspace-authoring-qualification.md`: Specify supported capabilities, migration and qualification blockers.
- `docs/codebase/FILE_INDEX.md`: Index the new evaluator and authoring ledger.

No merge, deployment, migration application, shared inference, context or retry middleware changes. Exact-head CI and authenticated provider qualification remain mandatory.

## 2026-12-14 — Authoring capability preflight and bounded visual repair

- `api/agent_platform/workspace_authoring.py`, `api/agent_platform/workspace_formula_security.py`, `api/agent_platform/workspace_quality.py`, `api/agent_platform/mcp_managed_catalog.py`: Preflight compiler features, readable geometry and actual provider schemas; strengthen local formula admission.
- `api/agent_platform/artifact_formats.py`, `api/agent_platform/artifacts.py`, `api/agent_platform/file_skills.py`: Preserve absolute/mixed spreadsheet references; independently calculate admitted formulas, reject known calculation failures, expose compact layout repair without changing content.
- `api/agent_platform/office_visual_render.py`, `api/agent_platform/computer_artifacts.py`, `api/agent_platform/workspace_document_review.py`: Source-bound document raster assessment, persisted vision receipts, one safe same-run native repair, candidate re-render and verified version publication. Existing authorization, media budgets and computer grants are unchanged.
- `api/tests/test_workspace_quality.py`, `api/tests/test_shared_artifacts.py`, `api/tests/test_office_visual_render.py`: Cover strict verdict and identity, repair and partial/unknown outcomes, format content preservation, formula errors and real Office rasterization.
- `docs/workspace-authoring-qualification.md`, `docs/codebase/FILE_INDEX.md`: Record scope, exact limitations and qualification gates. No shared inference/context/retry changes; no merge/deployment.

## 2026-12-14 — Everyday authoring primitives and readback

- `api/agent_platform/workspace_authoring.py`: Compile native flat lists, section page breaks, bounded freeform slides, and sheet navigation controls without changing authorization or batch limits.
- `api/agent_platform/workspace_quality.py`: Verify authored lists, explicit page breaks, freeform content and sheet navigation metadata; extend readback masks.
- `api/agent_platform/mcp_managed_catalog.py`: Expose expanded authoring schemas and retain spreadsheet navigation inventory during bounded reads.
- `api/agent_platform/artifact_formats.py`: Generate heading hierarchy, list and section pagination in downloadable PDF/DOCX; permit a named primary XLSX worksheet and read back its actual dimensions.
- `api/agent_platform/artifacts.py`, `api/agent_platform/file_skills.py`: Expose authoring controls in existing tools and reviewed instructions.
- `api/tests/test_workspace_quality.py`, `api/tests/test_shared_artifacts.py`: Add native request/readback fixtures and real downloadable format regression cases.
- `docs/workspace-authoring-qualification.md`: Record feature scope and remaining qualification gates.

## 2026-12-14 — Native Google PDF review export

- `api/agent_platform/workspace_pdf_preview.py`: Verify exact Drive identity, PDF MIME, base64 bounds and readback; store a same-run intermediate artifact without forwarding binary content to inference.
- `api/agent_platform/artifacts.py`: Atomically mark internal PDF previews as intermediate and suppress automatic library generation events for them.
- `api/agent_platform/mcp_actions.py`: Bind preview run identity to the exact authorized Drive read and persist compact preview metadata through provider approval.
- `api/agent_platform/mcp_managed_catalog.py`: Expose bounded native PDF preview export using the reviewed Drive read grant and ordinary provider approval path.
- `api/tests/test_workspace_quality.py`: Exercise strict PDF preview identity, MIME and transport limits.

## 2026-12-14 — Professional Workspace templates and isolated rendering

- `.github/workflows/mcp-connections.yml`: Run native Workspace regression tests and trigger on structured authoring and template changes.
- `.github/workflows/scoped-sandbox-runner.yml`: Run credential-free actual Office conversion fixtures and active-content rejection tests.
- `api/agent_platform/artifact_formats.py`: Apply versioned design profiles to native PDF, DOCX, XLSX and PPTX; use editable styles, covers, page fields and table palettes.
- `api/agent_platform/artifacts.py`: Advertise optional built-in templates while preserving the existing authenticated artifact publication path.
- `api/agent_platform/computer_artifacts.py`: Add source-bound Office rendering and optional image hash verification using the existing authorized computer and vision operations.
- `api/agent_platform/document_templates.py`: Define versioned server-owned professional template profiles and authoring skill discovery without accepting executable template paths.
- `api/agent_platform/file_skills.py`: Expose built-in template IDs and source-bound final-page review procedures to the authoring agent.
- `api/agent_platform/mcp_actions.py`: Persist immutable Workspace plan fingerprints, stable batch identities and phase-specific readback contexts.
- `api/agent_platform/mcp_managed_catalog.py`: Compile and validate native Workspace plans, retain resource IDs, read back exact content and never replay uncertain writes.
- `api/agent_platform/office_visual_render.py`: Preflight Office packages in the isolated task environment and render bounded actual pages with a fresh LibreOffice profile.
- `api/agent_platform/workspace_authoring.py`: Generate native styled Workspace content, charts and cards; enforce ordered batch bounds and structured formula admission.
- `api/agent_platform/workspace_cell_checks.py`: Compare expected numeric values and formula identities with provider-calculated cells without evaluating remote expressions.
- `api/agent_platform/workspace_forecast.py`: Build an editable scenario forecast with an independent numerical recurrence and dashboard assertions.
- `api/agent_platform/workspace_formula_security.py`: Restrict structured spreadsheet formulas to approved local functions and distinguish literal strings from formulas.
- `api/agent_platform/workspace_quality.py`: Validate native structures, planned content, bounded readbacks, formula errors and slide geometry without claiming pixel approval.
- `api/tests/test_mcp_actions.py`: Exercise exact plan and ordered-stage receipt fencing with an isolated PostgreSQL fixture.
- `api/tests/test_office_visual_render.py`: Exercise hostile-package rejection and actual DOCX/XLSX/PPTX raster conversion using trusted offline fixtures.
- `api/tests/test_shared_artifacts.py`: Test professional built-in templates, cover styling, page fields and native Workspace layout requests.
- `api/tests/test_workspace_quality.py`: Exercise structural validation, provider resource envelopes, calculation assertions and structured formula safety.
- `apps/sandbox_runner/Dockerfile.namespace`: Install LibreOffice Writer, Calc and Impress plus fallback fonts in the network-isolated computer image.

## 2026-12-13 — Native Workspace authoring, readback and recovery

- `api/agent_platform/workspace_authoring.py`, `api/agent_platform/workspace_forecast.py`: Compile structured Docs, Sheets and Slides authoring plans; bound ordered provider batches and freeze the exact plan digest; deterministic SaaS scenario template and independent calculation oracle.
- `api/agent_platform/workspace_quality.py`, `api/agent_platform/workspace_cell_checks.py`: Inspect native structures, compare planned content and independently specified expected cell values, detect calculation errors and out-of-page elements; bounded spreadsheet readback.
- `api/agent_platform/mcp_managed_catalog.py`, `api/agent_platform/mcp_actions.py`: Retain known file identities and completed stages, separate partial and final verification reads, use exact stage receipts and do not replay uncertain writes; existing-file verification.
- `api/tests/test_workspace_quality.py`, `api/tests/test_mcp_actions.py`, `.github/workflows/mcp-connections.yml`: Regression and persistent ledger tests in CI.
- `docs/workspace-authoring-qualification.md`: Production regression evidence and remaining authenticated/visual/effect qualification gates.

## 2026-12-15 — Core harness CI collection and fixture correction

- `.github/workflows/dragonzpyder-api.yml`: Invoke the new SDK suite with `python -m pytest` from `api/` so the module search path includes the package, without omitting any regression tests.
- `api/tests/test_core_harness_reliability.py`: Use the repository's short inert mock SDK credential convention, retaining the local mock HTTP transport. No secret scanner change and no real credential. Fresh CI is required.

## 2026-12-15 — Core harness qualification and dependency-wave recovery

- `api/agent_platform/gateway_client.py`: Attribute summary invocations to trusted upstream runtime metadata or the server-owned summarizer adapter; do not interpret user imitation as an internal summary. Log structural sizes by role/schema only, not payloads. Exercise actual SDK tool binding and upstream summary adapter.
- `api/agent_platform/progress_guard.py`: Read exact successful active-turn evidence from trusted injected ToolRuntime checkpoint state after graph reconstruction; never look up another turn/thread or replace failed/uncertain evidence with a projection.
- `api/agent_platform/orchestration.py`: Extend the existing bounded LangGraph Send graph with validated optional dependencies, deterministic ready waves, failure propagation and checkpoint support for trusted read/virtual investigations. No second scheduler or new external-action authority.
- `api/agent_platform/runtime.py`: Preserve existing atomic paid-parent and staging gates; pass bounded unverified prerequisite reports to the existing child runner. Fail explicitly rather than silently discard over-budget prerequisite context.
- `api/tests/test_core_harness_reliability.py`: Add real SDK tool calls, summary attribution/impersonation regression, exact receipt scope and integrated oversized-history Deep Agents virtual draft creation/readback with mocked HTTP only.
- `api/tests/test_orchestration.py`: Assert measured concurrent independent waves, prerequisite completion ordering, blocked dependents and cyclic/unknown dependency rejection.
- `api/tests/test_core_harness_reliability_postgres.py`: Exercise real PostgreSQL saver restart with a fresh graph and empty receipt cache; verify active receipt paging, thread isolation and dependency-wave resume without redispatching completed tracks.
- `.github/workflows/dragonzpyder-api.yml`: Explicitly include the new SDK/long-objective and PostgreSQL suites in the existing CI jobs and record the installed SDK versions.

The original deployed backend is 50cfe744; retained Railway deployment build logs show healthcheck completion but not exact installed dependency versions or the historical caller stack. Tests are authored and wired, not yet demonstrated passing. The dependency graph remains subject to existing internal/staging admission; ordinary foreground task delegation and #404 objective-ancestry recovery still need combined qualification with #407. No production deployment, live provider spending, scheduler replacement or permission widening.


## 2026-12-15 — Bounded core harness inference and context recovery

- `api/agent_platform/gateway_context.py`: Reuse the canonical gateway validator for local payload preflight; partition recognized summary history without dropping characters, bound rolling requests and preserve configured output ceilings.
- `api/agent_platform/gateway_client.py`: Use the same authenticated ChatOpenAI gateway client for supervisor, specialist and upstream summary invocations; split the recognized oversized summary envelope, with no tools in repair calls and no raw content in diagnostics.
- `api/agent_platform/runtime.py`: Bind the shared preflight client on the existing gateway route without changing provider credentials, authority or parent-job admission.
- `api/agent_platform/execution_contract.py`: Classify deterministic local request rejection separately from transient provider failure; do not retry unchanged invalid requests through the harness.
- `api/agent_platform/harness.py`: Configure earlier existing Deep Agents summary middleware for gateway models, reuse bounded output-repair budgets for one following invocation, and give existing specialists scoped dependency-aware handoffs. No new scheduler, permissions or parallel spending authority.
- `api/agent_platform/progress_guard.py`: Retain exact graph-local compacted receipts within the existing cache bound; compact medium and individually oversized successful receipts without modifying original checkpoints or failed/uncertain control messages.
- `api/tests/test_core_harness_reliability.py`: Synthetic 556,615-character regression, Unicode byte accounting, sync/async SDK mock transport, no unchanged invalid dispatch, middleware construction, receipt paging and bounded output-repair budget tests.

Observed production failure: three HTTP 413 rejections of one 556,615-character user-role message against a 256,000-character limit. The shape is consistent with upstream standalone summarization, but the exact originating stack frame is not retained in the inspected edge trace. The new client defends that boundary without asserting the historical producer is proven. Full SDK/graph CI, cross-run checkpoint resume, authenticated long-objective acceptance and measured dependency execution remain pending. No live inference or deployment was performed.

## 2026-12-14 — Reconcile independent admin diagnostics with runtime producers

- `api/admin_evidence.py`: Read the exact reviewed callback `error_code` enum emitted by #404, across chat/uncertain chat/workflow/terminal workflow receipts. Add request-scoped unresolved and failed callback observations and bounded cross-request failure groups. The grouped callbacks are not unique incidents, and unknown codes are not exposed.
- `api/usage_ledger.py`: Extend the existing metered gateway usage ledger with nullable numeric normalized-JSON envelope bytes by message role, tool-definition array, remainder, configured output reservation, and observing API revision. Exact compact-JSON byte partition, not network wire size or per-source token attribution; provider token totals remain separate. No payload escrow decryption or changes to inference, context, retry decisions or authorization.
- `api/admin_evidence.py`, `api/agent_platform/surfaces/admin.py`, `web/frontend/src/admin.jsx`: Owner-derived request/gateway-call correlation, focused failure and context reads, recorded scope lifecycle, gateway invocation revisions, bounded cross-source failure search and pauseable error refresh.
- `api/admin_metrics.py`: Match existing full pseudonymous MCP operation keys to sampled current reviewed provider connections internally; return only provider aggregates and unmatched/truncated coverage. Describe observations can be cached; this is not remote live tool enumeration. The public per-connection history retains shortened references.
- `api/tests/test_admin_evidence.py`, `api/tests/test_usage_audit.py`, `web/frontend/tests/admin-usability.spec.js`, `.github/workflows/dragonzpyder-api.yml`: Add producer-shape, owner isolation, Unicode/context byte conservation, database readback, provider-key privacy, filter and display regressions; register usage tests in disposable PostgreSQL CI.

Qualification: the extracted committed numeric context helper and its unit test body were reproduced with matching fingerprints and passed locally (1 test). Full repository checkout, database/browser tests, and latest-head CI remain unverified. #409 currently logs structural context counts and retry boundary events, but local preflight-only rejections, semantic context source/token attribution, compaction IDs, and exact retry lineage must be emitted by the core owner. No inference/compaction/retry middleware edit, merge or deployment in this pass.


## 2026-12-14 — Harden diagnostic evidence and qualify execution revision persistence

- `api/agent_platform/execution_journal.py`: Add backward-compatible nullable deployment SHA and UUID fields to the existing append-only journal; freeze process identity at scope admission, preserve it across lost acknowledgments, and migrate existing schema with bounded lock timeout.
- `api/admin_records.py`: Reuse the deployment identity validator.
- `api/admin_evidence.py`: Project journal revisions even on historical schemas, cap each diagnostic array scan, and exclude explicitly uncertain/approval/authorization-gated tool returns from returned-call counts.
- `web/frontend/src/admin.jsx`, `api/agent_platform/surfaces/admin.py`: Expose journal scope revision records in the existing request inspector and focused assistant read.
- `api/tests/test_admin_evidence.py`, `api/tests/test_execution_journal_revision.py`, `.github/workflows/dragonzpyder-api.yml`: Add readback, migration, outcome and dependency-light regression coverage.

Local qualification: Python compilation and 11 focused tests passed against a byte-for-byte Git blob `5336ff64bcee2d4b41993280d3ce1019b37883af` of the journal module using simulated storage; real PostgreSQL, browser, authenticated staging, and full exact-head CI remain required. Revision metadata is process-reported, not independent image attestation. No inference/context/retry policy changes and no merge/deployment.


## 2026-12-14 — Scoped administrator execution diagnostic inspector

- `api/admin_evidence.py`: Read optional typed diagnostic arrays from the existing execution_telemetry receipts of completed chat, uncertain chat, regular workflow phases and terminal workflow phases. Keep request uniqueness and owner/conversation fences. Project reviewed enums, bounded integers and opaque identifiers only; report omitted/absent coverage. Expose the existing root tool outcome separately from transport status.
- `api/admin_records.py`, `api/main.py`, `web/main.py`: Extend the existing administrator HTTP journal and authenticated ingestion with observation-time Railway commit SHA/deployment UUID. API uses its own environment, Web uses its server environment; legacy records remain unknown. Invalid identity metadata is discarded. Existing authentication and error-journal scope are unchanged. Historical request/worker/image identity requires runtime receipt producers; HTTP error journal identity does not prove which instance handled an earlier request.
- `web/frontend/src/admin.jsx`: Request diagnostic category inspector, receipt coverage, termination codes and observed token totals, and unlinked retry/fallback boundary evidence.
- `api/agent_platform/surfaces/admin.py`: Focused diagnostic category read through the existing protected evidence tool, limiting model-visible rows without changing inference or runtime retry policy.
- `api/tests/test_admin_evidence.py`, `web/frontend/tests/admin-usability.spec.js`: Add database, privacy, ambiguous request, mixed revision, assistant and browser regression fixtures.

### Additive receipt interface for separately owned runtime instrumentation

Optional arrays in existing `execution_telemetry`, with up to 256 retained entries per category. Each item is server-generated and contains a sequence. The admin API accepts only fixed enumerations, bounded non-negative integer metrics and fixed-format IDs; never copy provider messages, user content, tool inputs or outputs into the receipt. Missing fields and legacy data are unknown. The following field names are the consumer-side proposed contract; runtime owners must reconcile producers before integrated acceptance.

| Array | Projected fields |
| --- | --- |
| tool_failure_details | call_sequence, tool_family, stage, reason_code, http_status, effect_certainty |
| termination_details | reason_code, source, phase, limit, consumed, configured, outstanding_calls, effect_certainty |
| context_attribution | model_call_sequence, component, bytes, tokens, context_limit, reserved_output_tokens, measurement |
| retry_history | operation_id (opaque 32 lowercase hex), attempt, parent_attempt, backoff_ms, offset_ms, kind, outcome, reason_code, effect_certainty |
| deployed_revisions | service, commit_sha (40 lowercase hex), image_digest (sha256: + 64 hex), deployment_id (UUID), environment |

Allowed values are in the read-only projection definitions. Context components must be non-overlapping and measurement must distinguish exact/estimated/unavailable. Existing provider boundary callbacks are not linked retry attempts. Neither an external action's success nor a root cause may be inferred from absence, transport return, or a Git SHA. Producers must attach trusted revision and effect metadata, not use arbitrary error strings. The admin changes do not implement inference/context/retry middleware or worker lifecycle instrumentation. Qualification requires the exact PR head CI, disposable PostgreSQL fixtures, browser suite and authenticated integrated producer acceptance; local checkout is blocked by DNS. No merge or deployment.


## 2026-12-14 — Expose existing sanitized termination and callback token evidence

- `api/admin_evidence.py`: Project reviewed termination codes and bounded callback token totals/completeness for regular and failed chat/workflow receipts; unknown codes become `other`, missing fields remain null.
- `api/tests/test_admin_evidence.py`: Exercise known and malicious reason values, missing numeric evidence, and terminal workflow projection.

Qualification pending. These are existing callback observations, not full termination root-cause capture, context-source attribution, retry lineage or deployed-revision tracking.

## 2026-12-14 — Preserve sanitized error visibility when the admin journal is unavailable

- `api/admin_records.py`: Separate validation and structured log emission from database persistence.
- `api/main.py`: Emit the allowlisted fallback event when journal initialization failed; do not write to an unavailable journal or recursively journal the internal ingestion endpoint.
- `api/tests/test_admin_evidence.py`: Cover unavailable storage, privacy of request paths/payloads, successful responses, and recursion exclusion.

Qualification pending. This fallback remains service-log evidence, not a claim that an incident was persisted in the admin database.

## 2026-12-14 — Admin command-center qualification and clock scope repair

- `.github/workflows/dragonzpyder-api.yml`: Include admin evidence and surface qualification in existing API jobs.
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`: Propagate device IANA timezone.
- `api/admin_evidence.py`: Expose bounded read-only investigation projections.
- `api/admin_metrics.py`: Bounded token attribution and MCP inventory; preserves unavailable data.
- `api/admin_records.py`: Sanitized HTTP error journal and actor-scoped investigation archive.
- `api/agent_platform/admin_assistant.py`: Metered read-only administrator investigations and evidence receipts.
- `api/agent_platform/client_clock.py`: Validated device timezone and deterministic local-to-UTC resolution.
- `api/agent_platform/surfaces/admin.py`: Privileged admin-only read capability binding and bounded evidence.
- `api/agent_platform/first_party_chat.py`: Move validated optional timezone into the actual chat execution scope; preserve ledger reservation and legacy/mock request behavior.
- `api/agent_platform/harness.py`: Supply validated clock guidance to the harness.
- `api/agent_platform/hatchet_cron.py`: Carry timezone context without changing fixed UTC recurrence.
- `api/agent_platform/hatchet_library_events.py`: Carry timezone context into event workflows.
- `api/agent_platform/native_workflows.py`: Retain timezone context for durable execution.
- `api/agent_platform/surfaces/__init__.py`: Register separately authorized admin surface.
- `api/main.py`: Expose protected admin endpoints and sanitized HTTP journaling.
- `api/tests/test_admin_evidence.py`: Cover bounded evidence, attribution, archive and local clock.
- `api/tests/test_surface_registry.py`: Initialize the API module path before imports, consistent with standalone API tests; retain all admin authorization assertions.
- `web/frontend/playwright.config.mjs`: Include admin usability qualification.
- `web/frontend/src/admin.css`: Style admin command-center navigation and evidence.
- `web/frontend/src/admin.jsx`: Render admin metrics, investigations, errors and MCP inventory.
- `web/frontend/src/openrouter-voice.js`: Transmit device timezone in voice requests.
- `web/frontend/src/runtime.jsx`: Transmit device timezone in text requests.
- `web/frontend/src/workspace-controller.js`: Preserve client timezone in Workspace transport.
- `web/frontend/tests/admin-usability.spec.js`: Admin command-center usability and authorization regressions.
- `web/main.py`: Protect admin proxy and journal sanitized errors.
- `web/tests/test_admin_protection.py`: Retain privileged access and proxy protection tests.

Exact-head CI and authenticated acceptance remain required; no live deployment, permission expansion, or claims of complete observability.

## 2026-12-13 — Scope reduction approved for workstation rollout

- `apps/sandbox_runner/Dockerfile.namespace`: Exclude Blender and ManimGL until qualified; retain Manim Community, TeX, OpenSCAD and FreeCAD.
- `.github/workflows/cpu-workstation.yml`: Qualify only the supported image and ordinary memory profile; retain all isolation and supported workload gates.
- `apps/sandbox_runner/workstation_extended_qualification.mjs`: Remove deferred applications from required probes, assert original resource limits and explicitly log deferral.
- `apps/sandbox_runner/namespace_backend.mjs`: Remove the experimental enlarged memory profile and ManimGL mount; retain ordinary trusted namespace configuration.
- `apps/sandbox_runner/namespace_guest.py`: Restore original 1 GiB address-space hard limit.
- `apps/sandbox_runner/namespace_backend.test.mjs`: Remove only tests for the deferred resource profile.
- `api/agent_platform/computer_capabilities.py`: Advertise only retained engines; explicitly disclose deferral.
- `apps/sandbox_runner/README.md`: Document narrowed rollout and unchanged isolation requirements.

Previous exact-head qualification passed every retained workload. Blender failed file-size limits and ManimGL failed graphics context creation; neither is claimed qualified. Fresh CI and live deployment evidence remain required.


## 2026-12-13 — Headless EGL and Blender failure isolation

- `apps/sandbox_runner/Dockerfile.namespace`: Patch only the reviewed pinned ManimGL camera's default standalone context to explicitly select EGL, using the documented ModernGL headless backend. No X server or network fallback.
- `apps/sandbox_runner/workstation_extended_qualification.mjs`: Independently exercise the EGL context, Blender version and startup, and compressed native Blender save/reopen with an eight-vertex mesh assertion. Retain all prior probes and report bounded more complete diagnostic output on failure.

Head 15c5160d passed the expanded resource profile checks and five other workflows, but failed the workstation image qualification on Blender SIGXFSZ and ManimGL's default standalone context creation. The actual Blender source of the file-size signal remains unknown. The compressed-save path is a candidate repair, not established success. No sandbox resource or syscall policy change in this increment. Re-run the real image gate.

## 2026-12-13 — Bounded native CAD/GL workstation qualification

- `apps/sandbox_runner/namespace_backend.mjs`: Permit the fixed opt-in CAD/GL virtual address-space profile only on an operator-enabled service with a verified finite 2–4 GiB aggregate cgroup memory cap and single-session configuration. Keep the normal 1 GiB profile.
- `apps/sandbox_runner/namespace_guest.py`: Set 3 GiB virtual address space only when selected by the trusted launcher. Retain hard process, file, core, CPU limits and namespace cleanup.
- `apps/sandbox_runner/computer_tool.py`: Default bounded native allocator/graphics threads, noninteractive matplotlib and disabled Python bytecode writes; no capability/network expansion.
- `.github/workflows/cpu-workstation.yml`: Qualify the expanded profile within a real 2 GiB aggregate memory cap, no additional swap and two CPUs.
- `apps/sandbox_runner/workstation_extended_qualification.mjs`: Check exact hard limits inside the guest before retained CAD/ManimGL/long-command probes.
- `apps/sandbox_runner/namespace_backend.test.mjs`: Verify fail-closed profile selection, no model parameter or additional mounts.
- `apps/sandbox_runner/README.md`: Record opt-in contract and qualification limitations.

Exact-head 16fa4165 passed Manim Community Cairo, TeX and MP4 decode, wheelhouse, OpenSCAD, FreeCAD and 65/125-second commands. Blender failed with a file-size signal and ManimGL failed with MemoryError. Larger virtual mappings and reduced allocator/thread overhead are candidate repairs, not proven fixes. The new exact-head image and all tests must pass; no production configuration changed.

## 2026-12-13 — Constrained workstation encoder repair

- `apps/sandbox_runner/Dockerfile.namespace`: Set the reviewed Manim 0.19 PyAV video encoder thread count to one at image build, with an exact source anchor; avoid automatic encoder thread pressure under the existing sandbox limits.
- `apps/sandbox_runner/workstation_qualification.mjs`: Assert unchanged address-space and process limits and the installed encoder configuration before actual TeX scene render and MP4 decode.

Previous exact-head image build, dependency checks and namespace isolation passed; video encoder open failed. Automatic codec threading is a candidate cause, not yet proven. Real image rebuild and complete workstation qualification remain mandatory.

## CPU workstation reconciliation (2026-12-13)

- `.github/workflows/cpu-workstation.yml`: Build exact CPU workstation image and run credential-free media, runner and namespace qualification.
- `api/agent_platform/computer.py`: Carry explicit signed durable command grants and isolated workspace selection in one valid allocation payload.
- `api/agent_platform/computer_artifacts.py`: Review video frames and audio signals; bind review evidence to published bytes while retaining effect receipts.
- `api/agent_platform/computer_capabilities.py`: Describe verified-at-runtime CPU application inventory, offline wheels and output checks.
- `api/agent_platform/computer_run.py`: Enforce trusted command deadline budgets and retain default foreground bounds.
- `api/agent_platform/harness.py`: Guide task-specific rendered artifact inspection and correction without unverified quality claims.
- `api/agent_platform/native_workflows.py`: Bound longer authorized compute phases and separately schedule continuation while preserving checkpoint recovery.
- `api/agent_platform/video_review.py`: Sample decoded video frames and bounded audio diagnostics with exact source digest and restricted demuxers.
- `api/tests/test_native_harness_extensions.py`: Exercise long-compute grant policy and real media diagnostics with synthetic fixtures.
- `api/tests/test_workstation_video_review.py`: Test low frame rates, mismatched audio duration and rejection of disguised playlists.
- `apps/sandbox_runner/Dockerfile.namespace`: Build CPU-only scientific, animation and CAD tooling with reviewed offline wheel cache.
- `apps/sandbox_runner/computer_tool.py`: Support bounded longer namespace execution without widening legacy VM limits.
- `apps/sandbox_runner/namespace_backend.mjs`: Select per-session long-command authorization, mount reviewed runtime assets read-only and preserve disk separation.
- `apps/sandbox_runner/namespace_guest.py`: Apply bounded command watchdog and CPU allowance while preserving private guest isolation.
- `apps/sandbox_runner/namespace_launch.py`: Extend the fixed host launcher watchdog bound for authorized long computation.
- `apps/sandbox_runner/scope.mjs`: Validate signed long-command allocation requests and preserve explicit snapshot filesystem selection.
- `apps/sandbox_runner/scope.test.mjs`: Verify long commands are denied by default and bounded when explicitly authorized.
- `apps/sandbox_runner/workstation_extended_qualification.mjs`: Exercise CAD, ManimGL, offline packages and multi-minute execution in a synthetic namespace.
- `apps/sandbox_runner/workstation_qualification.mjs`: Verify CPU package imports, Cairo math rendering, LaTeX and decode inside a synthetic namespace.
- `.github/workflows/cpu-workstation.yml`: Qualify private procfs mounts on the disposable offline CI host; retain actual isolation and software gates.
- `apps/sandbox_runner/namespace_backend.mjs`: Record bounded stderr only for the fixed credential-free startup probe, without exposing production workload output.
## 2026-12-15 — PI01 / PI06 Android learning and approval accessibility

- `android/app/src/main/java/xyz/dragonzpyder/android/NativeChatView.kt`, `MainActivity.java`: show first-party Approvals in the native drawer, not only the legacy identity realm. Add a dismissible inline preference suggestion after a completed eligible user turn, with separate explicit confirmation; bind to current conversation, native session and view epoch, drop stale callbacks, never auto-save or replay. Show non-destructive consolidated knowledge alongside editable source memories.
- `android/app/src/main/java/xyz/dragonzpyder/android/PersonalMemoryContract.java`, `DragonApi.java`, `ApiRoutePolicy.java`: validate exact suggestion source, consent revision, candidate category/value, mutation and readback receipts, consolidation provenance and active sources. Only call the existing authenticated suggestion/confirmation routes; no cross-realm fallback.
- `android/tests/ApiRoutePolicyTest.java`, `android/app/src/androidTest/java/xyz/dragonzpyder/android/PersonalMemoryContractTest.java`: route isolation and stale suggestion, disabled source, wrong equivalence and exact confirmation regressions. Prior Android native action and continuation instrumentation passed; this revision requires a new run.

## 2026-12-15 — PI01 full-capacity retrieval quality repair

- `api/agent_platform/semantic_memory.py`: the real E5 full-capacity test exposed the preexisting piano/instrument paraphrase miss (prior measured cosine .7848). Retain the primary threshold and ambiguity gate; allow one uniquely separated fallback neighbor only above .78 absolute similarity with at least .045 relative margin, and never when lexical evidence or fewer than two neighbors exists. No change to time/character budget, privacy, persistence or authorization.
- `api/tests/test_semantic_memory.py`: preserve the failed old-source and unrelated-negative cases, add precise weak/ambiguous/single-neighbor rejection tests and report actual full-capacity target/distractor similarities. Revised real-model qualification pending.

## 2026-12-15 — PI04 authenticated scholarly specialist onboarding

- `api/agent_platform/mcp_connections.py`: add optional operator-reviewed Consensus OAuth configuration (`DRAGONZPYDER_CONSENSUS_OAUTH_JSON`) with the official resource endpoint and exact foreground search grant. Issuer, scopes and registration must be reviewed, not guessed. Use existing PKCE, encrypted account store and live grant checks; deny all dynamic actions, scheduled reads, primitive grants and automatic write consent.
- `api/agent_platform/mcp_actions.py`, `api/agent_platform/mcp_connection_http.py`, `api/agent_platform/mcp_managed_catalog.py`: preserve search-only policy across native and chat discovery, preparation and execution. Do not expose unknown scholarly tools as actions.
- `api/agent_platform/mcp_adapter.py`: reject conflicting anonymous and authenticated presets instead of silently choosing one.
- `api/tests/test_mcp_connections.py`: regression coverage for exact endpoint, reviewed search, no write/schedule and mutually exclusive modes. Offline issuer is synthetic; not provider qualification.
- `api/tests/mcp_egress_authenticated_ci.py`: when anonymous initialization fails, probe only official same-origin protected-resource metadata and print validated public issuer/scope fields. No issuer navigation, authorization, API keys, new provider calls or production configuration changes. Preserve failed scholarly execution gate until actual authenticated read qualifies.

## 2026-12-15 — PI03 / PI08 real local generative-agent comparison

- `api/tests/test_agent_evaluation.py`: add opt-in actual offline Qwen 0.5B/1.5B inference using the canonical Deep Agents/LangGraph harness, paired synthetic arithmetic, extraction and virtual-artifact objectives, independent content/readback oracles, exact revisions, measured wall times and bounded tool/model calls. Local CPU adapter is test-only and does not touch gateway routing, middleware, hosted credentials or user data. No inferred memory correctness, hosted cost, deployment qualification or routing profile eligibility.
- `.github/workflows/dragonzpyder-api.yml`: dedicated local generative comparison job downloads only two pinned safetensors/tokenizer snapshots, runs offline and prints per-case and paired evidence. Actual results pending; this diagnostic is not the required 30-case production model profile or end-to-end deployed qualification.

## 2026-12-15 — PI01 / PI02 / PI05 longitudinal qualification and deeper retrieval

- `api/agent_platform/semantic_memory.py`: expand local semantic retrieval from 64 to the full 200-record native store when the unchanged 48k character and five-second limits permit; age-stratified candidate selection prevents long recent entries consuming the entire bounded sample. Exact lexical and recall-consent rules remain intact; no new persistence or inference transport.
- `api/tests/test_semantic_memory.py`: exercise age-stratified selection and actual pinned-model retrieval at full capacity, with stored-only exclusion; record measured latency and fail if the known old fact is missed. CI pending.
- `api/tests/test_personal_knowledge.py`: real disposable PostgreSQL multi-connection lifecycle for saved-memory equivalence, conflicts, owner isolation, stale edit fencing, consent revocation, deletion and reconnection. Event publishing is deliberately disabled in this fixture; production event delivery is not asserted.
- `api/agent_platform/project_planning.py`, `api/tests/test_project_planning.py`, `api/tests/test_project_planning_postgres.py`: propagate dependent-goal deadlines through existing transitive prerequisite relationships for attention ordering, never fabricate a prerequisite's own date. Test real persistent reopening, cross-owner isolation and due-date ranking.
- `.github/workflows/dragonzpyder-api.yml`: run longitudinal memory lifecycle against disposable PostgreSQL. No deployed configuration or Railway changes. All new qualification pending.

## 2026-12-15 — PI06/PI07 native Android action review

- `android/app/src/main/java/xyz/dragonzpyder/android/NativeMcpReadContract.java`, `DragonApi.java`, `MainActivity.java`, `ApiRoutePolicy.java`: expand the first-party native tool browser to reviewed and dynamic-review actions. Use the existing server prepare/approve/cancel routes; show the exact server-side arguments, scopes and expiry, require independent explicit confirmation, bind reads and decisions to the active native session, re-read and compare approval identity/digest/arguments before dispatch, never replay an uncertain action, and distinguish provider response from verified external effect. Pending provider continuation questions can be rejected on Android but answering still requires Web. No legacy fallback, new authority, scheduled actions or production flags.
- `android/tests/ApiRoutePolicyTest.java`, `android/app/src/androidTest/java/xyz/dragonzpyder/android/NativeMcpReadContractTest.java`: add route isolation, changed review, unanswered continuation, wrong account and cancellation receipt checks. Android build/instrumentation qualification pending.

## 2026-12-15 — PI04 engineering specialist qualification

- `api/agent_platform/mcp_adapter.py`, `api/tests/test_mcp_adapter.py`: add separately opted-in official Microsoft Learn public MCP documentation and code sample tools using the existing reviewed modern broker, exact host and allowlist, no credentials, writes or implicit scheduling. Official endpoint/tool reference: https://learn.microsoft.com/en-us/training/support/mcp-developer-reference.
- `api/tests/mcp_egress_authenticated_ci.py`, `api/tests/mcp_egress_ci_fixture.py`, `api/tests/mcp_egress_linux_canary.sh`: exercise actual live schema and engineering read through the isolated relay with an independent documentation-content check and denied unreviewed capability. Preserve both provider outcomes and the existing failed scholarly qualification; no bypass or production configuration changes. CI pending.

## 2026-12-15 — PI06 reviewed visual reference

- `.github/workflows/web.yml`: update the fallback visual reference to Web run 49481435232 at 615b98b. Reviewed the prior and candidate desktop/mobile Settings screenshots and desktop Files screenshot: the new language selector, explicit layout-learning controls and collapsed CAD authoring section account for the intended changes. The remaining 13 comparisons were pixel-identical. All existing comparison thresholds, screenshot coverage, and operator override remain unchanged. Fresh comparison required; this does not establish complete Android/Web parity or production readiness.

## 2026-12-15 — PI01 episodic semantic recall and PI03/PI08 comparison evidence integrity

- `api/agent_platform/user_context.py`, `api/agent_platform/personal_knowledge.py`, `api/tests/test_personal_knowledge.py`: extend independently opted-in foreground native history recall to the existing optional local embedding worker, with bounded per-conversation sampling, preserved lexical matches, owner and consent rechecks before local inference and disclosure, and no transcript/vector persistence or provider transport. Recheck live ownership even for lexical results. Exact source grouping preserves case-sensitive facts rather than conflating them. Added semantic fixture, deletion race and case-sensitive regression.
- `api/agent_platform/evaluation.py`, `api/tests/test_native_harness_extensions.py`: refuse reviewed model profile cohorts with incomparable case sets; reject duplicate or oversized independent evidence IDs across paired strategies. Added regression coverage; no new paid inference, model gateway configuration, or claim that an actual generative benchmark ran.
- `docs/personal-memory-consolidation.md`: describe the extended optional history coverage and unchanged consent/no-persistence boundary. Integrated CI pending.

## 2026-12-15 — PI02/PI05 upstream prerequisites and PI04 diagnostic isolation

- `project_planning.py`, `test_project_planning.py`, `PersonalTemplate.jsx`, `ProjectPlanningContract.java`: derive owner-scoped transitive prerequisite attention from explicit active/planned project goals; include paused or unplanned blockers, stop at completed prerequisites, avoid fabricating missing projects, and preserve user-set priorities while ranking by downstream urgency. Added regression coverage and Web/Android reason compatibility. No new authorization or scheduled action.
- `mcp_egress_authenticated_ci.py`: on failed specialist schema discovery only, issue a separate anonymous fixed-origin initialize probe through the same restricted relay, log HTTP status and a fixed content-type classification, and preserve the original failing gate. No tool fallback or raw response logging. Integrated qualification pending.

## 2026-12-15 — PI02/PI05 portfolio workflow attention

- `project_planning.py`, `first_party_chat.py`, `user_context.py`: integrate current owner/project-linked durable workflow blocked/uncertain counts in portfolio attention, including projects without an explicit plan. Only canonical state, no private payloads, no resumption or schedule authority. Check live table access and report coverage explicitly. `PersonalTemplate.jsx`, `ProjectPlanningContract.java`: expose the recorded workflow review reason on Web and Android. `test_project_planning.py`: fixture covers workflow priority without plan metadata. Integrated CI pending.

## 2026-12-15 — PI04 specialist protocol diagnosis

- Real restricted CI run 49480210129 passed authenticated GitHub reads on both SDKs, Google Workspace public tool discovery, offline contracts, SDK conformance and PostgreSQL lifecycle. Consensus failed with a legacy SDK ExceptionGroup. `mcp_adapter.py`, `test_mcp_adapter.py`, `mcp_egress_authenticated_ci.py`, `mcp_egress_linux_canary.sh`: use reviewed modern SDK for the explicit Consensus preset, require SDK readiness, and add bounded phase/category diagnostics without raw provider responses. No auth bypass, automatic fallback, mutation or deployment. New live result pending.

## 2026-12-15 — PI06 Files mobile visual repair

- `web/frontend/src/NativeFileLibrary.jsx`: move optional local CAD authoring after ordinary library records instead of ahead of filters and results. The verified STEP authoring control remains available and retains its existing behavior; ordinary file navigation stays first on mobile. Visual inspection of run 49478193667 confirmed the prior control displaced the first file tile. Keep all screenshot thresholds intact; new screenshot review required. Appearance settings controls are not removed to match the old baseline.

## 2026-12-15 — PI04 real specialist provider read qualification

- `mcp_egress_ci_fixture.py`, `mcp_egress_authenticated_ci.py`, `mcp_egress_linux_canary.sh`, `.github/workflows/mcp-connections.yml`: add exact official `mcp.consensus.app` to the disposable CI relay only and invoke one free anonymous scholarly search via the actual reviewed broker preset, through the existing kernel namespace firewall. Verify exact live schema, deny `create_thread`, check completed receipt and independently parse returned paper titles/links. No credentials, user data, paid inference or production policy changes. Trigger existing MCP security CI on the parent branch for these changes. Provider protocol and result qualification pending; no authenticated private account or CAD engine test implied.

## 2026-12-15 — PI01/PI08 retrieval-trained model correction

- Actual CI run 49479559132: all five existing API jobs passed; local MiniLM recall retrieved 4/8 targets versus lexical 4/8 and failed its quality gate. Preserve the original gate, add unrelated-query negatives and per-case similarities.
- `semantic_memory.py`, `test_semantic_memory.py`, `.github/workflows/dragonzpyder-api.yml`: explicit retrieval-trained E5 profile with documented query/passage prefixes, distinct cosine threshold and ambiguity margin. Immutable safetensors snapshot, no user data or paid inference. Current comparison pending; no deployment flag changes.

## 2026-12-15 — PI01/PI04/PI08 real local model qualification and first specialist preset

- `mcp_adapter.py`, `test_mcp_adapter.py`: add explicit off-by-default Consensus official anonymous research search preset through existing reviewed public catalog. Host allowlist and egress remain required; only exact search capability, no thread creation, credentials or background grant. Provider docs: https://github.com/Consensus-NLP/consensus-mcp. Live service acceptance not yet established.
- `semantic_memory.py`: preserve case-sensitive arbitrary fact grouping consistent with non-destructive consolidation. `test_semantic_memory.py`, `.github/workflows/dragonzpyder-api.yml`: add actual pinned all-MiniLM-L6-v2 CPU model qualification and paired lexical/embedding recall over independent synthetic targets; record hit counts, MRR and measured latency. Fetch only pinned configuration and safetensors in CI, infer offline, no user data or paid inference. Exact job pending. This is not comparative generative-agent execution evidence.

## 2026-12-15 — PI03 matched task-tier model selection

- `personal_execution_strategy.py`, `first_party_chat.py`, `test_personal_execution_strategy.py`: optional explicit adaptive strategy classifies narrow unambiguous foreground text tasks into reviewed fast/reasoning/authoring tiers, compares only within matching independent evidence and preserves default quality floor. Ambiguous requests, attachments, media and continuation paths retain default; confirmed preferences can guide tradeoffs within tier. No new grants, inference middleware or retry changes. Tests added; exact CI pending.
- `runtime.jsx`, `workspace-controller.js`, `PersonalTemplate.jsx`, `MainActivity.java`: expose explicit per-request adaptive option via existing Web and Android controls. No production configuration changes.

## 2026-12-15 — PI01 automatic non-destructive knowledge consolidation

- `personal_knowledge.py`, `memory.py`, `first_party_chat.py`: derive lossless equivalent source groups from current owner recall-enabled records; exact text or explicit preference equality only. Suppress equivalent suggestions and reject racing equivalent confirmations without rewriting or deleting records. Profile response retains original fields and adds consolidation; recheck live owner before return.
- `PersonalMemoryControls.jsx`: present distinct counts and source group review without granting new permissions or automatic deletes. `test_personal_knowledge.py`: check aliases, conflicts, case-sensitive facts, source deletion and duplicate confirmation. Integrated CI pending.

## 2026-12-15 — PI02/PI05/PI06 Android project planning

- `ApiRoutePolicy.java`, `DragonApi.java`, `MainActivity.java`: use canonical Personal project list, attention, exact plan GET/PUT and readback. Native account UI exposes objective, date, status, priority and dependencies; explicit one-operation save, no automatic replay, session binding and stale revision guards.
- `ProjectPlanningContract.java`, `ProjectPlanningContractTest.java`, `ApiRoutePolicyTest.java`: validate bounded project IDs, revisions, fields, date, dependencies, exact write receipt and independent readback; reject cross-account route and invalid fields. Instrumentation/real device acceptance pending. Native project creation remains Web-only.

## 2026-12-15 — PI02/PI05/PI06 project attention and memory accessibility

- `api/agent_platform/project_planning.py`, `first_party_chat.py`, `user_context.py`: derive bounded owner-scoped portfolio recommendations from explicit objectives, priorities, UTC target dates and dependency status. Foreground-only read, no inferred completion, notification, schedule or tool authorization. Endpoint rechecks owner before return.
- `web/frontend/src/PersonalTemplate.jsx`, `ProjectPlanning.jsx`: display current project attention and refresh after confirmed planning changes; correct embedded memory navigation accessible name to match visible text, addressing both prior browser failures. No test weakening.
- `api/tests/test_project_planning.py`: date, dependency, paused/completed exclusion and bounded ordering fixtures. Prior API run 49477225130 passed all five jobs; Web run 49477008020 had two accessible-name failures; new exact revision validation pending.

## 2026-12-15 — PI07 project and intelligence CI gates

- Include new Personal intelligence, project planning, embedding ranking and execution strategy tests in the existing agent-stack CI job. Extend API push qualification to the parent PR branch and allow manual CI dispatch (no deployment).
- Add disposable PostgreSQL project plan integration covering cross-owner identity, invalid foreign dependencies, cycle rejection, concurrent exact-revision updates, reconnect readback and cascade deletion. The test uses a temporary schema and no external calls. Seven isolated exact-source fixture tests passed locally; real PostgreSQL and full CI have not executed here.

## 2026-12-15 — PI03/PI06 strategy compatibility and native Android selection

- Preserve the original default model construction path even when the reviewed selection policy is unavailable; add Web actual applied-strategy receipt metadata and native Android explicit one-message selection via the existing command menu. Clear Android selection across conversation changes and account clearing. No new inference authority; integrated browser/device qualification pending.

## 2026-12-15 — PI03 explicit reviewed Personal execution strategy

- Add an operator-gated, foreground text request strategy (default, cost, speed, quality, confirmed personal preference) at the existing first-party request boundary. Reuse gateway model allowlist and startup-preflight reviewed profiles; compare only the same benchmark tier, minimum 30 samples and no weaker quality lower bound than the configured default. No core routing/retry changes, tool grants or automatic fallback after dispatch. Preserve old request fingerprints, default on confirmations/continuations and expose actual route decision. Add Web per-draft explicit selector and synthetic policy regressions. Actual benchmark/prod qualification pending.

## 2026-12-15 — PI01 offline hybrid embedding retrieval

- Add opt-in local-only model loading over existing consented native saved records. Bounded candidate grouping, semantic cosine ranking, lexical preservation, single outstanding inference and deadline/fallback; no external text transport, persistent vectors, new memory writes or durable execution grants. Reuse existing source/authorization revalidation. Optional container build dependency and operator-provisioned local weights required. Synthetic vector regressions added; actual model and integrated resource qualification pending.

## 2026-12-15 — PI02/PI05 project planning and dependency intelligence

- Add separately readiness-gated, owner-scoped planning metadata attached to canonical project folders. Explicit objective, priority, planning status, target date and dependencies; owner-serialized revision writes, cycle/foreign-ID rejection, bounded readback, deleted dependency visibility. No scheduler or objective-completion authority. Existing projects remain available if migration fails.
- Existing Web project manager edits plans and verifies readback; foreground Personal context reads the plan and suggests reviewing outstanding dependencies. Add synthetic graph and revision tests. Integrated database, browser and authenticated staging qualification pending.

## 2026-12-14 — PI01/PI07 final recall-source and authorization checks

- Before returning native memory tool results, recheck live session authority and exact selected source records using owner/account/per-record consent filters. Suppress corrected/deleted/disabled results rather than replay stale text. Recheck authorization for app, appearance and memory context projections before return. Add synthetic revocation and source-mutation regressions; full integrated test execution pending.

## 2026-12-14 — PI08 paired personal execution evaluation

- Extend the existing offline evaluation module with a strict paired comparison of baseline and candidate on a declared identical case manifest at one exact revision. Require independent evaluator provenance, verdicts for task, memory, execution and artifact evidence, measured cost/latency, and unique case results. Missing cases suppress comparison metrics instead of producing a biased subset. No runtime routing or live benchmark results claimed. Isolated synthetic comparator fixture passed; integrated and independently evaluated actual model/provider runs pending.

## 2026-12-14 — PI04/PI06 Android native MCP read workspace

- Extend the existing authenticated Android connection interface to browse reviewed read-only native MCP tools, inspect exact schemas, submit explicit bounded JSON arguments and verify the account/tool/schema/result receipt. Action tools are excluded; no background or new provider authority. Use existing server-side broker and approval architecture, not a new endpoint. Add native route and instrumentation regressions; integrated and real-provider qualification pending.

## 2026-12-14 — PI06 Android confirmed preference presentation

- Reuse the existing authenticated memory profile route in native Android; validate category/value, source IDs, source recall flags and current consent revision. Show confirmed choices and conflicts, including execution priorities; optional projection failure does not block saved-memory management. Add instrumentation coverage. Not general Android workspace parity or a physical-device qualification.

## 2026-12-14 — PI03/PI06 reviewable execution preferences in Web

- Display and review the new execution priority and update preferences in the existing Personal memory interface. Validate category/value combinations and preserve the same explicit confirmation/correction flow. Parameterize the existing browser regression for both answer detail and execution priority; browser run pending.

## 2026-12-14 — PI01/PI03 bounded history relevance and explicit execution preferences

- Apply existing reviewed concept matches to opt-in prior user excerpts. Preserve bounded history coverage and consent/ownership checks. Add explicit, conflict-aware cost/speed/quality and progress/result preference recognition through existing saved memory; these are advisory and cannot grant tools, change model routes, relax verification or alter budgets.
- Keep native workflow-table availability checks lazy inside project lookup. Add fixtures for concept retrieval, scoped and unsafe preference rejection, and unavailable workflow storage. Integrated CI not yet qualified.

## 2026-12-14 — PI02/PI05 project continuity and Personal product admission

- Expose current assigned project and bounded native durable workflow progress through the existing authenticated user context. Join owner and conversation membership; recheck membership and authorization before returning. Only blocked/uncertain noncancelled recorded work yields a review suggestion. No workflow mutation, new store or inferred completion.
- Admit the existing interactive history tool and complete shared-application family alongside the existing Personal context tools. Retain duplicate, unknown tool and non-Personal rejection; bound history calls. Add owner/readiness/reassignment and product binding regression fixtures. Integrated CI and live acceptance remain pending.

## 2026-12-14 — PI01/PI08 bounded recall consolidation

- Consolidate normalized duplicates and equivalent explicitly recognized saved preferences at retrieval, without mutating sources or combining contradictory values. Rank the strongest matching source per group; calculate token frequency across groups. Preserve existing owner/consent filters and source IDs.
- Add deterministic regression fixtures for alias crowding, source selection, conflicting preferences, disabled recall and repeatability. This is a local retrieval improvement, not embedding-based search, automatic long-term storage consolidation or integrated production qualification.

## 2026-12-14 — Personal intelligence and cross-conversation tailoring

- Preserve native memory storage and existing user-context/appearance contracts. Add owner-scoped memory consent settings, exact content/recall correction, relevance-ranked recall, conflict-aware explicit preference profile and opt-in reviewed preference confirmation. No new model calls or implicit memory writes.
- Interactive-only prior-user-message recall over existing owner-bound checkpoints; separate default-off consent, bounded recent native conversations and excerpts, synthetic/known augmented messages excluded, live consent and ownership rechecked. No archive/tool/assistant transcript search or new background authority.
- Web existing memory and conversation surfaces add explicit settings, correction and short preference review; Android native account memory controls share the same service, verify successor and record readback. Add native route and instrumentation fixtures.
- Backend contract run [49468128561](https://github.com/AaryanK/DragonZpyder/actions/runs/49468128561) on `1be8cb4`: 162 passed, 3 skipped, 2 deselected; React, FastAPI Web, boundary and Docker builds passed. Prior native MCP locator correction `8bd9acc`: all 132 functional Linux browser tests and Windows browser job passed; four Files/Settings visual comparisons still fail. Newer Web/Android exact revisions require qualification.
- Authenticated `personal-memory` staging case added, syntax checked only. Separate model-response tailoring and semantic embedding, broad automatic memory consolidation/proactive intelligence, full specialist integration, authenticated staging and release benchmarks remain open. No merge/deploy or core inference/retry middleware changes.

## 2026-12-14 — Native MCP-backed adaptive workspaces

- `api/agent_platform/mcp_connection_http.py`, `mcp_actions.py`: same authenticated connection service exposes bounded native tool inventory, exact live schema description, reviewed read execution through existing broker and exact approval preparation for configured/live-discovered actions. Recheck owner, active account, current permission, isolation and schema; redact bearer echo; use existing provider-specific result projection. No routine automatic dispatch, arbitrary endpoints or additional background grants.
- `web/frontend/src/native-mcp-controls.js`, `NativeMcpWorkspace.jsx`, `NativeMcpCenter.jsx`, `McpAppHost.jsx`: bounded native primitive forms and explicit JSON fallback, receipt-derived records and value matrices, existing Workspace cards, three independently opened tools, local typed cross-provider argument handoff; no auto-submit, schema or credential persistence. Keep sandboxed provider-authored MCP Apps available.
- `web/frontend/src/component-contracts.js`, `GenerativeUI.jsx`, `WorkspaceDesk.jsx`, `adaptive-workspace-policy.js`, `api/agent_platform/surfaces/web.py`: matched dockable native_mcp_tool component; explicit open only, current account discovery and scope fencing, integrated adaptive task selection. No inference/context/retry middleware edits.
- `api/tests/test_mcp_connections.py`, `web/frontend/scripts/test-workspace-runtime.mjs`, `web/frontend/tests/native-routing.spec.js`, `.github/workflows/web.yml`: native schema, receipt, redaction, owner/CSRF, dynamic review, revoked account, typed cross-provider and explicit approval regression coverage. 26 isolated checks against exact native projection source before the final matrix additions passed; full CI pending. Staging runner `web/frontend/scripts/live-acceptance.mjs` adds real authenticated reviewed read qualification, not run. No new third-party provider configured or live mutation executed.
- Existing dedicated staging is unprovisioned; new engine onboarding, specialized domain editing adapters, durable live workflows, Android native tool rendering, combined branch/visual/security/performance acceptance remain open. No merge or deployment.

## 2026-12-14 — Personalized task-native adaptive workspace

- `api/agent_platform/product_appearance.py`, `web/frontend/src/ProductAppearance.jsx`, `AppearanceSettings.jsx`: owner-scoped reusable layouts by eight task categories, revision-checked save/readback, individual removal, independent opt-in feedback and optional structured-result discovery. Existing global preference and explicit saved chat/project layouts take precedence. Templates carry native presentation only, no response identifiers, data or permission grants.
- `web/frontend/src/adaptive-workspace-policy.js`, `WorkspaceDesk.jsx`, `PersonalTemplate.jsx`, `workspace-layout.js`: classify verified structured result types, recorded files and app views, preserve response-bound compositions, honor compatible explicit templates and required panels, allow native add/remove and existing docking/resizing/locks. Preserve old automatic proposal behavior; unsolicited structured-result discovery is opt-in or triggered by an explicitly saved task template.
- `web/frontend/src/workspace-ui-copy.js`: five-language labels for task profiles, task-specific preview, native composition and local navigation. Recorded and user content unchanged; full product localization remains incomplete.
- `web/frontend/src/SpatialArtifactPreview.jsx`, `WorkspaceDesk.jsx`: reuse on-device speech lifecycle for bounded English view commands. Focus/restore/preview only, no tool execution or mutation; stop on close, hidden page or scope change. Expose existing verified rectangular-solid authoring, shared applications and reviewed extensions in appropriate native panels. No new CAD kernel or provider authority.
- `web/frontend/scripts/test-workspace-runtime.mjs`, `web/frontend/tests/native-routing.spec.js`, `api/tests/test_product_appearance.py`: task-policy, owner isolation, native layout edits, speech command vocabulary, explicit profile save and reload regressions. 56 isolated assertions passed against exact policy/layout sources. Browser, Python service, physical-device and live provider acceptance not executed here.
- No core inference, retry middleware, context-management, merge or deployment changes. Exact integrated CI, parent reconciliation, arbitrary CAD authoring, broader extension coverage, complete localization, cross-surface/mobile and live authenticated acceptance remain open.

## 2026-12-14 — Adaptive workspace six-area functional increments

- `web/frontend/src/workspace-ui-copy.js`, `WorkspaceDesk.jsx`, `PersonalTemplate.jsx`: Localize 31 core layout controls in five existing languages, retain stable native layout identifiers and mark RTL control regions; recorded content is unchanged. Full product localization and assistive-device qualification remain open.
- `web/frontend/src/ProductAppearance.jsx`, `WorkspaceDesk.jsx`: Learn from explicitly confirmed built-in layout choices, serialize feedback with account preference writes and verify revision/count receipts or read back; no implicit write replay or newly collected prompt data.
- `web/frontend/src/spatial-mesh.js`, `SpatialArtifactPreview.jsx`: finite camera command parser shared by typed and opt-in on-device speech; no cloud fallback, no agent dispatch, visibility/unmount cleanup.
- `web/frontend/src/cad-box.js`, `SpatialArtifactPreview.jsx`, `NativeFileLibrary.jsx`: analytic rectangular-prism STEP B-rep generator; new Files authoring UI requires local kernel import and dimension readback before enabling export. General CAD editing and proprietary representations are not implemented.
- `web/frontend/src/extension-table.js`, `McpAppHost.jsx`: validated cell edit staging against verified reads, exact mount fencing, same existing declared capabilities and explicit review; no expanded provider authority.
- `api/agent_platform/workflow_chains.py`, `first_party_chat.py`: deterministic typed record projection, admission checks for literal labels and kind, exact saved worksheet schema label-order validation under existing write lock. No change to core inference, context management, retry middleware or external provider authorization.
- `web/frontend/scripts/test-workspace-runtime.mjs`, `web/frontend/tests/native-routing.spec.js`, `api/tests/test_workflow_capability_bindings.py`: regression cases for locale, finite camera commands, analytic STEP topology plus actual kernel round-trip, extension patch and ambiguous write isolation, and durable projection. Isolated exact-source assertions: locale 157, spatial 11, CAD structural 13, extension 13 (194 total). Not an integrated CI run; actual kernel, browser, live MCP, device and authenticated staging results remain unverified.
- No merge or deployment. Parent branch conflicts and stacked PR reconciliation remain release gates.

## 2026-12-14 — Shared application views and adaptive shell localization

- `web/frontend/src/shared-table-views.js`, `web/frontend/src/WorkspaceDesk.jsx`: Record editor and bounded numeric analysis with chart paging read and edit the same role-authorized table draft; no duplicated data store or provider request. Require exact successor write receipts and explicit readback after an unconfirmed write; never replay automatically.
- `web/frontend/src/LuminousShell.jsx`, `web/frontend/src/PersonalTemplate.jsx`: Extend the existing account locale to welcome actions, staged prompt language and contextual navigation in all five supported languages; Arabic RTL with user content direction preserved. Not full product localization.
- `web/frontend/scripts/test-workspace-runtime.mjs`, `web/frontend/tests/native-routing.spec.js`: Test numeric validation, paging, exact receipt, synchronization, ambiguous commit readback and Arabic localization. Twenty isolated assertions passed against the exact shared table projection module; integrated CI not yet qualified.
- No changes to core inference, context management, retry middleware, backend authorization or deployment. Full shared-document collaboration, exact CAD authoring, physical devices, third-party extension/provider and authenticated staging qualification remain open.

## 2026-12-13 — Reviewed executable extension SDK v1 lifecycle

- `api/agent_platform/first_party_chat.py`: Owner-scoped manifest registry with strict versions, reviewed SHA-256, revision checks, enable/disable, update, uninstall and per-operation declared capability enforcement. Version changes disable execution until explicitly enabled. Shared application data remains separately role-authorized.
- `api/main.py`: Isolated extension registry readiness; no loss of existing features on schema failure.
- `web/frontend/src/McpAppHost.jsx`: Execute installed components in the existing opaque, offline MCP Apps sandbox; exact bound app reads and staged data replacement with explicit host confirmation, no provider authority or automatic mutation.
- `web/frontend/src/WorkspaceDesk.jsx`: Review, install, bind, open, update, enable, disable and uninstall extensions through the existing workspace management UI.
- `web/frontend/src/PersonalTemplate.jsx`: Expose the extension library only when server readiness is confirmed.

- `web/frontend/scripts/test-workspace-runtime.mjs`: Exercise the installed OCCT kernel with a real upstream STEP cube and test XML representation, assembly placement, bounds and invalid/external reference rejection.
- `web/frontend/scripts/cad-test-cube.stp`: Unmodified upstream occt-import-js regression cube (source https://github.com/kovacsv/occt-import-js/blob/main/test/testfiles/simple-basic-cube/cube.stp, Git blob 156a1c0e401f148272bc5f1e92f2228576973557); test-only, distributed under upstream terms.

## 2026-12-13 — Local STEP and 3DXML inspection

- `web/frontend/package.json`: Pin the Open CASCADE import library for local STEP tessellation.
- `web/frontend/package-lock.json`: Lock exact OCCT package bytes with npm integrity metadata.
- `web/frontend/scripts/prepare-desktop.mjs`: Copy unmodified OCCT WASM and license files, source notice and versioned conversion worker; distribution compliance requires review before release.
- `web/frontend/src/cad-worker.js`: Bounded one-shot Open CASCADE STEP tessellation with worker cancellation and output validation.
- `web/frontend/src/spatial-mesh.js`: Validate indexed mesh output, retain part ranges, parse bounded archive-local 3DXML tessellation and nested affine assembly instances. No external resource fetch or exact proprietary geometry claim.
- `web/frontend/src/BinaryArtifactPreview.jsx`: Reuse the existing bounded ZIP/XML reader for 3DXML, including expansion and integrity checks.
- `web/frontend/src/SpatialArtifactPreview.jsx`: Connect kernel/3DXML outputs to the existing viewer, camera, local gestures and part isolation; distinguish mesh measurements from exact geometry.
- `web/frontend/src/NativeFileLibrary.jsx`: Recognize STEP/STP and 3DXML/3DRep in the existing authorized readback path.
- `web/frontend/scripts/check-build.mjs`: Require OCCT runtime, worker and license assets in the distribution.
- `api/agent_platform/surfaces/web.py`: Advertise actual bounded source formats, unit semantics and unsupported exact CAD operations.

## 2026-12-13 — Local camera hand tracking for spatial inspection

- `web/frontend/package.json`: Pin MediaPipe Tasks Vision 0.10.21 for on-device landmark inference.
- `web/frontend/package-lock.json`: Lock exact package version and npm integrity; no runtime CDN code execution.
- `web/frontend/scripts/prepare-desktop.mjs`: Copy versioned WASM assets and verify the official hand model by SHA-256; optional offline file uses the same integrity gate. Include source/license notice. Distribution license/notice review remains required before production deployment.
- `web/frontend/src/SpatialArtifactPreview.jsx`: Explicit camera opt-in, CPU inference, throttled frames, pinch clutch, rotate/pan/zoom mode, stop on hide/unmount or errors. All gestures dispatch the existing local camera actions; no agent invocation or frame upload.
- `web/frontend/src/spatial-mesh.js`: Deterministic gesture mapping with hand loss/release reset.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Test synthetic landmarks, clutch, actions and release.
- `web/frontend/scripts/check-build.mjs`: Require local model and WASM assets in the built distribution.
- `api/agent_platform/surfaces/web.py`: Describe the optional camera modality with existing spatial viewer capability.

- `api/tests/test_product_appearance.py`: Exercise independent application schema, owner/viewer/editor access, single-use invitation and revision conflicts, including access revocation with a deterministic database fixture.

## 2026-12-13 — Independent shared table applications

- `api/agent_platform/first_party_chat.py`: Independent typed table objects with explicit owner/viewer/editor authorization, revision-checked mutation, one-use expiring hashed invitations and revocation. Agent tools discover and update only objects accessible to the authenticated principal. No sharing of chats, provider grants or private artifacts.
- `api/main.py`: Isolated readiness for shared application tables; existing features remain available on migration failure.
- `web/frontend/src/PersonalTemplate.jsx`: Mount capability-gated shared applications within the existing Projects surface.
- `web/frontend/src/WorkspaceDesk.jsx`: Functional shared table editor, membership management, invitation redemption, visible refresh, draft conflict detection, and explicit saving; no implicit mutation on refresh.

## 2026-12-13 — Correct panel-lock regression test import

- `web/frontend/scripts/test-workspace-runtime.mjs`: Import the actual moveDesk implementation for the lock invariant fixture; the prior Web failures were a missing test import, not a failed mesh calculation. Retain the assertion and all other tests.

## 2026-12-13 — Local mesh sectioning and source-coordinate measurements

- `web/frontend/src/spatial-mesh.js`: Explicit source/display transforms, distance and clipping-plane calculations in original mesh coordinates with bounded numeric validation.
- `web/frontend/src/SpatialArtifactPreview.jsx`: Add user-controlled visual clipping and optional two-point surface distance inspection via Three.js raycasting, preserve original file and camera alternatives, dispose graphics resources. Mesh measurements are approximate and units remain unspecified.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Verify original-coordinate recovery, clipping and distance calculations.
- `api/agent_platform/surfaces/web.py`: Discover implemented visual section and mesh-distance capabilities without claiming exact CAD geometry or unsupported STEP/3DXML conversion.

## 2026-12-13 — Preserve capability helper compatibility and explicit file records

- `api/agent_platform/first_party_chat.py`: Preserve the no-argument status helper used by native identity, computer and voice paths. Add named workspace readiness at the HTTP route wrapper only; direct callers retain their established contract.
- `api/main.py`: Initialize the owner-scoped named workspace storage independently so migration failure does not disable ordinary chat or existing layout persistence.
- `web/frontend/src/PersonalTemplate.jsx`: Mount the capability-gated named workspace library in the existing sidebar and pass the canonical desk controls.
- `web/frontend/src/WorkspaceDesk.jsx`: Clear pending named launch after a completed preview attempt, report an opening attempt without claiming completed rendering, and enforce explicit lock controls.
- `api/agent_platform/surfaces/web.py`: Describe optional locked panel metadata and preservation requirements to the existing harness.
- `api/tests/test_product_appearance.py`: Verify named workspace ownership, revisions and persisted layout locks using deterministic regression fixtures.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Exercise lock and conflict reconciliation invariants in the existing runtime test suite.

## 2026-12-13 — Persist and enforce workspace panel locks

- `api/agent_platform/first_party_chat.py`, `api/agent_platform/surfaces/web.py`: Backward-compatible optional panel lock metadata; durable layout writes reject removal or altered order, placement, size or source of locked panels. User can explicitly unlock via foreground controls.
- `web/frontend/src/workspace-layout.js`, `web/frontend/src/WorkspaceDesk.jsx`: Validate and preserve locks through preview, graphical controls, layout imports and named saves. Block conflicting proposals; direct unlock is explicit. Also include scientific/chart widgets in the existing Work Area.
- `web/frontend/scripts/test-workspace-runtime.mjs`, `api/tests/test_product_appearance.py`: Cover lock round-trip, resize, removal and explicitly allowed unrelated edits. Exact-head CI required.

## 2026-12-13 — Explicit shared-data conflict reconciliation

- `web/frontend/src/workspace-layout.js`: Deterministic three-way dataset merge, preserving disjoint edits and requiring a choice for differing concurrent field changes.
- `web/frontend/src/workspace-state.js`: Read back authoritative values on explicit review, preserve draft, rebase only after conflict review, use the current server revision on a subsequent explicit save. No implicit write or retry after an ambiguous mutation.
- `web/frontend/src/GenerativeUI.jsx`: Render original/draft/saved field differences and explicit choices in worksheet, dataset and scientific parameter editors.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Cover disjoint/convergent/conflicting and malformed merges.
- Named workspace change documentation: `api/main.py` initializes isolated readiness; `web/frontend/src/PersonalTemplate.jsx` mounts the authenticated named-workspace sidebar library.

## 2026-12-13 — Named workspace lifecycle and cross-conversation reopening

- Existing authenticated Personal API now supports an owner-scoped named workspace inventory, idempotent creation, revision-checked rename/layout replacement and removal. Configuration references the original conversation/recorded components and does not copy data or grants. Source deletion cascades named entries; removing a named entry does not remove source data. Readiness is isolated from existing layouts and chat.
- Sidebar library supports named save, update, rename, removal and reopening into the original conversation as a reversible preview. No automatic save or source mutation. Existing chat remains available, including if library storage is unavailable.
- Added API owner/revision/reference regression and browser lifecycle fixture; exact-head CI and live migration/production acceptance remain required.

## 2026-12-13 — Reviewed FE15 reference for intentional accessibility expansion

- `.github/workflows/web.yml`: Move the fallback fixed visual reference from run `49096087046` to inspected run `49108590996` (head `98e24f5ae06fb2c4fb73ccdcbae8b52c3d978ff4`). All 122 browser functional tests passed at that head. Reviewed baseline artifact `16668861368`, candidate `16673609617` and pixel report `16673524952` at both 1440 and 390 widths. Fourteen of sixteen prior comparisons passed; settings added the device accessibility fieldset (text size, reduced motion, high contrast), increasing screenshot height by 146 and 211 pixels respectively and shifting following sections. No missing section was observed. Keep all sixteen checks, dimension checks, 1% threshold and channel tolerance unchanged. A configured operator `DZ_VISUAL_BASELINE_RUN_ID` still takes precedence. The new integrated head must pass its own visual and functional gates; no deployment claim.

## 2026-12-13 — Correct integrated chart and shared dataset browser regressions

- Integrated head `8dbe63a` passed API/general/documentation, but Web failed: selected legacy line point omitted its declared unit, and a restored object could retain a draft without an available save revision when its first read raced the edit. Fix renderer propagation of unit/xLabel and adopt the first server revision only for an exactly matching draft baseline (or genuinely empty record). Different values still block save, preserving the draft and requiring explicit review. Test matching, stale, malformed and empty baseline cases; existing browser fixtures remain intact. Exact-head verification pending.

## 2026-12-13 — Expand validated STL and accessible deterministic camera actions

- `spatial-mesh.js`: Accept bounded standard ASCII STL alongside strict binary STL, including binary headers beginning with `solid`. Validate complete facets, finite coordinates, triangle count and source bounds; retain original bytes and units caveat.
- `SpatialArtifactPreview.jsx`: Use the same Three.js loader and metadata fallback, add bounded pan actions and focused keyboard controls with accessible button alternatives. No CAD-kernel or gesture claim.
- `test-workspace-runtime.mjs`: Cover valid/invalid ASCII meshes, ambiguous binary header, deterministic pan and bounds. Exact-head runtime/browser CI required.

## 2026-12-13 — Preserve working state in local GenUI tabs and forms

- `WidgetState.jsx`: Separate eligible transient mounted-state sharing from explicit browser-session remembering; text-containing non-reply forms, chart and grid controls do not write to the remembered store.
- `GenerativeUI.jsx`: Keep previously visited purely local nested widgets mounted when hidden; do not retain hidden provider, artifact or scientific animation views merely for presentation state. Synchronize text-containing form edits between eligible exact-response views, without persistence or implicit submission.
- `native-routing.spec.js`: Extend two-way nested tab fixture with text drafts, switching, retained filters and zero implicit writes. Verification pending exact-head CI.

## 2026-12-13 — Integrate scientific GenUI into the adaptive runtime

- Reconcile PR #402 with #398 through a two-parent merge candidate. Preserve both prior histories and concurrently merged develop changes; add both modern chart and scientific renderer contracts on the client and server.
- Share chart filter/inspection state, scientific parameter values and single-owner local playback across eligible inline/workspace mounts. Use existing revisioned worksheet infrastructure, validate scientific receipts and controls; simulation parameter records remain response-bound rather than exposed as generic worksheet aliases.
- Keep all existing renderer types, native state transactions, authorization, LaTeX sanitization, failure recovery and chart functionality. Add cross-view science and chart browser regression. Exact integrated CI and live acceptance required.

## 2026-12-13 — Adaptive specification correspondence and legacy view synchronization

- `web/frontend/src/GenerativeUI.jsx`: Share transient grid sort/filter and tab selection through the existing exact-response mounted widget state. No automatic persistence, execution, or provider access.
- `web/frontend/tests/native-routing.spec.js`: Cover inline-to-workspace grid promotion, two-way view state changes and zero implicit writes. Exact-head execution pending.
- `docs/codebase/IMPLEMENTATION.md`: Cross-reference all AUI stages and original acceptance criteria, identify overlapping scientific #402, CPU #393 and provider branches, record exact-head CI results and distinguish the functional browser success from the unresolved FE15 visual gate. No full roadmap completion or production deployment claimed.

## 2026-12-13 — Isolate restored application switch qualification

- `web/frontend/tests/native-routing.spec.js`: Remove unused third rearrangement response from the two-application switch fixture, select the test conversation explicitly, and bound individual browser operations to surface the actual failing stage rather than an opaque suite timeout. Exact-head browser acceptance remains required.

## 2026-12-13 — Authenticated adaptive workspace acceptance case

- `web/frontend/scripts/live-acceptance.mjs`: Add exact-staging adaptive fixture acceptance for native rendering, reactive margin, atomic saves, stale-batch rollback, cross-owner denial, independent mobile-emulated session and optional real finite Hatchet update with browser pages closed. Explicit disposable fixture and operator credentials required; no live execution claimed.

## 2026-12-13 — Direct manipulation and canonical layout readback

- `web/frontend/src/workspace-layout.js`: Compare canonical layout structure independently of JSON property order, enumerate direct sibling splitters, and resize paired bounded weights without changing identities.
- `web/frontend/src/WorkspaceDesk.jsx`: Add pointer/keyboard sibling dividers and preserve original draft revisions during composition edits; use canonical readback and suppress automatic preview during unsaved data edits.
- `web/frontend/src/design-tokens.css`: Provide non-obstructive desktop splitter overlays with visible keyboard focus, leaving responsive stacking intact.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Verify structural comparison and direct splitter bounds.
- `api/tests/test_native_workflows_postgres.py`: Reject an unowned or nonexistent completed request inside a mixed-source layout without changing the existing saved layout.

## 2026-12-13 — Legacy assimilation browser fixture correction

- `web/frontend/tests/native-routing.spec.js`: Target actual sibling GenUI sections instead of Markdown-only containers, explicitly select the authenticated fixture conversation, and keep the shared-state and restored mixed-layout assertions intact.

## 2026-12-13 — Unified versioned GenUI component catalog and composition qualification

- `web/frontend/src/component-contracts.js`: Declare schema versions, placement, state, source and interactions of every existing GenUI renderer; reject incompatible nested reply placements.
- `web/frontend/src/GenerativeUI.jsx`: Apply the catalog to renderer admission and native promotion while keeping structural validators and existing action semantics.
- `api/agent_platform/surfaces/web.py`: Expose the corresponding contract metadata through the existing surface discovery; no competing capability registry.
- `api/tests/test_surface_registry.py`: Verify version, placement and authority semantics of the discovered catalog.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Check the actual renderer keys, catalog parity and supported legacy placement against the server source in full-repository CI.
- `web/frontend/tests/native-routing.spec.js`: Qualify mixed legacy calculator/checklist composition, live shared values and persisted layout restoration across browser reload.

## 2026-12-13 — Mixed-source adaptive workspace composition

- `web/frontend/src/workspace-layout.js`: Validate independent recorded component bindings, retain identities during layout edits, add/remove recorded views without copying source state, and exclude response-bound references from portable layout exports.
- `web/frontend/src/GenerativeUI.jsx`: Resolve original component identities from exact authenticated transcript responses, including older standalone GenUI, for rendering and rearrangement.
- `web/frontend/src/WorkspaceDesk.jsx`: Compose recorded components across responses through user controls, retaining the same artifact evidence, dataset paths and revision store.
- `web/frontend/src/WidgetState.jsx`: Restore the current live entry during React subscription lifecycle replay.
- `api/agent_platform/first_party_chat.py`: Validate mixed-source layout references and enforce completed response ownership for every referenced request in the existing conversation-layout transaction.
- `api/agent_platform/surfaces/web.py`: Document mixed-source component bindings in native rearrangement guidance.
- `api/tests/test_product_appearance.py`: Test mixed-source schema roundtrip, invalid bindings and project scope denial.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Test mixed-source composition, docking, removal and portable-export fences.

## 2026-12-13 — Assimilate standalone GenUI into adaptive workspace

- `web/frontend/src/GenerativeUI.jsx`: Resolve validated standalone GenUI as native response-bound application projections, retaining renderer, original state path and evidence; allow explicit workspace opening and existing-app rearrangement.
- `web/frontend/src/WorkspaceDesk.jsx`: Use the same application resolution for historical selection and workspace rendering, including standalone widgets.
- `web/frontend/src/WidgetState.jsx`: Share eligible non-text legacy widget values between concurrently mounted views of the exact response; preserve explicit remember semantics across navigation and no automatic server save.
- `api/agent_platform/surfaces/web.py`: Describe assimilated standalone widget capabilities without broadening tool authority.
- `web/frontend/tests/native-routing.spec.js`: Add legacy calculator promotion and shared-edit acceptance; isolate the historical switching fixture from the extra rearrangement operation that caused a flaky combined browser test.

## 2026-12-13 — Existing application rearrangement and accessible device controls

- `web/frontend/src/GenerativeUI.jsx`: Resolve a rearrangement proposal to the exact existing application response, preserving shared objects and rejecting mismatched component sets.
- `api/agent_platform/surfaces/web.py`: Discover the existing-application rearrangement schema and scope-aware preview behavior.
- `web/frontend/src/WorkspaceDesk.jsx`: Provide keyboard arrow, Home and End navigation for workspace tab groups.
- `web/frontend/src/ui-preferences.js`: Persist explicit high-contrast preference on this device without account or permission changes.
- `web/frontend/src/AppearanceSettings.jsx`: Expose device-local accessibility controls independently of account preferences.
- `web/frontend/src/design-tokens.css`: Apply device text scaling, high-contrast tokens and forced-color focus/border support.
- `web/frontend/tests/native-routing.spec.js`: Verify a later rearrangement proposal reuses the original edited application instead of regenerating its state.

## 2026-12-13 — Restore historical application selection

- `web/frontend/src/WorkspaceDesk.jsx`: Include completed authenticated restored responses in explicit application switching while retaining the automatic-preview history exclusion.

## 2026-12-13 — Durable conversation layout adaptation

- `api/agent_platform/first_party_chat.py`: Bind saved conversation layout discovery and exact reviewed durable mutations to the existing owner revision store and affirmative readback.
- `api/agent_platform/harness.py`: Admit the complete optional layout tool family only within trusted personal product binding and describe preview versus scheduled updates.
- `api/agent_platform/workflow_providers.py`: Register layout capability through the existing durable provider registry and check actual storage readiness.
- `api/agent_platform/native_workflows.py`: Require same-conversation revision binding for recurring/event layout writes, explicit review and current authority at wake.
- `api/agent_platform/workflow_chains.py`: Validate literal layout and earlier bound revision without allowing provider data to invent layout mutations.
- `api/tests/test_harness_v2.py`: Construct actual workspace layout and dataset tool combinations, including incomplete-family rejection.
- `api/tests/test_workflow_reference_contract.py`: Test reviewed layout chain admission and invalid dynamic layout/revision references.
- `api/tests/test_native_workflows_postgres.py`: Execute a revision-checked layout chain against the real database fixture.
- `web/frontend/src/workspace-state.js`: Identify unsaved or in-flight values in the current authenticated conversation for safe layout refresh.
- `web/frontend/src/WorkspaceDesk.jsx`: Poll saved layouts without interrupting a local preview or unsaved dataset edits.
- `api/agent_platform/surfaces/web.py`: Describe saved layout authority, review and deferred client application behavior accurately.

## 2026-12-13 — Transactional native application saves

- `api/agent_platform/first_party_chat.py`: Commit two to four exact dataset revisions together through the existing owner-scoped transaction and readback functions, rolling back on any conflict.
- `web/frontend/src/workspace-state.js`: Lock pending shared entries before dispatch, verify all batch receipts, and retain drafts on conflicts or ambiguous transport outcomes.
- `web/frontend/src/GenerativeUI.jsx`: Add a single save-all control to semantic matrix and analysis applications while preserving individual history controls.
- `api/agent_platform/surfaces/web.py`: Describe the transactional native application save behavior and per-field local history.
- `api/tests/test_native_workflows_postgres.py`: Test real multi-field commit and stale second-target rollback using existing scoped dataset fixture.
- `web/frontend/tests/native-routing.spec.js`: Exercise one save-all action and exact aligned dataset receipts from the editable semantic application.

## 2026-12-13 — First spatial artifact inspection increment (AUI09/11)

- `web/frontend/package.json`: Pin Three.js as the mature browser mesh rendering dependency, loaded only for spatial previews.
- `web/frontend/package-lock.json`: Lock the pinned MIT Three.js tarball and integrity metadata; npm CI must verify the actual package.
- `web/frontend/src/spatial-mesh.js`: Validate bounded binary STL bytes and preserve source vertex bounds; implement deterministic clamped camera actions.
- `web/frontend/src/SpatialArtifactPreview.jsx`: Render authorized local meshes using Three.js STLLoader and OrbitControls, with keyboard controls, cleanup and metadata fallback.
- `web/frontend/src/NativeFileLibrary.jsx`: Route supported binary STL through the existing authenticated and integrity-checked artifact reader and preview.
- `api/agent_platform/file_skills.py`: Declare binary STL as a mesh inspection hint without claiming a server CAD parser.
- `api/agent_platform/surfaces/web.py`: Discover supported spatial preview and limits separately from engineering geometry and compute authority.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Verify binary bounds, malformed inputs and deterministic camera-action limits.

## 2026-12-13 — Application navigation and cross-response shared objects

- `web/frontend/src/WorkspaceDesk.jsx`: Discover bounded recorded applications from the current transcript and switch between independently scoped layouts through a reversible preview.
- `web/frontend/src/GenerativeUI.jsx`: Distinguish existing saved application objects from generated sample presentations in their visible caption.
- `api/agent_platform/surfaces/web.py`: Describe saved object widgets and application switching through the existing component catalog.
- `web/frontend/tests/native-routing.spec.js`: Verify switching between two recorded applications, reopening the original saved object and preserving an unsaved edit before committing through its existing endpoint.

## 2026-12-13 — Simplified controls, portable layout and semantic browser acceptance

- `web/frontend/src/workspace-state.js`: Permit explicit save of valid initial dataset values without requiring artificial changes.
- `web/frontend/src/GenerativeUI.jsx`: Preserve exact stored schema ordering when opening an existing saved object in a later response.
- `web/frontend/src/workspace-layout.js`: Serialize and validate portable native panel configurations without data or response-bound application identity.
- `web/frontend/src/WorkspaceDesk.jsx`: Collapse advanced arrangement controls and provide user-controlled configuration export and import preview.
- `web/frontend/src/design-tokens.css`: Style compact layout customization and portable configuration inputs.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Verify portable configuration roundtrip and rejection of unknown or bound fields.
- `web/frontend/tests/native-routing.spec.js`: Update layout control acceptance and cover semantic matrix filtering, reactive aggregation, undo/redo and initial explicit saves.

## 2026-12-13 — Stable saved application object aliases

- `api/agent_platform/first_party_chat.py`: Extend the existing owner-scoped dataset table with optional schema and stable object aliases, digest validation and scoped object reads; preserve existing keys and workflow receipts.
- `web/frontend/src/workspace-state.js`: Attach exact bounded source schema to explicit dataset saves for later reference.
- `web/frontend/src/GenerativeUI.jsx`: Reopen an authorized existing saved object using its original shared state key, with scope and digest checks.
- `api/agent_platform/surfaces/web.py`: Describe cross-response reuse via discovered saved object IDs without broadening authority.
- `api/tests/test_product_appearance.py`: Verify exact schema hash, shape and scope-bound identity behavior.
- `api/tests/test_native_workflows_postgres.py`: Exercise object registration, continued legacy-key updates and cross-scope denial using real database fixture.

## 2026-12-13 — AUI semantic views and local state history

- `web/frontend/src/workspace-layout.js`: Align typed columns by exact row labels and calculate aggregate comparisons and bounded deterministic edit history.
- `web/frontend/src/workspace-state.js`: Keep shared local undo and redo history with a saved baseline and preserve existing revision checks.
- `web/frontend/src/GenerativeUI.jsx`: Add generic editable sortable/searchable matrix and unified numeric analysis panels over existing datasets; per-field save and undo controls.
- `web/frontend/src/design-tokens.css`: Style semantic table controls and compact aggregate metric cards responsively.
- `api/agent_platform/surfaces/web.py`: Discover the new views and prefer coherent semantic applications over redundant panels.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Test label alignment, weighted aggregate calculations and deterministic bounded undo/redo.

## 2026-12-13 — AUI00 / first adaptive-interface increment

- `api/agent_platform/surfaces/web.py`: Expose versioned descriptive component contracts from existing surface discovery and distinguish presentation from runtime authority.
- `api/tests/test_surface_registry.py`: Exercise component identity, actual host gating and separate durable capability discovery.
- `web/frontend/src/workspace-layout.js`: Add a reversible single-panel focus projection without modifying the persisted layout or tab choices.
- `web/frontend/src/WorkspaceDesk.jsx`: Provide conversation-scoped local focus selection and restoration, keeping chat and all application panes mounted.
- `web/frontend/src/GenerativeUI.jsx`: Format financial margin results to at most two decimal places.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Verify focus projection and restoration without persisted layout mutation.
- `web/frontend/tests/native-routing.spec.js`: Exercise application focus and restoration with an edited shared dataset and verify no layout write.

## 2026-12-13 — General charts and mathematical expression composition

- `web/frontend/src/GenerativeUI.jsx`: Add a common labeled chart schema for numeric, categorical and distribution data; include signed/grouped bars, stacked bars, area, scatter, line, histogram and donut, data inspection, series toggles and bounded mathematical composition with piecewise functions and numerical calculus.
- `api/agent_platform/surfaces/web.py`: Expose focused chart and expanded mathematical schemas, standard LaTeX and explicit simulation persistence; route unsupported symbolic and numerical computation through authorized tools.
- `api/agent_platform/runtime.py`: Retain the modern chart component as independent presentation during failure recovery.

## 2026-12-13 — Persistent scientific parameters

- `api/agent_platform/first_party_chat.py`: Support single-value workspace records for one-parameter scientific widgets with the existing owner and revision checks.
- `api/tests/test_product_appearance.py`: Cover the single-parameter persistence contract alongside bounded numeric validation.
- `web/frontend/src/workspace-state.js`: Permit model-specific receipt validation for parameter ranges without relaxing the numeric storage contract.
- `web/frontend/src/GenerativeUI.jsx`: Reuse explicit, conversation-scoped revisioned persistence for simulation parameters and restore their shared state across refresh.

## 2026-12-13 — Markdown mathematical typesetting

- `web/frontend/package.json`: Pin KaTeX for locally bundled mathematical typesetting rather than fetching executable code from a CDN.
- `web/frontend/package-lock.json`: Record pinned renderer and CLI dependency package metadata for reproducible installs.
- `web/frontend/src/markdown.js`: Tokenize display and inline TeX before Markdown consumes delimiters; render sanitized MathML with trust disabled and bounded macro expansion.
- `web/frontend/scripts/test-markdown.mjs`: Cover equations, code spans, currency text and untrusted TeX links or external images.

## 2026-12-13 — Scientific browser acceptance and chart inspection

- `web/frontend/tests/native-routing.spec.js`: Exercise scientific scene arrows, reactive plot paths, computed MathML, reset, invalid expression rejection, chart value inspection, responsive rendering and history restoration in the native chat fixture.
- `web/frontend/src/GenerativeUI.jsx`: Improve categorical line chart labels, numeric ticks and accessible inspection; allow scene handles to bind to bounded local controls.
- `api/agent_platform/surfaces/web.py`: Document optional line axes and scene handles in the scientific discovery contract.

## 2026-12-13 — Composable scientific Web presentation

- `api/agent_platform/surfaces/web.py`: Describe focused native scientific scenes, mathematical expression plots, animation controls and shared reactive values; route explicit diagram requests away from ASCII and unnecessary computer allocation.
- `web/frontend/src/GenerativeUI.jsx`: Validate and render bounded expression trees, SVG drawing primitives, function plots, MathML values and local shared controls; account for scientific panels in the existing rendering budget.
- `api/agent_platform/runtime.py`: Preserve independently useful scientific widgets during failed-operation reconciliation, with frontend validation and no external actions.
- `api/tests/test_native_harness_extensions.py`: Verify focused scientific catalog guidance and independent scientific widget recovery.

## 2026-12-13 — Google Workspace reconnect recovery

- `web/frontend/src/NativeMcpCenter.jsx`: Expose reconnect on inactive Google accounts when no active connection exists for that service; focus its explicit scope chooser and reset the authorization selection to that service only. Do not start OAuth or grant scopes until the user confirms.
- `web/frontend/tests/native-routing.spec.js`: Cover revoked Contacts recovery, focus, read-only defaults, preservation of Gmail, and no premature authorization.

## 2026-12-13 — Google Workspace stateless routing repair

- `api/agent_platform/mcp_host.py`: Use stateless transport for pinned Google endpoints and send Mcp-Method and applicable Mcp-Name routing headers; safely classify known HTTP 400 JSON-RPC failures; preserve signed grants, schema checks and explicit provider approval.
- `api/agent_platform/mcp_network_boundary.py`: Preserve fixed protocol rejection categories and provider/stage diagnostics without raw provider text.
- `apps/sandbox_runner/mcp_runner.mjs`: Accept fixed header mismatch and unsupported protocol-version receipts across the isolated execution boundary.
- `api/tests/test_mcp_interactive.py`: Assert exact routing headers on six service fixtures and known HTTP 400 classifications.
- `api/tests/mcp_egress_authenticated_ci.py`: Qualify six real public catalogs through isolated egress.
- `api/tests/mcp_egress_ci_fixture.py`: Pin six Google hosts in the disposable CI relay.
- `api/tests/mcp_egress_linux_canary.sh`: Run credential-free Workspace discovery alongside existing authenticated GitHub checks.

Supersedes the Google transport portion of PR #395 on current develop. No Langfuse, OAuth scope, account, or production configuration changes. Live authenticated execution remains a separate qualification gate.

## 2026-12-13 — Independent answer and effect reconciliation

- `api/agent_platform/harness.py`: Request a bounded independent answer draft after a failed operation, without replay or unsupported success claims.
- `api/agent_platform/runtime.py`: Retain structured independent prose and inert native presentation across multiple authoritative blockers, without exposing raw execution receipts.
- `api/agent_platform/execution_contract.py`: Separate presentation availability, observed tool execution and machine-checkable objective obligations in the receipt contract; preserve semantic verification limits.
- `api/agent_platform/first_party_chat.py`: Use the shared recovery path for computer, artifact and research failures; retain validated reconciliation enums on history restore.
- `web/frontend/src/GenerativeUI.jsx`: Permit additional validated inert explanation, comparison and progress widgets during failure recovery.
- `web/frontend/src/PersonalTemplate.jsx`: Display retained independent answers separately from unresolved operation and objective status.
- `api/tests/test_native_harness_extensions.py`: Verify repeatable prose recovery, separate execution and objective statuses, external approval precedence and closed receipt enums.

## 2026-12-13 — Native recovery path-specific qualification

- `api/agent_platform/first_party_chat.py`: Retain independent native response content when the computer execution outcome is unconfirmed.
- `api/agent_platform/runtime.py`: Extract bounded independent presentation after unsuccessful artifact delivery, retaining explicit failure receipts.
- `api/tests/test_native_harness_extensions.py`: Test native recovery and core schema availability without discovery.
- `apps/sandbox_runner/namespace_backend.test.mjs`: Exercise artifact export during concurrent read-only reaper polling.
- `web/frontend/src/GenerativeUI.jsx`: Admit inert recovery visuals and add interactive chart value inspection.
- `web/frontend/src/PersonalTemplate.jsx`: Render validated read-only recovery content in incomplete assistant responses.
- `web/frontend/tests/native-routing.spec.js`: Exercise chart recovery after a stream reset and restore it from conversation history.

## 2026-12-13 — Conversational visualization and independent recovery

- `api/agent_platform/surfaces/web.py`: Expose bounded core visual schemas directly; prefer native conversation visuals when adequate and discover advanced schemas on demand.
- `api/agent_platform/runtime.py` and `api/agent_platform/first_party_chat.py`: Preserve independent inert charts and tables after unconfirmed file/computer operations without claiming execution or delivery; retain conservative incomplete receipts.
- `web/frontend/src/GenerativeUI.jsx` and `web/frontend/src/PersonalTemplate.jsx`: Render validated read-only recovery visuals even after an execution blocker, with numeric scale, value inspection and accessible chart data.
- `apps/sandbox_runner/namespace_backend.mjs`: Avoid exclusive session locks during routine reaper reads; retain local and database fencing when reclaiming expired sessions. Log bounded conflict stages without raw provider data.
- `api/agent_platform/computer_run.py`: Log bounded operation and HTTP status for computer errors.
- `api/tests/test_native_harness_extensions.py`, `web/frontend/tests/native-routing.spec.js` and `apps/sandbox_runner/namespace_backend.test.mjs`: Add recovery, refresh and runner contention regression coverage; CI and live qualification required. Historical HTTP 409 is observed, but its exact cause is unconfirmed.

## 2026-12-13 — Slide layout accessibility

- `web/frontend/src/NativeFileLibrary.jsx`: Give the slide layout selector an explicit accessible name independent of its option text.
- `web/frontend/tests/native-routing.spec.js`: Select the slide layout by its named combobox in the browser acceptance fixture; preserve the shape and export assertions.

## 2026-12-13 — Native workspace response routing and safe shorthand

- `web/frontend/src/workspace-layout.js`: Normalize tree-only presentation proposals using the existing bounded validator and calculate reactive profit margins.
- `web/frontend/src/GenerativeUI.jsx`: Apply presentation normalization before strict validation and show percentage results in derived components.
- `api/agent_platform/surfaces/web.py`: Prioritize native application responses over standalone HTML for supported requests and supply complete layout/dashboard examples.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Test safe tree normalization and reactive margin values, including malformed inputs and zero denominators.
- `api/tests/test_harness_v2.py`: Import pytest for the existing workspace product binding negative cases.

## 2026-12-13 — Production chat workspace binding hotfix

- `api/agent_platform/harness.py`: Admit the complete trusted workspace dataset family alongside existing personal product bindings without relaxing unknown-tool or cross-surface restrictions.
- `api/tests/test_harness_v2.py`: Build the harness using the actual workspace tool factory and test complete, partial, duplicate, unknown and cross-surface combinations.

## 2026-12-13 — Path-specific release reconciliation records

- `api/agent_platform/artifact_formats.py`: Add bounded multi-sheet workbooks and charts, formatted Word runs and inline images, and positioned PowerPoint shapes with native readback checks.
- `api/agent_platform/native_workflows.py`: Admit reviewed recurring dataset updates with same-target revision bindings, preserving existing workflow authorization.
- `api/agent_platform/workflow_chains.py`: Validate literal dataset identities, typed scalar output bindings, and same-target revision references before dispatch.
- `api/agent_platform/workflow_providers.py`: Register the conversation-scoped saved dataset provider in the durable capability registry.
- `api/tests/test_native_workflows_postgres.py`: Add a PostgreSQL fixture for concurrent saves, scope isolation, and durable dataset readback.
- `api/tests/test_workflow_reference_contract.py`: Add fixtures for exact dataset identity, typed output bindings, and finite or recurring workflow revision requirements.

## 2026-12-13 — Reactive workspace release candidate expansion

- Reconciled 24 upstream commits into the draft integration branch, preserving upstream execution checkpoint, delivery-role and FE15 visual acceptance contracts. Verified unchanged and one-sided tree entries by Git object identity; no force push.
- `web/frontend/src/workspace-layout.js`, `web/frontend/src/WorkspaceDesk.jsx`, `web/frontend/src/GenerativeUI.jsx`, `api/agent_platform/first_party_chat.py`, `api/agent_platform/surfaces/web.py`: Nested tab/split groups with independent pane identity; compatible MCP App structured context import and explicit typed outbound reads through the same reviewed tool. No unrestricted app state sharing or external mutation.
- `api/agent_platform/artifact_formats.py`, `api/agent_platform/artifacts.py`, `web/frontend/src/NativeFileLibrary.jsx`: Multiple native workbook sheets and local charts, rich Word paragraphs and validated bounded inline images, and blank or standard slides with native positioned textboxes/shapes and approximate drag-to-move preview. Existing imported Office packages remain on their bounded package-preserving path; no arbitrary import-layout fidelity claim.
- `api/agent_platform/native_workflows.py`, `api/agent_platform/workflow_chains.py`, `api/agent_platform/harness.py`, `api/agent_platform/first_party_chat.py`: Confirmed recurring/event dataset mutations use a same-target revision binding, literal or earlier typed scalar output values and exact persisted readback. Existing authorization checks and no-blind-replay policy retained.
- `web/frontend/scripts/test-workspace-runtime.mjs`, `web/frontend/tests/native-routing.spec.js`, `api/tests/test_product_appearance.py`, `api/tests/test_shared_artifacts.py`, `api/tests/test_workflow_reference_contract.py`, `api/tests/test_native_workflows_postgres.py`: Add nested layout, typed MCP exchange, native artifact readback, multi-editor browser and real PostgreSQL concurrent-update fixtures.
- Verification: six pure JavaScript test cases passed in an isolated source-evaluation runtime (UTF-8 encoder shim supplied for the runtime; not a full browser). New API, browser and PostgreSQL fixtures are unexecuted here. Exact-head CI results unavailable. Staging Railway project contains no services. Full production acceptance, live provider testing, semantic acceptance of open-ended objectives and end-to-end performance comparison remain open. No merge or production deployment.


## 2026-12-13 — FE15 release reconciliation and strict visual gate

- `api/agent_platform/first_party_chat.py`: Include dispatched namespace operation records with no persisted runtime ID in bounded owner-scoped signed status checks. Derive the exact namespace ID from recorded trusted scope; missing or mismatched runner evidence remains unknown.
- `api/tests/test_fastapi_gateway.py`: Verify derived direct-process status lookup and non-disclosure of runtime identifiers.
- `.github/workflows/web.yml`: Pin the inspected successful FE15 reference run 49096087046 (artifact 16668861368), remove all initial intentional-change exemptions and enforce dimensions and one-percent pixel threshold across the sixteen captures. The reference expires 2027-03-13; refresh only through explicit reviewed pin. Captures cover initial viewport of internally scrolling product surfaces, not every interaction.
- Visual review: inspected the sixteen actual PNGs from the prior successful run. Mobile scroll and compact navigation are existing design constraints, not evidence of full visual perfection. Persistent interactive PTY, independent always-on desktop and per-process resource accounting remain distinct backend work.


- FE15: Reconcile the latest develop universal artifact transport and media recovery release with the graph builder, command console, runtime status tests and visual qualification. Both source changes and test additions retained; combined CI pending.

## 2026-12-13 — Explicit isolated computer storage mode

- `apps/sandbox_runner/scope.mjs`: Preserve explicit false storage mode separately from an omitted mode in signed allocation requests.
- `apps/sandbox_runner/namespace_backend.mjs`: Reject ambiguous mode on persistent-disk hosts while allowing explicitly isolated workflow allocations.
- `apps/sandbox_runner/scope.test.mjs`: Test omitted, explicit isolated, explicit persistent and malformed storage modes.
- `api/agent_platform/computer.py`: Send explicit isolated mode for trusted workflow allocations on namespace hosts.
- `api/agent_platform/native_workflows.py`: Mark reconstructed deterministic workflow computers as explicitly isolated.

## 2026-12-13 — Reconcile recovery with concurrent app continuation

- `api/agent_platform/first_party_chat.py`: Separate incomplete-run continuation from exact app authorization continuation; preserve stable checkpoint IDs and both history projections.
- `api/agent_platform/mcp_actions.py`: Combine artifact binding with provider-driven approval and native card action identity while preserving terminal approval persistence.
- `api/agent_platform/mcp_managed_catalog.py`: Retain native Workspace cards and origin request identity with trusted artifact binding.
- `web/frontend/src/workspace-controller.js`: Preserve native Workspace cards and distinct app authorization and incomplete-run continuations.
- `apps/sandbox_runner/Dockerfile.namespace`: Include both artifact binding and native Workspace result validation in isolated MCP runtime.

- `web/frontend/src/UiIcon.jsx`: Complete the known nine Google Workspace service artwork mappings by adding the Google Contacts mark from the selfh.st Icons catalog (https://github.com/selfhst/icons/blob/main/svg/google-contacts.svg), source blob a0884515af9e86be21d01a3f1d9c11dbf3fe4613. The catalog is CC-BY-4.0; Google retains trademark rights. All marks are local data images; unknown providers retain a neutral fallback. Source copies are not an assertion of provider endorsement or brand approval.

## 2026-12-13 — FE15 workflow builder and live runtime status accuracy

- `web/frontend/src/WorkflowReview.jsx`: Reuse graph authoring for fresh and revised tasks; support one-shot, recurring and supported event trigger intent, editable required output names, expected answer, and advanced deterministic chain JSON. All changes prepare an explicit unsent chat draft for current contract and authorization review.
- `web/frontend/src/NativeGoals.jsx`: Add new workflow builder and create-revision action from owner-scoped registered phase records; never modify or cancel the old schedule automatically.
- `api/agent_platform/native_workflows.py`: Return owner-visible objective, phase timing, acceptance and deterministic chain specifications for graph revision; no grant reuse or schedule mutation.
- `web/frontend/src/design-tokens.css`: Style graph trigger selection consistently with the product.
- `apps/sandbox_runner/namespace_backend.mjs`: Correct signed runtime status so an owned running namespace is not classified as expired and ambiguous nonlocal records remain unknown.
- `apps/sandbox_runner/namespace_backend.test.mjs`: Verify running, idle, expired, stopped and unknown runtime states using synthetic scoped records.
- `api/agent_platform/first_party_chat.py`: Expose whether a recorded allocation has a matching owner-scoped accepted chat request that can be cancelled; no raw runtime IDs or arbitrary process termination.
- `web/frontend/src/PersonalTemplate.jsx`: Request cancellation for eligible matched agent tasks, verify acknowledgement and distinguish requested stop from actual settlement.
- `web/frontend/tests/native-routing.spec.js`: Verify task-page workflow construction, clone-to-draft handoff and actual local provider image decoding in the responsive screenshot matrix.
- Remaining production limits: isolated commands are bounded per operation, not an interactive PTY or always-on remote desktop; per-namespace CPU/RAM telemetry and arbitrary active process termination require a separate execution-control contract. Production acceptance pending.


## 2026-12-13 — FE15 interactive graph, provider artwork, isolated command console and pixel comparisons

- `web/frontend/src/WorkflowReview.jsx`: Draw actual declared dependency edges, add drag reorder with topological validation and keyboard fallback; preserve explicit fresh-review boundary for edits.
- `web/frontend/src/NativeGoals.jsx`: Display recorded workflow dependency graphs alongside phase receipts.
- `api/agent_platform/native_workflows.py`: Return declared phase dependencies in the owner-scoped status projection.
- `web/frontend/src/UiIcon.jsx`: Vendor 11 source-pinned SVG artwork copies from theSVG, including 2026 Google Workspace refresh, Linear, Notion and Slack. Render as data-image assets, never inline untrusted markup or external browser requests. Google Contacts remains a pictogram; provider trademark terms still apply.
- `api/agent_platform/first_party_chat.py`: Add authenticated one-command isolated console using existing computer feature gates, admission policy, signed transport and cleanup receipts. No interactive PTY, host shell, automatic replay or arbitrary provider identifier.
- `web/frontend/src/PersonalTemplate.jsx`: Add explicit command console, bounded output, cleanup outcome and uncertain-operation messaging.
- `web/frontend/src/design-tokens.css`: Style actual graph edges/nodes and isolated command output.
- `web/frontend/tests/native-routing.spec.js`: Test graph topology and direct command interaction without implicit writes; retain all screenshot fixture surfaces.
- `web/tests/test_native_first_party_proxy.py`: Cover the new command proxy and cross-origin rejection.
- `api/tests/test_fastapi_gateway.py`: Cover route mount, owner-scoped bounded command execution and sanitized output projection.
- `.github/workflows/web.yml`: Compare all sixteen screenshots against the immutable prior passing reference (run 49093871971), produce pixel-difference PNGs and summary. Initial intentionally changed surfaces require review; set DZ_VISUAL_BASELINE_RUN_ID to a reviewed run for strict comparison of every surface. Reference artifacts expire; renew explicitly after review, never silently update. 
- Qualification: latest changes need CI and production acceptance. Registered workflows are still immutable; arbitrary runtime termination and resource telemetry are not implemented.


## 2026-12-13 — Cross-dataset and durable application integration

- `web/frontend/src/workspace-layout.js`, `web/frontend/src/GenerativeUI.jsx`, `api/agent_platform/surfaces/web.py`: Add exact recorded structured MCP result projection into shared typed datasets (explicit user import), and reactive numeric comparisons across two matching datasets. Neither feature introduces executable generated code or external write authority.
- `api/agent_platform/first_party_chat.py`: Persist saved dataset kinds, discover exact existing conversation dataset identities, and bind bounded revision-checked writes to confirmed finite workflows. Older rows without a recorded kind require an explicit editor save before durable mutation.
- `api/agent_platform/native_workflows.py`, `api/agent_platform/workflow_chains.py`, `api/agent_platform/workflow_providers.py`: Rebind saved-dataset operations in the trusted phase, require exact target and literal values, require revision references to the same target, and reject recurring/event use until separately qualified. Require finite-plan confirmation for writes; recheck owner and live session authority. No arbitrary provider mutation or blind replay.
- `api/agent_platform/execution_contract.py`: Require positive structural readback evidence for verified checks; missing evidence remains unconfirmed.
- `web/frontend/scripts/test-workspace-runtime.mjs`, `api/tests/test_workflow_reference_contract.py`, `api/tests/test_harness_v2.py`: Add projection, comparison, chain scope, stale revision, and positive-evidence fixtures.
- Verification: four pure JavaScript test cases executed against fetched source in an isolated JS runtime; all passed. Exact-head GitHub Actions, integrated API and browser tests, PostgreSQL/Hatchet staging qualification, authenticated acceptance and visual/performance review are outstanding. No merge or deployment.


## 2026-12-13 — Reactive workspace runtime follow-up

- `api/agent_platform/harness.py`, `api/tests/test_harness_v2.py`: Correct discovery middleware constructor and initialize graph-local locks/timing; exercise coalescing, failures, telemetry and graph isolation.
- `api/agent_platform/office_package_editor.py`, `api/tests/test_shared_artifacts.py`: Preserve standard PPTX printer-settings parts with exact content-type checks; retain active-package rejection.
- `api/agent_platform/artifact_formats.py`, `api/agent_platform/artifacts.py`, `web/frontend/src/workbook-calc.js`: Support bounded local AVERAGE, MIN, MAX and COUNT ranges in addition to SUM/arithmetic, with backend value checking, dependency validation and browser recalculation.
- `web/frontend/src/NativeFileLibrary.jsx`: Add retained-source document sections/table editing, slide ordering and chart-data editing, and workbook column number formats.
- `web/frontend/src/workspace-state.js`: Refresh clean saved datasets on focus or a bounded visible-view interval, retain dirty drafts, and avoid duplicate shared reads.
- `web/frontend/scripts/test-workspace-runtime.mjs`, `web/frontend/tests/native-routing.spec.js`, `api/tests/test_shared_artifacts.py`: Add workbook range and document section/table regression fixtures.
- Verification: changes committed to draft PR #388; exact-head CI, real-account qualification, visual review and performance benchmarks remain required. No production deployment or new authorization grant. General imported Office layout editing, generalized native/MCP binding, and durable application mutations remain open.

- `web/frontend/tests/native-routing.spec.js`: Update mobile homepage browser test for current capability grid, production availability and no horizontal overflow; replace obsolete chip-group assertions. Browser CI pending.

## 2026-12-13 — Public product positioning refresh

- `web/frontend/src/HomeTemplate.jsx`: Replace outdated AI Mesh, Project IC and early-access marketing with the deployed Personal workspace, multimodal inputs, artifacts, MCP/native app integrations, isolated code, adaptive UI and supported durable workflows. Preserve account-aware sign-in, canonical routes, runtime indicators, responsive layout and Operly's separate ownership. No authorization or runtime changes.
- `web/frontend/index.html`: Align page title, search description and social metadata with current product positioning.
- `web/frontend/scripts/check-build.mjs`: Assert production availability copy, capability/workflow navigation and absence of retired marketing terminology in prerendered homepage output.
- `README.md`, `web/README.md`, `web/frontend/README.md`: Align public and contributor-facing product descriptions; retain engineering constraints and distinguish production availability from independently verified feature readiness.
- Verification: source transformation and readback; build, CI, live deployment and feature-level acceptance not established by this change.


## 2026-12-13 — Recovery boundary regressions and foreground receipt persistence

- `api/agent_platform/native_workflows.py`: Preserve confirmed cleanup wait, persist observed foreground MCP receipts earlier, or add isolation and archive rejection regressions.
- `api/agent_platform/mcp_actions.py`: Preserve confirmed cleanup wait, persist observed foreground MCP receipts earlier, or add isolation and archive rejection regressions.
- `apps/sandbox_runner/namespace_backend.test.mjs`: Preserve confirmed cleanup wait, persist observed foreground MCP receipts earlier, or add isolation and archive rejection regressions.
- `api/tests/test_workflow_capability_bindings.py`: Preserve confirmed cleanup wait, persist observed foreground MCP receipts earlier, or add isolation and archive rejection regressions.

CI and production qualification pending.

## 2026-12-13 — Provider-neutral effect reconciliation

- `api/agent_platform/workflow_chains.py`: Persist exact-attempt effect observations, reconcile trusted readback proofs and schedule bounded non-replaying reconciliation wakes.
- `api/agent_platform/native_workflows.py`: Persist exact-attempt effect observations, reconcile trusted readback proofs and schedule bounded non-replaying reconciliation wakes.
- `api/agent_platform/mcp_actions.py`: Persist exact-attempt effect observations, reconcile trusted readback proofs and schedule bounded non-replaying reconciliation wakes.
- `api/agent_platform/media_tools.py`: Persist exact-attempt effect observations, reconcile trusted readback proofs and schedule bounded non-replaying reconciliation wakes.
- `api/agent_platform/artifacts.py`: Persist exact-attempt effect observations, reconcile trusted readback proofs and schedule bounded non-replaying reconciliation wakes.
- `api/agent_platform/computer_artifacts.py`: Persist exact-attempt effect observations, reconcile trusted readback proofs and schedule bounded non-replaying reconciliation wakes.
- `api/tests/test_workflow_capability_bindings.py`: Persist exact-attempt effect observations, reconcile trusted readback proofs and schedule bounded non-replaying reconciliation wakes.
- `api/agent_platform/effect_reconciliation.py`: Persist exact-attempt effect observations, reconcile trusted readback proofs and schedule bounded non-replaying reconciliation wakes.

Provider response is not business-effect verification; unknown provider effects remain blocked. Tests added, qualification pending.

## 2026-12-13 — Isolated computer workspace reconstruction

- `api/agent_platform/workflow_chains.py`: Capture encrypted bounded isolated workspace state at settled computer steps and restore it after confirmed cleanup and fresh admission.
- `api/agent_platform/native_workflows.py`: Capture encrypted bounded isolated workspace state at settled computer steps and restore it after confirmed cleanup and fresh admission.
- `api/agent_platform/first_party_chat.py`: Capture encrypted bounded isolated workspace state at settled computer steps and restore it after confirmed cleanup and fresh admission.
- `apps/sandbox_runner/namespace_backend.mjs`: Capture encrypted bounded isolated workspace state at settled computer steps and restore it after confirmed cleanup and fresh admission.
- `api/tests/test_workflow_capability_bindings.py`: Capture encrypted bounded isolated workspace state at settled computer steps and restore it after confirmed cleanup and fresh admission.
- `api/agent_platform/computer_workspace_recovery.py`: Capture encrypted bounded isolated workspace state at settled computer steps and restore it after confirmed cleanup and fresh admission.

Shared personal disks are not overwritten. Snapshot size, storage and filesystem bounds apply; tests pending.

## 2026-12-13 — Automatic stale request reconciliation

- `api/agent_platform/first_party_chat.py`: Lease interrupted foreground requests for existing worker maintenance and reconcile exact persisted evidence without inference or tool dispatch.
- `api/agent_platform/native_workflows.py`: Lease interrupted foreground requests for existing worker maintenance and reconcile exact persisted evidence without inference or tool dispatch.
- `api/tests/test_first_party_request_ledger.py`: Lease interrupted foreground requests for existing worker maintenance and reconcile exact persisted evidence without inference or tool dispatch.

No replay of uncertain external effects; verification pending.

## 2026-12-13 — Persistent client continuation

- `api/agent_platform/first_party_chat.py`: Restore incomplete request identity and expose a scoped new-turn continuation action after reload.
- `web/frontend/src/workspace-controller.js`: Restore incomplete request identity and expose a scoped new-turn continuation action after reload.
- `web/frontend/src/PersonalTemplate.jsx`: Restore incomplete request identity and expose a scoped new-turn continuation action after reload.
- `api/tests/test_first_party_request_ledger.py`: Restore incomplete request identity and expose a scoped new-turn continuation action after reload.

No silent action replay; crash-recovered responses explicitly request reconciliation. CI and UI qualification pending.

## 2026-12-13 — Foreground checkpoint crash reconciliation

- `api/agent_platform/native_workflows.py`: Recover exact interrupted request evidence without replay, and initialize chain checkpoints only after phase admission.
- `api/agent_platform/first_party_chat.py`: Recover exact interrupted request evidence without replay, and initialize chain checkpoints only after phase admission.
- `api/tests/test_first_party_request_ledger.py`: Recover exact interrupted request evidence without replay, and initialize chain checkpoints only after phase admission.

Legacy non-correlatable checkpoints remain unconfirmed; no external mutation is automatically replayed.

## 2026-12-13 — Crash-safe deterministic chain checkpoints

- `api/agent_platform/workflow_chains.py`: Persist encrypted dispatch fences and completed step receipts; resume undispatched non-VM steps and recover completed VM chains.
- `api/agent_platform/native_workflows.py`: Persist encrypted dispatch fences and completed step receipts; resume undispatched non-VM steps and recover completed VM chains.
- `api/agent_platform/first_party_chat.py`: Persist encrypted dispatch fences and completed step receipts; resume undispatched non-VM steps and recover completed VM chains.
- `api/tests/test_workflow_capability_bindings.py`: Persist encrypted dispatch fences and completed step receipts; resume undispatched non-VM steps and recover completed VM chains.

Unknown effects and missing VM state remain non-replayable. CI and crash injection pending.

## 2026-12-13 — Bounded recurring multimedia resource scope

- `api/agent_platform/native_workflows.py`: Allow explicitly reviewed deterministic multimedia trigger plans under existing media and sandbox admission, expose resource scope at confirmation, test denial.
- `api/agent_platform/hatchet_cron.py`: Allow explicitly reviewed deterministic multimedia trigger plans under existing media and sandbox admission, expose resource scope at confirmation, test denial.
- `api/agent_platform/hatchet_library_events.py`: Allow explicitly reviewed deterministic multimedia trigger plans under existing media and sandbox admission, expose resource scope at confirmation, test denial.
- `api/agent_platform/first_party_chat.py`: Allow explicitly reviewed deterministic multimedia trigger plans under existing media and sandbox admission, expose resource scope at confirmation, test denial.
- `web/frontend/src/WorkflowReview.jsx`: Allow explicitly reviewed deterministic multimedia trigger plans under existing media and sandbox admission, expose resource scope at confirmation, test denial.
- `api/tests/test_workflow_capability_bindings.py`: Allow explicitly reviewed deterministic multimedia trigger plans under existing media and sandbox admission, expose resource scope at confirmation, test denial.

No live scheduler or provider test yet.

## 2026-12-13 — Narration-timed storyboard composition

- `api/agent_platform/media_composition.py`: Compose ordered visual and narration pairs using measured per-scene durations and verify final streams.
- `api/agent_platform/workflow_chains.py`: Compose ordered visual and narration pairs using measured per-scene durations and verify final streams.
- `api/agent_platform/harness.py`: Compose ordered visual and narration pairs using measured per-scene durations and verify final streams.
- `api/tests/test_cross_capability_media.py`: Compose ordered visual and narration pairs using measured per-scene durations and verify final streams.

Structural timeline evidence only; semantic review remains separate.

## 2026-12-13 — Artifact delivery roles and explicit continuation

- `api/agent_platform/artifacts.py`: Persist run-scoped delivery classifications or recover explicitly requested incomplete-run artifacts without replaying uncertain execution.
- `api/agent_platform/first_party_chat.py`: Persist run-scoped delivery classifications or recover explicitly requested incomplete-run artifacts without replaying uncertain execution.
- `api/agent_platform/harness.py`: Persist run-scoped delivery classifications or recover explicitly requested incomplete-run artifacts without replaying uncertain execution.
- `api/tests/test_cross_capability_media.py`: Persist run-scoped delivery classifications or recover explicitly requested incomplete-run artifacts without replaying uncertain execution.

Client continuation UI and crash-resume authority remain separate acceptance gates.

## 2026-12-13 — Durable artifact-to-MCP actions

- `api/agent_platform/mcp_actions.py`: Bind immutable approved workflow action identity and selected/generated file references without putting bytes into the plan.
- `api/agent_platform/workflow_providers.py`: Bind immutable approved workflow action identity and selected/generated file references without putting bytes into the plan.
- `api/agent_platform/native_workflows.py`: Bind immutable approved workflow action identity and selected/generated file references without putting bytes into the plan.
- `api/tests/test_workflow_capability_bindings.py`: Bind immutable approved workflow action identity and selected/generated file references without putting bytes into the plan.

Finite workflows only qualified in design; recurring media and live tests remain pending.

## 2026-12-13 — Adaptive inference and media workflow composition

- `api/agent_platform/harness.py`: Add bounded adaptive inference, pageable current-turn evidence or deterministic media workflow contracts without replaying effects.
- `api/agent_platform/progress_guard.py`: Add bounded adaptive inference, pageable current-turn evidence or deterministic media workflow contracts without replaying effects.
- `api/agent_platform/workflow_chains.py`: Add bounded adaptive inference, pageable current-turn evidence or deterministic media workflow contracts without replaying effects.
- `api/agent_platform/native_workflows.py`: Add bounded adaptive inference, pageable current-turn evidence or deterministic media workflow contracts without replaying effects.
- `api/agent_platform/media_composition.py`: Add bounded adaptive inference, pageable current-turn evidence or deterministic media workflow contracts without replaying effects.
- `api/tests/test_cross_capability_media.py`: Add bounded adaptive inference, pageable current-turn evidence or deterministic media workflow contracts without replaying effects.

Offline qualification pending; no runtime deployment claimed.

## 2026-12-13 — Schema-bound artifact interoperability

- `api/agent_platform/mcp_artifact_binding.py`: Generalize authorized artifact reference paths and preserve ordinary argument limits; update recovery and provider-neutral regressions.
- `api/agent_platform/mcp_actions.py`: Generalize authorized artifact reference paths and preserve ordinary argument limits; update recovery and provider-neutral regressions.
- `api/agent_platform/mcp_managed_catalog.py`: Generalize authorized artifact reference paths and preserve ordinary argument limits; update recovery and provider-neutral regressions.
- `api/agent_platform/mcp_broker.py`: Generalize authorized artifact reference paths and preserve ordinary argument limits; update recovery and provider-neutral regressions.
- `api/agent_platform/mcp_network_boundary.py`: Generalize authorized artifact reference paths and preserve ordinary argument limits; update recovery and provider-neutral regressions.
- `api/agent_platform/mcp_host.py`: Generalize authorized artifact reference paths and preserve ordinary argument limits; update recovery and provider-neutral regressions.
- `api/agent_platform/computer.py`: Generalize authorized artifact reference paths and preserve ordinary argument limits; update recovery and provider-neutral regressions.
- `apps/sandbox_runner/mcp_runner.mjs`: Generalize authorized artifact reference paths and preserve ordinary argument limits; update recovery and provider-neutral regressions.
- `apps/sandbox_runner/server.mjs`: Generalize authorized artifact reference paths and preserve ordinary argument limits; update recovery and provider-neutral regressions.
- `api/tests/test_first_party_agent_stream.py`: Generalize authorized artifact reference paths and preserve ordinary argument limits; update recovery and provider-neutral regressions.
- `api/tests/test_mcp_artifact_binding.py`: Generalize authorized artifact reference paths and preserve ordinary argument limits; update recovery and provider-neutral regressions.
- `apps/sandbox_runner/tests/mcp_artifact_transport.test.mjs`: Generalize authorized artifact reference paths and preserve ordinary argument limits; update recovery and provider-neutral regressions.

Generic binary and text binding is limited to existing authenticated SDK-auto foreground action grants; no new provider authority. Live qualification pending.

## 2026-12-13 — Universal artifact and media interoperability

- `api/agent_platform/artifacts.py`: Resolve authorized selected and same-run ready artifacts with immutable provenance checks.
- `api/agent_platform/computer.py`: Expose deterministic media probe and composition operations through existing computer authority.
- `api/agent_platform/computer_artifacts.py`: Resolve same-run artifact references through the scoped computer boundary.
- `api/agent_platform/first_party_chat.py`: Bind authenticated run artifact context to foreground MCP action preparation.
- `api/agent_platform/harness.py`: Bound inference recovery attempts without repeating completed tool invocations.
- `api/agent_platform/mcp_actions.py`: Resolve reviewed attachment references at execution using pinned immutable metadata.
- `api/agent_platform/mcp_artifact_binding.py`: Define reviewed provider-specific artifact binding and bounded Gmail attachment materialization.
- `api/agent_platform/mcp_broker.py`: Carry verified artifact-bound operations across the existing MCP dispatch boundary.
- `api/agent_platform/mcp_host.py`: Support the reviewed attachment transport without raising ordinary model argument limits.
- `api/agent_platform/mcp_managed_catalog.py`: Advertise reviewed artifact binding metadata on the authorized action surface.
- `api/agent_platform/mcp_network_boundary.py`: Route reviewed attachment operations through a signed isolated execution channel.
- `api/agent_platform/media_composition.py`: Provide deterministic FFmpeg probing, muxing and duration and decode validation.
- `api/agent_platform/media_tools.py`: Reuse scoped run artifact resolution for media tool inputs.
- `api/tests/test_cross_capability_media.py`: Exercise run-scoped artifact access, composition validation and inference recovery.
- `api/tests/test_mcp_artifact_binding.py`: Exercise reviewed attachment binding, immutable metadata and authority failures.
- `apps/sandbox_runner/Dockerfile.namespace`: Package required attachment binding dependency in the isolated runner image.
- `apps/sandbox_runner/mcp_runner.mjs`: Enforce separate reviewed artifact transport constraints on the private runner.
- `apps/sandbox_runner/server.mjs`: Expose signed private artifact operation route without widening ordinary requests.
- `apps/sandbox_runner/tests/mcp_artifact_transport.test.mjs`: Exercise private attachment route size, destination and action constraints.
- `apps/sandbox_runner/package.json`: Include the new artifact transport regression in the standard runner test command.

CI and live qualification pending; no production readiness inferred.

- `web/frontend/tests/native-routing.spec.js`: Add authenticated synthetic desktop/mobile screenshot matrix for homepage, composer, apps, files, tasks, computer, customization and account settings; assert no root horizontal overflow and required controls. Captures are review evidence, not approved pixel goldens.
- `.github/workflows/web.yml`: Publish FE15 screenshot artifacts on success or failure so visual review evidence remains available; no production credential use. CI pending.


## 2026-12-13 — FE15 second increment: workflow editing and live computer controls

- `web/frontend/src/WorkflowReview.jsx`: Graph-like local editor for objectives, phase ordering, dependencies and timing; edited draft is placed in chat for fresh agent validation and review, never sent automatically or substituted for the frozen confirmed proposal.
- `web/frontend/src/design-tokens.css`: Style the workflow draft nodes, selected phase and keyboard-accessible form controls.
- `api/agent_platform/first_party_chat.py`: Add owner-scoped on-demand signed runner status projection, limited to four recent known allocations, and mutation-authenticated one-allocation idle/stale reconciliation. No raw runner credentials or identifiers exposed; unconfirmed status remains unknown. No general session start, arbitrary stop, terminal or telemetry added.
- `web/frontend/src/PersonalTemplate.jsx`: Explicit live status checks and confirmed idle/stale reconciliation action, with session-scoped cancellation and recorded status kept separate from signed runtime evidence.
- `web/frontend/tests/native-routing.spec.js`: Test graph edits without submission and preserve exact frozen proposal confirmation; expand computer disclosure before assertions and check the live status fixture.
- `web/tests/test_native_first_party_proxy.py`: Exercise owner-route proxy and mutation origin rejection for computer controls.
- `api/tests/test_fastapi_gateway.py`: Verify new routes, signed status projection and owner-only reconciliation delegation.
- Qualification: code changes and tests committed; CI and real runner acceptance pending. The editor does not edit a registered workflow in place.


## 2026-12-13 — FE15 product experience consolidation, first increment

- `web/frontend/src/UiIcon.jsx`: Shared provider display names, local service-specific Google pictograms and file-type icons; no third-party asset requests or changes to provider identifiers.
- `web/frontend/src/NativeMcpCenter.jsx`: Group Google accounts, make readable names searchable, separate selection and independent permission controls, disclose token expiry under connection details. Existing account-specific authorization, scope consent and disconnect handlers unchanged.
- `web/frontend/src/NativeGoals.jsx`: Prefer short task titles, otherwise truncate only visible summaries and preserve full request disclosure and search. Existing recorded progress, receipts, connector grants and cancellation/resume actions unchanged.
- `web/frontend/src/NativeFileLibrary.jsx`: Type-specific file visuals and visible small static image thumbnails through the existing authorized bounded reader; abort and revoke object URLs on lifecycle changes. No new file routes, edits or mutation authority.
- `web/frontend/src/PersonalTemplate.jsx`: Put computer actions first; disclose recorded allocation metrics under technical details, keeping unresolved cleanup notice visible. No live terminal, telemetry or session lifecycle added.
- `web/frontend/src/WorkspaceControls.jsx`: Sort connected apps first, searchable raw IDs and readable names, independently scrollable app choices. Preserve actual MCP selection and account routing.
- `web/frontend/src/AppearanceSettings.jsx`: Larger illustrative preview, live draft feedback and grouped appearance/navigation controls; retain explicit revision-checked save, cancellation and local device settings.
- `web/frontend/src/design-tokens.css`: Shared secondary-surface visual hierarchy, file and app grids, accessible permission rows, responsive appearance layout and consistent settings styling. Preserve user appearance tokens.
- `web/workspace.css`: Compact composer menu and independently scrollable app results; preserve existing attachment controls and app selection.
- `web/frontend/tests/native-routing.spec.js`: Extend existing authenticated fixture tests for file visuals and appearance preview. Existing selection, file editing and task receipt tests retained.
- Verification: source inspection and GitHub readback only at authoring; full build, browser CI, screenshot comparison and production acceptance pending. The scope is first-increment UX consolidation, not a claim of full FE15 qualification.


## 2026-12-13 — Typed application browser and responsive regression

- `web/frontend/src/GenerativeUI.jsx`: Correct text dataset save availability while keeping typed validation.
- `web/frontend/src/design-tokens.css`: Improve narrow-screen editor, record and checklist presentation and touch targets.
- `web/frontend/tests/native-routing.spec.js`: Exercise shared text editing, persistence and mobile overflow, and capture desktop/mobile screenshots in the test runner.
- `api/agent_platform/artifact_http.py`: Retain the no-source response for non-Office formats.

## 2026-12-13 — Explicit objective evidence and discovery timing

- `api/agent_platform/execution_contract.py`: Project separately verified artifact/structure obligations and observed execution methods without declaring semantic objective success.
- `api/agent_platform/first_party_chat.py`: Attach checked requirements to committed receipts and restore bounded evidence in history.
- `web/frontend/src/PersonalTemplate.jsx`: Present per-requirement verification and missing evidence.
- `api/agent_platform/harness.py`: Coalesce identical pure documentation calls inside a graph and record measured cache/handler duration; never cache live authorization or provider data.
- `api/agent_platform/run_telemetry.py`: Allow fixed discovery timing events without recording arguments or credentials.
- `api/tests/test_harness_v2.py`: Exercise separate verified, observed and unconfirmed requirement states.

## 2026-12-13 — Typed reactive datasets

- `api/agent_platform/first_party_chat.py`: Validate bounded text, boolean and task state alongside legacy numeric values in revision-checked storage.
- `web/frontend/src/workspace-state.js`: Share and persist typed dataset values without altering legacy numeric identities.
- `web/frontend/src/GenerativeUI.jsx`: Add reactive text editors and record views, shared checklists and progress views.
- `api/agent_platform/surfaces/web.py`: Advertise typed reactive component contracts.
- `api/tests/test_product_appearance.py`: Cover typed state validation and rejected invalid values.

## 2026-12-13 — Bounded original Office package editing

- `api/agent_platform/office_package_editor.py`: Validate bounded non-active OOXML packages, edit exact text runs and scalar cells, preserve unrelated parts and verify edited values without executing content.
- `api/agent_platform/artifact_http.py`: Expose original-package edit fields when retained structured source is absent and publish explicit immutable owner-scoped revisions.
- `api/tests/test_shared_artifacts.py`: Exercise package-preserving DOCX/PPTX/XLSX edits, formula-like literal text and active-package rejection.
- `web/frontend/src/NativeFileLibrary.jsx`: Expose explicit original Office package edit and immutable copy publication, with paginated fields, dirty-state prompts and receipt validation.

## 2026-12-13 — Application regression and graph-local discovery reuse

- `web/frontend/tests/native-routing.spec.js`: Require stopped status after incomplete execution and exercise independent reactive panes and response-bound restoration.
- `web/frontend/src/workspace-layout.js`: Align maximum dynamic component count with the backend.
- `api/agent_platform/harness.py`: Reuse identical successful pure documentation reads within one bound graph; never reuse provider responses, grants or mutations.

## 2026-12-13 — Response-bound application composition

- `api/agent_platform/first_party_chat.py`: Validate response-bound component layout and require completed owner/conversation request for explicit saves.
- `api/agent_platform/surfaces/web.py`: Advertise typed application composition, shared datasets and bounded native result views.
- `api/tests/test_product_appearance.py`: Exercise application binding and reject cross-conversation reusable project saves.
- `web/frontend/src/workspace-layout.js`: Validate dynamic component IDs and preserve exact response binding during docking.
- `web/frontend/src/GenerativeUI.jsx`: Validate application descriptors and render shared dataset views without executing generated code.
- `web/frontend/src/WorkspaceDesk.jsx`: Resolve original response for independently docked components and preserve conversation scope.
- `web/frontend/src/design-tokens.css`: Style generated application panes, task boards and shared totals.

## 2026-12-13 — Recursive workspace composition and docking

- `api/agent_platform/first_party_chat.py`, `api/agent_platform/surfaces/web.py`, `api/tests/test_product_appearance.py`, `web/frontend/src/workspace-layout.js`: bounded declarative split/tab tree, legacy compatibility, exact registered panel validation and revision-preserving persistence.
- `web/frontend/src/WorkspaceDesk.jsx`, `web/frontend/src/GenerativeUI.jsx`, `web/frontend/src/design-tokens.css`: computed split geometry, tab selection, keyboard-accessible docking controls and edge/center drop targets, nested layout thumbnails, compact application-shell styling.
- `web/frontend/scripts/test-workspace-runtime.mjs`, `web/frontend/package.json`: pure layout tests in frontend CI. Tab selection remains a local view preference. No generated code or unrestricted provider binding.

## 2026-12-13 — Exact result composition and execution reporting

- `web/frontend/src/GenerativeUI.jsx`, `web/frontend/src/WorkspaceDesk.jsx`, `web/frontend/src/PersonalTemplate.jsx`, `web/frontend/src/McpAppHost.jsx`, `api/agent_platform/surfaces/web.py`: compose exact-response artifact previews/editors and reviewed app-result views in the workspace; maintain explicit user activation and existing app authorization boundaries.
- `api/agent_platform/first_party_chat.py`: retain editable-source availability in live and restored artifact receipts without exposing editor source or changing byte-integrity checks.
- `web/frontend/src/PersonalTemplate.jsx`: distinguish plan claims from unconfirmed completion after failed or uncertain execution. `web/frontend/src/workspace-state.js`: avoid silently rebasing a first-load edit over existing saved values.

## 2026-12-13 — Saved reactive worksheet values

- `api/agent_platform/first_party_chat.py`, `api/main.py`: isolated readiness, bounded numeric widget state, owner/conversation/completed response association, explicit revision-checked save and quota; never a tool invocation.
- `web/frontend/src/workspace-state.js`, `web/frontend/src/GenerativeUI.jsx`, `web/frontend/tests/native-routing.spec.js`, `api/tests/test_product_appearance.py`: restore and explicitly save shared worksheet values, conflict handling, browser fixture exercises refresh persistence and validation. General widget-state persistence is not yet implemented.

## 2026-12-13 — Workspace runtime incremental qualification

- `api/agent_platform/artifacts.py`, `api/agent_platform/first_party_chat.py`, `api/agent_platform/harness.py`, `api/agent_platform/product_appearance.py`, `api/agent_platform/surfaces/web.py`, `api/agent_platform/tool_outcomes.py`, `api/main.py`, `api/tests/test_product_appearance.py`: retained-source metadata, scoped layout and revision APIs, model guidance and failure classification.
- `web/frontend/src/GenerativeUI.jsx`, `web/frontend/src/NativeFileLibrary.jsx`, `web/frontend/src/PersonalTemplate.jsx`, `web/frontend/src/WorkspaceDesk.jsx`, `web/frontend/src/workbook-calc.js`, `web/frontend/src/workspace-state.js`, `web/frontend/tests/native-routing.spec.js`: reactive worksheets, artifact editor, calculation and scope regression. Add missing CSRF fixture cookie rather than bypassing auth.
- `web/frontend/src/workspace-layout.js`, `api/agent_platform/first_party_chat.py`: optional validated columns of vertically stacked registered panels, preserving legacy flat layouts.

## 2026-12-13 — Reactive workspace foundation (increment 1)

- `api/agent_platform/product_appearance.py`, `first_party_chat.py`: fence foreground task layout requests from account-wide workspace preset writes. Explicit global defaults and manual Customize remain available; existing approved durable workflow scope is unchanged.
- `api/agent_platform/surfaces/web.py`, `web/frontend/src/GenerativeUI.jsx`, `WorkspaceDesk.jsx`, `workspace-state.js`: add bounded numeric worksheet with shared chart/table/total state, promote nested response widgets into Work Area, and preview actual registered panel order. Scope working values to authenticated session/conversation/request/widget path. Worksheet values are session-local, not durable file revisions; refresh clears them. Explicit chat layouts now persist independently with revision checks when the separate storage readiness gate is available; older servers retain labeled session-local fallback. No account or project write is needed.
- `web/frontend/src/design-tokens.css`: improve layout preview thumbnails and narrow workspace header behavior.
- `api/main.py`, `first_party_chat.py`: independent readiness and owner/revision checked persistence for explicit per-conversation layouts, with separate project state. `NativeFileLibrary.jsx`, `PersonalTemplate.jsx`, `artifacts.py`: expose retained-source editing directly from conversation artifacts; independently verify owner-scoped source on open. `workbook-calc.js`: safe bounded local SUM and arithmetic recalculation and updated expected formula values on save, not arbitrary imported Excel editing. `harness.py`: add planning, duplicate publication and repeat discovery guidance; no generalized discovery caching in this increment. `tool_outcomes.py`: classify appearance errors as failed rather than returned.
- Add regression cases for task/global separation, nested worksheet synchronization, conversation layout persistence, and native workbook recalculation. CI and live acceptance pending. No Google provider changes, no generic layout tree, no full workbook engine or server-side widget persistence in this increment.

## 2026-12-13 — UI integration reconciliation with durable capability registry

- Reconcile develop's external workflow delegation, live MCP discovery and safe wire diagnostics with result-bound Apps, native workspace layouts, and editor changes. Retain literal appearance patch validation, exact finite-plan confirmation and live Personal session checks; allow upstream's explicitly approved bounded deterministic recurring/event appearance changes, and use the shared durable registry for binding. No production qualification inferred from reconciliation.

## 2026-12-13 — UI12 real-session workspace acceptance runner

- `web/frontend/scripts/live-acceptance.mjs`: add staging-only workspace case with explicit dedicated unassigned conversation, independent same-owner desktop/mobile-emulated logins, real project revision and owner isolation checks, and verified temporary-project cleanup. No live run yet; physical-device and native Android acceptance remain separate.
- `web/frontend/scripts/README.md`: document isolated fixture prerequisites and precise evidence scope.

## 2026-12-13 — UI08 specialized editing and integration reconciliation

- `web/frontend/src/NativeFileLibrary.jsx`: Add bounded CSV grid editing, source-preserving top-level JSON value edits and sanitized Markdown live preview. Reuse owner-scoped immutable revision publication; retain raw source fallback. CSV grid normalizes quoting/record separators; formula-like values are never evaluated. JSON field edits need explicit apply/discard before save. Markdown preview disallows active and external elements.
- `web/frontend/tests/native-routing.spec.js`: Exercise quoted/multiline CSV, duplicate JSON keys and exact large integers, explicit save/cancel and sanitized Markdown preview with synthetic authenticated file receipts.
- `api/agent_platform/first_party_chat.py`, `api/agent_platform/harness.py`, `api/agent_platform/mcp_broker.py`, `api/agent_platform/mcp_managed_catalog.py`: Reconcile develop's credential-free public foreground MCP catalog with existing authenticated result-bound Apps and mixed-read discovery. Anonymous reads do not create app-view result receipts or grant unattended authority.
- Preserve develop's adapter, universal catalog tests and onboarding notes. No merge to develop, flag changes or deployment.

14 isolated parser checks passed before integration. Browser, full CI, provider interoperability, cross-device and production qualification remain pending.

## 2026-12-13 — Isolated MCP wire diagnostics

- `api/agent_platform/mcp_network_boundary.py`: classify bounded nested SDK exceptions into fixed HTTP, transport, protocol and validation categories without logging remote text, credentials or URLs; preserve fail-closed behavior.
- `apps/sandbox_runner/mcp_runner.mjs`: retain the expanded fixed category allowlist in execution-host logs.
- `api/tests/test_mcp_github_boundary.py`: cover nested HTTP errors, transport failures, unknown error redaction and absent tool classification.

Production evidence: Kiwi DNS and TLS-port traffic observed, but SDK discovery rejected. This diagnostic change does not establish the underlying provider error or successful flight search.

## 2026-12-13 — MCP namespace host dependency packaging correction

- `apps/sandbox_runner/Dockerfile.namespace`: package the canonical Google Workspace OAuth policy module in the fixed MCP host image; import it explicitly under both pinned SDK interpreters at build time. All OAuth transport operations now have the dependency introduced by #379 without changing provider authority, namespace isolation or guest permissions. Image build and signed production preflight required.

## 2026-12-13 — Public MCP discovery parity and named-service routing

- `api/agent_platform/first_party_chat.py`: load reviewed public entries before binding the app directory.
- `api/agent_platform/mcp_managed_catalog.py`: expose configured anonymous reads in app search, service inventory and connection status without inventing live metadata or OAuth grants.
- `api/agent_platform/harness.py`: direct explicit named-provider requests to authorized MCP discovery before generic web search.
- `api/tests/test_universal_mcp_catalog.py`: exercise anonymous directory search, inventory and no-sign-in status.

Live provider invocation remains to be qualified; existing execution authorization remains unchanged.

## 2026-12-13 — Shared anonymous MCP foreground pilot (Kiwi)

- `api/agent_platform/first_party_chat.py`: load explicitly enabled reviewed public entries into signed-in foreground chat's existing managed catalog; preserve account-scoped connectors and avoid duplicate tool names.
- `api/agent_platform/mcp_adapter.py`: reuse the reviewed public manifest parser, validate exact public HTTPS authority and isolate allowed hosts per grant.
- `api/agent_platform/mcp_broker.py`: permit reviewed credential-free HTTPS root endpoints while retaining credential-bearing endpoint restrictions.
- `api/agent_platform/mcp_managed_catalog.py`: combine public and authenticated entries, recheck current public grant and user session on every operation, preserve quotas and deny public scheduled authority.
- `api/tests/test_universal_mcp_catalog.py`: exercise public grant selection, no OAuth lookup, revocation, feedback denial and credential-bearing root restrictions.

Opt-in foreground pilot only. Live provider access, production deployment, admin onboarding and workflows are not yet qualified; see MCP_CONFIGURATION_ONBOARDING.md.

## 2026-12-12 — Workflow review browser qualification

- `web/frontend/tests/native-routing.spec.js`: select the visible proposal heading instead of hidden plan JSON, and wait for the authenticated runtime before exercising the existing revision recovery fixture.

## 2026-12-12 — FE-03 native workflow proposal review

- `api/agent_platform/first_party_chat.py`: Restore exact committed workflow proposal metadata without adding execution authority.
- `api/tests/test_first_party_chat.py`: Test proposal history association and reject mismatched request identifiers.
- `web/frontend/src/PersonalTemplate.jsx`: Render trusted workflow review instead of forcing manual UUID entry.
- `web/frontend/src/workspace-controller.js`: Confirm the latest exact proposal through the existing authenticated chat command and request ledger.
- `web/frontend/src/transcript-store.js`: Validate native proposal identity, frozen scope, timing and digest before presenting review.
- `web/frontend/src/design-tokens.css`: Style the native responsive workflow review using semantic appearance tokens.
- `web/frontend/tests/native-routing.spec.js`: Assert exact confirmation command, original chat binding and no automatic dispatch.
- `web/frontend/src/WorkflowReview.jsx`: Show schedule, frozen phase plan, expiry and explicit graphical confirmation or local dismissal.

Finite and bounded recurring review only. Existing backend confirmation and scheduling authority are unchanged. Dismissal is local, not cancellation. Event subscriptions, live scheduler and original-chat delivery still require qualification.

## 2026-12-12 — FE-01 and FE-02 native startup and draft recovery increment

- `web/frontend/src/runtime.jsx`: Persist only editable native text against the verified account and conversation.
- `web/frontend/src/workspace-controller.js`: Restore scoped unsent text without resubmitting requests, and clear it on confirmed sign-out.
- `web/frontend/src/AccountTemplate.jsx`: Return authenticated login entry to chat, expose session retry, and clear draft storage on logout.
- `web/frontend/src/pages.jsx`: Report startup failure and isolate optional compatibility adapter initialization failures.
- `web/frontend/tests/native-routing.spec.js`: Exercise refresh recovery, conversation and owner isolation, and authenticated login routing.
- `web/frontend/src/draft-storage.js`: Bound tab-local text-only draft storage and validate the authenticated account before restoration.

Only tab-local text recovery is implemented. Attachments and consent remain volatile; no automatic replay, cross-device synchronization or persistent browser-close recovery is claimed. Exact-head and authenticated acceptance pending.

## 2026-12-12 — Browser qualification corrections

- `web/frontend/src/voice-orb.css`: remove the external Google Fonts stylesheet and use the existing locally bundled DM Sans fallback for voice typography.
- `web/frontend/tests/native-routing.spec.js`: explicitly verify visible semantic status, native disclosure and detailed receipts without ambiguous descendant selectors.

## 2026-12-12 — Surface reconciliation and production UI fixes

- `api/agent_platform/surfaces/registry.py`: Validate surface factories and bind model tools lazily for the selected client.
- `api/agent_platform/surfaces/web.py`: Keep Web GenUI schema discovery isolated and defer LangChain imports until harness binding.
- `api/agent_platform/surfaces/__init__.py`: Register Web and Android independently of identity and transport authorization.
- `api/tests/test_surface_registry.py`: Verify scoped binding, deferred dependency imports and factory invocation boundaries.
- `web/frontend/src/transcript-store.js`: Group routine recorded calls and present semantic activity without inventing outcomes.
- `web/frontend/src/PersonalTemplate.jsx`: Render bounded live activity with complete expandable technical receipts.
- `web/frontend/src/design-tokens.css`: Remove the redundant accent-colored inner user message container.
- `web/frontend/tests/native-routing.spec.js`: Add cross-accent message styling and long execution presentation regressions.

## 2026-12-12 — Computer tool schema regression fix

- `api/agent_platform/computer_run.py`: preserve unbound tool-schema introspection without dereferencing a missing Computer run; persistent-workspace guidance remains conditional on a bound run.

## 2026-12-12 — Persistent Personal Computer disk and concurrent process dispatch

- `apps/sandbox_runner/namespace_backend.mjs`: retire undeployed owner-wide snapshot serialization; mount only the authenticated owner's stable persistent disk into independent offline processes, qualify same-owner shared writes and cross-owner isolation, add one signed process dispatch with confirmed cleanup.
- `apps/sandbox_runner/namespace_guest.py`: execute against the direct mounted workspace without snapshot restore/capture, preserving private temporary state and descendant cleanup.
- `apps/sandbox_runner/coordination.mjs`: retain existing shared physical capacity and operation claims; remove undeployed encrypted snapshot table and owner-wide transaction.
- `apps/sandbox_runner/scope.mjs`: validate optional signed persistence mode without changing the default legacy request projection.
- `apps/sandbox_runner/server.mjs`: require explicit persistent mode and stable owner-identity key; route private signed direct process execution.
- `api/agent_platform/computer.py`: verify signed process identity and cleanup in one runner call.
- `api/agent_platform/computer_run.py`: release foreground physical capacity after each operation without creating a conversation-owned computer; preserve uncertain-outcome reconciliation.
- `api/agent_platform/computer_admission.py`: use existing admission ledger for physical execution leases rather than temporary conversation warm reuse.
- `api/agent_platform/harness.py`: describe shared personal disk and ordinary concurrent file semantics in configured mode.
- `apps/sandbox_runner/namespace_backend.test.mjs`: owner identity, mount path restrictions, overlapping same-owner operations, cross-owner isolation and direct dispatch tests.
- `api/tests/test_native_harness_extensions.py`: verify one runner dispatch and release per foreground tool call.
- `apps/sandbox_runner/README.md`: document the actual mounted-volume requirement and production qualification gates.

Default remains disabled. Actual volume and kernel qualification, storage quotas/retention/deletion, persistent background processes, durable capacity scheduling and multi-replica resource management are outstanding. No production rollout or sub-two-second result is claimed.

## 2026-12-12 — Computer multi-session qualification increment

- `apps/sandbox_runner/namespace_backend.mjs`: replace global session and busy flag with bounded session map and per-ID lifecycle locks, qualify concurrent synthetic guests at configured capacity, keep cleanup and snapshot isolation.
- `apps/sandbox_runner/coordination.mjs`: atomically fence configured shared host capacity across overlapping boots; retain running/uncertain claims and tombstones.
- `apps/sandbox_runner/server.mjs`: read and report namespace capacity in existing private runner service.
- `api/agent_platform/computer_admission.py`: accept namespace capacities 1–8 and align same-owner physical admission to effective global capacity without a lower independent owner slot limit; preserve spend and legacy VM policy.
- `apps/sandbox_runner/namespace_backend.test.mjs`: exercise overlapping same-owner operations, scoped snapshots, failure isolation, per-session serialization and cross-boot database capacity.
- `api/tests/test_native_harness_extensions.py`: verify physical capacity configuration and bounds.
- `apps/sandbox_runner/README.md`: document rollout and matching capacity settings; single replica retained.

Default remains one session. No production setting changes, durable queue, persistent workspace migration or multi-replica routing in this increment. Further qualification required before raising capacity.


## 2026-12-12 — Composable Web exploration widgets and frame hardening

- `web/frontend/src/GenerativeUI.jsx`: Add validated nested tabs, searchable sortable local grids and same-unit multi-series charts; bound recursive cost and keep exact source values available.
- `web/frontend/src/design-tokens.css`: Style tab navigation, local grid controls and distinct chart series legends.
- `api/agent_platform/harness.py`: Expose exact new component schemas and resource accounting in existing Web Surface discovery.
- `web/frontend/src/NativeFileLibrary.jsx`: Deny powerful browser feature delegation and request credentialless frame behavior where supported, retaining opaque-origin sandbox, CSP and explicit script activation.
- `web/frontend/tests/native-routing.spec.js`: Cover keyboard tab navigation, grid sorting/filtering, exact multi-series values, invalid tab fallback and frame permission attributes; accurately name the font-load fixture.

The frame can still navigate itself; this is defense in depth, not full network isolation or a host action bridge. Inactive tab content unmounts; session-remembered widget values follow existing behavior. CI and live qualification pending.


## 2026-12-12 — Curated, self-hosted Web fonts

- `api/agent_platform/product_appearance.py`: Extend the existing bounded persisted font vocabulary with curated Web families, retaining older IDs and validation.
- `api/tests/test_product_appearance.py`: Verify all newly accepted IDs and rejection of arbitrary font names or CSS.
- `web/frontend/src/ProductAppearance.jsx`: Apply the validated catalog and remove account font state on sign-out.
- `web/frontend/src/AppearanceSettings.jsx`: Search grouped typography choices, preview selection before save, and show the bundled license.
- `web/frontend/src/design-tokens.css`: Serve locally bundled fonts on demand using font-display swap, with fallback and monospace code preservation.
- `web/frontend/scripts/check-build.mjs`: Verify the catalog matches API identifiers and all font assets are emitted by Vite.
- `web/frontend/tests/native-routing.spec.js`: Check same-origin font loading, account font application and lazy loading.
- `web/frontend/src/FontCatalog.js`: Canonical Web catalog mapping bounded font IDs to preview stacks, groups and exact OFL notices.
- `web/frontend/src/fonts/inter.ttf`: Unmodified licensed Inter font, imported from verified Google Fonts blob 047c92f6e2212473dc436020afed689527076d44.
- `web/frontend/src/fonts/inter-OFL.txt`: Original Inter copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/manrope.ttf`: Unmodified licensed Manrope font, imported from verified Google Fonts blob 75274da58537d6123b14f2cd0c355ad4681fc2b3.
- `web/frontend/src/fonts/manrope-OFL.txt`: Original Manrope copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/dmsans.ttf`: Unmodified licensed DM Sans font, imported from verified Google Fonts blob c672f98060af9b2c85fca704ebd5ad9a8717c1df.
- `web/frontend/src/fonts/dmsans-OFL.txt`: Original DM Sans copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/outfit.ttf`: Unmodified licensed Outfit font, imported from verified Google Fonts blob 466d6245f9582df39bf73da91a8b3c938fd061cd.
- `web/frontend/src/fonts/outfit-OFL.txt`: Original Outfit copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/roboto.ttf`: Unmodified licensed Roboto font, imported from verified Google Fonts blob 5522a368d9072fd88c299916e61fcff369949061.
- `web/frontend/src/fonts/roboto-OFL.txt`: Original Roboto copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/opensans.ttf`: Unmodified licensed Open Sans font, imported from verified Google Fonts blob 9db85693b027f3b05f6d77471d215f20707127c1.
- `web/frontend/src/fonts/opensans-OFL.txt`: Original Open Sans copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/ibmplexsans.ttf`: Unmodified licensed IBM Plex Sans font, imported from verified Google Fonts blob 30f837e8b02e8ecddce6cbebc425b1f422392515.
- `web/frontend/src/fonts/ibmplexsans-OFL.txt`: Original IBM Plex Sans copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/lato.ttf`: Unmodified licensed Lato font, imported from verified Google Fonts blob 0f3d0f837d24834b9b5b0a6b735459c56f5e75c3.
- `web/frontend/src/fonts/lato-OFL.txt`: Original Lato copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/lora.ttf`: Unmodified licensed Lora font, imported from verified Google Fonts blob ee1914c3746140523de2940d267ec2215bd85d5b.
- `web/frontend/src/fonts/lora-OFL.txt`: Original Lora copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/ebgaramond.ttf`: Unmodified licensed EB Garamond font, imported from verified Google Fonts blob 52d34b86ec20977f222ce37e8158e6b3002c0a31.
- `web/frontend/src/fonts/ebgaramond-OFL.txt`: Original EB Garamond copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/cinzel.ttf`: Unmodified licensed Cinzel font, imported from verified Google Fonts blob d218a0b9c8879fd5a708872cc0ef357e507b35ca.
- `web/frontend/src/fonts/cinzel-OFL.txt`: Original Cinzel copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/jost.ttf`: Unmodified licensed Jost font, imported from verified Google Fonts blob cdf8630280e37a7e8040dd5a32e3c13a9794e6d4.
- `web/frontend/src/fonts/jost-OFL.txt`: Original Jost copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/urbanist.ttf`: Unmodified licensed Urbanist font, imported from verified Google Fonts blob a867bdd9cbfb5a0cd30a7c5a06f0d71c3db62192.
- `web/frontend/src/fonts/urbanist-OFL.txt`: Original Urbanist copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/plusjakartasans.ttf`: Unmodified licensed Plus Jakarta Sans font, imported from verified Google Fonts blob 0cb13a998ed525ba226d911b10d6c4c4f923a961.
- `web/frontend/src/fonts/plusjakartasans-OFL.txt`: Original Plus Jakarta Sans copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/jetbrainsmono.ttf`: Unmodified licensed JetBrains Mono font, imported from verified Google Fonts blob aa310be8b717fe3774f9444dd89d5f4101cc6d10.
- `web/frontend/src/fonts/jetbrainsmono-OFL.txt`: Original JetBrains Mono copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/firacode.ttf`: Unmodified licensed Fira Code font, imported from verified Google Fonts blob 83f2b3875f734f135154f18bb4f13d4075186927.
- `web/frontend/src/fonts/firacode-OFL.txt`: Original Fira Code copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/sourcecodepro.ttf`: Unmodified licensed Source Code Pro font, imported from verified Google Fonts blob 4d668281b3b2c6d699b5569e49bd60121152125f.
- `web/frontend/src/fonts/sourcecodepro-OFL.txt`: Original Source Code Pro copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/notosans.ttf`: Unmodified licensed Noto Sans font, imported from verified Google Fonts blob 75575046c015ff623a848096a15779867ba71453.
- `web/frontend/src/fonts/notosans-OFL.txt`: Original Noto Sans copyright and SIL Open Font License notice retained with bundled font.
- `web/frontend/src/fonts/notosansdevanagari.ttf`: Unmodified licensed Noto Sans Devanagari font, imported from verified Google Fonts blob 163f04bddc5a96fc523e4080466cac5c588f6594.
- `web/frontend/src/fonts/notosansdevanagari-OFL.txt`: Original Noto Sans Devanagari copyright and SIL Open Font License notice retained with bundled font.

No third-party browser font API or new dependency. Web catalog only; native Android rendering is separate. Exact-head CI pending.


## 2026-12-12 — Shared expandable artifact workspace

- `web/frontend/src/NativeFileLibrary.jsx`: Add native modal read-only workspace using the existing owner-scoped preview reader, with download, Escape and focus restoration; Library can expand a non-editing preview.
- `web/frontend/src/PersonalTemplate.jsx`: Expand chat artifact previews without retaining a second active interactive frame.
- `web/frontend/src/GenerativeUI.jsx`: Reuse the same workspace for response-bound artifact widgets.
- `web/frontend/src/design-tokens.css`: Responsive expanded preview, accessible controls and modal presentation.
- `web/frontend/tests/native-routing.spec.js`: Verify expanded HTML starts non-executing, exactly one frame exists and Escape returns focus.
 
Expansion does not grant network isolation, create a new file editor, or preserve live script state; scripts require explicit activation in each preview.


## 2026-12-12 — Filtered inference export

- `api/usage_ledger.py`: Add validated fixed UTC bounds and keyset paging to existing read-only observation projection, preserve existing caller defaults.
- `api/main.py`: Admin-only observation route accepts validated date, application, origin and cursor filters; returns pages of 500.
- `api/api_reference.py`: Document the observation filter and cursor parameters.
- `api/tests/test_admin_evidence.py`: Verify validation, typed SQL cursor parameters and next cursor projection.
- `web/main.py`: Forward allowlisted bounded parameters under existing admin verification.
- `web/frontend/src/admin.jsx`: Filter and page ledger records, export matching pages with cancellation, deduplication, explicit completion manifest and memory/record bounds. Not an atomic snapshot or cross-store archive.


## 2026-12-12 — Restore detailed execution and separate deliverables

- `api/agent_platform/first_party_chat.py`: Project bounded persisted root tool and plan events from exact owner-scoped committed request records; retain server-recorded duration and truncation; no raw arguments, results or replay.
- `api/tests/test_first_party_chat.py`: Verify exact request matching, truncation, safe projection and ambiguity refusal.
- `web/frontend/src/transcript-store.js`: Reconstruct a finished, read-only execution view from recorded metadata, preserving unknown time.
- `web/frontend/src/workspace-controller.js`: Restore detailed execution in conversation history and remove redundant raw tool-name footer from native replies.
- `web/frontend/src/PersonalTemplate.jsx`: Separate completed deliverables from tool logs, retain verified early artifact receipts, show recorded rather than reconstructed time.
- `web/frontend/tests/native-routing.spec.js`: Verify restored recorded provider operations, no dispatch, and separate artifact cards.


## 2026-12-12 — Native title control and named typography

- `api/agent_platform/user_context.py`: Shared owner-scoped title mutation and current-conversation-bound agent tool. No model-supplied target identity.
- `api/agent_platform/first_party_chat.py`: Authenticated native PATCH conversation title endpoint, reusing the same mutation.
- `api/agent_platform/harness.py`: Accept the trusted current-chat title binding alongside existing account tools, preserving older bindings.
- `api/tests/test_user_context.py`: Verify title-only schema, owner isolation, invalid input and revocation.
- `api/agent_platform/product_appearance.py`: Add named local font preferences with fallback semantics; retain existing revisions.
- `api/tests/test_product_appearance.py`: Validate named font options.
- `web/frontend/src/ProductAppearance.jsx`: Accept the same bounded font vocabulary.
- `web/frontend/src/AppearanceSettings.jsx`: Expose named typography options.
- `web/frontend/src/design-tokens.css`: Use explicit named system-font stacks for existing conversation typography and style title editor.
- `web/frontend/src/PersonalTemplate.jsx`: Editable current native conversation title, no archive mutation.
- `web/frontend/src/workspace-controller.js`: Persist title through canonical endpoint and refresh conversation list with session guard.
- `web/frontend/tests/native-routing.spec.js`: Browser regression for title persistence and retained conversation content.
 
Named fonts depend on device availability; this does not distribute proprietary fonts or establish Android rendering. Exact-commit CI and authenticated acceptance pending.


## 2026-12-12 — Technical call disclosure labels

- `web/frontend/src/PersonalTemplate.jsx`: Keep the operation name separately readable from its measured duration in the expanded call list.


## 2026-12-12 — Compact execution grouping

- `web/frontend/src/transcript-store.js`: Group contiguous recorded returned calls without collapsing external action, failed, waiting or uncertain outcomes; summed duration is not elapsed wall time.
- `web/frontend/src/PersonalTemplate.jsx`: Show repeat counts and summed tool durations, with individual calls retained in technical disclosure.
- `web/frontend/tests/native-routing.spec.js`: Assert repeated calls group while the provider and authorization outcomes remain distinct.


## 2026-12-12 — Response-bound reusable artifact presentation

- `api/agent_platform/first_party_chat.py`: Restore per-response ready artifacts using exact committed request identity and the existing owner-scoped ready output projection, never inferred names or URLs.
- `api/tests/test_first_party_chat.py`: Verify unknown IDs and ambiguous responses cannot acquire artifact associations.
- `api/agent_platform/harness.py`: Describe artifact-backed GenUI and the existing authorized HTML artifact path for bespoke interactive UI.
- `web/frontend/src/workspace-controller.js`: Retain explicitly restored per-response artifact metadata.
- `web/frontend/src/PersonalTemplate.jsx`: Bind GenUI only to the current response artifact list.
- `web/frontend/src/GenerativeUI.jsx`: Add version-7 artifact preview component with exact response binding, explicit opening and the existing canonical preview reader.
- `web/frontend/tests/native-routing.spec.js`: Exercise restored artifact association, on-demand read and rejection of a conversation-wide but unbound artifact ID.


## 2026-12-12 — Conversation navigation de-duplication

- `web/frontend/src/PersonalTemplate.jsx`: Use the canonical conversation row for known running and completed request handles; retain temporary entries for runs without a listed conversation and recovery entries that need explicit inspection.
- `web/frontend/src/design-tokens.css`: Distinguish a ready result from a running conversation without fabricated activity.
- `web/frontend/tests/native-routing.spec.js`: Verify running and finished chat A are reached through the same row and independent concurrent results remain isolated.


## 2026-12-12 — Execution indicator lifecycle alignment

- `web/frontend/src/design-tokens.css`: Match the active animation to the canonical dispatched tool state.


## 2026-12-12 — Admin evidence filters and bounded export

- `api/admin_evidence.py`: Validate UTC dates and conversation UUID, filter and page the existing read-only recent-request projection, disclose bounds.
- `api/main.py`: Apply admin-only recent filters without changing request correlation or authentication.
- `api/api_reference.py`: Document UTC date, exact conversation and page offset parameters.
- `api/tests/test_admin_evidence.py`: Cover UTC intervals, exact conversation filtering and invalid page/date inputs.
- `web/main.py`: Forward only recognized bounded filter values after native admin authorization.
- `web/frontend/src/admin.jsx`: Add recent date/conversation filters, pagination and JSONL export of returned evidence with source availability and truncation metadata. This is not a complete cross-store archive.


## 2026-12-12 — Consolidated execution disclosure

- `web/frontend/src/PersonalTemplate.jsx`: Keep routine routing metadata inside the single completed receipt; distinguish nested technical disclosure from the receipt; expose recorded status to styling.
- `web/frontend/src/design-tokens.css`: Add activity indicators tied to recorded in-progress states and honor reduced motion.


## 2026-12-12 — Explicit surface routing and provider execution outcomes

- `web/main.py`: Preserve explicit recognized presentation marker on chat routes; Android shares gateway and must not be inferred Web.
- `web/frontend/src/runtime.jsx`: Mark Web JSON chat requests.
- `web/frontend/src/workspace-controller.js`: Mark Web streaming chat requests.
- `web/tests/test_native_first_party_proxy.py`: Regression for Web, Android, unsupported and absent presentation markers.
- `api/agent_platform/first_party_chat.py`: Bind only explicit presentation context. Project structured current tool outcomes and validated operation names from server-owned MCP envelopes; preserve existing transport status and never expose account IDs, raw inputs/results or independent verification claims.
- `api/tests/test_first_party_agent_stream.py`: Test real outcome projection for provider response, authorization wait, uncertainty, failed Computer and non-broker payload.
- `web/frontend/src/transcript-store.js`: Validate additive operation/outcome fields and provide shared presentation labels; no new execution state.
- `web/frontend/src/PersonalTemplate.jsx`: Display provider operation and outcome, keep technical aliases behind disclosure.
- `web/frontend/src/GenerativeUI.jsx`: Use same labels in execution-record widgets.
- `web/frontend/tests/native-routing.spec.js`: Regression for Web marker and provider-response/authorization state UI.

CI/live verification pending. No changes to authorization, dispatch, Computer capacity, or durable resume; no native Android implementation claim.

## 2026-12-12 — Web artifact visual preview and evidence UX

- `web/frontend/src/NativeFileLibrary.jsx`: Reuse authenticated artifact bytes for sanitized HTML visual preview, source and explicit opaque-origin inline-script execution. Retain 64 KiB source revision bound; HTML preview is limited to 1 MiB. No same-origin access, forms, popups, top-navigation or parent action bridge. CSP blocks external subresources and connections; self-navigation remains possible, not equivalent to network-isolated Computer.
- `web/frontend/src/PersonalTemplate.jsx`: Normalize owner-known artifact IDs to Web download route, keep only observed retrieval links in source panel, avoid empty receipt counts and hide routing tier by default.
- `web/frontend/tests/native-routing.spec.js`: Update old widget-budget assertion; test actual sandboxed HTML preview, local script interaction and parent isolation, source switch and canonical links. Preserve invalid-schema assertions.
- `.github/workflows/web.yml`: Remove only unrelated optional Microsoft apt feed on disposable Linux browser CI runner; retain Chromium dependency install and full browser tests.

Prior CI: API/core/AI Mesh/documentation and React build passed; Windows 86 passed/1 old widget assertion failed; Linux apt install failed on Microsoft HTTP 403. New CI and authenticated production qualification pending. No new backend execution or authority.

## 2026-12-12 — Web Surface and composable GenUI v7

- `api/agent_platform/harness.py`: Scope Web UI schema discovery to Web text chat; preserve the canonical harness.
- `api/agent_platform/capability_hub.py`: Register the Surface family in existing capability selection.
- `api/agent_platform/first_party_chat.py`: Bind presentation-only Web context on authenticated ordinary chat; no delegated authority changes.
- `web/main.py`: Stamp Web context on canonical chat proxy paths; strip caller-supplied marker.
- `web/frontend/src/GenerativeUI.jsx`: Add v7 text, scatter, measured progress, nested layouts and weighted render budget; retain validated legacy formats.
- `web/frontend/src/WidgetState.jsx`: Extend bounded widget-state paths within existing session memory.
- `api/tests/test_native_harness_extensions.py`: Test schema discovery and absence on other surfaces.
- `web/tests/test_native_first_party_proxy.py`: Test proxy surface marker replacement.
- `web/frontend/tests/native-routing.spec.js`: Test nested rendering, fourth streamed widget and malformed/budget fallbacks.

CI and live qualification pending. No production deployment, new permission, durable continuation or custom application runtime. Local checkout/index generation unavailable in connector environment.

## 2026-12-12 — Google Workspace onboarding preparation

- `api/agent_platform/MCP_HOST_ARCHITECTURE.md`: record official remote MCP endpoints, multi-user agent OAuth setup, provider-specific endpoint policy qualification, offline access, scope/resource discovery and provider-driven form elicitation prerequisites. No live connector enabled.

## 2026-12-12 — Provider-defined authorization discovery

- `api/agent_platform/mcp_network_boundary.py`: add exact read-only GitHub App installation metadata routes through the existing signed restricted OAuth transport; bounded pagination and no arbitrary URL or redirect support.
- `api/agent_platform/mcp_connections.py`: owner-bound live authorization inspection, current credential refresh, granted OAuth scopes and foreground consent; project only GitHub installation IDs, repository selection, reported installation/user permissions and accessible repository metadata. Unknown resource permissions remain explicit; actual invocations still enforce provider authority.
- `api/agent_platform/mcp_managed_catalog.py`: add model-discoverable inspect_app_access tool and distinguish account-level write consent from exact action confirmation and advertised tool availability.
- `api/agent_platform/harness.py`: instruct model to inspect provider authority and page inventories where relevant, never infer full access from tool availability or test a mutation to discover permissions.
- `api/agent_platform/tool_outcomes.py`: classify the authorization inspection operation as metadata.
- `api/tests/test_mcp_connections.py`: cover model-facing authorization profile and consent classification.
- `api/tests/test_mcp_github_boundary.py`: cover exact read-only endpoint allowlist, denial of unrelated URL/method/query, projected metadata, pagination and credential non-disclosure.

GitHub reference: https://docs.github.com/en/rest/apps/installations . No new credentials, scope, provider integration or runtime service. Live selected-repository vs all-repositories qualification is pending. Other providers expose known scopes and unknown resource boundaries until a supported introspection mechanism is qualified.

## 2026-12-11 — Production request restoration and execution admission

- `api/agent_platform/computer_run.py`: Expand metered foreground grant call count and capacity wait while preserving cleanup and isolation.
- `api/agent_platform/execution_contract.py`: Recognize typed provider access denial as nontransient.
- `api/agent_platform/gateway_protocol.py`: Define the provider access-denied protocol code.
- `api/agent_platform/harness.py`: Guide the model to unfiltered service inventory and paged discovery.
- `api/agent_platform/mcp_managed_catalog.py`: Return registered-service inventory with account status when the query is empty.
- `api/agent_platform/run_telemetry.py`: Recognize provider access denial in execution telemetry.
- `api/agent_platform/runtime.py`: Render actionable provider failure responses.
- `api/main.py`: Translate upstream 401/403 into a typed sanitized gateway denial.
- `api/tests/test_mcp_connections.py`: Test unfiltered service inventory and persisted authorization.

- `api/agent_platform/first_party_chat.py`: store the server-generated checkpoint turn identity in the committed request response; reconstruct the user-visible final answer from that exact identity even when checkpoint evidence is incomplete. Recover unmatched legacy incomplete responses separately, without guessing their original turn.
- `api/tests/test_first_party_chat.py`: verify stable turn association, replacement of incomplete checkpoint prose, and legacy recovery.
- `web/frontend/src/workspace-controller.js`: remove the arbitrary three-running and twelve-retained conversation admission ceilings; retain same-conversation serialization and backend admission, bounded recovery index and session checks.
- `web/frontend/src/PersonalTemplate.jsx`: label legacy recovered responses and exclude them from current-task continuation controls.
- `web/frontend/tests/native-routing.spec.js`: exercise four concurrent independent chat submissions.
- `api/agent_platform/gateway_protocol.py`, `api/main.py`, `api/agent_platform/execution_contract.py`, `api/agent_platform/runtime.py`, `api/agent_platform/run_telemetry.py`: preserve upstream authorization denials as a typed nontransient inference failure; no retry or raw provider error exposure. Present actionable access/budget guidance without guessing the exact cause of a 403.
- `api/tests/test_first_party_agent_stream.py`: verify the provider access denial does not trigger regeneration.
- `api/agent_platform/computer_run.py`, `api/agent_platform/first_party_chat.py`: permit up to 256 Computer calls in the existing metered 600-second production foreground grant; wait longer on definitive capacity pressure within that grant rather than the old 30-second admission window. Keep current owner isolation, spend reservations, operation deadlines and cleanup checks.
- `api/tests/test_native_harness_extensions.py`: test the expanded grant boundary.
- `api/agent_platform/mcp_managed_catalog.py`, `api/agent_platform/harness.py`, `api/tests/test_mcp_connections.py`: enable unfiltered paged registered-service inventory and guide model to live per-service tool inventory.

No new provider scopes, migrations, services or production resource settings. The namespace host still supports one active logical session; bounded waiting and a larger per-run call allowance are not a durable queue or proof of hundred-user/hundred-request physical capacity. Dedicated multi-session scheduling and isolation qualification, MCP result-bound/error propagation, durable graph resume, tool receipt detail, and content-level artifact verification remain follow-up work.

## 2026-12-11 — Empty MCP search result compatibility

- `api/agent_platform/gateway_protocol.py`: normalize only empty tool content lists to the JSON string `[]` before existing validation; preserve role, outstanding call ID, and nontext restrictions.
- `api/tests/test_agent_gateway_protocol.py`: reproduce the empty search result on the next inference, and reject empty user content and orphan tool results.
- `api/agent_platform/harness.py`: guide broad MCP capability discovery to app inventory instead of treating an empty keyword search as an exhaustive result.

Production evidence: 23:03:15 UTC, first inference HTTP 200; second HTTP 400 Unsupported message content, tool content list length zero. No token or approval limit involved. Fresh CI and live reproduction pending.

## 2026-12-11 — Inline MCP connection and live-discovered capabilities

- `api/agent_platform/mcp_actions.py`: admit exact live-discovered provider tools under explicit foreground account consent; bind manual action records to the originating request; return a typed account-consent requirement rather than a pending action when write consent is missing.
- `api/agent_platform/mcp_connections.py`: recheck owner, account consent and live grant for dynamically advertised tools; preserve explicit non-routine reviewed policy and the separate unattended boundary.
- `api/agent_platform/mcp_managed_catalog.py`: expose live inventory and account-consent state; add a registered-provider connection request tool (no OAuth initiation or external side effect).
- `api/agent_platform/harness.py`: use the native connection request and continue authorized MCP work from provider results.
- `api/agent_platform/tool_outcomes.py`: accept only native connector control envelopes for connection requests; distinguish account authorization from individual action review and uncertain outcomes.
- `api/agent_platform/progress_guard.py`: stop on an actual account authorization interruption, without treating a discovery result as a request to connect.
- `api/agent_platform/runtime.py`: project structured connection requests and readable external-control outcomes.
- `api/agent_platform/first_party_chat.py`: return and restore owner-scoped native connection controls from checkpoint evidence.
- `api/agent_platform/run_telemetry.py`: record account authorization as a separate termination reason.
- `web/frontend/src/NativeMcpCenter.jsx`: inline connect/enable control; initiate OAuth only on user click, keep the original chat mounted, check active account consent and issue a new same-conversation continuation turn after authorization; disclose live-discovered capability access.
- `web/frontend/src/PersonalTemplate.jsx`: show the trusted inline connection control only for the latest task, and permit approval continuation only for the originating latest request.
- `web/frontend/src/workspace-controller.js`: carry structured connection metadata from final responses and history.
- `web/frontend/src/transcript-store.js`: retain manual action request identity for exact continuation matching.
- `web/frontend/src/McpActionReview.jsx`: offer approve-and-continue for a single originating pending action; continue only after a confirmed provider response and unchanged conversation/session.
- `api/tests/test_mcp_actions.py`: cover dynamic account consent, immutable dispatch and trusted connection envelope projection.
- `api/tests/test_mcp_connections.py`: cover live inventory and connection request state.
- `web/frontend/tests/native-routing.spec.js`: verify inline opt-in and new request identity in the same conversation.

Continuation is a new authenticated turn on the existing checkpointed conversation, not LangGraph interrupt/Command resume or a background job. It instructs the agent to inspect external state and not repeat completed/uncertain operations. The browser connection path requires an unchanged originating view and a single confirmed active account; ambiguous accounts need explicit selection. No new service or database migration. Fresh CI and real OAuth/coding acceptance pending.

## 2026-12-11 — Foreground MCP execution continuity

- `api/agent_platform/mcp_actions.py`: replace prompt-pattern matching for reviewed routine actions with authenticated foreground account policy; return redacted bounded provider output to the invoking agent; retain the immutable one-shot ledger and explicit review for non-routine or interactive actions. Suppress redundant ordinary action messages, not failures or uncertain outcomes.
- `api/agent_platform/mcp_connections.py`: include reviewed GitHub multi-file writes in the foreground routine set, subject to existing provider permissions.
- `api/agent_platform/mcp_managed_catalog.py`: deliver actual provider results and align the production foreground catalog quota/deadline with the metered harness; preserve other surface bounds.
- `api/agent_platform/harness.py`: instruct the model to use authorized MCP tools and results for multi-step tasks while respecting explicit user constraints and untrusted remote data.
- `api/tests/test_mcp_actions.py`: cover ordinary multi-step and multilingual requests without lexical authorization requirements, retained explicit-review policy, and result delivery through the existing ledger.
- `web/frontend/src/transcript-store.js`: remove prompt-keyword artifact guesses; use actual artifact events and receipts.
- `web/frontend/src/PersonalTemplate.jsx`: render published artifacts without inferred format obligations.
- `web/frontend/tests/native-routing.spec.js`: check actual artifact readback and absence of invented JSON/CSV deliverables.

- `api/agent_platform/mcp_connection_http.py`: accept explicit foreground read/write consent on the existing OAuth start and account consent endpoints.
- `web/frontend/src/NativeMcpCenter.jsx`: disclose routine foreground writes during new connections; existing read-only connections have a separate, persistent one-time write opt-in. Disabling automatic chat also revokes automatic write access.
- `api/tests/test_mcp_connections.py`: verify owner-scoped write consent, preservation through refresh, and revocation.

The existing encrypted account state stores the new foreground-write consent; legacy read consent is not silently upgraded. The action service checks this consent before preparing routine execution and rechecks it when acquiring the actual live grant. No new database migration, service, unattended authority or provider scope. Unknown/unreviewed actions and real human-interruption resume/inline OAuth remain separate work. CI and live authenticated GitHub coding qualification pending.

## 2026-12-11 — Production agent capacity and routine workflow reliability

- `api/agent_platform/gateway_protocol.py`: hard output ceiling 128,000 tokens; private production agent request bytes 2 MiB; aggregate message characters 1.5 million; 256,000 user/tool characters, 384,000 instruction characters, 512,000 assistant/tool-argument characters. Provider-specific limits and authorization still apply.
- `api/main.py`: larger byte envelope only for authenticated foreground production agent calls; bound incoming body as it is read, preserve smaller staging/public/parent budgets, classify byte-budget errors and align long generation timeouts.
- `api/agent_platform/runtime.py`: allow six-digit configured output limits and longer SDK timeouts; preserve per-model opt-in caps and reserved-parent 4,096-token limit.
- `api/agent_platform/execution_contract.py`: raise production model/graph/specialist budgets to 96/1536/32; recognize explicit scheduling requests prefixed by informal greetings while preserving current-user authority and negation checks.
- `api/agent_platform/harness.py`: align specialist/model budgets; expand production research, delegation and eval allowances; keep loop detection and dynamic capability selection.
- `api/agent_platform/progress_guard.py`: align specialist progress guard with canonical production turn ceiling.
- `api/agent_platform/first_party_chat.py`: expand production foreground deadlines to 600 seconds; align returned and recovered conversation content bounds with gateway response limit, emit all stream chunks rather than discarding tails.
- `api/agent_platform/media_policy.py`: production image admission verifies the operator's finite non-resetting provider key allowance rather than the obsolete $3 pilot maximum, as production workflow admission already does. No provider credit or key-limit change; staging and other media policy unchanged.
- `api/agent_platform/artifacts.py`: log bounded renderer-owned error labels with run ID; do not log raw specifications or filenames.
- `web/frontend/src/workspace-controller.js`: distinguish generic uncertain execution from an uncertain email send.
- `api/tests/test_agent_stack_integration.py`: cover six-digit output cap and model-specific constraints.
- `api/tests/test_native_harness_extensions.py`: validate production image key-policy selection.
- `api/tests/test_fastapi_gateway.py`: regress >160 KB foreground request admission and unchanged reserved-parent/staging boundaries.
- `api/tests/test_first_party_request_ledger.py`: regress the exact informal reminder request and negative examples.

Production evidence: presentation stopped on gateway HTTP 413 after seven successful inference calls; image dispatch denied by provider key cap; reminder draft generated because leading "yo" did not match explicit intent. New ceilings are resource envelopes, not promises that every provider supports those limits. Start with 32,768 configured output tokens only after code rollout. Existing monetary/authorization/loop/parallel and artifact storage controls retained. Native presentation renderer's exact past validation errors remain unknown. Active-turn context compaction and long-running durable execution require separate design and qualification rather than discarding evidence.


## 2026-12-10 — Expand metered agent output and diagnose exhausted tool calls

- `api/agent_platform/gateway_protocol.py`: allow up to 16,384 output tokens on the internal agent gateway; align bounded assistant history and tool-call arguments (64,000 characters). Reject malformed JSON atomically; classify malformed arguments at the requested completion-token ceiling as output exhaustion even if the provider reports tool_calls.
- `api/agent_platform/gateway_stream.py`: align stream assembly bounds with the gateway protocol.
- `api/agent_platform/runtime.py`: support opt-in larger output limits and optional reviewed per-model tightening via DRAGONZPYDER_AGENT_MODEL_OUTPUT_TOKENS_JSON. Keep reserved parent jobs at 4,096 tokens. Allow longer SDK timeout for large output; report specific incomplete reasons.
- `api/main.py`: pass requested output ceiling into response validation; preserve typed output/argument errors and upstream payment rejection. Persist safe typed failure codes in the existing inference observation ledger.
- `api/agent_platform/execution_contract.py`: classify invalid argument and payment errors separately from transient provider outages.
- `api/agent_platform/harness.py`: regenerate at most one rejected model step with corrective valid-JSON and incremental authoring instructions; never replay earlier completed tools.
- `api/agent_platform/run_telemetry.py`: retain new termination categories.
- `api/tests/test_agent_gateway_protocol.py`: cover large valid tool arguments and history, bounded token limits, and cap-exhausted malformed calls.
- `api/tests/test_agent_stack_integration.py`: verify opt-in limits and per-model caps.
- `api/tests/test_first_party_agent_stream.py`: regress bounded corrective inference recovery and no payment retries.

Production evidence: two rejected HTML generations consumed exactly 4,096 completion tokens each and were reported as malformed JSON with finish_reason=tool_calls. Truncation is strongly suspected, not proven from raw argument content. Public/personal endpoint and reserved-budget limits remain unchanged; no automatic provider-capability claims. Deploy code before changing DRAGONZPYDER_AGENT_GATEWAY_OUTPUT_TOKENS; start at 8,192 and qualify real artifact delivery. Existing aggregate input, cost and tool authorization bounds remain enforced.


## 2026-12-10 — Bounded MCP concurrency and warm read routing

- `apps/sandbox_runner/mcp_runner.mjs`: admit two independent isolated operations, matching the API's concurrency allowance; queue bounded bursts FIFO with cancellation and a total operation deadline. Hold admission until the child exits, and log only queue timing.
- `apps/sandbox_runner/mcp_runner.test.mjs`: test concurrent admission, FIFO, overflow, deadline and queued cancellation.
- `api/agent_platform/mcp_managed_catalog.py`: route exact reviewed read searches through local metadata without unnecessary remote catalog refresh. Retain live discovery for unknown/mixed capabilities and complete inventory. Reuse authorized warm schemas as directly bound read tools across ordinary foreground chats (including automatic accounts), without cold network prefetch. Extend bounded cache TTL to 10 minutes, limit schema entries to 512 and catalog snapshots to 128, and emit safe cache timings.
- `api/agent_platform/harness.py`: consolidate connected-app instructions; prefer bound read tools and local search, reuse known exact schema hashes, avoid repeated reads and public-search substitution.
- `api/tests/test_mcp_connections.py`: regress exact reviewed-read search without provider I/O, warm direct binding, cross-owner isolation and revoked-account denial.

No changes to provider permissions, OAuth, namespace isolation or mutation approval. Production private host requires repinning. The cache is process-local (not a durable shared index); long-lived cross-request SDK sessions are intentionally not introduced across the existing per-operation isolation boundary. Production timing and multi-operation verification remain required.


## 2026-12-10 — Preserve MCP structured collections and diagnose safe failure categories

- `api/agent_platform/mcp_host.py`: accept SDK-validated structured arrays as well as objects without dropping or reinterpreting them. Existing error, continuation, content-type and size limits remain.
- `api/agent_platform/mcp_network_boundary.py`: map fixed local exceptions to allowlisted failure categories; never emit arbitrary provider errors or credentials.
- `apps/sandbox_runner/mcp_runner.mjs`: retain the new allowlisted categories in private host logs.
- `api/tests/test_mcp_host.py`: cover object and array results, including empty arrays, and preserve scalar rejection.
- `api/tests/test_mcp_github_boundary.py`: exercise sanitized category parsing and reject unknown diagnostic strings.

Live repository-scoped CI qualification (test repository run 48694351956): REST listed three branches; MCP issue listing passed in 2.37s, MCP branch listing reached the result normalizer and failed with Invalid MCP structured content. This is distinct from prior approval and latency issues. Requires pinned host deployment. No permission or session changes.


## 2026-12-10 — Remove duplicate live MCP discovery within isolated invocation

- `api/agent_platform/mcp_host.py`: run an exact modern invocation using one SDK session with one fresh advertised schema check; keep existing broker grant, digest, argument and result checks. No cross-account sessions or retries.
- `api/agent_platform/mcp_network_boundary.py`: route signed modern invoke operations to the single-session path rather than discovering a tool in one session and rediscovering it in another.
- `api/tests/test_mcp_host.py`: exercise the actual namespace dispatch with a mocked SDK transport, assert one session/list/call, and reject changed schemas and ungranted tools without dispatch.

Production evidence: branch-list request took 21 seconds, including 0.1s search, 7.2s describe and 6.1s failed invoke. The host reported child_rejected, which does not establish the exact provider failure. Requires updating the pinned private execution host. No claim of measured post-change latency yet.


## 2026-12-10 — GitHub foreground read policy expansion

- `api/agent_platform/mcp_connections.py`: route all 26 independently reviewed GitHub reads in the observed live catalog through the existing read broker, including branch and issue listing, searches, commits, releases and account identity. Do not require action approval for these reads. Preserve GitHub user/repository permission enforcement and leave scheduled reads disabled.
- `api/tests/test_mcp_connections.py`: check policy classification, exact owner-scoped grants and normal catalog search for the newly reviewed operations; deny mutations through the read broker.

Unknown tools and mutations retain the existing risk/approval path. No OAuth expansion, new dispatcher, or execution host changes.


## 2026-12-10 — Agent gateway instruction budget correction

- `api/agent_platform/gateway_protocol.py`: distinguish the assembled system/developer instruction budget (64,000 characters) from the existing 30,000-character user, assistant and tool message limit. Preserve the 125,000-character aggregate conversation cap and all tool schema, authorization and protocol checks.
- `api/main.py`: log structural message lengths and types on gateway rejection, never prompt text or credentials.
- `api/tests/test_agent_gateway_protocol.py`: exercise production-sized text-block instructions, per-role bounds, and aggregate budget rejection.

Production reported HTTP 413 before inference with a two-message request and 51 tools below the 128-tool ceiling. This corrects the instruction-size boundary; actual provider acceptance remains to be tested.


## 2026-12-10 — Complete connected provider inventory in one tool call

- `api/agent_platform/mcp_managed_catalog.py`: add a single foreground inventory tool using the existing authenticated, cached live catalog. Return exact tool names, total, explicit completion, risk routing, or explicit configured-only fallback; no agent-driven pagination for a named provider inventory.
- `api/agent_platform/harness.py`: instruct the model to use the complete inventory once and stop, rather than loop over search pages.
- `api/tests/test_mcp_connections.py`: validate 48 advertised tools (beyond the search limit), dynamic action routing, and current account consent.

No execution host change or permissions expansion. Advertised inventory is not proof of successful invocation.


## 2026-12-10 — Preserve MCP action and context quota operations with telemetry

- `api/agent_platform/mcp_managed_catalog.py`: retain the existing metered operation contract for exact receipt reads without a known provider, and pass the already-authorized alias for action descriptions, action preparation and context reads. Fixes the integration failure when the new action path used the older quota-call signature; no authorization or dispatch changes.

## 2026-12-10 — Reconcile automatic MCP consent with observability wrapper

- `api/agent_platform/mcp_managed_catalog.py`: forward the explicitly consented automatic account IDs through the existing telemetry wrapper to the private catalog builder; preserve foreground-only validation, per-use authority, and discovery outcome recording. Resolves the integration regression identified by existing offline tests.

## 2026-12-10 — Private Python runner catalog dispatch correction

- `api/agent_platform/mcp_network_boundary.py`: admit the metadata-only catalog operation in the actual Python runner entrypoint; the Node route and signed API transport already supported it. Production showed a child exit before namespace launch.
- `api/tests/test_mcp_github_boundary.py`: exercise the real runner entry with a synthetic catalog operation and assert dispatch and receipt.

No changes to credentials, namespace checks, write authority or user approval. Requires updating the pinned private execution host.


## 2026-12-10 — Live MCP discovery rather than static capability enumeration

- `api/agent_platform/mcp_host.py`: enumerate live server-advertised tool names and bounded descriptions using the existing SDK; discovery never invokes tools; schema validation remains exact at describe/invoke.
- `api/agent_platform/mcp_network_boundary.py`: transport a catalog-only operation over the existing signed private namespace host; no new egress or executable command capability.
- `api/agent_platform/computer.py`: accept the catalog operation in the existing signed private transport.
- `apps/sandbox_runner/mcp_runner.mjs`: accept catalog operation in the fixed host dispatcher.
- `api/agent_platform/mcp_connections.py`: resolve current owner-scoped OAuth authority for live catalog and exact newly advertised actions. Existing reviewed and scheduled grants stay unchanged.
- `api/agent_platform/mcp_actions.py`: reuse the immutable action ledger and existing approval endpoint for newly advertised tools, with live schema/description and identity validation at execution. Unknown tools cannot auto-execute.
- `api/agent_platform/mcp_managed_catalog.py`: query live metadata lazily for relevant connected providers, use owner/token-partitioned bounded TTL cache and pagination, route discovered names through existing action tools, distinguish live and configured-only inventory.
- `api/agent_platform/first_party_chat.py`: share per-turn live discovery state across first-party foreground app search and action catalog.
- `api/agent_platform/harness.py`: teach model to discover actual server inventory, page results, and accurately report metadata fallback.
- `api/tests/test_mcp_connections.py`: regressions for live-discovered tools and authorization on cache hits.
- `api/tests/test_mcp_actions.py`: regression for one-shot dynamic action approval.
- `apps/sandbox_runner/mcp_runner.test.mjs`: regression for catalog operation transport.

Requires updated private Computer/MCP execution-host image as well as API deployment. Live enumeration is bounded to 500 tools per provider and 20 results per query; dynamically discovered unknown tools require exact confirmation rather than trusting remote read-only hints. Reviewed direct reads and routine GitHub writes retain their current paths. Dynamic resource/prompt enumeration and universal direct routine-action classification remain outstanding; no scheduled/delegated scope expansion.


## 2026-12-10 — Routine action qualification fixture correction

- `api/tests/test_mcp_actions.py`: include the required OAuth scope and GitHub App permission fields in the synthetic routine-action policy used by the PostgreSQL ledger test; retain all assertions and production policy checks.

## 2026-12-10 — Risk-routed foreground MCP actions

- `api/agent_platform/mcp_connections.py`: declare separately reviewed routine action candidates in provider manifests; only GitHub's supported file, branch, PR and issue-create argument contracts initially qualify.
- `api/agent_platform/mcp_actions.py`: validate current-user exact target and routine action policy, bind to authenticated request identity, and reuse the existing immutable one-shot ledger and dispatch fence. Unknown, bulk, destructive, sensitive-path or ambiguous operations remain confirmation-gated. Recheck live owner, OAuth, automatic consent, provider policy and schema before actual dispatch. Never automatically retry uncertain effects.
- `api/agent_platform/mcp_managed_catalog.py`: expose reviewed action discovery and route eligible explicit foreground requests to the common action service; retain pending approval for nonroutine actions and require observed receipts.
- `api/agent_platform/first_party_chat.py`: supply trusted foreground request identity and prompt to routine routing; no delegated or background writes.
- `api/agent_platform/harness.py`: instruct the model to interpret the returned action state and independently verify effects, without routine extra confirmation.
- `api/agent_platform/tool_outcomes.py`: classify trusted routine action receipt states, stop on pending or uncertain outcomes and avoid treating rejected operations as successful.
- `api/tests/test_mcp_actions.py`: test explicit target policy, risky fallbacks, wrong-request rejection, receipt classification and duplicate-dispatch protection with the PostgreSQL ledger.
- `api/tests/test_mcp_connections.py`: test automatic discovery of reviewed action, resource and prompt categories plus live revocation.
- `api/tests/test_first_party_agent_stream.py`: test repository-file destinations do not create downloadable artifact obligations.
- `api/agent_platform/execution_contract.py`: distinguish repository file changes from explicitly requested downloadable files.

This is a provider-neutral policy extension with first GitHub argument contracts, not a blanket authorization of unknown tools. Production feature flag values remain unverified; no live user write has yet been qualified.


## 2026-12-10 — Discover all reviewed foreground MCP capability categories

- `api/agent_platform/mcp_managed_catalog.py`: expose reviewed reads, inert action preparation, exact resources and prompts without manual account selection for unique opted-in accounts. Directory returns access requirements and runtime-unavailable state; no model-callable approval or write execution.
- `api/agent_platform/mcp_connections.py`, `mcp_actions.py`: recheck automatic foreground consent at live context/action discovery and draft preparation; retain exact immutable action approval and current provider policy checks. No unattended writes or expanded scheduled authority.
- `api/agent_platform/harness.py`: explicitly discover external writes/context through the app directory, not the read-only search; explain runtime unavailable instead of requesting meaningless selection.
- `api/agent_platform/execution_contract.py`: do not classify explicit external repository destinations as chat downloads; retain explicit downloadable artifact obligations.
- `api/agent_platform/first_party_chat.py`: log safe runtime/action/context readiness booleans for production qualification.
- Regression tests cover automatic discovery categories, revocation, unavailable action runtime, and repository file vs downloadable artifact.

Only reviewed provider capabilities are advertised; arbitrary unreviewed remote tools and unsupported MCP protocol features remain out of scope. Production action gate values are not readable through the connected Railway interface; validate readiness and actual approved file write after deployment.


## 2026-12-10 — Model-led connected service discovery and automatic foreground access

- `api/agent_platform/mcp_connections.py`: encrypted owner/account-bound explicit automatic foreground-read consent, off for legacy connections, preserved through token refresh, rechecked under the grant transaction; no schema migration or credential exposure.
- `api/agent_platform/mcp_connection_http.py`: explicit connect consent and authenticated CSRF-checked consent update endpoint; clean OAuth completion link back to chat.
- `api/agent_platform/mcp_managed_catalog.py`: provider-neutral bounded ranked search across reviewed app metadata, including unconnected providers; expose only a few search results, not thousands of tool schemas. Automatically bind only uniquely resolved active accounts with explicit consent, preserving per-use authority and the common isolated broker; ambiguous accounts require user choice. Automatic consent does not authorize writes, resources or scheduled execution.
- `api/agent_platform/first_party_chat.py`: offer app discovery in authenticated foreground text even with zero selected accounts; automatically make eligible reads discoverable without browser selection; core chat continues if the optional directory is unavailable. No authority expansion to delegated/voice/worker runs.
- `api/agent_platform/harness.py`: model-led service choice, connect/enable/choose only when needed, exact reviewed tool identifiers, no arbitrary URL or credentials.
- `api/agent_platform/run_telemetry.py`: record search_apps as a bounded tool family.
- `web/frontend/src/NativeMcpCenter.jsx`: connect once with disclosed automatic-read consent; account-scoped revocation toggle, provider-filtered app settings from discovery.
- `web/frontend/src/PersonalTemplate.jsx`: first-party app-directory deep link, compact optional app management control.
- `api/tests/test_mcp_connections.py`: cover old-account default denial, owner isolation, explicit consent, refresh, revocation, ambiguity and unconnected-service discovery.
- `web/frontend/tests/native-routing.spec.js`: distinguish existing manual selection from new automatic consent and retain account isolation regression.

This is an initial reviewed-registry implementation, not arbitrary server installation or unbounded registry capacity. Existing manifest and provider limits remain. No new scheduler, new execution backend, or permission to mutate provider state. OAuth completion returns to chat; automatically resuming the original request is not yet implemented. CI and production qualification pending.


## 2026-12-10 — Shared connected-app latency and composer improvements

- `api/agent_platform/mcp_managed_catalog.py`: bounded 120-second, 128-entry process-local metadata cache for the existing isolated broker; every lookup requires fresh owner/account/credential authorization; no cached credentials or execution authority. Rebuild the restricted adapter from safe exact-schema metadata, avoiding a redundant remote discovery before invocation. The private host still rediscovers and validates exact schema and arguments; failures invalidate cached metadata, never retry automatically. Log fixed cache and invocation timing fields only.
- `api/tests/test_mcp_connections.py`: exercise warm description and invocation, owner separation, failed-call eviction, token redaction and live reauthorization/revocation with synthetic grants.
- `web/frontend/src/PersonalTemplate.jsx`: replace the detached account-count banner with a compact Apps control in the composer toolbar; show known account labels in the tooltip, preserve explicit selection and existing management surface.
- `web/frontend/tests/native-routing.spec.js`: check composer placement, selected count persistence and identity reset.

Production GitHub file read was demonstrated; a missing README returned an opaque child rejection. This increment does not change the pinned execution host or claim provider-error classification, cold-start acceleration, multi-provider live qualification or a measured latency SLA. Future providers must pass the same shared authorization, schema, timing, error and UX qualification; no GitHub-specific fast path.


## 2026-12-10 — Preserve selected MCP accounts across same-tab navigation

- `web/frontend/src/runtime.jsx`: save only validated opaque MCP aliases and confirmed account identity in tab-local session storage; no bearer credentials or new authority. Clear on logout or account mismatch.
- `web/frontend/src/AccountTemplate.jsx`: restore the explicit selection for the verified identity and clear it on logout.
- `web/frontend/src/workspace-controller.js`: restore selection before the chat session is initialized, using the verified profile identity; optional profile failure does not grant restored authority. Existing per-request alias validation remains mandatory.
- `web/frontend/src/NativeMcpCenter.jsx`: persist explicit checkbox changes, prune revoked accounts and retain same-tab selections across navigation.
- `web/frontend/src/PersonalTemplate.jsx`: expose selected account count and a link to review apps directly in the composer.
- `api/agent_platform/first_party_chat.py`: log only the selected-account count and bound catalog-tool count for each request, not aliases, message bodies, tokens or provider responses.
- `web/frontend/tests/native-routing.spec.js`: cover account selection to full chat navigation, page reload, actual submitted alias and different identity reset.

Verified source defect: the account page used in-memory state, while the chat controller reset selected aliases when initializing the next page. The user has successfully completed live GitHub OAuth. Actual live MCP invocation from chat remains unverified. This change preserves explicit consent in the same tab, not across all devices or newly opened tabs.


## 2026-12-10 — Accept inline MCP text resources without dereferencing

- `api/agent_platform/mcp_host.py`: normalize already-returned textual embedded resources (the GitHub file-read result shape) into inert text blocks. Preserve order and the existing raw response byte ceiling, strip URI/metadata, reject binary resources, links, UI resources and unsupported MIME types. No network retrieval, rendering, permission expansion, fallback or retry.
- `api/tests/test_mcp_host.py`: cover ordered inline text extraction, metadata removal, and rejection of binary/link/UI shapes. Prior live GitHub qualification reached invocation and failed with unsupported_content; upstream GitHub server source confirms text files are embedded resources. Actual live qualification remains pending.

## 2026-12-10 — Preserve sanitized MCP failure through SDK task-group teardown

- `api/agent_platform/mcp_host.py`: preserve a single internally classified host failure when the pinned SDK wraps it in nested ExceptionGroups during context-manager teardown; ambiguous or mixed errors still fail closed with the generic message. Never unwrap cancellation or print raw provider errors. No retry, fallback, permission or output-validation changes.
- `api/tests/test_mcp_host.py`: check nested single host error and mixed/unknown group rejection. Live qualification remains pending.
- Reconcile the dual-SDK qualification probe with the production private namespace host change; retain authenticated TLS/legacy read checks and the additional modern read gate.

## 2026-12-10 — Modern MCP exact single dispatch

- `api/agent_platform/mcp_host.py`: use the official pinned SDK session's direct tool call after live schema verification, rather than the high-level helper that can automatically relist/resend on header mismatch. Preserve SDK result validation and all grant, namespace, size, timeout and normalization checks. Return fixed sanitized invocation failure reasons, without exposing provider data or adding fallback/retry.
- `api/tests/test_mcp_host.py`: exercise direct session invocation, prohibit the high-level helper, verify exact single call and sanitized output-schema rejection. Existing actual SDK conformance remains unchanged.
- `api/tests/mcp_egress_authenticated_ci.py`: allowlist the additional fixed failure reasons in the live qualification log. Prior live run passed negotiation and exact schema discovery, then failed on invocation; root cause and actual fix remain unverified pending fresh CI.

## 2026-12-10 — Modern MCP live failure localization

- `api/tests/mcp_egress_authenticated_ci.py`: separately qualify pinned SDK negotiation, advertised tools, exact schema discovery and read invocation inside the same restricted namespace. Log only fixed stage markers and allowlisted host reason codes; never raw provider messages, headers or payloads. Preserve exact grant, schema digest and read-only token; no production flag or policy changes. Previous run passed legacy reads and failed modern with `McpHostUnavailable`; rerun pending, no successful modern invocation claim.

## 2026-12-10 — GitHub live qualification follow-up

- `api/tests/mcp_egress_authenticated_ci.py`: use an ephemeral read-only Actions token for positive REST connectivity, then verify OAuth discovery and actual repository reads through both legacy and pinned modern SDKs. No user credentials or mutations.
- `api/tests/mcp_egress_linux_canary.sh`: eliminate dependence on unauthenticated GitHub REST rate limits (previous run returned 403 after network denial checks passed); test the modern SDK loopback proxy with the same isolated outer relay. No new reachable external socket.
- `.github/workflows/mcp-connections.yml`: use Python 3.12 and install both pinned SDK environments for actual authenticated qualification. Production remains unactivated pending results and real user consent.

## 2026-12-10 — OAuth HTTP client compatibility

- `api/agent_platform/mcp_connections.py`: select the actual Authlib client's HTTPX transport and response types for authorization, token exchange, refresh and revocation while retaining the canonical reviewed namespace wire transport. Live browser authorization initiation returned 200 but callback crashed because Authlib's httpx2 client received an incompatible httpx response stream. No direct-connect fallback or credential/authority changes.
- `api/tests/test_mcp_github_boundary.py`: exercise real Authlib token exchange, refresh and revocation through the actual restricted transport, for registered body and Basic authentication. Synthetic credentials only. No production provider token exchange is simulated as a live success.


## 2026-12-10 — Reuse existing namespace execution host for MCP

- `api/agent_platform/mcp_network_boundary.py`: add explicit remote execution transport through the existing private namespace host, preserving all reviewed OAuth and tool-grant validation, credential-free preflight, namespace readiness before credential handoff and no local/direct fallback. Fixed host entrypoint runs as dedicated uid/gid 10002 with cleared environment. Production API container rejected namespace creation; existing Computer VM passed namespace qualification. This is an execution substrate migration, not a new provider architecture or a new service.
- `api/main.py`: after actual namespace readiness, verify credential-free GitHub OAuth discovery through the selected transport with a bounded deadline; log fixed success/failure only.
- `api/agent_platform/computer.py`: add one internal signed fixed-operation dispatch, bound to private namespace host identity and nonce-verified response, without allocating a Computer session or exposing a model tool. No user workspace authority is conferred.
- `apps/sandbox_runner/server.mjs`: expose exact signed MCP route only with namespace backend, durable nonce coordination and explicit execution-host flag; existing Computer authority and offline guest policy unchanged.
- `apps/sandbox_runner/mcp_runner.mjs`: launch only the fixed Python module under separate uid/gid, bounded input/output/deadline, sanitized environment, cancellation and no raw output logging. One active MCP operation.
- `apps/sandbox_runner/mcp_runner.test.mjs`: reject arbitrary command operations, oversized input and unverified receipts.
- `apps/sandbox_runner/Dockerfile.namespace`: build from repository root; package canonical MCP code directly and pinned SDK interpreters alongside the existing Computer image, with distinct unprivileged identity. Keep existing Computer binaries, guest helper and isolation.
- `apps/sandbox_runner/package.json`: include the new transport contract tests.
- `api/tests/test_mcp_github_boundary.py`: verify explicit remote routing and denial without local fallback.
- `api/tests/mcp_egress_linux_canary.sh`: preserve all negative kernel/firewall checks and remove the flaky anonymous REST fixture (HTTP 403); require the authenticated positive check below.
- `api/tests/mcp_egress_authenticated_ci.py`: verify a real authenticated REST read using the existing ephemeral read-only CI token. No token on argv or in logs; actual legacy MCP invocation remains required.

Deployment order: verify runner image and actual signed credential-free readiness first; then activate DRAGONZPYDER_MCP_REMOTE_RUNNER_ENABLED on the API. The existing Computer service is currently pinned to an earlier commit; no production service mutation or write permission expansion by this PR alone. New route disabled by default. Current code and tests do not establish actual remote readiness, OAuth or GitHub repository access.


## 2026-12-10 — Residual execution architecture cleanup

- `api/agent_platform/personal_bridge.py`: Remove the unused prompt-only checkpoint matcher, superseded by the exact server-generated turn ID in the shared execution contract. Current signed Personal dispatch, authorization, scheduled-read compatibility, and historical status are unchanged.
- `api/tests/test_personal_quota_checkpoint.py`: Migrate the historical prompt-only tests to the canonical exact-turn contract, including repeated/superseded turns and missing checkpoints; retain receipt isolation coverage. CI pending.
- `docs/universal-harness-v4.md`: Record the residual compatibility and transport audit, distinguish active conditional paths from teardown/diagnostic helpers, and list cutover gates without claiming production qualification.


- `api/agent_platform/persistent_graph.py`: Remove inert history-only factory mode; retain scoped historical status, cancellation and existing authorization.
- `api/agent_platform/personal_goal_tools.py`: Remove inert history-only mode; preserve historical goal status/cancellation and signed account validation.
- `api/agent_platform/personal_bridge.py`: Remove obsolete history-only factory arguments from signed Personal callers; preserve account scoping and historical access.
- `api/tests/test_persistent_graph.py`: Verify historical graph tools never expose scheduling even when stale scheduler flags are set.
- `api/tests/test_personal_goal_tools.py`: Verify historical goal status and cancellation are the only exports.
- `api/tests/test_personal_mcp_bridge.py`: Update signed Personal factory call assertions without weakening scoped authorization.
- `api/main.py`: Remove retired Personal scheduler/controller and native realtime voice flags from reviewed runtime configuration; preserve live gates.
- `web/main.py`: Remove retired scheduler/controller and native realtime voice flags from reviewed Web configuration; no Railway variable changes.
- `api/tests/test_usage_audit.py`: Verify obsolete flags are not advertised even when present in the environment.
- `web/tests/test_native_first_party_proxy.py`: Verify the Web configuration inventory excludes retired flags.
- `api/agent_platform/monitor.py`: Correct outdated scheduler documentation to reflect retained deterministic operator diagnostics; remove unused timedelta import. No monitor behavior or stored records change.

## 2026-12-10 — Pin browser acceptance runner

- `.github/workflows/web.yml`: pin React browser usability checks to Ubuntu 24.04; ubuntu-latest selected 26.04 and Playwright dependency installation failed before tests ran. Keep all browser assertions and dependency installation enabled.

## 2026-12-10 — Native execution presentation convergence

- `web/frontend/src/PersonalTemplate.jsx`: keep pending progress before response text, move settled execution evidence after the answer and ordered GenUI, consolidate the ordinary completed receipt into one collapsed disclosure, and preserve expanded failure, uncertain, planned and artifact-bearing records. Reuse bounded backend receipt projection for context and transcript. No changes to transport, action authorization, tool execution, persistence or receipt semantics.
- `web/frontend/tests/native-routing.spec.js`: add mocked streamed appearance_get/appearance_update regression, verify live progress and ordered final widget plus one collapsed receipt with evidence accessible on expansion. Existing complex artifact and incomplete-outcome regressions remain. CI and authenticated production verification pending.

## 2026-12-10 — Production MCP launcher failure

- `api/agent_platform/mcp_network_boundary.py`: require a fixed readiness handshake after child namespace/interface/capability verification, before passing any operation data. Drain bounded stderr into fixed diagnostic categories without logging raw output. Add no-authority credential-free preflight operation; no direct fallback.
- `api/Dockerfile`: align Debian release with the previously qualified Bookworm probe image; this is a candidate correction, not a verified root cause.
- `api/main.py`: run bounded credential-free startup preflight in actual API container, log fixed success/failure; unrelated chat remains available and provider operations still fail closed.
- `api/agent_platform/mcp_connection_http.py`: map launch failure/timeouts during OAuth initiation to controlled HTTP 503 instead of raw 500.
- `api/tests/test_mcp_github_boundary.py`: assert diagnostic categories never return raw provider output. Production logs confirmed provider and connection list HTTP 200, then GitHub start HTTP 500 caused by child stdin connection reset. Exact launcher cause remains unverified until production startup evidence. No flag, secret or service changes.


## 2026-12-10 — Canonical capability selection telemetry

- `api/agent_platform/capability_hub.py`: Record bounded capability catalog, selection, rejection and exposure observations through the optional run telemetry collector in the canonical selector. Keep authorization, capacity checks and schema selection unchanged; no retired routing implementation is restored. Production trace verification remains pending.

## 2026-12-10 — Account Connected Apps session projection

- `web/frontend/src/AccountTemplate.jsx`: project the server-confirmed account identity into the existing shared workspace session after successful identity read; clear it and selected MCP aliases on logout. Account settings previously signalled native mode without supplying a session, so Connected Apps silently skipped requests. Backend cookie and CSRF authorization unchanged.
- `web/frontend/src/NativeMcpCenter.jsx`: display explicit missing-session or first-party routing state instead of an empty catalog.
- `web/frontend/tests/native-routing.spec.js`: regression covers opening account settings and rendering a returned GitHub provider. Browser CI and production acceptance pending.

## 2026-12-10 — Production integration candidate reconciliation

- `api/tests/test_fastapi_gateway.py`: Reconcile mounted native contract test with installed FastAPI route enumeration; check exact browser routes and retired admission paths.
- `.github/workflows/mcp-connections.yml`: Retain the newer MCP namespace qualification workflow and remove obsolete legacy wake executor checks without dropping network tests.
- `api/tests/test_mcp_connections.py`: Retain both shared browser authorization and GitHub pilot regression tests.


## 2026-12-10 — Staging-only real acceptance runner

- `web/main.py`: Report staging-only Web deployment SHA and private upstream readiness; reject native staging proxying to the public/default API.
- `api/agent_platform/first_party_chat.py`: Include actual staging API deployment SHA in the rollout status; production response contract unchanged.
- `web/frontend/package.json`: Add opt-in live acceptance command and syntax validation without running paid cases in ordinary CI.
- `web/frontend/scripts/live-acceptance.mjs`: Real Chromium login, distinct expiring owner identities, isolated file readback, invalid CSRF and cross-owner checks; explicit computer or voice qualification cases, no mutation replay, no secrets or response bodies logged.
- `web/tests/test_native_first_party_proxy.py`: Verify staging status attestation and rejection of native public upstream routes.
- `api/tests/test_fastapi_gateway.py`: Verify staging status commit attestation is conditional on staging environment. Actual live qualification pending.

## 2026-12-10 — Release candidate exact component records

- `web/frontend/src/LuminousShell.jsx`: Contextual execution tab projects only selected transcript evidence and bounded last-read approval information.
- `web/frontend/src/McpActionReview.jsx`: Reuse exact provider action review in native inbox and trusted receipt UI; scope snapshot to browser session and invalidate on mutation.
- `web/mesh.js`: Import independent transcript store directly rather than importing the React presentation module.
- `web/frontend/src/NativeGoals.jsx`: Route task and connector grant JSON requests through shared authenticated transport and fence controls by originating session.
- `web/frontend/src/PersonalTemplate.jsx`: Route memory requests through shared transport and restore keyboard focus when navigating the active native workspace.
- `web/frontend/src/design-tokens.css`: Add keyboard-visible focus and respect reduced-motion preference in native workspace surfaces.
- `web/frontend/tests/native-routing.spec.js`: Exercise revision ambiguity without automatic replay and active workspace Escape/focus behavior.
- `web/tests/test_native_first_party_proxy.py`: Verify browser capability route forwarding and reject cross-origin mutation without contacting upstream.

## 2026-12-10 — Combined release qualification and browser safety

- Integration candidate combines backend and frontend changes with both parent histories; no production rollout.
- `web/frontend/src/NativeFileLibrary.jsx`: Shared JSON transport, session-scoped library, synchronous revision lock, explicit uncertain outcome and no silent retry; retain returned listing on read error.
- `web/frontend/src/NativeGoals.jsx`, `web/frontend/src/PersonalTemplate.jsx`: Canonical task and memory JSON client, session-scoped task controls, focus active workspace, Escape recovery and voice dialog focus containment.
- `web/frontend/src/design-tokens.css`, `web/frontend/tests/native-routing.spec.js`: Keyboard focus and reduced motion, active workspace/assistant panel regression.
- `api/tests/test_fastapi_gateway.py`: Assert actual mounted browser capability route methods including hidden MCP routes, and retired voice admission absence. CI/live qualification pending.

## 2026-12-10 — Artifact workspace domain and linked revisions

- `web/frontend/src/NativeFileLibrary.jsx`: Dedicated artifact library, readback and structured editing domain; show server-reported parent and direct revision relationships, navigate previewable linked files; retain immutable originals.
- `web/frontend/src/NativeMcpCenter.jsx`, `web/frontend/src/PersonalTemplate.jsx`: Separate artifact UI ownership from connected apps; preserve existing preview exports for compatibility.
- `web/frontend/tests/native-routing.spec.js`: Assert revision history appears after a verified structured copy; mocked browser acceptance, not live qualification.

## 2026-12-10 — Native approval inbox and contextual execution convergence

- `web/frontend/src/transcript-store.js`: Extract framework-independent native transcript, retained views, stable receipts and public execution store from presentation, retaining existing bounds and conversation filters.
- `web/frontend/src/PersonalTemplate.jsx`: Consume shared store; native approvals workspace uses canonical exact-action reviewer; originating pending receipts expose targeted user-initiated review; contextual execution reads existing transcript evidence only.
- `web/frontend/src/workspace-controller.js`, `web/mesh.js`: Import transcript store directly rather than React presentation. Reset native approval summary when session changes.
- `web/frontend/src/McpActionReview.jsx`, `web/frontend/src/runtime.jsx`: Shared reviewer supports explicit inbox and trusted target action ID; summary is last read of bounded returned records, session-scoped and invalidated on mutation. No new action authority or automatic replay.
- `web/frontend/src/LuminousShell.jsx`, `web/frontend/src/design-tokens.css`: Add contextual execution tab with compact evidence and accessible focus; expose only last-read approval count where known.
- `web/frontend/tests/native-routing.spec.js`: Fixture verifies no inline auto-read, exact originating action selection, canonical account-wide inbox and no unsolicited mutation. CI/live acceptance pending.

## 2026-12-10 — Canonical native browser voice convergence

- `web/companion.js`: Native browser uses canonical `/voice/sessions` start/end and bounded audio capture; remove retired modular and direct native WebRTC dispatch. Retain separate legacy Operly compatibility. Native readiness fails closed and native audio does not require WebRTC.
- `web/frontend/src/workspace-controller.js`: Remove obsolete transcript/start/end bridge and native voice branch in ordinary chat submission. Bind committed voice readback to originating session and conversation; never resubmit the agent turn.
- `web/frontend/src/PersonalTemplate.jsx`: Align native voice visibility with canonical readiness and session.
- `web/frontend/tests/native-routing.spec.js`: Canonical session/audio fixture without WebRTC; verify absence of fallback on unavailable canonical readiness. CI and live acceptance pending; no deployment.

## 2026-12-10 — Composer notice pointer interaction

- `web/frontend/src/design-tokens.css`: Explicitly enable pointer hit testing and visible keyboard focus for actionable background/app notices inside the floating composer; preserve transparent overlay behavior elsewhere.
- `web/frontend/tests/native-routing.spec.js`: Preserve actual browser click, assert hit testing with a trial click, and coordinate fixture recovery with the pointer event rather than racing periodic polling. CI rerun pending.

## 2026-12-10 — Native recurring and event trigger management

- `web/frontend/src/NativeTriggers.jsx`: Add first-party owner-scoped cron and event list/read management via the shared JSON/CSRF client. Present authoritative UTC expression, occurrence claim bounds, expiry, trigger filters/phase plan and one-run event-file authority. Fresh exact record review precedes explicit confirm/cancel; validate returned identity/state and distinguish local cancellation from scheduler cleanup. Fence session/view reads; do not create schedules, infer next-run times, retry mutations or claim verified execution.
- `web/frontend/src/NativeGoals.jsx`: Integrate trigger records in Tasks with existing filters and workflow-detail selection from an authoritative goal ID; retain finite and historical goal surfaces.
- `web/frontend/tests/native-routing.spec.js`: Mock cron/event list and detail, verify no mutation until explicit review and confirmation, correct CSRF and exact route, and distinguish unconfirmed provider cleanup from local cancellation. CI/live acceptance pending.

## 2026-12-10 — Refresh reliability and connected account lifecycle

- `web/frontend/src/runtime.jsx`: Add account-session-owned MCP catalog and conversation-scoped workflow refresh state to the existing workspace store; no persistent browser credentials.
- `web/frontend/src/workspace-controller.js`: Reset account state on session identity change; remove the redundant global MCP selection event; distinguish current/stale workflow receipt reads, fence overlapping or wrong-view responses, allow explicit read-only retry without inference or replay.
- `web/frontend/src/NativeMcpCenter.jsx`: Reuse shared same-origin/CSRF transport, retain last verified account metadata and selections on read failure, expose recorded active/expired/revoked status and scope strings, validate local disconnect confirmation and remove confirmed revoked aliases, allow fresh authorization only for reviewed providers. Guard session transitions and abort superseded reads; backend still owns authorization.
- `web/frontend/src/PersonalTemplate.jsx`: Show stale background/app state and direct read-only recovery controls; no automatic repeat of an action.
- `web/frontend/tests/native-routing.spec.js`: Mock provider lifecycle and read failure, verify selection preservation and inactive state, confirm explicit read-only receipt retry/deduplication without sending another chat. CI and authenticated production acceptance pending.

## 2026-12-10 — Ordered GenUI composition and provisional fence states

- `web/frontend/src/GenerativeUI.jsx`: Emit ordered prose, widget and neutral provisional parts using the existing lossless top-level token and exact-schema checks. Incomplete recognized UI fences and valid final-only panels show neutral status during streaming; invalid/excess blocks remain ordinary text, and the same three-block limit applies to preview and final. Reference-style links retain combined prose rendering to preserve document-scoped definitions. No new network/approval authority.
- `web/frontend/src/PersonalTemplate.jsx`: Render sanitized prose parts in source order with trusted React widgets; aggregate and deduplicate existing response links across the prose parts, preserving existing receipt scope and final-only authority.
- `web/frontend/tests/native-routing.spec.js`: Extend mocked browser regressions to assert prose-widget-prose ordering, incomplete and deferred placeholders, and the shared preview/final widget limit. CI pending; no live provider or production change.

## 2026-12-10 — Frontend contract and GenUI correctness

- `web/frontend/src/GenerativeUI.jsx`: Normalize CRLF before token validation and raise the bounded whole-response parse limit to 128 Ki characters; retain three top-level widgets, 8192-character per-widget payload, exact schemas, and static-only preview rules. Oversized responses fall back to ordinary markdown. No authority change.
- `web/frontend/src/PersonalTemplate.jsx`: Accept canonical UUID-scoped workflow failure receipt IDs, distinguish failure display from success, retain origin conversation checks and stable deduplication.
- `web/frontend/src/workspace-controller.js`: Align bounded stream accumulation with the 128 Ki character GenUI parser; final ledger response remains authoritative. No dispatch or permission change.
- `web/frontend/tests/native-routing.spec.js`: Add mocked browser regressions for long CRLF responses, invalid widget rejection, long streaming preview and origin-scoped failure receipt deduplication. CI pending; no live execution or deployment.

## 2026-12-09 — Share single-dispatch execution lifecycle

- `api/agent_platform/execution_contract.py`: Adopt or verify shared bounded execution and exact-turn recovery while retaining caller-specific authorization and cleanup.
- `api/agent_platform/runtime.py`: Adopt or verify shared bounded execution and exact-turn recovery while retaining caller-specific authorization and cleanup.
- `api/agent_platform/first_party_chat.py`: Adopt or verify shared bounded execution and exact-turn recovery while retaining caller-specific authorization and cleanup.
- `api/agent_platform/native_workflows.py`: Adopt or verify shared bounded execution and exact-turn recovery while retaining caller-specific authorization and cleanup.
- `api/agent_platform/workspace_bridge.py`: Adopt or verify shared bounded execution and exact-turn recovery while retaining caller-specific authorization and cleanup.
- `api/agent_platform/personal_bridge.py`: Adopt or verify shared bounded execution and exact-turn recovery while retaining caller-specific authorization and cleanup.
- `api/tests/test_personal_quota_checkpoint.py`: Adopt or verify shared bounded execution and exact-turn recovery while retaining caller-specific authorization and cleanup.
- `api/tests/test_agent_gateway_protocol.py`: Adopt or verify shared bounded execution and exact-turn recovery while retaining caller-specific authorization and cleanup.
- `api/agent_platform/CODE_MAP.md`: Adopt or verify shared bounded execution and exact-turn recovery while retaining caller-specific authorization and cleanup.
- `docs/codebase/IMPLEMENTATION.md`: Adopt or verify shared bounded execution and exact-turn recovery while retaining caller-specific authorization and cleanup.

No production changes; integrated CI pending.

## 2026-12-09 — Correct Web boundary CI target

- `.github/workflows/web.yml`: Verify Operly origin in canonical security module and its import by FastAPI; retain the browser inference prohibition and deleted server assertion.

## 2026-12-09 — Route root capability registration through shared hub

- `api/agent_platform/capability_hub.py`: Consolidate root tool registration, preserve existing authority and add tests or documentation.
- `api/agent_platform/harness.py`: Consolidate root tool registration, preserve existing authority and add tests or documentation.
- `api/tests/test_capability_hub.py`: Consolidate root tool registration, preserve existing authority and add tests or documentation.
- `api/tests/test_harness_product_surface.py`: Consolidate root tool registration, preserve existing authority and add tests or documentation.
- `api/agent_platform/CODE_MAP.md`: Consolidate root tool registration, preserve existing authority and add tests or documentation.
- `docs/codebase/IMPLEMENTATION.md`: Consolidate root tool registration, preserve existing authority and add tests or documentation.

No production changes; CI pending.

## 2026-12-09 — Restore Mesh image mock request assertion

- `web/tests/test_mesh_image_generation.py`: Decode HTTPX request content with json.loads; Request has no json() method. Preserve the exact outbound payload assertion.


## 2026-12-09 — Retire independent monitor scheduling paths

- `api/agent_platform/monitor_admin.py`: Remove legacy independent cron creation.
- `api/agent_platform/worker.py`: Remove duplicate scheduling or update diagnostics, regression and navigation.
- `api/agent_platform/monitor.py`: Remove duplicate scheduling or update diagnostics, regression and navigation.
- `api/agent_platform/local_monitor.py`: Remove duplicate scheduling or update diagnostics, regression and navigation.
- `api/agent_platform/local_monitor_cli.py`: Remove duplicate scheduling or update diagnostics, regression and navigation.
- `api/tests/test_agent_web_monitor.py`: Remove duplicate scheduling or update diagnostics, regression and navigation.
- `api/tests/test_local_monitor.py`: Remove duplicate scheduling or update diagnostics, regression and navigation.
- `api/tests/test_agent_stack_integration.py`: Remove duplicate scheduling or update diagnostics, regression and navigation.
- `api/agent_platform/WEB_MONITORING.md`: Remove duplicate scheduling or update diagnostics, regression and navigation.
- `api/agent_platform/LOCAL_COMPUTER_AUTONOMY.md`: Remove duplicate scheduling or update diagnostics, regression and navigation.
- `api/agent_platform/CODE_MAP.md`: Remove duplicate scheduling or update diagnostics, regression and navigation.
- `docs/codebase/FILE_INDEX.md`: Remove duplicate scheduling or update diagnostics, regression and navigation.
- `docs/codebase/IMPLEMENTATION.md`: Remove duplicate scheduling or update diagnostics, regression and navigation.

No production change; existing scheduler reconciliation and CI pending.

## 2026-12-09 — Remove duplicate Web Node HTTP backend

- `web/server.mjs`: Remove obsolete Node HTTP implementation or its backend-only tests; canonical FastAPI contract retained.
- `web/mesh-server.mjs`: Remove obsolete Node HTTP implementation or its backend-only tests; canonical FastAPI contract retained.
- `web/realtime-server.mjs`: Remove obsolete Node HTTP implementation or its backend-only tests; canonical FastAPI contract retained.
- `web/internal-inference.mjs`: Remove obsolete Node HTTP implementation or its backend-only tests; canonical FastAPI contract retained.
- `web/tests/mesh.test.mjs`: Remove obsolete Node HTTP implementation or its backend-only tests; canonical FastAPI contract retained.
- `web/tests/internal-inference.test.mjs`: Remove obsolete Node HTTP implementation or its backend-only tests; canonical FastAPI contract retained.
- `web/package.json`: Update canonical Web startup, CI coverage or navigation.
- `.github/workflows/web.yml`: Update canonical Web startup, CI coverage or navigation.
- `.github/workflows/ai-mesh.yml`: Update canonical Web startup, CI coverage or navigation.
- `web/README.md`: Update canonical Web startup, CI coverage or navigation.
- `web/CODE_MAP.md`: Update canonical Web startup, CI coverage or navigation.
- `web/tests/README.md`: Update canonical Web startup, CI coverage or navigation.
- `docs/codebase/FILE_INDEX.md`: Update canonical Web startup, CI coverage or navigation.
- `docs/codebase/IMPLEMENTATION.md`: Update canonical Web startup, CI coverage or navigation.

No production deployment or account cutover. Frontend build and browser utility tests retained. CI pending.

## 2026-12-09 — Adopt shared browser authentication across MCP and status

- `api/auth/dependencies.py`: Share browser request validation or retain compatible regression/architecture documentation.
- `api/agent_platform/mcp_connection_http.py`: Share browser request validation or retain compatible regression/architecture documentation.
- `api/agent_platform/first_party_chat.py`: Share browser request validation or retain compatible regression/architecture documentation.
- `api/tests/test_identity_request_dependencies.py`: Share browser request validation or retain compatible regression/architecture documentation.
- `api/tests/test_mcp_connections.py`: Share browser request validation or retain compatible regression/architecture documentation.
- `api/auth/README.md`: Share browser request validation or retain compatible regression/architecture documentation.
- `docs/codebase/IMPLEMENTATION.md`: Share browser request validation or retain compatible regression/architecture documentation.

No production changes; CI pending.

## 2026-12-09 — Unify shared execution evidence and recovery classification

- `api/agent_platform/execution_contract.py`: Move or consume the shared execution evidence/failure policy, update regression tests or navigation; preserve surface-specific authority and recovery boundaries.
- `api/agent_platform/personal_bridge.py`: Move or consume the shared execution evidence/failure policy, update regression tests or navigation; preserve surface-specific authority and recovery boundaries.
- `api/agent_platform/runtime.py`: Move or consume the shared execution evidence/failure policy, update regression tests or navigation; preserve surface-specific authority and recovery boundaries.
- `api/agent_platform/workspace_bridge.py`: Move or consume the shared execution evidence/failure policy, update regression tests or navigation; preserve surface-specific authority and recovery boundaries.
- `api/agent_platform/first_party_chat.py`: Move or consume the shared execution evidence/failure policy, update regression tests or navigation; preserve surface-specific authority and recovery boundaries.
- `api/agent_platform/native_workflows.py`: Move or consume the shared execution evidence/failure policy, update regression tests or navigation; preserve surface-specific authority and recovery boundaries.
- `api/agent_platform/progress_guard.py`: Move or consume the shared execution evidence/failure policy, update regression tests or navigation; preserve surface-specific authority and recovery boundaries.
- `api/agent_platform/harness.py`: Move or consume the shared execution evidence/failure policy, update regression tests or navigation; preserve surface-specific authority and recovery boundaries.
- `api/tests/test_agent_gateway_protocol.py`: Move or consume the shared execution evidence/failure policy, update regression tests or navigation; preserve surface-specific authority and recovery boundaries.
- `api/tests/test_personal_mcp_bridge.py`: Move or consume the shared execution evidence/failure policy, update regression tests or navigation; preserve surface-specific authority and recovery boundaries.
- `api/agent_platform/CODE_MAP.md`: Move or consume the shared execution evidence/failure policy, update regression tests or navigation; preserve surface-specific authority and recovery boundaries.
- `docs/codebase/IMPLEMENTATION.md`: Move or consume the shared execution evidence/failure policy, update regression tests or navigation; preserve surface-specific authority and recovery boundaries.

No production changes; CI pending.

## 2026-12-09 — Retire redundant native voice admission

- `api/agent_platform/first_party_voice.py`: Remove realtime start/turn, keep scoped historical end and expiry cleanup.
- `api/agent_platform/modular_voice.py`: Remove room creation, token issuance, worker authorization and transcript execution; preserve restricted historical teardown.
- `api/agent_platform/openrouter_voice.py`: Own the session offer schema directly; preserve wire fields and canonical voice execution.
- `api/agent_platform/first_party_chat.py`: Advertise retired native voice transports as false regardless of stale flags.
- `api/Dockerfile.voice`: Remove retired standalone voice worker image.
- `api/requirements-voice.txt`: Remove retired standalone voice worker dependency manifest.
- `api/voice_worker.py`: Remove retired standalone LiveKit/Deepgram transport worker.
- `api/tests/test_first_party_voice.py`: Verify teardown-only routes and fixed provider hangup.
- `api/tests/test_modular_voice.py`: Verify teardown-only routes, secure cleanup credentials and room validation.
- `api/tests/test_native_harness_extensions.py`: Remove obsolete direct realtime turn test; canonical voice replay/owner tests remain.
- `api/tests/test_openrouter_voice.py`: Verify old flags cannot enable retired paths and canonical offer fields remain.
- `.github/workflows/dragonzpyder-api.yml`: Remove standalone worker import job.
- `api/README.md`, `api/agent_platform/README.md`, `api/agent_platform/CODE_MAP.md`, `docs/codebase/FILE_INDEX.md`, `docs/codebase/IMPLEMENTATION.md`, `docs/universal-harness-v4.md`, `CODEBASE.md`, `api/tests/README.md`: Update architecture and test navigation; retain historical schema guidance.

Operator dashboard reported OpenRouter enabled and both older native transports disabled; no standalone voice worker service observed. Historical session/provider state not independently inventoried, so teardown and schema migrations stay. No production data, provider session, environment or deployment change. CI pending.


## 2026-12-09 — Consolidate capability schema policy into the existing hub

- `api/agent_platform/capability_hub.py`: Own canonical model-led family catalog and schema exposure; retain existing provider binding and gateway ceiling.
- `api/agent_platform/harness.py`: Delegate to the existing hub rather than owning a separate selector implementation; preserve compatibility import and surface gates.
- `api/tests/test_capability_hub.py`: Verify shared selector identity and distinction between catalog size and provider ceiling.
- `api/tests/test_harness_v2.py`: Exercise canonical module directly; retain upstream guard and ceiling tests.
- `api/agent_platform/CODE_MAP.md`: Update capability ownership.
- `docs/codebase/FILE_INDEX.md`: Update capability hub responsibility.
- `docs/codebase/IMPLEMENTATION.md`: Document reconciliation with #246, remaining provider work and unchanged authority.

No provider, permission, feature flag, data or deployment change. CI pending.


## 2026-12-09 — Port canonical browser auth extraction from #300

- `api/auth/README.md`: Canonical request authentication guide and boundary.
- `api/auth/__init__.py`: Export immutable principal.
- `api/auth/dependencies.py`: Shared request resolver and method-aware dependency; no authority expansion.
- `api/auth/principal.py`: Subject-only immutable browser principal.
- `api/agent_platform/first_party_chat.py`: Preserve existing _owner gates and adapter seams while delegating resolution.
- `api/tests/test_identity_request_dependencies.py`: Retain reviewed offline authentication regression tests from #300; covered by existing identity-contracts CI glob.
- `CODEBASE.md`: Add auth navigation.
- `api/README.md`: Document request resolver ownership.
- `api/identity/README.md`: Link shared facade.
- `api/tests/README.md`: Add test navigation.
- `docs/codebase/FILE_INDEX.md`: Add new tracked paths.
- `docs/codebase/IMPLEMENTATION.md`: Document migrated scope and remaining identity route work.

No production change, provider call or data migration. Existing #299/#300 remain historical review branches; this port avoids overwriting intervening cleanup changes. CI pending.


## 2026-12-09 — Repair historical PostgreSQL test collection

- `api/tests/test_persistent_graph_postgres.py`: Restore repository API import path for root-invoked disposable PostgreSQL CI; no production behavior changes. Rerun required.

## 2026-12-09 — Remove retired legacy workflow executors (draft)

- `api/agent_platform/personal_wake.py`: Remove retired scheduled wake and controller implementation.
- `api/agent_platform/persistent_graph.py`: Retain historical graph status, integrity and scoped cancellation; remove schedule and execution functions.
- `api/agent_platform/personal_goal_tools.py`: Retain historical goal status and scoped cancellation; remove scheduling and keep signed account validation.
- `api/tests/test_persistent_graph.py`: Verify historical scope and scheduler-independent gate.
- `api/tests/test_personal_goal_tools.py`: Verify historical scope and no schedule tools.
- `api/tests/test_persistent_graph_postgres.py`: Replace retired execution fixtures with stored historical graph/goal integrity and isolation fixtures.
- `api/tests/test_mcp_schedule_selection.py`: Preserve signed account selection validation; remove retired dispatch fixture.
- `api/tests/test_personal_mcp_wake.py`: Remove retired wake executor tests.
- `api/tests/test_personal_mcp_wake_postgres.py`: Remove retired wake execution tests.
- `.github/workflows/dragonzpyder-api.yml`: Remove deleted tests from explicit CI lists.
- `.github/workflows/mcp-connections.yml`: Remove deleted source from compile and trigger lists; retain signed account validation.
- `CODEBASE.md`: Point scheduling navigation to native workflows.
- `README.md`: Update canonical scheduler and test navigation.
- `api/agent_platform/CODE_MAP.md`: Remove retired executor inventory and update history roles.
- `api/agent_platform/PERSONAL_GOALS.md`: Replace obsolete operating guide with historical compatibility guidance.
- `api/agent_platform/GOAL_CONTROLLER.md`: Mark removed controller and preserve history guidance.
- `api/agent_platform/TOOL_RUNTIME_ARCHITECTURE.md`: Mark old wake selection as historical.
- `api/tests/README.md`: Remove deleted test entries.
- `docs/codebase/FILE_INDEX.md`: Remove deleted paths and update history roles.
- `docs/codebase/IMPLEMENTATION.md`: Document retirement boundaries and retained evidence.

No production data mutation, scheduling, paid calls or deployment. CI and coordinated rollout review pending.


## 2026-12-09 — Retire legacy workflow worker registrations (draft)

- `api/agent_platform/worker.py`: Remove Personal MCP wake, execution graph and goal controller registrations; stale flags cannot restore them. Preserve native workflow, cron/event, maintenance and retained operator tasks.
- `api/agent_platform/personal_bridge.py`: Bind direct historical graph status using history-only tools.
- `api/tests/test_personal_mcp_bridge.py`: Verify direct status binds history-only tools with unchanged server-owned scope.
- `api/tests/test_agent_stack_integration.py`: Offline regression test confirms stale legacy flags do not register tasks and canonical native dispatch remains.
- `api/agent_platform/CODE_MAP.md`: Update worker ownership.
- `docs/codebase/FILE_INDEX.md`: Update worker description.
- `docs/codebase/IMPLEMENTATION.md`: Record operator-reported scheduler inventory and staged retirement boundary.
- `api/agent_platform/PERSONAL_GOALS.md`: Mark legacy worker retirement.
- `api/agent_platform/GOAL_CONTROLLER.md`: Mark legacy worker retirement.

No production deployment, environment mutation, scheduler cancellation or database state change. Legacy implementation files remain temporarily for offline regressions/rollback review; web monitor untouched. Reverify queue/schedule inventory immediately before coordinated rollout.


## 2026-12-09 — Prepare legacy workflow drain (draft)

- `api/agent_platform/personal_bridge.py`: Bind legacy goal and graph tools in history-only mode; preserve signed authority, status and cancellation; no new legacy scheduling exposed to the product agent.
- `api/agent_platform/personal_goal_tools.py`: Add history-only tool binding; preserve existing worker and offline scheduler behavior for drain.
- `api/agent_platform/persistent_graph.py`: Add history-only tool binding; preserve existing worker and historical lookup.
- `api/tests/test_personal_goal_tools.py`: Verify history-only binding excludes schedule and keeps identity server-bound.
- `api/tests/test_persistent_graph.py`: Verify history-only binding excludes schedule and keeps identity server-bound.
- `api/main.py`: Add all-time, aggregate legacy execution graph and Personal MCP goal inventories with latest updates; no private goal identifiers or payloads.
- `web/frontend/src/admin.jsx`: Display legacy inventories and distinguish all-time database states from Hatchet state.
- `api/agent_platform/PERSONAL_GOALS.md`: Document drain scope and remaining scheduler reconciliation.
- `api/agent_platform/CODE_MAP.md`: Update legacy tool responsibility.
- `docs/codebase/IMPLEMENTATION.md`: Record retirement phase, evidence and preserved authority.

No data mutation, paid inference, worker deregistration, flag change or production deployment. Existing Hatchet jobs and direct operator dispatch remain pending separate reconciliation. CI and rollout review required.


## 2026-12-09 — Retire disabled adaptive model router (draft)

- `api/agent_platform/adaptive_routing.py`: Remove disabled keyword-based and benchmark-based automatic runtime switching and alternate-model middleware; retain explicit configured supervisor/specialist models, benchmark aggregation and existing bounded same-model recovery.
- `api/agent_platform/model_capabilities.py`: Move reviewed profile validation unchanged; preserve optional approved-profile startup preflight.
- `api/agent_platform/runtime.py`: Use configured model client and canonical builder; retain parent budget propagation, preflight and default model route receipt.
- `api/agent_platform/harness.py`: Remove alternate routing middleware injection; retain bounded gateway inference recovery.
- `api/agent_platform/first_party_chat.py`: Use configured model, keep default route receipt and capability binding.
- `api/agent_platform/native_workflows.py`: Use configured parent-budget model; preserve checkpoint and authority boundaries.
- `api/agent_platform/personal_bridge.py`: Use configured model without changing signed delegation.
- `api/agent_platform/workspace_bridge.py`: Use configured model without changing workspace authorization.
- `api/main.py`: Remove retired adaptive gate from reviewed runtime configuration.
- `web/main.py`: Remove retired gate from reviewed web configuration.
- `api/tests/test_agent_stack_integration.py`: Preserve specialist model and parent-budget forwarding assertions without obsolete routing injection.
- `api/tests/test_native_harness_extensions.py`: Remove retired route-selection and alternate-model tests; preserve independent benchmark evidence assertions.
- `api/tests/test_native_workflows_postgres.py`: Drop obsolete gate from fixture.
- `api/tests/test_authoring_skills.py`: Preserve artifact requirement detection without retired selector.
- `api/agent_platform/luna_benchmark.env.sh`: Remove obsolete adaptive model aliases and gate.
- `api/agent_platform/README.md`: Document configured model and retired experiments.
- `api/agent_platform/CODE_MAP.md`: Update source responsibilities and preflight.
- `web/frontend/src/admin.jsx`: Retain task/receipt checks, replace experimental tier requirements with default configured route.
- `web/frontend/src/README.md`: Distinguish historical acceptance corpus from retained verification.
- `CODEBASE.md`: Link canonical preflight.
- `docs/codebase/FILE_INDEX.md`: Remove retired file entry and update chat description.
- `docs/codebase/IMPLEMENTATION.md`: Document model policy and preserve historical qualification limits.

Production adaptive flag observed off on API and desired Worker. No provider, authorization, budget, data, deployment or environment change. CI, downstream-client compatibility and rollback review pending. Stacked after decision-shadow retirement.


## 2026-12-09 — Retire disabled decision shadow experiment (draft)

- `api/agent_platform/decision_routing.py`: Remove experimental classifier, metered shadow transport and local decision prototype; production flag observed off. Preserve authoring procedures in file skills and historical usage records.
- `api/agent_platform/file_skills.py`: Move unchanged reviewed authoring skill tool into shared procedural skills.
- `api/agent_platform/harness.py`: Bind the same authoring tool from file skills; no capability grant change.
- `api/agent_platform/first_party_chat.py`: Remove advisory shadow invocation; keep response field null for older clients.
- `api/main.py`: Existing authenticated experimental endpoint now rejects with 410, no provider call; preserve auth boundary.
- `api/api_reference.py`: Document retired endpoint status.
- `api/tests/test_decision_routing.py`: Remove tests tied to retired classifier/transport; preserve independent artifact and skill contracts.
- `api/tests/test_authoring_skills.py`: Retain reviewed skill and artifact requirement regression cases.
- `api/tests/test_fastapi_gateway.py`: Verify retired endpoint refuses dispatch even when stale shadow flag is on.
- `.github/workflows/dragonzpyder-api.yml`: Run retained authoring regression module instead.
- `api/agent_platform/luna_benchmark.env.sh`: Remove obsolete shadow flag from isolated benchmark profile.
- `api/agent_platform/README.md`: Clarify retired shadow experiment.
- `api/agent_platform/CODE_MAP.md`: Update skill ownership.
- `api/tests/README.md`: Update regression navigation.
- `web/frontend/src/admin.jsx`: Remove retired Jev-only benchmark and evidence checks; preserve multilingual task and adaptive routing fixtures.
- `web/frontend/src/README.md`: Distinguish historical acceptance corpus from current shadow retirement.
- `docs/codebase/FILE_INDEX.md`: Update deleted/renamed path inventory and current gateway ownership.
- `docs/codebase/IMPLEMENTATION.md`: Record retirement and preserved compatibility.

No live deployment, flag change, data deletion or paid inference. Source dependency search and operator dashboard support the retirement; CI, external consumer checks and rollback review pending.


## 2026-12-09 — Retire standalone Node inference API (draft)

- `api/server.mjs`: Remove the redundant Node HTTP listener; FastAPI remains the sole API listener.
- `api/inference.mjs`: Remove the standalone Node provider transport; preserve existing FastAPI aliases and authorization.
- `api/package.json`: Remove the now-unused API-local Node package manifest; web and runner manifests are unchanged.
- `api/tests/gateway.test.mjs`: Remove tests tied to the retired listener; retain equivalent external contract coverage in FastAPI.
- `api/tests/test_fastapi_gateway.py`: Add offline authenticated JSON-completion and usage parity across both aliases, stream rejection and unknown route checks.
- `.github/workflows/dragonzpyder-api.yml`: Remove standalone Node compatibility job; Python gateway contracts run in the retained FastAPI job.
- `api/README.md`: Document sole FastAPI entrypoint.
- `api/tests/README.md`: Remove the retired test path.
- `docs/codebase/FILE_INDEX.md`: Remove four retired inventory entries.
- `docs/codebase/IMPLEMENTATION.md`: Document boundaries, preserved routes and verification gates.

Source search and Railway startup commands establish no standalone Node production service. Existing web compatibility paths, provider routes, database and credentials remain unchanged. CI and external consumer parity pending; no production deployment or paid provider test. This change is stacked on the standalone Personal Core retirement.


## 2026-12-09 — Retire standalone Personal Core staging experiment (draft)

- `api/Dockerfile.personal`: Remove dedicated standalone staging build definition.
- `api/requirements-personal.txt`: Remove standalone dependency manifest; main API dependencies unchanged.
- `api/personal_core/CAPABILITIES.md`: Remove retired staging capability plan; Git history preserves it.
- `api/personal_core/CODE_MAP.md`: Remove obsolete directory guide.
- `api/personal_core/README.md`: Remove obsolete deployment instructions; see canonical API guide.
- `api/personal_core/__init__.py`: Remove retired standalone package initializer.
- `api/personal_core/app.py`: Remove standalone disabled-by-default staging HTTP app; native chat and private gateway unchanged.
- `api/personal_core/budget.py`: Remove standalone budget implementation; no changes to canonical quota, ledger or stored state.
- `api/personal_core/identity.py`: Remove standalone OIDC verifier; canonical identity remains unchanged.
- `api/personal_core/models.py`: Remove standalone economy model selector; canonical model routing unchanged.
- `api/tests/test_personal_core.py`: Remove tests of retired standalone app only; preserve the private gateway regression in test_fastapi_gateway.py.
- `api/tests/test_fastapi_gateway.py`: Preserve the existing private Personal gateway rejection and ledger requirement regression unchanged.
- `.github/workflows/dragonzpyder-api.yml`: Remove only the standalone Personal Core test job; retained gateway regression runs in fastapi-contract.
- `api/README.md`: Identify canonical native chat and note staged retirement boundary.
- `api/tests/README.md`: Remove obsolete test inventory row.
- `docs/codebase/FILE_INDEX.md`: Remove deleted paths and directory guide; keep retained gateway test inventory.
- `docs/codebase/IMPLEMENTATION.md`: Document execution-path retirement, preserved contracts and verification limits.

Railway inventory showed no standalone Personal Core service in inspected projects. No external client census, source-index regeneration, CI execution, production change, database migration or paid inference was performed. Draft only; verify dependency and rollback gates before merge.

## 2026-12-10 — Universal MCP boundary convergence

- `api/agent_platform/mcp_network_boundary.py`: Replace the GitHub-only namespace with one provider-independent boundary for independently reviewed OAuth providers, public reads and exact signed Operly delegation; per-operation DNS-pinned HTTPS relay, fixed SDK selection, bounded data and no direct fallback. Use a separate pinned SDK v2 virtual environment, preserving the legacy adapter in the existing API.
- `api/agent_platform/mcp_github_boundary.py`: Retired, replaced by the common boundary.
- `api/agent_platform/mcp_connections.py`: Bind OAuth transport to reviewed issuer/resource and mark live owner-authorized grants isolated. GitHub App approval tools declare explicit app permission requirements rather than fictitious OAuth scopes; remote GitHub enforces user/installation intersection. No new provider grants without registry review.
- `api/agent_platform/mcp_broker.py`: Preserve isolated grant selection across catalog narrowing and route discovery/invocation through the common boundary.
- `api/agent_platform/mcp_host.py`: Negotiate modern SDK inside isolated interpreter, route probe and exact primitive operations through the same boundary.
- `api/agent_platform/mcp_interactive.py`: Use the same namespace for each explicitly approved interactive round.
- `api/agent_platform/mcp_actions.py`: Bind reviewed GitHub App permissions into the approval digest and response, preserving exact action claims.
- `api/agent_platform/operly_mcp_client.py`: Route signed HTTPS Operly delegation through the same boundary when enabled, preserving upstream workspace authority and LangChain tool contract; private staging path unchanged.
- `api/agent_platform/mcp_adapter.py`: Route reviewed public grants through the same boundary; production public MCP rejects missing namespace gate.
- `api/Dockerfile`: Install isolated pinned modern SDK alongside existing dependencies.
- `api/requirements.txt`: Explicitly declare JSON Schema validation in the API dependency set; the one-shot minimal image previously lacked it in the parent interpreter. The shared boundary reached Microsoft Learn discovery but invocation stopped before dispatch due to this missing dependency.
- `api/tests/Dockerfile.mcp-egress-probe`: Explicitly install the parent JSON Schema dependency. The temporary Railway qualification service was removed at operator request after recording its results.
- `api/tests/test_mcp_github_boundary.py`: Expand tests to multiple reviewed providers, app permission grants, anonymous and signed Operly authority.
- `api/tests/mcp_github_boundary_live.py`: Extend one-shot live smoke to a second real provider using the actual isolated SDK v2 path.
- `api/tests/Dockerfile.mcp-egress-probe`: Package the common module and pinned SDK v2 for live qualification.

The prior GitHub-only Railway probe passed; this successor revision is not yet qualified. Production flags remain disabled. Optional callbacks, remote tasks, arbitrary resource templates and unsupported credential/transport methods remain separate implementation requirements. Existing action ledger and user consent are mandatory.

## 2026-12-10 — GitHub namespace read-pilot implementation (superseded)

- `api/agent_platform/mcp_github_boundary.py`: Implement bounded per-operation Bubblewrap execution with read-only code mount, cleared environment, verified network namespace and zero capabilities, per-operation Unix relay, exact DNS-pinned HTTPS authorities and bounded credential transport. Only GitHub file/issue reads, OAuth discovery/exchange/refresh and documented app-token revocation. No arbitrary tool, shell, direct-connect fallback or user-provider registry.
- `api/agent_platform/mcp_connections.py`: Route OAuth transport through the namespace when enabled; production requires the additional boundary flag, rejects incompatible external flags and restricts provider registry to GitHub reviewed reads. Local revocation remains authoritative; remote GitHub token deletion is best effort and must be independently verified.
- `api/agent_platform/mcp_broker.py`: Route exact GitHub endpoint discovery and tool invocation through the restricted binding; existing schema and receipt checks retained. Operly delegated paths unchanged.
- `api/agent_platform/mcp_host.py`: Route GitHub connection probe through the same boundary; other SDK paths unchanged.
- `api/Dockerfile`: Install non-setuid Bubblewrap and CA certificates; API remains unprivileged. No activation by image alone.
- `api/tests/test_mcp_github_boundary.py`: Offline rejection, DNS and exact routing tests, no network/credentials.
- `api/tests/mcp_github_boundary_live.py`: Actual namespace transport credential-free GitHub OAuth metadata smoke.
- `api/tests/Dockerfile.mcp-egress-probe`: Reuse one-shot staging service to execute actual unprivileged transport after independent feasibility checks.
- `.github/workflows/mcp-connections.yml`: Include boundary regression tests and watch changed image/test paths.

All changes disabled by default. No activation until exact production image, real user OAuth/refresh/revocation, scope and chat acceptance. CI and live smoke pending for this revision.

## 2026-12-10 — MCP egress qualification prerequisites

- `api/agent_platform/MCP_EGRESS_QUALIFICATION.md`: Document independent network boundary, all external MCP/OAuth transports, and acceptance sequence; no production approval.
- `api/agent_platform/mcp_egress_probe.py`: Controlled-canary-only TCP diagnostic; reachable forbidden target fails, negative results remain inconclusive without baseline and enforcing-policy evidence.
- `api/tests/test_mcp_egress_probe.py`: Offline endpoint classification, required operator acknowledgement and probe result/exit-code contracts; no actual network requests.

- `api/tests/mcp_egress_railway_probe.py`: Test host baseline, independent unprivileged network namespace, private/public direct-connect denial, Unix socket relay and allowed GitHub TLS. Qualification only, no credentials or API listener. Pending actual Railway test.
- `api/tests/Dockerfile.mcp-egress-probe`: Minimal packaging of the fixed one-shot probe and relay; no application or production data, no recurring restart. Pending build.
- `api/tests/mcp_egress_authenticated_ci.py`: Execute actual OAuth metadata discovery and broker repository read through the kernel-restricted namespace, using only read-scoped ephemeral CI token; no user OAuth or production authorization.
- `api/tests/mcp_egress_ci_fixture.py`: Disposable credential-free CI canary listeners and exact-host CONNECT relay, numeric DNS address pinning; not a deployable production proxy.
- `api/tests/mcp_egress_linux_canary.sh`: Stage a read-only copy of tracked Python source outside the inaccessible CI runner home, preserving the unprivileged UID and network rules; remove the temporary fixture on exit. Previous network checks passed but authenticated execution failed before Python startup with EACCES; rerun required.
- `api/tests/mcp_egress_linux_canary.sh`: Disposable Linux namespace with unprivileged client, direct IPv4/IPv6 firewall denial and policy counters, public GitHub HTTPS verification and anonymous MCP endpoint check; no production credentials or routes.
- `.github/workflows/mcp-connections.yml`: Include offline probe contracts and a separate actual Linux network qualification job; CI pending for the latest revision.

The production database privilege migration and superuser rotation are recorded in PR #307. No network enforcement has been deployed and production MCP gates remain off.

## 2026-12-09 — GitHub App read-only MCP pilot

- `api/agent_platform/mcp_connections.py`: Add opt-in pinned GitHub App provider, using existing user OAuth, owner-bound credentials and exact read allowlist; empty OAuth scopes are intentional for GitHub App tokens. No write or scheduled grants. Flag remains off by default.
- `api/tests/test_mcp_connections.py`: Verify disabled registry, missing secret failure, empty-scope encrypted credential handling, owner separation and write denial. CI and real user OAuth exchange pending.

No production activation, schema changes or new services. GitHub App write permissions require separately reviewed permission-aware authorization, not synthetic OAuth scopes.


## 2026-12-10 — Delayed workflow trace links and independent runner span export

- `api/observability.py`: Add optional W3C scheduling context link to operation spans without replacing the current authenticated worker parent. Ignore malformed contexts; no exception contents.
- `api/agent_platform/native_workflows.py`: Persist trusted traceparent after durable workflow admission and before dispatch; read it best-effort after worker authentication and link every subsequent wake. No changes to plan hashing, workflow identity, scheduling, retries or authority. Older goals and database failures may lack links; cron/event triggered goals link their admission context when available, not necessarily the original cron/event registration.
- `api/agent_platform/first_party_chat.py`, `api/agent_platform/migrations/20261126_native_workflows.sql`: Prepare optional nullable scheduling trace context.
- `apps/sandbox_runner/trace_export.mjs`: Add optional OTLP/HTTP JSON child-span export with a 256-span queue, maximum 32-span batch, HTTPS-only configured endpoint, no redirects, five-second deadline and explicit partial-success counters. Fixed operation/outcome attributes only; no arguments, paths, scope or secrets in spans. Best-effort in-memory queue; no claim of lossless export.
- `apps/sandbox_runner/server.mjs`: Enqueue only authenticated nonce-bound trace metadata, using the existing runner span ID and monotonic duration; expose exporter configuration readiness separately from service readiness. A runner operation span covers the request/backend boundary, not every internal syscall.
- `apps/sandbox_runner/scope.test.mjs`: Test ancestry, sample flags, redaction, queue bounds, rejected spans and insecure endpoint refusal offline.
- `api/tests/test_admin_evidence.py`: Verify with in-memory OpenTelemetry exporter that delayed wake keeps worker parent and links original schedule, and ignores malformed links.
- `docs/codebase/FILE_INDEX.md`: Index runner exporter.

Fresh CI and production readback required. Runner must receive existing Langfuse environment configuration before export; this commit does not provision credentials or establish backend acceptance. Real delayed wake ancestry and cross-service export remain unverified until deployment; spans are best effort. No production deployment.

## 2026-12-10 — Independent durable execution journal

- `api/agent_platform/execution_journal.py`: Add optional bounded append-only application PostgreSQL journal. Persist a scope-start attempt before admitted execution, periodically flush reviewed callback start/finish observations and writer checkpoints, append a terminal scope observation on orderly exit. Fixed ordinals and idempotent conflict handling permit retry of telemetry writes without replay of execution. Per-attempt caps: 256 observed callbacks and 512 checkpoints. Writes fail open with a 1.5-second deadline. No prompt, tool arguments, raw callback identifiers, provider payload or credentials.
- `api/agent_platform/run_telemetry.py`: Expose a lock-protected minimal callback projection to the journal writer; no new callback authority or raw inputs.
- `api/agent_platform/first_party_chat.py`: Prepare optional journal schema and bind a per-admitted-request writer to existing callback collection, close after response persistence or interruption. Existing authoritative request state remains unchanged.
- `api/agent_platform/native_workflows.py`: Begin a separate phase attempt journal after the durable inflight claim, before capability setup/agent dispatch; record committed phase or stopped/unconfirmed scope. Do not start a new journal for checkpoint recovery or retry the phase. Existing workflow authority and fences remain unchanged.
- `api/agent_platform/migrations/20261125_first_party_request_ledger.sql`: Add optional journal table and request/time indexes to the existing application migration.
- `api/admin_evidence.py`: Add unique owner-bound request journal timeline, stale attempts with no end marker, 30-day writer checkpoint gaps and reported callback omissions. A stale writer is not proof of a dead worker; a callback start is not proof of actual external dispatch. Do not sum overlapping receipt and journal observations.
- `api/tests/test_admin_evidence.py`: Simulate lost write acknowledgment and retry of fixed ordinals, verify redaction, and use disposable PostgreSQL to model abrupt in-memory loss without terminal write. No actual production process termination or external tool execution.
- `docs/codebase/FILE_INDEX.md`: Index the new journal module.

Fresh CI and production qualification required. New optional table stores bounded observations per attempt, not a lossless dispatch ledger. A database outage or hard crash can lose the most recent batch or the entire attempt; pre-dispatch persistence of every external tool is not implemented. No fleet-wide retention job or automatic replay. Explicit retention and storage policy must be qualified before sustained production use.

## 2026-12-10 — Cross-boundary trace correlation, client experience and telemetry readback

- `api/observability.py`: Add exception-content-free operation spans and W3C traceparent propagation. Count sampled ended spans, attempted exports and accepted/failed export results per process. Queue backlog and drops cannot be distinguished solely by subtracting counters; restarts reset process counters.
- `api/agent_platform/inference_telemetry.py`: Include current traceparent in existing trusted gateway origin headers. No baggage or new authorization.
- `api/agent_platform/native_workflows.py`: Trace the authenticated worker wake HTTP boundary and the corresponding API phase execution. No scheduling or phase replay changes.
- `api/agent_platform/worker.py`: Initialize optional existing Langfuse exporter with worker-specific service identity and shut it down when worker exits.
- `api/agent_platform/computer.py`: Attach traceparent and separately nonce-bound HMAC to the existing signed runner request, instrumenting the caller's transport span without changing canonical body signing.
- `apps/sandbox_runner/server.mjs`: Verify optional trace metadata after request authentication and record bounded structured remote trace linkage, response-finish/connection-close outcome and duration. This is runner log evidence, not an independently exported OTLP runner child span.
- `api/agent_platform/run_telemetry.py`: Retain stable owner-scoped pseudonymous MCP connection keys for selected accounts only, optional semantic score counts/mean and memory-tool message exposure at model callback input. No raw aliases, memory content or causal attribution.
- `api/agent_platform/mcp_managed_catalog.py`: Derive private stable per-connection references from trusted selected random aliases and owner scope, then bind describe/invoke outcomes to that reference.
- `api/agent_platform/memory.py`: Instrument optional Mem0 retrieval count, duration and finite backend-provided score summary when a collector is supplied. Native production exact-match retrieval remains unchanged; semantic search is not enabled by this work. Context presence does not prove the model used or benefited from memory.
- `api/agent_platform/first_party_chat.py`: Add root execution span, optional voice playback schema preparation, authenticated CSRF-protected fixed-category daily client count endpoint with a per-owner/day/surface/event cap of 1,000. No raw URLs, stack traces, error text, device fingerprints, or new execution authority.
- `api/agent_platform/migrations/20261125_first_party_request_ledger.sql`: Add one bounded daily aggregate table to the existing application database.
- `api/agent_platform/openrouter_voice.py`: Add owner/session/event/segment-bound idempotent playback receipt for a previously attempted speech segment. No paid speech replay or audio storage.
- `api/agent_platform/migrations/20261126_openrouter_voice.sql`: Add optional nullable playback-ended metadata.
- `web/frontend/src/openrouter-voice.js`: Send best-effort playback completion only when the audio node ends and its speech version has not been interrupted.
- `web/frontend/src/workspace-controller.js`: Send rate-limited fixed-category navigation, request uncertainty, response application and browser error observations while authenticated. No arbitrary payloads.
- `android/app/src/main/java/xyz/dragonzpyder/android/ApiRoutePolicy.java`: Allow fixed native client telemetry and UUID delivery receipt paths; preserve realm isolation.
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`: Add best-effort client observations, current account-binding guard and short telemetry-specific HTTP timeouts.
- `android/app/src/main/java/xyz/dragonzpyder/android/MainActivity.java`: Send native navigation, request uncertainty and applied-response receipts, without submitting another agent call.
- `api/admin_evidence.py`: Aggregate 30-day retained MCP describe/invoke observations by pseudonymous connection and operation (including uncertain requests and terminal phase receipts). Add bounded daily client counts, voice playback receipt coverage, semantic score/context exposure and local exporter counters; independently sample up to five ledger trace IDs and read back Langfuse observations using a fixed host allowlist. Found means at least one matching observation, not complete span delivery; not found after the 15-minute grace period is a diagnostic signal, not proof of exporter loss. No secret or trace payload returned in aggregate projections.
- `api/tests/test_admin_evidence.py`: Exercise memory context exposure, optional semantic score summary and independent collector readback result classification with synthetic responses.
- `api/tests/test_mcp_connections.py`: Assert stable distinct selected-connection pseudonyms and absence of account aliases in telemetry.
- `api/tests/test_openrouter_voice.py`: Assert idempotent first playback-ended timestamp in the disposable PostgreSQL voice replay test.

No deployment or external credentials provisioned. The existing worker registration and runner protocol remain authoritative. Full runner OTLP export, cross-wake ancestry across delayed dispatch, semantic production activation and causal memory attribution, non-Android native client coverage and fleet-wide per-span export reconciliation remain outside this increment. Client counts are self-reported, not a visitor census; no retention cleanup is enabled for the new aggregate table. Fresh CI and live acceptance required.

## 2026-12-10 — Subsystem boundary telemetry, voice correlation and browser experience

- `api/agent_platform/run_telemetry.py`: Bounded fixed-code subsystem observations (128 maximum, omission count), durations and result counts; ancestry completeness also checks missing parent chains. No raw arguments, content, connector aliases, exception text or arbitrary labels.
- `api/agent_platform/adaptive_routing.py`: Observe existing adaptive escalation and provider fallback attempts, returned or unconfirmed fallback results; no change to retry or execution authority.
- `api/agent_platform/harness.py`: Observe existing bounded same-model provider retry and pass the same collector; no extra invocation.
- `api/agent_platform/memory.py`: Observe native authorized exact-match memory retrieval elapsed time, result count, denial, failure or cancellation. This is not semantic relevance or proof of context use.
- `api/agent_platform/mcp_managed_catalog.py`: Observe managed catalog construction, describe and invoke elapsed time including quota/concurrency/authority checks, denial and failures. Catalog counts denote bound tools, not successful remote invocation; connector aliases are not serialized.
- `api/agent_platform/computer_run.py`: Measure warm claims, admission including capacity wait, allocation, authorized operations and cleanup. Retention and unconfirmed cleanup remain distinct from confirmed destruction. Never capture commands, file contents or sandbox identifiers in these observations.
- `api/agent_platform/first_party_chat.py`: Initialize request collector before capability setup; bind memory, managed MCP, computer and adaptive recovery observations. Extend completed-request authenticated delivery acknowledgment with optional strict bounded browser-reported elapsed timing and visibility, keeping the original no-metrics request and first receipt semantics.
- `api/agent_platform/native_workflows.py`: Bind the existing phase collector to routed model recovery, managed connector calls and admitted computer operations.
- `api/agent_platform/runtime.py`: Construct the per-run collector before routing; pass it through model selection and harness construction. Internal reports and existing logs retain bounded observations.
- `api/provider_gateway.py`: Accept a server-only voice-origin tuple for authorized voice calls, derive the existing owner-scoped correlation and attach it to metered provider records and spans; never trust client headers for this correlation.
- `api/agent_platform/openrouter_voice.py`: Bind transcription and speech generation to the canonical authenticated voice-event request ID. No replay or additional paid invocation.
- `api/agent_platform/migrations/20261125_first_party_request_ledger.sql`: Add nullable client_delivery_metrics metadata column; optional startup DDL, never part of request authority or billing.
- `web/frontend/src/workspace-controller.js`: Observe first nonempty streamed delta and completed response application using a monotonic browser clock, plus visibility at application. Send only bounded metadata with existing receipt. Not provider TTFT, audio playback, or proof a human saw the content.
- `api/admin_evidence.py`: Independently sample up to 100 recent completed requests, derive private owner-scoped origin keys in memory and compare against usage-ledger presence and chat-meter presence, with aggregate-only results and separate app/operation correlation coverage. A callback without a meter is an attention signal, not a financial discrepancy; rejected dispatches and non-gateway paths may explain it.
- `api/admin_evidence.py`: Project allowlisted boundary events in normal and failure receipts, browser timing coverage and percentiles, completed-request receipt field coverage and voice-origin coverage. Missing observations remain unknown; bounded results and local collector flags are not proof of complete distributed tracing.
- `api/tests/test_progress_guard.py`: Update offline runtime doubles for the new optional collector argument, fixing the prior two API CI regressions without relaxing checkpoint recovery assertions.
- `api/tests/test_native_harness_extensions.py`: Verify observed fallback decisions and admission/allocation/operation/cleanup sequence in existing no-network tests.
- `api/tests/test_mcp_connections.py`: Verify managed MCP boundary outcomes, denial and absence of account aliases and query data.
- `api/tests/test_memory_database_reuse.py`: Verify denial before memory retrieval and its safe diagnostic event.
- `api/tests/test_openrouter_voice.py`: Verify the canonical owner/request binding for both speech and transcription calls.
- `api/tests/test_first_party_request_ledger.py`: Verify owner-scoped receipt compatibility, strict elapsed ordering and bounded metadata storage.
- `api/tests/test_admin_evidence.py`: Exercise boundary projection/redaction/omission caps, receipt integrity, voice-origin coverage and browser timing with disposable PostgreSQL fixtures.

Prior tracing revision failed the documentation path-record gate and two offline runtime doubles; both addressed here. Fresh CI required. No production deployment. Remaining gaps include remote runner and worker span propagation, per-connection longitudinal aggregates, semantic memory ranking/context-use evidence, non-OpenRouter voice and playback, mobile and frontend navigation/error instrumentation, and independent event/export reconciliation. Field presence alone is not proof of complete instrumentation.

## 2026-12-10 — Correlated callback ancestry and capability-selection evidence

- `api/agent_platform/run_telemetry.py`: Retain bounded in-memory callback parent links (maximum 2,048) and project local observation sequence, nearest observed parent/delegation sequence and ancestry availability. Add model callback schema/proposed-call counts when supplied, fixed initial routing tier/reason and up to 128 selector decisions with omission count. Never serialize raw callback IDs, messages, aliases, prompts, tool schemas, arguments, outputs or arbitrary provider metadata. Memory search and fixed discovery tool families receive explicit safe labels.
- `api/agent_platform/harness.py`: Observe catalog, accepted/rejected selection, capacity overflow/reset and schema exposure through the existing optional selector. No change to tool authorization, selection or invocation semantics. Counts describe selector inputs/outputs before subsequent guards, not wire-level provider acceptance.
- `api/agent_platform/first_party_chat.py`, `api/agent_platform/native_workflows.py`, `api/agent_platform/runtime.py`: Pass the existing per-execution collector into the harness and record initial routing policy evidence for actual agent executions. Internal runtime continues its existing evidence logging; workflow recovery does not create a new model execution.
- `api/admin_evidence.py`: Project whitelisted routing decisions, ancestry indices, exposure/proposal counts and bounded selection events in existing completed and failure receipt sources. Unknown or absent fields stay null. Relationships are scoped to one callback collector, not end-to-end distributed span IDs; overlapping callback/stream records are not additive.
- `api/tests/test_harness_v2.py`: Assert selection and exposure observation without altering gateway ceilings or revealing candidate aliases.
- `api/tests/test_admin_evidence.py`: Assert callback ancestry, absent-parent handling, redacted schema/proposal counts, selection retention bounds and PostgreSQL receipt projections.

No production deployment or storage migration. Full cross-service span propagation, routing fallback events, memory retrieval result metrics, per-connector outcomes and independent telemetry delivery verification remain incomplete. Fresh CI required.

## 2026-12-10 — Live activity, browser receipts, invoice comparison and automated operations probes

- `api/admin_evidence.py`: Add bounded 24-hour latest-state activity across request, workflow, inference and browser receipts with per-source errors and truncation. Expand incident candidates with workflow attention, evaluate fixed operational warning thresholds with unknown and insufficient-sample states, expose admission-to-ack measurements, and compare exact-period inference ledger costs against up to six explicitly scope-confirmed operator-supplied finalized USD invoice totals. No billing API access or invoice verification is implied. No new telemetry database.
- `api/agent_platform/first_party_chat.py`: Add owner- and CSRF-bound POST delivery receipt for a completed request, idempotently preserving its first acknowledgment time and authoritative update timestamp. Prepare the nullable metadata column best-effort. This does not change replay or execution authority.
- `api/agent_platform/migrations/20261125_first_party_request_ledger.sql`: Add nullable client_received_at metadata.
- `web/frontend/src/workspace-controller.js`: Send best-effort delivery acknowledgment after applying a matching persisted native response, without blocking the UI or retrying execution.
- `api/main.py`, `web/main.py`, `api/api_reference.py`: Extend the fixed authenticated evidence view allowlists/reference for live activity, delivery, alerts and invoices.
- `web/frontend/src/admin.jsx`: Add the new evidence views and non-overlapping 15-second polling for live and alert views; show partial sources.
- `.github/workflows/operations-health-probes.yml`: Schedule fixed HTTPS readiness and access-boundary probes twice hourly, optional private evidence and dedicated operator test-account authentication checks, and one explicitly enabled manual paid chat/readback/receipt test. Deduplicate GitHub issues on probe failure; do not automatically close an issue. Requires default-branch deployment and repository issue permissions; optional secret values DZ_OPS_ADMIN_READ_TOKEN, DZ_OPS_TEST_EMAIL, DZ_OPS_TEST_PASSWORD and variable DZ_OPS_PAID_CANARY. No secrets are logged or supplied in source. Missing optional checks are not reported as passes.
- `api/tests/test_admin_evidence.py`: Test alert states, invoice input validation, and real isolated PostgreSQL activity, delivery and incident queries.
- `api/tests/test_first_party_request_ledger.py`: Verify receipt owner scope, completion fence, CSRF flag and idempotent update contract.
- `docs/codebase/FILE_INDEX.md`: Index the scheduled probe workflow.

Invoice configuration is `DRAGONZPYDER_ADMIN_INVOICE_TOTALS_JSON`: a list of up to six objects containing provider, period_start, period_end (exclusive UTC date), amount_usd (decimal string), scope_confirmed (true). Only finalized non-overlapping periods; ledger account scope must be established independently. No supplied totals means unavailable. No actual infrastructure or provider invoice is fetched. Browser acknowledgments exclude uninstrumented clients and do not prove human reading. Polling is not a lossless event stream. Automated probes and issue delivery are not yet deployed or production-tested.

## 2026-12-10 — Evidence module repair and historical capability verification

- `api/admin_evidence.py`: Repair a corrupted namespace-family SQL expression and remove a duplicated module tail; retain the existing workflow, resource, cost and Hatchet projections. Add historical two-wake native canary receipt-contract checks, persistent graph state/receipt summaries and scheduled MCP goal/receipt summaries using bounded read-only queries. No goal payloads, raw tool names, account identifiers or result data are returned. These historical records do not constitute live canary tests or general capability success rates.
- `api/main.py`: Add capability evidence to the fixed administrator-only view allowlist.
- `api/api_reference.py`: Document the capability evidence view parameter.
- `web/main.py`: Permit the same fixed read-only view behind native administrator authorization.
- `web/frontend/src/admin.jsx`: Add the capability evidence selector and clickable valid request UUIDs in evidence tables, linking to the existing owner-correlated request inspector. No new execution or mutation controls.
- `api/tests/test_admin_evidence.py`: Add isolated PostgreSQL coverage for two-wake receipt completeness versus a completed state, graph and scheduled MCP aggregates and private-value exclusion.

The prior malformed revision failed Python compilation. The repaired module has been read back as a single definition; fresh API and PostgreSQL CI must pass before merge. No production deployment or synthetic job dispatch. Live capability verification, end-to-end delivery instrumentation and actual invoice reconciliation remain incomplete.

## 2026-12-09 — Terminal workflow diagnostics, scheduler-native health and resource accounting

- `api/agent_platform/native_workflows.py`: After the existing committed terminal state, best-effort retain one private bounded terminal phase diagnostic using the exact goal, owner, cursor and terminal state; no rewrite of failure explanations or timestamp, no replay, no authority change. Recovered checkpoints do not imply original callback completeness.
- `api/agent_platform/first_party_chat.py`: Prepare the optional nullable workflow diagnostic column in the existing best-effort schema compatibility path.
- `api/agent_platform/migrations/20261126_native_workflows.sql`: Idempotent nullable diagnostic column, separate from the execution fence and authoritative phase receipts.
- `api/admin_hatchet.py`: Read the configured tenant's worker status, last heartbeat/listener, reviewed default/durable slot capacity, queue counts and previous 24-hour task status metrics via SDK v1 generated GET APIs. Bounded worker page, explicit transport timeout, single in-flight read per source and 15-second process cache with source observation times. No dispatch or mutation, no tenant-selected URL, no task payloads, labels or credential exposure. Missing values remain unknown. Verified against Hatchet v0.107.2 source; actual production SDK/server compatibility and read credentials remain to be tested.
- `api/admin_evidence.py`: Add independently queried terminal workflow callback receipts and coverage, artifact declared content bytes and feature usage, computer allocation state and reviewed backend class, media/voice state and turn counts, separate provider-reported 30-day costs and all-retained reservation/job ledgers. Never sum overlapping ledgers or imply invoice reconciliation. Add scheduler-native health view.
- `api/main.py`: Extend fixed administrator GET allowlist for scheduler, resources and costs.
- `web/main.py`: Extend the matching private web proxy allowlist.
- `web/frontend/src/admin.jsx`: Add scheduler, resources and costs views, show individual observation timestamps when supplied.
- `api/api_reference.py`: Include new fixed evidence view names.
- `api/tests/test_admin_evidence.py`: Test terminal workflow diagnostic redaction, owner scope, cursor/state fence, missing/failed diagnostic writes, worker/queue/task projection and concurrent read coalescing; test resource and cost SQL against disposable PostgreSQL.
- `.github/workflows/dragonzpyder-api.yml`: Explicitly compile scheduler evidence module with existing API contracts.

Previous head e3fffa85056d085ec96f69e062f4a3e31e15dd68 passed all four CI workflows. Fresh CI, deployed readback and access verification remain pending. No production deployment, added service, background scheduler, or new execution permission. Worker status is not a capability canary; provider costs are not invoices and stored resource state is not confirmed live inventory.

## 2026-12-09 — Operator-only uncertain-request diagnostic receipts

- `api/agent_platform/first_party_chat.py`: Bind a private per-admitted-request failure context to the existing callback collector. After the original uncertainty marker, best-effort persist a fixed category and execution/persistence stage with the bounded callback snapshot, only for the exact owner/request still uncertain and only once. The optional column is prepared independently of progress replay. Original exceptions, authority, cancellation and duplicate-execution fences are preserved; no raw error text, user content or public response changes. Diagnostic writes have a two-second deadline and do not modify the authoritative ledger timestamp.
- `api/agent_platform/migrations/20261125_first_party_request_ledger.sql`: Add the nullable, idempotent diagnostic metadata column; no change to request state, response check or retry identity.
- `api/admin_evidence.py`: Independently project whitelisted failure categories and callback receipt/event fields under unique request correlation, plus 30-day failure category groups and coverage in incident candidates. Missing optional schema, hard process loss and failed writes remain unobserved, not successes. No raw diagnostic JSON is returned.
- `api/tests/test_first_party_request_ledger.py`: Verify that interrupted requests retain a private bounded receipt, preserve the uncertain no-replay fence and original exception, and do not expose diagnostics in user status. Simulate diagnostic write failure.
- `api/tests/test_admin_evidence.py`: Exercise failure categories, receipt/event projection and coverage on isolated temporary PostgreSQL tables.

The previous operational evidence revision passed API, Web, general and documentation CI. This increment requires fresh CI and production migration/readback validation. Failed workflow phase receipts and process-loss diagnostics remain gaps. No production changes have been made.

## 2026-12-09 — Callback receipts, workflow operations and product evidence

- `api/agent_platform/run_telemetry.py`: Retain up to 256 privacy-minimal per-call observations in the existing callback receipt; record relative start, elapsed duration, outcome and reviewed tool family. Count observations omitted by the active and retained caps. No raw arguments, tool names derived from accounts, output, exception text or extra persistence.
- `api/agent_platform/workflow_chains.py`: Optionally forward the same existing callback collector to deterministic chain tool invocation; preserve validation, dispatch, timeouts and authority.
- `api/agent_platform/native_workflows.py`: Attach existing phase collector to deterministic tool chains; completed phase receipts remain the authoritative storage location for callback metadata, not evidence of every failed or interrupted call.
- `api/admin_evidence.py`: Reconstruct a single bounded projection module, owner-bind inference correlation, expose whitelisted callback receipt scalars and separate overlapping streaming observations. Add workflow/cron/outbox operations, calendar-day request-owner engagement and first-observed exact-day return cohorts, and incident candidates. Use bounded read-only timeouts; no raw reports or payloads. Older receipts may lack fields. Stale timestamps are not worker heartbeats; outbox sent markers are not proof of downstream delivery. Cohorts may include operator tests and imported accounts.
- `api/main.py`: Allow the new evidence views only under the existing independent administrator bearer.
- `api/api_reference.py`: Document allowed evidence view values.
- `web/main.py`: Allow the same fixed views in the authorized metadata proxy.
- `web/frontend/src/admin.jsx`: Expose the new workflow, product and incident candidate tables and provenance notes in the operations evidence console.
- `api/tests/test_admin_evidence.py`: Test callback bounds, redaction, workflow and owner-correlated receipt projections, cron/outbox state and exact-day retention using isolated temporary PostgreSQL tables, with no external provider invocation.

Previous reconstructed revision passed API, Web and general CI; new revision requires fresh CI and live acceptance. No deployment, external authorization change, additional telemetry database or new storage migration. Complete lifecycle tracing, failed-run receipt coverage, worker health and actual invoice reconciliation remain pending.

## 2026-12-09 — Read-only operational evidence and observed tool analytics

- `api/admin_evidence.py`: Add fixed bounded catalog queries, recent request metadata, owner/conversation-constrained workflow correlation, inference observations and completeness counts, grouped inference failures and sanitized root-stream tool event projections. Latest 1,000 requests within 30 days for tool aggregate; persisted snapshots capped at 512 events by the existing recorder. Missing sources are unavailable; returned tools are not verified successful external effects. No new telemetry storage or customer content disclosure.
- `api/main.py`: Add independent admin-bearer GET endpoint with fixed view allowlist and validated request UUID; no-store responses.
- `api/api_reference.py`: Document the evidence endpoint and permitted parameters.
- `web/main.py`: Add native administrator-only read proxy with actor-hash audit log and fixed upstream path; never forward browser credentials.
- `web/frontend/src/admin.jsx`: Add operational evidence section for database catalog, recent requests, request-specific tool/workflow/inference records and inference/tool aggregate views, with bounded-source coverage notes.
- `api/tests/test_admin_evidence.py`: Add focused read-only, parameter, redaction, bounds and availability tests. These are not a live database acceptance test.
- `.github/workflows/dragonzpyder-api.yml`: Explicitly compile the new module and run its tests in the API contract job.

CI and live acceptance pending for this increment. No deployment, migration or changes to tool execution authority. Tool snapshots omit unobserved calls, older evicted events and may exclude non-streaming/subagent/workflow paths. No claim of complete trace coverage.

## 2026-12-06 — Live administrator-scoped API reference

- `api/api_reference.py`: Generate a read-only reference from the registered FastAPI operations, including hidden routes, with an explicit gateway inventory, scoped authentication notes and a self-contained browser viewer.
- `api/main.py`: Register the reference endpoints before the catch-all inference dispatch without altering existing gateway authentication.
- `api/tests/test_fastapi_gateway.py`: Check reference access, route coverage, representative auth contracts and absence of credential values.

## 2026-12-06 — Authorized tool exposure and originating-chat workflow failure delivery

- `api/agent_platform/first_party_chat.py`: Add best-effort additive failure-report column migration; preserve existing workflow authority and chat ledger.
- `api/agent_platform/gateway_protocol.py`: Expand bounded function schema limit from 40 to 128; retain strict schema validation.
- `api/agent_platform/harness.py`: Expose all bound authorized tools when within the ceiling; retain semantic selection above it and advertise scoped agent-phase candidates.
- `api/agent_platform/native_workflows.py`: Commit terminal phase failures before a best-effort metered, tool-free explanation; preserve step/tool identifiers and uncertain-effect fencing.
- `api/agent_platform/tool_outcomes.py`: Recognize native structured error envelopes and computer execution failures.
- `api/agent_platform/workflow_chains.py`: Validate arguments before dispatch; preserve precise step identity and distinguish uncertain execution from known errors; advertise agent-phase candidates separately.
- `api/agent_platform/workflow_conversation.py`: Project stable owner/conversation-scoped failure messages independently of successful phase receipts, with deterministic fallback if inference is unavailable.
- `api/tests/test_agent_gateway_protocol.py`: Exercise the expanded bounded schema count and rejection above the limit.
- `api/tests/test_first_party_request_ledger.py`: Verify owner-scoped failure projection, stable IDs, and persisted fallback.
- `api/tests/test_harness_v2.py`: Verify default authorized exposure, semantic selection and gateway capacity.
- `api/tests/test_workflow_reference_contract.py`: Verify invalid arguments identify their step and tool; test native semantic failures.
- `api/tests/test_first_party_chat.py`: Update history fixture for the additional owner-scoped failure projection query.

CI and production acceptance pending. No new service or external execution authority. Provider capacity, failure explanation budget, migration, and same-conversation delivery require live verification.

## 2026-12-05 — Move test-only helpers out of the runtime package

- `api/agent_platform/computer_acceptance.py`: Remove from runtime namespace; repository references are test-only, implementation preserved at api/tests/acceptance_computer.py. No runtime registration or authority change; CI pending.
- `api/tests/acceptance_computer.py`: Independent isolated-computer verification fixture; preserves actual export, publication readback and cleanup checks. Moved implementation without changing verification logic; CI pending.
- `api/agent_platform/synthetic_business_tools.py`: Remove from runtime namespace; repository references are test-only, implementation preserved at api/tests/acceptance_synthetic_business.py. No runtime registration or authority change; CI pending.
- `api/tests/acceptance_synthetic_business.py`: Synthetic business tools for offline graph acceptance; never bound in production. Moved implementation without changing verification logic; CI pending.
- `api/agent_platform/subjective_monitoring.py`: Remove from runtime namespace; repository references are test-only, implementation preserved at api/tests/acceptance_subjective_monitoring.py. No runtime registration or authority change; CI pending.
- `api/tests/acceptance_subjective_monitoring.py`: Evidence-bound subjective recommendation contract exercised by offline tests; not a product execution path. Moved implementation without changing verification logic; CI pending.
- `api/tests/test_harness_tool_acceptance.py`: Update imports to relocated computer and simulated business acceptance helpers; preserve all existing tests and assertions. CI pending.
- `api/tests/test_subjective_monitoring.py`: Update import to relocated evidence-bound monitoring contract; preserve all validation and rejection tests. CI pending.

Legacy workflow, voice, MCP and computer runtime modules intentionally retained; production variable names are visible but values and persisted execution state are not verified.


## 2026-12-05 — Finite workflow MCP approval wait

- `api/agent_platform/mcp_actions.py`: Gated internal exact owner/conversation-bound receipt lookup, distinguish waiting, ready and blocked; poll at most until the original action expiry. Never invoke, approve, expose provider data or grant new scope.
- `api/agent_platform/native_workflows.py`: Optional immutable phase dependency `wait_for_mcp_action_id`; preserve historical plan hashes when unset. Existing Hatchet timed-wait dispatch and maintenance lease handle waits before inference or compute starts. Ready provides fixed receipt evidence, not independent effect verification; cancelled, expired, rejected, uncertain or missing receipts fail closed. Tool chains and trigger-generated occurrences excluded.
- `api/agent_platform/hatchet_cron.py`: Reject finite MCP action wait dependencies in recurring cron plans before registration.
- `api/agent_platform/hatchet_library_events.py`: Reject finite MCP action wait dependencies in event-triggered workflow drafts.
- `api/agent_platform/first_party_chat.py`: Reject MCP action waits in recurring cron proposals before user confirmation.
- `api/tests/test_mcp_actions.py`: Real approval ledger pending/complete/uncertain and cross-owner/thread wait checks.
- `api/tests/test_native_workflows_postgres.py`: Persist wait state, lease recovery, phase cursor preservation and no inference on unconfirmed receipt.

Feature gate `DRAGONZPYDER_MCP_WORKFLOW_WAIT_ENABLED=1` plus existing approval and workflow gates required. Original workflow authority, cancellation and budget still apply. No new sandbox, worker, schema migration, automatic mutation, provider onboarding or autonomous chat inference. CI pending.

## 2026-12-05 — MCP receipt context for subsequent chat turns

- `api/agent_platform/mcp_actions.py`: Project at most twelve ledger status messages with stable action IDs and fixed server-authored text; no provider content, arguments, answers or grants.
- `api/agent_platform/first_party_chat.py`: Restore action status alongside workflow context in the existing authenticated chat turn and omit projected messages from raw history to avoid duplicate UI rows. Delegated voice authority path unchanged.
- `api/tests/test_mcp_actions.py`: Verify stable IDs, bounded context and denial of implicit authorization or sensitive content.

User-initiated continuation only. No autonomous inference, external replay, durable workflow resumption, new service or migration. CI pending.

## 2026-12-05 — Same-conversation MCP action status delivery

- `api/agent_platform/mcp_actions.py`: Bounded authenticated owner receipt projection, encrypted conversation binding, no arguments or opaque state.
- `api/agent_platform/first_party_chat.py`: Return separate MCP action updates alongside existing workflow polling and history restoration; optional failures do not break history.
- `web/frontend/src/PersonalTemplate.jsx`: Render one status row per action in the exact originating conversation, replace stale state and never claim external effect verification.
- `web/frontend/src/workspace-controller.js`: Reuse the existing guarded workflow polling lifecycle and conversation history; no separate timer or service.
- `api/tests/test_mcp_actions.py`: Verify owner and conversation scope and exact projection fields.
- `web/frontend/tests/native-routing.spec.js`: Exercise history and polling deduplication, cross-conversation filtering and terminal status replacement.

No automatic inference restart, new sandbox, workflow dispatch, provider OAuth or new migration. CI pending.

## 2026-12-05 — Conversation-bound MCP action receipts

- `api/agent_platform/mcp_actions.py`: Bind new action drafts to the authenticated originating conversation in the existing encrypted digest-protected payload. Read exact receipt state by owner, conversation, action and selected reviewed account/tool pair; no provider call or replay.
- `api/agent_platform/mcp_managed_catalog.py`: Expose read-only `get_mcp_action_status` only to interactive conversation-bound catalogs. Existing unbound drafts and scheduled callers cannot use the tool. No opaque state, approval digest, answer, arguments or provider content returned.
- `api/agent_platform/first_party_chat.py`: Bind the originating conversation to the authorized interactive MCP tool catalog.
- `api/tests/test_mcp_actions.py`: Verify cross-owner/conversation rejection, selected-tool scope, status transitions and absence of duplicate dispatch.

This increment enabled user-initiated follow-up in the originating chat; the subsequent increments above add polled status delivery and finite workflow waits, while autonomous chat inference remains pending. No additional migration or production gate change. CI pending.

## 2026-12-05 — Explicit MCP form continuations

- `api/agent_platform/mcp_interactive.py`: Single-leg official SDK 2026-07-28 multi-round-trip invocation, restricted form parser and exact answer validation, opaque continuation state, bounded rounds, no automatic retries.
- `api/agent_platform/mcp_connections.py`: Separate `interactive_action_tools` manifest subset of approved mutation tools.
- `api/agent_platform/mcp_host.py`: Opt-in form capability for interactive calls only, reject any direct callback, keep SDK auto-continuation disabled.
- `api/agent_platform/mcp_actions.py`: Atomic claim per approval digest; encrypted question and opaque state are saved to existing ledger with a new digest and unchanged expiry. Same exact action/account/policy/schema per leg. Final receipt or uncertain state; no blind replays.
- `api/agent_platform/mcp_connection_http.py`: Owner/CSRF checked explicit answer submission on existing approval endpoint.
- `web/frontend/src/NativeMcpCenter.jsx`: Render supported provider choice form, require user submission/confirmation, local stop.
- `api/tests/test_mcp_interactive.py`: Restricted form and policy contract tests.
- `api/tests/test_mcp_actions.py`: Isolated PostgreSQL digest rotation, expiry, private continuation state and concurrent approval tests.
- `api/tests/test_mcp_host_sdk2.py`: Real pinned SDK resolver fixture for initial form request and a second independent client completing exactly once.
- `.github/workflows/mcp-connections.yml`: Register contract tests and SDK conformance dependencies.
- `api/agent_platform/MCP_HOST_ARCHITECTURE.md`: Document interactive scope and remaining capabilities.

Requires the existing action ledger migration and approved action gate, SDK 2.3.0, actual egress qualification, `DRAGONZPYDER_MCP_INTERACTIVE_ACTIONS_ENABLED=1`, and per-provider exact reviewed `interactive_action_tools`. Maximum three form questions, each requiring explicit user approval within the original 15-minute lifetime; one request per round, nonempty bounded server continuation token. Supports enum strings, booleans and bounded integers only. No arbitrary free text, URLs, secrets/credential prompts, sampling, roots, tasks, or legacy callback path. The provider question is untrusted text, not a model instruction. Stopping locally does not undo any already executed provider steps; no remote cancellation claim. Completed means observed provider response, not verified business effect. Workflow/chat automatic continuation and Android UI remain pending. No migration, production gate or credentials changed. CI pending.

## 2026-12-05 — Explicit durable MCP connector grants

- `api/agent_platform/mcp_durable_grants.py`: Review immutable native finite workflow plan and live reviewed scheduled-read accounts, bind exact selected read capability IDs and provider/account scope identity, approve once under the existing native workflow advisory lock, enforce active owner and expiry independently of browser session, revoke and stop. Refuse in-flight grants, changed scope/provider policy, expiry and fallback to the original session for a granted workflow.
- `api/agent_platform/native_workflows.py`: Owner-scoped review/approval/revocation endpoints, grant status, wake/resume authorization and narrow connector catalog. Existing session-bound workflows unchanged. Hatchet still carries only goal ID.
- `api/agent_platform/mcp_managed_catalog.py`: Enforce grant owner/account/tool scope and live provider/account policy before and after token refresh. No write authority granted.
- `api/agent_platform/migrations/20261205_mcp_durable_grants.sql`: Add nullable grant metadata to existing personal workflow ledger; separate manual application to conversation DB.
- `web/frontend/src/NativeGoals.jsx`: Review frozen plan, explicitly select read capabilities and expiry, approve or revoke within workflow details.
- `api/tests/test_mcp_durable_grants.py`: Offline scope, expiry, owner, no fallback tests and isolated PostgreSQL advisory lock, concurrent approval and revocation checks.
- `.github/workflows/dragonzpyder-api.yml`: Register offline and PostgreSQL grant tests.
- `api/agent_platform/migrations/README.md`: Document distinct credential and conversation DB migration targets.
- `api/agent_platform/MCP_HOST_ARCHITECTURE.md`: Document finite grant scope and remaining recurring/interaction support.

Gated by `DRAGONZPYDER_MCP_DURABLE_GRANTS_ENABLED=1` and existing reviewed connection gates. Only unstarted finite workflows with selected connector accounts and no initial attachments, workspace handoff or computer use qualify. Explicitly selected exact tool IDs accept valid read arguments; no independent per-record argument restriction beyond the provider's permissions. Grants are immutable and limited to 1–720 hours; no automatic renewal. User revocation stops future execution; in-flight operations already dispatched cannot be undone. No recurring/event parent grants, unattended mutations, schema migration, activation, or live provider test performed. CI pending.

## 2026-12-05 — Exact user-approved MCP actions

- `api/agent_platform/mcp_actions.py`: Inert encrypted action drafts, exact payload/policy/schema/description digests, short expiry, owner limits, atomic one-shot claim, live authorization and broker dispatch. A timeout or interrupted invocation is uncertain, never automatically replayed.
- `api/agent_platform/mcp_connections.py`: Separate modern provider action allowlist, required OAuth scopes rechecked before and after token refresh; existing read/scheduled grants cannot access write actions. Operly-specific authority unchanged.
- `api/agent_platform/mcp_managed_catalog.py`: Interactive selected-account-only action discovery/description/draft tools using existing quotas; no model approval or dispatch tool, no unattended mutations.
- `api/agent_platform/mcp_connection_http.py`: Authenticated owner-scoped review, CSRF-checked explicit approve/cancel, private no-store responses.
- `api/agent_platform/harness.py`: Explicit action draft guidance, no inferred approval or mutation completion.
- `api/agent_platform/migrations/20261205_mcp_action_approvals.sql`: Additive manual migration on dedicated OAuth credential database; no worker credential access.
- `web/frontend/src/NativeMcpCenter.jsx`: Pending actions review with exact arguments, account and required scopes; approve once/reject, disable stale approval on ambiguous response.
- `api/tests/test_mcp_actions.py`: Offline policy/digest/tool-boundary and isolated PostgreSQL concurrent claim, cancel and ambiguity tests.
- `api/tests/test_mcp_connections.py`: Recheck exact live owner, scope, revocation and read/action separation.
- `.github/workflows/mcp-connections.yml`: Run action tests both offline and against isolated PostgreSQL.
- `api/agent_platform/MCP_HOST_ARCHITECTURE.md`: Document action gate and continuation milestones.

This is an interactive one-shot action foundation only. Requires manual schema migration, modern SDK deployment and actual egress enforcement, reviewed provider policy, OAuth consent and the separate `DRAGONZPYDER_MCP_APPROVED_ACTIONS_ENABLED=1` gate. No production activation or provider registrations. No automatic approval, workflow continuation, indefinite grants, or verified business effect. Retention/cleanup and recovery reconciliation remain pending. Android approval UI and real-provider acceptance are not implemented by this increment.

## 2026-12-05 — Origin conversation delivery and interrupted request recovery

- `api/agent_platform/workflow_conversation.py`: Project digest-verified owner/conversation-scoped workflow phase receipts using stable execution IDs; recover direct scheduling evidence without replay.
- `api/agent_platform/first_party_chat.py`: Expose workflow result history and polling endpoint, attach scheduling receipts to request status, and supply bounded background context to later text turns.
- `web/frontend/src/PersonalTemplate.jsx`: Keep the composer available during recovery and deduplicate background workflow result messages by receipt identity.
- `web/frontend/src/workspace-controller.js`: Poll selected conversation receipts and request status; remove conversation-wide recovery gate while preserving foreground concurrency and idempotency.
- `api/tests/test_first_party_request_ledger.py`: Cover scope, integrity, delivery identity and read-only scheduling reconciliation.
- `api/tests/test_first_party_chat.py`: Extend the existing history fixture to cover empty workflow result projection without affecting ordinary message history.
- `web/frontend/tests/native-routing.spec.js`: Verify composer remains enabled and repeated results from distinct executions appear exactly once in the origin chat.

Existing receipt transaction remains authoritative; no Android changes, no automatic replay, and no claim of completed production acceptance.

## 2026-12-05 — Immediate wake for already-fired native triggers

- `api/agent_platform/native_workflows.py`: Add an internal trigger-fired dispatch path that commits active state and recovery due time after budget admission, then submits the existing Hatchet task without a second timer; preserve explicit timing, phase waits and stale-active maintenance recovery. Never overwrite a claimed or completed phase on ambiguous submission.
- `api/agent_platform/hatchet_cron.py`: Invoke the trusted immediate path after an occurrence has passed authority, run-cap and deduplication checks.
- `api/agent_platform/hatchet_library_events.py`: Invoke the trusted immediate path after a matching confirmed one-shot subscription has been claimed; preserve exact event-file scope.
- `api/tests/test_hatchet_cron.py`: Assert claimed cron occurrences request the trusted trigger-fired path while existing replay and stop bounds remain tested.
- `api/tests/test_hatchet_library_events.py`: Assert matched event dispatch passes the internal timing flag without altering attachment provenance.
- `api/tests/test_native_workflows_postgres.py`: Test committed active state from an independent connection before enqueue, a fast phase claim, lost acknowledgment recovery, stable request deduplication, budget denial and preserved timed starts.

No user/model-controlled immediate-start flag, new scheduler, permission expansion or budget increase. Existing plans keep their schema and explicit non-default timing. Live latency qualification pending.

## 2026-12-05 — Gateway tool ceiling and reconciled workflow controls

- `api/agent_platform/gateway_protocol.py`: Share the existing 40-tool ceiling with the harness and provide a typed rejection for invalid tool counts before provider inference.
- `api/agent_platform/hatchet_library_events.py`: Accept a trusted workflow-type claim callback for draft preparation and exact confirmation; preserve owner-scoped event grants and one-shot dispatch.
- `api/agent_platform/personal_bridge.py`: Recognize typed internal gateway request-shape rejection separately from provider outages and unclassified SDK errors.
- `api/agent_platform/runtime.py`: Recover current-turn checkpoint evidence for definite pre-inference rejection without replay; preserve uncertainty when prior tool execution may have occurred.
- `api/main.py`: Propagate typed request-shape errors and log tool count, limit and rejection category without logging private arguments or prompts.
- `api/tests/test_agent_gateway_protocol.py`: Exercise the shared ceiling, invalid tool-count envelopes and typed rejection classification.
- `api/tests/test_first_party_request_ledger.py`: Cover native workflow draft validation, confirmation and current request identity, including non-dispatching proposal paths.
- `api/tests/test_harness_v2.py`: Exercise per-run capability selection, bounded schema exposure, selection replacement and rejection evidence with prior tool receipts.
- `api/tests/test_hatchet_library_events.py`: Verify event tools honor the shared workflow claim and classify event drafts as approval-required rather than active.
- `api/agent_platform/harness.py`: Measure core schema capacity before optional selection and preserve directly visible exact confirmation tools for both workflow families.
- `api/agent_platform/first_party_chat.py`: Reconcile finite, cron and event candidates, mutually exclusive workflow claims, persisted receipts and chat-completion event exclusions.
- `api/agent_platform/tool_outcomes.py`: Recognize event drafts and confirmations as native controls without bypassing approval or uncertainty guards.

Reconciled with develop at `b6808503`. No production flags, permissions or ceilings changed. Live recurring execution remains unverified.

## 2026-12-05 — Model-selected capabilities and workflow admission

- `api/agent_platform/harness.py`: compact workflow summary, detailed `describe_workflow_engine`, and `select_capabilities` for first-party text root runs. Per-run middleware reveals model-chosen authorized families or individual schemas, intersecting current tool bindings; no permission widening, no cross-run selection, no changes to worker/voice/specialist grants.
- `api/agent_platform/first_party_chat.py`: construct workflow candidates independently of natural-language regex and legacy allow_durable flag; ordinary automatic chat no longer reserves a workflow parent budget before the model chooses a tool. Existing patterns retained only for compatibility direct-dispatch consent. Persist bounded validated proposals in the existing owner-scoped completed chat request ledger; exact current-user confirmation, conversation/expiry/digest/live authority checks, original request identity and canonical receipt reporting. Scope/identity cannot be model-supplied on confirmation. No new scheduler or database table.
- `api/agent_platform/native_workflows.py`: finite tool can prepare an inert proposal when direct dispatch is not authorized; no snapshot or dispatch before approval. Preserve old explicitly scoped callers; optional future computer scope only from trusted binding and approval. Require exact cancellation command for first-party candidate. Reserve parent budget at registration after validated plan; budget rejection before Hatchet dispatch persists blocked state.
- `api/agent_platform/hatchet_cron.py`: ready bounded cron tool remains a candidate without matching phrase grant; matching explicit consent can register directly, otherwise prepare an inert exact proposal. Preserve caps, UTC expression envelope and restricted scope.
- `api/agent_platform/tool_outcomes.py`: classify cron and confirmation uncertainty/approval as native control outcomes.
- `api/tests/test_harness_v2.py` and `api/tests/test_first_party_request_ledger.py`: regression coverage for catalog, family/exact-name selection, run isolation, missing scheduler, unchanged ledger fingerprint, proposal scope/digest/expiry, exact confirmation syntax, finite and cron proposal paths without budget or dispatch.
- `docs/codebase/IMPLEMENTATION.md`, `CODEBASE.md`, `api/agent_platform/CODE_MAP.md`: current architecture, capability guide and navigation. No new tracked paths.

Review-branch implementation only. CI/live qualification pending; event integration and end-to-end scheduled execution acceptance not claimed. Do not enable production flags or increase caps.

The follow-up adds modern SDK exact, operator-reviewed resource URI and argument-free prompt grants via the same encrypted OAuth account manager. Interactive selected accounts may discover/read these with separate `discover_mcp_context` and `read_mcp_context` tools, using existing per-run quotas and live reauthorization; no wildcard URI, provider-directed network fetch, prompt execution, scheduled context access, or implicit tool authority. Only bounded text results are accepted and remote prompt roles discarded. Legacy/Operly tool paths unchanged. The synthetic SDK test now uses an explicit localhost Host allowlist with rebinding protection retained. CI/live qualification pending.

## 2026-12-05 — Provider-neutral MCP host compatibility foundation

- `api/agent_platform/mcp_host.py`: Add a bounded official MCP SDK 2.3.0 client path, auto protocol negotiation, sanitized capability profile, allowlisted paginated tool discovery, exact schema recheck and structured text result normalization; reject unsupported callbacks, continuation, binary and app content. Remote HTTPS only; same-origin credential boundary and production egress qualification required.
- `api/agent_platform/mcp_broker.py`: Route trusted SDK selection through the existing broker and preserve it during capability narrowing. Existing legacy adapter remains default.
- `api/agent_platform/mcp_connections.py`: Accept reviewed `sdk_mode` provider configuration and carry it through current encrypted OAuth grant resolution.
- `api/agent_platform/mcp_managed_catalog.py`: Preserve the selected SDK path in account-scoped catalog entries.
- `api/agent_platform/mcp_connection_http.py`: Add authenticated, CSRF-checked negotiated-capability probe on an existing exact reviewed read grant. No user-selected URLs or credential disclosure.
- `api/tests/test_mcp_host.py`: Offline version, capability, pagination, allowlist, schema drift, failure and legacy probe tests.
- `api/tests/test_mcp_host_sdk2.py`: Actual pinned SDK client/server HTTP conformance test via isolated ASGI transport, no provider credentials.
- `.github/workflows/mcp-connections.yml`: Run offline host tests alongside existing security suite; separate exact-version SDK qualification job without changing production dependencies.
- `api/agent_platform/MCP_HOST_ARCHITECTURE.md`: Define protocol, transport, identity, interaction, event, policy and extension integration milestones and qualification boundaries.

Opt-in `DRAGONZPYDER_MCP_SDK_AUTO_ENABLED=1` plus existing egress and provider gates. No provider registration, production dependency change, live enablement, or general mutation authorization in this increment.

## 2026-12-05 — Native appearance event and V4 reconciliation

- `api/agent_platform/event_registry.py`: Advertise the ninth reviewed event for a changed committed owner-scoped appearance revision, with only the integer revision filter field.
- `api/agent_platform/hatchet_library_events.py`: Derive stable scoped appearance subject and per-revision occurrence IDs; reuse the same transactional outbox and native Hatchet listener.
- `api/agent_platform/product_appearance.py`: Emit a revision event within the successful mutation transaction, never on a no-op or conflict; feature-gated through event readiness.
- `api/tests/test_hatchet_library_events.py`: Cover appearance event discovery, typed filtering, distinct revision and owner identity, replay and minimal payload.
- `api/tests/test_product_appearance.py`: Verify only actual appearance changes emit events; no-op and stale revisions do not.
- `api/agent_platform/first_party_chat.py`: Reconcile event binding, committed chat publisher and persisted subscription receipts with deployed owner-scoped V4 project routes.
- `api/main.py`: Preserve existing V4 project preparation alongside feature-gated common event initialization.

Existing one-shot grants and independent Operly permissions remain unchanged. CI and live qualification pending; no flags changed or deployment performed.

## 2026-12-05 — Common native Hatchet event foundation (supersedes PDF-only pilot)

- `api/agent_platform/event_registry.py`: Register eight implemented typed event schemas; validate fields and bounded equality/numeric predicates. Catalogue contains only reviewed publishers.
- `api/agent_platform/hatchet_library_events.py`: Preserve module path but replace Library-only adapter with common transactional outbox, opaque event ID transport, owner-scoped subscription drafts and explicit confirmation, one-shot claim/dispatch, optional single triggering-file grant, and authenticated discovery/status/cancel endpoints. Existing Hatchet maintenance retries delivery; existing native executor runs all response plans.
- `api/agent_platform/artifacts.py`: Publish upload, generated artifact and confirmed deletion events in the ready/deletion transaction; no content, filename or credentials in the event envelope. Revisions are not misclassified as new uploads.
- `api/agent_platform/artifact_http.py`: Attempt post-commit native Hatchet delivery of authenticated upload event.
- `api/agent_platform/memory.py`: Publish actual consented memory creation and deletion; no memory text emitted.
- `api/agent_platform/native_workflows.py`: Publish verified phase-terminal completion and blocked/uncertain execution outcome transactionally; reuse existing budget, authorization and checkpoint handling. Retry outbox via existing maintenance.
- `api/agent_platform/execution_contract.py`: Preserve legacy Library request detection only to avoid substituting timed scheduling; no event registration authority is derived from regex intent.
- `api/agent_platform/first_party_chat.py`: Discover and draft generic event workflows on eligible first-party text turns without frontend toggles; expose confirmation only for exact user draft ID, return persisted draft/activation receipts; emit completed ordinary request metadata after ledger commit.
- `api/agent_platform/harness.py`: Teach discovery, inert draft/confirmation boundary, typed filters, and explicit single-file grants.
- `api/agent_platform/worker.py`: Register one native Hatchet event listener, not one per user or event type.
- `api/main.py`: Prepare common event schema and mount existing API adapter.
- `api/tests/test_hatchet_library_events.py`: Test schema/filter rejection, explicit confirmation, owner isolation, event IDs, opaque Hatchet payload, duplicate claim fencing and scoped file handoff.

Feature gate: `DRAGONZPYDER_NATIVE_EVENTS_ENABLED=1` on API and worker (old pilot flag accepted as alias). Initial grants are one-shot, at most 30 days and bounded by confirmed session validity; maximum five pending/active subscriptions per owner. Drafts expire in one hour. No dynamic CEL filter registration yet: Hatchet performs event delivery, trusted API evaluates bounded typed predicates. Native cron and timed execution preserved. User-owned polling, long-lived independent grants, identity/other database publishers, connector mutations and recurring events remain later work. CI and live qualification required.


## 2026-12-05 — V4 secondary surfaces and unified Google access reconciliation

- `api/agent_platform/first_party_chat.py`: Integrate native V4 secondary surfaces and owner-scoped project organization while preserving existing authorized runtime operations.
- `api/main.py`: Integrate native V4 secondary surfaces and owner-scoped project organization while preserving existing authorized runtime operations.
- `api/tests/test_product_appearance.py`: Integrate native V4 secondary surfaces and owner-scoped project organization while preserving existing authorized runtime operations.
- `web/frontend/src/AccountTemplate.jsx`: Preserve Google unified account access and migration redirects alongside the V4 settings shell.
- `web/frontend/src/AppearanceSettings.jsx`: Integrate native V4 secondary surfaces and owner-scoped project organization while preserving existing authorized runtime operations.
- `web/frontend/src/NativeGoals.jsx`: Integrate native V4 secondary surfaces and owner-scoped project organization while preserving existing authorized runtime operations.
- `web/frontend/src/NativeMcpCenter.jsx`: Integrate native V4 secondary surfaces and owner-scoped project organization while preserving existing authorized runtime operations.
- `web/frontend/src/PersonalTemplate.jsx`: Integrate native V4 secondary surfaces and owner-scoped project organization while preserving existing authorized runtime operations.
- `web/frontend/src/ProductAppearance.jsx`: Integrate native V4 secondary surfaces and owner-scoped project organization while preserving existing authorized runtime operations.
- `web/frontend/src/design-tokens.css`: Integrate native V4 secondary surfaces and owner-scoped project organization while preserving existing authorized runtime operations.
- `web/frontend/src/workspace-controller.js`: Integrate native V4 secondary surfaces and owner-scoped project organization while preserving existing authorized runtime operations.
- `web/frontend/tests/native-routing.spec.js`: Use the established HTTPS secure CSRF cookie fixture and assert the project mutation sends the expected token.
- `web/frontend/tests/ui.spec.js`: Integrate native V4 secondary surfaces and owner-scoped project organization while preserving existing authorized runtime operations.

- Prior candidate a5c29fe passed all five workflows. This merge preserves current develop cron scheduling and Google access changes. Combined-head CI and production acceptance pending.


## 2026-12-04 — Unified Google account access

- `api/identity/provider_http.py`: explicit opt-in Boolean unifies Google login and signup on existing endpoints after origin, challenge, nonce and token verification. Active exact subject signs in, eligible pending Operly subject receives migration-required without session or activation, and new identity goes through the unchanged transactional registration guard. Existing disabled links, verified-email collisions and disabled signup remain denied. Legacy clients without opt-in retain strict behavior; no schema, credentials, roles or Operly changes.
- `web/frontend/src/AccountTemplate.jsx`: disclose create-or-sign-in intent and terms/privacy links on both Google buttons, pass opt-in to the existing routes, check authenticated response, and route pending users to the separate purpose-bound migration verification page.
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`: native Credential Manager client requests identical unified resolution; require authenticated success before session readback and return a distinct non-session migration-required outcome.
- `android/app/src/main/java/xyz/dragonzpyder/android/MainActivity.java`: disclose account-creation intent, handle verified pending identities with an explicit browser verification action, never mark them signed in.
- `api/tests/test_identity_provider_http.py`: parameterized contract tests for both opt-in endpoints, active/new/pending/disabled/email-collision branches and strict Boolean consent. Existing legacy tests unchanged. CI, actual browser/mobile acceptance and production rollout pending.

The operator-only approval flow, existing 15-minute proof window, account IDs, security boundaries and provider uniqueness remain unchanged. No direct database edits; automatic approval is outside this increment.

## 2026-12-05 — Natural-language timed workflow admission

- `api/agent_platform/execution_contract.py`: Recognize time-first and action-first explicit clock/relative/calendar requests without requiring the word workflow; preserve negative and quoted request guards. This remains a bounded pattern gate, not a universal intent classifier.
- `api/agent_platform/first_party_chat.py`: Preserve clarifying responses, include persisted UTC wake time in confirmed receipts, and defer foreground artifact and research requirements to the scheduled phase.
- `api/agent_platform/harness.py`: Supply authoritative UTC instant and clarify timezone/date interpretation and future-artifact acceptance.
- `api/agent_platform/worker.py`: Register native cron task using worker rollout flag rather than API-only readiness flags. The API still verifies all execution gates.
- `api/tests/test_first_party_request_ledger.py`: Exact screenshot wording and positive/negative admission regressions. Live verification pending.

## 2026-12-05 — Hatchet-native cron adapter (bounded pilot)

- `api/agent_platform/hatchet_cron.py`: Hatchet SDK 1.x creates and deletes real cron triggers. A registered task forwards opaque IDs to the private authenticated wake endpoint. PostgreSQL stores owner grants, registration state and occurrence claims, not timing calculations. Each occurrence uses the existing finite workflow admission and independent metered budget. Expiration, explicit caps, revocation and uncertain dispatch fail closed.
- `api/agent_platform/execution_contract.py`: Distinguish explicit recurring intent and bind a maximum occurrence count and duration to user-supplied text.
- `api/agent_platform/first_party_chat.py`: Bind the native cron tool only for explicit recurring requests and expose persisted registration receipts, never substitute one-shot execution.
- `api/agent_platform/harness.py`: Native cron guidance, UTC and bounded pilot limits.
- `api/agent_platform/worker.py`: Register the Hatchet cron task only under the rollout gate.
- `api/main.py`: Prepare isolated cron grant storage and mount private wake and owner-scoped management routes.
- `api/tests/test_hatchet_cron.py`: Offline SDK mocks, ownership, explicit grants, dispatch replay and cap checks. Production verification pending.

## 2026-12-05 — Revert unused standalone trigger calculations (#277)

- `api/agent_platform/workflow_triggers.py`: Remove unused standalone due-time calculator; Hatchet remains the scheduler.
- `api/tests/test_workflow_triggers.py`: Remove the corresponding standalone calculator tests. Existing finite workflow code, production data and unrelated commits are unchanged. Native Hatchet adapter integration remains tracked in #276.

## 2026-12-05 — Server-owned first-party capability selection

- `api/agent_platform/first_party_chat.py`: Derive automatic native tool selection for authenticated ledger-backed requests without requiring frontend flags; issue request identity for older clients when the ledger is enabled. Preserve delegated voice restrictions, existing request fingerprints, tool authorization and budgets. Server-generated identities cannot deduplicate a fresh client retry without its original request ID.
- `api/agent_platform/execution_contract.py`: Recognize explicit recurring/repeating workflow intent; this does not implement recurrence.
- `api/agent_platform/harness.py`: Disclose finite-only schedule semantics; do not silently substitute a one-shot run for recurrence.
- `api/tests/test_first_party_request_ledger.py`: Regression coverage for omitted capability flags, server-issued identities, and explicit scheduling authority. Production verification pending.


## 2026-12-05 — V4 launch scope and browser regression alignment

- `web/frontend/tests/ui.spec.js`: preserve four legacy layout/drawer regressions on explicit V3 rollback route, add V4 rail, composer, phone drawer and assistant panel coverage at 320/390/1365 widths in both themes.
- `web/frontend/tests/native-routing.spec.js`: target V4 navigation and unambiguous conversation buttons while retaining all original backend, workflow, file and authorization assertions; add mock account appearance API write and remote revision synchronization regression.
- `web/frontend/tests/README.md`: document separation and scope.
- Prior CI (0ee865f): core, API, docs, React/Vite and FastAPI web passed; Windows and Linux browser jobs failed (43 passed, 13 failed each), reported old navigation locators and two ambiguous conversation titles. New candidate is not yet verified.
- Release scope: stabilize current V4 React web/mobile and existing production capabilities, account appearance, Android parity, regression/security/staging acceptance. Defer comprehensive generative UI catalogue, progressive native provider expansion, inferred profiling, richer client context and other exploratory features to later increments. No production cutover yet.


## 2026-12-05 — Unified Personal user context, read-only first increment

- `api/agent_platform/user_context.py`: owner-bound facade with lazy profile, session, provider metadata, appearance and memory availability projections; bounded native conversation-title search; no raw IP, tokens, email, archive retrieval or inferred profiling.
- `api/agent_platform/first_party_chat.py`: bind only interactive Personal context using trusted owner, selected connection aliases and live session/CSRF reauthorization; no delegated scheduled authority.
- `api/agent_platform/harness.py`: allow only reviewed Personal product tool sets, usage guidance and read call limits; existing appearance bindings preserved.
- `api/tests/test_user_context.py`: mocked lazy projection, revocation, selected-account metadata and title-search bounds.
- `api/agent_platform/README.md`, `api/tests/README.md`, `docs/codebase/FILE_INDEX.md`, `docs/codebase/IMPLEMENTATION.md`: inventory and boundary documentation.
- Verification: source candidate, new tests and integrated CI pending; no live deployment or user-profile collection.


## 2026-12-05 — V4 appearance editor concurrent-edit safety

- `web/frontend/src/ProductAppearance.jsx`: ignore unchanged revisions during polling, reapply validated account preferences after device-local accessibility changes.
- `web/frontend/src/AppearanceSettings.jsx`: keep an explicit editing base and preserve drafts across polling; stale edits require reloading the newer revision. Explicit save; no blind overwrite.
- `web/frontend/src/PersonalTemplate.jsx`: accessible names remain available for icon-only rail. Integrated browser and CI verification pending.


## 2026-12-05 — Account-scoped V4 appearance increment

- `api/agent_platform/product_appearance.py`: deterministic shared preference service; typed allowlist, owner binding, advisory lock and optimistic revision, additive schema, interactive tool bindings and backend guidance; no provider or arbitrary CSS access.
- `api/main.py`: isolated optional appearance schema startup and readiness; failures do not disable chat.
- `api/agent_platform/first_party_chat.py`: session/CSRF-protected GET/PATCH and live-session-authorized interactive tools; no durable delegated authority.
- `api/agent_platform/harness.py`: only trusted appearance bindings in Personal mode, skill guidance and mutation budget.
- `web/frontend/src/ProductAppearance.jsx`: validates account snapshots and polls only while visible; rechecks active session before applying responses, clears remote style state on teardown, no remote preference caching in device storage.
- `web/frontend/src/PersonalTemplate.jsx`: theme button shares account API; V3 stays device-local.
- `web/frontend/src/AccountTemplate.jsx`: passes confirmed profile identity into appearance view.
- `web/frontend/src/AppearanceSettings.jsx`: account appearance editor and explicit save, no engineering lab.
- `web/frontend/src/design-tokens.css`: bounded preference tokens and responsive navigation variants; mobile left preference uses dock.
- `api/tests/test_product_appearance.py`: strict input, owner isolation, stale/no-op revision and tool revocation unit fixtures.
- `api/agent_platform/README.md`, `api/tests/README.md`, `web/frontend/src/README.md`, `docs/codebase/FILE_INDEX.md`, `docs/codebase/IMPLEMENTATION.md`: inventory and contract updates.
- Verification: source increment; integrated CI, PostgreSQL locking, browser/Android parity and actual deployment pending. Polling is not a durable event stream. Conversation delivery, generative UI and other product tools are separate increments.


## 2026-12-05 — V4 Luminous migration, initial web shell

- `web/frontend/src/PersonalTemplate.jsx`: V4 presentation shell uses existing conversation state, center events, memory and approval actions; computer panel only reports server-advertised availability. V3 remains explicit URL rollback; initial SSR markup unchanged. No new authorization or execution path.
- `web/frontend/src/design-tokens.css`: scoped Luminous glass, responsive rail/dock, dark dropdown styling. No arbitrary style inputs.
- `web/frontend/src/UiIcon.jsx`: computer, folder, activity and settings outline glyphs.
- `web/frontend/app.html`: independent consumer metadata; no Operly branding.
- `web/frontend/src/README.md`: describes the migration and limitations.
- Validation: standalone prototype's 19 tests passed; these do not certify integrated code. Full build, existing regression suite, cross-device checks and live verification pending. Backend product capability registration and Android parity are separate increments.


## 2026-12-04 — Railway-native Computer service (qualification pending)

The dedicated Railway Computer service uses Bubblewrap and Linux namespaces, not a host Docker socket, nested Docker daemon or per-task Railway Sandbox VM. The image build recipe is packaging only. It uses a single live session per service, an unprivileged PID-1 supervisor, private bounded tmpfs workspace, sanitized environment, read-only curated image paths, inherited offline syscall filter and independent watchdog/parent-death handling. Only bounded workspace snapshots cross the process boundary; no guest content is extracted on the controller filesystem. Railway's service CPU and memory limits bound aggregate resources; per-task cgroup delegation was not available in the live probe, so do not claim per-task cgroups or VM-equivalent isolation.

The provider-scoped admission ledger preserves legacy VM holds and routes their cleanup to the original provider. Namespace reservations have an independent service-capacity budget bucket; they do not release or overwrite the legacy financial records. Logical session and operation states are fenced in PostgreSQL; a lost in-flight invocation is not automatically replayed or declared destroyed. Idle records can be retired atomically; an uncertain running record requires positive termination evidence. One replica, no overlap/draining and no public endpoint are rollout constraints.

Production API computer gates remain OFF until the replacement is independently qualified and the API/service transport is deployed. The legacy runner is cleanup-only; actual old VM destruction remains unconfirmed. The basic Railway namespace test and supervisor capability check passed; full synthetic qualification returned helper exit 102 because root-owned image paths map to overflow UID. The read-only image validation repair requires fresh live qualification. The new service is qualification-only, with no user credentials or traffic. Source and mock CI are not proof of production isolation.

- `apps/sandbox_runner/Dockerfile.namespace`: Build normal service image and preinstall tools; no privileged daemon access.
- `apps/sandbox_runner/namespace_entry.mjs`: Qualification-only or explicit namespace service startup; never default to the legacy provider.
- `apps/sandbox_runner/namespace_backend.mjs`: Fixed namespace mounts, bounded child I/O, isolation qualification and signed logical session execution.
- `apps/sandbox_runner/namespace_guest.py`: PID-1 supervisor; bounded private snapshot restoration/capture and descendant cleanup.
- `apps/sandbox_runner/namespace_launch.py`: Fixed unprivileged parent-death and timeout launcher.
- `apps/sandbox_runner/namespace_backend.test.mjs`: Namespace policy, snapshot bounds and real disposable PostgreSQL operation fencing tests.
- `apps/sandbox_runner/package.json`: Include namespace contract tests in runner CI.
- `apps/sandbox_runner/coordination.mjs`: Durable namespace logical session and operation fences, single capacity slot, exact retirement tombstones.
- `apps/sandbox_runner/server.mjs`: Add explicit namespace provider to the existing signed protocol; keep legacy allocation retirement intact.
- `apps/sandbox_runner/server_ready.mjs`: Skip VM wrapper for namespace mode.
- `apps/sandbox_runner/computer_tool.py`: Limit numerical library threads in child environment and check immutable read-only image mounts rather than requiring mapped root UID in namespace mode (live synthetic helper code 102 diagnosed); preserve original root-ownership check for legacy mode.
- `api/agent_platform/computer.py`: Pin private Railway namespace origin and service identity, deterministic allocation IDs; no implicit provider fallback.
- `api/agent_platform/computer_admission.py`: Tag ledger and warm leases by provider; deterministic ID before dispatch, separate capped namespace reservations and original-provider cleanup.
- `api/agent_platform/migrations/20261126_computer_admission.sql`: Add backend provenance without changing existing VM records.
- `api/tests/test_native_harness_extensions.py`: Test exact namespace routing and deterministic identity.
- `api/tests/test_shared_artifacts_postgres.py`: Test independent namespace capacity and preservation of old VM records.
- `apps/sandbox_runner/README.md`, `docs/codebase/IMPLEMENTATION.md`, `docs/codebase/FILE_INDEX.md`: Document boundaries, source inventory, qualification and rollout limits.


## 2026-12-04 — Legacy VM retirement

- `apps/sandbox_runner/server.mjs`: Default-deny new Railway Sandbox VM allocations and startup template warming; signed rejection attests that no new VM was allocated for the request. Preserve the original signed cleanup and status routes and expose the create gate in health metadata. Explicit operator rollback only.
- `apps/sandbox_runner/README.md`: Document cleanup-only mode, API gates and independent replacement qualification requirement.

CI pending; production API computer flags have been set to 0 separately. No claim of existing VM destruction or successful replacement.

## 2026-12-04 — Outage reconciliation

- `apps/sandbox_runner/scope.mjs`: Classify exact-ID, same-environment provider absence using the pinned Railway SDK's typed not-found error or explicit DESTROYED status; never infer absence from a generic failure.
- `apps/sandbox_runner/server.mjs`: Add a nonce-bound signed internal absence readback, scope failure diagnostics and environment-bound inventory scanning; live VM access and destruction retain the existing scope checks.
- `api/agent_platform/computer.py`: Verify signed exact-ID absence receipts through the trusted transport.
- `api/agent_platform/computer_admission.py`: Release stale known allocations only on confirmed destruction or provider absence. Explicit internal maintenance may scan unknown IDs using original immutable ledger scope; empty, ambiguous or truncated inventory remains uncertain.
- `api/agent_platform/native_workflows.py`: Extend existing Hatchet maintenance due leases to stale inflight and confirmed overdue active workflows. Use the existing advisory lock and checkpoint-only recovery; do not replay uncertain effects.
- `apps/sandbox_runner/scope.test.mjs`: Test exact ID and environment binding and fail-closed provider states and errors.
- `api/tests/test_shared_artifacts_postgres.py`: Exercise persisted allocation recovery using disposable Postgres and scripted provider receipts, including unreleased live/unknown allocations.
- `api/tests/test_native_workflows_postgres.py`: Exercise exclusive bounded restart leases and future/terminal/cancelled exclusions on disposable Postgres.
- `api/tests/test_native_harness_extensions.py`: Assert internal periodic maintenance opts into trusted unknown-allocation reconciliation while preserving the existing bounded batch and authorization checks.

CI and live acceptance pending. No production allocations have been released by this source change. No new scheduler, schema, permission expansion, database deletion, or automatic replay.

## 2026-12-04 — Android account-isolation regression correction

- `android/app/src/androidTest/java/xyz/dragonzpyder/android/AccountIsolationTest.java`: align the reset assertion with the existing neutral `?` profile placeholder (already present on develop); additionally verify removal of prior name, profile binding, bitmap and selected connections. No authentication or account reset behavior weakened.
- `android/app/src/main/java/xyz/dragonzpyder/android/ChatPresentationState.kt`: use the same unknown-identity placeholder before the host provides a profile.

The prior APK workflow compiled and linted but failed one of 19 emulator tests on the stale `D` expectation. Re-run all release-gate checks; this correction is not verified until CI completes. Android remains a separate native client; concurrent navigation/submission and rich artifact viewing are not fully equivalent to web.


## 2026-12-04 — Bounded concurrent native conversation requests (candidate)

- `web/frontend/src/workspace-controller.js`: replace singleton active native request with a request-ID registry, per-view sending and cancellation state, bounded concurrent submission, session fences, per-conversation in-memory drafts, multi-ID ledger recovery and non-hijacking history refresh.
- `web/frontend/src/PersonalTemplate.jsx`: show independent running and unresolved request navigation with correct composer and stop controls, while keeping voice execution fenced during background text requests.
- `web/frontend/src/runtime.jsx`: initialize explicit request registry projection, recovery lock and concurrency limit state in the anonymous workspace snapshot.
- `web/frontend/src/design-tokens.css`: render compact named background request entries and conversation running indicators.
- `web/frontend/tests/native-routing.spec.js`: hold two independent streams open, verify distinct IDs and selected-request cancellation, and assert isolated final answers.
- `api/agent_platform/first_party_chat.py`: emit owner-scoped request/conversation identity after ledger acceptance so new conversations can be associated before completion; no changes to the existing per-conversation advisory lock or provider quotas.

Browser-local maximum three simultaneous first-party text requests with ledger-backed streaming; same-conversation and voice/legacy execution stay serialized. Reload recovery does not resubmit or claim execution completion. Source candidate pending tests.


## 2026-12-04 — Browser-native binary artifact previews (candidate)

- `web/frontend/src/BinaryArtifactPreview.jsx`: browser-only bounded ZIP central-directory and XML readback, CRC and expansion checks; inert DOCX text/table, XLSX worksheet/cell, PPTX slide-text and ZIP inventory views; single-page PDF canvas rendering with scripting and annotations disabled.
- `web/frontend/src/NativeMcpCenter.jsx`: reuse owner-scoped file readback for actual binary content in chat and Library, preserve structured-source editing, and expose optional original binary readback.
- `web/frontend/package.json`: pin current patched PDF.js 6.5.438 for local bundled PDF page rendering rather than remote viewers.
- `web/frontend/src/design-tokens.css`: style document preview controls, canvases and contained scroll regions.
- `web/frontend/tests/native-routing.spec.js`: build stored ZIP and PDF fixtures and exercise binary file readback and rendering.

Office previews are content-oriented, not pixel-identical Word or PowerPoint rendering. Unsupported/encrypted/oversized files remain downloadable; browser feature support and CI verification pending. No server-side binary parsing, external viewer, macro execution or arbitrary HTML injection.


## 2026-12-04 — Automatic workflow routing for explicit requests (candidate)

- `api/agent_platform/execution_contract.py`: recognize conservative explicit user scheduling commands; exclude negation, hypothetical examples and instruction-analysis prompts.
- `api/agent_platform/first_party_chat.py`: derive effective durable authority only for ledger-backed automatic text requests, preserve original request fingerprint, retain workflow gates, session checks and origin-budget admission; expose rollout capability and prevent unsupported completion assertions.
- `api/tests/test_first_party_request_ledger.py`: test affirmative and negative scheduling intent, legacy/voice boundaries, exact-request replay and fail-closed disabled gates.
- `web/frontend/src/PersonalTemplate.jsx`: hide the legacy tools toggle when server advertises automatic workflow selection while retaining compatibility with older servers.
- `web/frontend/src/workspace-controller.js`: use the native automatic tool selection request rather than manually granting durable work on compatible servers.
- `web/frontend/tests/native-routing.spec.js`: verify scheduling requests reach the automatic route without any manual tools checkbox.

Finite workflow execution only; ambiguous language and recurring scheduling beyond the existing engine remain limited. This is not a general intent classifier. Existing approval and quota controls are unchanged. Candidate awaits checks.


## 2026-12-04 — Source retrieval evidence for answer links (candidate)

- `api/agent_platform/run_telemetry.py`: match bounded answer-visible URL hashes to actual search and direct-read receipts without exporting additional source URLs or content.
- `api/agent_platform/first_party_chat.py`: include matched hashes in first-party results and restore them only for unique matching owner-scoped completed ledger answers; ambiguous matches are not labelled.
- `api/tests/test_native_harness_extensions.py`: distinguish direct read, search result, unmentioned and unobserved source hashes.
- `api/tests/test_first_party_chat.py`: verify unambiguous history association and exclude duplicate answer matches.
- `web/frontend/src/PersonalTemplate.jsx`: annotate response links by receipt hash, distinguish search and page read from unconfirmed retrieval, and use local domain initials without external favicon requests.
- `web/frontend/src/workspace-controller.js`: forward source hash evidence only from first-party response and authenticated history metadata.
- `web/frontend/src/design-tokens.css`: style local source marks using shared appearance tokens.
- `web/frontend/tests/native-routing.spec.js`: exercise restored source labels and distinguish unconfirmed links.

Retrieval evidence is not claim verification; no third-party requests for favicons. Binary document preview and automatic scheduling authorization remain separate. Candidate pending checks.


## 2026-12-04 — Navigate during native chat execution (candidate)

- `web/frontend/src/PersonalTemplate.jsx`: retain the active transcript by stable row identity, restore it on return, show a running/previous request link, and permit draft composition while viewing another chat.
- `web/frontend/src/workspace-controller.js`: separate active native text request from view selection; guard session and selection on completion; retain original request result without switching the viewed conversation; preserve single-submit and ledger cancellation boundaries.
- `web/frontend/src/design-tokens.css`: style running conversation navigation and background-request notice using shared theme tokens.
- `web/frontend/tests/native-routing.spec.js`: hold a synthetic streaming request open while opening a previous chat, returning to live progress, starting a draft, and asserting final output stays in its originating conversation.

This is single active native text request browsing, not concurrent submission or durable execution across reload. Existing legacy/voice execution fences remain. Source candidate; CI and authenticated browser acceptance pending.


## 2026-12-04 — Long-list scroll containment and audit correction

- `web/frontend/src/workspace-center.css`: bound desktop modal grid tracks and mobile content heights; independent vertical Activity and Library scrolling, fixed header and scroll containment.
- `web/frontend/src/design-tokens.css`: constrain workspace grid rows and provide independently scrollable chat history, with whole-sidebar overflow on very short viewports.
- `web/frontend/tests/native-routing.spec.js`: exercise scroll overflow and pinned modal header with long native workflow and Library fixtures.
- `web/frontend/src/workspace-controller.js`: prior increment binds returned artifacts to the originating transcript row while preserving session and selection boundaries.
- `web/frontend/src/WorkspaceControls.jsx`: prior increment adds a Library navigation entry to the composer and preserves authorized account access.
- `web/frontend/src/UiIcon.jsx`: prior increment provides a local globe glyph for response links rather than fetching external favicons.

Navigation during execution is a separate unresolved architectural issue: clearConversationSelection and openConversation return early while sending, and the current singleton transcript and request completion mutate selected conversation state. Do not remove these guards without isolating execution state and testing cross-conversation result routing. Source changes only; this increment awaits CI and browser acceptance.


## 2026-12-04 — Frontend audit second increment (candidate)

- `web/frontend/src/NativeMcpCenter.jsx`: central bounded, owner-scoped artifact readback shared by chat and Library, with optional SHA-256 verification, blob lifecycle, inert CSV/text tables and structured PDF/DOCX/XLSX/PPTX source display; unsupported binary documents remain download-only.
- `web/frontend/src/PersonalTemplate.jsx`, `workspace-controller.js`: per-turn artifact metadata and shared preview; response link panel explicitly distinguishes answer hyperlinks from verified retrieval sources. No external favicon requests.
- `web/frontend/src/WorkspaceControls.jsx`, `UiIcon.jsx`, `design-tokens.css`: Library access from composer; local globe glyph; preview styling.
- `web/main.py`: branded error page reads only the existing validated local light/dark preference, retaining the HTTP 404 status and API error handling.
- `web/frontend/tests/native-routing.spec.js`: assert sandbox-link resolution and authenticated inline CSV table including a quoted field.

No new authorization, dependencies, production deployment or agent-controlled preference API. Native binary PDF/Office rendering, provider-verified citation metadata, scheduling consent redesign, Android and authenticated visual acceptance remain outstanding. First increment GitHub CI/Web/Codebase Documentation passed; this increment is unverified until its own checks run.


## 2026-12-04 — Frontend audit first increment (candidate)

- `web/frontend/src/PersonalTemplate.jsx`: dismiss consent popover on outside pointer/Escape, show official assistant brand, clarify clipboard action, structure memory dialog, and provide browser-native image/media previews and unambiguous conversation-metadata-based sandbox-link resolution. Owner-scoped file route retained; no arbitrary HTML execution. Existing consent contract retained.
- `web/frontend/src/UiIcon.jsx`: add clipboard glyph.
- `web/frontend/src/NativeGoals.jsx`: reveal selected workflow/goal details and stop/cancel confirmation within the existing modal; state colors reflect recorded status only.
- `web/frontend/src/NativeMcpCenter.jsx`: reveal selected Library preview without scrolling manually through the list; existing readback, revision and authorization behavior retained.
- `web/frontend/src/WorkspaceControls.jsx`: compact attachment menu and replace stale workspace destinations with existing Library and Memory routes; remove nonfunctional placeholders.
- `web/frontend/src/design-tokens.css`: shared theme, scroll, memory, composer, artifact, workflow, profile, authentication and account visual refinements. Existing preference contract remains extensible; no conversational settings API.
- `web/frontend/src/HomeTemplate.jsx`: primary onboarding CTA, current Personal capabilities with deployment qualification, constrained responsive hero and refined navigation.
- `web/frontend/src/AccountTemplate.jsx`: distinguish Discord OAuth button from primary email action.
- `web/frontend/tests/ui.spec.js`: assert existing Library and Memory destinations and absence of the obsolete Agents entry.

All changes are source candidates; no local browser/build or production acceptance was run (local GitHub DNS unavailable). Native workflow consent removal, authoritative citation metadata, complete document rendering, 404-theme persistence, Android parity, and broader visual qualification remain outstanding. No deployment or authorization flag changes. Existing paths only; generated source index not regenerated in this environment.


## 2026-12-04 — P0 deterministic workflow reference contract

- `api/agent_platform/workflow_chains.py`: Advertise the actual addressable execution envelope, known pure-tool output schemas and reference examples. Reject statically invalid step paths and provably nonboolean conditions before dispatch; retain runtime checks for dynamic results and dependency paths.
- `api/agent_platform/native_workflows.py`: Give the existing bounded pre-dispatch correction attempt explicit reference guidance. Persist recognized internal error codes rather than generic chain failure; refuse older malformed immutable plans without rewriting or replaying.
- `api/agent_platform/harness.py`: Share the canonical reference guidance with the model-facing workflow instructions.
- `api/tests/test_workflow_reference_contract.py`: Cover the production literal-value regression, arithmetic bindings, true/false branches, invalid paths, dynamic nested results and discovery metadata.
- `.github/workflows/dragonzpyder-api.yml`: Run the new reference contract regression suite in the agent-stack CI job.

No scheduler, authorization, budget, or database changes. Existing blocked workflows remain untouched. CI and production-equivalent acceptance are required before deployment. Durable per-step receipts and richer orchestration metrics are separate follow-ups.

## 2026-11-30 — Timed native workflow triggers (phase 1)

- `api/agent_platform/native_workflows.py`: Add offset-aware absolute starts (30-day horizon) and persistent inter-phase waits (up to seven days). Normalize the plan to UTC while preserving historical digests when new fields are absent. Guard early wakes before inference/compute, derive delayed phases from committed receipt timestamps, and dispatch through the existing Hatchet task with bounded maintenance-lease recovery. Keep owner authority, cancellation, budget and checkpoint fences. Return next timed wake in workflow detail; maintenance cleanup failure does not prevent due-workflow lease selection.
- `api/tests/test_native_harness_extensions.py`: Test UTC normalization, legacy plan digest shape, invalid/ambiguous times and deterministic receipt-relative delays.
- `api/tests/test_native_workflows_postgres.py`: Extend checkpoint recovery integration coverage with early-wake rejection, durable wait receipt, due lease and recovery after controlled DB-time adjustment. No real paid calls or actual elapsed multi-day acceptance.

CI and deployment are pending. Recurring/event/conditional trigger subscriptions and generalized unattended tool authority are separate increments.



## 2026-12-03 — Parallel anonymous search pilot

- `api/agent_platform/web_research.py`: add fixed HTTPS anonymous Parallel MCP search adapter; bounded initialization, schema discovery, invocation, JSON/SSE normalization, explicit opt-in provider selection, no redirects or credential forwarding, safe HTTP diagnostics, and no legacy-provider replay after failure. Source grants and direct reader unchanged. No generic MCP permissions expanded.
- `api/tests/test_agent_web_monitor.py`: mocked JSON/SSE handshake and source normalization, error/redirect handling, explicit selection and no fallback. Live anonymous search acceptance and commercial eligibility remain unverified.


## 2026-12-03 — Ollama HTTP rejection diagnostics

- `api/agent_platform/web_research.py`: distinguish exact HTTP status in bounded provider failure messages and log only status and credential slot; preserve authentication-only failover and no rate-limit replay. No credentials, query text, headers or upstream body in diagnostic logs.
- `api/tests/test_agent_web_monitor.py`: assert HTTP error classification, sanitized logs and no rotation on forbidden, redirected, rate-limited or server-error requests. CI/live diagnosis pending.


## 2026-12-03 — Ollama hosted web search cutover

- `api/agent_platform/web_research.py`: add fixed-origin Ollama REST POST search with bounded JSON response, normalized citation candidates, two server-side credentials (secondary only after HTTP 401), no retry on rate-limit or uncertain failure, no legacy-provider fallback on the Ollama path. Both interactive search tools prefer Ollama when configured. Existing direct public HTTPS source reading and per-run grants remain intact; historical explicit monitor providers are retained for compatibility.
- `api/tests/test_agent_web_monitor.py`: mocked transport checks for exact request and auth, unsafe source rejection, bounded failure, credential non-disclosure, rate-limit refusal and both interactive entrypoints. Live provider and production verification pending.


## 2026-12-03 — Bounded warm-computer lease pilot (off by default)

- `api/agent_platform/computer_run.py`: Optionally adopt the original signed VM scope and admission hold on the first authorized computer call; bound deadline by original expiry; optionally park healthy completed turns. Preserve default destruction and uncertain-operation fences.
- `api/agent_platform/computer_admission.py`: Atomic same-owner, conversation and browser-session-hash claim/park; 60-second idle eligibility, 90-second remaining lifetime minimum; existing maintenance reclaims expired or pressure-evicted idle leases. Original hold and expiry retained.
- `api/agent_platform/first_party_chat.py`: Gate pilot with DRAGONZPYDER_COMPUTER_WARM_REUSE_ENABLED=1; text browser only, no selected attachments/accounts, saved-memory tool or durable authority. Existing conversation lock and fresh authority. Separate retained/reused receipts.
- `api/agent_platform/harness.py`: Conditionally describe ephemeral computer reuse; verify files and publish durable outputs.
- `api/agent_platform/computer_capabilities.py`: Clarify optional warm reuse versus normal within-request persistence.
- `api/agent_platform/migrations/20261126_computer_admission.sql`: Add nullable warm conversation, browser-session hash, idle and hard-expiry fields; legacy rows unchanged.
- `api/tests/test_native_harness_extensions.py`: Simulated transport tests for original scope and hold reuse, fresh authority, unhealthy and revoked cleanup.
- `api/tests/test_shared_artifacts_postgres.py`: Disposable Postgres test for owner/conversation/session isolation, atomic checkout, no hard-expiry extension, checked-out protection and expiry cleanup.
- CI and live runner reuse, cost, isolation and cleanup acceptance pending. No flag activation or service change.


## 2026-12-03 — Computer capability presentation experiment

- `api/agent_platform/computer_capabilities.py`: Define six richer model-facing tool descriptions and a compact declared sandbox template manifest; default-on operator-controlled wording experiment, not a live inventory or permission grant. No dependency installation or policy changes.
- `api/agent_platform/computer_run.py`: Apply richer descriptions only when enabled, preserving names, schemas, validation, dispatch, deadlines, cleanup and authorization.
- `api/agent_platform/harness.py`: Append capability guidance only when the trusted computer run is bound and the experiment enabled; preserve the existing graph and sandbox/virtual-file boundaries.
- `api/tests/test_native_harness_extensions.py`: Check exact serialized function-schema parity, authorized graph constructor context, baseline toggle and declared template consistency; no provider inference or VM allocation. CI and live matched A/B acceptance pending.

## 2026-12-03 — Durable workflow testing admission capacity

- `api/agent_platform/native_workflows.py`: Replace two-outstanding-objective restriction with a 100-pending-objective storage/scheduling allowance under the existing owner transaction lock. Uncertain records remain persisted and non-executable; they no longer block new scheduling. Existing Hatchet concurrency, sandbox allocation, identity, immutable inference budgets, cancellation, deadlines and replay fences unchanged. Definitive queue/identity rejection is distinguished from uncertain dispatch; unexpected HTTP exceptions log only status and type.
- `api/tests/test_native_harness_extensions.py`: Regression for admission above the former two-goal threshold, owner-scoped pending-only count, and explicit full-queue rejection.
- Prior typed-chain commit API CI and documentation CI passed; this follow-up CI and live scheduling acceptance pending.

## 2026-12-03 — Deterministic typed native workflow chains

- `api/agent_platform/workflow_chains.py`: Reviewed tool contracts, actual bound input schema discovery, typed JSON output references, conditional steps, pure clock/value/compare/sum/assert, explicit known read/pure error continuation; no executable interpolation or replay of uncertain effects. Arbitrary MCP mutations excluded.
- `api/agent_platform/native_workflows.py`: Optional bounded tool-chain phase through existing Hatchet/Postgres state machine; declared dependency and origin output references, authorized native tools, shared sandbox and source grants within phase, real receipts, persisted selected output, existing artifact/answer acceptance. Historical plans and prompts unchanged when no chain. Inflight uncertain chains stop rather than replay.
- `api/agent_platform/harness.py`: Workflow tool discovery uses actually bound reviewed tools; prefer deterministic phase for known operations, retain scoped agent phase for reasoning.
- `api/agent_platform/key_budget.py`, `api/main.py`: Production parent jobs use existing verified finite nonresetting provider allowance rather than old $3 absolute test restriction. No increase in provider key limit, immutable $0.50 objective maximum retained; staging and other key-policy callers unchanged.
- `api/tests/test_key_budget.py`: Production existing-cap and staging/uncapped/resetting rejection checks.
- `api/tests/test_native_harness_extensions.py`: Chain value references, assertions, condition types, explicit recovery, denied code interpolation, forward references, unreviewed tools and unsafe publication continuation.
- Integrated CI, live admission, live deterministic workflow and worker restart acceptance pending. No recurring in-chain waits, arbitrary MCP chain dispatch, parallel DAG or generalized loops introduced.

## 2026-12-03 — Durable workflow planning and preflight diagnostics

- `api/main.py`: Fixed private gateway denial codes for unapproved provider key cap, insufficient allowance and disabled parent budget. Existing operator ceilings, provider verification and atomic reservation unchanged.
- `api/agent_platform/native_workflows.py`: Parse only bounded, allowlisted private gateway rejection codes; no arbitrary provider messages. Clarify model-facing scheduling schema instructions: each phase is a self-contained prompt for the existing separately checkpointed agent with declared inputs and outputs; stored-order execution, no nested dispatch or new authority. Existing phase prompt bytes and persisted schema unchanged for checkpoint recovery.
- `api/agent_platform/first_party_chat.py`: Surface safe fixed admission messages before agent execution; generic unknown failures remain fail-closed.
- `api/agent_platform/harness.py`: Foreground planning guidance for scoped agent phase instructions, dependency handoffs and independent verification. Existing Deep Agents/LangGraph and Hatchet remain the only runtime.
- `api/tests/test_native_harness_extensions.py`: Regression for allowlisted budget rejection codes and malformed/unknown/untrusted errors.
- Live log diagnosis: production parent admission rejected the current key because its hard cap exceeds the approved lifetime ceiling. No credential rotation, spending ceiling change or paid acceptance run in this increment. CI and live workflow execution pending.

## 2026-12-03 — Workflow-only acceptance lab

- `web/frontend/src/workflow-fixtures.js`: Natural-language synthetic virtual write/read/compute, revision, isolated computer and deferred four-phase dependency fixtures. Exact output oracles are test-side only; strict root dispatch/terminal order checks distinguish missing trace metadata. No new runtime authority.
- `web/frontend/src/admin.jsx`: Workflow-only category with serial default, ordered root receipts for immediate workflows and recovery, explicit per-phase successful tool and exact-byte checks for deferred intent fixtures, and retained existing paid consent/owner scoping. No private tool argument or subgraph trace assertion; no forced restart or external-trigger proof.
- `web/frontend/scripts/test-workflow-fixtures.mjs`: Test positive and negative order, overlap, missing trace and recovery, synthetic prompts. Pure helper smoke assertions passed during authoring; frontend build, CI and paid live acceptance pending.
- `web/frontend/package.json`: Include workflow fixture unit tests in existing frontend test command.

## 2026-12-02 — Luna native-harness benchmark configuration

- `api/agent_platform/luna_benchmark.env.sh`: Explicit isolated-shell test profile sets Luna for supervisor and specialists, keeps GPT-OSS as allowlisted control, disables adaptive routing and Jev shadow. Existing runtime/gateway gates and prompts remain unchanged. No automatic production activation; refuses Railway production shell. Shell and integration verification pending.

## 2026-11-30 — Frontier observability and coverage increment

- `api/agent_platform/first_party_chat.py`: Timestamp owner-scoped public progress projections in UTC and report dropped SSE queue events in terminal metadata. Existing root-only projection and 512-event persisted snapshot are retained; no raw prompts, tool payloads or private reasoning added to telemetry.
- `api/tests/test_first_party_agent_stream.py`: Assert timestamps are UTC and ordered in bounded progress projection regression.
- `web/frontend/src/admin.jsx`: Add opt-in synthetic memory seed/recall/cleanup probe using existing authenticated routes, terminal stream loss metadata, runtime-flag coverage table and explicit long-delay selection. Existing paid consent and owner boundaries retained. No claim of complete registered-tool coverage, recurring condition support or device tests. Combined CI pending.


## 2026-11-30 — Frontier acceptance increment

- `web/frontend/src/admin.jsx`: Extend the existing authenticated `/tests` lab with 200 randomized two-CSV reconciliation fixtures across six languages, 200 deferred three-phase workflows with one-minute, one-hour and one-day real start delays, and an opt-in two-account read-only MCP fixture requiring operator-seeded data and distinct direct-tool receipts. Independent authenticated artifact bytes/digests remain the oracle; deferred phase receipts can be rechecked by exported case/request ID. Capture client-observed event timestamps, report dropped events, classify failed assertions and export evidence with explicit incomplete-trace status. No new runtime authority, provider credentials, or automatic paid execution. Generic MCP receipts, external conditional triggers, repeated multi-day work, real restart tests and private reasoning are not covered. Build/CI and live acceptance pending.


## 2026-11-29 — Combined acceptance integration

- `web/frontend/src/openrouter-voice.js`: Stop capture after definitive transcription quota/rate-limit rejection; retain recoverable listening for other confirmed not-submitted errors and existing receipt reconciliation for uncertain turns. Preserve the existing audio lifecycle regression rather than disabling it.
- `web/frontend/src/admin.jsx`: Reconcile multilingual decision labels with existing oracle; verify actual isolated binary inspection receipts and direct research tool invocation, remove duplicate assertions.

## 2026-11-29 — Research evidence remediation

- `api/tests/test_harness_tool_acceptance.py`: Make the source-grant fixture match its search topic; retain original readback and tool authorization assertions.

Noisy Romanized input receives contextual spelling guidance and search-only spelling candidates, with regression coverage; original user text remains intact.

- `api/agent_platform/harness.py`: Inject authoritative UTC date and install a bounded negative-evidence finalization guard for supervisor and research specialist.
- `api/agent_platform/progress_guard.py`: Replace unsupported current-event synthesis after exclusively failed direct search receipts; preserve raw diagnostic requests and avoid claiming this is a general fact verifier.
- `api/agent_platform/web_research.py`: Screen candidates for lexical topic overlap, retain provider/date/engine error metadata, use bounded query and provider fallback including news category, and extract publication metadata from source pages.
- `api/tests/test_agent_web_monitor.py`: Cover irrelevant calendar and homepage results, fallback diagnostics and negative-evidence finalization.

Live search-engine availability, semantic factual verification, and production end-to-end acceptance remain separate checks.

## 2026-11-29 — Durable sandbox capacity waiting and predispatch fencing

- `api/agent_platform/computer_admission.py`: Persist provider dispatch fence; release only explicitly never-dispatched old reservations; prepare additive columns on existing tables under bounded startup transaction. Unknown historical rows retain holds.
- `api/agent_platform/computer_run.py`: Accept trusted pre-reserved run, persist dispatch fence before remote creation, avoid duplicate reservation, release unused pre-reservation on close.
- `api/agent_platform/native_workflows.py`: Atomically claim authorized computer phase plus reservation before inference; record capacity wait on definitive transient denial; Hatchet maintenance leases and schedules due workflow wakes; bound continuous waiting to 30 minutes and recheck authority before each phase. No replay of uncertain execution.
- `api/agent_platform/migrations/20261126_computer_admission.sql`: Add nullable dispatch_started marker; legacy NULL is not evidence of non-dispatch.
- `api/agent_platform/migrations/20261126_native_workflows.sql`: Add capacity wait and retry timestamps/index.
- `api/main.py`: Invoke bounded additive sandbox schema preparation during startup.
- `api/tests/test_native_harness_extensions.py`: Test pre-reservation and provider fence ordering.
- `api/tests/test_shared_artifacts_postgres.py`: Test stale never-dispatched release while preserving known/unknown dispatch holds.
- `api/tests/test_native_workflows_postgres.py`: Test exclusive bounded retry leases on disposable PostgreSQL.

## 2026-11-29 — Format-specific procedures and scanned PDF processing

- `api/agent_platform/file_skills.py`: Add read/transform/generate/verify procedures; fixed digest-bound PDF page rasterization and bounded English OCR.
- `api/agent_platform/computer_artifacts.py`: Reuse verified run-local imports with source digest checks, expose page rendering/OCR and optional same-run vision with image integrity evidence.
- `api/agent_platform/harness.py`: Discover format skills and scoped PDF visual reading; preserve existing media denial suppression.
- `apps/sandbox_runner/server.mjs`: Include local English Tesseract in the coding template.
- `api/tests/test_shared_artifacts.py`: Validate skill selection, fixed parser arguments and rendered page identity when PyMuPDF is installed.
- `apps/sandbox_runner/README.md`: Document OCR package and live acceptance limits.
- `docs/codebase/FILE_INDEX.md`: Update source descriptions.
- `docs/codebase/IMPLEMENTATION.md`: Document format skills and PDF coverage limitations.
- `api/agent_platform/CODE_MAP.md`: Update file processing map.

Live template rebuild, OCR accuracy, vision provider receipt, and full-document coverage require acceptance testing.


## 2026-11-29 — Unified file processing and generation skill foundation

- `api/agent_platform/file_skills.py`: Reviewed format profiles for common text, document, media, archive and data formats; fixed bounded parser program for selected PDFs, Office, images, ZIP inventories and Parquet schemas; no untrusted binary parsing in API.
- `api/agent_platform/artifacts.py`: Return format-aware processing guidance on attachment inspection and honest unsupported-format status.
- `api/agent_platform/computer_artifacts.py`: Bind owner-selected attachment inspection to the existing metered computer, verified import and exact source identity; return bounded page/slide/sheet/block metadata and extraction limitations.
- `api/agent_platform/harness.py`: Discover and use scoped format-aware processing for reading, analysis and generation; do not claim unread content.
- `api/tests/test_shared_artifacts.py`: Test document block and workbook extraction, source identity, coordinate fidelity and path validation.
- `docs/codebase/FILE_INDEX.md`: Index file skill and inspection source.
- `docs/codebase/IMPLEMENTATION.md`: Document supported inspection and limitations.
- `api/agent_platform/CODE_MAP.md`: Map file skill registry.


## 2026-11-29 — Multilingual harness acceptance

- `web/frontend/src/admin.jsx`: Add 1,600 localized execution fixtures across eight capability families and fifteen language/input profiles, including native scripts, romanized Nepali/Hindi/Punjabi, code-switching and noisy English. Add language/category filters, distribution and export labels. Use canonical authenticated execution, existing workflow receipts, randomized upload inspection, named exact UTF-8 downloads, real model telemetry and structural document checks. Research requires request-scoped direct-source hashes from the separate acceptance repair; missing evidence fails. First 120 multilingual cases cover all 120 language-family combinations; 240 cover both greeting and complex routing per language. No automatic language-quality claim, no expanded execution permissions, no paid test dispatched. Corpus generation checked for 7,600 unique IDs, 1,600 multilingual rows, complete first-120 coverage, no unresolved placeholders or fixture metadata leakage into API payloads.



## 2026-11-29 — Acceptance evidence and authoring contract repair

- `web/frontend/src/admin.jsx`: Match unique hidden UUIDs regardless of prose wrapper; require exact direct source hash and citation, native PDF table receipt and labeled Jev candidate.
- `api/agent_platform/execution_contract.py`: Recognize compound create/deliver and inline named output lists; derive bounded explicit structural obligations.
- `api/agent_platform/first_party_chat.py`: Refuse completed status for missing native structural evidence; return request-scoped direct source and shadow proposal evidence.
- `api/agent_platform/run_telemetry.py`: Compare explicit HTTPS URL hashes with actual direct-read receipts; no retrieved text exported.
- `api/agent_platform/decision_routing.py`: Clarify reviewed descriptor semantics and record bounded proposed route and margin without weakening thresholds or applying decisions.
- `api/tests/test_decision_routing.py`: Regress compound authoring routing, missing structural evidence and abstained proposal diagnostics.
- `api/tests/test_native_harness_extensions.py`: Regress exact source hash verification versus snippet-only evidence.



## 2026-11-29 — Unified voice streaming and native client integration

- `android/app/src/main/java/xyz/dragonzpyder/android/MainActivity.java`: Binds native voice to active conversation and selected MCP accounts; inserts canonical chat receipts into the native message view.
- `android/app/src/main/java/xyz/dragonzpyder/android/NativeVoiceSession.java`: Uses existing authenticated native WebRTC agent mode, queues final transcripts, and speaks committed results; no independent agent.
- `api/Dockerfile.voice`: Packages shared speech presentation code.
- `api/agent_platform/first_party_chat.py`: Propagates modality in canonical requests, fingerprints and inference scope.
- `api/agent_platform/first_party_voice.py`: Submits voice modality and returns separate speech-safe text.
- `api/agent_platform/gateway_protocol.py`: Raises structural message ceiling; retains aggregate and tool-pair checks.
- `api/agent_platform/gateway_stream.py`: Bounded OpenRouter SSE assembly and authenticated SDK streaming bridge; final tool calls/usage await validation and accounting.
- `api/agent_platform/harness.py`: Voice-specific response instructions and inference-view history compaction.
- `api/agent_platform/inference_telemetry.py`: Server-scoped modality header.
- `api/agent_platform/modular_voice.py`: Authenticated LiveKit event stream with progress, provisional text and canonical receipt.
- `api/agent_platform/openrouter_voice.py`: Voice modality, speech projection, owner-scoped readback and accepted status reconciliation.
- `api/agent_platform/progress_guard.py`: Compacts older completed tool traces without changing current turn or persisted state.
- `api/agent_platform/runtime.py`: Enables SDK streaming for voice-only non-parent inference.
- `api/agent_platform/voice_presentation.py`: Speech-only formatting, phrase segmentation and narrow social-turn preview policy.
- `api/main.py`: Routes scoped voice SSE through existing admission, validation and ledger pipeline.
- `api/tests/test_gateway_stream.py`: Offline SSE and tool-call regression contracts.
- `api/tests/test_voice_presentation.py`: Offline speech, fingerprint, incremental phrase and history compaction tests.
- `api/voice_worker.py`: Continuous LiveKit transcripts, queued turns, progress acknowledgments and interruptible streaming speech.
- `web/companion.js`: Voice transcript, progress and provisional answer event forwarding.
- `web/frontend/src/openrouter-voice.js`: Polls accepted receipts and avoids replay of uncertain requests.
- `docs/codebase/FILE_INDEX.md`: Indexes added source and test files.
- `api/agent_platform/CODE_MAP.md`: Documents new voice modules.
- `api/tests/README.md`: Indexes new tests.
- `docs/codebase/IMPLEMENTATION.md`: Documents current architecture and release limits.

All changes are on the voice feature branch; the full integration, client builds, provider compatibility, deployment, latency and real-device tests are not yet verified. The LiveKit path supports narrow provisional social speech; other answers wait for the canonical receipt. Existing OpenRouter utterance and native WebRTC paths remain compatibility transports. No production quota or credential changes.

## 2026-11-29 — Acceptance lab V2

- `web/frontend/src/admin.jsx`: Extend the existing authenticated acceptance lab with independent upload fixtures, native artifact checks, automatic capability selection, model routing and Jev shadow receipts, and recovered ledger verification.

Acceptance lab V2: 30 families × 200 = 6,000 cases. First batch defaults to one per category. Adds independent randomized text/CSV/PDF/DOCX/XLSX/ZIP uploads, exact secret readback with inspect_attachment, automatic Python and text artifact fixtures, native PDF/DOCX/PPTX and four-format artifact pack checks (authenticated download SHA-256 plus native structural receipts), reasoning/authoring route tier and actual gateway model receipts, and Jev shadow candidate plus metered decision receipt checks. No applied Jev claim, cross-document semantic or visual quality claim, or live qualification. Uploaded fixtures are retained and count against storage; use a dedicated account. Ledger recovery verifies completed responses without resubmission.


## 2026-11-29 — Periodic sandbox maintenance and capacity configuration

- `api/agent_platform/computer_admission.py`: Extract original-scope reconciliation for trusted maintenance, report bounded claim/confirmation counts, and support operator-configured capacity ceilings with provider headroom. No automatic provider quota discovery or increased default.
- `api/agent_platform/native_workflows.py`: Register two-minute Hatchet maintenance task, call dedicated authenticated API endpoint, reconcile at most four stale known IDs per invocation, reject user-selected IDs. Existing signed destruction receipts remain mandatory.
- `api/agent_platform/worker.py`: Register maintenance task on the existing native durable worker alongside workflow dispatch.
- `api/tests/test_native_harness_extensions.py`: Regress capacity headroom, bounded cleanup and unauthenticated maintenance denial; actual Hatchet wake and provider recovery pending.

## 2026-11-29 — P0 shared runner coordination

- `apps/sandbox_runner/coordination.mjs`: PostgreSQL-backed nonce uniqueness and persistent scoped operation claims with token-fenced completion; exact-scope destruction receipts. Unknown execution is not reclaimed for more execution. Only destruction may take over stale claims. Dedicated least-privilege coordination database required. No production connection or replica changes in this PR.
- `apps/sandbox_runner/server.mjs`: Apply shared nonce and lifecycle coordination when configured; fail closed on configured database outage; expose coordination mode in health. Authenticate and verify original VM scope before claims. Preserve single-process mode for current single replica.
- `apps/sandbox_runner/server_ready.mjs`: Preserve actual signed confirmed cleanup or known allocation ID on readiness failure.
- `apps/sandbox_runner/package.json`: Pin postgres client and include coordination syntax check.
- `apps/sandbox_runner/package-lock.json`: Lock the PostgreSQL client dependency.
- `apps/sandbox_runner/scope.test.mjs`: Exercise independent database clients, replay across restart, exclusion, scope isolation, ambiguous operation and stale-token rejection using disposable PostgreSQL.
- `.github/workflows/scoped-sandbox-runner.yml`: Provision disposable PostgreSQL and install pinned dependencies for coordination regression. Live qualification pending.
- `docs/codebase/FILE_INDEX.md`, `docs/codebase/IMPLEMENTATION.md`, `apps/sandbox_runner/README.md`, `CODEBASE.md`: Document new coordination mode and remaining limitations.


## 2026-11-29 — P2 integration on React V3

- `api/agent_platform/first_party_chat.py`: Advertise automatic ordinary tool support explicitly so mixed-version clients do not send an unsupported request field.
- `web/frontend/src/workspace-controller.js`: Request automatic compute and media on advertised ledger-backed streaming turns, retaining separate scheduling authority and older backend compatibility.
- `web/frontend/src/PersonalTemplate.jsx`: Remove manual ordinary tool prerequisites only when the API advertises automatic support; keep scheduled work consent.
- `web/frontend/tests/native-routing.spec.js`: Assert automatic request field, absence of manual compute/media grants and continued real progress events.
- `docs/codebase/FILE_INDEX.md`: Document React integration and compatibility.
- `docs/codebase/IMPLEMENTATION.md`: Preserve React V3 and immutable editor metadata during merge.


## 2026-11-29 — P2 Jev shared OpenRouter credential

- `api/agent_platform/decision_routing.py`: Reuse OPENROUTER_API_KEY and the existing production non-resetting key ceiling; preserve staging paid-test restrictions, pacing, runtime admission and origin-correlated ledger/trace accounting. Normalize native Decisions token fields without fabricating cost.
- `api/main.py`: Pass existing provider pacer to the private Decisions adapter.
- `api/tests/test_decision_routing.py`: Test shared key, production/staging ceilings, denial before paid dispatch and usage normalization.
- `docs/codebase/FILE_INDEX.md`: Update navigation.
- `docs/codebase/IMPLEMENTATION.md`: Document shared credential and remaining qualification.
- `api/agent_platform/README.md`: Record shared provider configuration.
- `api/agent_platform/CODE_MAP.md`: Record shared credential path.


## 2026-11-29 — P2 structural quality receipts and evidence integrity

- `api/agent_platform/artifact_formats.py`: Inspect trusted native renderer output for actual structural metrics and explicit quality requirements; keep visual and semantic verification separate.
- `api/agent_platform/artifacts.py`: Reject unmet explicit native quality requirements before publication; return structural evidence after readback.
- `api/agent_platform/first_party_chat.py`: Expose current-run native quality receipts in final response.
- `api/agent_platform/evaluation.py`: Exclude an entire model/tier profile when observed cost or latency is missing; omit zero-success profiles.
- `api/agent_platform/adaptive_routing.py`: Keep explicit tool-use paths conservative.
- `api/agent_platform/runtime.py`: Preflight only eligible reviewed candidates.
- `api/agent_platform/harness.py`: Use quality warnings and suppress visual review after vision denial.
- `api/tests/test_shared_artifacts.py`: Check explicit structural requirements and quality boundaries.
- `api/tests/test_native_harness_extensions.py`: Test missing-cost exclusion.
- `docs/codebase/FILE_INDEX.md`: Update path descriptions.
- `docs/codebase/IMPLEMENTATION.md`: Document receipt and validation limits.


## 2026-11-29 — P2 performance-informed routing and local decision prototype

- `api/agent_platform/adaptive_routing.py`: Consume operator-reviewed benchmark aggregates only; filter by approved models, minimum sample count and conservative quality floor before cost/latency ranking.
- `api/agent_platform/evaluation.py`: Aggregate independent benchmark verdicts, observed cost per success, p95 latency and Wilson quality bound; exclude heuristic smoke results.
- `api/agent_platform/decision_routing.py`: Add small offline local classifier with typed abstention; no training on production data or live control.
- `api/agent_platform/first_party_chat.py`: Avoid treating merely bound ordinary capabilities as explicit tool intent for fast routing.
- `api/agent_platform/runtime.py`: Require catalog preflight for reviewed benchmark candidates.
- `api/tests/test_decision_routing.py`: Test local classifier abstention and eligibility.
- `api/tests/test_native_harness_extensions.py`: Test independent benchmark aggregation and candidate approval.
- `docs/codebase/FILE_INDEX.md`: Update source descriptions.
- `docs/codebase/IMPLEMENTATION.md`: Document calibration boundary.
- `api/agent_platform/README.md`: Update provider integration status.

Live benchmark profiles, actual local-model quality, provider configuration and promotion remain outstanding.


## 2026-11-29 — P2 skill schema import repair

- `api/agent_platform/decision_routing.py`: Resolve Literal at module scope so LangChain can build the skill schema in chat and workflow graphs.

## 2026-11-29 — P2 private decision transport

- `api/agent_platform/decision_routing.py`: Add bounded descriptor-only shadow decision transport and private gateway with dedicated non-resetting provider key cap, trusted correlation, persistent metering and abstention.
- `api/main.py`: Route authenticated private decision protocol to its distinct bounded handler.
- `api/agent_platform/inference_telemetry.py`: Correlate decision inference separately.
- `api/agent_platform/first_party_chat.py`: Record advisory decision results without using them to widen authority or select execution.
- `api/tests/test_decision_routing.py`: Check descriptor minimization, metered transport receipt and durable exclusion.
- `docs/codebase/FILE_INDEX.md`: Update navigation.
- `docs/codebase/IMPLEMENTATION.md`: Document rollout limits.
- `api/agent_platform/CODE_MAP.md`: Update decision mapping.

Dedicated key provisioning, live provider qualification and calibration on held-out tasks remain outstanding.


## 2026-11-29 — P2 same-run visual review

- `api/agent_platform/computer_artifacts.py`: Scope rendered-image inspection to the current owner/run, verify exported bytes, and call the existing metered media vision path without publishing previews.
- `api/agent_platform/harness.py`: Bind visual review only when both computer and vision capability exist; instruct bounded correction before publication.
- `api/tests/test_native_harness_extensions.py`: Assert owner and run isolation for visual review.
- `docs/codebase/FILE_INDEX.md`: Update navigation.
- `docs/codebase/IMPLEMENTATION.md`: Document review boundaries.
- `api/agent_platform/CODE_MAP.md`: Record visual review tool.

Rendering availability, live provider execution and comprehensive visual review remain unverified.


## 2026-11-29 — P2 structured professional authoring and formula checks

- `api/agent_platform/artifact_formats.py`: Add structured PDF/DOCX sections and true tables, styled PDF pages, editable Word headings, widescreen PPTX with native charts, formatted spreadsheet columns, and independent declared-value checks for bounded local arithmetic/SUM. No arbitrary code evaluation; no visual or semantic quality guarantee.
- `api/agent_platform/artifacts.py`: Expose richer native document and workbook schemas, fixed safe diagnostics, preserve storage and authority.
- `api/agent_platform/decision_routing.py`: Update reviewed procedural guidance to match the native authoring schemas.
- `api/tests/test_shared_artifacts.py`: Test native structure, chart, aspect ratio, number formats and formula-value mismatch.
- `docs/codebase/FILE_INDEX.md`: Update source descriptions.
- `docs/codebase/IMPLEMENTATION.md`: Document verification boundaries.
- `api/agent_platform/README.md`: Explain professional schema and limits.


## 2026-11-29 — P2 automatic capabilities, decision interface and authoring guidance

- `api/agent_platform/first_party_chat.py`: Bind optional isolated compute and media for explicitly automatic first-party requests; no VM or media call until use. Preserve durable request fingerprints, live authority, provider budgets and old client behavior. Voice and scheduled authority remain separate.
- `web/app.js`: Request automatic ordinary tools on ledger-backed streaming turns; hide redundant manual computer/media controls. Scheduling keeps its separate explicit grant.
- `api/agent_platform/adaptive_routing.py`: Prefer an approved configured builder for recognized explicit artifact tasks; preserve attachment and durable rules.
- `api/agent_platform/harness.py`: Expose progressive read-only authoring instructions and canonical-data/quality guidance through the existing tool surface.
- `api/agent_platform/decision_routing.py`: Extend existing typed System One policy with injected metered transport shadow interface, labeled calibration summary and reviewed skill instructions. No live decision transport or automatic control is enabled.
- `api/tests/test_decision_routing.py`: Cover shadow interface, calibration and fixed skill content.
- `api/tests/test_first_party_request_ledger.py`: Bind automatic selection to request fingerprint.
- `api/tests/test_native_harness_extensions.py`: Test approved authoring route and conservative fallback.
- `docs/codebase/FILE_INDEX.md`: Update descriptions.
- `docs/codebase/IMPLEMENTATION.md`: Describe phase boundaries.
- `api/agent_platform/README.md`: Record new capability and decision contracts.

No production rollout or live Jev/model comparison is established by this slice.



## 2026-11-29 — V3 retired entrypoint regression correction

- `web/tests/test_fastapi_web.py`: Assert HTTP 404 for both intentionally deleted legacy entrypoints and internal workspace service source paths; retain successful requests for supported static assets, compiled React pages, and existing proxy/security tests. The previous Web CI reported 43 passing tests and one stale `/app.js` HTTP 200 expectation. Fresh CI required; no application routing or Android code changed.

## 2026-11-29 — V3 shared React state and legacy chat entrypoint retirement

- `web/frontend/src/runtime.jsx`: Add immutable workspace snapshots, SSR-safe subscription, controlled draft and explicit capability consent actions. No credentials persisted or authority inferred from UI.
- `web/frontend/src/PersonalTemplate.jsx`: React owns native messages, file chips, history, composer, tool consent, approvals, profile menu, sidebar, runtime state, theme, and request status. Retain safe Markdown renderer and existing control IDs.
- `web/frontend/src/workspace-controller.js`: Lifecycle-started request orchestration service with existing first-party and compatibility routing, streaming, bounded recovery, cancellation, approval contracts, and workflow polling. Cleanup removes registered listeners, resize observer and timers. Browser focus, measurements and voice/Mesh bridges remain.
- `web/app.js`: Delete superseded imperative chat entrypoint after UI/state migration.
- `web/frontend/src/pages.jsx`: Start and stop the workspace service from React effect; retain independently qualified voice and Mesh adapters.
- `web/mesh.js`: Share controlled draft and busy/attachment state, isolate ephemeral direct-model transcript, publish welcome state; no change to execution authority.
- `web/dictation.js`: Publish dictated text to the same controlled draft without mutating textarea state.
- `web/main.py`: Remove superseded static chat entrypoint; leave demo chat and native API proxy routing intact.
- `web/server.mjs`: Remove equivalent development static route.
- `.github/workflows/web.yml`: Preserve governed frontend boundary, syntax and endpoint checks against new request service and require absence of both old entrypoints.
- `.github/workflows/ai-mesh.yml`: Preserve regression triggers for the replacement controller and shared store.
- `CODEBASE.md`: Link active workspace request service.
- `web/CODE_MAP.md`: Remove old script and point to active service.
- `web/frontend/src/README.md`: Inventory shared state and request service.
- `docs/codebase/FILE_INDEX.md`: Replace retired script with tracked service and update runtime description.
- `docs/codebase/IMPLEMENTATION.md`: Record implemented ownership boundary and remaining compatibility qualification.

Verification: integrated pre-shared-store commit c48bf0a passed Web, API, core, documentation, MCP security, Mesh and Android benchmark CI. New shared-state and entrypoint retirement changes require fresh CI. Android APK qualification, direct-model/voice adapter migration, offline push deployment configuration and authenticated live acceptance remain separate.

## 2026-11-29 — Retire duplicate account controller

- `web/account.js`: Remove superseded imperative account script after React account lifecycle migration.
- `web/main.py`: Remove legacy account script from production static route allowlist.
- `web/server.mjs`: Remove matching development static route.
- `web/tests/test_admin_protection.py`: Preserve exact admin return-path allowlist regression against active React account controller.
- `web/CODE_MAP.md`: Remove deleted controller from web navigation inventory.
- `web/frontend/src/README.md`: Identify React account owner.
- `docs/codebase/FILE_INDEX.md`: Remove retired file and preserve current production inventory.
- `docs/codebase/IMPLEMENTATION.md`: Document account retirement and outstanding chat/voice adapter boundaries.

Verification: code retirement and tests updated; CI and live account qualification pending.

## 2026-11-29 — P0 stale sandbox recovery

- `api/agent_platform/computer_admission.py`: Atomic stale allocation claim across concurrent reconcilers using PostgreSQL SKIP LOCKED, one row per invocation, original trusted scope reconstruction, and timestamp-fenced destruction receipt. Old reserved/active rows become uncertain rather than free capacity; unknown IDs are resolved only by the owner-scoped inventory path. Global pressure may reclaim stale known IDs. Failed or ambiguous destruction retains its hold; retry after cooldown. No additional provider privilege or scheduler.
- `api/agent_platform/computer_run.py`: Select internal global recovery on global admission pressure; retain bounded reconciliation and backpressure, no retry of ambiguous allocations.
- `api/tests/test_shared_artifacts_postgres.py`: Disposable-schema integration regression for overlapping claims, original-owner scope, fresh rows, unknown IDs and unconfirmed destruction; simulated provider, CI pending.
- `api/tests/test_native_harness_extensions.py`: Assert global pressure selects global recovery rather than owner-only maintenance.
- `docs/codebase/IMPLEMENTATION.md`, `docs/codebase/FILE_INDEX.md`, `api/agent_platform/CODE_MAP.md`, `apps/sandbox_runner/README.md`: Document recovery boundaries and remaining runner coordination work.

## 2026-11-29 — P0 bounded sandbox capacity backpressure

- `api/agent_platform/computer_run.py`: Wait at most 30 seconds (within the existing run deadline) on definitive pre-allocation capacity rejection with jittered retries of the existing atomic reservation, one stale-reconciliation attempt and fresh authority checks. Outstanding-only exposure can recover; cumulative spend ceilings, duplicate IDs and ambiguous allocation/tool outcomes are not replayed. No new queue or provider limit change.
- `api/tests/test_native_harness_extensions.py`: Add offline regressions for capacity release, deadline, cumulative exposure rejection, duplicate reservation protection and revoked authority while waiting. Source candidate; CI and live load validation pending.
- `docs/codebase/IMPLEMENTATION.md`, `docs/codebase/FILE_INDEX.md`, `api/agent_platform/CODE_MAP.md`, `apps/sandbox_runner/README.md`: Document the bounded in-request wait, retained single-runner restriction and remaining durable dispatch work.

## 2026-11-29 — V3 React transcript ownership and attachment isolation

- `web/frontend/src/PersonalTemplate.jsx`: Native transcript rows, streaming text, safe Markdown, evidence and recovery controls, restored artifacts and native attachment chips are React-owned. Use stable external-store server snapshots and a separate AI Mesh surface. Execution progress is attached to a row rather than a separately mounted DOM root.
- `web/app.js`: Replace native transcript DOM construction, pending reply mutation, archive restoration, copy actions, artifact cards and recovery UI with immutable row operations. Keep existing authorized transport, cancellation and request-ledger logic. Native attachment list is published as React state rather than imperatively constructed. The controller still owns network orchestration and remaining composer/session controls.
- `web/mesh.js`: Give the legacy direct-model renderer its own message surface and keep it isolated from React native transcript ownership; no changes to model authority or paid requests.
- `web/frontend/tests/native-routing.spec.js`: Cover conversation switching, clearing native artifacts and opening a clean new conversation. Existing archive, SSE, cancellation and auth regressions remain.

Integration: preserve concurrent develop graph limits, per-file artifact repair, renderer and related regression changes. CI and production acceptance pending.

## 2026-11-29 — V3 React ownership P0/P1: shared request transport and account lifecycle

- `web/frontend/src/runtime.jsx`: Centralize same-origin JSON request transport, typed API errors, native versus legacy CSRF selection, abort handling and explicit pre-authentication exception. Never auto-retry mutations.
- `web/app.js`: Delegate JSON transport and error classification to the shared module. Retain the current chat orchestration, SSE, request ledger recovery and voice contracts.
- `web/frontend/src/AccountTemplate.jsx`: React owns session loading, login/signup modes, Google challenge lifecycle, existing-account migration proof, recovery, profile and logout; a synchronous mutation lock prevents double submission. Google SDK may mutate only its ref-bound button host. Account-only capability and notification requests wait until profile confirmation. Sensitive inputs are cleared on submit; no new stored credentials or authorization.
- `web/frontend/src/pages.jsx`: Remove the dynamic import of the old account controller. The legacy source remains tracked during transition but does not initialize on the React account route.
- `web/frontend/src/PersonalTemplate.jsx`: Supply a stable server-side external-store snapshot for conversation navigation, correcting the observed V3 prerender error.
- `web/frontend/tests/native-routing.spec.js`: Add account profile readback, native-only CSRF and session-connectivity regression fixtures. Retain existing login, recovery, archive and chat tests.

Verification: committed changes pending fresh integration CI. No new state-library dependency or lockfile change; React state and external-store primitives provide the initial shared contract. Chat orchestration, other imperative workspace adapters, and physical removal of unused legacy account source remain outstanding. No production deployment or Android work in this batch.

## 2026-11-29 — Live multi-artifact partial-delivery follow-up

- `api/agent_platform/execution_contract.py`: Separate production graph superstep overhead from the existing 48 model-call ceiling.
- `api/agent_platform/first_party_chat.py`: Use common production graph overhead budget.
- `api/agent_platform/workspace_bridge.py`: Use common production graph overhead budget.
- `api/agent_platform/personal_bridge.py`: Use common production graph overhead budget.
- `api/agent_platform/native_workflows.py`: Use common production graph overhead budget.
- `api/agent_platform/progress_guard.py`: Align production progress guards with existing model-call ceilings; retain repeated-action checks.
- `api/agent_platform/harness.py`: Reuse shared model-call ceiling and encourage independent batched artifact publication.
- `api/agent_platform/artifact_formats.py`: Compare finite workbook floats at Excel decimal precision and recognize empty strings as blank cells.
- `api/agent_platform/artifacts.py`: Scope renderer repair attempts to filenames and report fixed safe validation reasons.
- `api/tests/test_shared_artifacts.py`: Test precision, blanks and independent renderer repair limits.
- `api/tests/test_progress_guard.py`: Exercise production graph overhead and model bounds.
- `docs/codebase/FILE_INDEX.md`: Update source navigation.
- `docs/codebase/IMPLEMENTATION.md`: Document live partial evidence and repair boundaries.


## 2026-11-29 — Execution method evidence, research provenance and context projection

- `api/agent_platform/execution_contract.py`: Define narrow explicit execution-method obligations and parse actual source receipts.
- `api/agent_platform/runtime.py`: Mark missing explicit nonresearch execution methods incomplete and report root research evidence.
- `api/agent_platform/first_party_chat.py`: Reconcile web retrieval against callback and checkpoint evidence, not model prose.
- `api/agent_platform/tool_outcomes.py`: Recognize actual failed web envelopes.
- `api/agent_platform/run_telemetry.py`: Count deduplicated source identifiers without exporting URLs or source text.
- `api/agent_platform/harness.py`: Install inference-only exact duplicate research compaction.
- `api/agent_platform/progress_guard.py`: Preserve first source copy and tool message IDs, compress only identical large web results in the model view.
- `api/agent_platform/personal_bridge.py`: Recover checkpoint evidence after typed provider failure, not only quota rejection.
- `api/agent_platform/native_workflows.py`: Persist classified provider-unavailable reason without replaying uncertain phase effects.
- `api/agent_platform/adaptive_routing.py`: Keep the post-fallback model selection sticky.
- `api/tests/test_progress_guard.py`: Test explicit compute requirements, error classification, source counting and nonmutating compaction.
- `docs/codebase/FILE_INDEX.md`: Update navigation descriptions.
- `docs/codebase/IMPLEMENTATION.md`: Document bounded evidence and optimization.

## 2026-11-29 — Cross-capability timeout recovery and reservation reconciliation

- `api/agent_platform/adaptive_routing.py`: One alternate authorized model invocation after a classified transient provider failure; no tool replay.
- `api/agent_platform/harness.py`: Avoid stacked retry middleware; preserve source uncertainty across rewrites.
- `api/agent_platform/runtime.py`: Classify exhausted provider and gateway failures for exact-turn partial recovery.
- `api/agent_platform/workspace_bridge.py`: Recover bounded timeout/provider failures from exact persisted workspace turn.
- `api/agent_platform/first_party_chat.py`: Include artifact capability in routing and report observed provider ledger subtotal, not settled total.
- `api/agent_platform/computer_run.py`: Track reservation attempt separately from remote allocation; reconcile undispatched reservation on cleanup.
- `api/agent_platform/computer_admission.py`: Release only owner/run-scoped reserved rows with no VM identifier when transport was never dispatched; preserve ambiguous remote allocations.
- `api/tests/test_native_harness_extensions.py`: Exercise one alternate-model retry and undispatched reservation timeout cleanup.
- `docs/codebase/FILE_INDEX.md`: Update changed path descriptions.
- `docs/codebase/IMPLEMENTATION.md`: Document retry and reservation boundaries.

## 2026-11-29 — Native PDF and XLSX reliability

- `api/agent_platform/artifact_formats.py`: Embed available Unicode font, reject uncovered glyphs, accept longer bounded document blocks, validate local arithmetic and SUM dependency cycles.
- `api/agent_platform/artifacts.py`: Distinguish unsupported glyphs from invalid specification with safe codes; advertise supported local arithmetic.
- `api/Dockerfile`: Install DejaVu fonts for native PDF output in the API image.
- `api/Dockerfile.staging`: Install DejaVu fonts in the agent-enabled image.
- `api/tests/test_shared_artifacts.py`: Cover typography, longer blocks, local arithmetic, invalid expressions and circular dependencies.
- `api/agent_platform/README.md`, `docs/codebase/IMPLEMENTATION.md`, `docs/codebase/FILE_INDEX.md`, `docs/codebase/CHANGES.md`: Document implementation and remaining limits. Complex-script shaping, semantic document verification, formula recalculation and production tests remain outstanding.

## 2026-11-29 — Explicit artifact delivery and native callback receipts

- `api/agent_platform/execution_contract.py`: Conservative explicit named-output and direct-format requirements; compare only verified current-run artifacts.
- `api/agent_platform/first_party_chat.py`: Bounded owner/run-scoped readback; structured artifact_delivery evidence and incomplete status when explicit outputs are missing.
- `api/agent_platform/run_telemetry.py`: Preserve missing-artifact termination code and actual ToolMessage receipts within native LangGraph Command updates.
- `api/tests/test_first_party_agent_stream.py`: Cover explicit deliverable requirements.
- `api/tests/test_progress_guard.py`: Cover native Command callback receipts.
- `api/agent_platform/README.md`, `docs/codebase/IMPLEMENTATION.md`, `docs/codebase/FILE_INDEX.md`, `docs/codebase/CHANGES.md`: Describe the implementation and boundaries. General semantic verification and production qualification remain outstanding.

## 2026-11-29 — P0 inference recovery and artifact orchestration, first slice

- `api/agent_platform/personal_bridge.py`: Classify known OpenAI-compatible timeout wrappers without using untrusted exception text.
- `api/agent_platform/first_party_chat.py`: Map exhausted provider failures to incomplete exact-turn checkpoint recovery when readback succeeds.
- `api/agent_platform/harness.py`: One bounded supervisor inference retry, no tool replay; direct independent artifact publication and distinguish QuickJS from actual computer execution.
- `api/agent_platform/run_telemetry.py`: Preserve inference termination codes and classify native artifact callbacks separately.
- `api/tests/test_first_party_agent_stream.py`: Regression tests for timeout checkpoint recovery and bounded model retry; no live provider calls.
- `api/agent_platform/README.md`, `docs/codebase/IMPLEMENTATION.md`, `docs/codebase/FILE_INDEX.md`, `docs/codebase/CHANGES.md`: Document recovery scope and affected paths. Production verification remains outstanding.

## 2026-11-29 — V3 web presentation ownership, notifications, account and operations

- `web/frontend/src/PersonalTemplate.jsx`: React owns execution progress snapshots and sidebar conversation list presentation using external-store adapters. Existing authorized request, voice, and approval controllers are retained; full controller migration remains separate.
- `web/app.js`: Remove imperative progress/sidebar markup creation and publish immutable state to the React components; existing request admission and cancellation remain authoritative.
- `api/requirements.txt`: Add server-side Web Push client.
- `api/agent_platform/first_party_chat.py`: Add encrypted owner-bound push subscription storage, bounded browser registration and revocation, strict vendor endpoint validation, and per-transition dispatch deduplication. No model or conversation contents in push payloads. VAPID and schema readiness must be verified.
- `api/agent_platform/native_workflows.py`: Publish opt-in generic notifications after persisted terminal workflow state, without altering workflow result if delivery fails.
- `api/agent_platform/personal_wake.py`: Publish opt-in terminal scheduled goal updates through the same notification adapter; no extra worker.
- `web/main.py`: Serve a notification-only service worker, no cache of authenticated responses, preserve existing proxy access controls.
- `web/frontend/src/AccountTemplate.jsx`: Add live capability configuration readback, browser notification permission/registration/revocation, and links to memory, file, and activity management. No change to runtime permissions.
- `web/frontend/src/admin.jsx`: Add filtering, sorting and pagination for returned operational records, deep-linked navigation and opt-in read-only periodic refresh.
- `web/frontend/src/admin.css`: Responsive table/filter/refresh controls, keyboard-visible sorting.
- `web/frontend/src/workspace-center.css`: Responsive account capability/status panels.
- `web/frontend/src/HomeTemplate.jsx`: Honor saved appearance and display authenticated account avatar/fallback.
- `web/frontend/index.html`: Apply the saved appearance before the homepage React mount.
- `web/frontend/app.html`: Apply the saved appearance before the workspace React mount.
- `web/frontend/account.html`: Apply the saved appearance before the settings React mount.
- `api/tests/test_first_party_agent_stream.py`: Check reviewed push endpoint allowlist and reject unsafe destinations.

Verification: source changes committed; integrated CI, live database migration, VAPID configuration, real closed-browser delivery, full visual checks and device qualification pending. Browser push is best effort and Activity Center retains recorded outcomes. No raw user data is exported. No claim of full React controller migration or complete mobile parity.

## 2026-11-29 — V3 structured editors, revisions, navigation and Android repair

- `api/agent_platform/first_party_chat.py`: Add optional editor metadata columns to the existing artifact schema through bounded startup preparation; no role escalation.
- `api/agent_platform/artifacts.py`: Seal retained document specifications with AES-GCM, separate purpose-specific AAD bound to owner, artifact identity and digest; persist editor metadata only after file integrity readback. Existing binaries without retained source are not retrospectively editable.
- `api/agent_platform/artifact_http.py`: Add owner-scoped source retrieval and bounded revision creation. Re-render supported PDF/DOCX/XLSX/PPTX source or UTF-8 text into a distinct file, verify bytes and link to parent. Preserve original artifact. Inventory projects metadata without reading ciphertext. Older deployments may lack the additive editor schema.
- `api/tests/test_shared_artifacts.py`: Assert encrypted source isolation by owner, ID and digest; validate actual rendered binary formats.
- `web/main.py`: Bound revision proxy body and return branded HTML 404 for browser navigation, retaining JSON errors for API/asset requests.
- `web/frontend/src/NativeMcpCenter.jsx`: Introduce structured paragraph, spreadsheet-cell/formula and slide editors; preserve source and publish immutable linked revisions. No arbitrary binary parser or layout-preserving editor for externally uploaded files.
- `web/frontend/src/workspace-center.css`: Style document editing fields, bounded grid and responsive slides in existing theme.
- `web/frontend/tests/native-routing.spec.js`: Exercise source-backed document editing, authenticated revision request, original retention and parent linkage.
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`: Expose existing file transfer methods and class publicly for Kotlin interop after APK and benchmark compilation reported unresolved references. Fresh Android CI required.

Verification: regression fixtures added; CI, production schema and live UI acceptance pending. Querypedia reader remediation is tracked separately in AaryanK/querypedia PR #2. Full React ownership, offline push notifications, complete administration and settings redesign, arbitrary existing Office/PDF editing, and native device parity remain outstanding.

## 2026-11-29 — V3 binary source revisions and Android compilation correction

- `api/agent_platform/artifact_http.py`: Owner-authorized editor source retrieval and immutable revision publication, bounded request size, original readback and new digest checks; list lineage metadata when available. Linkage failures remain explicit.
- `api/agent_platform/artifacts.py`: Encrypt structured generation source and bind it to owner, artifact identity and digest; preserve revision parent metadata using existing storage.
- `web/frontend/src/workspace-center.css`: Style source-based document and spreadsheet editor controls and revision display using existing workspace tokens.
- `web/main.py`: Retain first-party proxy routing for editor/revision operations and return branded HTML for public missing pages.
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`: Close conversation history branch outside a line comment; public upload and digest-verified download methods must be visible to Kotlin. Prior APK and benchmark Kotlin compilation failed on both references. Fresh CI required.

## 2026-11-29 — V3 durable progress, scheduler metadata, native activity and file copies

- `api/agent_platform/first_party_chat.py`: Bind a 512-event sequence to an accepted owner/request ledger row, periodically persist the public projection, flush before terminal settlement and expose it on authenticated status readback. Project only the current turn's explicit Deep Agents task plan after its planning tool returns; reported plan completion is not independent verification. Commit bounded artifact integrity readback before settlement. Optional startup DDL adds progress and scheduler metadata without changing execution admission; missing storage degrades replay or schedule display, not chat.
- `api/agent_platform/migrations/20261125_first_party_request_ledger.sql`: Add the optional JSONB public progress projection to the existing ledger schema; no new worker, credential or provider.
- `api/main.py`: Prepare additive execution metadata independently of voice at API startup with bounded attempts.
- `api/agent_platform/native_workflows.py`: Expose bounded phase plans and the first scheduler target after confirmed submission, preserving plan digest, phase receipt integrity, and ownership. Intermediate phases run within the worker rather than separately timed wakes.
- `api/agent_platform/personal_goal_tools.py`: Persist the actual acknowledged recurring wake timestamps after all schedule submissions; if optional metadata is unavailable the previous authorized scheduling path is unchanged.
- `api/tests/test_first_party_agent_stream.py`: Assert bounded sequence projection, exclusion of streamed text and historical plan, explicit current plan, and next wake target from stored schedule only.
- `web/app.js`: Replay status metadata without another chat POST, track one request ID per browser tab, expose manual status/dismiss controls, display reported plan and terminal integrity receipts, and notify visible signed-in clients when observed workflow/goal states change. Polling is not OS push and does not guarantee offline delivery.
- `web/frontend/src/NativeGoals.jsx`: Show recorded wake targets, phase plans and acceptance receipts; request scheduler resume only with explicit confirmation through the existing owner-checked route. No inferred scheduler times.
- `web/frontend/src/NativeMcpCenter.jsx`: Preview bounded raster images through revoked object URLs and inert text; edit a small complete text file and publish a separate user-uploaded copy with CSRF and digest receipt checks. Original bytes are unchanged. No binary Office/PDF editor or stored parent-version relationship yet.
- `web/frontend/tests/native-routing.spec.js`: Assert explicit task plan in streamed progress and refresh recovery from accepted ledger events without resubmission.
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`: Forward public tool, plan and artifact event envelopes on the existing authenticated stream and normalize the malformed MIME character class; no new execution authority.
- `android/app/src/main/java/xyz/dragonzpyder/android/AgentRequestViewModel.java`: Retain a bounded activity list and current reported task plan across Activity recreation, show observed artifact integrity and event-relative elapsed time.
- `android/app/src/main/java/xyz/dragonzpyder/android/MainActivity.java`: Bind request activity to native chat presentation without modifying native voice or cancellation.
- `android/app/src/main/java/xyz/dragonzpyder/android/NativeChatView.kt`: Render the native execution activity card within the current Compose workspace.

CI and production/device verification pending. Schema provisioning may require the existing migration owner if the runtime role cannot alter tables. Event storage is bounded and best-effort; older requests and offline notifications are not backfilled. Full React ownership, binary editors, persistent artifact version lineage, and remaining settings/admin/Querypedia audit issues are not complete.

## 2026-11-29 — V3 live execution and Library lifecycle

- `api/agent_platform/first_party_chat.py`: Project bounded tool dispatch/result events from the exact current human turn, without arguments or tool contents; observe authenticated owner/run-scoped ready artifacts through readback and reconcile late outputs before the terminal stream event. The observer is best-effort and is cancelled at task completion. A returned tool is not evidence of objective success; stream events are not yet durably replayable.
- `api/agent_platform/artifact_http.py`: Include the database creation timestamp in the authenticated paginated file inventory. Existing owner boundary and artifact download integrity checks remain unchanged.
- `web/app.js`: Present elapsed time, detected requested formats, live tool outcomes and deduplicated downloadable artifact cards; separate integrity verification from objective success. Display reported routing tier rather than guessing a model. Poll the accepted request ledger for at most 30 seconds after stream interruption, without resubmission.
- `web/ui-v1.css`: Style responsive execution evidence, file checklist and activity rows using existing theme conventions.
- `web/frontend/src/NativeMcpCenter.jsx`: Follow server pagination with a bounded offset, deduplicate file IDs, sort by actual timestamps, and allow owner-scoped text/code preview with digest validation where available. Preview content is rendered as inert text, not HTML; document editing and binary previews are not included.
- `web/frontend/src/NativeGoals.jsx`: Refresh visible workflow details and goal listings periodically; retain authoritative state and do not infer wake times.
- `api/tests/test_first_party_agent_stream.py`: Test current-turn tool lifecycle events, error status and non-disclosure of historical calls or private arguments and results.
- `web/frontend/tests/native-routing.spec.js`: Test SSE-driven progress and verified artifact deduplication, including an unconfirmed requested format on incomplete execution.

Verification: source changes and regression fixtures committed; CI and production acceptance pending. Persisted event replay, complete workflow wake notifications, editing, full React migration, Android parity and remaining V3 audit findings are separate outstanding work.

## 2026-11-29 — Frontend V3 remediation and CI correction (PR #212 follow-up)

- `api/agent_platform/first_party_chat.py`: Return the originating conversation title for scheduled goals through an owner-scoped left join; preserve authorization and existing goal state, and avoid inventing objectives for legacy goals. API CI passed for PR #212; production goal readback remains unverified.
- `web/account.js`: Distinguish missing sessions from connectivity failures, redirect unauthenticated account visits to login, and label imported identities. Existing session and CSRF boundaries remain unchanged.
- `web/frontend/src/AccountTemplate.jsx`: Render session-check progress before the sign-in form, retain the account controller's DOM hooks, and stack service actions on narrow screens.
- `web/frontend/src/HomeTemplate.jsx`: Preserve explicit heading word boundaries, group status and model labels with responsive spacing, and contain decorative card overflow. P1 browser regression passed in the previous run.
- `web/frontend/src/NativeGoals.jsx`: Prefer meaningful objective/title or owner-scoped conversation context, omit raw identifier placeholders, and describe unverified execution without claiming success. Preserve server receipts and cancellation semantics.
- `web/frontend/src/NativeMcpCenter.jsx`: Paginate the existing owner-scoped artifact list, add newest-first sorting where timestamps are available, and link to the existing memory panel. No new artifact persistence or authority is introduced.
- `web/frontend/src/PersonalTemplate.jsx`: Use a neutral initial avatar icon, remove an unanchored welcome arrow, clarify cancellation, and expose the existing memory panel for dialog navigation.
- `web/frontend/src/workspace-center.css`: Constrain library controls and long names using the existing workspace theme tokens and responsive layout.
- `web/frontend/tests/native-routing.spec.js`: Preserve two-goal regression coverage for P5 and scope Details and Cancel actions to the named goal row. Keep P1 wrapping assertions and the existing no-legacy-execution checks; rerun Linux and Windows Chromium suites. Prior results were 42/43 on each platform; follow-up CI and live visual verification are pending.

## 2026-11-29 — Acceptance recovery

- `api/agent_platform/computer.py`: Accept confirmed cleanup only in authenticated signed allocation failure responses.
- `api/agent_platform/computer_run.py`: Reconcile confirmed failed-allocation destruction; preserve unknown holds and report actual bootstrap failure.
- `api/agent_platform/first_party_chat.py`: Align bounded production graph and computer deadlines; advertise configured media operations.
- `api/agent_platform/harness.py`: Explicitly require the requested execution method and truthful failure reporting.
- `api/agent_platform/personal_bridge.py`: Include bounded failed tool names in execution receipts.
- `api/agent_platform/runtime.py`: Collect failed tool names from current-turn checkpoint evidence.
- `api/main.py`: Increase production provider pacing concurrency to eight slots.
- `apps/sandbox_runner/computer_tool.py`: Defer web-only import and distinguish isolation bootstrap failure stages.
- `apps/sandbox_runner/server.mjs`: Sign confirmed failed-allocation destruction responses without weakening isolation.
- `web/frontend/src/admin.jsx`: Replace vague test prompts and verify fixture receipts and artifact readback.

- Runner: defer web-only dependency imports for offline execution, emit bounded isolation failure stage codes, and return a signed cleanup confirmation only after failed allocation destruction. API consumes that receipt to avoid an indefinite active hold; daily exposure remains reserved for reconciliation. Keep network isolation and seccomp fail-closed.
- API: eight production provider slots, bounded 300/360-second personal execution deadlines, matching computer lease deadline, failed tool names, explicit execution-method instructions, and operation-specific media advertisement. No provider credentials or approval checks removed.
- Web acceptance lab: deterministic replacement prompts, successful/failed tool requirements, exact numerical markers and authenticated artifact bytes/hash readback. Spreadsheet/media checks establish integrity/type only, not semantic correctness. Live acceptance and media provisioning remain pending.

## 2026-11-29 — Balanced acceptance batches

- `web/frontend/src/admin.jsx`: Interleave the 12 test families before taking the selected batch, preserve single-category ordering and display planned category counts before dispatch. No paid requests executed as part of this change.

## 2026-11-29 — Production admission cleanup

- `api/provider_gateway.py`: Skip process-local hourly count for authenticated agent media and voice operations in production; retain validation, concurrency and provider accounting.
- `api/agent_platform/openrouter_voice.py`: Replace production shared speech hourly count with accounting readiness; retain voice session bounds.
- `api/agent_platform/first_party_chat.py`: Remove production daily request count admission; retain staging quota and owner-scoped request ledger.
- `api/agent_platform/harness.py`: Default on existing bounded QuickJS and reviewed programmatic MCP reads in production; relax fixed run ceilings while preserving loop guards, deadlines and bounded execution. Production model/specialist/search/delegation/eval caps remain finite. No additional CI workflow. Tests and live deployment pending.
- `docs/codebase/IMPLEMENTATION.md`: Record production admission behavior and remaining dependencies.
- `api/tests/test_openrouter_voice.py`: Update voice admission regression to require two successful requests without consulting either hourly counter.

## 2026-11-29 — Operator acceptance lab

- `web/main.py`: Serve the existing compiled admin entry at `/tests` only after native administrator verification; no new privileged inference route.
- `web/frontend/src/admin.jsx`: Add a 2,400-case generated synthetic corpus, explicit paid-run confirmation, bounded browser concurrency, independent request IDs, canonical chat SSE, one ledger readback on uncertainty, per-case public evidence and JSONL export. Stop dispatch does not cancel in-flight work. No raw private reasoning, provider secrets or automatic retry. Browser/runtime tests pending.
- `docs/codebase/IMPLEMENTATION.md`, `web/frontend/src/README.md`: Describe acceptance lab boundaries and export.

## 2026-11-29 — Production agent inference admission

- `api/main.py`: Remove hourly inference-call admission for authenticated internal agent protocol in Railway production. Retain concurrency, provider pacing, parent/objective monetary reservations, existing provider ceilings, authorization and staging/non-agent quotas. No new flags. Production verification pending.
- `api/tests/test_fastapi_gateway.py`: Extend the real authenticated gateway reservation test to fail if production consults the hourly counter; preserve monetary reservation and settlement assertions.
- `docs/codebase/IMPLEMENTATION.md`: Document production admission boundary.

## 2026-11-29 — Web harness test surface

- `web/frontend/src/PersonalTemplate.jsx`: Add a native capability test disclosure, refresh, request status and cancellation controls.
- `web/app.js`: Render fixed capability test drafts based on existing Personal status, without automatic sending or consent; show blocked capabilities, refresh and reconcile the last owner-scoped ledger request, request cancellation through existing API; correct tool receipt labels and missing-result wording. Existing server authorization remains authoritative. Browser and production tests pending.
- `api/agent_platform/first_party_chat.py`: Add non-authority-bearing web search rollout signal matching harness configuration.
- `api/tests/test_first_party_chat.py`: Assert search rollout signal requires native chat. Tests not run locally.
- `docs/codebase/IMPLEMENTATION.md`, `web/frontend/src/README.md`: Document test surface and remaining coverage.

## 2026-11-28 — P0 durable workspace and accounting integrity

- `api/agent_platform/native_workflows.py`: Capture the authorized virtual workspace from the scheduling tool's injected graph state; store a bounded canonical snapshot using existing encrypted artifact storage with independent byte readback and immutable plan digest. Restore workspace into distinct phase threads; transfer snapshots of dependencies; fail closed on missing, conflicting or unverified required reads/outputs. Direct API callers cannot supply a workspace snapshot. Snapshots are owner-scoped generated JSON artifacts under separate run identities, not final deliverables. Existing plan digests remain compatible when optional fields are absent. No extra scheduler or flags.
- `api/agent_platform/tool_outcomes.py`: Classify native filesystem missing/denied receipts as failed rather than successful transport.
- `api/main.py`: Settle paid provider responses before validating response shape; log unresolved settlements and fixed admission categories with private accounting totals.
- `api/agent_platform/gateway_parent_budget.py`: Read-only parent ceiling, outstanding reservation, settled spend and unknown-hold count diagnostics. Do not release unknown holds or change approved caps.
- `api/tests/test_native_workflows_postgres.py`: Regression for chat-created virtual file -> scheduling tool -> persisted workspace snapshot -> separate phase checkpoint and exact recovery.
- `api/tests/test_native_harness_extensions.py`: Bounded workspace path/size checks and read receipt acceptance regression.
- `api/agent_platform/gateway_parent_budget.py`, `api/main.py`: On a parent ceiling rejection, reconcile up to 16 outstanding reservations against trusted gateway-owned usage rows, with at most four read-only provider generation metadata lookups; release only authoritative matching costs under atomic settlement, then retry admission once before any inference dispatch. No background polling or replay. Preserve generation identity before response-shape validation.
- `api/tests/test_gateway_parent_budget.py`: Offline tests for trusted-cost reconciliation, matching generation IDs and unresolved holds.
- Fix snapshot serialization for current string-valued FileData and legacy list-valued checkpoints; earlier CI passed the corrected workspace handoff.
- `api/agent_platform/gateway_parent_budget.py`, `api/main.py`: Derive tighter model-aware price ceilings from a five-minute trusted OpenRouter catalog; apply the same limits to the provider request and reserve conservatively against byte count. Fall back to existing broad caps when pricing is missing, malformed or includes separate non-text charges. Existing global and objective spending ceilings are unchanged.
- `api/agent_platform/first_party_chat.py`, `api/agent_platform/native_workflows.py`: Admit a stable owner/request-scoped objective budget before the foreground model call; reuse for all specialists and scheduled phases. New plans require each phase to declare a published deliverable or an exact expected answer. Require actual read/import evidence for declared inputs and durable readback for named output artifacts. Distinguish machine-checkable acceptance from semantic truth; `objective_verified` remains false absent an independent content oracle. Existing plan digests remain compatible.
- Capture original-run published artifacts alongside selected attachments; pin exact owner-scoped file identities and digests. Reject absent/ambiguous input filenames and verify receipts before advancing. Original workspace reads must precede modifications. No new flags, scheduler, database or agent framework.
- `api/agent_platform/harness.py`: Explain the actual scheduling and deliverable contract to the model.
- `api/agent_platform/first_party_chat.py`: Bind the foreground run to the stable parent budget before model dispatch.
- `api/tests/test_fastapi_gateway.py`: Assert that actual upstream provider caps match the model-aware reservation policy.
- `api/tests/test_native_workflows_postgres.py`: Exercise the real schedule persistence path with stubbed Hatchet and budget dispatch; check the origin artifact and workspace input handoff, single budget identity and restart recovery.
- Extend existing tests for shared objective identity, acceptance requirements, original-version and artifact input receipts, and provider-enforced model pricing. New revision requires CI and production qualification. Historical unknown holds without authoritative evidence remain held; semantic content accuracy is not automatically guaranteed.


## 2026-11-27 — cross-project traffic

- `web/main.py`: Expand historic and recent HTTP analytics to selected public services in both DragonZpyder and Operly; fixed project/service allowlist, no arbitrary provider targets. Overview checks history separately for each. Tests cover rejection of unknown project and private service selections. Production verification pending.
- `web/frontend/src/admin.jsx`: Project and public service selectors for traffic panels.
- `web/tests/test_admin_protection.py`: Verify rejection of unsupported project/service pairs.


## 2026-11-27 — operations overview and inventory

- `web/main.py`: Add a first-page coverage overview with independent provider checks, GitHub develop tracked-tree inventory with filtering and pagination, optional deployed commit metadata, runtime API literal gate references, bounded campaign tags and optional local MMDB country lookup. Countries are coarse estimates from Railway edge logs, no external IP lookup or raw IP response; requires separately provisioned licensed MMDB path. No data mutation or paid inference by overview. Provider metadata is best effort and not proof of health. Source inventory is not exhaustive behavioral proof. CI and live checks pending.
- `web/frontend/src/admin.jsx`: Overview, repository search, deployment SHA metadata, country/UTM distributions and discovered API gate references.
- `web/frontend/src/admin.css`: Responsive operations sidebar and bounded table presentation.
- `web/requirements.txt`: Add MaxMind DB reader dependency; no dataset downloaded by build.
- `api/main.py`: Static source literal gate inventory, runtime values projected only to on/off/unset/other; no source text or secret values.
- `web/tests/test_admin_protection.py`: Country/campaign aggregation and sensitive input suppression tests.
- `api/tests/test_usage_audit.py`: Source gate classification and secret exclusion tests.


## 2026-11-27 — runtime configuration console

- `api/main.py`: Restricted service-bearer runtime gate and dependency presence report; no secret values.
- `api/agent_platform/first_party_chat.py`: Default-on native chat recall gate preserving consent and account memory management.
- `web/main.py`: Admin Configuration compares reviewed source gate names with API/Web process state and Railway desired-state projection for API/Web/Worker. Existing admin token authenticates API read; native allowlist and same-origin CSRF protect a narrow API-only Railway upsert of web search, fetch, and native chat memory recall. Default-on memory recall retains existing consent and saved-memory management; no permission or budget bypass, no secret or arbitrary variable editor. Railway accepts desired state, not proof of rollout; process SHA and flags refreshed separately. Audit records go to server logs, not an immutable audit ledger. Worker live state and exhaustive repo-wide capability inventory remain pending. Existing project tokens are required on Web; no token creation or live configuration change performed. Correct Railway service inventory join by service ID.
- `web/frontend/src/admin.jsx`: Configuration tab with desired/live states and explicit confirmation controls.
- `api/tests/test_usage_audit.py`: Verify authenticated config response and secret redaction.
- `web/tests/test_admin_protection.py`: Verify native CSRF, fixed mutation scope and missing credential behavior. CI pending.


## 2026-11-27 — coarse client analytics

- `web/main.py`: Recent traffic now projects Railway clientUa to coarse device, OS and browser/client counts for the bounded deployment request sample. Unknown or ambiguous UA is explicitly classified; no raw UA or IP is emitted or stored. Request counts are not device or user counts. No country lookup or acquisition tracking; Railway edge region is not visitor country. Source field documented at https://docs.railway.com/cli/logs; credential-backed provider verification pending.
- `web/frontend/src/admin.jsx`: Display device classes, OS and browser/client distribution with explicit request sample caveats.
- `web/tests/test_admin_protection.py`: Test bounded client classification and no raw user-agent leakage. CI pending.


## 2026-11-27 — account and session analytics

- `api/main.py`: The native admin activity report reads aggregate account states, native signup counts and unexpired session counts using the existing restricted identity database role in a read-only transaction, excluding operator test identities. Distinct request owners are counted across the selected interval, not by summing daily counts. Sessions are not devices or online presence; device/country/referral data are not provided by these stores. No new grants or credentials. CI and live data verification pending.
- `web/frontend/src/admin.jsx`: Show registered/active/pending/disabled identity counts, native signups, unexpired sessions, distinct holders and request owners with explicit coverage limitations.
- `api/tests/test_usage_audit.py`: Test read-only aggregate contract, test-account exclusion and unavailable response redaction. CI pending.


## 2026-11-27 — historical traffic and resources

- `web/main.py`: Fixed Railway project/service name and metric queries with 1/7/30-day windows, capped numeric projection, resource summaries and independent Web/API HTTP metric reports. Read-only provider calls; credential-backed verification pending.
- `web/frontend/src/admin.jsx`: Add resource and historical traffic panels with service selection, SVG charts and explicit provider coverage. CI pending.
- `web/frontend/src/admin.css`: Style responsive time-series and metric panels. CI pending.
- `web/tests/test_admin_protection.py`: Test numeric metric projection, service scope and discarded extra/nonfinite provider fields. CI pending.

## 2026-11-27 — product analytics and operations refinement

- `api/main.py`: Add independent admin-bearer-only native activity counts, runtime initialization and configuration indicators using static read-only aggregate SELECTs with per-source timeouts; no content or identity privilege expansion. CI pending.
- `api/usage_ledger.py`: Add UTC daily count/failure/cost/token/p95 summaries under existing filters; unknown cost remains null. CI pending.
- `api/tests/test_usage_audit.py`: Assert distinct bearer/method/date restrictions for activity endpoint using stubbed report. CI pending.
- `web/main.py`: Require stable authenticated native subject for operations, log pseudonymous actor, reuse existing Web Langfuse keys, validate trace filters/cursors and proxy activity using existing independent admin token. CI pending.
- `web/frontend/src/admin.jsx`: Add activity tab, daily usage charts, trace search and pagination; label initialized/configured separately from real execution. CI pending.
- `web/tests/test_admin_protection.py`: Model valid native identity subject and test activity token handling/period bounds. CI pending.

## 2026-11-27 — operations control center

- `web/main.py`: Extend protected admin route with native-session-only, fixed provider read adapters for Railway inventory, bounded web edge samples, GitHub and Langfuse metadata. No raw paths, IPs, provider secrets or user content are returned; configuration and production verification pending.
- `web/frontend/src/admin.jsx`: Preserve usage and add lazy infrastructure, traffic, engineering and trace panels, explicit source failures and timestamps; no mutations or invented values. Build and UI validation pending.
- `web/frontend/src/admin.css`: Responsive navigation, table and distribution presentation for new admin panels; accessibility and visual validation pending.
- `web/tests/test_admin_protection.py`: Add native-only authorization, invalid source, traffic data minimization and provider-response projection regressions using mocked upstreams. CI pending.


## 2026-11-27 — expiring engineering acceptance identity

- `api/tests/test_identity_operator_test_postgres.py`: Generate disposable passwords at runtime so fixtures pass the existing secret scanner. Real PostgreSQL CI for the initial revision passed; final revision remains subject to CI. No actual test credentials committed.

- `api/identity/schema_operator_test_manual.sql`: Add explicit operator-only provisioning for a separate test origin, reserved .invalid identifiers and at most eight-hour expiry enforced by restrictive RLS; preserve imported activation receipts, no Google proof or workspace mapping fabricated. Manual deployment only; real PostgreSQL CI pending.
- `api/identity/http_bridge.py`: Reject effective API grants that could provision test users or extend test expiry; optional catalog checks preserve databases without the migration. Existing password/session/CSRF authorization unchanged. Seventeen local identity regressions passed; real PostgreSQL CI pending.
- `api/tests/test_identity_operator_test_postgres.py`: Use disposable PostgreSQL to verify password login, wrong-password/CSRF denial, live-cookie expiry, role denial, forbidden provider attachment and imported-account activation fence. Local PostgreSQL sockets unavailable; CI required before production migration.
- `.github/workflows/dragonzpyder-api.yml`: Run the transactional operator identity fixture before the existing disposable identity integration sequence; no live credentials or paid calls.
- `scripts/production_acceptance_probe.ts`: Reuse the private Railway Function for ordinary authenticated fixed-case prompts and full request-ledger readback, with explicit opt-in payloads and no automatic retry. Credentials/cookies never logged; runtime capabilities are not accepted as outcome proof. Production tests pending.

For each implementation change, add a new bullet beginning with the exact repository-relative path in backticks, followed by a colon and a substantive explanation. Include changed behavior or why behavior is unchanged, affected callers/dependencies, constraints, tests/evidence and unresolved limitations. Record both paths for a rename; describe removals. Do not edit old entries to make a new change appear covered. Update file inventory, local guides and execution flows alongside this record. Documentation-only edits need no records.

## 2026-11-27 — Bounded source reading

- `api/agent_platform/web_research.py`: Add opt-in per-graph exact-search-URL grants, public DNS validation and numeric TLS origin pinning, no redirects/credentials, bounded text extraction and SHA-256. Up to eight unique source reads; offline and live qualification pending.
- `api/agent_platform/harness.py`: Bind scoped search/read tool pair only when operator enables fetch; ground important claims in actual text, no claim of verification merely from a fetch.
- `api/tests/test_agent_web_monitor.py`: Exercise mixed-private DNS denial, numeric origin/SNI, redirect/body rejection and isolated single-attempt grants with synthetic HTTP; CI pending.
- `api/tests/test_harness_tool_acceptance.py`: Real LangGraph dispatch with synthetic search/read transport; require receipt and deny objective self-verification. CI pending.

## 2026-11-26 — documentation infrastructure

- `scripts/build_codebase_index.py`: Generates source-derived file and directory pages and flat navigation, extracts symbols, docstrings, parameters, call candidates, imports, routes and candidate references; includes curated purpose rows; no application execution. Initial generator and gate passed the codebase documentation CI; expanded coverage checks require their own run.
- `scripts/check_codebase_docs.py`: Compares base and head; requires a new record naming every changed non-documentation path, including both old/new paths on rename; checks exact tracked inventory and folder guides. Structural check, not semantic certification.
- `tests/test_codebase_documentation.py`: Offline temporary-repository fixtures for extraction, reference hints, generated pages and change-record validation.
- `.github/workflows/codebase-docs.yml`: Read-only CI builds/uploads the index and checks path-specific records on PRs; no deployment or automatic branch writes.

## 2026-11-26 — Frontend V2 foundation

- `web/frontend/src/dz-mark.svg`: Canonical flat DZ geometric monogram; two closed paths, even-odd D counter, transparent background, 64-unit viewBox; read by web and Android build scripts. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `web/frontend/src/UiIcon.jsx`: Presentation-only 24-unit vector icon component; accessible names belong to controls; used by PersonalTemplate and WorkspaceControls. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `web/frontend/src/PersonalTemplate.jsx`: React Personal shell: vector controls, one connections entry, mobile new chat, account appearance and unavailable-runtime notice; preserves existing adapter IDs and authorization. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `web/frontend/src/WorkspaceControls.jsx`: Uses outline vector sidebar and add-menu controls; existing modal focus and permissions remain. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `web/app.js`: Loads authenticated first-party display name via /me with stale-response guard, derives initials, exposes disabled-chat state while preserving drafts and existing native guard; no provider-image support yet. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `web/ui-v1.css`: V2 semantic shell color tokens, compact responsive layout, theme-specific icons and composer clearance; legacy secondary surfaces not yet migrated. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `web/frontend/scripts/prepare-desktop.mjs`: Reads local SVG master and generates transparent favicon/logo rasters plus opaque PWA icons; Operly asset remains pinned and hash-verified. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `web/frontend/scripts/test-desktop.mjs`: Checks generated monogram vector, transparent favicon sizes and opaque installation icons; maintains manifest and pinned Operly checks. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `web/main.py`: Adds exact SVG and favicon allowlist routes and SVG media type; no arbitrary static directory exposure. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `web/frontend/tests/ui.spec.js`: Adds compact mobile dark/light layout, deduplicated navigation, composer clearance and profile menu checks. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `web/frontend/tests/native-routing.spec.js`: Adds native identity initials and unavailable-chat submission regression with mock routes. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `android/prepare-brand.sh`: Generates native Android VectorDrawable from canonical web SVG using Python stdlib; removes stale generated PNG, retains resource identifier. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `android/.gitignore`: Excludes generated Android vector asset, keeping SVG as versioned source. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `web/frontend/index.html`: Advertises canonical SVG and explicit 16/32 px favicon fallbacks; existing route and metadata retained. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `web/frontend/app.html`: Advertises canonical SVG and explicit 16/32 px favicon fallbacks; existing route and metadata retained. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.
- `web/frontend/account.html`: Advertises canonical SVG and explicit 16/32 px favicon fallbacks; existing route and metadata retained. Source inspection and regression coverage added where applicable; full CI, device and production checks pending.

## 2026-11-26 — V2 regression and history-state corrections

- `web/ui-v1.css`: Restores the connections/navigation rows hidden by UI1 light-theme CSS; compact sidebar controls in both themes. Previous Chromium native-routing test failed on the hidden button; rerun pending.
- `scripts/check_codebase_docs.py`: Android AAPT resource directories use their parent res guide; every file still requires exact inventory coverage. Narrow exception avoids invalid Markdown resource files.
- `tests/test_codebase_documentation.py`: Fixture verifies resource parent guide requirement and normal directory coverage.
- `web/app.js`: Distinguishes unavailable/loading/failed history from genuinely empty history, rejects stale session list responses; does not bypass backend feature gates or use Operly fallback.
- `web/frontend/tests/native-routing.spec.js`: Asserts unavailable history is not mislabeled as empty when chat capability is gated. Existing native authorization fixture retained.

Removed the three Markdown guides from Android drawable, values and xml resource folders because AAPT rejects them; their parent guide now documents the resource paths.

## 2026-11-26 — V2 native tasks and capability center

- `web/frontend/src/NativeGoals.jsx`: First-party goal list/detail/receipts and explicitly confirmed cancellation using owner-scoped native routes and CSRF; progress counts are service-reported, no guessed titles or scheduler creation. CI and live qualification pending.
- `web/frontend/src/NativeMcpCenter.jsx`: Native capability center switches between connections and first-party goals, focus containment and honest loading/empty states; retains authorized MCP aliases. CI and live qualification pending.
- `web/frontend/src/WorkspaceCenter.jsx`: Uses shared outline icons and delegates focus ownership to native center in first-party mode. CI and live qualification pending.
- `web/frontend/src/WorkspaceControls.jsx`: Adds Tasks and goals command and accurate workflow navigation copy. CI and live qualification pending.
- `web/frontend/src/UiIcon.jsx`: Adds tasks and tool vector geometry. CI and live qualification pending.
- `web/frontend/src/PersonalTemplate.jsx`: Direct Personal tasks navigation opens capability center. CI and live qualification pending.
- `web/frontend/src/workspace-center.css`: Semantic V2 surface/text/accent palette and responsive controls across native/legacy capability centers. CI and live qualification pending.
- `web/account.js`: Broadcasts resolved native routing mode to React capability center before profile use, avoiding obsolete Operly connector routes for native accounts. CI and live qualification pending.
- `web/frontend/tests/native-routing.spec.js`: Mock goal readback checks real wake counts, receipts, cancellation confirmation and absence of legacy requests. CI and live qualification pending.

## 2026-11-26 — V2 shared design and appearance configuration

- `web/frontend/src/ui-preferences.js`: Versioned, allowlisted browser-local theme, density, text size and reduced motion configuration; rejects arbitrary CSS and authority fields, preserves existing theme key. CI and production qualification pending.
- `web/frontend/src/AppearanceSettings.jsx`: Account appearance controls apply validated local preferences immediately and expose storage failures; no account or agent permission mutation. CI and production qualification pending.
- `web/frontend/src/design-tokens.css`: Shared neutral/accent semantic tokens and bounded motion override, imported by Personal, account and admin entrypoints. CI and production qualification pending.
- `web/frontend/src/pages.jsx`: Applies validated browser preferences before compatibility controllers; imports shared design tokens. CI and production qualification pending.
- `web/frontend/src/AccountTemplate.jsx`: Adds Appearance section and shared outline account icons; retains login/profile controller IDs and clarifies ownership. CI and production qualification pending.
- `web/frontend/src/admin.jsx`: Uses shared logo and design tokens while retaining protected admin API. CI and production qualification pending.
- `web/frontend/src/admin.css`: Applies shared semantic palette and accessible mobile controls. CI and production qualification pending.
- `web/account.css`: Responsive V2 identity/account UI and appearance settings using the shared palette; preserves auth forms. CI and production qualification pending.
- `web/ui-v1.css`: Moves palette definitions to shared design-token module and applies bounded chat density/text-size settings. CI and production qualification pending.
- `web/frontend/tests/ui.spec.js`: Regression verifies validated presentation settings after reload without arbitrary styling injection. CI and production qualification pending.
- `web/frontend/account.html`: Declares consistent default light appearance for server prerender before browser preferences load. CI and production qualification pending.

## 2026-11-26 — optional native profile avatar contract

- `api/identity/profile_avatar.py`: Optional Google picture URL validation, verified-provider/owner-scoped storage and bounded same-origin image readback; no arbitrary URLs, redirects or user credentials sent upstream. Offline regression coverage added; production migration and qualification pending.
- `api/identity/schema_google_avatar_manual.sql`: Operator-only nullable profile picture column and column-level update grant; no account activation or provider authority changes. Offline regression coverage added; production migration and qualification pending.
- `api/identity/providers.py`: Captures only allowlisted Google picture claim after signed ID token validation. Offline regression coverage added; production migration and qualification pending.
- `api/identity/provider_http.py`: Refreshes optional avatar only after verified provider resolves an active account; gate off by default. Offline regression coverage added; production migration and qualification pending.
- `api/identity/mobile_provider.py`: Refreshes optional avatar after verified provider account resolution; does not change ticket or session authority. Offline regression coverage added; production migration and qualification pending.
- `api/identity/login_http.py`: Advertises avatar availability and authenticated owner-only image endpoint with private no-store policy. Offline regression coverage added; production migration and qualification pending.
- `web/main.py`: Exact allowlist entry for native avatar endpoint; no new general proxy. Offline regression coverage added; production migration and qualification pending.
- `api/tests/test_identity_providers.py`: Verifies trusted picture claim is retained and untrusted claims rejected. Offline regression coverage added; production migration and qualification pending.
- `api/tests/test_identity_profile_avatar.py`: Offline tests for exact URL allowlist, no redirects, MIME/signature/byte bounds, flag and owner-link predicate. Offline regression coverage added; production migration and qualification pending.

## 2026-11-26 — V2 web and Android avatar presentation

- `web/app.js`: Loads the same-origin owner-scoped avatar only when authenticated profile metadata says available, resets image on account replacement and retains initials on error. Runtime migration remains gated; browser and Android qualification pending.
- `web/account.js`: Renders owner profile avatar and identity initials, avoids inferring no memberships from native endpoint absence. Runtime migration remains gated; browser and Android qualification pending.
- `web/frontend/src/PersonalTemplate.jsx`: Adds accessible profile image element with initial fallback. Runtime migration remains gated; browser and Android qualification pending.
- `web/frontend/src/AccountTemplate.jsx`: Adds profile photo and initials element in account settings. Runtime migration remains gated; browser and Android qualification pending.
- `web/ui-v1.css`: Sizes circular header profile photo and hides fallback correctly. Runtime migration remains gated; browser and Android qualification pending.
- `web/account.css`: Styles circular account profile avatar and fallback. Runtime migration remains gated; browser and Android qualification pending.
- `web/frontend/tests/native-routing.spec.js`: Mock image route success and failure verify owner-scoped photo and initials fallback. Runtime migration remains gated; browser and Android qualification pending.
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`: Bounded native photo fetch from fixed first-party route, authenticated cookies only and no redirects or cache. Runtime migration remains gated; browser and Android qualification pending.
- `android/app/src/main/java/xyz/dragonzpyder/android/MainActivity.java`: Loads optional profile name/photo on worker; checks session binding before UI publication, limits image dimensions, clears on account reset, keeps no persistent photo cache. Runtime migration remains gated; browser and Android qualification pending.
- `android/app/src/main/java/xyz/dragonzpyder/android/NativeChatView.kt`: Displays current profile name and photo or initials in native drawer; keeps account action and theme controls. Runtime migration remains gated; browser and Android qualification pending.

## 2026-11-26 — preserve live voice in V2

- `web/companion.js`: Preserves existing canvas event lifecycle and browser fallback for legacy sessions; native authenticated WebRTC uses first-party JSON start/end, native CSRF, session-bound cleanup, expiry and no legacy tool delegation or automatic paid retries. CI and real audio qualification pending.
- `web/app.js`: Enables native Live voice only for authenticated capability-bearing sessions, guards composer and keyboard launch, retains Mesh isolation. CI and real audio qualification pending.
- `api/agent_platform/first_party_chat.py`: Adds existing voice capability signal to authenticated session response without expanding its authority. CI and real audio qualification pending.
- `api/tests/test_first_party_chat.py`: Verifies disabled chat session also reports voice unavailable. CI and real audio qualification pending.
- `web/frontend/src/VoiceOrb.jsx`: Retains artwork and controls unchanged; clarifies first-party audio-only conversation limitations. CI and real audio qualification pending.
- `web/frontend/playwright.config.mjs`: Runs original orb and browser-transcription regression suites on Linux and Windows. CI and real audio qualification pending.
- `web/frontend/tests/voice-orb.spec.js`: Explicit legacy route fixture and readiness assertion for original renderer tests. CI and real audio qualification pending.
- `web/frontend/tests/voice-browser-fallback.spec.js`: Explicit legacy route fixture and readiness assertion for fallback regression tests. CI and real audio qualification pending.
- `web/frontend/tests/native-routing.spec.js`: Tests native start/owner CSRF/SDP/voice orb/mute/end and absence of legacy calls using mocked transport. CI and real audio qualification pending.
- `.github/workflows/web.yml`: Checks companion transport JavaScript syntax as part of web validation. CI and real audio qualification pending.

## 2026-11-26 — short portrait voice correction

- `web/frontend/src/voice-canvas-renderer.js`: Windows restored voice suite reported 33/34 passes; 360×600 captions overlapped the globe by 61px versus 36px allowed. Raise only the short portrait orb center, retaining radius, waveform energy, original art, and normal viewport geometry. The existing failure assertion is unchanged; rerun pending.
- `web/companion.js`: Prevent a second native start while a previously submitted WebRTC reservation is settling after the UI was closed; retain server-side expiry and explicit hangup handling.

## 2026-11-26 — integrated harness reconciliation

- `.github/workflows/dragonzpyder-api.yml`: Run combined graph, media, recovery, and PostgreSQL integration tests, with agent-stack dependencies for actual checkpoints. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `.github/workflows/scoped-sandbox-runner.yml`: Check Node runner syntax and scoped protocol tests without allocating live VMs. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/adaptive_routing.py`: Conservative fast/default/reasoning selection and sticky escalation after observed failures, through the approved model gateway. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/artifact_formats.py`: Render bounded PDF, DOCX, XLSX and PPTX outputs from validated structured data. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/artifact_http.py`: Authenticated owner-scoped upload, list, download and deletion; only committed artifacts visible. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/artifact_object_store.py`: Private encrypted S3-compatible bytes, conditional immutable writes and bounded reads. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/artifacts.py`: Owner-bound encrypted metadata/bytes, quotas, pending reconciliation, independent readback and idempotent publication. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/computer.py`: Signed scoped v2 runner transport with nonce-bound response verification and legacy compatibility. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/computer_acceptance.py`: Verify isolated computation via exact file bytes, storage readback and cleanup; scripted transport tests are not live VM proof. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/computer_admission.py`: Transactional per-owner/global VM exposure holds and unresolved cleanup fences. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/computer_artifacts.py`: Import selected authorized files and publish verified VM exports to immutable storage. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/computer_run.py`: Lazy scoped VM allocation, per-call authority, deadlines, serialization and cleanup receipts. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/decision_routing.py`: Offline calibrated decision-provider request and validation foundation; live integration absent. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/execution_contract.py`: Shared bounded execution and exact current-turn checkpoint identification. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/first_party_chat.py`: Bind native chat request ledger to selected MCP, artifact, computer, media and workflow capabilities, adaptive routing and exact recovery while preserving login independence. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/first_party_voice.py`: Opt-in realtime WebRTC voice transport and authenticated transcript handoff into canonical chat with exact event identity. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/harness.py`: Bind reviewed native, delegated and programmatic tools and adaptive middleware in one Deep Agents graph. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/mcp_broker.py`: Normalize relevance of authorized capability metadata while retaining schema and invocation grants. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/mcp_managed_catalog.py`: Bound direct reviewed reads and QuickJS bridge, recheck account authority, enforce shared quotas and scheduled policy. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/media_policy.py`: Validate selected inline image/audio bytes and approved model/modality payloads without arbitrary remote URLs. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/media_tools.py`: Bind scoped media tools to capped metered provider gateway, durable attempts and verified artifact publication. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/migrations/20261125_native_voice.sql`: Persist voice mode, selected accounts and conversation reference alongside session expiry. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/migrations/20261125_shared_artifacts.sql`: Create encrypted artifact metadata with pending, ready and deletion lifecycle. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/migrations/20261126_agent_media_attempts.sql`: Persist exact media invocation IDs and metered gateway receipts. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/migrations/20261126_computer_admission.sql`: Persist durable VM exposure and cleanup states. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/migrations/20261126_native_workflows.sql`: Store immutable finite workflow plan, authority reference, phase cursor and receipts. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/native_workflows.py`: Hatchet finite phase dispatch through the common checkpointed harness with owner authority, shared model budget and no blind replay. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/personal_bridge.py`: Apply common adaptive model policy to signed Operly Personal bridge. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/progress_guard.py`: Detect stagnant observed action loops and stop after unresolved external outcomes. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/run_telemetry.py`: Privacy-minimal bounded callback for observed model/tool counts, latency and token usage; cost remains gateway-owned. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/runtime.py`: Use bounded exact-turn recovery, shared routing and execution telemetry for internal harness runs. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/tool_outcomes.py`: Classify observed native and external tool messages, distinguish unknown effects from successful results. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/tool_relevance.py`: Rank authorized metadata conservatively and abstain on ambiguous matching. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/worker.py`: Register gated native durable workflow Hatchet controller alongside existing jobs. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/agent_platform/workspace_bridge.py`: Recover exact Workspace turn evidence on bounded failures and share adaptive routing without changing tenant scope. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/main.py`: Register authenticated artifact and durable-workflow routes and scoped metered media dispatch; web proxy preserves native login and limits upload bodies. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/provider_gateway.py`: Apply reviewed media schema, isolated capped provider key, persistent accounting and media-byte redaction. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/requirements-agent.txt`: Include deterministic document artifact dependencies for the agent runtime. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/requirements.txt`: Add document and private object storage SDK dependencies. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_agent_platform_contract.py`: Check agent contract and scoped runner/gateway compatibility. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_decision_routing.py`: Test offline decision route validation and conservative fallback. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_first_party_agent_stream.py`: Test exact request recovery and stream evidence after bounded termination. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_first_party_request_ledger.py`: Check immutable request fingerprints including explicit compute consent. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_harness_product_surface.py`: Preserve product-specific prompts and authorized capability separation. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_harness_tool_acceptance.py`: Exercise actual Deep Agents graph with scripted model, computer and reviewed MCP/QuickJS tools. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_mcp_connections.py`: Test direct capability selection, revocation and bounded connection behavior. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_native_harness_extensions.py`: Exercise voice event idempotency, model escalation, media schema and generic workflow plan checks. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_native_workflows_postgres.py`: Test workflow phase recovery and media artifact readback using real PostgreSQL and scripted providers. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_progress_guard.py`: Exercise stale-turn rejection, unknown effects, progress and telemetry regression fixtures. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_shared_artifacts.py`: Test deterministic document rendering, encrypted storage policy and object transport. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_shared_artifacts_postgres.py`: Test real PostgreSQL isolation, immutable publication, object reconciliation and VM admission using simulated external services. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_universal_mcp_catalog.py`: Retain grant-scoped catalog behavior under relevance ranking and direct reads. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `api/tests/test_workspace_bridge.py`: Check bounded Workspace execution and exact current-turn partial receipt recovery. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `apps/sandbox_runner/computer_tool.py`: Bound VM shell/Python output, file reads and exports; reject symlink traversal and clean process groups. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `apps/sandbox_runner/package-lock.json`: Pin sandbox runner SDK and transitive Node dependencies. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `apps/sandbox_runner/package.json`: Configure scoped runner Node package and tests. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `apps/sandbox_runner/scope.mjs`: Validate immutable personal/workspace scope, lifetime, operation allowlist and argument bounds. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `apps/sandbox_runner/scope.test.mjs`: Offline scope and protocol rejection fixtures. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `apps/sandbox_runner/server.mjs`: Authenticate signed scoped VM requests, isolate networking, transfer bounded result files and serialize operations. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `apps/sandbox_runner/server_ready.mjs`: Start and warm runner with readiness checks. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `web/app.js`: Native chat streaming, explicit per-turn consent, file upload/download and voice handoff; preserve native login routing. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `web/companion.js`: Bridge realtime voice transcript and spoken canonical response without provider tool authority. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `web/frontend/src/PersonalTemplate.jsx`: Expose gated compute/media/workflow consent controls without replacing existing login shell. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `web/frontend/src/WorkspaceControls.jsx`: Accept selected file types for native attachment ingestion. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `web/frontend/tests/native-routing.spec.js`: Scope checkbox assertions to the connection dialog and preserve dedicated login regression. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `web/main.py`: Register authenticated artifact and durable-workflow routes and scoped metered media dispatch; web proxy preserves native login and limits upload bodies. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `web/mesh.css`: Honor hidden capability controls despite switch styling. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.
- `web/mesh.js`: Route native attachment drafts to the canonical chat adapter instead of legacy Mesh. Integrated revision requires fresh CI; no live provider, storage or sandbox qualification asserted.


## 2026-11-26 — screenshot-driven UI correction

- `web/app.js`: Canonical account entrypoint redirects for signed-out sessions, retry state for outages, removes duplicate chat credential submission. CI and device verification pending.
- `web/frontend/src/PersonalTemplate.jsx`: Simplifies sidebar and removes duplicate login markup; voice retained. CI and device verification pending.
- `web/frontend/src/AccountTemplate.jsx`: Removes marketing hero and numbered settings headings; compact account navigation; preserves credential and recovery form IDs. CI and device verification pending.
- `web/account.js`: Official Google outline widget and explicit legacy eligibility; failed routing does not silently downgrade to legacy. CI and device verification pending.
- `web/ui-v1.css`: Explicit sidebar button reset and compact navigation/error UI; voice untouched. CI and device verification pending.
- `web/account.css`: Compact sign-in and flat settings sections; preserves accessible controls and hidden states. CI and device verification pending.
- `web/frontend/src/AppearanceSettings.jsx`: Concise appearance copy. CI and device verification pending.
- `web/frontend/tests/ui.spec.js`: Checks transparent button styling, border reset and mobile targets in both themes. CI and device verification pending.
- `web/frontend/tests/native-routing.spec.js`: Tests direct native redirect and failed-session retry without credential form. CI and device verification pending.

- `web/frontend/scripts/check-build.mjs`: Replaces obsolete workspace-switcher presence assertion with new-chat navigation and explicit checks that the duplicate credential form and marketing intro are absent; preserves all voice, composer, and account controller assertions. Rerun pending.

## Modular voice transport

- `api/agent_platform/modular_voice.py`: Room-scoped voice admission, expiry, participant token and authenticated worker turn dispatch. No live rollout or paid audio qualification performed.
- `api/agent_platform/migrations/20261126_modular_voice.sql`: Extend native voice session ledger for modular transport, hashed room nonce and original session authority. No live rollout or paid audio qualification performed.
- `api/agent_platform/first_party_chat.py`: Recheck scoped voice authority during canonical turns; advertise modular transport without granting extra computer, media or durable privileges. No live rollout or paid audio qualification performed.
- `api/main.py`: Register modular voice endpoints and bounded room expiry cleanup. No live rollout or paid audio qualification performed.
- `api/requirements.txt`: Add LiveKit server API dependency for room and token operations. No live rollout or paid audio qualification performed.
- `api/requirements-voice.txt`: Separate streaming speech worker dependencies, no reasoning provider. No live rollout or paid audio qualification performed.
- `api/voice_worker.py`: LiveKit worker with Deepgram Flux STT, Aura TTS and local VAD; confirmed turns delegated to canonical harness; no local LLM. No live rollout or paid audio qualification performed.
- `api/Dockerfile.voice`: Separate streaming audio worker image with predownloaded VAD model. No live rollout or paid audio qualification performed.
- `web/frontend/package.json`: Add LiveKit client dependency. No live rollout or paid audio qualification performed.
- `web/frontend/src/modular-voice.js`: Connect and publish microphone, attach remote audio, receive room-scoped result events. No live rollout or paid audio qualification performed.
- `web/companion.js`: Choose modular voice when gated; preserve existing realtime lifecycle as optional path. No live rollout or paid audio qualification performed.
- `web/app.js`: Expose modular capability and refresh canonical chat history on returned voice results without resubmission. No live rollout or paid audio qualification performed.
- `api/tests/test_modular_voice.py`: Offline config, token restriction and authorization regression tests. No live rollout or paid audio qualification performed.
- `.github/workflows/dragonzpyder-api.yml`: Run modular voice contracts and separate SDK import smoke checks without paid requests. No live rollout or paid audio qualification performed.
- `api/agent_platform/first_party_voice.py`: Require an actual realtime provider call ID before admitting browser-submitted realtime transcripts; modular voice rooms exclusively use their dedicated worker authorization. Existing schema compatible; regression CI pending.

## OpenRouter-only voice default candidate

- `api/agent_platform/openrouter_voice.py`: Browser-owned session admission, bounded mono PCM utterances, canonical chat ledger handoff, exact committed answer segments and replay fences. OpenRouter Whisper Turbo and Kokoro are reviewed fixed defaults. Live provider and device qualification pending.
- `api/agent_platform/migrations/20261126_openrouter_voice.sql`: Durable turn and per-segment attempt fences; no recordings or duplicated transcript storage. Live provider and device qualification pending.
- `api/provider_gateway.py`: Trusted internal speech payloads use the existing separately capped OpenRouter media key, existing admission and redacted accounting, including generation IDs. Live provider and device qualification pending.
- `api/main.py`: Register OpenRouter voice router and share existing provider runtime. Live provider and device qualification pending.
- `api/agent_platform/first_party_chat.py`: Expose independent OpenRouter-only voice capability and session availability. Live provider and device qualification pending.
- `web/main.py`: Limit utterance JSON body to 1.3 MB before native proxy buffers it. Live provider and device qualification pending.
- `web/companion.js`: Prefer OpenRouter-only voice when enabled; preserve optional LiveKit/realtime transport and lifecycle. Live provider and device qualification pending.
- `web/app.js`: Expose OpenRouter voice capability to existing voice UI. Live provider and device qualification pending.
- `web/frontend/src/openrouter-voice.js`: Local AudioWorklet microphone capture, energy VAD with pre-roll, 16 kHz WAV resampling, bounded one-at-a-time turns, prefetch one committed speech segment and stop audio on interruption. Live provider and device qualification pending.
- `api/tests/test_openrouter_voice.py`: Offline WAV, modality, session authority, capped key and redacted metering contracts. Live provider and device qualification pending.
- `web/frontend/scripts/test-openrouter-voice.mjs`: Offline WAV encoding, silence/pause and short-noise detector checks. Live provider and device qualification pending.
- `web/frontend/package.json`: Run local speech detector and WAV tests with frontend test suite. Live provider and device qualification pending.
- `.github/workflows/dragonzpyder-api.yml`: Run OpenRouter-only voice tests with offline API contracts. Live provider and device qualification pending.
- `api/tests/test_openrouter_voice.py`: Exercise actual PostgreSQL migration, duplicate utterance identity, no paid replay, segment claim, cross-owner denial and session closure with scripted gateway/harness.
- `.github/workflows/dragonzpyder-api.yml`: Include OpenRouter voice PostgreSQL fixture in disposable database integration job.

## Transport-independent voice session contract

- `api/agent_platform/openrouter_voice.py`: Introduce provider-neutral session endpoints, explicit bridge delegation and PCM/G.711 normalization; reuse existing speech providers and canonical request ledger. Offline CI pending; no live transport proof.
- `api/agent_platform/migrations/20261126_openrouter_voice.sql`: Persist source metadata and unique hashed session-bound bridge grants; revoke on closure. Offline CI pending; no live transport proof.
- `api/main.py`: Require bounded length-framed direct voice input before JSON parsing. Offline CI pending; no live transport proof.
- `web/main.py`: Bound provider-neutral and legacy utterance proxy bodies to accommodate 48 kHz stereo PCM. Offline CI pending; no live transport proof.
- `web/companion.js`: Use neutral session admission and closure endpoints. Offline CI pending; no live transport proof.
- `web/frontend/src/openrouter-voice.js`: Use shared neutral turn and speech endpoint. Offline CI pending; no live transport proof.
- `api/tests/test_openrouter_voice.py`: Add native PCM/telephone codec fixtures and bridge grant ownership and authority tests. Offline CI pending; no live transport proof.

## 2026-11-26 — Thanksgiving event

- `web/main.py`: Adds three exact public GET/HEAD routes for the minimal TV display, QR platform selector and official APK release redirect. Inline static QR targets the canonical main-domain selector; no new dependency, identity access, or external image service. Android checks public GitHub release assets only, returns explicit 503 fallback when unavailable. Source inspection only; production smoke check and APK availability pending.

## Thanksgiving public beta APK

- `.github/workflows/thanksgiving-apk.yml`: One-off develop push trigger or manual dispatch downloads the most recent successful develop Android APK workflow artifact, verifies archive and manifest, records SHA256 and publishes a debug-signed prerelease asset; limited job token, no secrets or production signing. Public release and live download verification pending.

- `web/main.py`: Android choice links directly to the named official Thanksgiving beta raw APK release asset, bypassing release page and release-feed lookup; old Android route remains compatible. Public asset must exist before distribution; live verification pending.

## 2026-11-26 — P0 gateway output recovery

- `api/agent_platform/gateway_protocol.py`: Preserve rejection of truncated completions with a fixed internal error code; never release partial tool calls. Offline protocol regression added; CI/live pending.
- `api/main.py`: Propagate fixed truncation code through authenticated internal agent gateway, retain generic error handling and conservative cost settlement. Route-level qualification pending.
- `api/agent_platform/runtime.py`: Opt-in 768–4096 token ceiling for metered gateway only, default unchanged; exact-turn incomplete recovery, no automatic paid retry. SDK regression added; CI/live pending.
- `api/agent_platform/personal_bridge.py`: Classify typed internal gateway error in OpenAI SDK 502 envelope; untrusted error text remains generic. Offline classification regression added; CI/live pending.
- `api/agent_platform/first_party_chat.py`: Recover typed truncation using existing exact-turn no-replay checkpoint mechanism; incomplete status remains nonverified. Offline regression added; CI/live pending.
- `api/tests/test_agent_gateway_protocol.py`: Assert typed rejection of truncated output without accepting it. Offline test, CI pending.
- `api/tests/test_agent_stack_integration.py`: Assert bounded opt-in output configuration, default ceiling and no automatic retry using SDK model construction. Offline test, CI pending.
- `api/tests/test_personal_mcp_bridge.py`: Verify flattened and nested gateway error envelope and unrelated error type handling. Offline test, CI pending.
- `api/tests/test_first_party_agent_stream.py`: Add output limit to exact-turn checkpoint recovery, verify no repeated invocation or historical receipt. Offline test, CI pending.

## 2026-11-26 — P0 runner bootstrap diagnostics

- `apps/sandbox_runner/server.mjs`: Record safe fixed stage and bounded exit status for bootstrap failure, log cleanup outcome on known VM failure. No auth, firewall or execution policy relaxation; real allocation failed before patch.
- `apps/sandbox_runner/server_ready.mjs`: Distinguish SDK allocation failure from readiness failure; known VM cleanup result logged, ambiguous allocation remains unknown.
- `apps/sandbox_runner/scope.mjs`: Add pure allowlisted diagnostic formatter with bounded numeric status and cleanup label; no private messages or identifiers.
- `apps/sandbox_runner/scope.test.mjs`: Verify diagnostic sanitization and fallback; offline CI pending.

## 2026-11-26 — P0 production streaming transport regression

- `api/agent_platform/runtime.py`: Disable SDK auto-streaming specifically for the signed non-streaming inference gateway. Graph-level SSE remains independent; no replay or security/budget bypass. Production 23:47 UTC requests rejected stream=true before inference; streaming flag temporarily rolled back.
- `api/tests/test_agent_stack_integration.py`: Exercise actual ChatOpenAI and LangGraph message-mode streaming against mock HTTP gateway validating complete-response request contract, one inference request and final result. Offline CI pending.

## 2026-11-26 — P0 research quota recovery

- `api/agent_platform/harness.py`: Supervisor gets five bounded web searches instead of three; search-only quota denial continues to synthesis rather than aborting the graph. Specialist search cap remains two. Explicitly disclose irrelevant or insufficient sources; model/tool mutation safeguards unchanged.
- `api/tests/test_harness_tool_acceptance.py`: Script real graph through six attempted searches, assert only five execute and a final grounded/limited answer survives. Offline CI pending. Live Langfuse evidence showed encyclopedia-only results and fourth search rejected; general web provider still must be qualified.

## 2026-11-27 — P0 unify production model routing

- `api/agent_platform/runtime.py`: Shared builder forwards scoped capabilities, specialist clients, routing middleware; startup preflight includes fast/reasoning roles. Offline regression added; CI/live pending.
- `api/agent_platform/first_party_chat.py`: Use shared builder for chat and checkpoint reads; include initial model route metadata. Existing authority preserved. Offline regression coverage via shared builder; CI/live pending.
- `api/agent_platform/workspace_bridge.py`: Use shared builder with authorized Operly workspace tools and existing product surface. Offline regression coverage via shared builder; CI/live pending.
- `api/agent_platform/personal_bridge.py`: Use shared builder with scoped Operly personal tools; no permission expansion. Offline regression coverage via shared builder; CI/live pending.
- `api/agent_platform/native_workflows.py`: Use shared builder in execution and recovery, propagate parent-budget job identity to specialist clients; no new execution or replay authority. Offline regression coverage via shared builder; CI/live pending.
- `api/tests/test_agent_stack_integration.py`: Test role-specific model construction, capability forwarding and parent-budget propagation without paid requests. CI/live pending.

## 2026-11-27 — P0 finalization and rejected tool recovery

- `api/agent_platform/harness.py`: 16/7 bounded call limits, synthesis reservation and explicit no-shell builder instructions. Offline CI and live acceptance pending.
- `api/agent_platform/progress_guard.py`: Final call text-only; one metered inference repair for typed rejected tool selection, never uncertain external effects. Offline CI and live acceptance pending.
- `api/agent_platform/gateway_protocol.py`: Typed rejection without allowing undeclared tools. Offline CI and live acceptance pending.
- `api/main.py`: Preserve only fixed gateway rejection code. Offline CI and live acceptance pending.
- `api/agent_platform/personal_bridge.py`: Classify authenticated gateway rejection envelope. Offline CI and live acceptance pending.
- `api/agent_platform/first_party_chat.py`: Recover checkpoint as incomplete if repair cannot finish. Offline CI and live acceptance pending.
- `api/tests/test_progress_guard.py`: Test bounded synthesis and typed-only repair. Offline CI and live acceptance pending.
- `api/tests/test_agent_gateway_protocol.py`: Test typed unapproved tool rejection. Offline CI and live acceptance pending.

- `api/tests/test_harness_v2.py`: Update the specialist middleware contract for the added finalization guard; retain all external-tool isolation assertions. CI pending.

## 2026-11-27 — Offline VM network enforcement repair

- `apps/sandbox_runner/server.mjs`: Replace failing guest iptables hardening with mandatory offline kernel probe using the same root-owned isolated helper as tool execution. Keep Railway ISOLATED network mode, clean environment and scope checks. No network-enabled mode or fallback.
- `apps/sandbox_runner/computer_tool.py`: Install inherited no_new_privs/libseccomp policy before dispatch; close inherited descriptors; deny network, io_uring and cross-process bypass syscall classes. Verify sockets and exec'ed child; fail closed. Real VM qualification pending.
- `.github/workflows/scoped-sandbox-runner.yml`: Execute actual Linux kernel isolation probe in CI without any network requests or hosted model calls. CI pending.
- `apps/sandbox_runner/README.md`: Record live network-hardening exit 4 and confirmed cleanup, replacement boundary and acceptance requirements.

## 2026-11-27 — production voice readiness instead of a new flag

- `api/agent_platform/openrouter_voice.py`: selects the existing production inference credential, prepares the reviewed additive voice/ledger schema under a bounded transaction and advisory lock, derives availability from existing authority prerequisites and accounting/schema readiness; staging still uses its capped key. Production speech calls consume the existing atomic hourly quota, not a hard dollar cap.
- `api/provider_gateway.py`: routes only approved voice STT/TTS through the shared production key and atomically admits each validated call; ordinary image/agent-media capped-key policy is unchanged.
- `api/main.py`: runs the voice preparation step in API lifespan; optional migration failure leaves text runtime intact.
- `api/tests/test_openrouter_voice.py`: verifies default production activation, key reuse, ledger/schema failure, explicit rollback and quota denial without paid calls. Existing staging tests retained.
- `api/agent_platform/README.md`, `api/agent_platform/migrations/README.md`, `docs/codebase/IMPLEMENTATION.md`: describe prerequisites, new default, bounded migration and budget tradeoff. CI, real role privileges and deployed voice acceptance remain unverified.

- `api/agent_platform/openrouter_voice.py`: checks existing conversation/quota schema, voice column/index and required DML permissions before attempting any DDL. A complete schema is reused without DDL; missing voice components are installed transactionally under the existing role. `api/tests/test_openrouter_voice.py` exercises bootstrap and repeated startup with disposable PostgreSQL. CI pending.

## 2026-11-27 — production voice turn reliability

Production evidence: session starts and one canonical turn succeeded; a subsequent speech request was aborted by the client, followed by session closure and three HTTP 503 turn responses. Existing logs did not establish the underlying 503 reason. `api/agent_platform/openrouter_voice.py` and `api/provider_gateway.py` now distinguish pre-chat transcription rejection, unconfirmed agent execution, and post-commit speech failure; log only sanitized phase/status/exception type, preserve quota status and all replay fences. `web/frontend/src/openrouter-voice.js` gates capture during execution and speech, pauses after failures until the user exits, and routes playback through a controllable gain. `web/companion.js` and `VoiceOrb.jsx` bind mute and truthful agent-mode copy without changing the orb renderer. Offline tests cover failure classification. Deliberate half-duplex behavior replaces automatic barge-in until echo-safe full duplex is qualified. CI and production audio verification pending.

- `api/agent_platform/openrouter_voice.py`: distinguishes voice failure phases and preserves request outcome semantics.
- `api/provider_gateway.py`: logs bounded upstream status and accounting failures for voice without private data.
- `api/tests/test_openrouter_voice.py`: verifies safe phase errors and quota response.
- `web/frontend/src/openrouter-voice.js`: pauses capture during processing/playback and after errors; adds gain-based speaker mute.
- `web/companion.js`: connects speaker mute and preserves openrouter processing/error status when microphone toggles.
- `web/frontend/src/VoiceOrb.jsx`: corrects agent-mode text and error heading while retaining the artwork.
- `web/frontend/scripts/test-openrouter-voice.mjs`: tests error classification and mocked real adapter lifecycle, including capture halt and playback gain. CI and device acceptance pending.

## 2026-11-27 — VM privilege transition

- `apps/sandbox_runner/server.mjs`: Replace failing su/login-shell transition with a constant system Python launcher that clears supplementary groups and irreversibly sets and verifies UID/GID 10001 before exec. Fail closed on inaccessible helper or interpreter; preserve kernel offline filter, scope enforcement and cleanup. Live exit 126 observed; exact originating permission issue not yet proven. CI and actual VM probe pending.
- `apps/sandbox_runner/README.md`: Record live exit 126 and privilege transition repair; no production capability claim.

## 2026-11-27 — automatic grounded search

- `api/agent_platform/web_research.py`: Automatically read up to five search-returned public pages, with a shared per-graph eight-attempt limit, concurrency three, cached success/failure, bounded excerpt and digest. Separate web_fetch reuses evidence. Direct source transport passed Railway; live graph had five searches and zero fetches, so source reading must not depend on tool selection. CI/live graph retest pending.
- `api/agent_platform/harness.py`: Use automatic source evidence before repeated searches; do not label unsupported claims verified.
- `api/tests/test_agent_web_monitor.py`: Test automatic reads, failures, quotas, cache and per-graph isolation.
- `api/tests/test_harness_tool_acceptance.py`: Assert source text is present in the actual graph search receipt.

## 2026-11-27 — VM template access repair

- `apps/sandbox_runner/server.mjs`: Normalize permissions of trusted root-owned interpreter assets, separate missing template interpreter and inaccessible helper exit codes, preserve all scope and offline kernel checks. Railway signed allocation failed exit 73 before user code; cleanup confirmed. CI/live qualification pending.
- `apps/sandbox_runner/README.md`: Record failure and bounded repair.

## 2026-11-27 — copied sandbox interpreter

- `apps/sandbox_runner/server.mjs`: Use a copied Python interpreter in the trusted venv, reject stale symlink templates, check unprivileged parent directory traversal with fixed phase codes. Preserve root ownership, offline seccomp, UID drop and scope checks. Railway signed allocation still failed exit 73 on ab7ec4c, cleanup confirmed; CI/live acceptance pending.
- `apps/sandbox_runner/README.md`: Record observed failure and repair hypothesis.

## 2026-11-27 — consented native personal memory

- `api/agent_platform/memory.py`: Native exact PostgreSQL memory store with explicit user consent, bounded per-owner capacity, idempotent save, owner-scoped list/delete and recall-only search. Mem0 remains optional; no paid extraction or automatic writes. Offline/live acceptance pending.
- `api/agent_platform/first_party_chat.py`: Authenticated CSRF-protected memory endpoints, bind read-only recall to current owner only where explicit record consent exists; reauthorize each read. No external MCP or voice authority expansion.
- `api/agent_platform/harness.py`: Add bounded supervisor-only personal memory read tool; do not grant model write/delete authority.
- `api/main.py`: Prepare additive memory schema at startup; fail closed for memory without blocking chat.
- `api/tests/test_memory_database_reuse.py`: Cover explicit consent, scoped queries and revoked authorization. CI pending.
- `web/frontend/src/PersonalTemplate.jsx`: Explicit memory management dialog with user-entered content, recall consent, owner-scoped list/save/remove, CSRF and visible errors. Browser acceptance pending; Android native UI unchanged.


## 2026-11-28 — native durable production budget admission

- `api/agent_platform/gateway_parent_budget.py`: Allow the existing atomic budget store in production only when the existing native durable and parallel gateway rollout gates are set. Keep staging policy unchanged, require configured shared PostgreSQL, and fail closed in unknown environments. No new flag or scheduler.
- `api/main.py`: Revalidate the existing non-resetting provider hard cap before each parent-funded inference dispatch; parent reservations, price ceilings, authentication and uncertain-cost holds remain unchanged. No higher provider ceiling authorized. Update readiness wording to cover both environments.
- `api/tests/test_gateway_parent_budget.py`: Add environment admission matrix including disabled and unknown environments. Offline CI and live production acceptance pending; no configuration or paid inference changed by this PR.

- `api/tests/test_fastapi_gateway.py`: Supply a synthetic non-resetting provider key-cap response in the existing authenticated reservation route test. Exercise the real cap parser before reservation, without external network or paid inference; fixes the stale fixture exposed by the new dispatch check.


## 2026-11-28 — separate approved production key allowance from staging

- `api/agent_platform/key_budget.py`: Keep the staging default at $0.50, and permit the operator-approved $3 non-resetting key limit for production parent jobs only; missing, resetting, exhausted and excessive provider caps remain denied. No credential changes.
- `api/main.py`: Use the production-aware key ceiling at authenticated parent creation and paid parent dispatch. Preserve the existing $0.50 per-objective maximum, atomic reservations, pricing ceilings, authentication, and independent staging checks. Log only the categorical denial reason.
- `api/tests/test_key_budget.py`: Exercise production $3, excessive, resetting, depleted and missing cap cases, plus staging isolation.
- `api/tests/test_fastapi_gateway.py`: Exercise the authenticated reservation/settlement route with synthetic staging-default and production key-cap responses. No provider calls in tests. CI and live workflow acceptance pending.

## 2026-11-27 — canonical account access and restrained frontend

- `web/account.js`: Canonical first-party email/Google, profile, logout and recovery routes; removes legacy auth calls and bootstrap; reviewed import proof remains separate. Native identity failures never downgrade. CI and production visual verification pending.
- `web/frontend/src/AccountTemplate.jsx`: Removes redundant Operly/central login links, legacy email signup/verification forms and adds concise native Google signup copy; keeps migration and recovery markup. CI and production visual verification pending.
- `web/app.js`: Signed-out chat and retry dialog always point to /login, irrespective of runtime cutover; existing legacy active-session compatibility remains untouched. CI and production visual verification pending.
- `web/frontend/src/PersonalTemplate.jsx`: Simplifies header and starter hierarchy, shortens composer and settings copy; voice renderer and controls unchanged. CI and production visual verification pending.
- `web/ui-v1.css`: Aligns header, uses three equal starter controls on desktop and stacked rows on mobile, improves type/keyboard focus, preserves composer/voice hooks. CI and production visual verification pending.
- `web/account.css`: Neutral utility sign-in link/button styling and settings hierarchy. CI and production visual verification pending.
- `web/frontend/src/HomeTemplate.jsx`: Corrects stale Operly execution-backbone marketing copy to business workspace ownership; retains separate business product link. CI and production visual verification pending.
- `web/frontend/tests/native-routing.spec.js`: Exercises both /login and /account with cutover false, asserts native credential route and no legacy requests; updates removed link assertion. CI and production visual verification pending.
- `web/frontend/scripts/check-build.mjs`: Prerender assertion rejects legacy sign-in controls and obsolete credential forms. CI and production visual verification pending.

## 2026-11-27 — narrow frontend revision to login and signup

- `web/frontend/src/AccountTemplate.jsx`: centered auth brand, accessible password reveal, clear sign-up failure/retry and account-mode switch. Settings and migration proof retain existing controllers.
- `web/account.css`: responsive auth-only composition, consistent inputs and button alignment, footer placement and short-height adaptation; no chat changes.
- `web/account.js`: rejects stale cross-mode Google challenge responses, clears password when switching modes, handles unavailable Google signup without suggesting unsupported email signup.
- `web/frontend/tests/native-routing.spec.js`: adds mobile password visibility, signup failure/retry and layout regression coverage; CI pending.
- `web/frontend/src/PersonalTemplate.jsx`, `web/ui-v1.css`, `web/frontend/src/HomeTemplate.jsx`: restored to PR base; unrelated chat and marketing changes removed at user clarification. No voice changes.


## 2026-11-29 — Native execution and artifact integrity

- `api/agent_platform/computer_admission.py`: Classify owner/global concurrency and spend denials, log bounded counts and reconcile owner-scoped stale known VM IDs only after authenticated destruction.
- `api/agent_platform/computer_run.py`: Preserve typed fatal failure codes and distinguish Python command failures from allocation failures; never retry an uncertain allocation.
- `api/agent_platform/first_party_chat.py`: Increase bounded production allocation concurrency to four per owner/eight globally without changing spend reservations; expose failure code.
- `api/agent_platform/artifact_formats.py`: Support explicit local SUM formulas; reopen generated cells and formulas; validate bounded document container and workbook fixture.
- `api/agent_platform/artifacts.py`: Reject binary names/types from text generation; classify invalid document specs as tool errors; validate generated document containers before publication.
- `api/agent_platform/artifact_http.py`: Expose owner-authenticated read-only generated workbook fixture verification.
- `web/frontend/src/admin.jsx`: Require actual workbook cell/formula fixture readback after downloaded digest checks.
- `api/agent_platform/harness.py`: Avoid repeated unavailable native computer calls and guide structured binary generation.
- `api/agent_platform/media_policy.py`: Select existing production image credential or metered reviewed audio key; preserve dedicated key preference; allow reviewed Kokoro voice.
- `api/agent_platform/media_tools.py`: Use reviewed Kokoro voice identifier in the agent speech tool.
- `api/provider_gateway.py`: Maintain separate capped image/media key validation; reuse accounted production speech admission for audio only.
- `api/tests/test_shared_artifacts.py`: Exercise explicit SUM fixture and mislabeled document rejection.


## 2026-11-29 — Workflow acceptance lab

- `api/agent_platform/native_workflows.py`: Add owner-scoped origin-request lookup and persisted goal/phase timestamps for acceptance evidence; no change to scheduler authority or budget.
- `web/frontend/src/admin.jsx`: Add immediate multi-tool workflow and real two-phase scheduled workflow fixtures (200 each), serial scheduled lane, bounded receipt polling, dependency artifact byte verification, and read-only lookup after refresh. Scheduling acknowledgment is not a pass. Explicit worker restart and cancellation fault-injection remain separate acceptance tasks.


## 2026-11-29 — Correlated inference observations

- `api/agent_platform/inference_telemetry.py`: Server-derived owner-scoped request correlation, private gateway headers and trace attributes.
- `api/usage_ledger.py`: Additive accounting schema with origin, role, phase, operation and served provider; bounded metadata-only observation lookup.
- `api/agent_platform/runtime.py`: Correlate supervisor and specialist model clients using task-local context.
- `api/agent_platform/first_party_chat.py`: Attach aggregate callback telemetry and authenticated owner-scoped usage receipt endpoint.
- `api/agent_platform/native_workflows.py`: Correlate durable phase calls to origin and persist phase callback counts.
- `api/agent_platform/media_tools.py`: Correlate media gateway requests to origin.
- `api/main.py`: Record trusted origin and role metadata on gateway spans and ledger; expose admin-only lookup.
- `api/provider_gateway.py`: Record media model receipts and specific admission rejections; export safe cost and token attributes.
- `web/main.py`: Proxy fixed admin observation endpoint through existing authenticated allowlist.
- `web/frontend/src/admin.jsx`: Show per-case actual inference receipts, model mix and known costs; admin call-level table and export.
- `api/tests/test_native_harness_extensions.py`: Regression test correlation boundaries and request owner separation.
- `docs/codebase/FILE_INDEX.md`: Index new telemetry module.


## 2026-11-29 — Execution reliability P0/P1

- `apps/sandbox_runner/server.mjs`: Use system Python without site startup for trusted helper; retain privilege drop and offline filter; return nonce-bound bootstrap exit and known allocation ID only to authenticated control plane.
- `apps/sandbox_runner/computer_tool.py`: Probe both system and application Python under inherited syscall filter and check bounded shell execution.
- `api/agent_platform/computer.py`: Decode signed known-VM cleanup uncertainty and bootstrap exit codes.
- `api/agent_platform/computer_run.py`: Preserve VM identity for cleanup, reconcile known stale allocations on concurrency or spend denial, expose fixed bootstrap exit.
- `api/agent_platform/first_party_chat.py`: Return bootstrap exit metadata without VM ID.
- `api/agent_platform/native_workflows.py`: Type pre-dispatch validation failures, validate artifact dependencies, allow at most one corrected plan and prevent replay of uncertain dispatch.
- `api/agent_platform/artifacts.py`: Add typed spreadsheet generation with explicit numeric cells and formula map.
- `api/agent_platform/media_tools.py`: Partition daily modality allowances to prevent image failures starving speech; retain per-run limit and remove denied modalities.
- `api/agent_platform/harness.py`: Prefer native spreadsheet generation for supported documents and remove denied media tools.
- `api/agent_platform/adaptive_routing.py`: Avoid expensive recovery escalation on known terminal admission denials.
- `api/main.py`: Add bounded sandbox reservation aggregate and configured monetary limits to admin activity.
- `web/frontend/src/admin.jsx`: Show reservation exposure; use explicit native spreadsheet schema and add 200 shell cases with required execution receipts.
- `api/tests/test_harness_tool_acceptance.py`: Check bootstrap known-ID cleanup and no replay.
- `api/tests/test_shared_artifacts.py`: Check typed spreadsheet schema and numeric cell verification.
- `api/tests/test_native_harness_extensions.py`: Check typed workflow plan validation.

- `.github/workflows/scoped-sandbox-runner.yml`: Provision the production application interpreter path in CI, so the mandatory two-interpreter offline probe tests both interpreters rather than failing because the test fixture is absent.

## 2026-11-29 — V3 screenshot-driven work-output foundation

- `api/agent_platform/first_party_chat.py`: Filters checkpoint tool-call/empty AI messages; restores actual ready artifacts referenced by committed owner-scoped ledger rows. CI and production acceptance pending.
- `web/app.js`: Renders artifact cards and restored conversation outputs; hides diagnostic presets; compact tools; independent voice; visible cancellation request. CI and production acceptance pending.
- `web/frontend/src/PersonalTemplate.jsx`: Compact composer controls and consistent account menu copy; original voice artwork preserved. CI and production acceptance pending.
- `web/ui-v1.css`: Responsive artifact and tools styling with explicit hidden states. CI and production acceptance pending.
- `web/frontend/src/NativeMcpCenter.jsx`: Distinguishes disabled/expired/unavailable connections and clears stale selection on failure; no gate changes. CI and production acceptance pending.
- `web/account.js`: Invalidates consumed Google challenge, exposes signup retry and rejects stale render callbacks; no identity rule changes. CI and production acceptance pending.
- `web/frontend/tests/native-routing.spec.js`: Browser regression for restored outputs and blank rows. CI and production acceptance pending.
- `api/tests/test_first_party_chat.py`: Mocked owner-scoped history and artifact metadata regression. CI and production acceptance pending.

- `api/agent_platform/native_workflows.py`: adds authenticated native workflow listing with bounded owner-scoped records; no scheduler or wake-time invention. CI pending.
- `web/frontend/src/NativeGoals.jsx`: presents native work alongside existing goals, refreshes the list every 15 seconds while visible, reads actual phase receipts and downloadable outputs; requests cancellation and distinguishes confirmation. CI pending.
- `web/frontend/tests/native-routing.spec.js`: tests workflow list/detail and cancellation confirmation interface without paid inference. CI pending.

- `web/frontend/src/NativeMcpCenter.jsx`: Adds native file library using existing authenticated list and download routes; supports filtering and search, no active-content inline rendering. CI and rendered verification pending.
- `web/frontend/src/WorkspaceCenter.jsx`: Routes library open events to the native capability center only. CI and rendered verification pending.
- `web/frontend/src/PersonalTemplate.jsx`: Adds Library navigation alongside personal capabilities. CI and rendered verification pending.
- `web/frontend/src/UiIcon.jsx`: Adds consistent outline file glyph. CI and rendered verification pending.
- `web/frontend/src/workspace-center.css`: Refines capability center typography, progress, file filters and touch targets. CI and rendered verification pending.
- `web/account.css`: Removes auth-width constraints from signed-in settings and improves form readability; authentication dimensions remain unchanged. CI and rendered verification pending.
- `web/frontend/tests/native-routing.spec.js`: Adds library filtering and download-route browser regression. CI and rendered verification pending.

## 2026-11-29 — native V3 parity foundation

- `android/app/src/main/java/xyz/dragonzpyder/android/ApiRoutePolicy.java`: Restricts native workflow list/detail/cancel to explicit authenticated routes. CI and device verification pending.
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`: Preserves conversation history envelope and generated artifact receipts. CI and device verification pending.
- `android/app/src/main/java/xyz/dragonzpyder/android/MainActivity.java`: Restores nonblank history and outputs; connects native workflow readback, receipt details, cancellation and verified file library with platform save picker. CI and device verification pending.
- `android/app/src/main/java/xyz/dragonzpyder/android/NativeChatView.kt`: Adds native Compose inventory with search, file filters and recorded workflow progress; keeps voice action independent of draft and preserves orb. CI and device verification pending.
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonDesignTokens.kt`: Aligns core light/dark colors and DragonZpyder accent with web while retaining contrast-specific control outlines. CI and device verification pending.
- `android/tests/ApiRoutePolicyTest.java`: Adds route isolation tests for native workflow paths. CI and device verification pending.
- `android/app/src/androidTest/java/xyz/dragonzpyder/android/NativeNavigationDrawerTest.kt`: Updates drawer navigation regression to Activity and Library. CI and device verification pending.
- `android/app/src/test/java/xyz/dragonzpyder/android/DesignContractTest.kt`: Checks truthful workflow state labels. CI and device verification pending.


## 2026-11-29 — Launch readiness follow-up P0/P1

- `api/agent_platform/artifacts.py`: Raise production file-count limit to 1000, preserve 100 MiB owner bytes and 10 MiB file size, expose usage and typed quota rejections.
- `api/agent_platform/artifact_http.py`: Owner-scoped pagination and capacity reporting.
- `api/agent_platform/first_party_chat.py`: Persisted workflow acknowledgment and explicit incomplete response for blocked computer runs.
- `api/agent_platform/media_tools.py`: Read-only storage preflight and distinct provider rejection, provider return, and publication failure.
- `api/agent_platform/native_workflows.py`: Required acceptance fields at model tool boundary; preserve stored plan compatibility.
- `api/agent_platform/key_budget.py`: One read-only transient retry; distinguish invalid provider credential, throttling and HTTP failure.
- `api/provider_gateway.py`: Return trusted pre-dispatch media rejection code and record it.
- `api/staging_app.py`: Allow new fixed budget diagnostics.
- `apps/sandbox_runner/server.mjs`: Signed scoped inventory lookup using Railway SDK; never infer destruction from absence.
- `api/agent_platform/computer.py`: Verify scoped inventory response.
- `api/agent_platform/computer_admission.py`: Recover an exact matching stale unknown VM ID before confirmed destruction; keep monetary holds.
- `api/agent_platform/adaptive_routing.py`: Avoid escalation on known admission failures.
- `api/agent_platform/harness.py`: Trim supervisor instructions while preserving safety and receipt requirements.
- `api/agent_platform/runtime.py`: Classify failed artifact/media/schedule delivery as incomplete despite model prose.
- `api/agent_platform/run_telemetry.py`: Expose fixed incomplete reason codes.
- `api/main.py`: Admin read-only image credential/hard-cap check.
- `web/frontend/src/admin.jsx`: Explicit owner-selected generated-file cleanup, exact workflow fixture arguments, terminal known scheduling failure, image admission panel.
- `api/tests/test_native_harness_extensions.py`: Regression tests for required phase schema, false completion and read-only credential checks.
- `api/tests/test_shared_artifacts.py`: Production storage policy regression.


### Shared image credential and production compute allowance

- `api/agent_platform/media_policy.py`: use existing production OpenRouter inference credential for images; retain the existing approved production hard-key ceiling.
- `api/provider_gateway.py`: validate shared image key using the same approved production ceiling as native parent jobs.
- `api/main.py`: display effective sandbox admission ceilings and verify actual image credential policy.
- `api/agent_platform/computer_admission.py`: optional explicit production daily ceiling floors; retain per-session holds and all unresolved allocation accounting; log numeric exposure on denial.
- `api/agent_platform/first_party_chat.py` and `api/agent_platform/native_workflows.py`: use common environment-derived compute policy.
- `api/tests/test_native_harness_extensions.py`: test shared credential and production allowance isolation.


## 2026-11-29 — Repair application Python bootstrap

- `apps/sandbox_runner/computer_tool.py`: use verified system interpreter with `-I -B -S`; explicitly add root-owned, version-matched installed package directory after seccomp. Probe identical execution argv, actual package imports and socket denial; fixed exit categories 102–105 distinguish directory, missing package, socket and import failures.
- `apps/sandbox_runner/server.mjs`: build dependencies with the system Python version and validate trusted directories, retain UID/GID drop, no-network policy and mandatory bootstrap.
- `.github/workflows/scoped-sandbox-runner.yml`: install production package list, run exact launcher as UID/GID 10001, verify isolation and actual Python and shell output.

## 2026-11-29 — P0 admission and durable phase reliability

- `api/agent_platform/computer_admission.py`: production caps outstanding exposure rather than summing estimates for destroyed VMs; original estimates and uncertain holds retained; no billing migration required.
- `api/agent_platform/computer_run.py`: bound stale reconciliation to three seconds; preserve admission rejection rather than timeout.
- `api/main.py`: expose effective sandbox exposure mode in admin diagnostics.
- `web/frontend/src/admin.jsx`: label outstanding exposure separately from daily limits and historical estimates.
- `api/agent_platform/media_tools.py`: production daily call allowance 60 per modality, staging 12, per-run 4 and provider USD cap unchanged; release exact pending attempt on trusted predispatch denial; log fixed rejection categories.
- `api/agent_platform/native_workflows.py`: version-2 phase prompt requires exact answer after tool work; whole-answer formatting normalization only; independent artifact checks preserved.
- `api/tests/test_native_workflows_postgres.py`: version-2 plan regression.
- `api/tests/test_native_harness_extensions.py`: phase formatting, media count and production admission mode regression.
- `api/tests/test_shared_artifacts_postgres.py`: exercise destroyed reservation release, unknown holds and nonproduction accounting against PostgreSQL.
- `docs/codebase/IMPLEMENTATION.md`: describe policy and live verification limits.



### 2026-11-29 — First-party Discord browser login and OAuth routing
- `api/identity/provider_http.py`: browser Discord OAuth returns through the canonical web origin, with a separate browser-bound challenge cookie and fixed success/error redirects; existing eligible provider subject lookup is preserved. Google validation runs off the event loop and denial logs identify the stage without logging credentials. No new Discord registration or email merging.
- `web/main.py`: allow the exact first-party Discord browser start/callback routes and preserve mobile/Discord challenge cookies in the first-party proxy; legacy cookies remain excluded.
- `web/frontend/src/AccountTemplate.jsx`: add Discord login initiation from the canonical web origin, validate the returned Discord authorization URL, and navigate only to the expected provider.
- `api/tests/test_identity_provider_http.py`: synthetic regression for browser callback, challenge binding, existing account session and replay rejection.
- `web/tests/test_native_first_party_proxy.py`: synthetic regression for callback routing, cookie forwarding and origin rejection.
- `api/identity/MOBILE_OAUTH_RELEASE.md`: record production browser redirect and Android configuration boundaries.
- Verification: source changes and regression tests; actual provider-console registration, authenticated browser/device acceptance, and deployed commit verification remain required. Discord new-account registration needs a separate reviewed identity schema and role-policy migration.

### 2026-11-29 — Google registration diagnostics
- `api/identity/native_signup.py`: log fixed categorical denial reasons (configuration, verified proof, provider or email collision, unique/check constraint), never identifiers, tokens or DB exception contents. Authorization and collision rejection are unchanged.
- `api/tests/test_identity_native_signup.py`: assert distinct collision reasons and absence of provider subject/email in log output. CI and production retry required.

### Frontend audit — Library reuse and workspace routes
- `web/frontend/src/WorkspaceControls.jsx`: Route native tools and business workspaces to supported destinations and clarify Library attachment intent.
- `web/frontend/src/NativeMcpCenter.jsx`: Add an authenticated Library-to-composer attachment action for reusable files.
- `web/frontend/src/workspace-controller.js`: Reuse existing artifact IDs without uploading bytes again, preserving session and ownership validation.

### Frontend audit — public and account surfaces
- `web/frontend/src/HomeTemplate.jsx`: Provide responsive mobile navigation and accurately distinguish first-party Personal features from future roadmap.
- `web/account.css`: Refine authentication glass surfaces, brand controls and scrollable settings shortcuts.
- `web/frontend/src/AccountTemplate.jsx`: Order settings shortcuts to follow actual dashboard sections.

### Frontend audit — native Android alignment
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`: Honor server-advertised automatic tools for ledger-backed native Android streams.
- `android/app/src/main/java/xyz/dragonzpyder/android/MainActivity.java`: Expose cached history during Android execution and pass automatic-tools flag when supported.
- `android/app/src/main/java/xyz/dragonzpyder/android/NativeChatView.kt`: Keep drawer browsable during requests and constrain native inventory scrolling to screen height.
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonDesignTokens.kt`: Align Android background, surface and orange accent colors with the web design tokens.


## 2026-12-05 — Canonical Luminous V4 shell, prototype parity increment
- `web/frontend/src/LuminousShell.jsx`: presentation-only top bar, data-driven rail and prototype-inspired welcome actions; no requests, capability grants or demo fixtures. Accepts authorized controller callbacks and retains a stable host element.
- `web/frontend/src/PersonalTemplate.jsx`: delegates shell presentation and V4 welcome to LuminousShell while preserving existing controller, session, request, composer, transcript and secondary workspace behavior; retains V3 rollback.
- `web/frontend/src/design-tokens.css`: scoped glass search, active rail and responsive four-card welcome presentation; reuses existing theme/appearance variables and respects reduced motion.
- `web/frontend/tests/ui.spec.js`: update layout assertions for both welcome variants and add V4 navigation/welcome and V3 rollback regression.
- `web/frontend/tests/native-routing.spec.js`: retain unavailable-runtime disabled quick actions and new conversation welcome assertions for the current presentation.
- Validation: source transformation and anchors inspected; production build, browser screenshots, integrated tests and authenticated acceptance remain pending. No backend, permission, production deployment or Android changes.

## 2026-12-05 — Consumer prototype sidebar and composer alignment
- `web/frontend/src/PersonalTemplate.jsx`: V4 places New chat next to Chats, preserves existing new-chat ID and action, exposes an authenticated project-folder management shortcut, adds conversation row icon/title markup, and exposes the existing Tasks workspace from the composer. V3 markup and callbacks retained. No new request or execution authority; project shortcut does not simulate folder contents.
- `web/frontend/src/design-tokens.css`: port responsive sidebar/header/search/history styling and restrained composer focus glow from the original consumer prototype using existing bounded appearance variables. No unscoped CSS.
- `web/frontend/tests/native-routing.spec.js`: existing owner-scoped project fixture exercises sidebar management entry and verifies draft preservation across Tasks navigation.
- Prior shell revision passed core, documentation and web CI; new head requires fresh checks. No authenticated screenshots or deployment.

## 2026-12-05 — Luminous assistant and context panel
- `web/frontend/src/LuminousShell.jsx`: separate right pane with Assistant/Context views, factual controller-derived runtime status, draft file and active request counts, and existing workspace links; no demo records or capability grants.
- `web/frontend/src/PersonalTemplate.jsx`: shared V4 navigation callback and controller-derived right-pane props; preserves composer focus and draft when closing the pane.
- `web/frontend/src/design-tokens.css`: scoped responsive right-pane styling and active tab indicators using existing appearance variables.
- `web/frontend/tests/ui.spec.js`: checks pane switching and draft retention.
- Integrated web CI and authenticated visual acceptance pending for this head.

## 2026-12-05 — Native V4 transcript, artifacts and task workspace
- `web/frontend/src/PersonalTemplate.jsx`: V4 transcript includes role/status presentation and explicit response-bound file cards, using only validated artifact metadata on existing response/workflow rows. Deduplicate row outputs against conversation inventory by ID; do not infer provenance. Existing progress-card files, Markdown, approval, recovery and owner-scoped preview/download pathways retained. Artifact tile markup shared across both layouts.
- `web/frontend/src/NativeGoals.jsx`: prototype-inspired workflow/goal cards, recorded phase states and timeline, and New task in chat entry. All list/inspect/cancel/resume requests retain existing authenticated paths, CSRF, validation and confirmation. No schedule creation in this component.
- `web/frontend/src/NativeMcpCenter.jsx`: embedded Tasks routes New task through existing close-to-chat handler; no new request.
- `web/frontend/src/design-tokens.css`: V4-scoped transcript, file tiles, responsive card and phase timeline presentation using existing appearance tokens.
- `web/frontend/tests/native-routing.spec.js`: checks explicit workflow output file placement and deduplication, phase acceptance/running/waiting display and return-to-chat focus.
- CI and authenticated visual comparison pending for current revision. No backend API or deployment changes.

## 2026-12-05 — Files, Apps, Memory and Approvals prototype migration
- `web/frontend/src/NativeMcpCenter.jsx`: V4 library adds file-category filters and responsive grid/list selection using actual authenticated inventory and existing preview, revision, attach and download operations. Apps adds provider/account search, actual account counts and integration cards; existing OAuth, account selection, scope and disconnect remain authoritative.
- `web/frontend/src/PersonalTemplate.jsx`: embedded memory gains a hero, actual recall/storage counts, search and recall filters; existing explicit consent and owner-scoped operations retained. Invalid memory list is reported, not rendered as an empty success. Embedded approval queue adds count and authority boundary, refresh and explicit expansion of exact action arguments before exposing existing decision controls. No new approval authority or resolved history is fabricated.
- `web/frontend/src/design-tokens.css`: bounded V4 file tiles, integration cards, memory hero/list and approval detail styling with responsive layout.
- `web/frontend/tests/native-routing.spec.js`: exercises file category and layout selection, provider search without losing native connection selection, and read-only recall filter.
- `web/frontend/tests/ui.spec.js`: exercises exact-action review before showing approval controls, preserving existing Kernel decision authority.
- Previous transcript/Tasks revision passed core, documentation and web CI. New revision requires validation; no authenticated screenshot comparison or production deployment.

## 2026-12-05 — Reconcile V4 with concurrent MCP authority changes
- Preserved upstream exact action approval UI and finite workflow connector grant review, expiry, revocation and authorization while carrying forward PR #288 presentation changes onto current develop. No permission expansion, backend change, or production deployment. New head requires CI and authenticated visual acceptance.

## 2026-12-05 — V4 project folder sidebar inventory
- `web/frontend/src/PersonalTemplate.jsx`: load actual owner-scoped project records in chat, render expandable folders and native conversation links, refresh on return from manager, abort requests on unmount. No new API or authorization.
- `web/frontend/src/design-tokens.css`: responsive folder styles. `web/frontend/tests/native-routing.spec.js`: verify newly created project appears in sidebar and expands on return. CI pending.

## 2026-12-05 — V4 Computer owner allocation projection
- `api/agent_platform/first_party_chat.py`: read-only authenticated `GET /v2/personal/computer/allocations` returns aggregate outstanding owner allocation records and retained-lease subset. No runner identifiers, session secrets, other-owner data, provider calls, allocation, mutation or budget changes. Timeout and missing schema fail closed. Recorded state is not a live computer probe.
- `web/frontend/src/PersonalTemplate.jsx`: Computer surface displays real reserved/active/uncertain records and retained subset, refreshes only while open/visible, aborts on unmount, distinguishes missing status from zero, and uses existing chat/files navigation.
- `web/frontend/src/design-tokens.css`: responsive Computer hero. `api/tests/test_native_harness_extensions.py` and `web/frontend/tests/native-routing.spec.js`: owner-scope, unavailable ledger, read-only refresh and navigation fixtures. CI/live acceptance pending.
- Direct manual terminal, session start/stop, storage/CPU telemetry and interactive browser remain unavailable; no live runtime qualification or deployment.

- `api/tests/test_native_harness_extensions.py`: exercise owner-only Computer allocation aggregation, bounded query timeout and failure as HTTP 503.

## 2026-12-05 — Declarative V4 response presentation
- `web/frontend/src/GenerativeUI.jsx`: bounded v1 JSON metrics, nonnegative bars and local checklists; exact allowlisted keys and types, at most three top-level complete dz-ui blocks, malformed blocks stay Markdown. No arbitrary HTML, external URLs, code, actions, tool calls or server writes.
- `web/frontend/src/PersonalTemplate.jsx`: extract only completed V4 assistant Markdown, retain original response for copy and history, preserve ordinary Markdown fallback.
- `web/frontend/src/design-tokens.css`: scoped responsive generated metrics, bars and checklist styles.
- `api/agent_platform/harness.py`: optional text-response guidance for the native DragonZpyder product; no new tool, authority or transport.
- `web/frontend/tests/native-routing.spec.js`: fixture verifies rendered metrics, local checklist interaction and invalid-key fallback.
- CI and live-model acceptance pending; this is bounded presentation, not an arbitrary application builder or backend action protocol.

## 2026-12-05 — Version-2 generative UI component catalog and semantic selection
- `web/frontend/src/GenerativeUI.jsx`: version-1 compatibility; version-2 exact schemas for table, line, donut, timeline, cards, accordion, form, calculator and one-level layout in addition to metrics/bar/checklist. Bounded typed values, strict keys, at most three complete fenced objects, max four non-layout children per layout; reject invalid nesting, nonfinite/out-of-bound values, unsupported actions and expressions. Trusted React/SVG primitives, accessible tabular chart values, local-only form/checklist/calculator state, fixed arithmetic operations. No tool execution, links, arbitrary code, styling, network, form submission, persistence or permissions.
- `web/frontend/src/design-tokens.css`: responsive cards, scrollable tables, charts, timeline, controls, expandable details and dashboard stacking, with app theme tokens.
- `api/agent_platform/harness.py`: native text-only semantic selection guidance and exact schema catalog; prefer ordinary Markdown where sufficient, avoid redundant or decorative visuals, choose appropriate chart semantics, label assumptions and preserve authorization boundaries. No regex routing of intent or added tool authority.
- `web/frontend/tests/native-routing.spec.js`: rich component fixture covering all twelve types, invalid nested layouts/actions/zero-total composition/arbitrary calculator operation, exact table values, local interactions and mobile stacking.
- `api/tests/test_native_harness_extensions.py`: capture harness constructor and verify all twelve selection descriptions, native text-only scope and absence of new tools.
- Baseline version-1 candidate passed all four checks. New revision needs CI and real-model selection/visual validation. No deploy.

## 2026-12-05 — Version-3 governed questionnaire reply widgets
- `web/frontend/src/GenerativeUI.jsx`: version-3 reply_choices, reply_form and reply_checklist schemas, compatible earlier presentation types, explicit selection, bounded visible values and fixed JSON-to-chat draft serialization. Reject extra action/destination/command fields and version-2 layouts containing version-3 children. No direct dispatch, external action, persistence or hidden payload.
- `web/frontend/src/PersonalTemplate.jsx`: pass a trusted host staging callback only from completed native assistant messages in the visible non-archive conversation, bound to current session, conversation ID and selection version. No callback for pending, error, user, legacy or archive content.
- `web/frontend/src/workspace-controller.js`: recheck trusted origin and availability at staging, preserve existing draft, attachment and capability selections, stage editable text and focus composer. Ordinary explicit Send uses existing authorization and request path; widget itself performs no request. Reject busy, recovered, stale or mesh views. Fixed reply prefix is not an exact privileged confirmation command.
- `web/frontend/src/design-tokens.css`: responsive reply preparation and visible choice selection styles.
- `api/agent_platform/harness.py`: teach semantic selection of reply versus local-only widgets, exact version-3 schemas, ordinary question preference, user review and existing approval paths.
- `web/frontend/tests/native-routing.spec.js`: verify all three reply types, invalid action and version nesting, draft preservation, conversation isolation, zero requests until explicit Send, and original conversation request body.
- `api/tests/test_native_harness_extensions.py`: verify reply catalog and explicit confirmation guidance remain native text-only.
- V2 baseline passed four CI checks. New candidate requires fresh checks and live-model/visual qualification. Governed reply staging is not a general-purpose action protocol, persistent widget state or automatic execution.

## 2026-12-05 — Version-4 source-bound live records
- `web/frontend/src/LiveRecords.jsx`: fixed five-source allowlist (native workflows, file metadata, project folders, computer allocation ledger, active connected account metadata). User-initiated same-origin GET only, validated bounded projections, no model-supplied route/query/ID/method, no automatic provider/tool calls, no secrets, no raw connector content or mutations. Explicit load/refresh, timeout/abort, origin/session/selection check, clear on surface/chat/account change, source and read timestamp, distinguish recorded state from live telemetry. Native workspace navigation uses trusted fixed destinations.
- `web/frontend/src/GenerativeUI.jsx`: exact version-4 live_records schema and layout compatibility, earlier versions retained; source-bound label distinct from generated values.
- `web/frontend/src/PersonalTemplate.jsx`: provide origin and trusted navigation only in the visible native chat, suppress on archive/mesh/pending/error/secondary surface; reuse existing composer staging guard.
- `web/frontend/src/design-tokens.css`: responsive source label, read/refresh controls, bounded record list.
- `api/agent_platform/harness.py`: semantic selection guidance for actual account records, source-specific scope, no claim of retrieval before user loads, no substitution for required agent-side research, no authorization from generated components.
- `web/frontend/tests/native-routing.spec.js`: five-source fixture, reject arbitrary endpoint/source/mixed version, explicit load, read-only methods, bounded projections, failure clears stale data, native workspace navigation and conversation isolation.
- `api/tests/test_native_harness_extensions.py`: verify native text-only live source catalog and explicit-load guidance.
- V3 candidate passed all five CI checks. V4 live-read candidate requires fresh CI and authenticated/live-model acceptance. No direct MCP content read, action binding, subscription, persistent widget state or deployment.

## 2026-12-05 — Receipt-scoped tab-session widget memory
- `api/agent_platform/first_party_chat.py`: restore stable widget request identity only for a unique exact assistant answer and owner-scoped completed ledger receipt; duplicate answers or receipts and invalid IDs fail closed. No new endpoint, schema or authorization.
- `web/frontend/src/workspace-controller.js`: propagate trusted request identity for completed ledger-backed native responses and history, clear widget memory on session replacement/logout.
- `web/frontend/src/WidgetState.jsx`: explicit opt-in memory for validated supported widget values, keyed by authenticated session object, conversation, request receipt, component position and exact schema. Bounded to 128 entries in memory, no localStorage, server writes, text-field persistence, automatic submission or durable storage. Explicit forget; no reuse across sign-in sessions or reloads.
- `web/frontend/src/GenerativeUI.jsx`: remember supported checklist, calculator, reply choices/checklist and forms without text fields. Existing review-to-composer and tool authority unchanged; live records not remembered.
- `web/frontend/src/PersonalTemplate.jsx`: supply per-response receipt identity and widget position to native UI.
- `web/frontend/tests/native-routing.spec.js`: verify cross-chat isolation, restored opt-in state, forget, no free-text memory, no automatic submissions and reload clearing.
- `api/tests/test_first_party_chat.py`: test unique exact history receipt projection and reject ambiguous matches.
- CI pending; this is session memory, not durable account-level widget storage. Direct governed action binding remains pending.

## 2026-12-05 — Shared exact external action review in generated UI
- `web/frontend/src/McpActionReview.jsx`: single trusted exact-action review component shared by Apps and chat. Fixed owner-scoped approval-store reads; explicit inline load, backend-owned action IDs, digest, tool, account, full arguments, required scopes, expiry, state and bounded provider questions; explicit approval confirmation or rejection through existing CSRF-checked endpoints. Origin/session and request-generation guards prevent stale inline UI use; supplementary browser in-flight lock, no automatic POST retry, fail closed on ambiguous response, authoritative server claim/digest/live authorization unchanged. Account-wide view, not conversation-scoped action authority. No model-generated endpoint, parameters or decisions.
- `web/frontend/src/NativeMcpCenter.jsx`: reuse the shared action review, preserving existing provider continuation and account management.
- `web/frontend/src/GenerativeUI.jsx`: exact top-level version-5 action_review schema; reject added action IDs, arguments, digests and nested layout use.
- `api/agent_platform/harness.py`: semantic selection guidance for genuine recorded action review and provider questions; clarify user confirmation, account scope, no invented requests and no independent provider-effect verification.
- `web/frontend/tests/native-routing.spec.js`: synthetic approval fixture verifies explicit load, injected schema rejection, dismiss/confirm behavior, original and rotated digests, exact provider answers, CSRF, uncertain outcome handling, chat isolation and shared Apps cancellation.
- `api/tests/test_native_harness_extensions.py`: check native-only action review guidance and authorization boundary.
- Synchronized current develop into feature branch through PR #293 (feature branch destination only). Previous widget-memory revision passed five CI checks. New integrated revision requires fresh CI and authenticated provider/visual acceptance. No deployment, new action authority, automatic action preparation, arbitrary MCP data binding or durable widget state.

## 2026-12-05 — Version-6 receipt-bound UI and provisional streaming
- `web/frontend/src/GenerativeUI.jsx`: preview mode extracts complete validated static presentation fences only (metrics/bar/table/line/donut/timeline/cards and static-only layouts). Interactive, source-bound, approval and receipt widgets remain literal until final rendering; no preview requests, mutations, persistence or execution. Add exact version-6 execution_records schema, current-turn trusted lifecycle store/receipt rendering with bounded names and failure counts, no model-supplied evidence.
- `web/frontend/src/PersonalTemplate.jsx`: provisional preview label and final-key reconciliation; existing stream reset removes provisional content; no origin/stage/navigation/evidence binding to previews. Final current-response evidence comes from trusted transcript metadata.
- `api/agent_platform/first_party_chat.py`: project bounded privacy-minimal execution receipt metadata from unique exact owner/conversation-scoped completed ledger match; reject ambiguous and malformed matches; omit raw results, arguments, private state and unverified objectives.
- `web/frontend/src/workspace-controller.js`: restore current-response execution receipt from the authenticated history projection; preserve the existing SSE and request recovery mechanism.
- `api/agent_platform/harness.py`: semantic selection of execution_records, provisional presentation and final-only interactive components; no raw MCP result binding or invented execution evidence.
- `web/frontend/tests/native-routing.spec.js`: controlled SSE fixture verifies split/incomplete fence, valid preview, action and receipt suppression, no unsolicited approval read, reset, and canonical final receipt rendering.
- `api/tests/test_first_party_chat.py`: bounded unique receipt metadata projection and raw payload exclusion regression.
- `api/tests/test_native_harness_extensions.py`: verify native-only receipt and streaming guidance.
- Fresh CI and live authenticated acceptance pending. Existing streaming transport and privacy contract unchanged. No arbitrary connector result exposure, direct new tool execution, dynamic subscriptions, or deployment.

## 2026-12-12 — Configuration-only MCP onboarding (PR #358)

- `api/agent_platform/mcp_connections.py`: Allow validated per-provider OAuth configuration and metadata-only grants without a predefined read tool.
- `api/agent_platform/mcp_broker.py`: Permit empty capability sets exclusively for metadata-only validation; preserve executable grant validation.
- `api/agent_platform/mcp_host.py`: Use metadata-only validation when opening the SDK session for advertised catalogs.
- `api/agent_platform/mcp_network_boundary.py`: Restrict empty grants to signed catalog operations across the isolated host boundary.
- `api/agent_platform/mcp_managed_catalog.py`: Bind live-discovered actions for providers without reviewed reads and rank advertised descriptions.
- `api/agent_platform/tool_relevance.py`: Include optional advertised capability descriptions in app search relevance.
- `api/main.py`: Add admin-only provider configuration validation and running registry metadata.
- `web/main.py`: Add CSRF-guarded provider-specific Railway desired configuration registration.
- `web/frontend/src/admin.jsx`: Add provider registration form and running registry in admin Configuration.
- `api/tests/test_dynamic_mcp_onboarding.py`: Cover configuration-only provider registration, empty metadata grant and discovery authorization.

## Verified Google import sign-in

- `api/identity/provider_http.py`: Resolve eligible pending imported accounts through a fresh exact Google proof and a receipted activation transaction before session creation.
- `api/identity/schema_verified_google_import_activation.sql`: Install narrowly scoped schema-owner activation function without broadening direct account updates or generic approval grants.
- `api/tests/test_identity_provider_http.py`: Exercise automatic activation, legacy migration fallback, and denied activation without issuing a session.
- `api/tests/test_identity_activation_postgres.py`: Exercise real PostgreSQL receipt constraints, repeated activation, blocked accounts and restricted role permissions.


## GitHub installation onboarding

- `api/agent_platform/mcp_connection_http.py`: Add session- and owner-scoped GitHub setup readiness endpoint backed by bounded existing provider metadata, no-store responses and fixed GitHub installation URL; distinguish confirmed empty from unknown access. No expanded provider authority.
- `api/agent_platform/mcp_managed_catalog.py`: Return setup guidance when the existing provider inspection confirms no visible installations; retain live provider permission semantics and direct users to Connected Apps.
- `web/frontend/src/NativeMcpCenter.jsx`: Display GitHub installation/repository readiness, safe provider links and rechecks on focus or user request; require verified access and explicit inline continuation in the originating conversation.
- `api/tests/test_mcp_github_boundary.py`: Add readiness and owner/revocation regression cases, including empty, partial, denied and positive provider inventories.
- `web/frontend/tests/native-routing.spec.js`: Exercise installed-versus-authorized state and explicit continuation without replay after repository verification. CI and second-user live acceptance pending.


## Native composer discovery and OAuth return UX

- `web/frontend/src/WorkspaceControls.jsx`: Show searchable live provider catalog and owner-scoped connected-account status in composer; select an existing eligible opaque alias or open the relevant app setup; retain attachment and task controls without automatic OAuth or permission grants.
- `web/frontend/src/PersonalTemplate.jsx`: Route composer setup through the native Apps surface, carrying selected provider focus without creating another overlay; keep legacy fallback and existing selection indicator.
- `web/frontend/src/NativeMcpCenter.jsx`: Focus requested app and avoid duplicate connect buttons for active providers; keep independent account authorization controls and exact approval reviewer.
- `web/workspace.css`: Bound and compact composer discovery scrolling and app search across viewports without changing authorization.
- `web/frontend/src/McpActionReview.jsx`: Separate actual pending records from collapsed recent terminal/executing history; preserve exact argument review, state guards and explicit one-shot decisions.
- `api/agent_platform/mcp_connection_http.py`: Redirect successful browser OAuth's clean authenticated landing to the native Apps page instead of returning raw HTML; existing state, PKCE, session checks and native completion remain intact.
- `api/tests/test_mcp_connections.py`: Assert callback redirect chain and clean native Apps destination without token exposure.
- `web/frontend/tests/native-routing.spec.js`: Verify connected and available app discovery/filtering and collapsed historical action review; retain existing permission and continuation tests. CI and live acceptance pending.

## 2026-12-12 — FE-00 reproducible frontend dependency graph
- `web/frontend/package-lock.json`: commit the actual npm-generated lockfile, verified against the CI SHA-256 4df1d70394fa41b5996aa72edb48ac7cc179b98987baac5fa2fe5a923a787e8d and unchanged root package manifest.
- `.github/workflows/web.yml`: use npm ci consistently in Linux and Windows build and browser qualification; remove the temporary lock generation step.
- `web/Dockerfile`: copy the manifest and lockfile before npm ci so the production build resolves the same dependency graph.

## 2026-12-13 — FE00 production Web image qualification
- `web/frontend/scripts/check-build.mjs`: keep cross-service font-enum parity mandatory in full repository CI and validate all bundled fonts and local assets in the explicit web-only image build.
- `web/Dockerfile`: declare its restricted build context explicitly for the tests instead of attempting to read API source outside the image context.
- `.github/workflows/web.yml`: build the actual production Docker image from the deployed web/ service root on CI to catch context-only build failures.

## 2026-12-12 — FE-05/09 Android Surface discovery increment
- `api/agent_platform/surfaces/android.py`: Describe only native Compose-supported presentation capabilities, explicitly excluding Web GenUI.
- `api/agent_platform/surfaces/__init__.py`: Register Android text Surface independently from Web and voice.
- `api/tests/test_surface_registry.py`: Verify Android text discovery, voice exclusion and lazy identity import boundary.
- `api/tests/test_native_harness_extensions.py`: Assert Android tools are isolated from Web, direct API, voice and Operly harnesses.
- `android/app/src/main/java/xyz/dragonzpyder/android/DragonApi.java`: Identify the Android client on native ordinary and streaming Personal chat requests.
- `android/app/src/main/java/xyz/dragonzpyder/android/ApiRoutePolicy.java`: Restrict the presentation marker to native first-party chat routes.
- `android/app/src/test/java/xyz/dragonzpyder/android/DesignContractTest.kt`: Test Android marker selection and exclusion from unrelated routes.
Source-grounded discovery only, not native interactive GenUI or signed APK acceptance. Voice remains separate. Existing APKs without a marker retain ordinary text behavior.

### FE08 — Native appearance editor and local preview
- `web/frontend/src/AppearanceSettings.jsx`: shared local preview and explicit discard control for account preferences, including embedded editor mode.
- `web/frontend/src/GenerativeUI.jsx`: allowlisted top-level native editor with origin checks and no generated mutation parameters.
- `web/frontend/src/PersonalTemplate.jsx`: supply the existing account appearance controller to authorized response widgets and account settings.
- `web/frontend/src/design-tokens.css`: scoped preview style tokens that never modify the real workspace before save.
- `api/agent_platform/surfaces/web.py`: document the precise Web-only appearance editor contract and explicit save requirement.
- `web/frontend/tests/native-routing.spec.js`: browser regression for local preview, discard, revision-checked save and rejection of injected patch values.
- `api/tests/test_native_harness_extensions.py`: verify the Web-only appearance editor is advertised without generated mutation values.

### FE06/07/10/11 — Mutation uncertainty, evidence filters and staging frontend acceptance
- `web/frontend/src/NativeMcpCenter.jsx`: single-flight account changes and stale catalog after an unconfirmed mutation, requiring fresh provider records before another change.
- `web/frontend/src/NativeGoals.jsx`: visibly distinguish stale phase receipts and block repeating uncertain stop or resume until a fresh workflow read.
- `web/frontend/src/admin.jsx`: validate correlation identifiers and date range locally before submitting read-only evidence requests.
- `web/frontend/scripts/live-acceptance.mjs`: opt-in staging-only frontend case for returning login, draft reload, local appearance edits, revision readback, cross-owner isolation and cleanup.
- `web/frontend/tests/native-routing.spec.js`: regression that prevents replaying uncertain workflow stop and requires refreshed records.


## 2026-12-12 — Provider identity and app catalogue correction
- `web/frontend/src/UiIcon.jsx`: trusted local GitHub mark and shared provider display names, with a generic fallback for unknown provider IDs; no authorization changes.
- `web/frontend/src/NativeMcpCenter.jsx`: use branded provider identity in connected and available app cards; show catalogue before action review while retaining the review queue.
- `web/frontend/src/WorkspaceControls.jsx`: compact branded provider picker, preserve connected/selected state separately from brand identity.
- `web/workspace.css`: prevent scrollable composer menu children shrinking and truncate long descriptions without removing their accessible text.
- `web/frontend/src/design-tokens.css`: constrain app card width and use theme-appropriate branded marks.
- `web/frontend/tests/native-routing.spec.js`: mocked browser regression for provider mark and compact viewport menu layout; CI and live signed-in verification pending.


## 2026-12-12 — Research desk workspace composer, first candidate
- `api/agent_platform/first_party_chat.py`: additive owner/project layout records, validated three-panel schema, revision checks, prior layout, and current project conversation membership check inside the existing project lock; uses canonical browser session/CSRF and no execution grants.
- `api/agent_platform/surfaces/web.py`: Web-only bounded workspace layout proposal guidance; explicit preview and user scope choice, no model CSS or mutation.
- `api/tests/test_product_appearance.py`: mocked DB regression for layout validation, membership, owner/project isolation, revisions and undo.
- `api/tests/test_fastapi_gateway.py`: route inventory for the new first-party project layout GET/PATCH.
- `web/frontend/src/workspace-layout.js`: pure validator, bounded panel edits and existing recorded-source hash verification factored for reuse.
- `web/frontend/src/WorkspaceDesk.jsx`: compose three trusted panes around the existing chat, local draft and chat override, explicit project save/undo, conflict handling, editable response tables and hash-matched sources. No new execution state or file system.
- `web/frontend/src/PersonalTemplate.jsx`: preserve the chat subtree; wire exact final-response proposals and a manual preview control; share recorded-source verification.
- `web/frontend/src/GenerativeUI.jsx`: exact version-seven top-level workspace layout schema and origin-bound preview action; no automatic mutation.
- `web/frontend/src/design-tokens.css`: bounded workspace panel grid and mobile stack, focus and resize/move control styles.
- `web/frontend/tests/native-routing.spec.js`: mocked browser journey for proposal, invalid layout, keyboard arrangement, local edits, draft, source evidence, cancellation, project save, reload, undo and project separation. CI/live signed-in evidence pending.


## 2026-12-13 — Adaptive workspace registry and task-local composition
- `api/agent_platform/first_party_chat.py`: validate 2–5 unique trusted panel IDs including mandatory chat; existing project revisions remain compatible.
- `api/agent_platform/surfaces/web.py`: advertise available native and GenUI panel types and bounded final-response automatic layout proposals; manual preview stays distinct.
- `web/frontend/src/workspace-layout.js`: trusted component descriptors and validated direct movement.
- `web/frontend/src/WorkspaceDesk.jsx`: compose registered conversation data panels, preserve mounted work-area edits, bounded current-response automatic previews, user lock/cancel and drag reorder; never auto-save.
- `web/frontend/src/GenerativeUI.jsx`: validate and render manual fallback for the automatic layout proposal type.
- `web/frontend/src/PersonalTemplate.jsx`: wire existing artifact and execution views into the workspace; expose automatic layout toggle.
- `web/frontend/src/design-tokens.css`: drag affordance and explicit hidden-panel behavior.
- `api/tests/test_product_appearance.py`: variable panel validation coverage.
- `web/frontend/tests/native-routing.spec.js`: browser fixture for optional panels and no automatic replay of restored proposals. CI and live acceptance pending.


## 2026-12-13 — MCP Apps discovery and independent catalog concurrency
- `api/agent_platform/mcp_host.py`: modern SDK discovery validates MCP Apps visibility and reports a bounded UI presence flag without exposing raw resource identifiers or granting render/execution authority; app-only tools excluded from model discovery and modern invocation recheck.
- `api/agent_platform/mcp_managed_catalog.py`: carry live presence flags through the existing authorized catalog/cache, mark renderer unavailable, and overlap at most two independent metadata-only provider lookups with per-provider failure isolation.
- `api/tests/test_mcp_host.py`: synthetic app metadata, visibility, malformed URI and compatibility regression tests.
- `api/tests/test_dynamic_mcp_onboarding.py`: synthetic catalog presence flag and actual overlap/partial failure tests; no production or live provider evidence.


## 2026-12-13 — Reviewed MCP App resource boundary
- `api/agent_platform/mcp_host.py`: internal exact reviewed UI resource retrieval, freshly check tool-to-resource association on the same SDK connection, strict MIME/URI/size checks and digest, block UI resources in generic model-facing primitive reads. No public API or renderability claim.
- `api/agent_platform/mcp_network_boundary.py`: dedicated isolated app resource operation using existing signed grant and bounded transport.
- `api/tests/test_mcp_host.py`: synthetic resource identity, live association, MIME and size failures, app-only visibility and model text-path separation.


## 2026-12-13 — Mixed capability graph concurrency
- `api/agent_platform/harness.py`: instruct the existing graph to batch independent authorized reads, computations and surface discovery only when supported; preserve dependencies, write safety and individual failure evidence.
- `api/tests/test_harness_tool_acceptance.py`: actual Deep Agents graph fixture issuing two managed MCP reads, native synthetic read and real Web Surface discovery in one message; event barrier proves overlapping reads and shared quota rejects a third operation. Remote transport mocked, no live concurrency claim.


## 2026-12-13 — Combined candidate capability discovery and automatic layout regression
- `api/agent_platform/surfaces/web.py`: machine-readable available workspace components and bounds; honest disabled MCP Apps host flag, in the existing Surface tool.
- `api/tests/test_surface_registry.py`: verify exact trusted component inventory and disabled host flag.
- `web/frontend/tests/native-routing.spec.js`: mocked fresh-response native stream fixture for automatic layout activation and cancellation lock without explicit preview click; no live provider claim.


## 2026-12-13 — Official MCP Apps browser host and isolated read integration
- `web/frontend/package.json` and `package-lock.json`: pin ext-apps 2.1.0 using actual npm resolution in read-only CI (probe run 49078648751), verify official AppBridge exports.
- `api/agent_platform/mcp_host.py`: separate host-only UI association discovery and app-audience reviewed read invocation through existing exact schema/receipt broker.
- `api/agent_platform/mcp_network_boundary.py`, `api/agent_platform/computer.py`, `apps/sandbox_runner/mcp_runner.mjs`: extend existing signed isolated transport allowlists for app catalog/resource/read only; no new execution host.
- `api/agent_platform/mcp_connection_http.py`: gated browser-only view discovery/open/read, fresh owner/account/resource checks, expiring session-bound view token, CSRF and existing review policy.
- `web/frontend/src/McpAppHost.jsx`: official AppBridge, two opaque sandboxed frames, bounded source-checked relay, deny-by-default offline CSP, reviewed read actions, independent view lifecycle and account selection.
- `web/frontend/src/NativeMcpCenter.jsx`, `WorkspaceDesk.jsx`, `workspace-layout.js`, `design-tokens.css`: compose interactive app views alongside native and GenUI panels.
- `api/agent_platform/first_party_chat.py`, `surfaces/web.py`: include sixth trusted apps panel with conditional host discovery; presentation persistence only.
- `api/tests/test_mcp_host.py`, `test_mcp_connections.py`, `test_surface_registry.py`, `test_product_appearance.py`: app visibility, session/account/revocation, read grant and panel policy regression.
- `web/frontend/tests/native-routing.spec.js`: official SDK App-to-AppBridge browser fixture, nested-frame isolation, reviewed read and denied operation. Synthetic provider data; CI and live provider acceptance pending.

- `api/agent_platform/computer.py`: propagate the three reviewed app operations into the existing Computer transport allowlist.
- `api/tests/test_mcp_connections.py`: verify browser app-view ownership, token/session binding, revocation, CSRF and reviewed read dispatch.
- `apps/sandbox_runner/mcp_runner.mjs`: permit the signed app catalog/resource/read operations without widening shell or network permissions.
- `web/frontend/package-lock.json`: preserve the actual npm-resolved official SDK dependency graph and integrity records.
- `web/frontend/package.json`: pin the official MCP Apps SDK release used by the browser host.

## 2026-12-13 — Workspace selection and existing editor reuse
- `web/frontend/src/WorkspaceDesk.jsx`: stage the edited working table in the existing chat composer with explicit user intent and expose the existing file editor for recorded conversation files.
- `web/frontend/src/NativeFileLibrary.jsx`: optional conversation-scoped owned file/revision inventory and scope guard; reuse structured document, slide, spreadsheet and text editors, not a duplicate editor.
- `web/frontend/src/workspace-controller.js`: allow bounded untrusted workspace selections through the existing origin-bound draft staging path; no automatic dispatch or draft replacement.
- `web/frontend/src/LuminousShell.jsx`: gate capability prompts against the current native capability receipt.
- `web/frontend/src/PersonalTemplate.jsx`: pass current native capabilities to welcome prompts.
- `web/frontend/tests/native-routing.spec.js`: verify table edits can be staged for user review without overwriting an existing draft.

## 2026-12-13 — App resource size and capability advertising regressions
- `api/agent_platform/mcp_host.py`: dedicated 1 MiB HTML / 2 MiB serialized resource bound and resource-only SDK SSE allowance, ordinary result bound unchanged.
- `api/agent_platform/mcp_network_boundary.py`: apply the larger output allowance only to the exact app_resource operation at both process boundaries.
- `apps/sandbox_runner/mcp_runner.mjs`: match the operation-specific output cap on the signed host.
- `web/frontend/src/McpAppHost.jsx`: allow the bounded resource initialization message only from the parent; retain smaller app message limit.
- `web/frontend/tests/native-routing.spec.js`: qualify real official SDK fixture within the resource-specific size bound.
- `web/frontend/tests/ui.spec.js`: update rollback fixture to assert unavailable capabilities are not advertised.

## 2026-12-13 — Account workspace presets and named layout previews
- `api/agent_platform/product_appearance.py`: additive registered workspacePreset enum in existing owner revision-checked appearance preference, no new store.
- `web/frontend/src/ProductAppearance.jsx`: validate workspace preset and avoid returning previous session's account preference receipt.
- `web/frontend/src/AppearanceSettings.jsx`: account workspace default control with explicit save and precedence explanation.
- `web/frontend/src/workspace-layout.js`: trusted research, documents, development, apps named layout definitions.
- `web/frontend/src/WorkspaceDesk.jsx`: precedence chat override > project layout > account default; automatic mode only when account chose auto; reversible preset previews.
- `web/frontend/src/PersonalTemplate.jsx`: bind account receipt and prevent conflicting local automatic switch when a fixed preset is chosen.
- `api/tests/test_product_appearance.py`: owner isolation, revision conflict and invalid preset tests.

## 2026-12-13 — Finite workflow-driven account appearance
- `api/agent_platform/workflow_chains.py`: reviewed deterministic appearance_get/update contracts reuse existing product tools, literal typed preference patches and revision references restricted to earlier appearance receipts; mutations cannot continue on failure.
- `api/agent_platform/harness.py`: discover appearance chain tools only with trusted foreground product binding; describe finite delayed UI changes and exact plan review.
- `api/agent_platform/native_workflows.py`: route preference changes through existing frozen finite plan confirmation; rebind the same appearance tools at wake, require the original live identity session, block trigger-based preference mutations and storage-unavailable phases.
- `web/frontend/src/WorkflowReview.jsx`: expose exact appearance patch and inter-phase delay before confirmation.
- `api/tests/test_workflow_reference_contract.py`: actual deterministic chain with existing appearance service fixture, live revision binding and rejected untrusted/invalid mutation bindings.

## 2026-12-13 — Result-bound MCP Apps composition
- `api/agent_platform/mcp_managed_catalog.py`: optional bounded Web run-local presentation capture from completed reviewed reads and fresh exact resource association; no root tool replay or telemetry payload, model catalogue distinguishes enabled host from advertised UI.
- `api/agent_platform/mcp_connection_http.py`: return digest of current live reviewed resource identity for exact result binding.
- `api/agent_platform/first_party_chat.py`: bind presentation capture only to authenticated foreground Web text requests and carry result records in the existing owner-scoped response receipt.
- `web/frontend/src/transcript-store.js`: validate bounded result records and identities.
- `web/frontend/src/workspace-controller.js`: admit only exact current response result records to native transcript.
- `web/frontend/src/McpAppHost.jsx`: open the exact bound view, compare resource identity and deliver recorded tool arguments then result through official AppBridge lifecycle, no replay.
- `web/frontend/src/WorkspaceDesk.jsx`: reversible automatic Apps layout on actual current read evidence and show recorded result views without executing external HTML automatically.

## 2026-12-13 — Reviewed app actions through existing approval ledger
- `api/agent_platform/mcp_host.py`: explicit app versus model audience in modern exact schema discovery and invocation; default model visibility unchanged.
- `api/agent_platform/mcp_network_boundary.py`: signed internal app audience transport for exact discover/invoke only.
- `api/agent_platform/mcp_broker.py`: allow app audience only for modern grants, preserving existing schema/receipt broker.
- `api/agent_platform/mcp_actions.py`: bind reviewed app action drafts and approval-time rechecks to exact current app resource association; no automatic iframe mutation, no interactive form or dynamic app write expansion; return bounded provider result to trusted approval caller only.
- `api/agent_platform/mcp_connection_http.py`: authenticated view-bound action preparation into existing one-shot ledger and result delivery from existing approve route.
- `web/frontend/src/McpActionReview.jsx`: reuse exact review UI in embedded host, single explicit approval and result callback.
- `web/frontend/src/McpAppHost.jsx`: route reviewed app action requests to visible host review; bounded waiting, return confirmed provider response or uncertainty, never auto-replay.

- `web/frontend/src/McpAppHost.jsx`: retain action review lock after SDK timeout; distinguish reviewed writes from reads and deny sensitive iframe permissions.
- `web/frontend/src/WorkspaceDesk.jsx`: do not apply account layout without an active conversation scope.
- `api/tests/test_mcp_connections.py`: verify app action route binds exact resource/session, denies arbitrary writes and revocation, and only prepares review.
- `api/tests/test_mcp_actions.py`: PostgreSQL test of app-origin one-shot approval, bound resource identity and sanitized result delivery.

- `web/frontend/tests/native-routing.spec.js`: exercise official SDK app-origin write through visible exact review, verify no approval before user click and actual returned result.
- `api/tests/test_dynamic_mcp_onboarding.py`: verify recorded read presentation binds live reviewed resource and does not capture credential-bearing or reassociated inputs.

## 2026-12-13 — Recorded app result continuity and explicit context transfer
- `api/agent_platform/mcp_managed_catalog.py`: bounded sanitized standard result projection shared by new captures and exact history recovery, discard provider/host metadata and duplicate/invalid records.
- `api/agent_platform/first_party_chat.py`: restore recent result projections only from exact committed turn identity, cap retrieval to ten app-bearing receipts; no text-match or legacy recovery.
- `web/frontend/src/transcript-store.js`: validate and project result evidence without extraneous provider control metadata.
- `web/frontend/src/workspace-controller.js`: restore result evidence only with the recorded request identity, never replay an app on restore.
- `web/frontend/src/WorkspaceDesk.jsx`: expose bounded recent recorded results in the current conversation's Apps panel.
- `web/frontend/src/McpAppHost.jsx`: select a recorded result and stage its bounded data for explicit chat submission using the existing non-overwriting composer bridge.
- `api/tests/test_first_party_chat.py`: exact turn identity, repeated text, ambiguous and legacy recovery regression.
- `api/tests/test_dynamic_mcp_onboarding.py`: projection metadata and bounds regression.

- `web/frontend/src/McpAppHost.jsx`: freeze the exact selected presentation record for the opened view, preventing unrelated React rerenders from restarting the SDK session.
- `web/frontend/tests/native-routing.spec.js`: official SDK result-input and result-output lifecycle fixture, automatic layout, preserved draft, explicit context staging, no root read replay, history reload, changed resource denial and conversation isolation.

## 2026-12-13 — MCP Apps context interoperability
- `web/frontend/src/McpAppHost.jsx`: advertise supported text/structured context updates only in a scoped chat, receive official SDK update-model-context requests as bounded untrusted local previews, expose explicit use/discard controls and reuse the guarded composer; do not support automatic ui/message dispatch, sampling or arbitrary resources.
- `web/frontend/tests/native-routing.spec.js`: official SDK context update fixture verifies no automatic composer mutation or dispatch before the user stages the selection.
- Reference: https://apps.extensions.modelcontextprotocol.io/api/classes/app-bridge.AppBridge.html (AppBridge onupdatemodelcontext and sendToolInput lifecycle).

## 2026-12-13 — Cross-session workspace reconciliation
- `web/frontend/src/WorkspaceDesk.jsx`: recheck shared project membership/revision on foreground focus or visibility return, debounce refresh and never interrupt a pending write; preserve conflict draft and explicit rebase.
- `web/frontend/tests/native-routing.spec.js`: two separate authenticated browser contexts with a shared mocked revision store; one session saves, another retains conflicting layout/draft, explicitly rebases, and both observe the second commit. Not live provider or production evidence.

## 2026-12-13 — Browser sandbox negative egress fixture
- `web/frontend/tests/native-routing.spec.js`: extend the official SDK isolated frame journey with controlled blocked fetch, image load, popup and self-navigation attempts against an intercepted synthetic origin. Assert no egress request escapes the browser sandbox policy. Test added; exact-head execution is required before claiming egress qualification.

## 2026-12-13 — Google Workspace MCP provider profiles (PR #379)

- `api/agent_platform/google_workspace_mcp.py`: Define opt-in, service-specific profiles and fixed Google OAuth parameters using dedicated credentials. Called by the provider registry and connection lifecycle; live provider qualification pending.
- `api/agent_platform/mcp_connections.py`: Integrate pinned Google profiles with existing owner/session-bound PKCE, encrypted token persistence and refresh; preserve generic provider discovery and resource parameters. Offline regression checks added; live grant and callback tests pending.
- `api/agent_platform/mcp_network_boundary.py`: Admit the exact Google token POST endpoint only for a pinned Workspace provider, preserving unrelated issuer rules and signed namespace execution. Test unreviewed host/path/method rejection; live execution-host verification pending.
- `api/tests/test_google_workspace_mcp.py`: Exercise opt-in registry behavior, scopes, offline parameters and token endpoint restrictions without real secrets or network calls. API and MCP security CI passed on initial revision; latest checks pending.


## 2026-12-13 — Provider-neutral durable capability contracts and finite appearance

- `api/agent_platform/capability_hub.py`: add trusted workflow contract declarations, plan context, worker binding or deterministic receipt regression coverage for the unified capability increment.
- `api/agent_platform/workflow_chains.py`: add trusted workflow contract declarations, plan context, worker binding or deterministic receipt regression coverage for the unified capability increment.
- `api/agent_platform/native_workflows.py`: add trusted workflow contract declarations, plan context, worker binding or deterministic receipt regression coverage for the unified capability increment.
- `api/agent_platform/first_party_chat.py`: add trusted workflow contract declarations, plan context, worker binding or deterministic receipt regression coverage for the unified capability increment.
- `api/agent_platform/product_appearance.py`: add trusted workflow contract declarations, plan context, worker binding or deterministic receipt regression coverage for the unified capability increment.
- `api/agent_platform/surfaces/web.py`: add trusted workflow contract declarations, plan context, worker binding or deterministic receipt regression coverage for the unified capability increment.
- `api/agent_platform/surfaces/android.py`: add trusted workflow contract declarations, plan context, worker binding or deterministic receipt regression coverage for the unified capability increment.
- `api/agent_platform/mcp_managed_catalog.py`: add trusted workflow contract declarations, plan context, worker binding or deterministic receipt regression coverage for the unified capability increment.
- `api/agent_platform/mcp_durable_grants.py`: add trusted workflow contract declarations, plan context, worker binding or deterministic receipt regression coverage for the unified capability increment.
- `api/tests/test_workflow_capability_bindings.py`: add trusted workflow contract declarations, plan context, worker binding or deterministic receipt regression coverage for the unified capability increment.
- `api/agent_platform/harness.py`: inventory bound capabilities after all provider families are constructed.


## 2026-12-13 — Exact finite MCP action execution

- `api/agent_platform/mcp_actions.py`: connect exact finite workflow action authorization and live schema/account checks without expanding foreground routine approval.
- `api/agent_platform/mcp_managed_catalog.py`: connect exact finite workflow action authorization and live schema/account checks without expanding foreground routine approval.
- `api/agent_platform/native_workflows.py`: connect exact finite workflow action authorization and live schema/account checks without expanding foreground routine approval.
- `api/agent_platform/harness.py`: connect exact finite workflow action authorization and live schema/account checks without expanding foreground routine approval.
- `api/agent_platform/first_party_chat.py`: connect exact finite workflow action authorization and live schema/account checks without expanding foreground routine approval.
- `api/agent_platform/mcp_durable_grants.py`: connect exact finite workflow action authorization and live schema/account checks without expanding foreground routine approval.
- `api/agent_platform/hatchet_cron.py`: connect exact finite workflow action authorization and live schema/account checks without expanding foreground routine approval.
- `api/agent_platform/hatchet_library_events.py`: connect exact finite workflow action authorization and live schema/account checks without expanding foreground routine approval.
- `api/tests/test_workflow_capability_bindings.py`: connect exact finite workflow action authorization and live schema/account checks without expanding foreground routine approval.


## 2026-12-13 — Generic external caller API and native checkpoint boundary

- `api/main.py`: add provider-neutral external API delegation, exact request fencing, or native checkpoint separation from the legacy app bridge.
- `api/agent_platform/harness.py`: add provider-neutral external API delegation, exact request fencing, or native checkpoint separation from the legacy app bridge.
- `api/agent_platform/tool_outcomes.py`: add provider-neutral external API delegation, exact request fencing, or native checkpoint separation from the legacy app bridge.
- `api/agent_platform/execution_contract.py`: add provider-neutral external API delegation, exact request fencing, or native checkpoint separation from the legacy app bridge.
- `api/agent_platform/first_party_chat.py`: add provider-neutral external API delegation, exact request fencing, or native checkpoint separation from the legacy app bridge.
- `api/agent_platform/native_workflows.py`: add provider-neutral external API delegation, exact request fencing, or native checkpoint separation from the legacy app bridge.
- `api/agent_platform/personal_bridge.py`: add provider-neutral external API delegation, exact request fencing, or native checkpoint separation from the legacy app bridge.
- `api/agent_platform/external_callers.py`: add provider-neutral external API delegation, exact request fencing, or native checkpoint separation from the legacy app bridge.
- `api/tests/test_external_callers.py`: add provider-neutral external API delegation, exact request fencing, or native checkpoint separation from the legacy app bridge.


## 2026-12-13 — Durable provider registry and contract pins

- `api/agent_platform/capability_hub.py`: compose durable provider declarations and current bindings with contract pins and scoped media/account access.
- `api/agent_platform/native_workflows.py`: compose durable provider declarations and current bindings with contract pins and scoped media/account access.
- `api/agent_platform/first_party_chat.py`: compose durable provider declarations and current bindings with contract pins and scoped media/account access.
- `api/agent_platform/memory.py`: compose durable provider declarations and current bindings with contract pins and scoped media/account access.
- `api/agent_platform/media_tools.py`: compose durable provider declarations and current bindings with contract pins and scoped media/account access.
- `api/agent_platform/user_context.py`: compose durable provider declarations and current bindings with contract pins and scoped media/account access.
- `api/agent_platform/workflow_chains.py`: compose durable provider declarations and current bindings with contract pins and scoped media/account access.
- `api/agent_platform/workflow_providers.py`: compose durable provider declarations and current bindings with contract pins and scoped media/account access.
- `api/tests/test_workflow_capability_bindings.py`: compose durable provider declarations and current bindings with contract pins and scoped media/account access.


## 2026-12-13 — Bounded recurring and event capability execution

- `api/agent_platform/native_workflows.py`: permit exact approved deterministic trigger plans with current connector authority and retain scope boundaries for unattended operations.
- `api/agent_platform/hatchet_cron.py`: permit exact approved deterministic trigger plans with current connector authority and retain scope boundaries for unattended operations.
- `api/agent_platform/hatchet_library_events.py`: permit exact approved deterministic trigger plans with current connector authority and retain scope boundaries for unattended operations.
- `api/agent_platform/first_party_chat.py`: permit exact approved deterministic trigger plans with current connector authority and retain scope boundaries for unattended operations.
- `api/agent_platform/harness.py`: permit exact approved deterministic trigger plans with current connector authority and retain scope boundaries for unattended operations.
- `api/agent_platform/mcp_durable_grants.py`: permit exact approved deterministic trigger plans with current connector authority and retain scope boundaries for unattended operations.
- `api/tests/test_workflow_capability_bindings.py`: permit exact approved deterministic trigger plans with current connector authority and retain scope boundaries for unattended operations.


## 2026-12-13 — Renewable external workflow delegation and CI qualification

- `api/agent_platform/external_callers.py`: add caller-owned renewable workflow delegation using shared Hatchet wake and deterministic chain execution, or enroll its regression tests in CI.
- `api/agent_platform/native_workflows.py`: add caller-owned renewable workflow delegation using shared Hatchet wake and deterministic chain execution, or enroll its regression tests in CI.
- `api/main.py`: add caller-owned renewable workflow delegation using shared Hatchet wake and deterministic chain execution, or enroll its regression tests in CI.
- `.github/workflows/dragonzpyder-api.yml`: add caller-owned renewable workflow delegation using shared Hatchet wake and deterministic chain execution, or enroll its regression tests in CI.
- `api/agent_platform/external_workflows.py`: add caller-owned renewable workflow delegation using shared Hatchet wake and deterministic chain execution, or enroll its regression tests in CI.
- `api/tests/test_external_workflows.py`: add caller-owned renewable workflow delegation using shared Hatchet wake and deterministic chain execution, or enroll its regression tests in CI.


## 2026-12-13 — Generic external migration compatibility

- `api/agent_platform/external_callers.py`: support caller-neutral scoped proof, optional durable conversation checkpoints and verified receipts without widening Personal authority.
- `api/agent_platform/external_workflows.py`: support caller-neutral scoped proof, optional durable conversation checkpoints and verified receipts without widening Personal authority.
- `api/agent_platform/mcp_network_boundary.py`: support caller-neutral scoped proof, optional durable conversation checkpoints and verified receipts without widening Personal authority.
- `api/tests/test_external_callers.py`: support caller-neutral scoped proof, optional durable conversation checkpoints and verified receipts without widening Personal authority.

## 2026-12-13 — Google Workspace foreground read authorization

- `api/agent_platform/google_workspace_mcp.py`: Register exact provider-documented read-only capability IDs for all nine Workspace services. Production Gmail discovery succeeded but the empty reviewed read set prevented ordinary search. Preserve existing OAuth scopes, owner/session checks, live schema and provider authorization; do not grant scheduled permissions or classify write tools as reads. Source: https://developers.google.com/workspace/guides/mcp-server-tools (2026-12-12). Live read execution pending.
- `api/tests/test_google_workspace_mcp.py`: Require registered read sets and verify common read tools, explicit mutation exclusions and absence of background grants. CI and end-to-end testing pending.

## 2026-12-13 — Consistent full foreground MCP discovery

- `api/agent_platform/mcp_managed_catalog.py`: Include currently discovered exact dynamic actions in the action discovery tool as well as the app inventory; direct the harness to the existing describe/prepare path for user-authorized writes. No new grants, no scheduled-write authority, no provider approval bypass; live scope, ownership and schema revalidation remain mandatory.
- `api/tests/test_mcp_connections.py`: Extend connected-provider inventory regression to exercise action discovery after live enumeration, exclusion of reviewed reads and unrelated accounts, and the full synthetic inventory after foreground write consent.

- `.github/workflows/mcp-connections.yml`: Explicitly trigger security CI for Workspace profile changes and run Workspace tests in the offline job.
- `api/tests/test_google_workspace_mcp.py`: Exercise dynamic foreground action policy for representative Workspace write capabilities, without expanding OAuth scope or authorizing scheduled writes. This is policy-level coverage, not live provider acceptance.


## 2026-12-13 — Workspace connection and provider approval continuation

- `api/agent_platform/first_party_chat.py`: restore the original owner-scoped request and its consent/attachment selections after a verified connection or approval; deterministic child request identities and preserved routine lineage; keep private snapshots out of public receipts.
- `api/agent_platform/runtime.py` and `api/agent_platform/tool_outcomes.py`: project exact pending provider approval controls from trusted tool outcomes.
- `api/agent_platform/mcp_actions.py`: opt-in provider-driven Google form continuation in the existing encrypted approval ledger; revalidate current authority, preserve exact arguments and bounded results.
- `api/agent_platform/mcp_interactive.py`: validate provider enum labels and exact submitted choices; preserve terminal result, never auto-answer approval.
- `api/agent_platform/mcp_managed_catalog.py`: route reviewed reads and foreground actions to the provider-driven approval path when enabled; bounded retry for classified transient foreground read failures only.
- `api/agent_platform/mcp_host.py` and `api/agent_platform/mcp_network_boundary.py`: preserve fixed modern SDK and httpx2 failure categories without exposing provider response text.
- `api/agent_platform/harness.py`: guide Workspace file creation through Drive and matching editor, actual Calendar event discovery and timezone/duration, and Contacts identity matching.
- `web/frontend/src/workspace-controller.js`, `web/frontend/src/NativeMcpCenter.jsx`, `web/frontend/src/PersonalTemplate.jsx`, `web/frontend/src/transcript-store.js` and `web/frontend/src/McpActionReview.jsx`: resume bound requests without a fabricated user turn; present exact provider choices; select local Workspace foreground access at onboarding.
- `api/tests/test_first_party_chat.py`, `api/tests/test_mcp_interactive.py` and `web/frontend/tests/native-routing.spec.js`: add continuation, scope, enum label, diagnostic and browser request identity regression coverage.

Qualification: draft implementation; CI and live Workspace testing required before deployment. The Google form route remains opt-in and requires separate quota/protocol validation. Provider HTTP categories currently improve execution-host diagnostics, not complete user-facing error propagation. Google OAuth scopes remain provider-defined; onboarding selection narrows local permissions only. Native Workspace-specific result cards and consolidated multi-service authorization remain outstanding.


## 2026-12-13 — Workspace executable integration and native results

- Pinned Google Workspace stateless JSON-RPC transport with protocol metadata, JSON/SSE parsing, explicit form capability, exact opaque continuation and the existing isolated runner.
- Signed runner propagates allowlisted error categories to the broker; reviewed read retry is bounded to transient transport failures and renewed authorization. Write outcomes remain conservative.
- Workspace creation chain preflights both provider accounts and schemas, binds the Drive-returned native ID, fences create and populate stages by original request, and reads the editor result back.
- Calendar argument and event result validation; successful Gmail/Calendar/Drive/editor responses project bounded native result cards, persisted and restored with the exact request.
- Consolidated selection of Workspace services, local access and exact OAuth scope subsets; authorization remains separate per provider and uses a single sequential popup. Existing Google sign-in credentials unchanged.
- Regression fixtures cover stateless JSON/SSE, exact continuation, Calendar, result links and typed errors. No tests are claimed as passed until CI reports results.

Qualification gaps: production Drive/People/Calendar/Docs/Sheets/Slides/Gmail calls and provider approvals must be exercised with actual authorized accounts. Validate native file creation inputs against live tool schemas, real browser onboarding, and the runner/API compatibility before rollout. Existing approval feature gates remain in place. No deployment or production configuration change in this PR.

- `apps/sandbox_runner/Dockerfile.namespace`: Include Workspace result validators in the isolated runtime and both import checks.
- `apps/sandbox_runner/mcp_runner.mjs`: Accept fixed typed error receipts without provider text.
- `api/agent_platform/workspace_results.py`: Validate provider arguments/results and project bounded result cards.
- `api/agent_platform/mcp_broker.py`: Propagate sanitized error categories.
- `api/agent_platform/mcp_connections.py`: Bind explicit selected Google scopes to the OAuth attempt.
- `api/agent_platform/mcp_connection_http.py`: Accept selected scopes in connection start requests.
- `web/frontend/src/WorkspaceResultCards.jsx`: Render verified provider fields using native cards.
- `docs/codebase/FILE_INDEX.md`: Index newly added Workspace modules.


### Workspace qualification — individual path records

- `api/agent_platform/mcp_host.py`: Add bounded stateless Google MCP transport, schema validation and exact interactive continuation.
- `api/agent_platform/mcp_network_boundary.py`: Carry fixed provider error codes across signed isolated runner receipts.
- `api/agent_platform/runtime.py`: Project pending provider approval identity from the current turn.
- `api/agent_platform/tool_outcomes.py`: Classify Workspace creation and approval outcomes for native continuation.
- `api/tests/test_first_party_chat.py`: Exercise exact original request recovery, authorization scope and transcript restoration.
- `api/tests/test_mcp_interactive.py`: Cover Google stateless transport, approval labels, typed errors and Calendar result validation.
- `web/frontend/src/McpActionReview.jsx`: Render exact provider approval choices and resume the originating request.
- `web/frontend/src/NativeMcpCenter.jsx`: Consolidate service and OAuth scope selection, and bind connection continuation to request identity.
- `web/frontend/src/PersonalTemplate.jsx`: Render provider-derived cards and exact continuation controls in the transcript.
- `web/frontend/src/transcript-store.js`: Preserve server-issued action continuation identity when updating receipts.
- `web/frontend/src/workspace-controller.js`: Submit server-bound continuation without artificial user messages and restore provider cards.
- `web/frontend/tests/native-routing.spec.js`: Verify exact browser continuation request identity and hidden synthetic input.


## 2026-12-13 — Reactive runtime reconciliation and per-path qualification

- `api/agent_platform/artifacts.py`: Return retained native editor availability only after source persistence succeeds.
- `api/agent_platform/first_party_chat.py`: Persist owner-scoped conversation layout and numeric widget state, validate tree and preserve editor receipts.
- `api/agent_platform/harness.py`: Distinguish partial task outcomes and discourage duplicate discovery or publication.
- `api/agent_platform/product_appearance.py`: Fence foreground task layouts from account-default changes.
- `api/agent_platform/surfaces/web.py`: Describe bounded recursive composition and exact result-bound presentation capabilities.
- `api/agent_platform/tool_outcomes.py`: Classify appearance tool failures using native control envelopes.
- `api/main.py`: Prepare independent conversation layout and widget state storage readiness.
- `api/tests/test_product_appearance.py`: Cover scope separation, revision checks, recursive layouts and bounded numeric values.
- `web/frontend/package.json`: Include pure workspace composition tests in existing frontend CI.
- `web/frontend/scripts/test-workspace-runtime.mjs`: Exercise recursive layout validation, docking, geometry and tab activation.
- `web/frontend/src/GenerativeUI.jsx`: Render shared worksheet, source-bound artifacts, provider views and recursive previews.
- `web/frontend/src/McpAppHost.jsx`: Reuse the existing authorized recorded-result host for composed panels.
- `web/frontend/src/NativeFileLibrary.jsx`: Expose actual retained-source artifact editing and bounded formula calculations.
- `web/frontend/src/PersonalTemplate.jsx`: Expose direct editor access and unconfirmed completion labels in transcript evidence.
- `web/frontend/src/WorkspaceDesk.jsx`: Render recursive workspace, docking, scoped persistence and result-derived native cards.
- `web/frontend/src/design-tokens.css`: Improve application shell, controls, pane hierarchy and responsive visual behavior.
- `web/frontend/src/workbook-calc.js`: Evaluate only bounded local arithmetic and SUM in native workbook sources.
- `web/frontend/src/workspace-layout.js`: Validate recursive splits and tabs, compute grid placement and implement docking.
- `web/frontend/src/workspace-state.js`: Share and explicitly persist revision-checked numeric worksheet values.
- `web/frontend/tests/native-routing.spec.js`: Exercise conversation isolation, saved worksheet restoration and workbook revisions.

- Reconcile the 63-commit upstream Workspace provider release without replacing its authorization, exact continuation, native receipt or isolated transport changes. Exact-head CI and live acceptance still required.


## 2026-12-13 — Workspace live acceptance regression containment

- `api/agent_platform/mcp_host.py`: Restore the previous SDK transport for ordinary Google operations; reserve experimental stateless requests for the separately gated interactive approval service, without automatic call replay or optional discovery as a prerequisite.
- `api/agent_platform/mcp_network_boundary.py`: Log only operation type and fixed error category when signed runner calls return failures.
- `api/agent_platform/mcp_managed_catalog.py`: Return actionable live catalog and action schema diagnostics; distinguish configured names from live inventory and only expose the gated creation orchestrator when approval support is enabled.
- `api/agent_platform/harness.py`: Distinguish unavailable schemas/catalogs from actual account permission denials.
- `api/tests/test_mcp_interactive.py`: Cover exact pinned-provider transport selection for ordinary versus interactive operation.

Production acceptance after PR #387 showed repeated schema failures, including previously working Gmail. The exact underlying remote rejection is not established; this containment restores the previous ordinary SDK path and adds fixed diagnostics. No credential, scope, deployment or approval-flag changes. Live Google verification is required; previous Drive/Contacts failures may remain.



## 2026-12-13 — Adaptive workspace spatial acceptance fixture

- `web/frontend/tests/native-routing.spec.js`: Exercise the authenticated binary STL preview route, source bounds and deterministic accessible metadata fallback with WebGL disabled. This fixture does not establish successful graphics rendering on physical devices.

- `api/tests/test_product_appearance.py`: exercise extension digest validation, owner isolation, capability revocation and disabled-by-default updates.

- `api/agent_platform/product_appearance.py`: add bounded account locale and adaptive preview preference with revision validation.
- `web/frontend/src/ProductAppearance.jsx`: validate account locale and adaptive preferences, clear locale on sign-out.
- `web/frontend/src/AppearanceSettings.jsx`: expose language and adaptive preview choices with explicit scope.
- `web/frontend/src/LuminousShell.jsx`: translate core navigation and welcome headings, mark Arabic direction.
- `web/frontend/src/PersonalTemplate.jsx`: wire account preferences into shell and task layout preview, support bidirectional message input.
- `web/frontend/src/WorkspaceDesk.jsx`: respect persistent choice to disable automatic task layout previews.
- `web/frontend/src/SpatialArtifactPreview.jsx`: distinguish camera and mesh status with accessible names.
- `web/frontend/tests/native-routing.spec.js`: target the mesh status live region explicitly.
- `api/tests/test_product_appearance.py`: verify strict locale and adaptive preview validation.

- `api/agent_platform/first_party_chat.py`: classify shared application read and CAS write as durable capabilities; verify committed readback and recheck membership.
- `api/agent_platform/workflow_providers.py`: bind shared applications into the existing provider-neutral durable registry.
- `api/agent_platform/workflow_chains.py`: validate literal app identity and same-target revision bindings, constrain dynamic data to earlier structured results.
- `api/agent_platform/native_workflows.py`: check capability readiness, require current revision for recurring mutations, revalidate owner authority on scheduled execution.
- `api/tests/test_workflow_capability_bindings.py`: exercise accepted shared application chains and reject cross-application revision references.

- `api/agent_platform/product_appearance.py`: implement opt-in bounded layout feedback learning, reset, and erase on disable; preserve learned counts across normal revisions.
- `api/agent_platform/first_party_chat.py`: owner-authenticated feedback and reset routes without message or task content.
- `web/frontend/src/ProductAppearance.jsx`: reconcile feedback receipts and scope language to translated UI instead of untranslated document content.
- `web/frontend/src/AppearanceSettings.jsx`: learning opt-in, inspect counts and reset.
- `web/frontend/src/WorkspaceDesk.jsx`: learn from explicit accept/dismiss actions and reduce repeatedly dismissed built-in previews without mutating saved layouts.
- `web/frontend/src/PersonalTemplate.jsx`: connect owner-specific adaptive feedback to existing desk.
- `web/frontend/src/LuminousShell.jsx`: localized language/direction attributes, mark untranslated quick actions English.
- `api/tests/test_product_appearance.py`: exercise consent, bounded feedback, owner isolation and erasure on opt-out.

- `api/agent_platform/workflow_chains.py`: add deterministic projection of explicitly selected external JSON records into bounded typed shared application tables; no inferred data or executable mapping.
- `api/tests/test_workflow_capability_bindings.py`: test projection and missing field rejection.
- `web/frontend/scripts/live-acceptance.mjs`: add non-mocked two-principal staging collaboration, extension lifecycle, bounded read latency and optional actual durable wake acceptance with disposable cleanup.
- `web/frontend/tests/native-routing.spec.js`: verify account locale refresh, Arabic navigation direction and bidirectional composer.

- `web/frontend/scripts/live-acceptance.mjs`: add optional actual reviewed MCP read, deterministic projection and scheduled application write acceptance using a disposable operator-supplied staging fixture.

### PI06 / PI07 — native Android provider continuation review
- Android now presents bounded boolean, integer and enumerated provider questions (maximum eight fields, three rounds), reviews exact answers separately, and rechecks account, schema, question and approval digest before submission through the canonical broker. Unknown fields, arbitrary text, stale questions and out-of-range answers fail closed. Rejection remains available. Instrumentation covers answer and stale-question validation. Android and integrated release qualification remain required.

- PR #410: `api/agent_platform/research_evidence_store.py`, `web_research.py`, `harness.py`, `first_party_chat.py` and `migrations/20261215_research_evidence.sql` persist owner/conversation/request-bound source observations before specialist handoff and restore them during interrupted recovery. `observe_source_claim` binds material claims and proposed provenance to exact excerpts, including contradictions; it does not certify semantic truth or primary-source authority. Migration requires explicit operator application; no live changes or qualification performed.

- PR #410: `office_layout_repair.py`, `computer_artifacts.py`, `artifacts.py` and `execution_contract.py` extend automatic repair to bounded static DOCX/PPTX/XLSX layout changes, preserve original bytes, require structural and full visual readback, record parent lineage atomically, and eliminate an exact superseded revision from ambiguous format selection. Arbitrary PDF repair, complex unsupported layout defects and semantic repair remain unqualified; no manual regression or hosted qualification run.

- PR #410: `run_telemetry.py`, `harness.py`, `computer_run.py`, `tool_outcomes.py`, `admin_evidence.py` capture fixed-code typed failures and scoped supervisor, specialist, research and computer limits without claiming aggregate counters equal per-agent usage. Extend trusted source-claim outcome handling and keep old search-tool tests selecting their intended tools. Fix optional workbook repair requirements handling. No manual regression or hosted qualification was performed.

- PR #410: retain exact bounded claim and provenance excerpts plus hashes; bind independent inspection/review tools exclusively to the verifier specialist, persist its verdict on exact claim evidence, and expose aggregate independent review counts. Source authority and semantic truth remain separate from specialist opinion.

- PR #410: `api/admin_evidence.py`, `api/agent_platform/surfaces/admin.py` and `web/frontend/src/admin.jsx` expose configured execution limits by reviewed scope through the existing request evidence API, admin agent and diagnostic inspector. Fixed whitelist and numeric-only projection; missing observations remain unknown.

## PR 410 — exact path records for incident remediation and CI fixes

- `api/admin_evidence.py`: Project bounded runtime failure, limit and usage observations into admin evidence. Qualification requires fresh CI.
- `api/admin_records.py`: Persist actor-scoped investigation checkpoints and completed reports. Qualification requires fresh CI.
- `api/agent_platform/admin_assistant.py`: Retain resumable investigation checkpoints and fix checkpoint call syntax. Qualification requires fresh CI.
- `api/agent_platform/artifact_content_review.py`: Bind independent content review and correction plans to exact immutable artifact bytes. Qualification requires fresh CI.
- `api/agent_platform/artifact_corrections.py`: Apply verifier-issued corrections to native and supported Office content. Qualification requires fresh CI.
- `api/agent_platform/artifact_formats.py`: Preflight rendering and qualify bounded native layout repairs. Qualification requires fresh CI.
- `api/agent_platform/artifacts.py`: Reconcile native artifact quality, schema preflight and workbook evidence. Qualification requires fresh CI.
- `api/agent_platform/capability_hub.py`: Constrain capability discovery and exposure to the current execution context. Qualification requires fresh CI.
- `api/agent_platform/computer_admission.py`: Record typed computer admission and resource limit failures. Qualification requires fresh CI.
- `api/agent_platform/computer_artifacts.py`: Retain original computer files and qualify immutable repaired revisions. Qualification requires fresh CI.
- `api/agent_platform/computer_run.py`: Correlate allocation cleanup, grant consumption and execution receipts. Qualification requires fresh CI.
- `api/agent_platform/effect_reconciliation.py`: Extend durable effect reconciliation and recovery boundaries. Qualification requires fresh CI.
- `api/agent_platform/execution_contract.py`: Enforce objective acceptance criteria and exact artifact revision selection. Qualification requires fresh CI.
- `api/agent_platform/first_party_chat.py`: Persist source and objective evidence, restore receipts and enforce completion gates. Qualification requires fresh CI.
- `api/agent_platform/foreground_recovery.py`: Extend fenced foreground recovery for incomplete objectives and safe read tools. Qualification requires fresh CI.
- `api/agent_platform/gateway_protocol.py`: Handle typed oversized batches and bounded recovery without changing model policy. Qualification requires fresh CI.
- `api/agent_platform/harness.py`: Integrate verifier-only tools, scoped budgets, capability selection and recovery evidence. Qualification requires fresh CI.
- `api/agent_platform/inference_telemetry.py`: Record bounded context and inference attribution observations. Qualification requires fresh CI.
- `api/agent_platform/migrations/20261215_artifact_content_reviews.sql`: Add durable owner-scoped artifact content review schema. Qualification requires fresh CI.
- `api/agent_platform/migrations/20261215_artifact_correction_plans.sql`: Add durable correction plan and candidate identity schema. Qualification requires fresh CI.
- `api/agent_platform/migrations/20261215_research_evidence.sql`: Add request-scoped research evidence persistence schema. Qualification requires fresh CI.
- `api/agent_platform/migrations/20261216_research_answer_reviews.sql`: Add objective-bound independent research answer review persistence. Qualification requires fresh CI.
- `api/agent_platform/observed_limits.py`: Capture actual middleware execution limits and consumption observations. Qualification requires fresh CI.
- `api/agent_platform/office_layout_repair.py`: Repair bounded static Office layouts while retaining original content. Qualification requires fresh CI.
- `api/agent_platform/pdf_layout_repair.py`: Support conservative PDF crop correction while retaining page inventory. Qualification requires fresh CI.
- `api/agent_platform/progress_guard.py`: Extend progress guards and typed failure-aware execution limits. Qualification requires fresh CI.
- `api/agent_platform/research_claim_review.py`: Validate exact claim inventories, contradiction and disposition coverage. Qualification requires fresh CI.
- `api/agent_platform/research_evidence_store.py`: Persist and restore digest-bound source and answer review records. Qualification requires fresh CI.
- `api/agent_platform/run_telemetry.py`: Attribute invocation consumption, retries and failures with bounded retention. Qualification requires fresh CI.
- `api/agent_platform/runtime.py`: Pass scoped research and execution context through the runtime. Qualification requires fresh CI.
- `api/agent_platform/surfaces/admin.py`: Retain scoped evidence and restore valid operations exception boundary. Qualification requires fresh CI.
- `api/agent_platform/surfaces/web.py`: Integrate web surface delivery and workspace execution contracts. Qualification requires fresh CI.
- `api/agent_platform/tool_outcomes.py`: Classify typed tool failures and review outcomes conservatively. Qualification requires fresh CI.
- `api/agent_platform/web_research.py`: Verify exact source excerpts, authority evidence and independent claim assessments. Qualification requires fresh CI.
- `api/agent_platform/workspace_document_review.py`: Extend artifact review evidence and native workspace qualification. Qualification requires fresh CI.
- `api/agent_platform/workspace_local_formula.py`: Extend bounded spreadsheet evaluation and numeric quality checks. Qualification requires fresh CI.
- `api/main.py`: Expose authenticated admin evidence and diagnostic execution routes. Qualification requires fresh CI.
- `api/tests/test_admin_evidence.py`: Exercise admin evidence projection, diagnostics and source boundaries. Qualification requires fresh CI.
- `api/tests/test_agent_gateway_protocol.py`: Exercise typed gateway batch rejection and recovery contracts. Qualification requires fresh CI.
- `api/tests/test_agent_web_monitor.py`: Exercise scoped web research and source verification behavior. Qualification requires fresh CI.
- `api/tests/test_capability_hub.py`: Exercise bounded capability discovery and exposure contracts. Qualification requires fresh CI.
- `api/tests/test_core_harness_reliability.py`: Exercise core harness reliability and failure recovery contracts. Qualification requires fresh CI.
- `api/tests/test_first_party_request_ledger_postgres.py`: Exercise durable first-party ledger and recovery evidence contracts. Qualification requires fresh CI.
- `api/tests/test_harness_v2.py`: Exercise harness middleware, verifier exposure and scoped execution contracts. Qualification requires fresh CI.
- `api/tests/test_incident_claim_inventory.py`: Cover exact claim inventory validation and unresolved assertion handling. Qualification requires fresh CI.
- `api/tests/test_incident_completion.py`: Cover durable evidence, correction plans and invocation diagnostics. Qualification requires fresh CI.
- `api/tests/test_shared_artifacts.py`: Exercise immutable artifact quality evidence and repair contracts. Qualification requires fresh CI.
- `web/frontend/src/GenerativeUI.jsx`: Render assumption-linked interactive scenario projections. Qualification requires fresh CI.
- `web/frontend/src/PersonalTemplate.jsx`: Preserve interactive scenario behavior through the shared workspace surface. Qualification requires fresh CI.
- `web/frontend/src/admin.jsx`: Present resumable investigations and request diagnostic evidence. Qualification requires fresh CI.
- `web/main.py`: Proxy authenticated admin investigation and diagnostic routes. Qualification requires fresh CI.

### PR 411 — conversational voice and release corrections
- `api/agent_platform/first_party_chat.py`: Authorize canonical read-only voice and scope discussion references outside checkpoints. Evaluation remains gated.
- `api/agent_platform/fish_key_budget.py`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/agent_platform/fish_realtime_protocol.py`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/agent_platform/fish_realtime_transport.py`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/agent_platform/fish_voice_discussion.py`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/agent_platform/fish_voice_policy.py`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/agent_platform/fish_voice_preview.py`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/agent_platform/fish_voice_progress.py`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/agent_platform/fish_voice_session.py`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/agent_platform/harness.py`: Retain canonical graph and guard conversational inference from tool dispatch. Evaluation remains gated.
- `api/agent_platform/migrations/20261216_fish_voice_continuity.sql`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/agent_platform/openrouter_voice.py`: Enforce authenticated provider choice, session and media authorization, context clearing. Evaluation remains gated.
- `api/provider_gateway.py`: Validate media provider admission and explicit buffered fallback. Evaluation remains gated.
- `api/requirements.txt`: Pin reviewed streaming transport dependencies and MessagePack support as applicable. Evaluation remains gated.
- `api/tests/test_fish_key_budget.py`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/tests/test_fish_realtime_protocol.py`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/tests/test_fish_realtime_transport.py`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/tests/test_fish_voice_discussion.py`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/tests/test_fish_voice_policy.py`: Integrate and qualify bounded conversational voice transport, protocol, policy or regression coverage. Evaluation remains gated.
- `api/tests/test_mcp_host.py`: Expect typed schema-drift rejection and retain no additional invocation assertion. Evaluation remains gated.
- `api/tests/test_openrouter_voice.py`: Exercise provider admission and session endpoint compatibility. Evaluation remains gated.
- `web/companion.js`: Manage voice grants, bounded recovery, receipt reconciliation and authorization-safe retry controls. Evaluation remains gated.
- `web/frontend/scripts/test-openrouter-voice.mjs`: Exercise capture, streaming PCM and acoustic gain behavior. Evaluation remains gated.
- `web/frontend/src/PersonalTemplate.jsx`: Support compact nonmodal presentation without disconnecting voice. Evaluation remains gated.
- `web/frontend/src/VoiceOrb.jsx`: Render compact voice, context clearing and explicit provider fallback; disable retry on access denial. Evaluation remains gated.
- `web/frontend/src/openrouter-voice.js`: Stream recognition and speech, arbitrate event identity and suppress coherent residual echo. Evaluation remains gated.
- `web/frontend/src/voice-orb.css`: Style compact voice presentation and transcript controls. Evaluation remains gated.
- `web/frontend/src/workspace-controller.js`: Guard overlapping canonical text and voice dispatch. Evaluation remains gated.
- `web/frontend/tests/voice-orb.spec.js`: Exercise microphone failure recovery and presentation controls. Evaluation remains gated.
- `web/main.py`: Relay bounded authenticated recognition WebSockets. Evaluation remains gated.
- `web/requirements.txt`: Pin reviewed streaming transport dependencies and MessagePack support as applicable. Evaluation remains gated.

## 2026-12-26 — Native bounded Library reads and revision copies

- `api/agent_platform/platform_capabilities.py`: Bind an exact foreground filename to the existing native platform primitive; owner query, MIME/size and UTF-8/Office inspection, no model-selected ID, bounded user-visible read receipt.
- `api/agent_platform/first_party_chat.py`: Admit explicit native file requests without Computer/MCP and distinguish verified read from actual edit/save.
- `api/agent_platform/artifacts.py`: Link immutable revision parent inside owner transaction and reject copy filename collisions before dispatch.
- `api/agent_platform/artifact_http.py`: Check expected parent digest and use atomic owner revision linkage.
- `api/tests/test_shared_artifacts.py`: Exercise exact filename grant, content read and untrusted argument rejection.
- `api/tests/test_shared_artifacts_postgres.py`: Exercise real owner isolation, original preservation, collision handling and ambiguity.
- `web/frontend/src/workspace-controller.js`: Consume exact current-request native file metadata for existing editor card, not generated output.
- `web/frontend/src/NativeFileLibrary.jsx`: Send expected source digest and classify definitive quota/collision rejection.
- `web/frontend/tests/native-routing.spec.js`: Exercise exact receipt, stale rejection, explicit editor save and original-preserving linked copy.
- `api/tests/test_first_party_request_ledger_postgres.py`: Exercise named file request through actual foreground graph and ledger while preserving metadata-only inventory tests.


## 2026-12-26 — Library quota compatibility and visual review
- `web/frontend/src/NativeFileLibrary.jsx`: Render authoritative quota estimates only when server reports valid counters; compact truthful unavailable/reading status preserves files layout on older servers. Maintain existing card size presentation and show precise binary units in quota.
- `web/frontend/tests/native-routing.spec.js`: Preserve the sixteen screenshot gate; explicitly assert unknown quota in legacy fixture and actual full quota/value/mobile overflow in supported fixture.

## 2026-12-26 — DAG progress disposition colors
- `web/frontend/src/NativeGoals.jsx`: Derive the DAG settled-progress tone from the actual recorded workflow disposition and validated node counts. A completed run with successful nodes and intentional skips is green; failed/blocked is red, running blue, scheduled/waiting amber, cancelled or missing evidence neutral; an all-skipped run is not marked successful.
- `web/frontend/src/design-tokens.css`: Scope progress color to the explicit DAG state in task cards and the inspector; keep legacy card styling unchanged.
- `web/frontend/tests/native-routing.spec.js`: Assert real computed blue/running, red/failed and green/completed-with-skip progress on the existing fork/join browser fixture, retaining skipped node gray and objective-verification uncertainty.
## 2026-12-26 — Exact Google Workspace result card actions

- `api/agent_platform/workspace_card_actions.py`: Restrict source selection to completed recent owner/conversation/request receipts and fixed operations.
- `api/agent_platform/mcp_actions.py`: Idempotent exact source action preparation; existing digest, one-shot claim, live authorization and uncertain outcome fencing retained.
- `api/agent_platform/mcp_connection_http.py`: CSRF-authenticated source-selection endpoint with live reviewed schema and provider-bound account authorization. Gmail selected read and Calendar title change review only.
- `api/agent_platform/mcp_managed_catalog.py`: Bind exact foreground reviewed account to successful Gmail/Calendar card projection.
- `api/agent_platform/workspace_results.py`: Project exact selected message or calendar event identity from observed provider read and account context; never infer calendar identity from free-form search.
- `api/tests/test_mcp_interactive.py`: Fixture regression of source ownership, exact account arguments, stale/missing/duplicate selection, revoked permission and provider readback mismatch.
- `api/tests/test_mcp_actions.py`: PostgreSQL duplicate source approval and uncertain receipt regression.
- `web/frontend/src/PersonalTemplate.jsx`: Pass current origin request context to server-recorded cards only.
- `web/frontend/src/WorkspaceResultCards.jsx`: Explicit selected message read and proposed event title edit using exact review, never direct provider writes.
- `web/frontend/src/workspace-center.css`: Scoped responsive source control styles.
- `web/frontend/tests/native-routing.spec.js`: Chat fixture test proving selection, approval only on explicit click, exact source arguments and uncertain receipt.

## 2026-12-26 — Card action parity audit

- `docs/codebase/HUMAN_CAPABILITY_PARITY.json`: Classify the browser-authenticated exact source selection endpoint as partial parity; retain explicit user review and deny general model authority.

## 2026-12-26 — Bounded compatible repeated voice terminal markers

- `api/agent_platform/gateway_stream.py`: Normalize identical zero-index empty terminal markers only inside the existing tail bound; distinguish conflicting finish reasons and payload, require [DONE].
- `api/agent_platform/gateway_protocol.py`: Add fixed conflicting finish error while retaining historical error labels.
- `api/main.py`: Preserve no replay/partial tool semantics and log fixed correlated counts only after assembly.
- `api/tests/test_gateway_stream.py`: Qualify same reason, conflict, payload, bounds and missing terminator.
- `api/tests/test_fastapi_gateway.py`: Verify exact single paid-attempt gateway receipt and safe normalized count; conflicting post-finish data is denied.
- `api/tests/test_openrouter_voice.py`: Verify canonical voice reply and speech with mocked repeated marker SSE, and deny malformed payload without TTS.
- `docs/first-party-structured-trace.md`: Document compatible normalization and unchanged rejection/receipt boundary.
## 2026-12-26 — Exact temporal Calendar and inbox read routing

- `api/agent_platform/tool_relevance.py`: Canonical high-precision Google inbox/agenda shortlist; exact primary local-day context only for unambiguous today/tomorrow requests.
- `api/agent_platform/mcp_managed_catalog.py`: Prioritize unique owner-bound Google service routes for compound requests, no arbitrary account choice; same live schema/authorization and warm-only direct bindings.
- `api/agent_platform/mcp_primitive.py`: Exact canonical route hints and one bounded no-write redirect of erroneous unqualified calendar metadata read to the actual local-day event list. Keep schema validation, real receipts and failure path.
- `api/agent_platform/first_party_chat.py`: Pass validated client timezone as explicit request context for that narrow read.
- `api/agent_platform/harness.py`: Correct primary-calendar default versus metadata discovery, date-range list versus semantic search, and bounded Gmail summary guidance.
- `api/agent_platform/workspace_results.py`: Reject omitted/malformed event arrays instead of treating metadata as empty; typed diagnostic and result notice.
- `api/agent_platform/mcp_host.py`: Map wrong Calendar response shape to fixed local exception, never infer event records or retry without new evidence.
- `api/agent_platform/mcp_network_boundary.py`: Translate fixed Calendar event-list diagnostic without provider content.
- `api/agent_platform/run_telemetry.py`: Permit fixed non-private event-list error code in structured diagnosis.
- `api/tests/test_google_workspace_mcp.py`: Compound route, semantic versus temporal, ambiguous account and local-day tests.
- `api/tests/test_mcp_interactive.py`: Exact mock wire dispatch and explicit event-list/empty/unconfirmed distinction.
- `api/tests/test_mcp_primitive.py`: Combined fixture read with two actual synthetic result receipts, correction fence and wrong-schema pre-dispatch denial.
- `web/frontend/src/WorkspaceResultCards.jsx`: Clearly label unconfirmed calendar event list, never calendar availability.
- `web/frontend/tests/native-routing.spec.js`: Authenticated fixture preserves real Gmail card alongside explicit Calendar unconfirmed state, never labels it empty.

## 2026-12-26 — Natural native routing and deterministic direct reads
- `api/agent_platform/first_party_chat.py`: Direct unambiguous native reads use actual scoped tools and canonical owner-bound checkpoint, no provider inference. Native inline and appearance routing; explicit review.
- `api/agent_platform/foreground_recovery.py`: Mirror native-only inline, file and appearance admission in recovery ceilings.
- `api/agent_platform/harness.py`: Exclude unrelated research tools for native-only editable inline views.
- `api/agent_platform/platform_capabilities.py`: Natural appearance, inline, HTML file-open scope and typed platform validation envelopes, safe exact-read default.
- `api/agent_platform/request_trace.py`: Fixed native platform field/rule/phase and Library error codes.
- `api/agent_platform/run_telemetry.py`: Typed fixed platform diagnostic receipts from actual callbacks, no argument payload.
- `api/agent_platform/tool_outcomes.py`: Classify native Library unavailable/ambiguous/unsupported as failed reads.
- `api/agent_platform/surfaces/web.py`: Allow only reviewed appearance preset enum, explicit revision save.
- `api/tests/test_first_party_chat.py`: Natural wording, zero model inference, real checkpoint continuity and argument rejection.
- `api/tests/test_first_party_request_ledger_postgres.py`: Verify direct native route through real owner scoped PostgreSQL ledger.
- `api/tests/test_shared_artifacts.py`: Exact natural cross-chat Library filename regression.
- `web/frontend/src/AppearanceSettings.jsx`: Local reviewed draft presets on account revision, explicit save.
- `web/frontend/src/GenerativeUI.jsx`: Validate only reviewed preset enum and render authenticated preview.
- `web/frontend/tests/native-routing.spec.js`: Readable local preview and explicit CAS, HTML native Library preview and linked copy.

## 2026-12-26 — Broader native navigation, exact project review and source locator
- `api/agent_platform/platform_capabilities.py`: Fixed native Files/Tasks/Projects/Apps navigation target aliases; exact owner-bound spoken project deletion review only, normalized unique name and current preview.
- `api/agent_platform/first_party_chat.py`: Use existing direct native checkpoint for exact project review; owner-authenticated locator for old chat beyond recent 100.
- `api/agent_platform/foreground_recovery.py`: Preserve native-only project review recovery ceiling.
- `api/tests/test_first_party_chat.py`: Natural target and exact spoken project review without any deletion dispatch or foreign ID access.
- `web/frontend/src/workspace-controller.js`: Validated fixed native routes, exact current-request deletion review receipt, and owner locator for explicit link beyond recent list.
- `web/frontend/src/PersonalTemplate.jsx`: Reuse native ProjectDeletionReview inline with current session and latest task fence.
- `web/frontend/src/ProjectDeletionReview.jsx`: Inline origin fence and explicit scheduled task/trigger warning; existing digest confirmation retained.
- `web/frontend/tests/native-routing.spec.js`: Verify exact old owner chat outside list, foreign rejection, actual inline review and exact explicit DELETE confirmation.


- `api/agent_platform/surfaces/web.py`: Explicitly preserve no model-supplied preferences or actions; allow only the fixed reviewed local preset selector before user Save.

- `web/frontend/src/workspace-controller.js`: Show unavailable history links once as a persistent notice rather than duplicating the same status in a toast.

### Reviewed native file cleanup and connected-account lifecycle
- `api/agent_platform/platform_capabilities.py`: Exact owner-scoped review routes and fail-closed foreground receipts; never select guessed unwanted files.
- `api/agent_platform/first_party_chat.py`: Expose trusted direct read-only lifecycle reviews on natural foreground action requests.
- `api/agent_platform/foreground_recovery.py`: Preserve native-only lifecycle routing and current receipt requirements during recovery.
- `api/agent_platform/artifacts.py`: Existing authorized deletion with an optional reviewed SHA-256 guard.
- `api/agent_platform/artifact_http.py`: Read-back quota receipt only after confirmed exact owner deletion.
- `api/agent_platform/mcp_connections.py`: Scoped account review digest verified under the existing lock before local revocation.
- `api/agent_platform/mcp_connection_http.py`: Existing owner-authenticated disconnect route accepts explicit current review digest.
- `web/frontend/src/workspace-controller.js`: Validate bounded live-request file and connection review receipts.
- `web/frontend/src/PersonalTemplate.jsx`: Separately select and confirm deletion or account revocation in the current authenticated view.
- `web/frontend/src/NativeMcpCenter.jsx`: Additional Google authorization reviews exact scopes and confirms only a new alias.
- `api/tests/test_first_party_chat.py`: Verify native intents, ownership and read-only review receipt isolation.
- `web/frontend/tests/native-routing.spec.js`: Exercise explicit selection and exact committed browser mutation receipts.
- `docs/codebase/HUMAN_CAPABILITY_PARITY.json`: record the exact owner-bound conversation locator as partial native history navigation, no additional authority.

## 2026-12-26 — Owner-scoped conversational capability inventory
- `api/agent_platform/capability_overview.py`: Read current native configuration, current owner memory/history consent and reviewed owner-connected metadata only; fixed rendered feature inventory, no remote provider discovery or task execution.
- `api/agent_platform/first_party_chat.py`: Route standalone natural capability questions to the existing scoped server-selected direct checkpointed read, avoiding model inference and unrelated Computer/remote app discovery in ordinary ledger-backed text chats.
- `api/agent_platform/platform_capabilities.py`: Bind the exact server-selected empty-argument capability overview read without widening other native operation authority.
- `api/tests/test_first_party_chat.py`: Test natural question selection, mixed objective exclusion, fixed owner metadata projection, consent and revocation revalidation.
- `api/tests/test_first_party_request_ledger_postgres.py`: Qualify real graph checkpoint/ledger replay with independent owner consent, app metadata and zero inference for standalone capability overview.

- `api/agent_platform/README.md`: Document capability overview direct path and privacy boundaries.
- `api/agent_platform/foreground_recovery.py`: Apply the same metadata-only standalone overview scope before recovery admission and replay, avoiding redundant unrelated connector discovery or durable grants.
## 2026-12-26 — Review new human-only route inventory

- `docs/codebase/HUMAN_CAPABILITY_PARITY.json`: Review and classify additional native HTTP endpoints as human or runtime protocol only; no implicit model authority or permission change.



## 2026-12-26 — Bounded browser session diagnostics preview

- `.github/workflows/dragonzpyder-api.yml`: Include privacy/CSRF and disposable PostgreSQL session-admission, owner cross-link, replay, retention and consent tests in existing API and budget CI.
- `api/agent_platform/frontend_diagnostics.py`: Authenticate Personal owner and CSRF through existing resolver; default-off, server-issued sessions, typed metadata, bounded transactional admission and revocation, exact owner-linkage, existing worker retention.
- `api/agent_platform/migrations/20261226_frontend_diagnostics.sql`: Manual additive conversation DB tables with strict enum/size constraints, scoped foreign key and bounded retention indexes; not applied.
- `api/tests/test_frontend_diagnostics.py`: Synthetic API redaction/authorization, disposable PostgreSQL owner isolation, deduplication, request linkage, consent and retention; local two tests passed, PG CI pending.
- `api/admin_evidence.py`: Add bounded audited browser session and request-linked observation projections; pseudonymize owner reference via existing HMAC and distinguish capture-disabled or missing data.
- `api/agent_platform/first_party_chat.py`: Advertise non-authorizing diagnostics feature flag and prune retained expired browser diagnostics with existing maintenance worker; never block chat on failure.
- `api/main.py`: Register dedicated authenticated diagnostics router and permit exact UUID browser-session Admin evidence via existing service-authenticated read endpoint.
- `web/main.py`: Forward only reviewed browser-session Admin views and validated UUID after existing administrator identity/role check and actor audit.
- `web/frontend/src/frontend-diagnostics.js`: Client-side fixed-enum boot, render, navigation, HTTP result, error, pagehide events; server consent/session, bounded batches, no user content or URL capture.
- `web/frontend/src/DiagnosticConsent.jsx`: Native profile settings consent control; default unavailable, explicit toggle, revoke removes stored observations, readback required; no new tracking before consent.
- `web/frontend/src/AccountTemplate.jsx`: Expose diagnostic consent within authenticated Data and privacy settings with owner lifecycle; no anonymous session capture.
- `web/frontend/src/PersonalTemplate.jsx`: Emit fixed shell/theme/surface React render and transition metadata; no DOM, user labels or screen recording.
- `web/frontend/src/admin.jsx`: Browser session listing, exact timeline, first observed issue and correlated request drilldown in existing Admin evidence view, not proof of root cause or closure.
- `web/frontend/src/main.jsx`: Initialize fixed pre-consent boot prelude for authenticated app/account path and report hydration categories, never raw errors.
- `web/frontend/src/runtime.jsx`: Classify only reviewed first-party request families, HTTP status/timing/failure; no full paths or payloads, no retry or behavior change.
- `web/frontend/src/workspace-controller.js`: Start diagnostics only for verified native identity and enabled feature, stop on owner change; explicit stream receipt and response/error categorization independent of execution authority.
- `web/frontend/playwright.config.mjs`: Include synthetic frontend diagnostic regressions in existing browser test matrix.
- `web/frontend/tests/frontend-diagnostics.spec.js`: Mock browser opt-in/decline, reload, navigation, allowlisted failure, pagehide, responsive Admin timeline and exact request link.
- `web/privacy.html`: Disclose only the gated optional diagnostic categories, authorized troubleshooting access, default-off consent and retention/removal choice.

## 2026-12-26 — Browser diagnostics consent compatibility
- `web/frontend/src/AccountTemplate.jsx`: Preserve the existing data/privacy resource layout and show a compact truthful status when optional diagnostics is unavailable; enabled-account revocation remains visible even with platform collection off.
- `web/frontend/src/DiagnosticConsent.jsx`: Keep explicit consent, bounded disclosure and authoritative readback; reject malformed preferences and preserve status after revocation.
- `web/frontend/tests/frontend-diagnostics.spec.js`: Exercise explicit Settings opt-in/out at both widths, disabled-platform revocation and transport failure without opening a diagnostic session.
- `web/frontend/tests/native-routing.spec.js`: Preserve all sixteen fixed visual reference checks, explicitly verify unavailable diagnostics in the platform-disabled Settings fixture.
- `web/account.css`: Explicit opt-in control keeps a 44px labelled target and readable inline label on both desktop and mobile; no visual changes when unavailable.

## 2026-12-26 — Narrow Settings diagnostics status
- `web/frontend/src/DiagnosticConsent.jsx`: Short visible unavailable status with explicit full diagnostic label/title avoids wrapping the mobile privacy footer; no change to available consent or disabled-but-opted-in revocation.
- `web/frontend/tests/frontend-diagnostics.spec.js`: Assert visible compact status and full unavailable title rather than reducing consent or revoke coverage.
- `web/frontend/tests/native-routing.spec.js`: Preserve all existing fixed screenshot gates; verify compact visible and fully labelled status in disabled platform Settings.
## 2026-12-26 — Copy the current native conversation locator
- `web/frontend/src/PersonalTemplate.jsx`: Current authenticated owner-scoped native chat header copies canonical URL; no public share permission, no archive or unverified conversation.
- `web/frontend/src/design-tokens.css`: Compact persistent header affordance and accessible clipboard status, preserve narrow viewport sizing.
- `web/frontend/tests/native-routing.spec.js`: Mock clipboard and exact owner chat selection; copied route contains only native conversation ID and no token.
## 2026-12-26 — Direct contact-email lookup and compact exact foreground action steps

- `api/agent_platform/tool_relevance.py`: Literal owner-relative contact email intent only; do not infer identity or treat ambiguous relationships as authority.
- `api/agent_platform/mcp_managed_catalog.py`: Unique authorized People search hint, same-turn contact-candidate confirmation fence on MCP action preparation/Workspace creation, exact described schema digest, explicit provider receipt state.
- `api/agent_platform/mcp_primitive.py`: Bind exact schema hash from the trusted same-request action description, and guide direct Contacts lookup with observed candidate confirmation.
- `api/agent_platform/harness.py`: Bounded compact foreground described-action step with one same-budget repair rather than token expansion; no tool forcing or new permission; guide contact candidate confirmation.
- `api/agent_platform/mcp_actions.py`: Reject described action schema drift before preparation while preserving independently isolated native form contract. For exact Gmail send response, one authorized same-account Sent metadata readback, no resend or delivery/body proof.
- `api/agent_platform/run_telemetry.py`: Allow fixed safe contact-confirmation denial category, no contact data.
- `api/tests/test_google_workspace_mcp.py`: Owner-relative canonical Contacts route, ambiguous account and non-lookup denials.
- `api/tests/test_mcp_primitive.py`: Exact fixture contact schema/read, digest-bound action preparation and mismatch denial.
- `api/tests/test_mcp_actions.py`: Confirmation and schema-drift fail before action preparation.
- `api/tests/test_mcp_artifact_binding.py`: Ordinary Gmail send exact readback with no additional send.
- `api/tests/test_core_harness_reliability.py`: Compact guidance before inference, fixed upper repair budget and unrelated/complex step exclusion.
- `web/frontend/src/McpActionReview.jsx`: Show verified Sent metadata distinctly from unverified provider response and recipient delivery.
- `web/frontend/tests/native-routing.spec.js`: Verify exact action receipt copy in Approvals fixture.


## 2026-12-26 — Exact Personal Gmail attachment preparation
- `api/agent_platform/tool_relevance.py`: Narrow natural email-with-file intent, exact explicitly addressed recipient and unambiguous selected/published candidate resolution; reject mixed content modification/no file authorization.
- `api/agent_platform/first_party_chat.py`: Preserve verified selected and same-conversation published metadata references; pure attachment send avoids Computer admission, native image/text materialization and unrelated workflow/media dispatch.
- `api/agent_platform/foreground_recovery.py`: Keep the same pure attachment admission ceiling read-only for file handling; do not obtain Computer/Media/workflow scope for a reference-only transfer.
- `api/agent_platform/mcp_managed_catalog.py`: Use trusted original routine objective even when reduced harness omits the general prefetch objective. Hint one admitted Gmail action and exact owner Contacts lookup; block missing/ambiguous file or recipient, wrong account/schema, extra recipients or plain-send substitute before preparation.
- `api/agent_platform/mcp_primitive.py`: Advertise the scoped attachment route and contact confirmation requirement via existing single primitive. Read-only generic catalog is not evidence Gmail send is unsupported; exact live schema remains required.
- `api/agent_platform/mcp_actions.py`: Gmail artifact-bound actions always prepare separately reviewed exact recipient/body/file approvals, one idempotent approval per origin; no automatic routine dispatch or uncertain replay. Plain send and other existing action contracts retained.
- `api/tests/test_mcp_actions.py`: Verify reduced route hint, missing/foreign/wrong artifact and recipient denial, exact schema review, real PostgreSQL one-shot explicit approval/dispatch and ordinary plain send policy using synthetic nonmusic attachment.
- `api/tests/test_first_party_request_ledger_postgres.py`: Exercise actual selected-Library email request with provider-free checkpointed model, no Computer transport or content read, foreign file denied.
- `api/tests/test_shared_artifacts_postgres.py`: Qualify Gmail binding on real same-conversation published receipt and deny missing/mismatched publication, wrong conversation and other owner.
## 2026-12-26 — Concrete reviewed developer appearance preview
- `api/agent_platform/platform_capabilities.py`: Native account-only developer/style intent selects fixed reviewed dark or light workbench recipe; delegated visual taste selects a concrete calm palette.
- `api/agent_platform/first_party_chat.py`: Describe the actual selected style and preserve the explicit in-chat Save boundary in both direct and recovered preview path.
- `api/agent_platform/surfaces/web.py`: Extend fixed version 7 appearance preset enum with developer recipes; no model-supplied arbitrary preferences or action.
- `web/frontend/src/GenerativeUI.jsx`: Accept only the known developer preset IDs in validated native account editor.
- `web/frontend/src/AppearanceSettings.jsx`: Populate exact contrast-aware teal palette, supported JetBrains Mono, readable text, compact spacing, controlled glow, and local developer-workbench sample; save only revision-checked deliberate changes without altering unrelated account preferences.
- `api/tests/test_first_party_chat.py`: Natural wording, external/negative intent exclusion, bounded direct response and exact preset ID.
- `web/frontend/tests/native-routing.spec.js`: Real dark/light appearance preview, contrast checks, unchanged current account before explicit save, exact revision patch and saved readback.

## 2026-12-26 — Documented OpenRouter terminal accounting and typed voice allowance
- `api/agent_platform/gateway_stream.py`: Normalize the documented usage-bearing repeated normalized/native finish with empty delta and assistant role; preserve strict payload/conflict/bounds/DONE checks, record fixed shape only.
- `api/main.py`: Correlate normalized accounting count and safe rejected frame shape with gateway/origin request IDs without retaining provider values.
- `api/agent_platform/openrouter_voice.py`: Authenticated local availability, same existing daily/active allowance in preflight and locked start, safe typed reason and UTC Retry-After; no additional provider call when quota blocked and no cap increase.
- `web/companion.js`: Check native session capacity before microphone acquisition; present explicit daily/active denial, preserve no auto retry or retired transport fallback.
- `api/tests/test_gateway_stream.py`: Exact documented accounting fixture and private shape redaction; no post-terminal content/reasoning/tool acceptance or incomplete reply.
- `api/tests/test_fastapi_gateway.py`: Mock OpenRouter SSE documented accounting acceptance with one inference and correlated typed payload rejection.
- `api/tests/test_openrouter_voice.py`: Real PostgreSQL voice canonical reply/TTS/playback from documented terminal accounting and no TTS/replay on malformed stream; actual three closed-session UTC cap, owner isolation, typed denial and no provider check after local exhaustion.
- `web/frontend/tests/native-routing.spec.js`: Native session lifecycle preflight and explicit preflight/race quota rejection with no repeat or microphone acquisition when preflight blocked.
- `docs/first-party-structured-trace.md`: Document upstream terminal accounting shape, safe diagnostic metadata and unchanged quota semantics.

- `docs/codebase/HUMAN_CAPABILITY_PARITY.json`: Review the exact authenticated availability route as a human/session-protocol read, not independent capability authority.

## 2026-12-30 — Files quota recovery hotfix
- `web/frontend/src/NativeFileLibrary.jsx`: Expose digest-bound single and bulk file deletion with exact confirmation, verified deletion receipts, authoritative quota refresh and no automatic retry or new permissions.
- `web/frontend/playwright.config.mjs`: Include the separate Files quota recovery regression in the normal browser test suite.
- `web/frontend/tests/files-quota.spec.js`: Verify single cancellation, exact bulk selection, unconfirmed deletion recovery, mobile layout and released file slots using synthetic owner fixtures.
