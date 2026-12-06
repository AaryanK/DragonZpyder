# API domain refactor — implementation plan

**Status:** planning only; no runtime changes, migrations, deployment, feature enablement or paid verification.  
**Source baseline:** [develop at 7f218207dbb4](https://github.com/AaryanK/DragonZpyder/tree/7f218207dbb47d564e9a2a883732bfbb412664b4) (2026-12-06).  
**Authority:** [Universal Harness V4](../universal-harness-v4.md), [platform ownership](../platform-ownership.md), [AGENTS.md](../../AGENTS.md). This document reorganizes implementation; it does not supersede the V4 product contract or authorize a new runtime.

## 1. Start here

Goal: a developer can understand each subsystem by opening its README and public interface, without hunting across unrelated modules. Preserve working product behavior, identity, database records, public endpoints, permissions and durable work. Use FastAPI and a domain-oriented modular monolith, not a rewrite or a microservice migration.

| Question | Current authoritative source / starting point | Proposed entry point |
| --- | --- | --- |
| How is a user resolved? | [first_party_chat.py:56–70](../../api/agent_platform/first_party_chat.py#L56-L70), [sessions.py](../../api/identity/sessions.py) | auth/dependencies.py and auth/sessions.py |
| Where is a user's profile? | [login_http.py](../../api/identity/login_http.py), [user_context.py](../../api/agent_platform/user_context.py) | users/service.py |
| How does a chat execute? | [first_party_chat.py:852–860](../../api/agent_platform/first_party_chat.py#L852-L860), _chat_owned, _execute_chat | chat/router.py → chat/service.py |
| How is an agent built and run? | [harness.py](../../api/agent_platform/harness.py), [runtime.py](../../api/agent_platform/runtime.py) | harness/engine.py, harness/builder.py |
| What tools are available, and how are they invoked? | [capability_hub.py](../../api/agent_platform/capability_hub.py), [harness.py](../../api/agent_platform/harness.py), [mcp_broker.py](../../api/agent_platform/mcp_broker.py) | tools/registry.py, tools/executor.py |
| What model is selected? | [adaptive_routing.py](../../api/agent_platform/adaptive_routing.py), [runtime.py](../../api/agent_platform/runtime.py), [provider_gateway.py](../../api/provider_gateway.py) | models/routing.py, models/gateway.py |
| How do triggers and workflows run? | [native_workflows.py](../../api/agent_platform/native_workflows.py), [worker.py](../../api/agent_platform/worker.py), [hatchet_cron.py](../../api/agent_platform/hatchet_cron.py), [hatchet_library_events.py](../../api/agent_platform/hatchet_library_events.py) | workflows/service.py, workflows/worker.py, workflows/triggers/ |
| Where is actual deployment composed? | [main.py](../../api/main.py), API Dockerfiles, worker entrypoint | main.py → core/application.py |

## 2. Evidence and limitations

The tracked tree at the baseline was enumerated: 93 Python implementation modules under agent_platform, 30 under identity, five personal_core modules, seven other top-level Python modules and 128 API test Python files. The migration matrix below covers all 93 agent_platform and 30 identity modules by exact path; this is a proposed ownership inventory, not proof all modules are active. Key source and existing inventories, Dockerfiles and CI were inspected. A full AST dependency graph, dynamic imports, external consumers, all test fixtures, active flags and deployed SHAs still need checkout-based verification. No claim that every source function has been individually reviewed. The existing FILE_INDEX is the authoritative tracked-file list. Do not infer inactivity from a name, comment, feature gate or absence of a static import.

Observed pain points: first_party_chat.py (2,079 lines) mixes identity, chat, projects, preferences, memory, workflow proposals, streaming, checkpointing, notifications and computer admission. harness.py (938 lines) builds the graph, embeds prompt and specialist configuration, selects capabilities and applies recovery middleware. runtime.py (605 lines) covers model creation, runtime lifecycle and result evidence. main.py (1,135 lines) combines composition, service authorization, admin and private gateway dispatch. Voice imports private chat functions. Worker registration and CI depend on existing module paths. A folder rename alone cannot resolve these dependencies.

## 3. Target layout

```text
api/
  main.py                  # compatibility ASGI entry point: main:app
  core/                    # settings, app factory, lifecycle, named DB factories
  auth/                    # authenticate callers, sessions, OAuth issuer, recovery
  users/                   # profile, preferences, user context
  permissions/             # resource policy, typed authority, delegation contracts
  chat/                    # conversations, request ledger, streaming, history
  projects/                # owner-scoped organization of chats
  notifications/           # push subscriptions and delivery
  agents/                  # agent definitions, specialist configuration
  harness/                 # the single Deep Agents/LangGraph execution facade
  tools/                   # discovery, schemas, execution, validation, outcomes
  models/                  # routing, private inference gateway, provider adapters
  workflows/               # durable plans, dispatch, worker, cron/events
  integrations/            # MCP and Operly adapters
  computer/                # isolated runner interface and quotas
  artifacts/               # files, rendering, binary storage, evidence
  media/                   # media generation policy and tools
  memory/                  # memory consent, retrieval, persistence
  voice/                   # transports and speech adapters
  billing/                 # spend reservations and usage ledger
  observability/           # sanitized tracing and metrics
  admin/                   # separately authenticated administration
  entrypoints/             # separate service and staging composition as necessary
  verification/            # canaries/evals only where still operationally needed
  tests/                   # domains mirrored, integration and architecture suites
  agent_platform/          # temporary old-import adapters, not duplicate implementations
  identity/                # temporary old-import and migration-path adapters
  personal_core/           # separately deployed compatibility surface pending audit
```

Avoid empty layers and unnecessary facade chains. Each domain has a short README, explicit exports, schemas where needed, service and repository only when responsibilities warrant them. Public HTTP routers are thin. Public interfaces accept typed trusted authority; no raw client-provided owner or credentials forwarded to the model. DB ownership is logical, not an instruction to combine or split databases. Existing migration files retain paths, order, checksums and manual execution policy until operators approve any relocation.

## 4. Target dependency rules and public contracts

Composition (core/application) may import routers and adapters; domains never import application composition. Auth resolves identities, permissions owns resource/delegation policy, business tenancy remains with Operly. Chat owns the turn and conversation; it calls harness, not vice versa. Workflows own scheduling, triggers and durable state and call the same harness for model phases; deterministic chains need not invoke a model. Harness consumes model/tool/authority ports; integrations and capability adapters bind them at composition time. No dependency from models or tools into chat routes; no tool imports an HTTP request handler. Keep models gateway transport separate from actual tool execution. A new dependency cycle requires redesign, not an import-time workaround. Maintain provider-neutral contracts without duplicating upstream frameworks.

Proposed interfaces (not implemented):
- auth/dependencies.py: `CurrentUser = Annotated[UserPrincipal, Depends(require_user)]`; separate read and state-changing auth dependencies where needed; preserve original origin, CSRF, rollout/production gates, active account checks and HTTP semantics. Distinguish user, service and delegated principals, not interchangeable bearer credentials. Minimal subject-first principal, lazy profile; no passwords/tokens.
- permissions/service.py: `authorize(principal, action, resource)`, `validate_delegation(grant, action)`; retain live downstream checks and exact approval semantics. Never widen scopes to standardize APIs.
- chat/service.py: `send_turn(request, principal, event_sink)`; retain complete ChatInput, request IDs, attachments, modality, selection, budgets, stream events and error/cancellation semantics.
- harness/engine.py: `run(objective, context, capabilities, event_sink)`; the context is server-constructed, typed, and excludes raw credentials from checkpoint/model serialization. Existing Deep Agents and LangGraph implement execution; no alternate agent framework.
- tools/registry.py + executor.py: describe and bind authorized candidates, validate arguments, invoke existing adapters, record typed outcome and evidence. Do not cache grants across runs; discovery is not execution consent. Preserve provider limits and approval requirements.
- workflows/service.py: submit validated plan, cancel, inspect receipts; scheduler adapter uses Hatchet, worker retains task names and persisted payload schema. Revocation, original session authority or exact delegated grant, retries, claims and budgets remain live.
- models/gateway.py: metered, scoped provider transport and validation only. Not a tool executor.

### Current authentication flow (browser/native first-party session)

Login proves password or provider identity → create_browser_session → opaque Secure/HttpOnly cookie → _owner checks route gates, Origin for mutation and CSRF → resolve_browser_session joins identity_browser_sessions/identity_accounts, checks expiry/revocation/status/source_active → server-resolved subject → owner-filtered conversation queries and tool grants. Invalid session is rejected. The separate service and OIDC surfaces have different trust contracts. This is not Django request.user today. Consolidate without replacing the existing session format or forcing re-login.

### Current chat/harness flow

POST /v2/personal/chat (or stream) → _owner → _chat_owned → request ledger/owner-scoped conversation → _execute_chat → trusted capability binding/model routing → Deep Agents/LangGraph/checkpoint execution → evidence/result/stream. No inference from tool output may grant new authority. Separate transport/ledger and domain capability composition from graph execution. Preserve event names, exact-turn recovery, cancellation, uncertain side-effect handling and evidence.

### Current durable flow

Trusted workflow registration → plan validation, authority and spend admission → PostgreSQL state and claim → Hatchet trigger/worker → authenticated internal wake → revalidation and execution → durable receipts and original-conversation projection. Preserve one-shot vs finite cron vs event semantics and legacy pending jobs; do not silently change behavior or re-register work.

## 5. Exact agent_platform ownership map

Every current Python module appears once below, by its primary proposed destination. Some modules need surgical splitting; a listed destination does not assert every function belongs there or that the file is deployed. Verification/canary modules may still be worker entrypoints and must not be moved prematurely.

### `harness/`

Canonical execution facade; Deep Agents/LangGraph only.

- [`harness.py`](../../api/agent_platform/harness.py)
- [`runtime.py`](../../api/agent_platform/runtime.py)
- [`orchestration.py`](../../api/agent_platform/orchestration.py)
- [`execution_contract.py`](../../api/agent_platform/execution_contract.py)
- [`progress_guard.py`](../../api/agent_platform/progress_guard.py)

### `agents/`

Agent definitions/specifications; extract from harness, not a new runtime.

- Extract definitions from the existing harness only after its graph construction contract is characterized.

### `tools/`

Request-scoped tool selection, typed outcomes and native capabilities.

- [`capability_hub.py`](../../api/agent_platform/capability_hub.py)
- [`tool_outcomes.py`](../../api/agent_platform/tool_outcomes.py)
- [`tool_relevance.py`](../../api/agent_platform/tool_relevance.py)
- [`web_research.py`](../../api/agent_platform/web_research.py)
- [`file_skills.py`](../../api/agent_platform/file_skills.py)
- [`local_tools.py`](../../api/agent_platform/local_tools.py)

### `models/`

Model gateway policy, request validation and provider adapters.

- [`adaptive_routing.py`](../../api/agent_platform/adaptive_routing.py)
- [`decision_routing.py`](../../api/agent_platform/decision_routing.py)
- [`model_capabilities.py`](../../api/agent_platform/model_capabilities.py)
- [`gateway_protocol.py`](../../api/agent_platform/gateway_protocol.py)
- [`gateway_stream.py`](../../api/agent_platform/gateway_stream.py)
- [`provider_pacing.py`](../../api/agent_platform/provider_pacing.py)

### `chat/`

HTTP/chat lifecycle, conversation data, history import and workflow receipts projection.

- [`first_party_chat.py`](../../api/agent_platform/first_party_chat.py)
- [`personal_history_http.py`](../../api/agent_platform/personal_history_http.py)
- [`personal_history_import.py`](../../api/agent_platform/personal_history_import.py)
- [`workflow_conversation.py`](../../api/agent_platform/workflow_conversation.py)

### `workflows/`

Hatchet registration, execution, trigger and deterministic chains; keep persisted contracts.

- [`jobs.py`](../../api/agent_platform/jobs.py)
- [`worker.py`](../../api/agent_platform/worker.py)
- [`native_workflows.py`](../../api/agent_platform/native_workflows.py)
- [`hatchet_cron.py`](../../api/agent_platform/hatchet_cron.py)
- [`hatchet_library_events.py`](../../api/agent_platform/hatchet_library_events.py)
- [`event_registry.py`](../../api/agent_platform/event_registry.py)
- [`workflow_chains.py`](../../api/agent_platform/workflow_chains.py)
- [`persistent_graph.py`](../../api/agent_platform/persistent_graph.py)
- [`personal_wake.py`](../../api/agent_platform/personal_wake.py)
- [`personal_goal_tools.py`](../../api/agent_platform/personal_goal_tools.py)
- [`monitor.py`](../../api/agent_platform/monitor.py)
- [`local_monitor.py`](../../api/agent_platform/local_monitor.py)
- [`local_monitor_cli.py`](../../api/agent_platform/local_monitor_cli.py)

### `integrations/mcp/`

MCP host, protocol, broker, user connections and connector-specific approvals/grants.

- [`mcp_adapter.py`](../../api/agent_platform/mcp_adapter.py)
- [`mcp_broker.py`](../../api/agent_platform/mcp_broker.py)
- [`mcp_host.py`](../../api/agent_platform/mcp_host.py)
- [`mcp_connections.py`](../../api/agent_platform/mcp_connections.py)
- [`mcp_connection_http.py`](../../api/agent_platform/mcp_connection_http.py)
- [`mcp_managed_catalog.py`](../../api/agent_platform/mcp_managed_catalog.py)
- [`mcp_interactive.py`](../../api/agent_platform/mcp_interactive.py)
- [`mcp_actions.py`](../../api/agent_platform/mcp_actions.py)
- [`mcp_durable_grants.py`](../../api/agent_platform/mcp_durable_grants.py)

### `integrations/operly/`

External delegated Personal/business boundaries; preserve existing caller trust.

- [`operly_broker.py`](../../api/agent_platform/operly_broker.py)
- [`operly_mcp_client.py`](../../api/agent_platform/operly_mcp_client.py)
- [`operly_readonly_tools.py`](../../api/agent_platform/operly_readonly_tools.py)
- [`operly_workflow_dispatch.py`](../../api/agent_platform/operly_workflow_dispatch.py)
- [`personal_bridge.py`](../../api/agent_platform/personal_bridge.py)
- [`workspace_bridge.py`](../../api/agent_platform/workspace_bridge.py)

### `computer/`

Isolated transport, admissions, resource grants and native execution.

- [`computer.py`](../../api/agent_platform/computer.py)
- [`computer_admission.py`](../../api/agent_platform/computer_admission.py)
- [`computer_artifacts.py`](../../api/agent_platform/computer_artifacts.py)
- [`computer_capabilities.py`](../../api/agent_platform/computer_capabilities.py)
- [`computer_run.py`](../../api/agent_platform/computer_run.py)

### `artifacts/`

Owner-scoped library, format rendering, binary storage and evidence.

- [`artifacts.py`](../../api/agent_platform/artifacts.py)
- [`artifact_http.py`](../../api/agent_platform/artifact_http.py)
- [`artifact_formats.py`](../../api/agent_platform/artifact_formats.py)
- [`artifact_object_store.py`](../../api/agent_platform/artifact_object_store.py)
- [`artifact_evidence.py`](../../api/agent_platform/artifact_evidence.py)

### `media/`

Media capability binding and policy.

- [`media_policy.py`](../../api/agent_platform/media_policy.py)
- [`media_tools.py`](../../api/agent_platform/media_tools.py)

### `memory/`

Native memory and optional consented Mem0 integration.

- [`memory.py`](../../api/agent_platform/memory.py)

### `users/`

Profile presentation, preferences and authorized context projection.

- [`product_appearance.py`](../../api/agent_platform/product_appearance.py)
- [`user_context.py`](../../api/agent_platform/user_context.py)

### `voice/`

Voice adapters and presentation; execute through chat/harness facade.

- [`first_party_voice.py`](../../api/agent_platform/first_party_voice.py)
- [`modular_voice.py`](../../api/agent_platform/modular_voice.py)
- [`openrouter_voice.py`](../../api/agent_platform/openrouter_voice.py)
- [`voice_presentation.py`](../../api/agent_platform/voice_presentation.py)

### `billing/`

Budget reservations, provider-cap checks and settlement.

- [`budget_reservations.py`](../../api/agent_platform/budget_reservations.py)
- [`gateway_parent_budget.py`](../../api/agent_platform/gateway_parent_budget.py)
- [`key_budget.py`](../../api/agent_platform/key_budget.py)
- [`openrouter_spend_guard.py`](../../api/agent_platform/openrouter_spend_guard.py)

### `observability/`

Redacted run and inference telemetry.

- [`inference_telemetry.py`](../../api/agent_platform/inference_telemetry.py)
- [`run_telemetry.py`](../../api/agent_platform/run_telemetry.py)
- [`delegation_trace.py`](../../api/agent_platform/delegation_trace.py)

### `admin/`

Operator monitoring surface, distinct auth.

- [`monitor_admin.py`](../../api/agent_platform/monitor_admin.py)

### `entrypoints/`

Internal service-only agent router; preserve route and auth.

- [`router.py`](../../api/agent_platform/router.py)

### `verification/`

Evaluation and canary modules: candidate relocation only after worker/CLI/CI reference audit.

- [`business_canary.py`](../../api/agent_platform/business_canary.py)
- [`business_canary_cli.py`](../../api/agent_platform/business_canary_cli.py)
- [`eval_runner.py`](../../api/agent_platform/eval_runner.py)
- [`evaluation.py`](../../api/agent_platform/evaluation.py)
- [`frontier_batch.py`](../../api/agent_platform/frontier_batch.py)
- [`frontier_stress.py`](../../api/agent_platform/frontier_stress.py)
- [`live_operly_mcp_smoke.py`](../../api/agent_platform/live_operly_mcp_smoke.py)
- [`live_platform_tool_smoke.py`](../../api/agent_platform/live_platform_tool_smoke.py)
- [`native_canary.py`](../../api/agent_platform/native_canary.py)
- [`ops_benchmark.py`](../../api/agent_platform/ops_benchmark.py)
- [`paid_tool_smoke.py`](../../api/agent_platform/paid_tool_smoke.py)
- [`persistent_tool_canary.py`](../../api/agent_platform/persistent_tool_canary.py)
- [`scientific_oracles.py`](../../api/agent_platform/scientific_oracles.py)
- [`staging_smokes.py`](../../api/agent_platform/staging_smokes.py)
- [`synthetic_business_cron.py`](../../api/agent_platform/synthetic_business_cron.py)

### `compatibility/`

Keep existing package import facade until all references retire.

- [`__init__.py`](../../api/agent_platform/__init__.py)


## 6. Exact identity ownership map

Keep identity as its own bounded domain. Separate operator-only migration and recovery from online auth. All schema_*.sql, source_*_manual.sql, provider UI assets, password corpus, migration metadata and existing docs remain at their existing paths until their references and operational contracts are audited.

### `auth/`

Sessions, passwords, browser provider sign-in, OAuth/OIDC and issuer HTTP.

- [`browser_authorize.py`](../../api/identity/browser_authorize.py)
- [`consent.py`](../../api/identity/consent.py)
- [`exchange.py`](../../api/identity/exchange.py)
- [`grants.py`](../../api/identity/grants.py)
- [`http_bridge.py`](../../api/identity/http_bridge.py)
- [`login_http.py`](../../api/identity/login_http.py)
- [`mobile_provider.py`](../../api/identity/mobile_provider.py)
- [`password_login.py`](../../api/identity/password_login.py)
- [`passwords.py`](../../api/identity/passwords.py)
- [`provider_challenges.py`](../../api/identity/provider_challenges.py)
- [`provider_http.py`](../../api/identity/provider_http.py)
- [`providers.py`](../../api/identity/providers.py)
- [`refresh.py`](../../api/identity/refresh.py)
- [`router.py`](../../api/identity/router.py)
- [`sessions.py`](../../api/identity/sessions.py)
- [`tokens.py`](../../api/identity/tokens.py)

### `auth/recovery/`

Account proof and recovery; preserve approval boundaries.

- [`active_recovery_http.py`](../../api/identity/active_recovery_http.py)
- [`native_recovery_http.py`](../../api/identity/native_recovery_http.py)
- [`native_signup.py`](../../api/identity/native_signup.py)
- [`pending_proof_http.py`](../../api/identity/pending_proof_http.py)
- [`pending_proofs.py`](../../api/identity/pending_proofs.py)
- [`relying_party_status.py`](../../api/identity/relying_party_status.py)

### `auth/migrations/`

Offline operator-only migration and reconciliation; do not expose to runtime or agent.

- [`importer.py`](../../api/identity/importer.py)
- [`offline_transfer.py`](../../api/identity/offline_transfer.py)
- [`pending_reconciliation.py`](../../api/identity/pending_reconciliation.py)
- [`production_import.py`](../../api/identity/production_import.py)
- [`reconciliation.py`](../../api/identity/reconciliation.py)
- [`recovery_delta.py`](../../api/identity/recovery_delta.py)

### `users/`

Profile image projection.

- [`profile_avatar.py`](../../api/identity/profile_avatar.py)

### `compatibility/`

Package initializer.

- [`__init__.py`](../../api/identity/__init__.py)


## 7. Remaining API entrypoints and non-Python files

| Existing path | Proposed treatment |
| --- | --- |
| api/main.py | Thin ASGI compatibility root; split lifecycle, router composition, gateway and admin only after route snapshots. Catch-all route registration order matters. |
| api/provider_gateway.py | models/provider_gateway.py; preserve metering, allowlists and caller isolation. |
| api/usage_ledger.py | billing/ledger.py; retain append-only records and unknown-cost treatment. |
| api/observability.py | observability/telemetry.py; avoid module/package shadowing during transition. |
| api/voice_worker.py | voice/worker.py; preserve CLI and image import/asset contracts. |
| api/staging_app.py | entrypoints/staging.py; preserve isolated staging gates and assets staging.css/js/ui.html. |
| api/personal_core/{__init__,app,budget,identity,models}.py | Separate compatibility API, OIDC access-token verification and budget path; audit external clients and deployment before consolidation; not interchangeable with browser auth. |
| api/server.mjs, inference.mjs, package.json | Node legacy inference surface; keep pending consumer and deployment audit. |
| api/agent_platform/migrations/*.sql | Preserve exact existing ordered/manual scripts; assign logical table ownership in DB inventory. |
| api/agent_platform/{benchmarks,evals,reports}/, *.md, luna_benchmark.env.sh | Preserve historical evidence and benchmark fixtures, eventually relocate only after consumer review. |
| api/requirements*.txt | Preserve per-image dependency boundaries; validate imports and builds before adjusting. |
| api/tests/ | Preserve all tests and fixtures; organize by domain after behavior parity. |
| api/Dockerfile | main:app, Python 3.12; preserve image and ASGI path. |
| api/Dockerfile.personal | personal_core.app:app; explicit COPY list and independent dependencies. |
| api/Dockerfile.voice | voice_worker.py and agent_platform/voice_presentation.py explicit COPY and download/start commands. |
| api/Dockerfile.staging | staging_app:app; isolated staging. |
| api/Dockerfile.business-canary | python -m agent_platform.synthetic_business_cron; do not remove CLI. |

The main Hatchet entry is python -m agent_platform.worker; it conditionally registers many task families. Preserve task names, worker slots/config, wake endpoints and outstanding job compatibility. CI .github/workflows/dragonzpyder-api.yml imports specific module paths and runs named tests, as do mcp-connections and other jobs; inventory all workflow YAML and external deployment commands before moving. Frontend/web and Android are consumers, not part of the code move. Check web reverse proxy, API URLs, auth cookies and streaming event contracts.

## 8. Split the two largest mixed entrypoints

| Current symbol or responsibility | Destination / rule |
| --- | --- |
| first_party_chat._owner, _identity_db use | auth dependencies and named identity database; separate chat feature readiness from auth without altering denial behavior |
| _conversation_db | core/database.py (named conversation factory, not a shared privileged connection) |
| ChatInput, _fingerprint, ExecutionProgress, ledger status/cancel | chat/schemas.py, chat/requests.py, chat/streaming.py |
| _require_conversation, conversations, messages, history evidence | chat/repository.py and chat/history.py |
| memory routes, appearance, projects, computer allocations | respective domain routers, unchanged URL prefixes |
| goals, workflow drafts and confirmation | workflows/router.py and workflows/proposals.py |
| _chat_owned | chat/service.py: request lifecycle and turn ownership |
| _stream_agent, _invoke_cancellable, _run_checkpointed_turn | harness execution/event/checkpoint primitives; chat owns transport and ledger |
| _execute_chat | split only after tracing every grant, budget, readiness gate and result shape: composition binds capabilities, harness executes, chat projects results |
| push routes and publish_workflow_push | notifications/router.py and delivery.py |
| harness.workflow_engine_guide, model_capability_selector | tools/discovery.py and workflows guide contract; preserve exact model-facing schemas and gateway tool cap |
| harness.specialist_specs, prompts | agents/specs.py and harness/prompts.py |
| harness.build_frontier_agent | harness/builder.py |
| harness retry/compaction and progress guards | harness/middleware/ or a single policies.py where sufficient |
| runtime.AgentRuntime, build_agent, result evidence | harness/engine.py, builder.py, results.py; model_client/configured_model to models |
| main.lifespan, app.include_router | core/application.py and lifecycle.py |
| main.caller_identity/admin_authorized | auth/service principals and admin auth, not shared browser principal |
| main private inference catch-all | models/router.py, preserve match order, headers and error contract |
| main admin aggregates | admin/router.py and service.py |

## 9. Migration sequence and gates

P0 plan / characterize (this document; remaining implementation work):
1. Checkout pinned baseline, generate existing source index; run documentation checker. Build AST import/symbol/route map with relative imports and dynamic import candidates; compare against Docker, CI, worker names, CLI scripts, external callers and deployed configuration. Record SCC cycles and ownership. Save OpenAPI and route-order manifest including hidden routes, request/response, cookies, streaming and side effects. Inventory table/DB-role ownership and all migrations without applying them. Record baseline test results and failures; never conceal failures.
2. Establish compatibility tests and approved dependency direction; protect existing production. Test old and new imports, identity/session and CSRF, service bearer versus user cookie, cross-user access, resource grants, existing workflow recovery and exact response shapes. New architecture assertions start scoped to migrated code to avoid breaking unrelated legacy.
3. Extract core and auth facade first. Move actual implementations in small PRs; old symbols re-export the same function or thin adapter. Preserve monkeypatch seams until tests migrate; no duplicated auth logic. Add typed principals and protected router dependencies incrementally with denial-parity tests. Keep identity migration/recovery and service bearer domains distinct.
4. Extract chat ancillary domains (memory, users, projects, notifications, computer allocation view), then conversation persistence/request ledger and streaming. Keep endpoint paths and response semantics. Split main composition/admin/gateway without changing catch-all order.
5. Extract model, tool and harness contracts with shared composition and a single execution facade. Keep existing prompts, limits, tool schema and order, checkpoints, model routes, budgets, streaming, retries and exact-turn evidence. First move pure helpers; then orchestrator. Avoid paid inference for structural tests.
6. Move workflow and integrations only after foreground parity. Preserve task names, worker registration, state/payload schema and grant semantics; test restart, cancellation, duplicate triggers, revoked authority, failure and conversation callback. Existing scheduled work must still run.
7. Move computer, artifacts, media, voice, billing and telemetry as dependencies become stable. Verify sandbox isolation, scoped grants, encrypted artifacts, storage and accounting. Rebuild every affected image and validate separate startup commands.
8. Retire shims and candidate obsolete code only after zero static/dynamic/CI/deployment references, confirmed no pending jobs and explicit operator review. No destructive database changes. Archive historical reports rather than deleting evidence.

Each PR: narrow scope, path-specific change record + maintained file inventory and domain READMEs, unit/integration/contract tests, import checks, image build as relevant, rollback instructions and separate evidence of source vs CI vs deployment. No automatic merges, deployments, credential rotations, new permissions, paid tests or feature toggles based on this plan.

## 10. Documentation standard (human first)

Each domain README must answer: purpose and non-goals; public interface and usage example; request/worker entrypoints; lifecycle diagram; authoritative files and key symbols; inbound/outbound dependencies; DB tables and storage owner; authentication, grants and trust boundary; config names and safe defaults (no secrets); retries, cancellation and failure semantics; tests and how to run them; current limitations; last reviewed source SHA and deployment evidence (if any). Each public function/class has types and a meaningful docstring explaining contract, errors, and security where relevant. Keep one concise architecture summary and link to detail; do not write a second stale codebase in prose. Generate symbols/imports/routes from code with existing scripts and extend with dependency/route snapshots. Keep manual decisions as ADRs, not hidden in change logs.

## 11. Acceptance and rollback

- Same public and internal endpoints (including hidden routes), response/stream/receipt contracts, caller trust and CSRF behavior.
- Existing login cookies, identities, conversations, files, checkpoints, workflows, budgets and approvals remain usable; no duplicate state or widened grants.
- Existing tests, isolated DB integration and new cross-owner/authority/architecture tests pass or explicitly documented baseline issues are resolved before cutover.
- Each relevant Docker image builds; gateway, worker, voice, staging and personal entrypoints import and start under original settings; no live costs without approval.
- No duplicate implementation behind old and new imports; dependency direction checked automatically.
- A maintainer can find auth resolution, harness run, tool invocation, and workflow dispatch within two navigation steps from CODEBASE.md.
- Rollback by reverting small source-only PRs and deploying previously verified image SHA if later explicitly authorized. Keep shims and schema compatibility throughout; never replay uncertain side effects. Live acceptance is separate from structural refactor verification.

## 12. First implementation PR

After planning approval, start with a source-derived dependency/entrypoint inventory and contract snapshots, then central authentication facade behind existing route behavior. Do not perform a repository-wide move in one PR. Open questions to resolve from source/operations: actual deployment and feature flags, dynamic imports/monkeypatching, external personal_core/Node consumers, outstanding Hatchet jobs, table role ownership, and baseline test failures. No additional user input is needed for the static inventory or design; operational approval is needed before production actions.
