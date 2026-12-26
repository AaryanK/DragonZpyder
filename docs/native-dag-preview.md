# Native workflow DAG preview and path to product-neutral execution

## What runs today in this change

Opt in to `execution_mode: "dag_v1"` on a finite native workflow. Apply the additive
`api/agent_platform/migrations/20261225_native_dag.sql` migration to the existing
conversation database before enabling `DRAGONZPYDER_NATIVE_DAG_ENABLED=1`.
No change to the legacy default `serial` mode, historical frozen plan digests,
existing Hatchet task names, grant APIs or external workflow records. Rolling
back the feature flag denies new DAG admission and blocks active DAG work at
the next authorization/validation checkpoint; never redirect a DAG to the serial cursor.
Keep the ledger when disabling; do not drop it or silently reinterpret old records.

This is intentionally an initial **pure deterministic** execution slice: the
reviewed `workflow_*` calculation/projection tools only, six nodes, twelve
steps per node. Chat proposes an exact reviewable plan; the user confirms it.
The existing authenticated API can submit an exact plan directly. The existing
workflow budget admission remains required, although these pure nodes perform
no inference or provider/user-data access and incur no metered-model costs.

One authenticated Hatchet wake claims up to two dependency-ready nodes and
executes them concurrently. PostgreSQL records per-node state, token, deadline,
attempt number and separate attempt history. An advisory transaction lock
serializes capacity admission across API processes (global four active leases,
owner two; existing deployment Hatchet slots may impose stricter limits).
No external call or computation holds the claim transaction open. Each
successful node commits its canonical immutable phase receipt and state in
one transaction; consumers receive only explicitly declared parent outputs.
Duplicate wakes cannot claim the same live attempt. Expired tokens cannot
write receipts. A timeout or expired attempt can retry at most once; retry is
safe here **only** because the allowlist has no durable side effect. Known
contract failures fail immediately. Cancellation fences all outstanding commits.
The existing Hatchet timed-wake and maintenance path resumes a lost wake,
without an extra scheduler or in-memory timer across requests.

The list/detail endpoint reports `durable_dag_preview_enabled` based on flags,
Hatchet configuration and database privileges (not a live health guarantee).
Detail adds `execution_mode` and `node_states[]` with phase ID, state, attempts,
due/start/end timestamps and bounded error code. Receipts expose answer,
chain output, successful tool/step names and acceptance evidence. Legacy
`completed_phases` counts successful nodes, not skipped or failed nodes.
`objective_verified` is always false: graph execution is not task quality proof.

## DAG semantics

Supply phases in a topological order. IDs must be unique; each `depends_on`
must reference a listed earlier phase, and each parent receipt is independently
verified. A fork runs both independent branches when capacity permits and a
join runs only after all declared parents completed. A typed `run_if` is
`{"phase_id":"test","path":[],"equals":true}`: the path is relative to a
direct parent's selected chain output and must statically select a reviewed
boolean shape. No executable expression or model evaluation of the predicate.
Example: parent compares two numbers with `workflow_compare` and returns
`["result","value"]`. A false predicate marks its branch skipped. Failed
parents block descendants, skipped parents skip descendants; unrelated branches
continue. Joins are all-success joins, not first-success or optional-input
joins. A conditionally skipped plan may reach a completed execution state with
fewer success receipts; acceptance verification stays false unless every node
has verified acceptance evidence. A failed or blocked node makes the graph
blocked when all other runnable nodes settle.

DAG waits use `wait_after_dependencies_seconds` (maximum seven days) from the
latest committed parent finishing time, and not the prior phase in the listed
order. Legacy `wait_after_previous_*;` retains the serial semantics, and is
rejected in the DAG mode. Initial relative/absolute start controls are unchanged.
Recurring/event DAG admission and external caller DAG routing are intentionally
not available in this preview.

## Next phases (not implemented)

- Define a provider-independent node executor contract: immutable input and
  capability contract fingerprints; effect class; attempt lease; bounded
  cancellation; result + independent effect evidence. Pure nodes are the first
  executor. All node types should reuse the scheduler and immutable receipt
  ledger; neither Hatchet nor the model should supply tenant/owner identity.
- Inference executor: reconstruct admitted scoped harness per node, stable
  parent goal budget, atomic per-node reservations against shared gateway
  budget, trace request/goal/node/attempt, independent checkpoint and objective
  verification. Persist model dispatch and reconcile before retry; inference
  can incur duplicate cost even without external effects. No blind retry.
- Computer executor: reserve owner/global sandbox capacity, distinct allocation
  and namespace per concurrently running node, immutable artifact manifests and
  verified storage readback. Define join merge policy; divergent workspace edits
  must be rejected or resolved explicitly rather than choosing last writer.
- MCP/provider executor: reconstruct least-privilege approved read/write scopes
  on every node invocation; require typed contracts and exact operation receipts.
  Authorization is a platform boundary, never model-supplied. Unknown effects
  stay uncertain and block descendants until provider-specific reconciliation;
  no reuse of pure lease-expiry replay policy. User approval may be a durable
  condition, not a failure.
- Broader graph semantics: explicitly typed branch alternatives, joins with
  skip-aware inputs, bounded dynamic fan-out, retries/backoff constrained by
  authority and effect kind, per-node queue fairness, cancellation/recovery
  with worker restarts and capacity waits. Version additions rather than
  redefining v1. Integrate the same stable graph model with external caller
  and recurring/event dispatch, owner and admin telemetry and workflow UI.
- Qualification: independent PostgreSQL/process-failure and live Hatchet
  scheduling, model/Computer/MCP fixture-backed node effects, concurrent
  tenant isolation, artifact delivery and cost accounting before production
  enabling. This PR does not claim those features or live deployment.

