# Latest engineering findings — 2026-12-03

Status: engineering assessment and prioritized next work, not a release or a claim of acceptance. Source baseline: [da472897](https://github.com/AaryanK/DragonZpyder/tree/da4728971913e2c1f764a13bb47e37332e7d8edd). The canonical [V4 contract](../universal-harness-v4.md) and [ownership boundaries](../platform-ownership.md) remain authoritative.

## Decision

Freeze GPT-6 Luna as the comparison baseline and retain the existing Deep Agents/LangChain/LangGraph harness, Hatchet, PostgreSQL, authenticated gateway and existing authorization boundaries. Rework the capability layer rather than replace the orchestration infrastructure. Do not conclude that Luna is universally reliable until matched complex-task benchmarks pass against reliable tools. No new runtime or paid experiment is authorized by this report.

## Evidence from recent testing

| Area | Observed evidence | Assessment |
| --- | --- | --- |
| Model | Small native model comparison: Luna completed 4/4 cases, mean 2.03 s, recorded provider cost $0.000834165. Earlier immediate workflow run: 8/8 completed cases passed ordered tool checks, all 40 recorded inference calls used Luna. | Promising controlled baseline; small samples are not universal model qualification. |
| Immediate workflows | Basic virtual-file write/read/edit, computation, publication and recovery chains passed earlier ordered-receipt checks. | Core composition works for bounded fixtures. |
| Persistent execution | Typed chain phases and tool discovery were added in [1ef8833](https://github.com/AaryanK/DragonZpyder/commit/1ef8833bce2daa1c8fa28ce6b98b3d69e672e1c8); API and documentation CI passed. Later live scheduling attempt reached discovery and schedule calls but outcome remained unconfirmed. | Source and CI evidence, not end-to-end durable acceptance. |
| Scheduling admission | Old absolute provider-key restriction was removed for production parent jobs while retaining finite nonresetting provider limits and atomic objective accounting. [da472897](https://github.com/AaryanK/DragonZpyder/commit/da4728971913e2c1f764a13bb47e37332e7d8edd) raises owner pending queue allowance from 2 to 100 and excludes fenced uncertain records. | Prior admission blocker was bypassed in a later test; exact cause of subsequent scheduling rejection was not established. Verify the new revision live. |
| Chat capability exposure | Ordinary chat required the per-message Allow scheduled work control; the acceptance lab explicitly enabled durable scheduling. A manual reminder test produced replies with no tool calls. | Scheduling discovery and consent UX need integration; actual autonomous reminder delivery remains unverified. |
| Research | Earlier research cases failed full evidence criteria, including source-grant failures. | Improve search/retrieval and evidence grants; do not equate snippets with verified source reads. |
| Files/computer | Complex synthetic inventory test stopped after 135 s: 12 reported calls, 9 returns, 3 failures (two file-skill calls and final Python call), no confirmed deliverables out of four. Agent-reported plan completion for cleaning and calculation was not independently verified. | Tool failure details, data validity and actual artifact quality are unknown. |
| Inference budget | A nearby production gateway rejection recorded $0.10 objective ceiling, $0.00926075 settled, zero held and zero unknown, reason ceiling_exceeded. Source uses UTF-8 byte count as conservative input-token upper bound. | Premature reservation rejection is plausible; the exact request correlation to the inventory test is not established. Do not remove actual spend protection. |

These are aggregate engineering observations, not raw user transcripts or production identifiers. Prior test counts refer to observed cases only; CI success does not imply live behavior.

## Current design direction

A model interprets the objective, discovers the available authorized tool contracts, and constructs a chain of operations based on expected output structures. Actual results (not anticipated contents) drive subsequent operations, conditional branches, recovery or verified termination. Known procedures should run deterministically; a scoped agent is invoked when unresolved reasoning, interpretation or adaptation is required. Hatchet provides durable dispatch and wake; LangGraph handles agent state; PostgreSQL stores authoritative state and receipts. Dormant tasks should not hold active compute resources. No additional scheduler.

The new workflow chain is a bounded implementation, not the complete target: up to twelve operations per deterministic phase and six phases; reviewed native tool contracts, result references, boolean conditions, explicit known read/pure failure continuation, and existing agent phases. General durable loops, in-chain waits, external event subscriptions, arbitrary MCP composition, parallel DAG execution and dynamic replanning remain future work. Do not promise notification delivery before a real receipt.

## Dependency-ordered implementation priorities

### P0 — Universal tool contract and registry
- Inventory every currently bound native capability and existing discovery mechanism. Define stable IDs, versions, input/output schemas, representative examples, typed failure categories, retry and idempotency semantics, side effects, permission scope, time/resource requirements and success evidence. Reuse LangChain tool schema and existing discovery/broker interfaces, not a second runtime.
- Provide actionable validation errors (invalid argument, allowed values, corrective action). File skills currently accept read/transform/generate/verify and use a generic error for invalid format/operation. Verify actual failed arguments before attributing a specific defect to the model.
- Apply a uniform receipt envelope and distinguish returned data, partial result, known rejection, approval required and uncertain effect. Unknown external effects must not be blindly replayed.
- Add bounded, redacted, authorization-scoped trace evidence: tool invocation identity, schema/version, safe input/output summaries, error category, timing, subsequent action, termination reason, actual model and metered usage. Do not store unrestricted secrets, private content or hidden model reasoning.

### P0 — Metering and computer reliability
- Investigate model-specific conservative token estimates, actual provider price ceilings, request size and output limits, context compaction and reconciliation. Calibrate bounds against measured provider receipts; maintain atomic reservations, finite budgets and fail-closed unknown accounting. Separate scheduled queue pressure from active compute and provider consumption.
- Verify real isolated workspace lifecycle, installed libraries, file transfer, execution time, cleanup and capacity recovery. Preserve permissions, network isolation, resource limits and restart fencing.
- Publish independently verified deliverables progressively, so a later PDF error does not discard earlier valid CSV outputs. Verify artifact bytes, parser/readback and objective-specific data invariants. Never count a todo flag as completion.

### P1 — Research and file intelligence
- Evaluate Ollama hosted web search/fetch as a provider adapter (official API, scoped credentials, rate limits and pricing to be verified); preserve existing safe URL grants, SSRF protections, source evidence and a fallback where supported. Do not require an Ollama language model.
- Replace superficial file instructions with reviewed versioned skills and executable procedures where appropriate. Cover CSV, XLSX, DOCX, PDF, PPTX and other supported formats; document supported schema/limitations, library availability, calculations, rendering and independent validation. Retain simple native artifact fast paths; use isolated computer for complex output.
- Verify real tool behavior and failure recovery separately before composing expensive integration cases.

### P2 — Durable composition and MCP
- Unify native deterministic operations, scoped agent calls, clock, wait, condition and event primitives through the shared contract. Persist state and dependency outputs, resume with renewed authority and explicit recovery/termination rules. Add safe bounded loops and controlled parallel dispatch only after acceptance.
- Make workflow discovery available in ordinary chat without redundant manual capability selection; preserve explicit user intent and appropriate authorization for unattended work. Verify durable scheduling and autonomous delivery separately.
- Extend the shared contract to dynamically discovered MCP tools using their actual input/output schemas where available, provider trust, exact account scopes and approval requirements. Unknown schemas/effect semantics must not imply deterministic retry safety or new permissions.

## Acceptance gates

1. Tool-level schema, success, malformed input, error recovery, revocation and retry/idempotency tests.
2. Real isolated execution with reproducible data and validated intermediate outputs; no hidden host access or credentials.
3. Grounded search/fetch with source-specific evidence and negative URL grant tests.
4. Real CSV/XLSX/PDF/DOCX/PPTX creation and independent parser/readback; semantic and visual quality checks where applicable.
5. Re-run the synthetic 500-product inventory objective: reproducible data, duplicate/invalid-price repairs, two independent calculations, four downloadable verified files, exact cross-file invariants. Measure completion, partial delivery, tool failures, latency and actual cost.
6. Real delayed workflow with deterministic tool chain and fresh agent phase only where needed, persisted dependency results, cancellation/restart/uncertainty tests, and separate autonomous notification evidence.
7. Run the same fixtures with the frozen Luna baseline and alternative models only after tool reliability is established. Report cost per verified success, not merely inference cost or tool-return counts.

## Source navigation

- [Harness](../../api/agent_platform/harness.py), [runtime](../../api/agent_platform/runtime.py), [tool outcome classification](../../api/agent_platform/tool_outcomes.py), [telemetry](../../api/agent_platform/run_telemetry.py)
- [File skills](../../api/agent_platform/file_skills.py), [artifacts](../../api/agent_platform/artifacts.py), [computer execution](../../api/agent_platform/computer_run.py), [computer artifacts](../../api/agent_platform/computer_artifacts.py)
- [Research](../../api/agent_platform/web_research.py), [budget gateway](../../api/agent_platform/gateway_parent_budget.py), [provider key policy](../../api/agent_platform/key_budget.py)
- [Native workflows](../../api/agent_platform/native_workflows.py), [typed chains](../../api/agent_platform/workflow_chains.py), [worker](../../api/agent_platform/worker.py), [managed MCP discovery](../../api/agent_platform/mcp_managed_catalog.py)
- [Chat capability wiring](../../api/agent_platform/first_party_chat.py), [client request controller](../../web/frontend/src/workspace-controller.js), [acceptance fixtures](../../web/frontend/src/workflow-fixtures.js), [admin lab](../../web/frontend/src/admin.jsx)

**Guiding principle:** stabilize intelligence, rebuild and verify capabilities, then benchmark complete objectives. Keep the canonical V4 trust and execution boundaries intact.
