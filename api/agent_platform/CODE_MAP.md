# api/agent_platform — navigation

The reduced Personal text profile in `harness.py` uses `computer_filesystem.py` so the stock Deep Agents file tools, Python, shell, and artifact transfers share one admitted workspace. `runtime.py` selects it before creating specialist models. `first_party_chat.py` applies the operator rollout setting and `foreground_recovery.py` retains the profile across interrupted requests. Its one connected-app `mcp` schema delegates to the existing broker via `mcp_primitive.py`, preserving authorization and structured receipts. The same profile binds only the independently gated `web_search` and `web_fetch` research primitives using `web_research.py`, even when Computer is unavailable; source grants and persistence remain scoped. See the [execution flow](../../docs/codebase/IMPLEMENTATION.md#reduced-first-party-text-harness).

Core harness qualification follow-up (2026-12-15): `gateway_client.py` distinguishes trusted internal compaction from user text and emits only structural attribution. `progress_guard.py` reads exact current-turn receipts from injected trusted checkpoint state; `orchestration.py` adds dependency-ready Send waves, failure isolation and an optional existing checkpointer. The internal paid runner retains all staging and atomic-budget gates. No new public action surface or replay authority. Actual SDK/mock transport, long-objective graph and real PostgreSQL tests are in the API CI matrix; pending results and integrated #407 acceptance.


Core harness reliability (2026-12-15, review branch): `runtime.py` binds `gateway_client.py` on the existing metered gateway path. `gateway_context.py` applies the same protocol validator locally and bounds recognized standalone summary history into rolling requests. `harness.py` configures earlier upstream compaction for gateway supervisors/specialists and bounded output repair; `progress_guard.py` retains exact graph-local receipt pages. No new tool authority, provider, scheduler or canonical checkpoint rewrite. CI and authenticated long-objective replay pending; exact historical summary producer not yet conclusively attributed.

GitHub App read pilot (2026-12-09): `mcp_connections.py` registers a pinned GitHub provider only under `DRAGONZPYDER_GITHUB_APP_MCP_ENABLED=1`, with environment-held client credentials and the existing owner-bound OAuth manager. Only `get_file_contents` and `issue_read` are reviewed; no write or scheduled grants. Real browser OAuth and egress qualification pending.


Runtime-package cleanup (2026-12-05): Three test-only helpers now live in `api/tests/` with their existing acceptance tests. No runtime routes, tool policies, computer transport, workflow registration, or feature gates changed. Older workflow and Operly paths remain pending actual authority, configuration, persisted-work and external-consumer audit. CI pending.

Conversation-bound MCP receipt increment (2026-12-05): The authenticated first-party chat binds newly prepared actions to its conversation in the encrypted approval payload. A selected interactive account/tool catalog exposes `get_mcp_action_status` to read only the exact original conversation's owner-scoped receipt state. This does not grant execution, expose remote payloads, or resume automatically; it supports a subsequent user turn. Existing unbound approvals remain in Connected Apps. The existing owner-checked history and workflow-results polling responses now also carry a separate minimal action status projection; the web transcript deduplicates by action ID and replaces status in the originating conversation. This delivers status without model inference or checkpoint mutation. Automatic agent resumption and workflow pause/resume remain pending; no additional database migration. CI pending.

Interactive MCP forms increment (2026-12-05): `mcp_interactive.py` implements manual modern SDK multi-round-trip tool calls through the existing exact user-approved action ledger. Independently reviewed `interactive_action_tools` must be a subset of `approval_tools`; the separate interactive feature gate and all original approval/OAuth/egress gates apply. Each round is claimed before dispatch. Supported input-required responses are a single bounded form request with opaque nonempty server state and enum-string, boolean or bounded-integer fields. Encrypt the original arguments, exact provider/account/schema/description, question and opaque state; rotate the approval digest atomically and retain the original expiry. Only the question is exposed to the user approval UI, never the state. Send exact user-entered selections via the underlying SDK session with same tool and original arguments. No automatic SDK retry, model-generated answers, or permission widening. Max three questions within 15 minutes. URL/free-text/credential forms, direct legacy callbacks, sampling/roots and task extensions are not supported. Cancellation is local and does not undo earlier remote effects. No additional DB migration beyond the existing approval ledger; production activation, real-provider acceptance, native Android and chat/workflow continuation remain pending.

Durable connector grants increment (2026-12-05): `mcp_durable_grants.py` adds explicit expiring, owner-bound access for unstarted finite native MCP workflows, with frozen plan digest and selected exact scheduled-read tool IDs. The user reviews the plan and account scopes in workflow details, then authorizes a 1–720 hour grant. Approval fences the existing executor, preventing a race with an already-started phase. Each wake checks the grant and live active identity instead of relying on an open browser session; current account, provider, OAuth scopes and scheduled tool policy are rechecked by the broker. Expiry, revocation or a disabled grant gate fail closed; revocation requests workflow cancellation. Ordinary workflows retain original session-based authority. No automatic renewal, recurring or event-parent grants, unattended writes, initial attachments/workspace or computer. Manual conversation-DB migration and production qualification remain required.

Exact MCP action approval increment (2026-12-05): `mcp_actions.py` and a dedicated manual migration store encrypted, exact action drafts with an owner-bound digest and one-shot execution fence. A reviewed modern provider may declare `approval_tools` as exact tool names mapped to required OAuth scopes; these must be disjoint from reviewed reads and scheduled tools. The interactive catalog only discovers, describes and prepares actions. The existing browser session/CSRF-checked Connected Apps panel displays exact arguments and separately approves or rejects. The service claims once, rechecks authorization, provider identity, schema and arguments, and invokes the same MCP broker. A completed receipt confirms provider response, not verified external effect. Uncertain executions are never blindly replayed. Feature gated and not live-qualified. No unattended grants, MRTR/elicitation continuation, Android UI, or automatic retention cleanup yet. See the change record and tests for details.

Model-selected capabilities: `harness.py` provides compact guidance, detailed workflow documentation and a per-run selector for authorized optional tool families or exact names. `first_party_chat.py` constructs workflow candidates independently of wording, with exact request-ledger proposal confirmation for missing direct consent; `native_workflows.py` creates parent budgets at registration; `hatchet_cron.py` supports bounded proposals. Legacy phrase checks remain only for direct-dispatch consent, not exposure. See [workflow capability guide](../../docs/codebase/IMPLEMENTATION.md#model-led-workflow-capability-guide). CI and production qualification pending.

The follow-up adds modern SDK exact, operator-reviewed resource URI and argument-free prompt grants via the same encrypted OAuth account manager. Interactive selected accounts may discover/read these with separate `discover_mcp_context` and `read_mcp_context` tools, using existing per-run quotas and live reauthorization; no wildcard URI, provider-directed network fetch, prompt execution, scheduled context access, or implicit tool authority. Only bounded text results are accepted and remote prompt roles discarded. Legacy/Operly tool paths unchanged. The synthetic SDK test now uses an explicit localhost Host allowlist with rebinding protection retained. CI/live qualification pending.

MCP host compatibility foundation (2026-12-05): `mcp_host.py` adds sanitized protocol/capability negotiation and opt-in pinned official SDK 2.3.0 discovery/invocation alongside the current legacy adapter, within the same `mcp_broker.py` and account grants. Reviewed read tools and exact opt-in resource/prompt reads are implemented; subscriptions/elicitation/tasks/apps are not yet operational. See `MCP_HOST_ARCHITECTURE.md`. Live and dependency qualification pending.

Common native event foundation (2026-12-05): `event_registry.py` defines nine implemented event schemas, including the owner-scoped appearance revision event; `hatchet_library_events.py` is now the generic event publisher/outbox, subscription and dispatcher (legacy module path retained). Hatchet receives opaque event IDs; the API validates ownership, typed predicates and exact draft confirmation. One-shot grants reuse native executor and may grant access to only the triggering file. Library, memory, chat and workflow publishers are connected. No independent long-lived grant, general recurrence, arbitrary external source or production qualification yet.

Natural-language timed scheduling (2026-12-05): `execution_contract.py` recognizes explicit clock/calendar timing without workflow keywords; `first_party_chat.py` returns persisted UTC wake receipts and defers future artifact verification to the execution phase. Worker cron registration is independent of API-only feature flags; API still owns admission. Production verification pending.

Hatchet-native cron pilot (2026-12-05): `hatchet_cron.py` binds native SDK 1.x cron creation/deletion, private worker wake and owner-scoped management. Existing finite workflow execution and budgets are reused per Hatchet run. PostgreSQL grants and occurrence receipts do not calculate fire times. Gate and live qualification required.

First-party capability admission (2026-12-05): `first_party_chat.py` derives automatic tool selection from authenticated ledger-backed execution rather than a client toggle; `execution_contract.py` recognizes explicit schedule intent, and `harness.py` explains the current finite-only scheduling limit. Provider and owner admission remain separate. Production verification pending.

Outage recovery (2026-12-04): signed exact-ID provider absence readback supplements scoped destroy for stale ledger allocations; generic failures and unidentified absent inventory never release holds. Existing Hatchet maintenance leases overdue confirmed dispatches and stale in-flight workflows through the advisory-lock/checkpoint recovery path, not an independent queue. See change records and restart tests; live recovery is not yet verified.

Universal workflow discovery uses the existing provider registry in discovery-only mode. Native event subscriptions claim unique deliveries; cron plans deduplicate stable observed IDs before actions in normalized storage. Exact reviewed persistent cron/event grants have nullable occurrence/duration limits, are checked against the live owner and claimed parent delivery, and survive normal session expiration but not revocation. Event lineage prevents self/cross-subscription recursion. The real immediate cron run uses the same dispatch, claim, budget and effect fences; lists paginate. No additional model tool or provider is enabled.

Native timed workflows: `native_workflows.py` supports offset-bearing one-shot starts and receipt-relative phase waits, via existing Hatchet dispatch and PostgreSQL due leases. Legacy plan hashes and current tool-chain fields are preserved. No live elapsed-time acceptance implied.

Parallel pilot: `web_research.py` implements an explicit `parallel` search provider at a fixed public MCP endpoint, with bounded search-only handshake and normalized candidate sources. It does not register arbitrary remote tools or grant private connections. Anonymous mode is for personal/testing use; retain existing provider configuration until approved cutover.


Ollama hosted search (configured credentials): both harness search entrypoints select the fixed REST search adapter in `web_research.py`, preserving the existing evidence schema and direct source-grant reader. Legacy explicit staging monitor providers are retained until their migration. No provider SDK or separate computer required.


Shared runtime, execution, capabilities and persistence modules.

Start at [CODEBASE.md](../../CODEBASE.md), [file inventory](../../docs/codebase/FILE_INDEX.md) and [execution flows](../../docs/codebase/IMPLEMENTATION.md). For current checkout-specific symbols, dependency candidates and tests, generate the source index. Keep this guide current with changes to this directory.

Source reading (opt-in): `web_research.py` creates a fresh search/fetch grant for each graph. HTTPS source reads use validated numeric IP pinning with original TLS hostname, no redirects or credentials, bounded bytes/text. Search receipt and source text are evidence, not factual verification. Live acceptance pending.

## Child directories

- [benchmarks](benchmarks/)
- [evals](evals/)
- [migrations](migrations/)
- [reports](reports/)

## Files

The reduced Personal text profile binds [workflow_primitive.py](workflow_primitive.py) as one workflow tool over the existing native, cron and event handlers. [workflow_state.py](workflow_state.py) supplies scoped database observations through the durable provider registry.

| Path | Responsibility / navigation | Evidence |
| --- | --- | --- |
| [`AGENT_HARNESS_V2.md`](AGENT_HARNESS_V2.md) | Documentation: AGENT HARNESS V2; check date and canonical status. | Indexed |
| [`AGENT_HARNESS_V3.md`](AGENT_HARNESS_V3.md) | Documentation: AGENT HARNESS V3; check date and canonical status. | Indexed |
| [`BENCHMARK_3_SCENARIOS.md`](BENCHMARK_3_SCENARIOS.md) | Documentation: BENCHMARK 3 SCENARIOS; check date and canonical status. | Indexed |
| [`BUSINESS_CANARY_FIVE_MINUTE_STAGING.md`](BUSINESS_CANARY_FIVE_MINUTE_STAGING.md) | Documentation: BUSINESS CANARY FIVE MINUTE STAGING; check date and canonical status. | Indexed |
| [`LOCAL_COMPUTER_AUTONOMY.md`](LOCAL_COMPUTER_AUTONOMY.md) | Documentation: LOCAL COMPUTER AUTONOMY; check date and canonical status. | Indexed |
| [`MIGRATION_AUDIT_2026-11-19.md`](MIGRATION_AUDIT_2026-11-19.md) | Documentation: MIGRATION AUDIT 2026 11 19; check date and canonical status. | Indexed |
| [`OPERLY_BUSINESS_CANARY.md`](OPERLY_BUSINESS_CANARY.md) | Documentation: OPERLY BUSINESS CANARY; check date and canonical status. | Indexed |
| [`PERSONAL_GOALS.md`](PERSONAL_GOALS.md) | Retired Personal goal, wake and execution graph migration history; retained canonical copy of the former duplicate goal-controller note. | Indexed |
| [`README.md`](README.md) | Documentation: README; check date and canonical status. | Indexed |
| [`REAL_LONG_HORIZON_STAGING.md`](REAL_LONG_HORIZON_STAGING.md) | Documentation: REAL LONG HORIZON STAGING; check date and canonical status. | Indexed |
| [`SHARED_WORKFLOW_DISPATCH.md`](SHARED_WORKFLOW_DISPATCH.md) | Documentation: SHARED WORKFLOW DISPATCH; check date and canonical status. | Indexed |
| [`TOOL_RUNTIME_ARCHITECTURE.md`](TOOL_RUNTIME_ARCHITECTURE.md) | Documentation: TOOL RUNTIME ARCHITECTURE; check date and canonical status. | Indexed |
| [`UNIVERSAL_MCP_CONNECTIONS.md`](UNIVERSAL_MCP_CONNECTIONS.md) | Documentation: UNIVERSAL MCP CONNECTIONS; check date and canonical status. | Indexed |
| [`UNIVERSAL_MCP_RUNTIME.md`](UNIVERSAL_MCP_RUNTIME.md) | Documentation: UNIVERSAL MCP RUNTIME; check date and canonical status. | Indexed |
| [`WEB_MONITORING.md`](WEB_MONITORING.md) | Documentation: WEB MONITORING; check date and canonical status. | Indexed |
| [`__init__.py`](__init__.py) | Navigation hint:   init  ; source behavior not independently reviewed. | Indexed |
| [`artifact_evidence.py`](artifact_evidence.py) | Matches successful writes to later reads of the latest exact virtual path; filenames alone are not evidence. | Reviewed |
| [`budget_reservations.py`](budget_reservations.py) | PostgreSQL AtomicBudgetStore and Decimal validation; transactional budget holds and unknown-cost reservations. | Reviewed |
| [`business_canary.py`](business_canary.py) | Navigation hint: business canary; source behavior not independently reviewed. | Indexed |
| [`business_canary_cli.py`](business_canary_cli.py) | Navigation hint: business canary cli; source behavior not independently reviewed. | Indexed |
| [`capability_hub.py`](capability_hub.py) | Run-scoped provider binding and model-led schema exposure; shared gateway ceiling. | Reviewed |
| [`computer_capabilities.py`](computer_capabilities.py) | Model-facing descriptions and declared template manifest; optional wording experiment, not authority or live verification. | Source reviewed; acceptance pending |
| [`chat_history_projection.py`](chat_history_projection.py) | Read-only committed conversation answer and bounded receipt/artifact projection; authenticated owner and storage remain the HTTP caller responsibility. | Reviewed |
| [`computer.py`](computer.py) | Signed transport for existing Operly sandbox runner; not itself a bound agent tool. | Reviewed |
| [`delegation_trace.py`](delegation_trace.py) | Privacy-minimal LangChain callback measuring task invocation and overlap without prompts or outputs. | Reviewed |
| [`eval_runner.py`](eval_runner.py) | Navigation hint: eval runner; source behavior not independently reviewed. | Indexed |
| [`evaluation.py`](evaluation.py) | Navigation hint: evaluation; source behavior not independently reviewed. | Indexed |
| [`first_party_chat.py`](first_party_chat.py) | First-party Personal HTTP session, conversations, chat, streaming, request ledger, goal lookup and cancellation; resolves owner before execution and binds managed MCP tools. Delegates history evidence projection to chat_history_projection.py and exact request/checkpoint semantics to foreground_request_contract.py. | Reviewed |
| [`foreground_request_contract.py`](foreground_request_contract.py) | Server-owned original-objective, exact checkpoint/ledger identity and recovered artifact projections shared by router and recovery worker. | Reviewed |
| [`first_party_voice.py`](first_party_voice.py) | Historical realtime end and expiry cleanup only. | Reviewed |
| [`frontier_batch.py`](frontier_batch.py) | Navigation hint: frontier batch; source behavior not independently reviewed. | Indexed |
| [`frontier_stress.py`](frontier_stress.py) | Navigation hint: frontier stress; source behavior not independently reviewed. | Indexed |
| [`gateway_parent_budget.py`](gateway_parent_budget.py) | ParentBudgetGateway reserves a conservative ceiling before dispatch; ambiguous costs retain their hold. | Reviewed |
| [`gateway_context.py`](gateway_context.py) | Local protocol preflight, bounded summary partitioning and rolling request assembly. | CI pending |
| [`gateway_client.py`](gateway_client.py) | Shared gateway SDK client with local rejection and upstream summary adapter. | CI pending |
| [`gateway_protocol.py`](gateway_protocol.py) | Validates bounded internal OpenAI-compatible tool-call request and response schemas; never executes tools. | Reviewed |
| [`voice_presentation.py`](voice_presentation.py) | Speech projection, phrase buffer and conservative conversational preview eligibility. | Implemented; verification pending |
| [`gateway_stream.py`](gateway_stream.py) | Assemble bounded upstream SSE, deliver provisional SDK text and withhold terminal tool calls/receipt until validated accounting. | Implemented; verification pending |
| [`harness.py`](harness.py) | Deep Agents construction, specialist prompts/specifications, virtual StateBackend and call/progress limits; accepts explicitly delegated tools. | Reviewed |
| [`harness_middleware.py`](harness_middleware.py) | Run-local inference and tool dispatch middleware factories; graph composition and ordering remain in harness.py. | Reviewed |
| [`jobs.py`](jobs.py) | Hatchet task factories and API delegation for bounded internal agent jobs and ping. | Reviewed |
| [`key_budget.py`](key_budget.py) | Provider-enforced non-resetting OpenRouter per-key cap verification before paid staging tests. | Reviewed |
| [`live_operly_mcp_smoke.py`](live_operly_mcp_smoke.py) | Navigation hint: live operly mcp smoke; source behavior not independently reviewed. | Indexed |
| [`live_platform_tool_smoke.py`](live_platform_tool_smoke.py) | Navigation hint: live platform tool smoke; source behavior not independently reviewed. | Indexed |
| [`local_monitor.py`](local_monitor.py) | Worker-health monitor with local tools, policy decisions and PostgreSQL deduplication/history; no model or remote accounts. | Reviewed |
| [`local_monitor_cli.py`](local_monitor_cli.py) | Navigation hint: local monitor cli; source behavior not independently reviewed. | Indexed |
| [`local_tools.py`](local_tools.py) | Operator-defined read-only worker observations (memory/disk/time); not user's computer or arbitrary shell. | Reviewed |
| [`mcp_adapter.py`](mcp_adapter.py) | ApprovedMCPServer and reviewed remote bindings; allowlisted hosts/tools, no arbitrary stdio or user endpoints. | Reviewed |
| [`mcp_broker.py`](mcp_broker.py) | Provider-neutral grant-scoped discovery, tool schema validation, invocation receipts, lazy catalog tools. | Reviewed |
| [`mcp_connection_http.py`](mcp_connection_http.py) | Browser/native connection start, callback, completion, listing and disconnect routes; session/CSRF boundary. | Reviewed |
| [`mcp_connections.py`](mcp_connections.py) | Reviewed provider OAuth discovery and encrypted user-scoped connection lifecycle; not MCP protocol transport. | Reviewed |
| [`mcp_managed_catalog.py`](mcp_managed_catalog.py) | ManagedMcpRunCatalog rechecks account authorization and token freshness on describe/invoke without checkpoint credentials. | Reviewed |
| [`memory.py`](memory.py) | PersonalMemory and Mem0 configuration for separately provisioned or explicitly approved shared pgvector; caller owns consent. | Reviewed |
| [`model_capabilities.py`](model_capabilities.py) | Fixed OpenRouter catalog preflight for advertised tool support and context size; live smoke still required. | Reviewed |
| [`monitor.py`](monitor.py) | Deterministic staging web monitor: normalize snapshots, compare sources, fingerprint and persist state across wakes. | Reviewed |
| [`native_canary.py`](native_canary.py) | Finite native-only scheduled LangChain tool canary with signed Personal scope and persisted receipts. | Reviewed |
| [`openrouter_spend_guard.py`](openrouter_spend_guard.py) | Strict provider cap preflight, rejecting missing, reset or excessive limits before model dispatch. | Reviewed |
| [`operly_broker.py`](operly_broker.py) | Uses short-lived opaque Operly leases for bounded remote read-only discovery and execution; Operly independently rechecks authority. | Reviewed |
| [`operly_mcp_client.py`](operly_mcp_client.py) | Upstream LangChain MCP adapter loads authorized Operly tools from validated URL, token and exact allowlist. | Reviewed |
| [`operly_readonly_tools.py`](operly_readonly_tools.py) | Scoped LangChain adapter for Operly Kernel search/execute broker; broker rechecks live authority. | Reviewed |
| [`operly_workflow_dispatch.py`](operly_workflow_dispatch.py) | Shared Hatchet pulse dispatch to governed Operly business executor; explicit cron provisioning and dispatch gate. | Reviewed |
| [`ops_benchmark.py`](ops_benchmark.py) | Navigation hint: ops benchmark; source behavior not independently reviewed. | Indexed |
| [`orchestration.py`](orchestration.py) | LangGraph StateGraph and Send fan-out for bounded independent investigation tracks and sanitized reports. | Reviewed |
| [`paid_tool_smoke.py`](paid_tool_smoke.py) | Navigation hint: paid tool smoke; source behavior not independently reviewed. | Indexed |
| [`persistent_graph.py`](persistent_graph.py) | Historical graph status, integrity verification and scoped cancellation only. | Reviewed |
| [`persistent_tool_canary.py`](persistent_tool_canary.py) | Bounded three-wake model-selected local-tool canary; validates actual tool calls and persisted result digest. | Reviewed |
| [`personal_bridge.py`](personal_bridge.py) | Private Operly signed-session Personal entry point, isolated thread key, scheduled reads and receipt reporting. | Reviewed |
| [`personal_goal_tools.py`](personal_goal_tools.py) | Historical Personal goal status and scoped cancellation only. | Reviewed |
| [`personal_history_http.py`](personal_history_http.py) | Gated read-only archive conversation/message endpoints; archived content never replayed into agents. | Reviewed |
| [`personal_history_import.py`](personal_history_import.py) | Operator-only transcript export/prepare/seal/open/import with expected counts and approved owners; archive not a checkpoint. | Reviewed |
| [`progress_guard.py`](progress_guard.py) | Before-model middleware fingerprints current-turn tool actions and terminates repeated cycles as incomplete. | Reviewed |
| [`provider_pacing.py`](provider_pacing.py) | Gateway-local admission pacing and capped Retry-After parsing; not cross-replica accounting. | Reviewed |
| [`router.py`](router.py) | Internal service-authenticated experimental /internal/agents/run route. | Reviewed |
| [`runtime.py`](runtime.py) | Model selection, LangGraph checkpoint runtime, model client, telemetry and result/termination summaries. | Reviewed |
| [`scientific_oracles.py`](scientific_oracles.py) | Bounded deterministic Decimal numerical audits for quadratic gradient updates and trilinear interpolation; no dynamic code. | Reviewed |
| [`staging_smokes.py`](staging_smokes.py) | Navigation hint: staging smokes; source behavior not independently reviewed. | Indexed |
| [`synthetic_business_cron.py`](synthetic_business_cron.py) | Navigation hint: synthetic business cron; source behavior not independently reviewed. | Indexed |
| [`web_research.py`](web_research.py) | Bounded provider-specific search, query/excerpt normalization and source URL safety; external text untrusted. | Reviewed |
| [`worker.py`](worker.py) | Hatchet worker startup and conditional native workflow registration; legacy Personal wake, graph and controller registrations retired in this review branch. | Reviewed |
| [`workspace_bridge.py`](workspace_bridge.py) | Signed Operly workspace delegation bridge; scoped MCP bearer excluded from model context. | Reviewed |

Reviewed entries are source-inspected summaries; indexed entries are navigation only. Neither proves deployment.

## Integrated harness changes

- [model_capabilities.py](model_capabilities.py): Approved startup model preflight, including reviewed benchmark profile validation; selection uses the configured supervisor and specialist overrides.
- [artifact_formats.py](artifact_formats.py): Render bounded PDF, DOCX, XLSX and PPTX outputs from validated structured data.
- [file_skills.py](file_skills.py): Format-aware read/transform/generate/verify procedures and trusted fixed isolated parser programs; source-located extraction, PDF page rendering and OCR.
- [artifact_http.py](artifact_http.py): Authenticated owner-scoped upload, list, download and deletion; only committed artifacts visible.
- [artifact_object_store.py](artifact_object_store.py): Private encrypted S3-compatible bytes, conditional immutable writes and bounded reads.
- [artifacts.py](artifacts.py): Owner-bound encrypted metadata/bytes, quotas, pending reconciliation, independent readback and idempotent publication.
- [computer.py](computer.py): Signed scoped v2 runner transport with nonce-bound response verification and legacy compatibility.
- [computer_admission.py](computer_admission.py): Transactional per-owner/global VM exposure holds and unresolved cleanup fences.
- [computer_artifacts.py](computer_artifacts.py): Import selected authorized files, publish verified VM exports and inspect same-run rendered images through authorized media.
- [computer_run.py](computer_run.py): Lazy scoped VM allocation, bounded pre-dispatch capacity wait, per-call authority, deadlines, serialization and cleanup receipts.
- [computer_contract.py](computer_contract.py): Shared path and receipt validators for run lifecycle, filesystem, artifact/media transfer and recovery; no filesystem access or capability grant.
- Reviewed authoring procedures now live in [file_skills.py](file_skills.py); the experimental shadow classifier and provider transport are retired.
- [execution_contract.py](execution_contract.py): Shared bounded execution and exact current-turn checkpoint identification.
- [first_party_chat.py](first_party_chat.py): Bind native chat request ledger to selected MCP, artifact, computer, media and workflow capabilities, configured model and exact recovery while preserving login independence.
- [first_party_voice.py](first_party_voice.py): Historical realtime teardown only; native sessions use openrouter_voice.py.
- [harness.py](harness.py): Bind reviewed native, delegated and programmatic tools and bounded inference recovery in one Deep Agents graph.
- [mcp_broker.py](mcp_broker.py): Normalize relevance of authorized capability metadata while retaining schema and invocation grants.
- [mcp_managed_catalog.py](mcp_managed_catalog.py): Bound direct reviewed reads and QuickJS bridge, recheck account authority, enforce shared quotas and scheduled policy.
- [media_policy.py](media_policy.py): Validate selected inline image/audio bytes and approved model/modality payloads without arbitrary remote URLs.
- [media_tools.py](media_tools.py): Bind scoped media tools to capped metered provider gateway, durable attempts and verified artifact publication.
- [native_workflows.py](native_workflows.py): Hatchet finite phase dispatch through the common checkpointed harness with owner authority, shared model budget and no blind replay.
- [personal_bridge.py](personal_bridge.py): Use the configured model in the signed Operly Personal bridge.
- [progress_guard.py](progress_guard.py): Detect stagnant observed action loops and stop after unresolved external outcomes.
- [run_telemetry.py](run_telemetry.py): Privacy-minimal bounded callback for observed model/tool counts, latency and token usage; cost remains gateway-owned.
- [runtime.py](runtime.py): Use bounded exact-turn recovery, shared routing and execution telemetry for internal harness runs.
- [tool_outcomes.py](tool_outcomes.py): Classify observed native and external tool messages, distinguish unknown effects from successful results.
- [tool_relevance.py](tool_relevance.py): Rank authorized metadata conservatively and abstain on ambiguous matching.
- [worker.py](worker.py): Register native durable workflow, cron/event, maintenance and retained operator tasks; legacy Personal wake, graph and controller registrations removed.
- [workspace_bridge.py](workspace_bridge.py): Recover exact Workspace turn evidence on bounded failures and use the configured model without changing tenant scope.

### P0 gateway termination handling

`gateway_protocol.py` emits a fixed truncation code, `runtime.py` exposes the bounded opt-in metered-gateway output ceiling and exact-turn recovery, `personal_bridge.py` classifies the SDK envelope, and `first_party_chat.py` reports incomplete current-turn receipts. CI and live qualification pending.

The metered SDK transport explicitly disables provider streaming even when a graph is consumed with SSE/message callbacks. The outer graph stream is independent of the signed complete-response inference protocol.

Research search-only quota denial permits synthesis without further search execution: supervisor five, researcher two. The model call and deadline limits remain bounded; snippets do not prove full-page verification.

### Unified model construction
All production entrypoints use runtime.build_agent for role-specific model clients. Native workflow specialists inherit the same parent-budget job ID. The runtime preflight checks the configured supervisor, explicit specialist roles and eligible reviewed profiles. Existing capability arguments remain authority-scoped; no new tools granted by model routing.

### Bounded synthesis and invalid tool recovery
Normal supervisor has 16 model calls and specialist 7, with the last reserved for text-only synthesis. A typed gateway rejection of an undeclared tool batch permits one text-only, metered inference repair; no tool from that batch is dispatched. Generic errors are not retried. Builder's virtual-only scope is explicit. See progress_guard.py, gateway_protocol.py and test_progress_guard.py.


Grounded search: opt-in scoped web_search automatically reads up to five exact public search URLs, returns bounded source text and digests, and caches both success and failure across the graph. web_fetch returns the cached detailed read. Eight distinct attempts total, concurrency three. No new network authority.

Native personal memory: `memory.py` provides exact, explicitly entered PostgreSQL records; `first_party_chat.py` serves owner-bound CRUD and consented recall; `harness.py` binds only the read tool. Mem0 is an optional semantic extension, not a required provider call. No automatic extraction or cross-owner memory migration.

`computer_admission.py` owns PostgreSQL admission plus atomic, timestamp-fenced stale allocation reconciliation; `computer_run.py` selects global or owner recovery on definitive admission pressure. Provider cleanup requires original scope and a confirmed receipt; no release on ambiguous outcomes. Live qualification pending.

The existing native workflow worker registers periodic sandbox maintenance; `computer_admission.py` provides bounded original-scope cleanup and configured provider headroom. No new queue or scheduler. Live qualification pending.

Explicit durable computer phases reserve before inference and persist capacity-wait markers for Hatchet maintenance re-dispatch. The admission ledger marks provider dispatch before creation; old never-dispatched reservations are reclaimed without assuming unknown outcomes. See implementation flow and migration guides.

Warm computer pilot: `computer_admission.py` owns short-lived browser-conversation leases and the existing hold; `computer_run.py` adopts the original signed scope only after atomic claim and live authorization; `first_party_chat.py` gates the pilot off by default. No additional scheduler or service. Tests and live acceptance pending.

V4 Computer status: first_party_chat.py exposes an authenticated, read-only owner allocation aggregate, without runner health probing, credential disclosure, or direct execution authority. Existing ComputerRun and admission remain the only governed execution path; see implementation and change record.

Native DragonZpyder text harness may emit bounded version-1 dz-ui fences as optional response presentation. No execution or mutation authority is conveyed; the web renderer validates the schema. Voice and Operly guidance remain unchanged.

The native text harness gives the model semantic selection guidance and exact version-2 dz-ui schemas for twelve response components, preserving normal prose as default. The renderer, not model claims, validates bounded data and local-only controls; no new tool authority. Offline constructor test checks catalog and product/modality scoping; live model selection still requires qualification.

Native text guidance also describes version-3 reply widgets for necessary structured follow-ups. They prepare editable ordinary questionnaire messages only, not trusted authorization receipts; existing exact confirmations and action approval mechanisms remain authoritative.

Native text guidance describes version-4 live_records for actual account record panels. Only the frontend fixed read-only source catalog and explicit user Load action retrieve records; no generated endpoint, arbitrary MCP invocation or authority. Existing native tool and approval paths remain authoritative.

First-party chat history now projects widget_request_id from the unique exact owner-scoped completed request receipt, independently of research source evidence. This is presentation identity only; no permission or mutation authority.

Native text harness can select a top-level version-5 action_review panel only to surface existing account-wide exact MCP approvals/provider questions. The model cannot supply approval authority or action arguments in UI schemas; the shared native reviewer uses existing backend owner/digest/CSRF/live authorization checks.

The native text harness describes version-6 execution_records and static streaming previews. First-party history projects only bounded current-response receipt metadata from unique exact owner-scoped ledger matches. The existing root public SSE transport excludes raw tool payloads, private reasoning and subordinate state; no new endpoint or tool authority.

Shared typed inference failure classification and public execution receipt projection live in `execution_contract.py`; the Personal bridge retains compatibility exports only.

The capability hub also assembles all trusted root tool families and rejects collisions before graph creation. Provider execution grants remain separate.

`execution_contract.py` owns single-dispatch bounded graph execution, cancellation/authority polling and exact-turn checkpoint readback; callers retain their specific admission and resource cleanup.

Web Surface schema discovery uses the existing harness and capability hub; `surface_web_describe` is a read-only guide for Web text chat only. Native product/account tools are unchanged.

First-party chat accepts explicit Web or Android presentation context on ordinary authenticated chat, without changing authority. Public tool lifecycle projects conservative outcomes and bounded operation names from trusted MCP wrappers; transport status is retained for older consumers.

Surface declarations live in `surfaces/`: the immutable registry binds only explicit product/client/modality combinations; `web.py` owns the Web schema guide and tool. The harness only consumes the selected binding, and the personal ingress recognizes registered client identifiers. Surface tools remain subject to the existing capability hub; no client marker grants permissions. New transport adapters must explicitly forward their supported markers.

### Google Workspace provider profiles
- [google_workspace_mcp.py](google_workspace_mcp.py): Dedicated service profiles and fixed Google OAuth endpoints, integrated with the existing managed connection lifecycle and namespace transport. Opt-in; live qualification pending.
