# Universal artifact and inference recovery

Production regression: a request to create a narrated derivatives video and email it yielded standalone narration and multiple silent MP4 versions, then two output-limit errors. The usage ledger establishes two 8,192-token rejections; it does not establish whether the rejected response attempted to serialize binary data.

This change allows selected inputs and immutable generated outputs from the same owner/run to cross the native, media and computer boundaries using artifact IDs. Authorization is checked against trusted run provenance. Existing attachment selection remains required for historical and uploaded artifacts.

The computer media helpers inspect stream durations, reject mismatches rather than silently truncate, produce a new MP4, and decode-check both streams. Structural checks are not semantic synchronization. Render the storyboard against measured narration first. Publish final requested files rather than intermediate variants.

Rejected output repair remains within the configured gateway ceiling and original deadline: two repairs per invocation, three per graph, plus at most one transport retry. No completed tool call is replayed.

## Remaining release gates

- Qualify the reviewed Gmail send_message artifact adapter (official schema: https://developers.google.com/workspace/gmail/api/reference/mcp/tools_list/send_message). Foreground callers supply artifact_ids separately; the encrypted action ledger pins metadata and the server resolves bytes at approved dispatch. The new private transport route preserves ordinary 16 KB/128 KB argument limits, with a 10 MiB aggregate file allowance for the reviewed attachment contract. Extend adapters only after exact provider schema review.
- Instrument per-tool response/schema sizes and use reference-preserving active-turn compaction; confirm the cause of the production token spike.
- Add adaptive budget escalation within reviewed provider/account ceilings; persistent continuation of incomplete runs must reconcile mutation receipts.
- Distinguish intermediate and final artifact lifecycle in storage/UI; add objective validation for requested output composition and external delivery.
- Qualify a real authorized send to a controlled test recipient, then verify the provider message and attachment digest. Unit and simulated media tests do not establish production email delivery.
- Extend generic durable capability binding and run cross-tool, cross-account, cancellation, concurrency and recovery regression tests.

## Provider-neutral schema binding

The same signed transport accepts exact JSON paths with base64 or UTF-8 content for any existing authenticated SDK-auto action with a compatible live schema. Use `artifact_bindings` with file ID, path and encoding and an explicit null target. Actual resolved inputs are schema validated at preparation and execution; references remain in the approval ledger. The original Gmail adapter remains convenience syntax, not a platform limitation. URL-only, multipart and legacy protocol adapters still require their actual transport contracts. No production provider invocation is implied by synthetic tests.

## Active-turn context and adaptive inference

Older large successful receipts may be compacted in the inference view with a bounded exact paging tool; checkpoint evidence, recent results and failed/unknown receipts remain unchanged. The initial inference budget is configurable and can grow on output-limit errors up to the existing configured per-model maximum. No gateway budget is raised automatically. Finite deterministic workflows expose media probe and mux under existing computer authority; mismatched durations are a rejected result, not successful media generation. Recurring resources, crash resumption, final artifact lifecycle and live qualification remain release gates.

A separate durable `invoke_workflow_mcp_artifact_action` contract binds a single prior output ID to a literal destination path/encoding, retaining existing action identity and old plan contract pins. Worker re-resolves the file in its current phase scope. Finite multimedia workflows can compose and dispatch a compatible attachment; actual provider qualification is outstanding.

## Artifact roles and explicit continuation

Additive `delivery_role` metadata distinguishes final and intermediate outputs. The authenticated run can designate its own verified generated files; intermediate files remain in storage/library but are excluded from final response attachment delivery. Existing unclassified files preserve compatibility. Explicit `resume_incomplete_request_id` admits a new conversation turn using the recorded incomplete response and up to five selected/recoverable ready artifacts. Uncertain/cancelled requests are refused. This is not crash-resumption or an exactly-once guarantee across arbitrary external mutations; client UI and mutation reconciliation are still pending.

The storyboard compositor accepts up to eight ordered image/narration pairs, derives the visual durations from actual audio streams, checks each segment and the concatenated result, and returns a scene timeline. This directly prevents the original mismatched-duration slideshow defect. It does not independently verify that the image's meaning matches the narration.

## Recurring multimedia

Bounded Hatchet cron occurrences and existing one-shot events now accept deterministic media/computer plans with exact resource review. Each occurrence still receives a fresh request ID, finite goal budget, per-phase sandbox admission and existing metered media call/key limits. No indefinite renewal, inherited sandbox, or automatic approval of changed plans. Automatic foreground discovery can offer these scopes; operator readiness is rechecked at dispatch. UI review shows metered media. Live qualification remains pending.

## Automatic deterministic-chain crash recovery

The workflow worker persists an encrypted checkpoint for each phase, with a durable pending fence before a tool call and settled output after the receipt. Recovery reconstructs completed outputs and skips them; pending calls are not replayed. Completed VM chains may finalize after confirmed VM destruction; an interrupted VM phase without a complete checkpoint remains uncertain. Existing maintenance wake delivery resumes non-VM chains from safe step boundaries. This is not a universal exactly-once guarantee.

Foreground requests now use a deterministic server-owned checkpoint turn identity. Request-status reconciliation acquires the conversation lock, checks stale or uncertain ledger state, retrieves only the exact current turn and verifies ready artifact bytes. It records an incomplete recoverable response, not a success, without dispatching models or tools. Earlier checkpoints without the new identity and superseded turns fail closed.

The web chat now exposes Continue unfinished work or Reconcile and continue on the latest eligible persisted incomplete response. It submits a distinct request ID and the exact original request reference in the same authenticated conversation, reuses existing artifacts, and restores the continuation control on history reload. No automatic replay of an uncertain external action is authorized.

The existing authenticated Hatchet maintenance worker also leases stale first-party requests and reconciles exact recoverable checkpoints automatically, independently of a browser status read. This only recovers persisted evidence and files, not execution of unknown external effects. Lease backoff prevents old unsupported checkpoints from monopolizing maintenance.

## Lost isolated computer workspace reconstruction

Deterministic computer phases use an isolated workspace even on a namespace host that also offers persistent personal disks. Each settled local computer step atomically records the encrypted latest ZIP_STORED snapshot with its checkpoint receipt. After confirmed destruction, a fresh allocation with normal admission restores verified bytes and executable-file flags, then resumes only safe remaining work. A pending purely local computer step may be rolled back to the previous snapshot; external writes and publications are never rolled back on that basis. Snapshots are capped at 8 MiB/128 entries and 64 MiB per owner, no symlinks or process memory, and cleared after atomic phase commit. Existing shared personal disks are not captured or restored. This changes deterministic workflow computer scope from shared disk to isolated task workspace; user-selected inputs enter through existing artifact imports. Qualification pending.

## Universal effect reconciliation contract

A trusted adapter can persist its observed result directly against the encrypted exact step attempt before outer tool delivery. The common resolver distinguishes observed return, independently verified applied effect, authoritative never-dispatched proof and unknown. It is provider-neutral and callable by trusted code only. Initial readback resolvers cover text artifacts, computer publication from exact saved bytes, and metered image/speech artifacts matched to durable gateway attempts. All workflow MCP actions persist observed broker responses without claiming business effect; media and native document adapters persist verified output/response receipts. Bounded automatic reconciliation wakes reuse the exact pending step; absent proof, a write is never repeated. New external providers can register their actual authorized read-only verifiers, not infer success from names, matching prose or an empty search. Arbitrary remote effects for which no receipt, idempotency or authoritative status exists remain unknown.

Additional boundary work: completed computer chains wait for confirmed cleanup before finalization; noninteractive foreground MCP actions commit their observed provider response before UI projection. Mixed isolated and persistent namespace modes and unsafe archive entries have explicit regression fixtures. These do not prove arbitrary external business effects.

The namespace allocation request now distinguishes omitted storage mode from explicit `personalFiles:false`. Persistent-disk hosts continue rejecting ambiguous requests. Workflow-owned isolated allocations use explicit false, while persistent Personal operations retain true. This addresses the concurrent persistent-disk regression without removing its original assertion.


## December 13 objective continuity increment

A production narrated-video request produced intermediate HTML and MP3 files, then a final MP4, but the subsequent external action was denied. The request transport ledger had settled, while the user objective remained incomplete.

- Failed foreground MCP preparation/workspace creation no longer defaults to an objective-completed result. The guard is conservative: an unrelated successful action cannot cancel a prior failed write.
- Explicit continuation follows up to eight owner/conversation-scoped recorded request links. It excludes intermediate artifacts and selects final artifacts first, with format diversity so a companion PDF is not crowded out by video variants.
- New incomplete foreground responses retain the server-owned original request text and root identity privately. Explicit continuation restores that objective and stable routine-action identity while rechecking current account and artifact permissions. Existing records without an original snapshot do not gain retroactive authority or fabricated original text. Exact identity deduplication is not a guarantee against arbitrary changed-argument external mutations.
- Direct video creation has a native video-format obligation; HTML and audio do not satisfy it. Previously recovered files must be independently read back before crediting their delivery. Structural, semantic and audiovisual verification remain separate.
- Fixed local permission/policy and provider failure categories are retained in bounded callback telemetry and exposed in per-request admin evidence, never raw errors or arguments.

Regression fixtures cover the denied action, historical final-artifact recovery, original objective preservation, video format matching and diagnostic redaction. Integrated CI and production qualification are pending. The precise historical denial has not been recovered. Open workstation, cross-turn MCP resolution and transport-diagnostic PRs require reconciliation before deployment. Automatic durable continuation, verified external effects, exact mutation reconciliation, intermediate lifecycle and efficiency work are not complete.


## Durable foreground objective admission and recovery follow-up

Foreground text requests now reserve the original objective, root/parent IDs and the exact private submitted capability snapshot in a private additive objective_admission column on the existing request ledger before inference. The terminal response remains NULL until transport completion; the existing status/response database constraint is unchanged. The private envelope is not returned by response or status endpoints. Recovery uses a same-conversation latest-request fence, compares admission against exact checkpoint metadata when both exist, and independently reads ready artifacts. A missing checkpoint may recover the original objective and artifact evidence but cannot authorize continuation or replay. Exact observed approval/connection controls can be reconstructed using the persisted snapshot; ordinary continuation cannot bypass them. The approval receipt must originate from the exact parent request. Native readback evidence carries its content digest and delivery reconciliation records matching artifact IDs and digests. Authorization continuations retain ancestry links. This is automatic evidence reconciliation, not unattended foreground model dispatch: arbitrary external effects, live provider readback and authenticated crash/restart qualification remain release gates.


### Unattended foreground continuation

The default-off DRAGONZPYDER_FOREGROUND_RECOVERY_ENABLED flag binds new authenticated foreground admissions to their existing keyed session lookup reference. The private Hatchet worker wakes every two minutes, verifies active identity, reconciles the exact current graph's call IDs and native readback effects, persists bounded operation proof and reserves one deterministic successor per root objective. It can resume exact interrupted or execution-deadline checkpoints; explicit provider controls are inspected without dispatch. A dangling output operation remains blocked even if its bytes can be recovered. The successor is recorded in the parent response to prevent misleading continuation controls. The existing foreground executor performs local authoring and research with live authority checks; remote writes, scheduling, media generation, arbitrary compute and personal-account tools are not exposed in this recovery mode. Unknown operations and provider controls block unattended dispatch. A pre-admission crash can reclaim the same child after its lease; admitted children are never replayed. No arbitrary objective-completion claim is made. Actual worker termination/restart, authenticated integration and broader provider-effect reconciliation remain release gates.


### Capability-specific unattended continuation

The original executor records actual selected/automatic MCP accounts, public catalog IDs and bound media/computer capabilities before inference. A worker restores only that ceiling, rechecks current grants, and uses a new network-off isolated compute workspace rather than an old personal disk. Prior isolated compute requires confirmed allocation destruction before reconstruction. Paid media counts and exact request digests are checked across objective ancestry; unresolved paid attempts block new paid dispatch. Existing encrypted MCP approvals are reconciled by exact origin, account, arguments, schema and artifact binding under the existing owner lock. Completed exact operations reuse receipts; uncertain operations block; changed subsequent mutations require exact approval, apart from the existing pinned workspace create/populate stages. A previously approved action can unblock a matching recovery control. Root recovery is bounded to three successor reservations and seven days. No provider response is promoted to independently verified business success. Durable workflow scheduling, persistent personal filesystem reconstruction, missing provider-specific readback and live authenticated end-to-end qualification remain separate gates.

The recovery successor can inspect bounded final candidates and intermediate artifacts from its exact verified objective lineage. The server still enforces owner/conversation/current-request/cancellation checks and storage readback. Intermediate work is available for reconstruction but not credited as a final deliverable. The five user-selected attachment limit is unchanged.

An additive nullable first-dispatch fence distinguishes a new authenticated admission that never reached the graph (false), an admitted graph execution (true), and legacy unknown rows (NULL). Only the first case permits missing-checkpoint continuation. The existing conversation lock and status compare-and-set prevent the original attempt from dispatching after recovery. A reserved new conversation can be materialized only for its exact owner and server-generated ID. Recovery checks cancellation on the full lineage and successor.

A previously requested connection may unblock recovery only after the exact checkpoint control matches its durable response and exactly one currently authorized account satisfies it. Unrelated connected accounts cannot widen recovery. Native authoring lost-return proof can use exact encrypted editor source and immutable byte readback; ambiguous matches are not replayed.

The initial admission ceiling is captured before first execution and narrowed to actual bindings before graph dispatch. Successful recovered execution can settle normally rather than remain perpetually incomplete; machine-checkable missing requirements, unconfirmed scheduling and external failures remain incomplete. Objective semantic verification is never inferred from executor completion. Native document structural receipts are retained only when their digest matches independently read-back bytes.


### Persistent Personal filesystem and durable scheduling

Persistent Personal storage is not an isolated workspace archive. A recovery successor pins the actual originally bound namespace backend, revalidates the original session, and reopens that owner's live disk rather than restoring an archive over shared data. Each direct process has a private request-linked allocation record with exact tool/argument digest, signed return digest and confirmed cleanup. Lost returns for read-only operations may be safely read again; an exact text-file write can be reconciled with signed export of its exact expected bytes. Other unknown mutations remain blocked. This is live disk continuity, not rollback of concurrent owner edits or restoration of a running OS process.

Finite, cron and event activation use the original request/draft identity and existing scheduler ledgers. A private root claim fences workflow kind, target and approval mode; inert proposals are persisted before return. Recovery reuses an already settled registration, never reissues an uncertain registration, and may dispatch a definitively unstarted operation under the original consent or exact confirmed draft. Relative start times are anchored to the original admission; elapsed relative timing requires review, not an automatic delayed reschedule. Event subscriptions still need explicit exact confirmation. Recovery does not create new enduring connector privileges.

Authenticated live namespace and Hatchet restart qualification, provider readback where registrations remain uncertain, and exact-head CI remain required before production rollout.
