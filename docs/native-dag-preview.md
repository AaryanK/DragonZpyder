# Native workflow DAG preview and path to product-neutral execution

## What runs today in this change

Opt in to `execution_mode: "dag_v1"` on a finite native workflow. The operator
must separately authorize `DRAGONZPYDER_NATIVE_DAG_ENABLED=1` on the API. On that
flag only, startup checks existing native workflow storage and applies reviewed
additive `20261225_native_dag.sql` and `20261226_native_dag_execution_intervals.sql`
in the existing conversation database, in one bounded advisory-locked transaction.
Already complete schema is reused. Permission failure or malformed schema leaves
DAG unavailable; existing serial work is unaffected. With the flag off no DB
migration/probe is attempted and no additional startup I/O occurs.
No change to the legacy default `serial` mode, historical frozen plan digests,
existing Hatchet task names, grant APIs or external workflow records. Rolling
back the feature flag denies new DAG admission and blocks active DAG work at
the next authorization/validation checkpoint; never redirect a DAG to the serial cursor.
Keep the ledger when disabling; do not drop it or silently reinterpret old records.

With only the original DAG flag, this is intentionally the original **pure deterministic** execution slice: the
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
Hatchet configuration, bounded budget, worker authorization and database
schema/privileges (not a live health guarantee). A fixed
`durable_dag_preview_reason` explains any preflight denial; direct admission and
proposal construction also fail before creating a new goal, budget or wake.
Detail adds `execution_mode` and `node_states[]` with phase ID, state, attempts,
due/lease claim/settlement timestamps and bounded error code. It reads parent,
node and receipt rows in one read-only repeatable-read snapshot. Bounded
`node_attempts[]` includes one-way attempt references (not lease tokens),
attempt number/status, claim/settlement and actual chain start/finish times
recorded server-side on an authorized attempt settlement. Historical or canceled
unsettled execution remains unknown; no timestamps are inferred. Telemetry
uses the same safe attempt reference. Overlapping actual recorded intervals
can demonstrate concurrent async execution, not multicore CPU parallelism. Receipts expose answer,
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

## Opt-in rollout / non-metered deterministic acceptance

1. Verify the exact API, Web and Worker release, backup of the conversation
   database, existing durable workflow flags, worker URL/token pairing,
   Hatchet task registration, worker slots, and gateway admission. Confirm
   native serial smoke remains functional. Do not infer secret values from
   Railway's redacted variable names. No new provider key or service is required.
2. Under explicit operator authorization, deploy this code with the DAG flag
   still off first. If authorized runtime role cannot create reviewed ledger
   tables, use the already authorized migration role in the existing conversation
   DB. Run only the two reviewed SQL files in this order inside a bounded
   transaction; no grants or new database credentials:

   ```sql
   BEGIN;
   SET LOCAL lock_timeout = '3s';
   SET LOCAL statement_timeout = '8s';
   SELECT pg_advisory_xact_lock(hashtextextended('dz-native-dag-schema-v1',0));
   -- psql operator session in the verified conversation database:
   \i api/agent_platform/migrations/20261225_native_dag.sql
   \i api/agent_platform/migrations/20261226_native_dag_execution_intervals.sql
   COMMIT;
   ```

   Do not run these commands against Hatchet's own database, identity DB,
   provider credential DB, or an unverified target. An incomplete transaction
   rolls back. Runtime role needs reviewed existing DML rights; if privileges
   are missing use the existing migration/role approval process, not a blanket
   grant. Read-only catalog verification (tables/columns/constraints/index and
   SELECT/INSERT/UPDATE on both ledger relations) is performed by the API.
3. After approval enable **only API** `DRAGONZPYDER_NATIVE_DAG_ENABLED=1` and
   verify the exact new deploy, safe log `Native DAG readiness: schema ready`,
   and owned GET `/v2/personal/workflows`:
   `durable_dag_preview_enabled=true`, `durable_dag_preview_reason=null`.
   Worker uses the existing native task, so no worker DAG flag is required.
   If any reason appears, do not launch a run. The normal default remains
   serial; choose the Dependency-based deterministic preview mode explicitly.
4. With an isolated synthetic authorized account, use Tasks → Build workflow,
   choose Dependency-based deterministic preview, a one-time start after one
   second, and stage/inspect the exact graph before confirming. Use no files,
   connectors, Computer, media, inference executor or third-party effects. The
   user can ask the normal chat to prepare this exact graph; the chat proposal
   turn itself is metered, so perform that only with separately approved budget.
   For a genuinely inference-free execution, an authorized operator may submit
   the exact plan directly through the existing authenticated Personal API using
   an owned conversation/request ID and its normal CSRF/identity checks. Do not
   forge a browser session or expose an API key.

   | Node | Depends on | Exact pure step | Expected result |
   |---|---|---|---|
   | root | none | workflow_compare left=2 right=2 | true |
   | sales | root | workflow_sum values=[12,30] | 42 |
   | costs | root | workflow_sum values=[8,9] | 17 |
   | join | sales, costs | workflow_compare operator=gt, left bound to phase:sales/output, right to phase:costs/output | true |
   | skip | root | workflow_value value=true, run_if root/path=[]/equals=false | skipped, no receipt |

   Each phase has `required_artifact_names=[]`, `expected_answer=null`,
   `required_tool_steps=["calculate"]` and one literal pure chain with step ID
   `calculate`; its result reference is source=`calculate`,
   path=`["result","value"]`. Confirm the proposal includes `execution_mode=dag_v1`.
   Check four completed receipts with exact typed outputs true, 42, 17, true;
   skipped node has no attempt or receipt; settled 5/5, acceptance/objective
   independently not verified. Check unique attempt references, count=1 per
   completed node, exact execution intervals distinct from lease clocks, and
   join start not before both parents finish. Overlap means
   max(sales.execution_started_at, costs.execution_started_at) <
   min(sales.execution_finished_at, costs.execution_finished_at). There may be
   no measured overlap for fast pure tools; report that honestly, not as a
   failure of a graph whose dependencies and receipts are correct. The local
   barrier fixture proves real overlapping async execution independently; a
   production overlap claim requires production interval evidence. Compare
   safe attempt references in run detail and telemetry to correlate diagnostics.
   No repeat submissions if dispatch/registration is uncertain.
5. On a failed or denied probe, stop new DAG submissions, disable only
   the API DAG flag, verify reason `dag_preview_disabled`, preserve all ledger
   rows and historical receipts. Existing active DAGs must stop at their
   authorization/validation fence; do not reinterpret them as serial. Verify
   serial remains available and no extra wakes/attempts commit after cancellation.
   No destructive schema rollback.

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
  tenant isolation, artifact delivery and cost accounting before expanded production
  enabling. This PR does not claim those features or live deployment.


## Separately gated reviewed mixed chains (draft increment)

The separate API flag `DRAGONZPYDER_NATIVE_MIXED_DAG_ENABLED=1` enables
reviewed non-pure deterministic chains in finite DAGs. It defaults off; this
change does not authorize its production activation. Existing pure DAG and
serial modes retain their original execution, scope, lease and retry semantics.
No additional database tables, scheduler or grants are introduced.

- The canonical serial workflow contract registry supplies the admission
  contracts and stable fingerprints. The runtime binds those reviewed tools
  anew against the authenticated owner, surface, selected account and exact
  frozen plan. The tool registry is not a blanket model permission.
- MCP read tool and account identities must be literal and selected; every
  invocation uses existing scheduled catalog authorization, schema digest and
  broker receipt validation. Exact reviewed finite MCP actions use the existing
  action identity and current authorization; they require the same exact plan
  review as serial writes. Such a receipt shows the remote provider responded,
  NOT that its business effect was independently verified. User data-dependent
  arguments may bind earlier outputs, never capability or account identities.
- Native reviewed read/write providers are rebound through the durable
  capability registry. Writes must be ordered after every preceding node, and
  every subsequent node must descend from them. This intentionally rejects
  concurrent write races until per-target conflict policy exists.
- Computer shell/Python and bounded workspace read/write/list/search use the
  existing admission policy and a distinct attempt-owned isolated namespace,
  with cleanup required before receipt. Structured data may pass through
  `workflow_json` and literal-path file writes before Python, then
  `workflow_json_parse` for bounded JSON stdout. `workflow_arithmetic` binds two
  actual parent outputs separately for numeric joins, rather than duplicating
  expected values in the plan. The proposal displays actual data input vs
  ordering-only dependencies. Dynamic code
  injection and implicit shared workspaces are not supported.
- Only original pure nodes retry. Non-pure timeout/lease loss remains
  `dag_effect_outcome_unconfirmed` and blocks downstream execution with no
  replay. Success requires current authority and lease at commit; prior
  attempts cannot publish a DAG receipt after cancellation or expiry.
- Current bound: six nodes, twelve reviewed steps each, 64 KB typed output,
  two active owner nodes/four global active leases, 180 seconds mixed execution
  and a 300-second lease. Calendar/email read forks and a typed join can run,
  but do not assume provider support or consent without the actual live review.
  Provider-free fixtures use the actual managed MCP read broker, ComputerRun
  adapter with synthetic transport, and exact action adapter with synthetic
  private document provider; they do not claim production runner/provider readiness.

Still **not qualified**: arbitrary inference/agent-phase nodes, metered media,
initial/shared files and published artifact handoff, remote-effect reconciliation
and verification, idempotent retry of non-pure steps, UI-only tools, recurring
and event DAGs, and dynamic unreviewed read tools. The API returns fixed
validation reasons for those unsupported capabilities; reconnecting alone cannot
make them eligible. The flag remains disabled until independent PostgreSQL,
Computer, provider-action and browser end-to-end acceptance has passed.


## Dependent draft: one-shot metered inference and immutable artifact handoff

This is a separately qualifiable increment layered on the mixed DAG draft.
Both `DRAGONZPYDER_NATIVE_DAG_INFERENCE_ENABLED` and
`DRAGONZPYDER_NATIVE_DAG_ARTIFACTS_ENABLED` default off. They also require the
reviewed mixed DAG flag. No deployment or feature flag change is requested.

- `workflow_inference` is a new explicit **inference** effect. One such step per
  node, literal instruction (maximum 2,000 chars), bounded structured data
  binding, one no-tool model response, no automatic retries. It uses the existing
  model client with the immutable workflow goal as parent job and requires the
  authenticated atomic budget gateway. Stress/paid evaluation mode is denied.
  A text output with a complete stop reason is required, and it may be followed
  by typed JSON parse or separately approved deterministic tools. This is not a
  general autonomous agent executor, and it cannot authorize or invoke tools.
  The attempt lease is committed before inference and the existing gateway
  reserves/records the metered dispatch against the parent. No inference replay
  following lease expiry, interruption or unknown result.
- Origin and dependency file metadata must name an exact required input. The
  artifact storage layer re-authorizes owned IDs, reads back stored bytes and
  checks the exact digest and filename. A declared successful inspect/import
  receipt must match each named input. Artifact publication uses the unique
  attempt run ID and exact literal output filename, independently reads back
  each output, rejects extra/missing/ambiguous files, and includes the verified
  manifests in the immutable node receipt. Only explicitly declared parents
  receive subsequent file scope; separate Computer namespaces remain isolated.
  Unsupported or missing input blocks execution; no blind replay of uncertain
  publication or remote transfer. The existing artifact action adapter may
  transport selected verified bytes only under exact reviewed action authority.
- A mixed graph can now perform a bounded structured model response and create
  a reviewed file, then hand the verified file to a dependent node. These are
  provider-free synthetic inference and disposable PostgreSQL qualification
  fixtures, not a production inference/runner/provider acceptance claim.

Still separate gates: tool-using agent phases with independent checkpointer
and scoped tool registry, media, shared mutable workspace merge, recurring/event
graphs, remote business-effect readback/reconciliation, cost/fairness soak,
and live natural-language/browser/Computer/connector acceptance. Never infer
that a tool is available or safe for durable execution from its foreground
schema alone.


### Natural connector selection (proposal only)

A mixed DAG proposal can now select exact aliases from the existing unique,
active, explicitly opted-in automatic chat account inventory even when there
was no manual app picker selection. Manual selection or selected-only mode
remains restrictive. Proposal discovery exposes only the existing scheduled
read schema for current reviewed providers; it does not invoke a read, refresh
tokens unnecessarily or broaden foreground tools. Before producing a plan,
the server revalidates owner/session, intersection with the original account
inventory, current provider policy and exact scheduled read names. It freezes
only aliases referenced by literal identities in the reviewed plan, never all
available accounts. Multiple same-provider accounts, revoked connection,
unknown alias or unscheduled tool produce explicit admission denial. Exact
action plans still require confirmation before scheduling; automatic read
opt-in never becomes durable write consent. Every actual wake and broker call
continues to enforce current selected-account authority.


## Dependent draft: versioned native platform and bounded media capability families

This draft depends on the exact reviewed mixed and inference/artifact drafts.
Two separate API flags default off: `DRAGONZPYDER_NATIVE_DAG_PLATFORM_ENABLED`
and `DRAGONZPYDER_NATIVE_DAG_MEDIA_ENABLED`. The media gate also requires the
artifact handoff gate and existing authenticated reviewed media gateway.
No runtime flag, service, budget or schema has been changed.

- `workflow_platform_read` and `workflow_platform_write` have explicit reviewed
  version-1 capability descriptors (ID, effect, strict argument schema and
  SHA-256 descriptor). Supported native capabilities: owned Projects list and
  exact-name creation, owner-scoped Tasks inventory and ready Library file
  metadata. No arbitrary route, model-chosen owner, dynamic target or blanket
  account control. The immutable plan pins the descriptor and all literal
  arguments. One native write per node, stable per-goal/phase project identity;
  exact confirmation and live owner/lease authority required. The shared native
  service performs locked mutation and readback, not another database or API.
  Expired/uncertain native writes never replay automatically.
- Reviewed `inspect_image`, `transcribe_audio`, `generate_speech`, and
  `generate_image` bind the existing media adapter with the current owner,
  exact named selected input, distinct node-attempt artifact namespace and
  exact expected output filename. A generated image format differing from
  the reviewed output is rejected before file publication. Inbound observation
  receipts carry the verified source artifact ID and SHA-256. Generated speech
  is a bounded MP3 artifact, not a live speech/voice session.
- All paid media operations remain under the existing metered provider gateway
  and provider-specific cap (not represented as inference parent-budget spend).
  A maximum of four media calls **per whole workflow**, including uncertain or
  reserved attempts, is enforced at plan validation and atomically under the
  existing owner media lock across all DAG node attempt IDs, alongside the
  existing daily owner limits. Recheck current node ownership, lease and
  authority after reservation and before dispatch. If a provider actually
  returns an unknown outcome, retain its reservation and never automatically
  replay. Media remains conservatively ordered like other metered write effects
  until separate parallel cost/side-effect qualification.
- Provider-free fixtures use the real shared Project service with disposable
  PostgreSQL and real MediaRun with synthetic gateway and fixture bytes, not a
  real paid generation, transcription, image quality or voice-quality test.

Still unavailable in durable DAG: interactive realtime voice sessions, arbitrary
live UI/surface operations, general model-driven agent phases with tool authority
and independent checkpoint/recovery, unreviewed native/provider capabilities,
recurring/event DAGs, shared mutable workspace conflict resolution, full remote
business-effect reconciliation, live soak and operator approval. A foreground
tool schema does not establish durable replay, billing or authorization policy.


## Google Workspace finite DAG read qualification (separate gate)

The default-off API flag `DRAGONZPYDER_GOOGLE_WORKSPACE_FINITE_DAG_READS_ENABLED=1`
adds **only** Gmail search_threads/get_thread/get_message and Calendar
list_events/get_event/list_calendars to the finite, exact, reviewed catalog.
Each operation requires its corresponding existing OAuth scope (not merely
some Google scope). It does not broaden provider scopes, ordinary foreground
tool grants, recurring/event eligibility or independent durable connector
grants. The original authenticated session and per-node lease must remain
current; automatic unique account discovery is only proposal inventory, not
authority. Frozen confirmation and worker execution each recheck current
owner/account and policy. A refresh reducing scopes is denied before dispatch;
the existing single-flight token refresh and no blind replay remain.

Google's published Docs MCP tool set provides read_doc/update_doc, not
create_doc. Drive create_file can convert text into a Google document but that
is a separate provider action; this increment has no reviewed pre-dispatch
privacy/ACL guarantee or cross-provider immutable document identity and
readback contract. All Google DAG writes are therefore explicitly denied
before proposal/dispatch; no generic action may substitute. Qualification
requires reviewed blank creation (no private content), permissions readback
proving owner-only ACL before any content dispatch, exact same-account identity
and reviewed Docs update contract, independent content/ACL readback, denial
and uncertain-write fence. Do not retry uncertain creation. A native private
artifact may be offered separately, clearly not a Google Doc. See Google's
[tool inventory](https://developers.google.com/workspace/guides/mcp-server-tools)
and [Drive create_file](https://developers.google.com/workspace/drive/api/reference/mcp/tools_list/create_file).

Production acceptance sequence (not live qualification):
1. Verify exact tested deployment, known healthy API/Web/Worker; verify recoverable
   backup, additive DAG/interval schema and artifact/media-ledger migrations as
   applicable. Preserve old serial behavior and default-off new features.
2. Verify pure fork/join changed input 1705−1019=686 versus prior 1500−950=550,
   with dependency-bound results, independent overlap and expected conditional skip.
3. With explicit owner-authorized flag changes and separate metered test approval,
   propose Gmail+Calendar parallel reads of synthetic owner-controlled data, then
   isolated Computer Python using persisted parent outputs, and optionally a
   native private artifact with exact manifest. Review exact account aliases,
   scopes, delayed node and costs before confirming once. No external sends.
   Google Doc remains blocked until separately qualified as above.
4. Separate inference/artifact/native/media tests require their own default-off
   flags and existing metering/authorization gates, exact approved calls,
   aggregate quota, immutable receipts and independent output readback.
5. Verify declined approval, revoked/missing/wrong account, reduced token scope,
   expired original authority, cancellation, duplicate wake and ambiguous
   provider effect denial; no unwarranted provider calls or repeat writes.
6. Capture proposal latency, every node attempt duration, overlapping intervals,
   first causal error, provider receipts, budget and billed usage; compare before
   after. Roll back by disabling only the new capability flag, leave ledgers intact,
   stop new admissions, and never replay uncertain effects. No production flag,
   schema migration, paid operation or live provider request was made here.
