# Implementation and execution flows

Checkpoint and managed MCP simplification: owner-checked history, consented prior-conversation recall and interrupted recovery share one native checkpoint reader. Stable snapshots hydrate Deep Agents message/file channel schemas through LangGraph’s channel hydration primitive without a full agent graph or model. Live pending writes fall back to existing task-aware graph readback; committed recovery excludes pending writes. No raw tuple shortcut or custom reducer. The ledger and workflow projections share one subsequent owner-scoped database connection. Foreground acceptance criteria are reused only for an identical original objective; cycle detection hashes at most the nine relevant suffix calls and history compaction costs each candidate group once. Artifact delivery-state metadata is selected in one bounded grouping pass with the existing digest/ambiguity rules. Managed foreground search avoids discarded generic ranking, skips ranking when exact workspace routes fill the limit, and skips private inventory only for exclusively public setup. All authority and final checkpoint readback gates remain.

## Lean Computer startup and bounded native document dispatch

The shared [Computer contract](../../api/agent_platform/computer_contract.py) normalizes physical workspace paths and classifies authenticated runner receipts, separate from [run admission/dispatch](../../api/agent_platform/computer_run.py). Artifact, filesystem, media and recovery callers consume it directly. Compatibility imports remain in the run module; neither this contract nor its use widens scope, grants local access, or retries uncertain effects.

Explicit authenticated reduced foreground output obligations can expose `create_text_artifact`, `create_document_artifact`, or both according to requested formats. The existing bounded renderer supports PDF, DOCX, XLSX and PPTX and rechecks the owner before render and publication; readback and structural quality evidence remain authoritative. Computer stays lazy and available for real execution, unsupported formats/layouts and workspace changes. This is not a universal classifier or proof of production model choice.

Live startup uses the fixed core offline probe without scientific package imports. It retains runtime namespace identity, inherited socket policy in the real interpreters and shell descendant, cross-user and Chromium/localhost execution, descendant cleanup, snapshot handoff/rollback, personal disk and concurrent guest gates. Dedicated exact-image CI still runs full package smoke and also the core profile in a fresh container. Existing startup stage timing is unchanged in wire shape; profile is separately logged. No preemptive paid warm calls, extra services, resource limit or sleep policy changes. Production latency and cost comparison remain unverified.

## Low-cost text publication and voice admission

Ledger-backed authenticated reduced text chat may expose the existing `create_text_artifact` binding only for explicit UTF-8 output obligations. It rechecks browser authority and uses the existing artifact storage quota, immutable IDs and byte readback. It is publication, not Computer workspace mutation or execution. Explicit Computer requests and binary document work retain their existing execution paths. This removes the cold Computer dependency for applicable text/CSV/JSON/Markdown/HTML/source deliverables; no measured production model choice or latency is implied. The existing same-conversation 60-second warm allocation lease is unchanged; an always-on Railway host or extra replica would increase cost and is not introduced. Mandatory startup isolation and browser qualification remain intact.

Production voice daily session starts are uncapped by default. `DRAGONZPYDER_VOICE_OWNER_DAILY_SESSIONS` and `DRAGONZPYDER_VOICE_SERVICE_DAILY_SESSIONS` accept positive caps up to 10000 or zero for production uncapped. Staging retains 3 and 12 defaults, invalid overrides fail to prior conservative limits. Owner-scoped availability and locked session admission share the same policy. Existing active-session fences, session duration, per-session turns, provider authorization and usage accounting remain. Provider quotas and discussion/turn limits are not disabled. Local synthetic and real graph tests are not paid production voice verification.

## Operational telemetry and incident evidence

The existing seven-day service journal is still the canonical cross-service observation store. API, Web and worker export bounded epoch counters; Computer samples `/proc` and cgroup v2 locally every 30 seconds while its process runs. It logs numeric snapshots and attaches cached resource health to existing signed authenticated replies; no new polling or wake calls. A stale Computer snapshot means no recent authenticated exchange, not a diagnosis that it is down. Memory counters are cgroup/accounting observations, not per-user billing; summed process RSS may count shared pages repeatedly. Startup stages measure existing namespace qualification only, not Railway scheduling before process entry. External exporter counters are distinct from API journal counters.

Admin evidence exposes fresh/stale producer epochs, de-duplicated terminal operation aggregates, exact slow/error trace identifiers and candidate missing terminals after five minutes. Open or unsampled traces and dropped telemetry may look incomplete. Counter values are process-epoch scoped and not lifetime totals. An authorized admin query can use those observations for diagnosis; this is not an autonomous remediation loop or causal proof. Exact DAG trace lookup joins goal-associated durable node and attempt records with dependency sequences, execution intervals and opaque attempt references; overlapping intervals demonstrate concurrency and attempts distinguish retries. The query returns bounded evidence, not a proof of complete production coverage.

Fish realtime voice records speech start to ASR final, provider language metadata availability (not internal language compute), canonical inference, first audio, full synthesis/relay, socket send duration, and authenticated browser scheduling receipt. Client scheduling is not proof of audible playback. No transcript, audio, command, credentials or arbitrary process name is recorded by these new observations. Existing legacy voice routes and other clients without an acknowledgement have unknown client timing. PostgreSQL CI and real deployment traces are required to establish operational coverage; no production calls or configuration changes were made in this review branch.

## Foreground request lifecycle telemetry

The optional structured trace follows admitted foreground chat/stream from API ingress through parsing, authentication, preflight, ledger reservation, journal setup, execution, result persistence and response readiness; the existing browser delivery receipt adds first adapter event and result availability. Admin renders server attempt checkpoints and separately measured client timings. Unadmitted HTTP errors still use the existing error journal; no content capture, new permissions, or production activation. See [structured trace](../first-party-structured-trace.md).

## Production Personal voice synthesis

An authenticated voice session fetches a committed answer segment through the existing speech endpoint. The API fences the attempt in PostgreSQL before invoking the provider gateway. When `DRAGONZPYDER_OPENROUTER_FISH_TTS=1` in production, the gateway maps the validated speech request to `fish-audio/s3-pro` with the Fish provider pinned; it returns bounded MP3-signature audio as `audio/mpeg` after writing the usage record, including valid generic binary responses. A rejected media payload is recorded as a failed generation, not a successful playback. The existing OpenRouter key, Whisper transcription, canonical agent execution, and voice clients are reused. See the [voice rollout and verification steps](../voice-conversational-rollout.md).

## Reduced first-party text harness

`DRAGONZPYDER_FIRST_PARTY_COMPUTER_HARNESS=1` selects a single agent on the existing Personal text endpoint. Admission still checks the existing Computer flag, request ID, artifact readiness, authenticated owner, and live resource limits. The profile skips specialist model construction. It exposes the existing Computer filesystem, Python, shell and artifact-transfer primitives, one model-facing `mcp` primitive for reviewed MCP operations, and only `web_search` / `web_fetch` from the existing research adapter. The web tools follow `DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED=1` and `DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED=1` (fetch also requires search); they remain accessible without a healthy Computer. Each run retains the existing exact URL grants, bounded shared search/read quotas and owner-bound source persistence. No arbitrary URL fetch, research specialist or other research tools are enabled; the Computer stays offline. Plain text still works with no tools when no capability is admitted. The single `mcp(operation, arguments)` tool dispatches only already-bound broker operations and resolves a missing read schema digest without a separate model call. Connection, action, approval and exact effect reconciliation keep existing authorization; the unified result carries the operation as trusted message metadata. Greeting guidance requires no invocation when unnecessary. Neither MCP nor research requires a Computer.

The single `workflow(operation, kind, arguments)` tool is bound in the reduced Personal text profile only when trusted workflow admission permits it. Discover returns available operation schemas, reviewed deterministic capabilities and typed events; create/confirm/inspect/cancel/run dispatch only bound handlers. Finite proposals in the reduced profile use exact review rather than snapshotting the remote filesystem as virtual state. Cron can poll any *reviewed read/pure* capability, including owner-bound resource counts, selected scoped MCP reads and web search when its independent gate is enabled. A single deterministic phase may specify `tool_chain.monitor_condition` referencing a boolean step result: prior steps must be read/pure, false terminates the check without subsequent effects, and a non-match receipt is distinct from action acceptance. Native events and cron support exact reviewed grants with nullable count and expiry. No fixed expiry grants survive ordinary session expiration, but explicit revocation, account deactivation and parent cancellation fail closed; the claimed goal must match the grant. Finite-duration grants still require the original live session. Event delivery receipts deduplicate occurrences; causal lineage suppresses recursive trigger chains. Cron supports optional `monitor_key` to claim each stable observation identity once across its checks, including same-goal recovery. Discovery lazily binds reviewed provider schemas without exposing more model-facing tools. External webhook adapters remain pending. Registration lists paginate and active cron schedules can be run immediately with explicit review; the same admission and occurrence caps apply. Background agent phases have specialist/task delegation disabled while preserving authorized tool bindings. No live environment flags are changed by this source increment. Workflow discovery retains reviewed broker schemas internally and uses the same independently gated web bindings; the foreground graph exposes only one workflow and one MCP primitive alongside the scoped web and Computer tools.

The [Computer filesystem backend](../../api/agent_platform/computer_filesystem.py) maps `/workspace` to the root of the already-authorized Computer run. For example, `read_file("/workspace/result.csv")` reads the file that `computer_python` writes as `result.csv` in its default working directory. Import and publication keep their existing authorized artifact IDs and digest checks. Older checkpointed drafts remain historical data. The profile has no access to those drafts through file tools. Persisted recovery scope disambiguates old virtual writes from new Computer writes and keeps unknown operations fenced. The rollout flag defaults off so the new profile can be tested before a release switch.

## Exact-revision voice-branch CI remediation (2026-12-17)

Admin callback failure groups and group-to-request drill-down reuse the same capped receipt sample and allowlisted selectors. Request inspection now projects existing journal, boundary, inference and delivery evidence and copies deployment/trace identifiers and UTC windows for separate log investigation. It does not retrieve Railway logs or establish a complete causal timeline.

Admin operational evidence uses one bounded read-only module, with owner-correlated allocation queries and fixed operation/resource identifiers plus scoped-limit and invocation projections. Unknown phases keep the ordinary inference starting budget; explicitly smaller model request limits are preserved and verified tool-free short synthesis can use the cheaper phase. A filesystem result must have trusted error status before a JSON diagnostic code enters telemetry. The existing MCP read broker can pass complete, transport-bounded serialized bytes to an internal synchronous evidence verifier during qualification while the agent-facing display remains capped at 32,000 bytes. The Microsoft Learn canary checks the complete digest, provenance, content, credential isolation and the exact projection without changing grants or bypassing live checks. Consensus anonymous authentication returned HTTP 401; the provider is excluded from public admission and authenticated OAuth remains disabled until independently qualified. No production configuration is changed.

## Core harness qualification follow-up (2026-12-15, review branch)

Trusted upstream summarization metadata or the bound summarizer adapter determines compaction attribution. Ordinary input cannot opt into summary transformation by copying its prompt. Numeric input size counters distinguish instructions, user, assistant, tool result and schema bytes. The active checkpoint receipt reader uses injected ToolRuntime state and never searches unrelated threads or previous user turns. The existing bounded LangGraph parallel investigation accepts optional acyclic dependencies: it dispatches independent ready waves through Send, records bounded unverified reports, blocks dependent failures and supports restart of trusted read/virtual graph waves through the existing checkpointer. The paid internal runtime still enforces its existing staging and atomic parent budget gates; this is not a new public production scheduler or automatic external-mutation retry path. API CI includes real SDK mock-transport tests and PostgreSQL restart tests. Cross-objective ancestry, authenticated production fan-out and integrated authoring/MCP replay are still qualification gates.


## Core harness bounded inference (2026-12-15, review branch)

The existing metered agent route uses `gateway_client.py` and the canonical validator via `gateway_context.py` before SDK dispatch. Scoped and expanded request envelopes and configured token limits remain unchanged. Recognized tool-free upstream summary prompts are partitioned into bounded rolling requests; unrecognized oversized inputs fail locally rather than being silently truncated. Earlier Deep Agents summary middleware continues to use the existing backend and checkpointer. Successful oversized model-facing receipts can be projected while exact content stays in the graph-local bounded paging cache; failed and uncertain receipts are not replaced. Existing output repair carries an observed budget into one subsequent invocation, within the configured ceiling. Specialist handoffs emphasize independent dependencies, scoped evidence and existing authority; no new execution engine or guaranteed parallelism. Synthetic tests are authored; full CI, durable cross-run resume and authenticated multi-objective qualification remain pending.

The retired Consensus public preset is inert even with its former flag; the generic public manifest and direct bindings reject its provider ID/host. The reviewed OAuth registry omits Consensus until its user OAuth flow is independently qualified and explicitly enabled; only exact foreground search can then be admitted through existing authorization. Mandatory CI verifies denied admission and all other providers; an explicitly requested disposable-key live probe is independently mandatory when requested and does not qualify user OAuth. No deployment changes. CI separately provisions an immutable local embedding model snapshot and runs actual offline retrieval against labeled synthetic cases.

Personal optional adaptive model selection uses the existing foreground request boundary and independently reviewed model tier metrics. Narrow text task signals choose a matching fast, reasoning or authoring benchmark tier; ambiguity retains the configured default. It cannot alter tools, budgets, approval, recovery or provider authorization, and does not apply to attached or media inputs. The Web and Android selector is explicit per request. No live inference evaluation is implied by policy fixtures.

Android account project planning now uses the same authenticated project list, portfolio attention and plan read/write paths as Web. `ProjectPlanningContract` validates exact returned project identity, allowed values and revision; `DragonApi.saveProjectPlan` re-reads server state before UI success. Project planning never activates workflows or grants tool access. New folders are still created through Web. Native instrumentation and device acceptance pending.

### Personal project attention (review branch, 2026-12-15)

`project_planning.py` reads the canonical owner project graph and derives bounded priority/deadline/dependency recommendations. `first_party_chat.py` exposes an authenticated read-only portfolio endpoint and `user_context.py` exposes relevant foreground context. The Web project manager requests the same projection and refreshes after revision-checked save/readback. This is not a scheduler, notification service or objective completion receipt. Existing Hatchet activation and approval remain separate. UTC day is explicit; no local deadline inference.

## Universal adaptive computing environment — AUI00 reconciliation (2026-12-13)

Baseline: develop `a28350cf64bedcbe7bc52881d3a64c0a1bb76a50`, 825 tree entries, with 50 open PRs returned on the first review page. This is a targeted architectural audit of the modules below and branch/PR metadata, not an exhaustive line-by-line audit or production certification. The four user screenshots demonstrate native layout and sample dataset rendering, separate task-state controls, and real PR data represented as text; they do not prove persistence, reactive edits, authorization, accessibility, or durable execution.

### Reuse boundaries and dependency map

| Stage | Existing evidence at baseline | Gap / next acceptance |
| --- | --- | --- |
| AUI00 | `docs/codebase/IMPLEMENTATION.md`, `FILE_INDEX.md`, actual tree and PR inventory | Complete component-by-component audit and CI/live evidence matrix; reconcile overlapping branches before integration. |
| AUI01 | `api/agent_platform/capability_hub.py` binds run-scoped tools and durable providers; `surfaces/registry.py` binds exact product/client/modality; `surfaces/web.py` and `workspace-layout.js` declare presentation | Extend existing surface discovery with typed versioned component descriptors, then contract parity and explicit capability references; no second tool registry. |
| AUI02 | `product_appearance.py` owner-revision preferences; `AppearanceSettings.jsx`, `ui-preferences.js` | Add device-specific, task and accessibility preferences only after scope precedence and privacy decisions; test account isolation. |
| AUI03 | `GenerativeUI.jsx` bounded v7 application/layout, `WorkspaceDesk.jsx` exact response binding and preview | General component graph and app-first view; independent application lifecycle and semantic objects beyond scalar arrays. |
| AUI04 | `workspace-state.js` typed bounded datasets, revision-checked explicit saves and refresh; `first_party_chat.py` storage | Stable object identity independent of response position, transactions, undo/redo, multi-device/collaboration; live concurrency fixture execution. |
| AUI05 | `surfaces/web.py` schema examples and `product_appearance.py` guarded account updates | Natural-language changes to existing application composition, not only new proposals; validate/repair presentation before response finalization. |
| AUI06 | `WorkspaceDesk.jsx`, `workspace-layout.js` docking, resizing, tabs, keyboard alternatives | Less intrusive controls, local focus mode, drag dividers, accessible direct manipulation; preserve mounted state and saved layout. |
| AUI07 | `useWorkspaceDesk` fresh final response automatic preview with manual/saved precedence | Contextual switching and explicit restoration policies, active-edit guards and event-driven proposals. |
| AUI08 | Existing appearance font scale and density, `design-tokens.css` breakpoints and focus styles | WCAG 2.2 AA target, keyboard/screen-reader actual tests, RTL/localization, chart and scene alternatives, low bandwidth. |
| AUI09 | `first_party_voice.py`, `modular_voice.py`, browser voice clients and separate surface modality binding | Shared deterministic interaction action schema; touch/stylus/voice parity, camera permission and local gesture evaluation. |
| AUI10 | `computer.py`, `computer_capabilities.py`, `computer_run.py`, isolated runner; PR #393 extends CPU workloads | Qualify #393 and dynamic install/provisioning, signed allocations, cancellation, licensing and resource contracts; no duplicate computer infrastructure. |
| AUI11 | Artifact store, `NativeFileLibrary.jsx`, existing media preview | No general CAD/3D geometry or gesture engine established by audit. Start with one supported visualization format and source-preserving geometry path; separate mesh vs authoritative geometry. |
| AUI12 | `mcp_connection_http.py`, `McpAppHost.jsx`, `mcp_actions.py`, `workspace-layout.js` recorded scalar exchange | Structured provider object schemas, compatible live views, confirmed actions and host gating; no arbitrary provider UI claims. |
| AUI13 | `native_workflows.py`, `workflow_chains.py`, `workflow_providers.py`, `event_registry.py`, Hatchet cron and library events | Live authorize/execute/reconcile saved datasets; workspace switching events and active-edit policy; reuse existing event registry, not new scheduler. |
| AUI14 | Owner-scoped saved conversation/project layout in `first_party_chat.py` | Portable config without credentials/response-bound references; import validation/version migrations and sharing permission decisions. |
| AUI15 | Surface factory and capability hub extension points | Reviewed component SDK contract, package lifecycle and sandbox; no arbitrary JS execution. |
| AUI16 | Explicit account appearance and optional automatic task previews | User-controlled preference feedback, adaptation explanations and undo; avoid inferred demographic attributes. |
| AUI17 | Existing execution receipts, `run_telemetry.py`, browser and PostgreSQL suites | Full scenario E2E, accessibility/security/performance and recovery qualification; staging service inventory and rollout gates. |

Dependency order: AUI00 → AUI01 → (AUI02, AUI03, AUI04). AUI03+04 → AUI05/06/07; AUI02+03+06 → AUI08; AUI01+04+08 → AUI09; AUI01+existing runner qualification → AUI10; AUI03+04+09+10 → AUI11; AUI01+03+04+existing MCP → AUI12; AUI04+07+12+existing Hatchet → AUI13; AUI02+03+04 → AUI14; AUI01+12+14 → AUI15; AUI02+07+08+14 → AUI16. AUI17 runs throughout, and gates each release.

Overlap: #373 (layout registry; earlier stacked work), #374 (MCP resource boundary), #393 (CPU workstation, not qualified), #395 (Google stateless transport and diagnostics), #394 (cross-turn action resolution), #324/#320 (harness consolidation/root registry), #289 (signed external event ingress). Historical feat/adaptive-interface-foundation is 9 ahead / 1915 behind develop at audit; contains a separate AdaptiveInterface implementation. Do not merge or revive that implementation wholesale. Inspect its incremental ideas and port only missing validated behavior. No competing PR is modified here.

### Decisions to establish before consequential changes

- Scope precedence and synchronization: account, device, project, conversation, task; local presentation vs persisted state and shared/collaborative edits.
- Extension model: reviewed built-in manifests first; third-party executable packages need signing/review/isolation decisions before implementation.
- App-first persistent configuration: allow temporary focus without changing existing chat-required schema; decide permanent chat-optional layout migration and universal recovery affordance before persistence changes.
- State ownership: existing response-bound datasets remain compatible; design stable object IDs and schema/version migration before replacing keys. Provider state stays authoritative at the provider.
- Multimodal/spatial runtime: CPU default and opt-in camera; agree first supported CAD format and geometry kernel/provisioning acceptance. Do not install the entire candidate catalog.
- Automatic adaptation: no surprise switches during editing; establish explicit triggers and user override. No changes to authorization, permissions or production deployment policy.

First increment: extend existing surface discovery with descriptive component contracts and a local focus projection for registered panes. This does not introduce a new state manager or registry, make chat optional in saved schemas, authorize new tools, or implement the entire universal component SDK. Focus preserves layout/tab selection and mounted state and does not issue a model call. Native margin display uses at most two decimals. Pure and browser fixtures cover projection and restoration; API, browser and live qualification remain mandatory.

Representative acceptance: software-development workspace (repository + code/terminal once actual supported), financial/scientific analysis (edit → compute → chart → save/reload), education (editable simulation with meaningful local controls), CAD (source-preserving inspect/manipulate/export), accessibility-first (keyboard and assistive technology). Cross-cutting: real authorized MCP reads/actions, workflow updates while browser closed, conflict isolation, restoration, no false claims and performance measurement. Do not classify a mock screenshot as a live acceptance result.


## Standalone Node inference API retirement (2026-12-09, review branch)

The Python FastAPI entrypoint and authenticated compatibility aliases remain authoritative. The unused standalone Node API, its package manifest, test suite and CI job are removed; the former Operly JSON-completion success contract and stream rejection are exercised in the retained FastAPI gateway suite with a mocked provider and ledger. Existing web Node tooling, proxy compatibility, public routes, authorization and metering remain unchanged. Railway API and Web use Uvicorn; the agent worker uses the Python module entrypoint. No production cutover, paid provider calls or database changes; CI, downstream-client parity and rollback review remain required before merge.

## Standalone Personal Core retirement (2026-12-09, review branch)

Native first-party chat remains the canonical user-facing Personal runtime. The earlier disabled-by-default standalone Personal Core staging application is removed from this proposed source tree, along with its dedicated image, dependencies and obsolete standalone tests. The private `/internal/personal/v1/chat/completions` gateway, identity, usage accounting and persisted data are unchanged; its existing fail-closed regression is preserved in the main gateway suite. No service or database is removed. Railway inventory shows no standalone Personal Core service in the inspected DragonZpyder projects, but external consumers and deployment flags must be checked before merge. CI and production parity are pending.

GitHub App read pilot (2026-12-09): Existing Connected Apps routes and selected-account chat catalog use the optional pinned GitHub App registry entry; no separate harness or credential store. GitHub App tokens have no OAuth scopes; only reviewed reads are offered, and GitHub enforces repository access. Production activation requires dedicated credential DB migrations, verified egress and browser OAuth acceptance.


Conversation-bound MCP receipt increment (2026-12-05): The authenticated first-party chat binds newly prepared actions to its conversation in the encrypted approval payload. A selected interactive account/tool catalog exposes `get_mcp_action_status` to read only the exact original conversation's owner-scoped receipt state. This does not grant execution, expose remote payloads, or resume automatically; it supports a subsequent user turn. Existing unbound approvals remain in Connected Apps. The existing owner-checked history and workflow-results polling responses now also carry a separate minimal action status projection; the web transcript deduplicates by action ID and replaces status in the originating conversation. This delivers status without model inference or checkpoint mutation. Automatic agent resumption and workflow pause/resume remain pending; no additional database migration. CI pending.

Interactive MCP forms increment (2026-12-05): `mcp_interactive.py` implements manual modern SDK multi-round-trip tool calls through the existing exact user-approved action ledger. Independently reviewed `interactive_action_tools` must be a subset of `approval_tools`; the separate interactive feature gate and all original approval/OAuth/egress gates apply. Each round is claimed before dispatch. Supported input-required responses are a single bounded form request with opaque nonempty server state and enum-string, boolean or bounded-integer fields. Encrypt the original arguments, exact provider/account/schema/description, question and opaque state; rotate the approval digest atomically and retain the original expiry. Only the question is exposed to the user approval UI, never the state. Send exact user-entered selections via the underlying SDK session with same tool and original arguments. No automatic SDK retry, model-generated answers, or permission widening. Max three questions within 15 minutes. URL/free-text/credential forms, direct legacy callbacks, sampling/roots and task extensions are not supported. Cancellation is local and does not undo earlier remote effects. No additional DB migration beyond the existing approval ledger; production activation, real-provider acceptance, native Android and chat/workflow continuation remain pending.

Durable connector grants increment (2026-12-05): `mcp_durable_grants.py` adds explicit expiring, owner-bound access for unstarted finite native MCP workflows, with frozen plan digest and selected exact scheduled-read tool IDs. The user reviews the plan and account scopes in workflow details, then authorizes a 1–720 hour grant. Approval fences the existing executor, preventing a race with an already-started phase. Each wake checks the grant and live active identity instead of relying on an open browser session; current account, provider, OAuth scopes and scheduled tool policy are rechecked by the broker. Expiry, revocation or a disabled grant gate fail closed; revocation requests workflow cancellation. Ordinary workflows retain original session-based authority. No automatic renewal, recurring or event-parent grants, unattended writes, initial attachments/workspace or computer. Manual conversation-DB migration and production qualification remain required.

Exact MCP action approval increment (2026-12-05): `mcp_actions.py` and a dedicated manual migration store encrypted, exact action drafts with an owner-bound digest and one-shot execution fence. A reviewed modern provider may declare `approval_tools` as exact tool names mapped to required OAuth scopes; these must be disjoint from reviewed reads and scheduled tools. The interactive catalog only discovers, describes and prepares actions. The existing browser session/CSRF-checked Connected Apps panel displays exact arguments and separately approves or rejects. The service claims once, rechecks authorization, provider identity, schema and arguments, and invokes the same MCP broker. A completed receipt confirms provider response, not verified external effect. Uncertain executions are never blindly replayed. Feature gated and not live-qualified. No unattended grants, MRTR/elicitation continuation, Android UI, or automatic retention cleanup yet. See the change record and tests for details.


## Already-fired trigger dispatch (2026-12-05)

Cron and event handlers already claim a durable trigger, so the plan's default one-minute initial timer must not be applied a second time. Only those trusted callers pass the internal `trigger_fired=True` keyword to native scheduling. After the normal plan, identity, deduplication, queue and parent-budget checks, the engine atomically commits the active goal and its recovery due timestamp before submitting the existing Hatchet 1.x task through `aio_run_no_wait`. The trigger handler does not wait for phase completion. A lost acknowledgment reports uncertain dispatch without overwriting admitted active/inflight/completed state; stale active goals remain eligible for the existing maintenance lease after its 20-minute threshold. Existing per-goal advisory locks, phase claims and checkpoint recovery fence duplicate wakes. One-shot timed starts, explicit non-default relative starts, inter-phase waits, original session scope and all spending controls are unchanged. No new public plan field or database migration. CI and live cron/event latency validation pending.

## Gateway-compatible model-led tool discovery (2026-12-05)

The production three-second cron attempt hit the private inference gateway request-shape guard (`Invalid tool count`, HTTP 400). The gateway and first-party selector share `MAX_AGENT_TOOLS=40`; the selector measures core tools in the actual request, rejects over-cap selections atomically, supports exact-name replacement and resets to core discovery if later capacity shrinks. No arbitrary truncation or new grants. Gateway logs contain only count, limit, category and existing safe shape metadata. Typed request-shape rejection uses current-turn checkpoint evidence to distinguish pre-dispatch rejection from partial or uncertain effects; no automatic replay. Review-branch code, not production acceptance. Verify middleware order, full inventory, initial and later-call rejection, event confirmation parity and cron occurrences before rollout.

## Model-led workflow capability guide

**Status (2026-12-05):** model-selected capability exposure and lazy durable admission implemented on the review branch; CI and production qualification pending. Not a claim that all trigger classes exist. See [V4](../universal-harness-v4.md), [ownership](../platform-ownership.md), and [issue #276](https://github.com/AaryanK/DragonZpyder/issues/276).

### Concise model contract

DragonZpyder's native workflow engine persists authorized objectives across time and turns. Use immediate tools for work that can finish now; consider workflows for delayed starts, staged dependencies, waits, recurrence or work requiring durable recovery. Interpret intent semantically, not by keywords. Discover the actual capabilities and limits using `describe_workflow_engine`. Use only authorized, bound tools. Registration is not completion; never substitute immediate work for a delayed objective or silently narrow a recurrence.

The runtime summary and guide live in [harness.py](../../api/agent_platform/harness.py) (`WORKFLOW_ENGINE_SUMMARY`, `workflow_engine_guide`). Authenticated first-party text turns can request guide topics: overview, selection, finite, chains, recurrence, limits. The read-only tool reports candidate workflow bindings in this run; it does not promise their readiness, read private records, grant authority or dispatch work. `select_capabilities` exposes authorized optional families or individual tool schemas for the current run. Actual tool schemas and backend checks take precedence. Worker phases and delegated voice do not gain this tool from the first-party binding.

### Choose the execution method

| Objective | Select | Current scope |
| --- | --- | --- |
| Immediate question or direct read | Direct native/MCP tool or response | Bound tools only |
| Immediate complex research, analysis or document | Foreground agent plan, computer or artifact tools | Existing foreground harness; verify outputs |
| Later one-time reminder or task | schedule_workflow | Finite; relative or explicit-offset absolute start |
| Multistage task with waits | schedule_workflow with dependencies and receipt-relative waits | Up to six serial phases; no worker sleeping |
| Deterministic computation and conditional branching | discover_workflow_tools, then tool_chain within a phase | Reviewed tools, typed references, boolean predicates and assertions |
| Adaptive research or generation | Scoped agent phase | Fresh agent checkpoint; concrete acceptance evidence |
| Bounded recurrence | schedule_cron_workflow when bound | UTC cron pilot, explicit 1–10 occurrences and 1–30 days; gated |
| Indefinite recurrence, local-calendar/DST schedule | General renewable subscription | Not supported by current finite engine |
| Poll for change or external event | Conditional monitor / authenticated event subscription | Legacy monitor paths restricted; native reviewed bounded subscriptions available when ready; external subscriptions pending |
| Native parallel DAG or durable human approval | Dependency executor / approval wait | Not established in current native workflow path |
| View/cancel existing work | inspect_workflow, stop_workflow, owner-scoped workflow APIs | Never schedule a replacement to check status |
| Recover known failure | Receipt-driven recovery | No blind replay of uncertain external effects |

### Engine mechanics and examples

[Native workflows](../../api/agent_platform/native_workflows.py) own finite plans, admission, persisted receipts, cancellation and wake handling. [Workflow chains](../../api/agent_platform/workflow_chains.py) define reviewed tool contracts, argument bindings and output envelopes. [Hatchet cron](../../api/agent_platform/hatchet_cron.py) provides the bounded cron pilot. [Worker](../../api/agent_platform/worker.py) registers Hatchet tasks. [First-party chat](../../api/agent_platform/first_party_chat.py) binds capabilities using trusted request identity and grants. [Execution contract](../../api/agent_platform/execution_contract.py) currently includes conservative natural-language admission patterns.

- Example: "Send me DZ-READY two minutes from now" means one finite phase, relative delay 2, objective returning exactly DZ-READY, required_artifact_names=[], expected_answer="DZ-READY".
- Example: "Tomorrow at 8 AM Central Time, prepare an AI news report" means resolve an explicit-offset future start, declare a real published report filename as acceptance, and do research only at the scheduled phase. Ask only if date/timezone is genuinely ambiguous or passed.
- Example: "Compute 42, wait a minute after completion, double the stored value" means phase dependencies, wait_after_previous_minutes=1 on the later phase, and an actual typed output reference. Do not execute the final operation early or rely on a surviving VM.
- Example: "Every day until I cancel" means indefinite recurrence; propose a reviewed cron with null days and null max_runs rather than imposing an arbitrary limit.
- Example: "If a commit arrives, analyze the changes" means an event subscription, not a cron replacement unless the user accepts polling and the authorized monitor actually supports it.

For every finite phase, include both required_artifact_names and expected_answer, with meaningful acceptance evidence in at least one. Use exact expected answers only for genuinely known results; for open-ended objectives use a published artifact. Use required_workspace_paths and required_input_artifact_names for real inputs. Use start_after_minutes or start_at, not conflicting timing. start_at requires an explicit offset and is limited to 30 days. Later waits are up to seven days. Each deterministic chain has 1–12 reviewed steps and a result reference; discover exact schemas rather than guessing. A step result is an envelope: source=earlier step id, path=["result","value"] for workflow_value; path=["ok"] tests success. Guard skipped or failed steps. Do not bind data by code interpolation. No extra inference is needed for deterministic steps. Native phases execute in stored order, not in parallel.

Hatchet owns dispatch and wakes; LangGraph/Deep Agents owns scoped agent reasoning and checkpoints; PostgreSQL owns authoritative plan and receipt state; artifact storage owns durable files. A schedule can outlive a foreground chat but must not outlive its authority or budget. Inspect persisted goal/phase receipts and delivery before claiming completion. Cancellation fences future work; already dispatched effects may require reconciliation.

### Implemented review-branch flow: model decides, backend enforces

1. The authenticated first-party API constructs candidate workflow bindings using ledger identity, feature readiness and session scope, not a match of the user's wording. An unavailable scheduler does not reject ordinary automatic chat. Explicit legacy client flags retain readiness checks.
2. The root harness offers the compact catalog and `select_capabilities`. The model selects any combination of authorized optional families (workflows, computer, artifacts, media, external apps, memory, account) or exact candidate tool names. An empty selection inspects the catalog; replace=true replaces the current selection. The per-run LangChain model-call middleware intersects selected names with the current tool bindings; core foreground tools remain direct. Selection is reset for a new run and never grants access to a new connector, tenant, credential or unavailable capability. Existing tool-side permission, approval and failure guards remain authoritative. Worker phases, voice delegates and specialist agents do not receive this first-party selector.
3. Finite and ready bounded cron candidates are discoverable regardless of natural-language scheduling patterns. The existing explicit-intent checks remain only as compatibility direct-dispatch consent signals, not tool visibility gates. A model-selected finite or bounded cron plan without that signal produces an inert, validated proposal, not execution. A single workflow type is claimed per request. An explicit recurring request is not converted into a finite schedule. Unsupported trigger classes remain unavailable.
4. The proposal is stored in the existing completed owner-scoped request ledger with exact plan, digest, and 15-minute expiry. The server renders the plan, timing, phases, scope and exact confirmation command. Only a current authenticated user message consisting of `confirm workflow <request-id>` can enable the confirmation tool; the model cannot submit or edit a plan during confirmation. The backend rechecks owner, conversation, expiry, integrity, session authority and plan. Use the original request identity for idempotent registration. Relative delays start after confirmation. Drafts cannot snapshot a virtual workspace; selected attachment and MCP IDs remain scoped and are validated again by the execution path. Explicit future computer scope can be proposed only when the current trusted computer binding is available. No new broad authorization. Exact `cancel workflow <goal-id>` consent is required by the first-party cancellation tool.
5. No workflow parent budget is created at capability discovery or foreground inference. Finite registration creates its budget after plan validation and before Hatchet dispatch; a pre-dispatch budget denial records blocked state instead of uncertain scheduler effects. Cron occurrence budgets remain independently metered. Foreground inference remains subject to its ordinary metered limits. Existing idempotency, ownership, cancellation and uncertain-dispatch fences remain in place. Only readback of the selected persisted plan establishes registration; approval-required is not success.
6. Current limitations: this is model-led schema exposure, not an unrestricted capability registry or on-demand provisioning of arbitrary providers. Existing legacy direct-consent phrase checks are intentionally retained pending a broader structured consent interface. Indefinite recurrence, general event subscriptions, parallel phases and durable mid-run approvals are separate capabilities. Native event work in PR #282 is integrated in this candidate; exact event confirmation remains separate, shares the per-request workflow-type claim, and requires the existing readiness and live authority gates. CI and live event acceptance are pending. CI, authenticated end-to-end confirmation, actual elapsed-time workflow tests, provider budget behavior and mobile parity require verification.

The follow-up adds modern SDK exact, operator-reviewed resource URI and argument-free prompt grants via the same encrypted OAuth account manager. Interactive selected accounts may discover/read these with separate `discover_mcp_context` and `read_mcp_context` tools, using existing per-run quotas and live reauthorization; no wildcard URI, provider-directed network fetch, prompt execution, scheduled context access, or implicit tool authority. Only bounded text results are accepted and remote prompt roles discarded. Legacy/Operly tool paths unchanged. The synthetic SDK test now uses an explicit localhost Host allowlist with rebinding protection retained. CI/live qualification pending.

## Version-aware MCP host

A reviewed provider may choose `sdk_mode=legacy_adapter` (default) or `sdk_mode=sdk_auto`. The account manager continues to resolve live owner-bound credentials and reviewed read authority. The existing broker narrows exact tool identities, then selects the approved SDK backend. The modern path is gated by the environment, qualified egress enforcement, and installed MCP SDK 2.3.0; it negotiates supported protocol versions using the official SDK, applies bounded pagination, checks advertised capabilities without granting optional permissions, and rechecks the live tool input schema before calling. Tool output must be a completed text/structured result. Unsupported callbacks, tasks, unreviewed resources and prompts, binary/app rendering and mutations stay blocked or undisclosed rather than implicitly authorized. A CSRF-checked connection probe exposes only fixed negotiated feature metadata. Existing direct reads, credential encryption, scheduled read selection, receipt semantics and legacy provider behavior remain intact. Separate CI tests exercise the pinned modern SDK; production dependency and egress qualification remain mandatory. See `api/agent_platform/MCP_HOST_ARCHITECTURE.md` for integration milestones.

## Native appearance event (2026-12-05)

The common registry now includes `user.session.surface.ui.changed`, published from the existing account appearance mutation transaction after a real preference change. It emits only the new revision; per-owner subject and revision occurrence identities fence replay. The same event subscription, confirmation and Hatchet path handles this event; no UI values, device identifiers, credentials or arbitrary mutation permissions are passed. Scope is current account appearance, not a universal surface/device registry. No-op or stale writes emit nothing. No production qualification yet.

## Common Hatchet-native event foundation

The previous Library-PDF-only pilot is superseded before merge. A reviewed descriptor in `event_registry.py` describes one event type, source, payload types and safe filter fields. Eight actual publishers are registered: Library upload/generated/delete, memory create/delete, committed ordinary chat request, and workflow completion/failure (blocked or uncertain phase outcomes). Trusted services call `publish(db, owner=..., event_type=..., subject=..., data=...)` inside the authoritative mutation transaction; unique occurrence identities are supported for reusable subjects. No sensitive bodies, filenames or secrets leave the API. An active owner/type subscription is required before recording an outbox item. The existing typed Hatchet native-event task receives the opaque outbox ID through the same named-task dispatch path as native workflows (historical `on_events` registration remains for compatibility); the authenticated API wake reads the durable event, evaluates the typed filters and claims an eligible owner-specific subscription before calling the existing metered `native_workflows.schedule()`. Delivery retries reuse existing Hatchet maintenance; duplicate transport cannot claim twice. Claim/dispatch ambiguity remains uncertain and is not blindly replayed. Multiple events can arrive out of order; strict chronological first-match guarantees and retention housekeeping require follow-up.

Eligible first-party text turns can discover events and prepare inert drafts without the old per-source regex admission or frontend tool toggle. Activation requires an authenticated CSRF-checked confirmation endpoint or exact current user command `confirm event workflow <uuid>`, tied to an immutable owner-specific draft. The backend exposes persisted draft plan and confirmation status, not model assertions. Drafts expire in one hour. Active subscriptions default to one run and can explicitly authorize up to ten matching events; they expire at 30 days or original session expiry/revocation and are limited to five pending/active per owner. A unique event-delivery claim prevents duplication. Unknown delivery outcomes remain fenced. No arbitrary external mutations, unattended computer or private connector grant. For a confirmed Library upload/generated-file draft with `include_event_file=true`, the API reads back the actual same-owner file at trigger time, adds only its ID to the existing origin-artifact manifest path and requires first-phase inspection. No model-supplied file identity. Other events currently trigger fixed plans without automatic source-content access.

Enable `DRAGONZPYDER_NATIVE_EVENTS_ENABLED=1` on API and worker after CI and live qualification; prior pilot flag is accepted as alias. A new publisher requires a reviewed schema plus a trusted service hook, not a new listener or model tool. The current adapter intentionally uses a single native Hatchet event key and application-owned typed predicates rather than unverified version-specific dynamic filter APIs; migrate filtering to native Hatchet only after installed SDK/server qualification. No custom scheduler, broker or executor. The API's existing workflow/crons remain separately managed. Pending work: independent revocable automation grants, recurrence and general lifecycle unification, additional service publishers (identity has a separate authoritative database), web/market polling, MCP event adapters, and Operly's independent implementation of the shared contract.


## Unified Google account access (2026-12-04)

Web and native Android opt in on the existing Google complete/signup routes after disclosing account-creation intent. The API verifies the one-time bound challenge and Google ID token before exact-subject resolution. An eligible active account receives a session; a source-active pending Operly import receives a non-session migration-required result and goes to the separate verification page; an unknown identity must pass the existing transactional signup feature flag and provider/email uniqueness checks. Disabled/ineligible accounts and email collisions are not merged or activated. The separate migration proof and operator approval remain unchanged. Older clients without opt-in retain the previous strict endpoint behavior. CI and live rollout pending.

## Natural-language timed workflow admission

Time-first requests such as when it is 1:25 PM in Nepal, make a PDF, and action-first explicit delayed requests can enter the existing finite workflow path without a frontend flag. The model receives server UTC time and must resolve the requested timezone into an offset-bearing future start, or ask for clarification. Registration receipts report persisted wake time. Foreground delivery guards do not demand artifacts or research scheduled for a later phase. No grant for ambiguous events or quoted instructions. The cron worker registers under its own rollout flag while API readiness remains separately gated. Production test pending.

## Hatchet-native cron pilot (2026-12-05)

`hatchet_cron.py` calls Hatchet SDK 1.x `aio_create_cron` and `hatchet.cron.aio_delete`. Hatchet owns trigger timing; the registered worker forwards the cron ID and Hatchet run UUID to the authenticated API. The application atomically claims the occurrence, rechecks original session authority and submits a new bounded native workflow through existing metered admission. No independent scheduler or clock calculator. An unresolved previous occurrence prevents overlap. Unknown dispatch is not replayed. A lost provider registration may leave an orphan Hatchet trigger; local non-active state prevents work, operator reconciliation may be needed. Cancellation fences future occurrences but already admitted work may continue. Initial rollout requires `DRAGONZPYDER_NATIVE_CRON_ENABLED=1` in API and worker, all existing durable gates, successful schema creation and registered worker. UTC five-field numeric cron only; explicit 1–10 runs over 1–30 days, no computer, attachments or private connectors. Original session expiration ends the grant. The subsequent universal trigger increment adds reviewed null count/expiry, paginated UI management and explicit real run-now; canonical authority is still checked on every phase. No local-time DST conversion, external listener or parallel DAG change. Actual API/worker and elapsed-time tests required before production activation.

## Server-owned first-party capabilities (2026-12-05)

For ledger-backed first-party chat, capability resolution is server-owned even when `automatic_tools` is omitted. Older non-stream clients receive a server-generated request identity if the ledger is enabled; stable client-generated IDs remain recommended for retries. The original request fingerprint and delegated voice restrictions remain intact. Computer/media configuration and workflow authority, readiness and budgets are checked separately. Explicit recurring intent is recognized, but finite native workflows do not implement subscriptions. Live verification pending.


Outage recovery (2026-12-04): signed exact-ID provider absence readback supplements scoped destroy for stale ledger allocations; generic failures and unidentified absent inventory never release holds. Existing Hatchet maintenance leases overdue confirmed dispatches and stale in-flight workflows through the advisory-lock/checkpoint recovery path, not an independent queue. See change records and restart tests; live recovery is not yet verified.

## Native timed trigger increment

The native workflow plan accepts an optional explicit-offset `start_at` (within 30 days for new schedules), or the existing relative `start_after_minutes`. Later phases may declare `wait_after_previous_minutes` (0–10,080). The execution guard compares UTC against the absolute trigger or committed prior phase receipt plus delay, before any model or computer dispatch. Early wakes persist a timed wait in the existing due-lease mechanism; the existing Hatchet task schedules the next wake and periodic maintenance leases due waits for recovery. No worker sleeps across the wait. Existing immutable budgets, identity rechecks, cancellation and phase fences still apply. Receipt timestamps and the next timed phase are returned in workflow detail. This is bounded one-shot/staged timing, not recurring subscriptions or external events. Build, elapsed-time and production acceptance pending.



## Parallel anonymous search pilot (2026-12-03)

Set `DRAGONZPYDER_AGENT_SEARCH_PROVIDER=parallel` only for an authorized personal/test trial. The existing search tool uses a fixed anonymous Streamable HTTP endpoint, discovers and validates `web_search`, accepts JSON/SSE structured results, caps responses and duration, and retains direct source-grant reads. It sends only the search query, no authentication headers. No fallback on provider error, no paid API key. Roll back by restoring `ollama` (existing credentials required). No general MCP access is enabled. Live acceptance and suitability for commercial/multi-user traffic are not established.


## 2026-12-03 — Ollama search cutover

The canonical agent search entrypoints prefer Ollama when server credentials are configured. Fixed REST search, bounded response, candidate screening and existing source reads are separate stages. Secondary credentials are tried only on definitive HTTP 401; HTTP 429 and other errors stop that search without legacy fallback. No inference-model dependency. Old explicit staging monitor provider contracts remain callable until migration; live provider verification and worker credential wiring are separate from source CI.


Current investigation: [latest engineering findings (2026-12-03)](LATEST_FINDINGS.md). The dated report distinguishes observed live failures, source/CI evidence and unverified targets; it does not replace the V4 contract.

## 2026-11-29 — Acceptance lab V2

Historical acceptance lab V2 (before shadow retirement): 30 families × 200 = 6,000 cases. First batch defaults to one per category. Adds independent randomized text/CSV/PDF/DOCX/XLSX/ZIP uploads, exact secret readback with inspect_attachment, automatic Python and text artifact fixtures, native PDF/DOCX/PPTX and four-format artifact pack checks (authenticated download SHA-256 plus native structural receipts), reasoning/authoring route tier and actual gateway model receipts, and Jev shadow candidate plus metered decision receipt checks. The retired shadow benchmark is no longer offered; former routing fixtures verify the configured route and actual model receipts. No cross-document semantic or visual quality claim, or live qualification. Uploaded fixtures are retained and count against storage; use a dedicated account. Ledger recovery verifies completed responses without resubmission.


Operator production acceptance uses `scripts/production_acceptance_probe.ts` on the existing private Railway Function. An operator-only expiring principal is provisioned by `api/identity/schema_operator_test_manual.sql`; normal password login, session cookies, CSRF and the canonical chat/request ledger execute each test. Identity RLS expiry and protected provisioning fields keep these principals bounded. This path adds no public auth endpoint, provider bypass, workspace grant or alternate agent runtime. Live evidence is reported separately from CI.

Source baseline: [d38aa819af86](https://github.com/AaryanK/DragonZpyder/tree/d38aa819af869c3b4f5d979939441b711324d3e5). This describes inspected entrypoints and links to adjacent files; it does not supersede [AGENTS](../../AGENTS.md), [V4](../universal-harness-v4.md), or [ownership](../platform-ownership.md).

## 1. Process and trust boundaries

- [web/Dockerfile](../../web/Dockerfile) builds and tests React/Vite with Node 22, then serves it through Python FastAPI. [web/main.py](../../web/main.py) owns dispatch, security headers, native API forwarding, compatibility Operly forwarding and admin access. [web/frontend/src/main.jsx](../../web/frontend/src/main.jsx) hydrates or mounts the React app; [pages.jsx](../../web/frontend/src/pages.jsx) selects page and compatibility controllers. [workspace-controller.js](../../web/frontend/src/workspace-controller.js) owns transport orchestration, while React and the shared workspace store own presentation state.
- [api/Dockerfile](../../api/Dockerfile) starts the non-root Uvicorn service. [api/main.py](../../api/main.py) registers identity, first-party chat/history/voice, MCP and Operly bridge routers. Its lifespan owns service state, including gated runtime and MCP manager initialization. [provider_gateway.py](../../api/provider_gateway.py) handles provider transport; the gateway is not a client-side agent.
- [worker.py](../../api/agent_platform/worker.py) is a separate Hatchet process. It checks enablement and worker approval, registers ping and bounded job tasks, plus conditional monitor, native canary, native workflow and Operly dispatch tasks. Legacy Personal wake, execution graph and goal controller registrations are removed in this review branch. Registration does not create a user schedule.
- [src/dragonzpyder](../../src/dragonzpyder/) is a thin packaged CLI/client, not the FastAPI harness. The root pyproject registers its CLI. No Android source tree appears in this baseline; do not assume its implementation is here.

## 2. Personal chat, from request to result

```text
React page / workspace request service
  -> web/main.py native API proxy
  -> api/main.py registered first-party router
  -> first_party_chat.py: chat / chat_stream
  -> _owner + conversation checks + _chat_owned request ledger path
  -> _execute_chat: model_client, personal_thread, managed_catalog_tools (if selected)
  -> harness.build_frontier_agent + LangGraph checkpointer
  -> _invoke_cancellable / _stream_agent -> result / receipts
```

Start at [first_party_chat.py](../../api/agent_platform/first_party_chat.py): `ChatInput`, `_owner`, `_require_conversation`, `_fingerprint`, `_chat_owned`, `_execute_chat`, `_invoke_cancellable`, `_stream_agent`. Exposed route decorators cover status/session, goals, conversation messages, request status/cancel, chat and chat/stream. Ledger enablement and checkpoint availability are distinct gates. [request ledger migration](../../api/agent_platform/migrations/20261125_first_party_request_ledger.sql) and [ledger tests](../../api/tests/test_first_party_request_ledger.py) are the next stops. [personal_history_http.py](../../api/agent_platform/personal_history_http.py) is the separate history surface; inspect it for archived history changes. Do not route new Personal work through legacy Operly authentication merely because compatibility paths remain.

[foreground_request_contract.py](../../api/agent_platform/foreground_request_contract.py) is the shared server-owned request/checkpoint contract. It validates admitted objective lineage, derives exact turn IDs, projects committed receipt fields and reconciles quality evidence against already-verified bytes. Normal chat and the [foreground recovery worker](../../api/agent_platform/foreground_recovery.py) call the same functions; neither module delegates authorization or storage decisions to the contract.

The conversation messages route still obtains authenticated owner-scoped checkpoints, committed ledger receipts and ready-file metadata in first_party_chat.py. [chat_history_projection.py](../../api/agent_platform/chat_history_projection.py) is the read-only presentation boundary for exact answer restoration and bounded artifact, source and progress evidence. It does not query storage or admit execution; ambiguous matches retain the existing restrictions.

Before building the graph, chat skips empty artifact metadata reads for a new conversation, but preserves cipher validation, selected-file ownership and prior-conversation metadata reads. The foreground dispatcher reuses a live owner-authority check across native capability bindings and shares direct workflow argument assembly while retaining each trigger's own admission and consent conditions. It constructs common admitted harness parameters once, checks configured media readiness once during admission, projects native results from the first server receipt per capability using the direct renderer, and shares durable status lookup/error classification without merging trigger semantics. Read-only voice retains its separate capability-free binding. The definitive finite 404 differs from uncertain cron/event outcomes; owner, exact proposal, session, recovery-claim and provider authority checks remain independent. Required generated-file matching is computed once per settled metadata snapshot. Recovery/delegation polling still revalidates before execution, during wait and on completion; cancellation settles the task before returning.

The harness selects allowed tool profiles before constructing the Computer, publication, research and native-output schemas. Reduced and full profiles retain their existing tool schemas and order. Runtime avoids specialist model construction for profiles that never bind them. These remove setup work, not authorization, storage or tool execution boundaries. See the current [change records](CHANGES.md) for local measured setup cost and test limits.

Final foreground acceptance and interrupted-request recovery reuse the original objective contract's existing artifact criteria. The structure projection and revision selector share one same-file, digest-bound predicate, not a union of partial drafts. After graph settlement the synchronous research coverage, artifact/answer review and aggregate disposition checks use the same current claim index; no cross-turn or global caching. The account/shared-table binders similarly build only the authorized selected tool schemas. See the [change records](CHANGES.md) for controlled before/after processing benchmarks and limitations.

## Native renderer reliability

PDF embeds DejaVu where installed and explicitly rejects uncovered glyphs;
longer document blocks remain subject to the bounded specification limit.
XLSX accepts local arithmetic and SUM formulas, rejects dependency cycles and
unapproved expressions, and verifies stored formula text. It does not
recalculate formulas server-side or guarantee complete language/font coverage.

## Explicit artifact delivery evidence

First-party chat derives a limited contract from explicit named downloadable
output lists or direct format requests. Terminal readback authenticates matching
ready artifacts for the current request and records expected, verified and
missing requirements. Missing outputs prevent completed status. This is not
general intent recognition or semantic content verification. Callback telemetry
recognizes actual ToolMessage receipts in native LangGraph Command updates.

## Format-specific processing and scanned PDF pages

The shared harness loads reviewed format procedures for reading, transformation,
generation and verification. Source-bound VM imports are reused only after a
confirmed transfer and each parser rechecks the digest. Selected PDF pages can
be rasterized, optionally transcribed with local English Tesseract, and inspected
by the same-run metered vision tool. Visual observations and OCR are approximate,
not semantic correctness or proof of whole-document coverage. The coding template
must be rebuilt and live-tested; no unsupported format is claimed as complete.

## Unified file processing

Selected binary files remain in the existing authorized isolated computer.
A fixed processing registry selects bounded page, body block, sheet cell,
slide, image metadata, ZIP inventory or Parquet schema extraction. Results
include the exact source digest and location; text extraction is not visual
verification. Other formats receive explicit processing guidance and use
the same sandbox tools when supported. No automatic archive extraction,
macro execution, external link fetching or binary parsing in the API.
Current upload, compute and output bounds remain unchanged. Live provider
execution and broader format qualification are not yet established.

## P2 React V3 integration

Automatic ordinary tool selection is advertised by the first-party status API. The React workspace controller sends the request field only when supported, and the composer retains explicit scheduling consent. The retired imperative controller stays deleted; generated native artifacts retain immutable editor metadata as well as structural quality receipts. No Android build or live qualification is implied.

## P2 rendered-image review

The existing media gateway can review image bytes exported from the same
authorized isolated run without publishing previews. Visual observations
are not objective verification. Rendering coverage and automatic quality
repair need live validation.

## P2 artifact quality evidence

The native renderer inspects its own bytes for bounded structural metrics and
checks explicitly requested measurable quality requirements before publishing.
First-party responses expose structural evidence by artifact ID. It does not
claim visual appearance, factual accuracy or comprehensive semantic success.
A model profile with missing cost or latency is excluded, not ranked using
a selected subset of successful calls.

## P2 performance-informed selection (retired runtime routing)

Reviewed independent benchmark aggregates and validated profile-driven startup preflight are retained. The experimental keyword and benchmark-based runtime routing policy is removed; explicit configured supervisor and specialist overrides are the only model selection paths. Existing gateway recovery retries one transient model invocation on the same configured model. No model selection grants tools or widens budgets.

## P2 decision transport (retired)

The shadow classifier, separate metered decision transport and benchmark are retired in this review branch. The authenticated legacy endpoint rejects with HTTP 410; existing receipt field is null for client compatibility. Historical usage records are retained. Reviewed authoring procedures moved unchanged to file_skills.py. No provider call or authority change.

## P2 structured native authoring

PDF and DOCX share bounded section/table data, PowerPoint supports native
widescreen charts, and workbook format and expected-value specifications
are checked independently against the generated workbook. The numeric oracle
supports only the reviewed local arithmetic/SUM subset; it does not populate
Excel caches or establish semantic correctness of supplied targets. Actual
rendered-image review and general sandbox authoring remain distinct work.

## P2 autonomous capability and authoring foundation

A ledger-backed first-party automatic-tools request can bind available lazy
computer and media tools without composer checkboxes. Each action retains the
existing session, scope, budget and admission checks; durable scheduling and
voice retain distinct grants. Existing clients may still opt in explicitly.
Explicit approved builder specialist overrides remain available.
Reviewed skill instructions are read-only procedural knowledge, not authority.

## Live multi-artifact execution

A production authenticated acceptance on the merged recovery path generated
and hash-verified three of eight requested files, then stopped at the graph
recursion bound. Production graph overhead now permits the existing metered
model-call ceiling without changing the wall-clock or spend policy. Native
document repair is bounded per filename and numeric workbook readback allows
Excel decimal rounding. This is a repair hypothesis for workbook failures,
not a confirmed reconstruction of their original error arguments.

## Evidence and context projection

Explicit real execution-method requests require matching observed tools rather
than text or QuickJS substitution. Research counts actual snippet and direct
read evidence from root or callback observations without exporting source URLs;
it does not verify semantic claims. First-party explicit web retrieval without
source evidence remains incomplete. Identical large web tool responses can be
compacted in the inference-only view, retaining the first full copy and the
original persisted checkpoint. Native workflow provider failures retain the
uncertain phase fence and are not automatically replayed.

## Cross-capability recovery

Bounded inference recovery retries a transient model failure once on the same configured gateway model. A computer reservation
whose response is lost before remote dispatch can be released by owner and run;
uncertain dispatched allocations retain their hold. First-party usage evidence
reports the observed gateway subtotal and missing costs, not a settled total.

## Inference failure recovery

[harness_middleware.py](../../api/agent_platform/harness_middleware.py) owns the run-local middleware factories for discovery caching, context compaction, correlated tool dispatch, output sizing and bounded provider recovery. [harness.py](../../api/agent_platform/harness.py) retains graph construction, capability gates and exact middleware ordering. Existing import names are compatibility exports.

The supervisor middleware may retry a classified transient provider invocation
once under the same gateway identity and deadline, without replaying tools.
Exhausted first-party provider failures use exact-turn checkpoint recovery,
returning incomplete evidence when readback succeeds. Missing evidence stays
uncertain. The native artifact tools should publish independent deliverables
before unrelated computer work. QuickJS is not Python or artifact publication.
This slice does not establish universal objective verification or production readiness.

## 3. Shared intelligence and tools

[harness.py](../../api/agent_platform/harness.py) defines `specialist_specs` and `build_frontier_agent`, Deep Agents virtual filesystem tools, supervisor/specialist instructions and limits. [runtime.py](../../api/agent_platform/runtime.py) defines `model_client`, `build_agent`, `thread_key`, `AgentRuntime`, and result/termination summaries. Check actual caller and tool bindings: there is also a service-only experimental [router.py](../../api/agent_platform/router.py), not a public user endpoint. The virtual filesystem is not an executable computer or durable artifact service. [computer.py](../../api/agent_platform/computer.py) contains the signed runner transport, not a general agent tool. [local_tools.py](../../api/agent_platform/local_tools.py) observes limited worker resources, not a user's laptop.

Relevant cross-cutting implementation candidates: [progress_guard.py](../../api/agent_platform/progress_guard.py), [artifact_evidence.py](../../api/agent_platform/artifact_evidence.py), [scientific_oracles.py](../../api/agent_platform/scientific_oracles.py), [delegation_trace.py](../../api/agent_platform/delegation_trace.py), [orchestration.py](../../api/agent_platform/orchestration.py), [evaluation.py](../../api/agent_platform/evaluation.py). These links are navigation, not proof each is bound to every product route. Inspect [harness tests](../../api/tests/test_harness_product_surface.py) and [tool acceptance](../../api/tests/test_harness_tool_acceptance.py) before changing the interface.

## 4. MCP lifecycle and execution

```text
Authenticated browser/native connection UI
  -> mcp_connection_http.py -> mcp_connections.OAuthConnectionManager
  -> operator-reviewed provider metadata + encrypted credentials
  -> selected user connection / managed_catalog_tools
  -> mcp_broker: McpGrant / CatalogGrant / McpRunCatalog
  -> discover_granted_mcp_tools -> validate_arguments -> invoke_granted_mcp_tool
  -> ToolReceipt / ToolOutcome
```

[mcp_connection_http.py](../../api/agent_platform/mcp_connection_http.py) exposes providers, connection start, native start/complete, callback, connected/list and disconnect. [mcp_connections.py](../../api/agent_platform/mcp_connections.py) handles reviewed providers, OAuth metadata, credential encryption and connection lifecycle. [mcp_broker.py](../../api/agent_platform/mcp_broker.py) owns grant-scoped tool schemas and invocation, including `catalog_tools`. [capability_hub.py](../../api/agent_platform/capability_hub.py) holds per-run bindings; do not cache expiring authority across users. See [mcp_managed_catalog.py](../../api/agent_platform/mcp_managed_catalog.py), [mcp_adapter.py](../../api/agent_platform/mcp_adapter.py), [connection migration](../../api/agent_platform/migrations/20261122_mcp_connections.sql), [native OAuth migration](../../api/agent_platform/migrations/20261125_native_mcp_oauth.sql), [broker tests](../../api/tests/test_mcp_broker.py), [Postgres connection tests](../../api/tests/test_mcp_connections_postgres.py). Do not let models choose credentials or arbitrary endpoint URLs. Native OAuth, provider grants, tool authorization and user approval are distinct concerns.

## 5. Persistent objectives

The canonical worker registers native durable workflows, cron/event adapters, and retained operator tasks. Historical graph and Personal goal tools preserve owner-scoped status, receipt integrity and eligible cancellation, without creating schedules or executing legacy wakes. See [native workflows](../../api/agent_platform/native_workflows.py) and [historical PostgreSQL tests](../../api/tests/test_persistent_graph_postgres.py).

## 6. Identity and Operly separation

[api/identity/](../../api/identity/README.md) is the implementation area; [identity/contracts](../../identity/contracts/) is the contract area. [router.py](../../api/identity/router.py) supplies discovery/JWKS; [browser_authorize.py](../../api/identity/browser_authorize.py) supplies browser UI; [http_bridge.py](../../api/identity/http_bridge.py) owns authorize/token endpoints and DB access helpers; [grants.py](../../api/identity/grants.py) handles registered clients and code/PKCE redemption. [login_http.py](../../api/identity/login_http.py) provides password/profile/logout routes; [sessions.py](../../api/identity/sessions.py) creates, resolves and revokes opaque sessions. [mobile_provider.py](../../api/identity/mobile_provider.py) exposes provider start/callback/redeem and capabilities; [native_signup.py](../../api/identity/native_signup.py) handles explicit verified Google signup. Inspect [provider_http.py](../../api/identity/provider_http.py), recovery and import modules for their separate proof boundaries. Historic module docstrings can lag subsequent route integrations; use current router registration and implementation, not old statements about rollout.

[personal_bridge.py](../../api/agent_platform/personal_bridge.py) and [workspace_bridge.py](../../api/agent_platform/workspace_bridge.py) are private signed Operly bridges, not the first-party Personal login API. Their thread keys and delegated capability scopes are distinct. Personal identity does not grant workspace membership. Tests: [OAuth grants](../../api/tests/test_identity_oauth_grants.py), [native mobile](../../api/tests/test_identity_mobile_provider.py), [session](../../api/tests/test_identity_browser_sessions.py), [workspace bridge](../../api/tests/test_workspace_bridge.py).

## 7. Provider accounting, voice and rollout

Start model request changes at [api/main.py](../../api/main.py) and [provider_gateway.py](../../api/provider_gateway.py). Related paths include [usage_ledger.py](../../api/usage_ledger.py), [budget_reservations.py](../../api/agent_platform/budget_reservations.py), [gateway_parent_budget.py](../../api/agent_platform/gateway_parent_budget.py), [provider_pacing.py](../../api/agent_platform/provider_pacing.py), [model_capabilities.py](../../api/agent_platform/model_capabilities.py), [observability.py](../../api/observability.py). Inspect the specific enforcement path, not just a similarly named helper. Never interpret unknown charges as free or expose provider secrets.

[first_party_voice.py](../../api/agent_platform/first_party_voice.py) starts/ends opt-in audio-only WebRTC sessions, reserves starts and cleans expired sessions. It does not grant agent tools. Inspect [web/backend/voice.py](../../web/backend/voice.py), [VoiceOrb.jsx](../../web/frontend/src/VoiceOrb.jsx), [voice-canvas-renderer.js](../../web/frontend/src/voice-canvas-renderer.js) and [voice tests](../../api/tests/test_first_party_voice.py) for interface-specific changes. The target of voice sharing the same agent harness is not evidence it is already connected.

Deployment truth is independent: inspect [workflows](../../.github/workflows/), service Dockerfiles, Railway deployed commit and feature gates, then relevant acceptance evidence. Keep earlier Node implementations and staged paths distinct from current FastAPI/React entrypoints. Do not remove compatibility code just because a newer path exists.


## Additional reviewed modules and generated index

The file inventory now records source-inspected cross-cutting modules for artifact readback, budget reservations, provider pacing, MCP trust and authorization, memory, persistent monitoring, archive migration, and delegation. Read the named module and tests for the exact boundary; historical rollout wording in source docstrings may be stale.

The checkout-specific generated directory contains an index, a page for every tracked file, folder indexes, and a flat symbol map. Static references and related tests are candidates, not exhaustive dynamic dependencies. Use human-maintained change records and curated summaries to explain actual behavior.

## Frontend V2 foundation

`web/frontend/src/dz-mark.svg` is the local brand master. `web/frontend/scripts/prepare-desktop.mjs` produces web/installation rasters; `android/prepare-brand.sh` produces the native vector. The Personal React shell uses `UiIcon.jsx` and V2 semantic shell tokens in `web/ui-v1.css`. The existing workspace request adapter requests authenticated `/dz/identity/v1/me` for optional display name metadata and never uses it to grant authorization. Native chat capability remains backend-owned; unavailable chat retains drafts and disables send. No provider avatar claim, runtime flag changes or deployment implied.

## Integrated V4 candidate paths

Native chat uses the configured supervisor and the canonical Deep Agents graph. Selected MCP reads may be bound directly or through bounded QuickJS. Selected artifacts pass through owner-bound encrypted storage and the signed scoped VM runner. Reviewed media operations pass through the capped provider gateway. Native voice transcripts enter the chat ledger; spoken playback remains separate. Native durable objectives are finite dependent phases dispatched by Hatchet with checkpoint/receipt fencing, original authority and shared model budget. All rollout gates remain off unless separately authorized. Tests use scripted providers; production validation remains outstanding.

### Browser sign-in correction

Once `/dz/status` establishes routing, signed-out `/app` goes directly to `/login` for native identity or `/account` for explicitly legacy access. Failed probes show a retry dialog, not a second credential form. `web/account.js` retains verified provider, password, migration and recovery flows; the legacy sign-in link requires explicit routing eligibility. Voice and server authorization remain unchanged.

## Modular streaming voice

Historical modular LiveKit/Deepgram voice is retired. The unused browser adapter and its npm dependency have been removed. Existing provider-room teardown, expiry reconciliation, API dependency and historical migrations remain; no new modular admission or transcript dispatch. The browser uses the canonical session contract.

## OpenRouter-only voice (preferred gated transport)

The browser uses local AudioWorklet energy-based utterance detection, OpenRouter Whisper Large V3 Turbo STT, the canonical authenticated chat graph, and Kokoro 82M / af_alloy MP3 playback. No LiveKit service, Deepgram account, or extra paid subscription is required for this path. The same OpenRouter account can supply the existing DRAGONZPYDER_AGENT_MEDIA_OPENROUTER_API_KEY; the verified non-resetting cap (at most $0.50 for the initial rollout) and persistent usage ledger remain mandatory. Configure DRAGONZPYDER_OPENROUTER_VOICE_ENABLED only after applying the native voice, modular voice and OpenRouter voice SQL migrations, enabling the native chat request ledger, and verifying provider key and budget. Optional LiveKit and native realtime adapters remain separately gated. Speech is request-based per detected utterance and per committed answer segment, not continuous streaming STT or token-to-audio. Barge-in stops playback, but an accepted request is not automatically replayed or replaced. Voice sessions are limited to five minutes and twenty turns, four speech segments maximum per response. Long responses remain in chat. Native Android and measured live latency remain unqualified. No deployment, migration or paid calls performed.

## Transport-neutral voice session contract v1

All supported clients use the same backend: authenticated session creation at POST /v2/personal/voice/sessions; POST /v2/personal/voice/sessions/{session_id}/turn with event_id, base64 audio, format and explicit sample_rate/channels when using raw PCM; POST /v2/personal/voice/sessions/{session_id}/speech/{event_id}/{index} returns the committed answer segment as MP3; POST /v2/personal/voice/sessions/{session_id}/end revokes session authority. Existing provider-specific paths remain compatibility aliases. Browser and native Android/iOS clients use existing DragonZpyder session and CSRF authentication. An authenticated user may explicitly create a short-lived, session-only external bridge grant with source=discord, telephony or external and delegate=true. Return the grant once; pass it as Authorization: Bearer <grant> only to that session's endpoints. Store only a digest; validate original account/session authority on each call. No account mapping from untrusted channel IDs, no login cookie sharing, no arbitrary tool or model authority. The bridge integration must obtain user authorization and protect the token. The backend accepts canonical mono 16 kHz WAV, PCM signed little-endian 16-bit mono/stereo at 8/16/24/48 kHz, and mono G.711 mu-law/A-law at 8 kHz; converts to mono 16 kHz WAV before the same metered OpenRouter STT/harness/TTS path. Each utterance is 0.15–30 seconds. Opus/RTP/WebSocket packet framing, jitter buffering, per-speaker segmentation, consent and output re-encoding belong in transport adapters. These adapters are not implemented by this change. MP3 is the common egress; voice bridges decode/resample for their own transport. Session lifetime and quotas are unchanged. No deployment or paid testing performed.


### Production voice readiness (current policy)

Production reuses `OPENROUTER_API_KEY`; no new voice feature variable or dedicated credential is needed. The existing native chat, identity, agent and request-ledger prerequisites remain. The API lifespan probes the existing schema and DML permissions first; only missing voice/ledger schema triggers the four existing additive migrations in one bounded advisory-locked transaction using the configured agent database role. A complete schema is reused without DDL; failure leaves voice unavailable, not text chat. Voice is advertised only after schema readback and usage-ledger readiness. Each production STT/TTS request consumes an atomic shared hourly call allowance in PostgreSQL, in addition to existing duration/turn/session limits and accounting. This is a call-count budget, **not** a provider-enforced $0.50 dollar cap. The nonproduction opt-in path retains its capped test key and cap preflight. Existing explicit voice value `0` remains an emergency rollback, not a required activation setting. No role grants, identity changes, or paid test calls are included. CI and production verification pending.

### Voice failure handling

OpenRouter voice distinguishes unsubmitted transcription failure, unconfirmed canonical execution and committed answer with failed playback. The browser pauses utterance admission during agent execution/playback and after uncertain failure, preserves chat results and never automatically replays a paid turn. Speaker mute controls the Web Audio gain; original orb rendering remains unchanged. Automatic barge-in is temporarily disabled to avoid echo-triggered requests. Sanitized server phase/status logs support production diagnosis without logging audio, transcripts, credentials or provider response bodies.

## Native personal memory

The authenticated first-party memory API stores exact user-entered records in the existing agent PostgreSQL database. The web memory dialog separately asks whether a saved record may be recalled in future personal chats. Only consented records are searched by the supervisor's bounded, live-authorized read tool. No model tool can write or delete memory; no Mem0 extraction or additional inference provider is required. Removal affects the memory store, not historical chat content. Schema readiness fails closed independently of ordinary chat.

## Operator console

The existing web/main.py admin_route enforces identity allowlist before admin_operations; native session required for new panels. Fixed read-only provider adapters return bounded deployment, edge request aggregate, GitHub and Langfuse metadata. React admin.jsx loads a selected tab on demand. See OBSERVABILITY.md for credentials and limitations. No new user-data or mutation authority; live validation pending.

Admin product activity: Web native identity check → fixed /internal/admin/activity request using existing independent reporting bearer → bounded read-only native aggregate SELECTs plus configuration signals. No user payload, identity database access or mutation. Usage summary provides UTC daily latency and spend aggregates.

Resource metrics and historical HTTP traffic: admin Web adapters resolve project-scoped service names and request bounded Railway samples; React shows summary, time-series and status/latency tables. Provider retention/availability is explicit. No mutation or user payload.


### Admin account analytics

The native admin activity report reads aggregate account states, native signup counts and unexpired session counts using the existing restricted identity database role in a read-only transaction, excluding operator test identities. Distinct request owners are counted across the selected interval, not by summing daily counts. Sessions are not devices or online presence; device/country/referral data are not provided by these stores. No new grants or credentials. CI and live data verification pending.


### Recent client distribution

Recent traffic now projects Railway clientUa to coarse device, OS and browser/client counts for the bounded deployment request sample. Unknown or ambiguous UA is explicitly classified; no raw UA or IP is emitted or stored. Request counts are not device or user counts. No country lookup or acquisition tracking; Railway edge region is not visitor country. Source field documented at https://docs.railway.com/cli/logs; credential-backed provider verification pending.


### Runtime configuration control

Admin Configuration compares reviewed source gate names with API/Web process state and Railway desired-state projection for API/Web/Worker. Existing admin token authenticates API read; native allowlist and same-origin CSRF protect a narrow API-only Railway upsert of web search, fetch, and native chat memory recall. Default-on memory recall retains existing consent and saved-memory management; no permission or budget bypass, no secret or arbitrary variable editor. Railway accepts desired state, not proof of rollout; process SHA and flags refreshed separately. Audit records go to server logs, not an immutable audit ledger. Worker live state and exhaustive repo-wide capability inventory remain pending. Existing project tokens are required on Web; no token creation or live configuration change performed.


### Operations overview and inventory

Add a first-page coverage overview with independent provider checks, GitHub develop tracked-tree inventory with filtering and pagination, optional deployed commit metadata, runtime API literal gate references, bounded campaign tags and optional local MMDB country lookup. Countries are coarse estimates from Railway edge logs, no external IP lookup or raw IP response; requires separately provisioned licensed MMDB path. No data mutation or paid inference by overview. Provider metadata is best effort and not proof of health. Source inventory is not exhaustive behavioral proof. CI and live checks pending.


Expand historic and recent HTTP analytics to selected public services in both DragonZpyder and Operly; fixed project/service allowlist, no arbitrary provider targets. Overview checks history separately for each. Tests cover rejection of unknown project and private service selections. Production verification pending.

### Canonical browser identity entry

`/login` and `/account` use DragonZpyder's first-party identity API regardless of runtime cutover. `web/account.js` no longer invokes legacy Operly credential endpoints. Explicit migration verification and recovery remain separate, gated proof flows, not sign-in alternatives. Existing legacy active chat sessions and server-side compatibility routes remain until independently retired; business workspace links do not grant authorization. Signed-out chat always navigates to `/login`. Native Google signup remains the currently supported creation path. No new feature flag or identity authority changes.


## Web harness test surface

PersonalTemplate exposes a capability disclosure consumed by app.js using existing Personal status flags. Fixed presets fill a draft only; no automatic execution or permission grants. Explicit composer permissions, selected MCP connections, attachments and canonical chat remain authoritative. Request status/cancel use existing owner-scoped ledger routes. Advertised capabilities are not execution proof. Android, unimplemented browser/GUI tools, cross-device artifacts and production acceptance remain separate.


## Production agent admission

Authenticated internal agent protocol in Railway production no longer consumes or rejects on the hourly test call counter. Existing monetary reservations, provider limits, concurrency and authorization still apply. Staging and non-agent requests retain their existing quotas. This is not evidence of successful execution.


## Operator acceptance lab

`/tests` is a native-admin-only alias of the compiled admin page. The browser constructs a deterministic 2,400-case corpus, explicitly confirms paid dispatch, and calls existing authenticated Personal chat streams with independent request IDs and bounded concurrency. Results retain public events, responses/receipts and one ledger readback on uncertainty; JSONL exports current browser state. No raw private reasoning or provider credentials. Browser reload loses local results; in-flight accepted requests may continue. Full trace payload correlation, durable batch execution, attachment fixtures and workflow/MCP end-to-end tests remain separate. No live validation yet.


## Production admission cleanup

Production Personal chat no longer rejects on the daily request count; authenticated agent media and voice bypass hourly process counters and speech uses accounting readiness instead of an hourly count. Nonproduction quotas remain. Production harness has higher finite model/tool ceilings and default-on QuickJS with only reviewed bound MCP reads. Existing provider budgets, authority, deadlines, concurrency and sandbox limits remain. Media provider configuration and native MCP initialization are separate dependencies; this change does not assert their readiness. No live acceptance yet.


## Acceptance recovery

Production Personal runs have a 300-second graph deadline (360 with a scoped computer); the local provider pacer admits eight calls while retaining spacing and spend controls. The sandbox bootstrap remains fail closed; an authenticated signed destruction receipt can reconcile a failed allocation, never an ambiguous one. Receipt summaries include failed tool names without private reasoning or raw tool arguments. Media status lists configured operations, not a live provider test. The acceptance lab uses deterministic fixture assertions and downloads returned artifacts to verify SHA-256 and exact text bytes when specified. Spreadsheet/media semantic checks and live acceptance remain pending.


## Native execution admission and document acceptance

The Personal API reports bounded computer failure categories. Production admission allows at most four active allocations per owner and eight globally, subject to the existing atomic spend reservation. Known owner-scoped uncertain VMs older than 30 minutes can be reconciled only after a signed destruction response. Unknown IDs and cost holds remain fail-closed for operator reconciliation; no live cleanup is implied. Computer tool binding is withdrawn after a fatal run failure. The XLSX generator supports explicit local SUM ranges and checks readback, ordinary strings remain literal, generated Office/PDF file types are checked before storage, and the private acceptance lab independently verifies the exact workbook fixture. Production media can use the existing capped image credential and reviewed accounted audio provider; staging and dedicated keys still require the hard cap. Provider configuration and live acceptance are separate from code validation.


## Workflow acceptance lab

The private lab includes 14 round-robin families (2,800 generated cases). Immediate workflow fixtures assert tool receipts and artifact contents. Persistent workflow fixtures call the canonical Personal harness with explicit durable consent, resolve the goal by authenticated origin request ID, and wait for two persisted, ordered phase receipts with expected exact answers and authenticated dependency artifact readback. A serial scheduled lane stops dispatch on unknown status; browser polling is bounded and does not cancel active goals. The existing worker may execute multiple phases in one Hatchet invocation, so this fixture tests deferred execution and durable handoff, not independent delayed wakes for each phase or forced worker restart.


## Correlated inference telemetry

Reuse model_usage_events and the existing Langfuse OTLP exporter. Internal model clients propagate a server-derived owner-scoped origin key and reviewed role/phase labels; the authenticated gateway records actual requested/served models, provider metadata, token counts, reported cost, latency, status and trace IDs. Existing historical calls remain unlinked. Owner lookup checks request ownership and never returns the correlation key. Admin lookup uses the existing allowlist and service token. Missing billing remains null; bounded result sets are explicitly truncated. Media admission rejection records are not proof of provider execution. Callback aggregate observations are not billing records. Langfuse delivery is asynchronous and not guaranteed; raw prompts, private reasoning, tool arguments, credentials and encrypted payloads are excluded from telemetry views.


## Execution reliability P0/P1

The trusted offline helper uses system Python without site startup, retains non-root UID/GID and inherited seccomp restrictions, and tests both application Python and shell. Signed bootstrap failures can preserve known VM IDs for destruction reconciliation. Existing unknown-ID or unverified monetary holds remain fail-closed. Admin activity distinguishes held reservation exposure from actual billing. Workflow preflight rejects invalid plans with fixed codes and permits one correction before dispatch; uncertain dispatch is not retried. Structured XLSX has a typed native tool; benchmark verifies numeric cells and formula. Media retains per-run bound and uses separate per-modality daily bounds; no change to provider hard-key caps. Known admission denials do not cause costly model escalation. Live native computer, media and durable workflow completion still require verification.

### V3 work output foundation

Conversation history filters intermediate AI tool-call messages and reads ready generated output metadata from committed owner-scoped request ledger rows; no download path is inferred from model text. Existing chat cancellation is exposed as a request, not a confirmed stop. Connection and Google rejection handling retain authentication and approval boundaries. No new flags.

Native workflows are listed from the existing owner-scoped durable workflow table through GET `/v2/personal/workflows`; `NativeGoals.jsx` reads this and the existing detail/cancel routes, retaining legacy goal management separately. Exact future wake timestamps remain unavailable. No second scheduler introduced.

The native Library uses GET `/v2/personal/files` with the existing authenticated download path. It does not expose inline active content or create another storage system. Settings use a separate signed-in layout width.

Android V3 consumes the same owner-scoped workflow list/detail/cancel and file metadata as web. The native Compose inventory uses persisted states and phase counts rather than inferred wakes; the Java host still mediates authenticated API calls and platform file saving. No voice transport or orb changes.


## Launch readiness P0/P1 follow-up

Production storage permits 1000 files within a 1 GiB per-owner byte budget and 10 MiB per-file limit. Set the server-only `DRAGONZPYDER_ARTIFACT_ADMIN_OWNER_ID` API environment variable to the exact authenticated administrator subject to grant that owner a 10 GiB byte budget; an unset or unmatched value leaves the ordinary 1 GiB quota. This setting grants storage capacity only, not administrative privileges. Tests expose owner storage usage and explicit selected generated-file deletion; no automatic user file deletion. Media preflight is advisory; final publication still reserves quota atomically and provider return is reported separately from file delivery. Schedule calls require explicit output and exact-answer fields; final first-party acknowledgments use persisted workflow state, and unsuccessful publication/scheduling cannot be reported as completed by model prose. Authenticated runner inventory lookup matches exact existing scope, never treats missing inventory as proof of destruction or actual billing. Old unknown reservations and current-day monetary holds still require authoritative provider reconciliation or separately approved budget adjustment. Image admission distinguishes rejected keys, provider errors and caps, with one transient read-only retry; admin can inspect actual budget metadata without paid inference or exposing credentials. No budget bypass or credential rotation. Reduced supervisor prompt length; actual token and benchmark effect pending live testing.

Production image generation shares OPENROUTER_API_KEY and verifies the existing $3 approved non-resetting production key ceiling. Staging retains its dedicated key and $0.50 limit. Production sandbox daily ceiling floors can be configured independently of the existing per-session hold; effective limits are the greater of existing and explicit launch floors. All historical reservations remain counted under the same exposure rules; neither destruction nor a missing inventory match establishes billing. Foreground and workflow compute use identical admission policy. Live acceptance remains required.


Native sandbox Python uses `/usr/bin/python3 -I -B -S` with the matching protected `/opt/operly-py/lib/pythonX.Y/site-packages` directory explicitly appended after seccomp. This avoids automatic venv startup and .pth/sitecustomize execution. Native Python tool supports installed packages, but arbitrary shell-launched system Python and child interpreters do not automatically inherit that package path. CI exercises the same launcher, unprivileged identity, package list and actual tool commands on Ubuntu; Railway guest parity remains a live acceptance requirement. Network isolation is not weakened. The original copied venv interpreter failure is not yet independently explained.


Production sandbox admission uses outstanding exposure: reserved, active and uncertain VM estimates count against owner/global ceilings and concurrency; confirmed destroyed VMs release capacity immediately. Historical estimates remain stored and are not actual Railway costs. Nonproduction continues to count the UTC-day estimates. Existing *_DAILY_USD and *_DAILY_FLOOR_USD environment names remain compatible; in production they now mean outstanding exposure ceilings. This removes routine manual billing reconciliation and requires no database migration. Actual cumulative spend may exceed these outstanding ceilings; monitor Railway billing separately. Reconciliation preserves unknown holds and is bounded to 3s. Media production daily count limit 60 per modality retains four calls/run and existing provider USD cap. Version-2 workflow prompts demand exact final answers after required work; independent evidence remains mandatory.

### P0 sandbox capacity backpressure

Before provider allocation, `ComputerRun` retries only definitive atomic admission rejections for concurrency or outstanding-only exposure, with jittered backoff for at most 30 seconds and within the original deadline. Rechecks trusted authorization and attempts existing stale reconciliation once. It never retries ambiguous provider operations or raises spend or VM limits. This is bounded in-request waiting, not durable Hatchet dispatch; process loss still interrupts waiters. Distributed runner nonce/session fencing and global orphan reconciliation remain separate work. Keep one runner replica until that work is qualified. Offline regression coverage added; CI and live stress verification pending.

### Stale sandbox allocation recovery

Global admission pressure can now trigger one atomic stale-known-VM cleanup claim through `ComputerAdmission`; owner pressure can also resolve a lost ID from exact scoped inventory. PostgreSQL claims use SKIP LOCKED, preserve uncertain exposure, and fence cleanup receipt updates by the claim timestamp. Active/reserved rows must be older than 30 minutes with no recent update; uncertain rows must be created at least 30 minutes earlier and not updated for two minutes. Every destroy reconstructs the original owner/session scope, never takes a model-supplied ID, and must return a signed confirmed receipt. Unknown global IDs, missing provider receipts, process-local runner replay/session locks, and periodic durable cleanup remain unresolved. Integration test added; no production acceptance.

### V3 native React ownership

Both legacy `web/app.js` and `web/account.js` entrypoints have been deleted. Account, native transcript, composer, consent, navigation, approvals, profile, runtime notices and file presentation use React state. The lifecycle-owned workspace controller retains existing transport, recovery, cancellation and voice/Mesh bridges. The independent voice/Media SDK and legacy direct-model adapters require separate qualification; no runtime authority change is implied.

### Shared runner coordination candidate

When `DRAGONZPYDER_RUNNER_COORDINATION_DSN` points to a dedicated least-privilege coordination database, the runner atomically consumes nonce hashes, persists one-shot creation claims per exact scope, claims mutating VM operations by ID and original scope hash, and fences completion by claim token. Unknown tool outcomes cannot be replayed; verified scoped destruction can cancel uncertain or sufficiently stale operations and persist a receipt. A configured database outage fails closed. No DSN means existing single-process mode. Keep exactly one replica until a coordinated rollout, provider destruction and multi-replica acceptance are verified. The database retains creation and destruction tombstones; retention, provider fencing under partitions, periodic orphan recovery and durable dispatch remain separate work.

### Periodic sandbox maintenance and configurable capacity

Existing Hatchet worker registers a two-minute maintenance task with concurrency one and no automatic retries when native durable workflows are enabled. It uses the existing dedicated worker authorization to call the API, which performs at most four ledger-scoped known-VM cleanup claims within 90 seconds. No arbitrary target or user authorization is accepted; unconfirmed and unknown allocations retain their holds. Configurable global/owner active ceilings remain under the specified provider VM limit minus reserved headroom if configured. Defaults are unchanged. Not a durable allocation waiting queue or measured adaptive capacity; live cron registration and cleanup receipt verification pending.

### Durable agent phase composition and admission

The existing Hatchet task dispatches opaque goal IDs to the authenticated API. Each planned phase uses a fresh instance of the canonical Deep Agents graph with a stable phase-specific run ID and PostgreSQL checkpoint; dependency receipts and owner-scoped artifact/workspace handoffs supply inputs. The origin agent composes self-contained task instructions and required outputs; phases execute in stored order, not a parallel DAG, and cannot recursively schedule. Fixed private budget rejection codes distinguish provider cap, allowance and atomic gateway failures before model execution. No arbitrary provider details are exposed. The approved provider and objective ceilings remain unchanged. Live admission repair still requires an approved nonresetting provider key cap and enough remaining allowance.

### Durable scheduling admission and execution pressure

The owner transaction lock enforces up to 100 pending workflow records (preparing, active, inflight); uncertain records are retained and fenced from execution but do not consume the pending quota. Hatchet still limits concurrent execution, with existing sandbox and gateway accounting independently enforced. Definitive pre-dispatch queue and request-identity failures are explicitly distinguished from unknown dispatch outcomes.

### Typed deterministic native workflow phases

The same native Hatchet state machine accepts an optional bounded `tool_chain` instead of invoking an agent. Discovery reports reviewed bound tool schemas, output descriptions and effect policies. Actual prior results flow through typed JSON references; conditions and known read/pure failures permit explicit fallback. No runtime-generated code interpolation or unreviewed capability dispatch; uncertain effects stop. Each chain uses one authorized phase workspace and source grant context, persists the selected output and retains existing acceptance checks. Agent phases remain available for judgment. No in-chain durable wait, general loop, arbitrary MCP dispatch or parallel phase graph is provided yet. Production parent admission checks the existing finite provider allowance and retains atomic per-objective spending limits; staging remains capped.

### Durable computer capacity waiting

For explicit durable workflows, an authorized computer phase atomically reserves a slot and claims the in-flight phase under the same PostgreSQL transaction before inference. Definitive capacity/exposure pressure records active waiting without model calls. Existing Hatchet maintenance leases up to eight due goal IDs and schedules the existing workflow task; a lost schedule response is retried after the lease. Each wake rechecks original authority; a 30-minute continuous wait stops explicitly. Interactive chat retains bounded backpressure and is not silently converted into a durable objective. A dispatch marker is committed before the provider call; periodic maintenance can release old explicitly never-dispatched reservations but not legacy NULL or uncertain operations. Additive schema preparation is bounded and does not alter existing allocation states. Integration and live waiting/restart qualification pending.


## Voice streaming feature branch (unverified)

The shared agent accepts a voice presentation modality. The private gateway assembles upstream SSE and forwards provisional public text through SDK and graph streams; complete tool selection and final usage remain validated at the existing gateway. Modular LiveKit transport publishes partial transcripts, queue/progress events and provisional answer deltas. A narrow direct-social fast path buffers phrases for interruptible preview; tool-bearing and other requests wait for the committed canonical response. Native Android uses the existing authenticated WebRTC agent mode and shares canonical conversation receipts, not the modular LiveKit transport. The OpenRouter fallback uses the owner-scoped receipt endpoint to reconcile accepted turns without replay. Older completed history is compacted only in the model view. Existing session admission and authority boundaries remain. Deployment and measured latency/Android qualification are pending.

## Computer capability presentation experiment — 2026-12-03

The existing `computer_run.py` tools use the richer descriptions from `computer_capabilities.py`, and `harness.py` injects its compact declared-template manifest only for an authorized computer run. Set `DRAGONZPYDER_COMPUTER_CAPABILITY_CONTEXT_ENABLED=0` to restore the original descriptions and omit the manifest; default is enabled. Names, JSON argument schemas, authorization, admission, deadlines, execution and publication remain unchanged. This describes the template, not verified installed versions. Regression tests in `api/tests/test_native_harness_extensions.py` exercise binding and template parity. CI and live paired model benchmark are pending; no new dependencies, services or production acceptance run.

## Warm computer lease pilot — 2026-12-03

Off by default. Trusted first-party browser text chat can retain a healthy VM after completed execution for the same authenticated owner, browser session hash and conversation. No attachment/account selections, memory tool, durable authority or voice reuse. Ordinary chat never allocates a VM. The next actual computer call atomically claims an idle row and reauthorizes. Original signed scope, hard expiry and admission hold remain. Lease eligibility is 60 seconds and checkout requires at least 90 seconds of remaining lifetime. The existing maintenance worker reclaims expired leases on its normal cadence; capacity pressure can evict idle leases earlier. Cleanup is not instantaneous; unknown destruction retains the hold. Published artifacts remain independent. Retained/reused receipts are not destruction receipts. Activation requires schema, maintenance, cost and live isolation acceptance.


## 2026-12-04 — Railway-native Computer service (qualification pending)

The dedicated Railway Computer service uses Bubblewrap and Linux namespaces, not a host Docker socket, nested Docker daemon or per-task Railway Sandbox VM. The image build recipe is packaging only. It uses a single live session per service, an unprivileged PID-1 supervisor, private bounded tmpfs workspace, sanitized environment, read-only curated image paths, inherited offline syscall filter and independent watchdog/parent-death handling. Only bounded workspace snapshots cross the process boundary; no guest content is extracted on the controller filesystem. Railway's service CPU and memory limits bound aggregate resources; per-task cgroup delegation was not available in the live probe, so do not claim per-task cgroups or VM-equivalent isolation.

The provider-scoped admission ledger preserves legacy VM holds and routes their cleanup to the original provider. Namespace reservations have an independent service-capacity budget bucket; they do not release or overwrite the legacy financial records. Logical session and operation states are fenced in PostgreSQL; a lost in-flight invocation is not automatically replayed or declared destroyed. Idle records can be retired atomically; an uncertain running record requires positive termination evidence. One replica, no overlap/draining and no public endpoint are rollout constraints.

Production API computer gates remain OFF until the replacement is independently qualified and the API/service transport is deployed. The legacy runner is cleanup-only; actual old VM destruction remains unconfirmed. The basic Railway namespace test passed; full synthetic qualification did not yet pass. The new service is qualification-only, with no user credentials or traffic. Source and mock CI are not proof of production isolation.

## V4 appearance flow (candidate)
Account editor -> same-origin `/dz/v2/personal/appearance` -> existing first-party session/CSRF -> `product_appearance.update_appearance` -> agent PostgreSQL owner/revision. The interactive Personal harness uses the identical service via `appearance_get` and `appearance_update`, with live authority rechecked. Visible React clients poll and apply validated snapshots, not model HTML/CSS; no durable events or native APK support yet.

## Unified Personal context (candidate)
Interactive first-party chat binds UserContext to the authenticated owner, current run and already selected connection aliases. The facade rechecks the existing live session before each read and accesses identity, agent DB and MCP manager only on demand. Model tools receive a section-specific projection, not the facade or credentials. Native title search uses an owner-filtered bounded query; archived records and message content are not searched in this increment. No geolocation or inferred profiling is added. No extra inference is needed for the facade itself.


## V4 shell presentation boundary (2026-12-05)
PersonalTemplate passes the active surface, navigation callback, approval count and search callback into LuminousShell. The normal anonymous prerender and first React render now use the identical V4 presentation; only the explicit `?ui=v3` rollback changes that choice behind the first-paint scaffold. `app.html` shows a content-free responsive status while the native routing/session, initial authorized conversation selection and owner appearance settle; the React layout commit releases the scaffold. A slow boot offers reload, Settings and an explicit available-workspace fallback; no-JS keeps the prerender and ordinary links visible. Only a bounded tab-local paint-mode hint is retained, never an authoritative account snapshot. Native surface navigation records an allowlisted `panel` locator in the current URL without persisting user data or changing grant state. A native session must be confirmed before restoring a panel; conversation locators retain their existing authorization checks. The stable app-shell host contains the existing chat and secondary surfaces. LuminousWelcome routes quick actions into the same chat prompt callback and receives the existing unavailable/busy guard. No additional API, permission or execution path, nor a production deployment claim.

### Legacy presentation retirement boundaries
V3 sidebar/welcome markup is now instantiated only for an explicit rollback. Further removal requires parity, not just hiding CSS: `WorkspaceHub` owns installation and the `workspace-open` command event; `WorkspaceCenter` receives `center-open` from legacy command/attachment actions and supports non-native runtime fallback as well as NativeMcpCenter; both remain needed until all callers intentionally route to the canonical V4 destination. The compatibility Mesh, screen/file inputs, dictation and companion modules bind shared controller IDs and gate direct/voice actions. Preserve those DOM IDs, capability/auth checks, and explicit consent until equivalent native entrypoints and regression coverage exist. `app.css`, `workspace.css`, `ui-v1.css`, `mesh.css`, `design-tokens.css` and `workspace-center.css` contain shared forms, layouts, responsive/contrast styles and V4 overrides; deleting a file by version name alone would break live screens. Inventory selectors and caller events per surface, consolidate them into one canonical token/component layer, then gate/delete dead branches in small independent PRs after V3 rollback/legacy session and native flows are no longer needed or are safely covered.

## V4 output and task presentation (2026-12-05)
NativeTranscript projects validated explicit row artifacts into response-level cards in V4, deduplicating by artifact ID against the conversation file list; rows with progress already have their own execution display. Existing same-origin preview/download and Markdown link resolution remain authoritative. NativeGoals and NativeWorkflowActivity render actual goal/workflow records and phase receipts into the prototype card/timeline layout. NativeMcpCenter supplies the existing return-to-chat handler for New task; no client scheduler or direct execution path is introduced. CI and visual acceptance pending.

Owner-scoped workflow run detail now passes the existing response through a layered dependency inspector. Only a recorded `execution_mode=dag_v1` and its explicit `node_states` establish per-node execution states; the view shows settled count (not claimed successful work), timestamps, attempts, diagnostics, plan and receipt outputs. Legacy serial phases use cursor/receipt labels without inferred concurrency. The visible selected run polls every five seconds, preserves selected detail, and aborts mismatched or obsolete responses. A true `durable_dag_preview_enabled` list response permits an optional finite, pure deterministic revision draft; edits are sent only as a new composer proposal and retain server approval/validation. Browser route fixtures cannot establish scheduler readiness or real overlap.

## V4 secondary workspace presentation (2026-12-05)
NativeFileLibrary renders its authenticated inventory in grid or list form and derives categories from filename extensions, without changing server pagination, file authorization, binary/source previews or revision verification. CSV grid, top-level JSON value editing and inert Markdown live preview use the same bounded text-revision draft; untouched JSON source is not reserialized and pending field edits block save. NativeMcpCenter renders actual reviewed providers and active account records; searching does not change the selected account set. PersonalMemoryPanel filters existing saved records locally and retains explicit recall consent. ApprovalDrawer expands exact action details before exposing existing decision controls in the embedded view; provider-specific authority remains unchanged. No new backend capabilities or demo data.

## V4 Computer allocation status (2026-12-05)
The authenticated Personal GET endpoint aggregates outstanding rows from the existing allocation ledger for the resolved owner, with bounded query timeout. Retained is a subset of active records with unexpired recorded lease and hard expiry. The workspace refreshes this aggregate while visible; it does not query runner health, expose sandbox identifiers, mutate allocations or grant execution. The existing chat harness retains authority for actual isolated execution. No schema migration is introduced; missing ledger/schema is unavailable, not a zero count. Live runtime/terminal, resource telemetry and direct session control remain separate unimplemented work.

## V4 declarative response presentation (2026-12-05)
The native text harness can emit an optional complete top-level dz-ui fenced JSON block. GenerativeUI.jsx validates v1 exact keys, bounded values and item counts, limits output to three blocks, and mounts trusted React metrics, bars or local checklist components only in completed V4 assistant Markdown. Original response remains canonical for history/copy and malformed input stays visible as code. No raw model HTML, executable code, network requests, tool invocation, persistent widget state or authority mutation. V3, streaming, user and error text remain ordinary rendering. Widget position is after the prose in this increment. Android rich rendering and real model validation remain pending.

## Version-2 response UI catalog (2026-12-05)
The native text model selects the smallest helpful component by semantic intent; no fixed keyword trigger or external decision service. Its system guidance describes 12 types: metrics, bar, line (ordered equally spaced categories), donut (positive total of nonnegative parts), table, timeline, cards, accordion, checklist, form, calculator and layout. The web validates exact version-specific JSON keys, finite bounded numbers, field limits and nonrecursive one-level layouts. Three top-level fences maximum, each <=8192 characters, response <=16000 characters. A layout permits up to four children, never a nested layout. Invalid or excess fences remain ordinary Markdown/code. Charts use trusted SVG/native meter and accessible data; text is escaped by React. Forms, checklists and fixed-operation calculators affect only their mounted view. No persistence, submission, generated URL, arbitrary formula, tool action or authority is added. Version-1 remains supported, V3/voice/Operly guidance unaffected; widgets still follow response prose. Model behavior and visual acceptance are separate from fixture tests.

## Version-3 governed widget replies (2026-12-05)
Three additional version-3 types request user input to continue the current conversation: reply_choices (one explicit choice), reply_form (bounded independent fields) and reply_checklist (visible boolean selections). Exact schema validation disallows tool, URL, destination, hidden prompt, action and approval fields. Earlier components and local-only form/checklist remain compatible. Version-3 layouts can contain earlier components; version-2 layouts cannot contain reply widgets. A trusted React host callback binds the displayed native chat session/conversation/selection version; the workspace controller rechecks the origin, busy/recovery state and existing draft/attachment/consent state. A click prepares an ordinary editable composer message with fixed prefix and visible JSON answers, without a backend request. Only the existing user Send action submits. No automatic tool calls, privilege, trusted approval receipt, direct execution or new endpoint. Draft navigation uses existing per-conversation draft storage; widget selections are local and do not persist. External approvals and exact workflow confirmations remain separate trusted flows. 

## Version-4 source-bound live records (2026-12-05)
Version 4 adds exact {version:4,type:"live_records",title,source} objects, with source limited to workflows, files, projects, computer and connections. A containing layout must be version 4. The frontend owns a fixed route and projection per source; model text cannot supply route, record ID, account alias, query, method, executable action or raw data binding. Only an explicit Load current records/Refresh records click issues a same-origin read in the visible authenticated native conversation; no automatic retrieval from historical messages. The view verifies the session, conversation and selection version and aborts/clears on change. Source responses are validated, displayed as at most ten returned records (or bounded allocation counts), and identify their actual source/read time; file pagination is not silently exhausted and computer allocation counts are not live machine metrics. Connected apps display active account metadata, not provider content or credentials. Native workspace navigation is fixed and trusted; mutations, approvals and execution remain in existing controls. Data is local to the mounted view, not sent to the model or persisted. Invalid schema and earlier versions retain established fallback/compatibility. No new backend endpoint, arbitrary live MCP calls, subscription, direct action dispatch or production qualification.

## Receipt-scoped widget memory (2026-12-05)
A unique exact match of a visible assistant response to a completed owner/conversation-scoped request ledger receipt exposes widget_request_id in history, independent of optional source hashes. Newly completed trusted ledger-backed responses use their request identity. The frontend keys explicitly remembered state by session, conversation, receipt, widget path and exact validated schema. WidgetState.jsx holds at most 128 entries in tab memory; session replacement clears the map. Only supported bounded checklist selections, calculator values, choices and non-text forms can be remembered through an explicit user click. No browser disk storage, backend mutation, auto-submission, live record caching, cross-account reuse or text field persistence. The user can forget saved values; reload clears all. Ambiguous/unidentified history remains local-only. This is a first persistence increment for conversation navigation, not cross-device durability or authorized capability execution.

## Version-5 trusted external action review (2026-12-05)
The top-level generated object {version:5,type:"action_review",title} only requests a trusted UI surface; it cannot carry an action ID, digest, arguments, provider answer, endpoint or approval decision. McpActionReview.jsx shares the native Apps exact approval/elicitation renderer. Inline use requires a visible native origin and an explicit load; the fixed owner-scoped /internal/mcp/actions response supplies up to 25 backend records. The user reviews full arguments, tool/account/scopes, expiry and supported provider question; explicit confirm issues the existing CSRF-protected one-shot approval request with the exact server-issued digest and user answers, or explicitly rejects through cancellation. Backend checks owner, live authority, policy/schema, digest, expiry and atomic claim, and rotates continuation digests on supported provider questions. The UI does not claim independently verified external effects. Session/origin guards, abortable reads and an in-flight lock supplement server enforcement; ambiguous POST outcomes are never automatically retried and stale cards are disabled until authoritative reload. This is an account-wide approval panel, not a conversation-scoped grant or a general direct tool execution API. Both Apps and generated chat use one review component. Existing preparation/approval authority and Operly boundaries remain unchanged.

## Version-6 current-response receipts and provisional streaming UI (2026-12-05)
The existing native SSE text stream may contain complete validated dz-ui fences. Preview mode extracts only static metrics, bars, tables, lines, donuts, timelines, cards and layouts containing only preview-safe children; incomplete/invalid/interactive objects remain plain streaming text. A visible provisional label distinguishes previews from the final answer. Existing reset events clear previews, and the canonical done response replaces them; preview and final React identities are separate. No origin, action callback, source read, execution evidence or saved-state authority is passed to provisional components. Version-6 execution_records has exactly version/type/title and binds the final native response's privacy-minimal receipt and current-run public progress store. Restored history receives only bounded tool names, failure count/status and false objective verification from a unique exact completed owner/conversation ledger match. Raw MCP results, arguments, provider payloads, private reasoning and arbitrary queries are never included. Existing execution telemetry remains authoritative, and no new tool dispatch or network route is introduced. This is not arbitrary live MCP-result data binding, continuous subscriptions or independent objective verification.

## Legacy workflow drain preparation (2026-12-09, review branch)

Stop exposing new legacy Personal MCP and execution graph scheduling in the signed Operly Personal bridge while preserving owner-scoped status/cancellation. Native workflow, cron and event authority are unchanged; the old bridge does not automatically translate or replay requests into native workflows. Legacy Hatchet task registrations and scheduling internals remain temporarily for existing jobs and offline verification. Admin activity adds all-time aggregate legacy graph and goal state counts with latest update; no identifiers or payloads. Missing tables remain unavailable rather than zero. Operator-supplied database evidence: one completed graph; two completed goals, one cancelled, one blocked and one inflight, with unresolved goals last updated 2026-11-21 and zero completed wakes. This is not a Hatchet inventory or proof that an external action did not occur. Reconcile scheduler and existing authority before disabling registrations or retiring execution code. No database migration or production change in this branch.

## Legacy worker registration retirement (2026-12-09, review branch)

Operator-supplied Hatchet inspection reports 19 successful and 6 failed legacy runs across the three selected workflows, with zero running or queued, and no scheduled/cron executions. Database history contains one completed graph and five Personal goals, including an unresolved inflight record and a blocked record last updated November 21. No successful user objective or absence of external effects is inferred from scheduler termination. Remove the three legacy worker registrations regardless of stale environment flags. Existing history-only API tools, database records, original task implementations for offline tests/rollback review and other worker registrations remain. Direct graph status uses history-only binding. No state rewrite or live scheduler cancellation. Recheck all legacy schedules and queues immediately before rollout and coordinate API admission drain before worker replacement; no production rollout in this change. Legacy web monitor remains independent pending review of its run inventory.

## Physical legacy executor retirement (2026-12-09, review branch)

Remove the Personal wake/controller module and legacy schedule/execute functions from graph and goal modules. Preserve schema definitions for isolated fixture setup and existing records; status/cancellation no longer execute schema DDL or depend on retired scheduling flags. Both legacy binding modes expose only historical tools. Historical graph integrity, signed account validation and cross-owner isolation retain regression coverage. Native workflow authority and existing historical record states are unchanged. No deployment or live migration; recheck scheduler immediately before coordinated rollout.

## Android compatibility cleanup

The Android sign-in/signup UI exposes Google, not Discord. The unused outgoing Discord launcher chain and readiness APIs are removed; the manifest callback, single-use state/PKCE verification, ticket redemption methods and server endpoints remain for historical compatibility. Conversation browsing continues through the Compose drawer and existing open/read flow, not the former dialog or TextView navigation row.

## Canonical request authentication extraction (ported from #300)

Operator-issued app, legacy, route-scoped agent and separate admin bearer checks live in [auth/service.py](../../api/auth/service.py). The gateway imports the exact existing checks; caller-specific route policies, admin routes, delegated grants, service-specific worker checks and browser principal resolution remain separate. The unused generic boolean gateway authorization wrapper is removed.

Browser request authentication now shares auth.dependencies.resolve_browser_principal and immutable UserPrincipal. Existing _owner retains surface gates, response codes, trusted adapter seams and existing resource authorization. New browser endpoints may use CurrentUser with method-aware mutation protection; safe methods must not mutate. Service bearer, OIDC, delegated grants and the authoritative identity session store remain separate. No schema, cookie or endpoint change. Other independent identity HTTP routes are not migrated by this increment. The existing identity-contracts CI glob already includes the new regression. CI and rollout review pending.

## Shared capability schema exposure (reconcile #246)

The existing capability hub owns the model-facing family inventory and selector in addition to provider binding. The canonical harness calls the same selector implementation; existing first-party scope, tool family selection, guarded request intersection and 128-schema ceiling remain unchanged. This intentionally does not import #246's competing 40-tool limiter, enable public MCP for new surfaces, combine remote account grants, or widen durable authority. Provider adapters still construct and enforce their own authorized bindings. Existing selection/revocation tests now target the canonical module. Further provider registry unification and cross-surface exposure policy require independent compatibility verification.

## Native voice consolidation (review branch)

OpenRouter owns native session admission, transcription, canonical chat and speech. Realtime and modular APIs retain only scoped end and expiry cleanup for historical reservations. The standalone LiveKit worker, image and dependency manifest are removed. Historical migrations, rows, cleanup dependencies, old-client status fields and legacy Operly Web fallback remain; no production provider or data changes. Existing frontend compatibility routes are still present until the Web cutover. Reconcile old provider sessions before removing teardown paths. CI and production qualification pending.

## Shared execution evidence and recovery classification (review branch)

The canonical execution contract now owns typed inference failure classification, its recovery reason mapping and bounded public receipt projection. Internal runtime, browser chat, Workspace bridge, durable workflow, harness and progress guard import it directly; Personal bridge retains compatibility exports. Workspace retains its stricter request-rejection recovery policy, and each surface keeps its existing authority, deadline, checkpoint and cancellation semantics. No new retries or inference dispatch are introduced. This is not a full orchestration merger.

## Shared browser authentication adoption

MCP browser connection endpoints and the independent identity-status route delegate to the shared request resolver, with existing gates and error messages retained. Missing mutation Origin configuration fails closed. Identity consent, logout, and account mutations retain existing transaction-scoped session validation to preserve lock/recheck semantics. Service and delegated authentication remain distinct.

## Web HTTP backend retirement (review branch)

FastAPI `web/main.py` is the only Web server. Remove the obsolete Node server, its three server-only handlers and two obsolete Node backend test suites. Keep React/Vite, browser image-progress tests, Python Mesh and voice compatibility until account cutover, and canonical API gateway tests. AI Mesh CI exercises actual FastAPI routes plus the independent browser timing utility. No Railway configuration, user records or production routes changed. Native account cutover is separate.

## Legacy monitor scheduler retirement (review branch)

Remove independent staging web and local health Hatchet registrations and cron creation helpers. Keep monitoring algorithms, local diagnostic CLI and database receipts. Native workflow and cron registration remain unchanged; no production schedules, records or infrastructure changed. Before rollout, reconcile existing monitor jobs and crons against live Hatchet inventory.

## Canonical root tool registration (review branch)

All root Deep Agents tools pass through the existing capability hub's run-local assembly function. It preserves exact bound objects and order, rejects ambiguous names before graph construction, and does not invoke tools or expand permissions. The model-facing family selector and gateway 128-schema ceiling remain separate from candidate capacity. Specialists, framework middleware, deterministic chains and provider-specific authority remain scoped. Existing approved remote provider hub contracts are unchanged. No production change; CI pending.

## Canonical execution lifecycle (review branch)

Interactive, signed Personal/Workspace, internal runtime and native workflow graph execution use the same single-dispatch primitive. Caller-specific timeouts, cancellation/revocation checks, streaming, parent budgets and sandbox cleanup remain separate. The Personal bridge now identifies each invocation by a server-generated message ID and requires exact persisted current-turn evidence, not a growing checkpoint or old identical prompt. No new retry or authority is introduced. Operly's production-configured main-branch adapters still use separate signed Personal and Workspace routes; retain these contracts. CI and live cutover validation pending.
## Ordered response presentation (2026-12-10)

The bounded GenUI extractor now emits ordered markdown, widget and provisional status parts. The React transcript renders each prose part through the existing sanitizer and aggregates link evidence across them; the original response remains unchanged for history/copy. Documents with reference-style links retain combined prose to avoid breaking document-scoped definitions. Recognized incomplete fences and valid final-only panels are neutral placeholders while streaming, and valid deferred panels consume the same three-widget admission budget as completed responses. Malformed or excess fences still fall back to ordinary rendering. No new execution authority or transport; CI pending.

## Account and background read reliability (2026-12-10)

The existing workspace store owns MCP selections and the last verified reviewed catalog, scoped to the exact current session object and cleared on session change. Connected Apps uses the shared same-origin JSON/CSRF client; failed catalog reads retain previous metadata/selection as stale, successful full readbacks prune non-active aliases, and confirmed local disconnect removes that alias before refresh. Inactive records are shown without granting selection authority; new OAuth authorization uses an existing reviewed provider. The server still checks all execution grants. Current-conversation workflow result polling fences overlapping/wrong-view responses, projects stale status, and offers explicit read-only retry without resending inference or actions. CI pending.

## Native trigger task management (2026-12-10)

Tasks now integrates the existing `/v2/personal/crons` and `/v2/personal/event-subscriptions` browser contracts through `NativeTriggers.jsx` and the shared same-origin transport. Status flags are readiness hints only. Readback shows up to 100 returned records, UTC expression and claimed-occurrence bounds, exact event filters and phase plan, one-run session authorization and event-file access. Explicit fresh owner-record review precedes cancellation or activation of an existing immutable event draft. The browser never creates trigger plans or calculates the next run, never repeats uncertain mutations, and separates local cancellation from remote cleanup. Returned goal IDs can open the existing workflow details. CI and live acceptance pending.

## Canonical browser voice convergence (2026-12-10)

Native browser voice uses canonical session admission, AudioWorklet capture, turn/status/speech/end and session-bound committed conversation readback. No retired native WebRTC/modular or Operly fallback for native sessions. Separate nonnative Operly compatibility retained until cutover. CI and live speech acceptance pending.

## Native approval inbox and transcript store convergence (2026-12-10)

Native chat transport and React presentation now consume the same framework-independent `transcript-store.js` rather than importing presentation from the controller. The existing receipt validation, retained-view and public progress bounds remain authoritative. The native Approvals page and inline receipt review use the same MCP exact-action component; trusted receipt IDs filter the inline view, but owner authentication and digest validation remain server-side. No provider read until explicit inline load, no automatic action or retry. The contextual execution tab consumes only selected transcript evidence; no new inference or speculative progress. CI/live acceptance pending.


## Combined V4 release candidate

Backend architecture retirement and frontend capability stack are integrated on a non-production candidate. Native task, memory and artifact JSON requests reuse the shared transport; binary/streaming endpoints retain purpose-specific adapters. Artifact revision errors with uncertain outcome block repeat saves within the open editor. Browser keyboard navigation focuses the active workspace, restores focus on Escape and respects reduced motion. Mounted route regression covers native chat, workflows, triggers, files, approvals, memory, projects, computer ledger and voice. This verifies route registration, not live identity, data or provider execution.

### MCP fixed execution substrate

API-owned reviewed grants and OAuth operations may dispatch via the existing private, nonce-signed namespace execution host (`ScopedComputerTransport.mcp_operation`). The host invokes only `mcp_network_boundary --runner` under separate uid 10002, which uses the same per-operation isolated relay and SDK as the local transport. No Computer lease, user shell, or model authority crosses this route. The explicit host/API flags default off; production preflight and account lifecycle qualification are required.

## Web Surface discovery and composition
The native Web chat proxy stamps a presentation-only marker; authenticated ordinary chat binds `surface_web_describe` in the existing capability hub. The tool gives Web renderer schemas on demand, not a rendering receipt. Native, MCP and Computer authority is unchanged. Direct, delegated and Android calls do not inherit the Web tool. GenUI v7 adds text, XY scatter, measured progress and depth-bounded layouts; a weighted 64-unit response budget replaces three-block admission. CI/live qualification pending.

## Web artifact preview and source evidence
The existing owner-scoped file preview can render bounded HTML in a sandboxed iframe; the default is sanitized and non-executing, while explicit Run scripts enables inline script execution without parent privileges, forms, popups or an action bridge. CSP blocks external subresources/connections; this is not full network isolation and self-navigation remains possible. Download and source revisions use existing artifact IDs. The transcript lists only observed retrieval links and leaves ordinary links in prose. CI/live verification pending.

## Explicit surface routing and public execution outcomes
Web chat explicitly marks its surface; the gateway forwards recognized markers only on canonical chat paths. Android and unmarked callers do not get Web capabilities by sharing that gateway. Root tool lifecycle retains transport status while projecting a separate conservative outcome and validated operation name from server-owned MCP envelopes. Provider response does not verify external effect. The Web transcript and GenUI share labels; raw aliases are available behind disclosure. No raw tool arguments/results or account identifiers are projected.


## Research desk workspace composer (candidate)
The existing `surface.web` describes a top-level typed workspace layout widget. The existing GenUI parser validates exact panel IDs, order and integer size weights before offering an origin-bound preview. `PersonalTemplate` retains its keyed chat subtree inside `WorkspaceDesk`; edits affect presentation only. Work Area reads validated final response table/data-grid widgets into a local working copy, and Sources reuses the transcript's retrieval hash verifier. Empty data remains empty. Project layout GET/PATCH use the same first-party browser identity and project lock as folder membership. A revision-checked save also verifies the selected conversation belongs to that owner/project; the previous layout permits an explicit undo after reload. Chat-only layouts and table edits are local to the session, not persisted cross-device. No change to execution, file or provider authority. No production deployment or live acceptance claimed.

Adaptive workspace increment: registered Chat, Work Area, Sources, Files and Activity are composed by validated order/size. Current final native response proposals can open a local reversible preview, never overwrite a saved choice or manually edited draft, and never replay from history. Existing project revisions persist only on explicit save. MCP Apps host and broader editors remain future increments.

MCP Apps browser host candidate: pinned official ext-apps SDK and manual AppBridge handlers (no browser MCP bearer/client), double opaque sandbox relay, bounded offline CSP, authenticated reviewed view discovery, HMAC session-bound expiring view proof and read routing through existing MCP broker and signed runner. The Apps catalogue and optional workspace panel reuse the same picker. Host gate DRAGONZPYDER_MCP_APPS_ENABLED defaults off; only exact reviewed UI resources and reads. Provider-supplied CSP expansion, automatic response-bound tool input/output, external writes, app context and live interoperability require further qualification.


## Adaptive Computing Environment — integrated candidate progress (PR #398)

The incremental implementation retains the canonical tool registry, conversation identity, existing revision-backed storage and workflow lifecycle. The saved-object UUID is an alias for the existing response-bound dataset key, not a new independent object store.

- AUI00–01: targeted repository reconciliation and versioned surface capability descriptions; no claim of exhaustive repository audit or complete extension contract.
- AUI02–08: reversible focus, nested typed applications, shared matrix/analysis views, aligned records, deterministic aggregates, bounded undo/redo, explicit initial and atomic multi-dataset saves, saved-object aliases, historical application selection, native configuration import/export, exact-origin rearrangement, keyboard tabs and device accessibility preferences. Scope checks and legacy compatibility are retained. Full i18n, collaboration and live acceptance remain open.
- AUI09–11: local deterministic mesh actions and bounded binary STL inspection via existing authorized artifacts; optional WebGL presentation with explicit metadata fallback. No STEP/3DXML, authoritative CAD geometry, parametric editor, spatial gestures or full specialized workstation qualification.
- AUI12–13: reuse existing reviewed MCP infrastructure; revision-checked durable layout reads/updates are integrated with existing workflow chain contracts, require an explicit reviewed plan and preserve unsaved local edits during background refresh. Live provider applications and actual Hatchet execution still require production qualification.
- AUI14–16: portable native panel configurations exclude dataset payloads, permissions and response-bound IDs; third-party extension SDK/lifecycle and complete cross-device personalization remain open.
- AUI17: the candidate `fd5b29216083416f364ca32be26aee72a79146cb` passed all four CI workflows after fixing manual selection of restored applications; 13 isolated JS cases passed in the source-evaluation fixture. Later commits add existing-app rearrangement, accessibility and mesh fallback coverage and require their own exact-head verification. No merge, deployment or authenticated live acceptance is claimed.

Release gates: actual graphics/gesture and CAD-kernel qualification, real provider read/action interoperability, live scheduled/event workflow execution, development/scientific/education/accessibility scenario acceptance, performance and security review, plus exact-head CI. Do not mark the full AUI roadmap complete on the basis of mocked fixtures.


### Unified AUI presentation model
Existing GenUI is the component renderer, not a parallel product. Validated standalone blocks can be projected into an ordinary response-bound workspace using their original widget index and schema. Local non-text interactive state is shared between mounted transcript and workspace views; explicit remember behavior remains independent of server-backed typed datasets. Reply and account/action review widgets keep their dedicated semantics. This is not a separate execution runtime or an unrestricted extension loader. Full independent multi-object composition, extension and live qualification remain release gates.


### Adaptive staging acceptance (candidate)
The existing authenticated staging harness now has an `adaptive` case. It requires the exact attested release SHA, two operator-test identities, a disposable conversation titled Acceptance ..., and a completed single native application response identified by DZ_ACCEPTANCE_REQUEST_ID. The fixture contains numeric Revenue and Expenses datasets (January/February: 100/300 and 80/150) and a profit_margin analysis titled Acceptance margin in the application Acceptance analysis. It exercises actual browser edits, atomic server persistence, stale rollback, owner isolation and a second authenticated mobile-emulated session. DZ_ACCEPTANCE_DURABLE=1 additionally submits a bounded deterministic workflow and checks actual wake/readback while browser pages are closed. No provider mutation or ordinary user account is used. These tests are implemented, not executed; they do not qualify physical devices or real external providers. Fixture sample values can be restored, but revisions persist; use a fresh disposable fixture for each run.

### AUI specification correspondence and remaining acceptance gates (2026-12-13)

This ledger reconciles the user's 18-section Universal Adaptive Computing Environment specification with the existing AUI00–17 stages. It includes preservation and maturation of legacy conversational GenUI, not a competing renderer, state store, scheduler, authorization layer, or professional application catalogue. The statuses refer to inspected candidate source and explicitly identified evidence, not a production deployment. The uploaded specification remains the governing scope; this ledger is a navigation and acceptance aid.

| Stage | Specification sections | Candidate evidence and canonical implementation | Required outstanding closure |
| --- | --- | --- | --- |
| AUI00 | 1, 2, 16, 18 | Existing reconciliation above; PR #398, #393, #402 and MCP dependencies below | Full branch/base reconciliation, complete component and capability inventory; close overlapping work with exact-head evidence |
| AUI01 | 2, 4, 10, 14 | `component-contracts.js`, `surfaces/web.py`, `capability_hub.py`; server/client placement parity | Versioned schemas, events, state, modality, accessibility, resource, artifact, error and durable contracts beyond placement metadata; integrate #402 |
| AUI02 | 3, 12, 13 | `product_appearance.py`, `AppearanceSettings.jsx`, `ui-preferences.js` | Scope precedence across account, device, workspace, conversation and task; owner isolation, preference portability and cross-device recovery |
| AUI03 | 3, 4, 5 | `GenerativeUI.jsx`, `WorkspaceDesk.jsx`, `workspace-layout.js`; inline-to-workspace promotion and mixed recorded bindings | Independent application identity/lifecycle; general typed component graph; app-first and conversational parity; realistic consumer and professional flows |
| AUI04 | 2, 9 | `WidgetState.jsx`, `workspace-state.js`, `first_party_chat.py`; numeric/text/matrix views, revisions, saved-object aliases | Independent typed application objects, subscriptions, concurrent collaborative edits, multi-device conflict recovery, explicit durable state vs transient view state |
| AUI05 | 3, 5, 13 | `surfaces/web.py`, `GenerativeUI.jsx`; existing recorded layout rearrangement | Typed modification of existing application objects and controls, not just layout; validate, preview, apply, undo, restore and handle unsupported requests |
| AUI06 | 3, 5, 13 | `WorkspaceDesk.jsx`, `workspace-layout.js`; docking, splitter, tabs, focus, manual selection | Complete graphical component editing, responsive/touch and accessible operation, locks, stable navigation, recovery from partial edits |
| AUI07 | 3, 5, 11, 13 | `WorkspaceDesk.jsx`; historical and fresh response selection, manual precedence | Contextual switching with unsaved work preserved across reload/devices, opt-in adaptation, active-edit and event-driven conflict policies |
| AUI08 | 3, 6, 12 | `design-tokens.css`, `ui-preferences.js`, `GenerativeUI.jsx`; keyboard and alternative data/mesh views | WCAG 2.2 AA audit, screen reader and physical touch/device tests, RTL and localization, low-bandwidth and reduced-motion qualification |
| AUI09 | 6, 8 | Existing voice clients, `first_party_voice.py`, `spatial-mesh.js`; deterministic camera controls | Common semantic interaction actions across voice, keyboard, mouse, touch, stylus and agent; consent-bound camera/hand tracking, selection context, privacy, optional XR |
| AUI10 | 7, 15 | Existing computer allocation, runner and artifact infrastructure; workstation PR #393 | Actual CPU image/namespace qualification, dynamic provisioning, GUI/structured interfaces, quotas, licensing, cancellation, recovery; GPU only when warranted |
| AUI11 | 6, 8 | `NativeFileLibrary.jsx`, `SpatialArtifactPreview.jsx`, `spatial-mesh.js`; bounded STL inspection | Geometry-kernel backed STEP/3DXML and other selected formats, authoritative units/hierarchy/measurements, selection/section/edit/export, gestures and simulation field overlays |
| AUI12 | 4, 9, 10 | Existing capability hub, MCP broker/host, `workspace-layout.js`; recorded provider bindings | Actual provider read/write/account interoperability; event contracts, native/external composition, source provenance, scope enforcement; reconcile #394/#395/#374 and related OAuth work |
| AUI13 | 9, 11, 13 | `native_workflows.py`, `workflow_chains.py`, `workflow_providers.py`; revision-checked layout operations | Actual finite delay/cron/event wake, recurring authorized scenarios where supported, active-edit handling, cross-capability execution, recovery and no double effect |
| AUI14 | 3, 13, 14 | `workspace-layout.js`; native layout import/export excludes private recorded references | Portable versioned configurations with validated component dependencies and safe permissions, application sharing/collaboration and migrations |
| AUI15 | 4, 10, 14, 15 | Reviewed surface/capability registration and isolated MCP host extension points | SDK, typed manifests, version and permission negotiation, isolation, installation/update/removal, provenance, compatibility and actual third-party test extension |
| AUI16 | 3, 12, 13 | Explicit appearance preferences and contextual preview behavior | User-controlled continuous adaptation, preference inspection/reset, explanation, locks and stable rollback; no demographic inference |
| AUI17 | 15, 17, 18 | API, general, documentation and browser suites; live acceptance script | Visual review, exact-head CI, real authenticated staging, accessibility/security/performance/recovery acceptance, representative task matrix and production verification |

**Cross-PR correspondence (do not count parallel code as integrated or deployed):**

- #398 is the canonical adaptive workspace integration candidate. At audited head `98e24f5ae06fb2c4fb73ccdcbae8b52c3d978ff4`, API, general CI and documentation passed. Web run [49108590996](https://github.com/AaryanK/DragonZpyder/actions/runs/49108590996) had 122 passing browser functional tests, including application switching and the legacy calculator scenario, but failed the independent FE15 screenshot comparison (settings 1440: 5.713%; settings 390: 9.999%). Review actual before/after screenshots; do not weaken the gate or blindly accept snapshots. This is evidence for that head only.
- #402 (scientific GenUI), head `770eaedc31ab700a886fedd7b3196be7cdd9e143`, had four successful CI workflows. Its scientific_view, mathematical expression evaluator, diagrams, plots, controls, animations and focused discovery overlap #398's `GenerativeUI.jsx`, `surfaces/web.py` and browser tests. Reconcile both branches' schema/discovery/rendering and recovery contracts, register scientific_view on both sides, share compatible deterministic scene/control state between inline and workspace views, retain safe expression constraints and explicit persistence boundaries. Do not overwrite either implementation. A standalone scientific renderer or green branch CI is not proof of integrated composition.
- #393 (CPU workstation), head `f309b25816f1ab9da91abc0ecd873eec1b5d5397`: five workflows passed, dedicated CPU workstation qualification [49111723259](https://github.com/AaryanK/DragonZpyder/actions/runs/49111723259) failed. AUI10 must use that execution path, not reproduce the workstation inside the UI branch. Do not represent unqualified engines as available.
- #394 (action resolution), #395 (Workspace MCP negotiation), #385/#383/#382 (Google scope/OAuth/connection experience) and #374 (reviewed MCP UI resource retrieval) concern actual AUI12 interoperability. Their existence is not evidence of live authorization, provider success or integrated UI behavior. Reconcile exact branch status, preserve selected-account semantics and test representative real read/action flows.
- #373 (older native adaptive panel candidate) overlaps the #398 workspace work; compare its unique changes before selecting or retiring it, not a blind second merge.

**Original acceptance criteria (specification §17) — closure checklist**

| ID | Required demonstration | Current correspondence / gap |
| --- | --- | --- |
| AC01 | Different functional interfaces from the same runtime | AUI01/03/07; representative real tasks still required |
| AC02 | Natural-language and graphical workspace redesign | AUI05/06; layout evidence exists, full functional composition pending |
| AC03 | Consistent shared application state | AUI04; selected fixtures exist, collaborative/independent objects pending |
| AC04 | Native, MCP, artifact and external execution coexist | AUI10/12; integrated real-provider/runner demonstration pending |
| AC05 | Users and agents manipulate functional components | AUI01/04/09/12; shared action contracts and authority tests pending |
| AC06 | Conversation, GUI and programmatic views without lost work | AUI03/04; legacy promotion evidence, complete durable round-trip pending |
| AC07 | Supported CAD source inspected/manipulated/analyzed | AUI11; STL preview is not complete CAD analysis |
| AC08 | Webcam gestures control scene without model per gesture | AUI09/11; actual consent-bound camera implementation and tests pending |
| AC09 | Authorized workflows update workspace/components | AUI13; live wake and state reconciliation pending |
| AC10 | Configurations persist and restore | AUI02/04/14; native conversation layout evidence; full cross-device/application lifecycle pending |
| AC11 | Independent accessible alternatives | AUI08; real assistive technology and localization qualification pending |
| AC12 | Unsupported capabilities are honestly represented | AUI01/10/12/17; validate real missing-provider/engine/format recovery scenarios |
| AC13 | Third-party extension without core redesign | AUI15; actual SDK and independently authored extension pending |
| AC14 | Authorization remains effective in all presentations | AUI01/04/12/15; exact-owner and grant regression plus security review pending |
| AC15 | Representative production acceptance | AUI17; full live scenario and non-functional gates pending |

**Legacy GenUI and breadth requirements.** Preserve every supported existing version and capability; the versioned catalog is a start, not a declaration of maturity. Keep chat low-friction by default; users may promote or compose eligible components when useful. Reply staging, account changes and backend review retain their distinct authority contracts. Extend charts, calculators, tables, forms, checklists, cards, timelines, maps, documents, media and spatial tools on actual use cases; retain accurate units, provenance, responsive/accessible controls, errors and deterministic interactions. The new transient grid filtering/sorting and tab selection reuse the same exact-response mounted-state mechanism as legacy calculators; these values do not constitute persisted application objects, do not issue requests and are not a promise of cross-refresh state. The new browser regression is pending CI.

The acceptance matrix must cover everyday planning, shopping, travel, household budgeting and cooking; students and interactive education; business/office and authorized connected apps; software development; scientific data and computation; CAD/spatial and media; accessibility-first and low-bandwidth use. These are tasks, not inferred identities or rigid profession categories. Require end-to-end data, action and recovery verification, not the appearance of controls.

**Delivery ordering:** reconcile #398/#402 and visual acceptance first; independent typed objects and shared action contracts next; qualify #393 and provider dependencies in parallel; integrate CAD/multimodal and live durable operations; complete extension lifecycle and cross-device/accessibility qualification; run full scenario, security and performance acceptance. No merge or deployment is implied by this ledger. Existing validated capabilities must remain usable during incremental delivery.

### Named workspace lifecycle increment (2026-12-13)

Named configurations now have independent owner-scoped UUIDs and optimistic revisions, with an inventory, creation, rename, layout update, removal and reopening from the sidebar. They reference the existing conversation and response-bound state rather than duplicating data or execution permissions. This extends AUI03/07/14; it does not yet implement independent cross-owner collaborative application data or executable extension installation. Source deletion cascades the configuration; deleting a configuration never deletes source data. Exact-head CI and authenticated deployment/migration acceptance remain required.

## Native API operation workflow triggers

The mounted FastAPI route table is the source of the HTTP trigger catalogue. Eager route objects and lazy included-router effective contexts are both supported. The actual effective matched template, including mount prefixes, determines event identity; the original router path alone is insufficient. Startup logs the eligible operation count and fails closed on an empty catalogue.
On existing native-event readiness, the API initializes a bounded pool and
discovers supported methods in Personal and first-party MCP Apps namespaces.
The canonical browser authentication resolver records only the validated
subject on the request scope. The outer ASGI observer handles the final
successful 2xx response, checks the actual matched registered route, and writes
a metadata-only observation through an indexed conditional insert into the
existing dz_event_outbox. No active subscription for that owner and operation
means no insert or Hatchet push; disabled observers bypass even the lookup.
Confirmation is visible across replicas through the shared database, not a
stale negative cache. The same workflow primitive, confirmation, revocation,
filters, lineage and delivery identity apply.

The ID is method plus route template, not the URL instance; endpoint renames
require compatibility or subscription migration. Identity, administrative,
service-bearer, telemetry, trigger-management and OAuth redirect traffic is
excluded. The observer intentionally excludes delegated bridge credentials and
WebSockets. Payloads contain only status_code, never path parameter values,
query data, response bodies or credentials. HTTP observations are per
completed request, including separate client retries; they do not imply an
exactly-once underlying operation, a file grant, a UI gesture, a completed
background job or a resource ID. Existing domain events (uploads, artifact
generation, memory, appearance, committed chat and workflow results) retain
their transaction-level provenance and existing subscriptions.

The response is forwarded before the bounded observation write. Database
failure or process loss before outbox commit can lose that observation;
successful committed outbox writes use the existing retry/dispatch path.
An indexed DB statement per eligible request when enabled is an explicit
correctness/performance choice; no model calls, additional tools, infrastructure
or per-endpoint publishers. In-process synthetic timing excludes database,
network and worker throughput; real PostgreSQL test is wired to the existing
CI suite and actual deployment/load qualification remains pending.


### Intent-oriented native trigger discovery

The existing event registry derives human-readable titles, categories and
search aliases from eligible mounted route metadata, and uses reviewed
descriptions for the nine committed publishers. The single workflow primitive
accepts short trigger phrases such as "create project", "upload PDF" and
"change theme". Local deterministic matching ranks candidates by subject and
phrase coverage; equivalent committed events take priority over HTTP
observations. Empty or null search enumerates all; exact identifiers remain
selectable and matched HTTP/business counts are computed by the server.
Search is advisory, not a semantic classifier or permission grant. Confirm
ambiguous intent before preparing a draft. Use only discovered filter fields;
HTTP events still expose status_code alone, so neither resource-specific
identity nor pre-change state is inferred. Polling/prefetch can produce a
successful GET without the person intentionally opening a view. No change to
publisher, authentication, subscriptions, outbox, Hatchet or execution costs.


### Native event outbox wake transport repair

The outbox commits the event before submitting a typed `EventWake` to the
existing named Hatchet task using `aio_run_no_wait`. This removes dependence on
the unconfirmed generic event-push path for internal outbox delivery while
keeping legacy event-key registration during compatibility. Only an
acknowledged named-task submission updates sent_at; a lost acknowledgment
leaves the existing bounded retry path intact. Dispatch still resolves the
opaque event ID in the database and atomically claims eligible subscriptions;
no user or model can supply a trusted owner or publish an event. Logs record
opaque event IDs and exception class or wake HTTP status, not raw exception
messages, credentials, or event contents. Local synthetic checks cover
acknowledged and failed sends; production delivery still needs live readback.

### Native contextual events and delayed execution

For a successful matched Personal JSON HTTP operation, the existing authenticated owner marker and current confirmed owner/type context grant govern projection of classified request, response and matched path metadata. The existing outbox insertion rechecks grant and occurrence limits; dispatch attaches metadata only to an explicitly contextual plan and removes it from the processed outbox. Unknown fields, sensitive operation families and raw or streaming bodies are excluded. Missing metadata is not invented and does not certify committed business success.

The same durable workflow plan supports second-relative starts from the persisted event occurrence and delays from committed prior phase receipts. Its due timestamp is committed before enqueue; early wakes do not execute effects. Confirmed event-file inspection uses the existing isolated parser with exact attachment and source-digest evidence and durable computer gate, not host binary parsing or blanket shell access. Deterministic whole-envelope artifact receipts use artifact/step acceptance instead of fabricated exact reply prose. Historical immutable plans are not rewritten.

### Operational Admin presentation and retirement gates

The operational Home starts with recorded request and owner attention. Owner totals and visible rows retain snapshot bounds and missing-value caveats; an uncertain outcome is not verified failure. Open Platform metrics and trends or Connected data sources to mount the existing supporting panels and their polls. The navigation derives pinned routes and expandable/searchable sections from the single Admin route catalog. Exact route IDs, bookmarks, source availability, detailed receipts, native authorization and existing read endpoints remain unchanged. Request investigation is the destination for causal evidence, not a second diagnostic copy on Home.

Retire legacy Admin panels only after exact bookmark, search, role authorization, all evidence views, loading/error/unknown states, keyboard/mobile behavior and owner-to-request tests pass against equivalent retained evidence. Preserve the scoped source/receipt identifiers and complete technical diagnostics; remove duplicate rendering/polling before removing any source. App-shell legacy retirement additionally requires first-party onboarding/account, deep-link, native chat, connected apps, workspace/artifact, voice, accessibility and responsive parity; until then keep explicit compatibility paths rather than render both shells during bootstrap. This change is a presentation-only candidate, not a production retirement or live qualification.


### Reviewed memory and project management

Personal Projects deletion is a reviewed two-step API: GET /v2/personal/projects/{project_id}/deletion-preview then DELETE with expected_digest and confirm:true. The locked snapshot binds membership, layout/plan revisions, and incoming dependencies. Unknown cascades or changed impact stop the action. Saved memory records and recall permissions remain separate and are read back after confirmed changes.



### Browser diagnostics preview

The main app reports fixed boot/render/navigation, reviewed HTTP outcome and response observations to the authenticated server-issued browser diagnostic session after per-account consent. Existing request delivery receipt remains authoritative for client acknowledgment; no tool, model or workflow side effects derive from diagnostics. Admin browser evidence reads the optional conversation-store tables and checks exact owner-scoped request linkage. See [rollout and limits](../frontend-session-diagnostics.md).

## Cross-service trace journal

With the existing structured-trace flag explicitly enabled, Web assigns edge and proxy identities, signs the private API parent, and asynchronously batches metadata into the API-owned journal. API ASGI captures arrival, response headers, first body and terminal send/disconnect; reviewed OTel spans correlate admission, inference, voice, MCP, research, storage, durable worker wake/scheduling, DAG and Computer operations. Worker batches use existing private worker auth; Computer evidence is a verified nonce-bound response receipt. Admin can query exact trace IDs and request-linked workflow goals. The seven-day journal is bounded and best-effort, not an audit ledger: queue loss, reboot, external provider internals, pre-edge network, and unconsented client events remain unknown. Enabling the journal records reviewed OTel spans without sampling; configured external export also receives those spans. No payload capture or tool authorization expansion. CI/live verification pending.


## Personal workspace boundaries

The composition root in api/main.py independently mounts the Personal chat, workspace HTTP and Computer HTTP routers at /v2/personal: the 39 project, layout, shared application, extension, named workspace and dataset operations keep the same methods, paths, OpenAPI request/response schemas and feature checks. Both chat and workspace HTTP use personal_dependencies for existing browser-principal resolution, conversation storage and owner-qualified lookup. The workspace state module owns models, readiness, schema initialization, revisioned storage and tool factories without registering routes. Existing trusted workflow providers and chains now import workspace state, not chat; live authorization and committed readback stay at each existing execution boundary. All six schema initializers reuse one fail-closed privilege-check loop with the original SQL, order and denial messages. No new route, data store, workflow engine, permission, deployment or production setting. The six explicit Computer console/preview operations live in computer_http. Shell and preview construct the same owner-bound, single-call grant and settle exactly one dispatch in a shared cleanup path; distinct admission denial and uncertain execution remain separate, and preview still requires a namespace backend and validated artifact digest/readback. The status module supplies shared non-authorizing readiness flags without importing chat. Each literal router prefix and handler remains covered by HUMAN_CAPABILITY_PARITY.json.
