# DragonZpyder — codebase navigation

## Minimal Personal boundaries

[Personal dependencies](api/agent_platform/personal_dependencies.py) own the surface gate, trusted browser owner and scoped conversation DB helpers. [Workspace state](api/agent_platform/workspace_state.py) owns projects, applications, extension manifests, layouts and revisioned dataset models/storage/tools without importing chat or registering routes. [Workspace HTTP](api/agent_platform/workspace_http.py) adapts the 39 original routes; the API composition root mounts it independently in the original Personal namespace. Workflow providers use state directly; they need not load request execution or HTTP adapters. See [the flow](docs/codebase/IMPLEMENTATION.md#personal-workspace-boundaries).

[Lean Computer startup and bounded native document dispatch](docs/codebase/IMPLEMENTATION.md#lean-computer-startup-and-bounded-native-document-dispatch) splits image package qualification from the recurring live isolation probe and makes bounded native document output available on explicit requests.

The [low-cost publication and voice admission policy](docs/codebase/IMPLEMENTATION.md#low-cost-text-publication-and-voice-admission) routes explicit standalone UTF-8 file requests to the existing native artifact service without requiring a cold Computer; production voice daily starts are uncapped by default while concurrency and provider accounting remain.

See [operational telemetry and incident evidence](docs/codebase/IMPLEMENTATION.md#operational-telemetry-and-incident-evidence) for resource snapshots, writer health, DAG attempts and voice checkpoint limitations.

The [foreground lifecycle](docs/codebase/IMPLEMENTATION.md#foreground-request-lifecycle-telemetry) adds early API and browser delivery checkpoints to the existing structured request inspector without another logging system.

## Personal Computer harness

[Computer HTTP](api/agent_platform/computer_http.py) owns the six explicit Computer console/preview routes and their shared single-dispatch admission and cleanup. [Personal status](api/agent_platform/personal_status.py) projects non-authorizing rollout readiness independently of chat. The API composition root mounts the chat, workspace and Computer routers directly.

The [reduced Personal text profile](docs/codebase/IMPLEMENTATION.md#reduced-first-party-text-harness) maps Deep Agents file tools to the same authorized workspace used by Python, shell, and file transfer. It is selectable independently of the existing capability-rich profile. Its unified `mcp(operation, arguments)` primitive wraps existing authorized broker operations. Its independently gated `web_search` and `web_fetch` primitives use the existing scoped source reader, without widening the Computer network or specialist tool set.

## Canonical browser request authentication

Start with [api/auth/README.md](api/auth/README.md). The shared browser principal resolver preserves the existing chat compatibility adapter. Service, OIDC and delegated authority remain distinct.

**Read this alongside, not instead of, [README.md](README.md) and [AGENTS.md](AGENTS.md).** The product goal and [canonical V4 architecture](docs/universal-harness-v4.md) remain authoritative and unchanged. This is an implementation/navigation companion, not a new specification or deployment claim.

Baseline: [develop at d38aa819af86](https://github.com/AaryanK/DragonZpyder/tree/d38aa819af869c3b4f5d979939441b711324d3e5).

## Workflow engine: model-facing capability guide

Native HTTP observations now derive from eligible mounted route templates through [native_api_events.py](api/agent_platform/native_api_events.py), the canonical authenticated subject and the existing conditional event outbox. The single workflow primitive discovers both HTTP observations and reviewed semantic events using derived titles/categories, plain-language ranked search and exact identifiers; discovery returns server-calculated matched counts. HTTP success is not a background-operation receipt; no production or database throughput qualification yet.

The reduced Personal text profile now exposes one [workflow primitive](api/agent_platform/workflow_primitive.py) with discovery, registration, exact confirmation and existing owner-scoped controls. It reuses Hatchet and the reviewed capability registry; [state observations](api/agent_platform/workflow_state.py) and conditional chains support cron polling with durable observation deduplication; native subscriptions support repeated events without a fixed count or expiry. Exact reviewed persistent trigger grants survive normal browser-session expiration but not revocation, cancellation or account disablement. Immediate real cron runs use the same runtime and owner-scoped admission. Trigger management is paginated; execution quotas remain. Source increment; live qualification pending.

See [the workflow capability and execution guide](docs/codebase/IMPLEMENTATION.md#model-led-workflow-capability-guide) for the concise model contract, current execution modes and limitations, source links, examples, and the review-branch separation of model-led selection from backend execution authorization. The runtime guide and selector in [harness.py](api/agent_platform/harness.py) reveal authorized candidate schemas on demand; they are not scheduling grants. [First-party chat](api/agent_platform/first_party_chat.py) handles exact proposal confirmation, while the existing engine admits budgets at registration.

## Latest engineering findings

See [2026-12-03 findings and capability-layer roadmap](docs/codebase/LATEST_FINDINGS.md) for the current test evidence, blockers and prioritized next work. This is an assessment, not a new architecture contract.

## Start with the smallest relevant context

1. Read the goal and mandatory guardrails in [AGENTS.md](AGENTS.md).
2. Find the relevant system and request path in [Implementation and execution flows](docs/codebase/IMPLEMENTATION.md).
3. Locate individual paths in [the tracked file inventory](docs/codebase/FILE_INDEX.md). It indexes every baseline tracked file and identifies reviewed vs path-only entries.
4. For source-derived folder and individual file pages, symbols, imports, routes and candidate references, run `python scripts/build_codebase_index.py --directory /tmp/dragonzpyder-codebase`. Start at `INDEX.md`. Use `--output /tmp/dragonzpyder-symbols.md` for one searchable file. This is static navigation, not behavioral verification. CI publishes the generated index and rejects missing or stale maintained inventory entries or directories without guides.
5. Read the specific function and its tests before editing. Check current PRs, source SHA and actual deployment evidence when relevant. Do not rely on historical reports for current rollout.

## Where to start

| Task | Entry point | Tests |
| --- | --- | --- |
| Personal chat, streaming, cancellation | [first_party_chat.py](api/agent_platform/first_party_chat.py) | [chat](api/tests/test_first_party_chat.py), [stream](api/tests/test_first_party_agent_stream.py), [request ledger](api/tests/test_first_party_request_ledger.py) |
| Foreground request lineage and exact checkpoints | [foreground_request_contract.py](api/agent_platform/foreground_request_contract.py), [foreground_recovery.py](api/agent_platform/foreground_recovery.py) | [request ledger](api/tests/test_first_party_request_ledger.py), [PostgreSQL ledger](api/tests/test_first_party_request_ledger_postgres.py) |
| Committed chat history / receipt projection | [chat_history_projection.py](api/agent_platform/chat_history_projection.py), authenticated messages route in [first_party_chat.py](api/agent_platform/first_party_chat.py) | [chat history](api/tests/test_first_party_chat.py), [ledger](api/tests/test_first_party_request_ledger.py) |
| Core agent and specialists | [harness.py](api/agent_platform/harness.py), [runtime.py](api/agent_platform/runtime.py), [harness_middleware.py](api/agent_platform/harness_middleware.py) | [harness](api/tests/test_harness_v2.py), [tool acceptance](api/tests/test_harness_tool_acceptance.py) |
| Computer allocation and receipts | [computer_run.py](api/agent_platform/computer_run.py), [computer_contract.py](api/agent_platform/computer_contract.py), [sandbox runner](apps/sandbox_runner/) | [readiness/contract](api/tests/test_computer_readiness.py), [runner](apps/sandbox_runner/namespace_backend.test.mjs) |
| Gateway service vs. browser identity | [auth/service.py](api/auth/service.py), [auth/dependencies.py](api/auth/dependencies.py), [main.py](api/main.py) | [gateway](api/tests/test_fastapi_gateway.py), [browser authentication](api/tests/test_identity_request_dependencies.py) |
| MCP and authorization | [mcp_broker.py](api/agent_platform/mcp_broker.py), [mcp_connections.py](api/agent_platform/mcp_connections.py) | [broker](api/tests/test_mcp_broker.py), [connections](api/tests/test_mcp_connections.py) |
| Jobs and scheduled objectives | [worker.py](api/agent_platform/worker.py), [native_workflows.py](api/agent_platform/native_workflows.py), [persistent_graph.py](api/agent_platform/persistent_graph.py) (history only) | [native workflow tests](api/tests/test_native_workflows_postgres.py), [historical graph tests](api/tests/test_persistent_graph.py) |
| Identity and login | [api/identity/](api/identity/README.md) | [password](api/tests/test_identity_password_login.py), [mobile](api/tests/test_identity_mobile_provider.py), [sessions](api/tests/test_identity_browser_sessions.py) |
| Frontend and browser routing | [web/main.py](web/main.py), [React source](web/frontend/src/README.md), [workspace controller](web/frontend/src/workspace-controller.js) | [native routing](web/frontend/tests/native-routing.spec.js), [native proxy](web/tests/test_native_first_party_proxy.py) |
| Model gateway and budgets | [api/main.py](api/main.py), [provider_gateway.py](api/provider_gateway.py) | [gateway](api/tests/test_fastapi_gateway.py), [budget](api/tests/test_budget_reservations.py) |
| Voice | [openrouter_voice.py](api/agent_platform/openrouter_voice.py), [VoiceOrb.jsx](web/frontend/src/VoiceOrb.jsx) | [API voice](api/tests/test_openrouter_voice.py), [browser voice](web/frontend/tests/voice-orb.spec.js) |
| Operly delegation | [workspace_bridge.py](api/agent_platform/workspace_bridge.py), [personal_bridge.py](api/agent_platform/personal_bridge.py) | [workspace](api/tests/test_workspace_bridge.py), [Personal MCP](api/tests/test_personal_mcp_bridge.py) |

## Keeping this useful

Every implementation change must update [path-specific change records](docs/codebase/CHANGES.md), file descriptions, and applicable directory/flow documentation in the same PR (see AGENTS.md). Regenerate the local symbol inventory after a checkout change. Prefer meaningful module docstrings and public interface documentation in future implementation PRs over comments that repeat obvious code. Record what is gated, what was tested and what is deployed separately. Never put credentials, personal data or live token values in docs.

### Frontend V2 and Android

See [web frontend V2](web/frontend/README.md) and [Android implementation and release requirements](android/README.md). The monogram source is [dz-mark.svg](web/frontend/src/dz-mark.svg); asset builders and the shell are described in the implementation guide. The Android source tree was added after the earlier documentation baseline; inventory reconciliation is path-based, not an assertion of behavioral review.

## Integrated harness candidate

See [model preflight](api/agent_platform/model_capabilities.py), [media tools](api/agent_platform/media_tools.py), [durable workflows](api/agent_platform/native_workflows.py), [artifact service](api/agent_platform/artifacts.py) and [scoped VM runner](apps/sandbox_runner/README.md). These are gated implementation paths, not deployment evidence.

The scoped sandbox runner's optional shared PostgreSQL coordination lives in [coordination.mjs](apps/sandbox_runner/coordination.mjs). See its [rollout contract](apps/sandbox_runner/README.md) before changing replica count.

## V4 presentation shell
[`LuminousShell.jsx`](web/frontend/src/LuminousShell.jsx) is the presentation-only shell and welcome component; [`PersonalTemplate.jsx`](web/frontend/src/PersonalTemplate.jsx) remains the live controller adapter. See the [frontend guide](web/frontend/src/README.md). V4 is now the normal server/hydration shell; see [first-paint and legacy retirement boundaries](docs/codebase/IMPLEMENTATION.md#v4-shell-presentation-boundary-2026-12-05). This is not complete prototype parity.

### Web Surface tools
The canonical chat path and capability hub bind `surface_web_describe` for Web text requests. See [Web renderer](web/frontend/src/GenerativeUI.jsx) and [frontend guide](web/frontend/src/README.md). No new runtime or permission.

Web Surface discovery is selected by explicit client context, not the shared proxy path. Public execution status uses additive server outcome and operation labels; see the existing implementation and frontend guides.

## Research desk workspace composer (candidate)
See [implementation flow](docs/codebase/IMPLEMENTATION.md#research-desk-workspace-composer-candidate), [WorkspaceDesk](web/frontend/src/WorkspaceDesk.jsx), [typed layout](web/frontend/src/workspace-layout.js) and [first-party project API](api/agent_platform/first_party_chat.py). Presentation only; no release claim.

## Product-neutral runtime (design review)

See [the product-neutral runtime proposal](docs/product-neutral-runtime-design.md) for the proposed V4 refinement, shared capability/admission contracts, provider and surface boundaries, durable graph and telemetry migration, and release gates. The canonical V4 contract remains authoritative; the proposal does not change the runtime.


### Reviewed memory and project management

Personal Projects now exposes an owner-scoped deletion impact preview. The DELETE endpoint requires a fresh preview digest and explicit confirm; retained chats and blocked dependencies are verified, with no unsafe legacy fallback.



### Frontend session diagnostics preview

See [browser session diagnostics](docs/frontend-session-diagnostics.md) for optional consent, bounded browser observations and audited admin/request drilldown. Not an execution receipt, session replay or deployed claim.

## Cross-service trace journal

With the existing structured-trace flag explicitly enabled, Web assigns edge and proxy identities, signs the private API parent, and asynchronously batches metadata into the API-owned journal. API ASGI captures arrival, response headers, first body and terminal send/disconnect; reviewed OTel spans correlate admission, inference, voice, MCP, research, storage, durable worker wake/scheduling, DAG and Computer operations. Worker batches use existing private worker auth; Computer evidence is a verified nonce-bound response receipt. Admin can query exact trace IDs and request-linked workflow goals. The seven-day journal is bounded and best-effort, not an audit ledger: queue loss, reboot, external provider internals, pre-edge network, and unconsented client events remain unknown. Enabling the journal records reviewed OTel spans without sampling; configured external export also receives those spans. No payload capture or tool authorization expansion. CI/live verification pending.
