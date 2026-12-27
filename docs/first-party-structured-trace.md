# Structured request trace preview

This change extends the current callback telemetry and append-only execution
journal. It does not replace the request ledger, tool authorization, checkpoint
recovery, billing or independent objective evidence. It creates no new
exporter, inference calls, replay, or provider credentials.

## Rollout, privacy, and scope

Manually review and apply `api/agent_platform/migrations/20261226_request_trace.sql`
to the existing conversation database, then explicitly enable
`DRAGONZPYDER_STRUCTURED_TRACE_ENABLED=1`. Startup verifies the new table grants;
it does not create it. If the flag or required privileges/table are absent,
normal execution and legacy journal remain available. Trace writes share the
existing periodic journal writer (two-second cadence); independent idempotent
batches overlap the old journal's write deadline. A hard process loss may
still leave the final batch unobserved. This is best-effort observation, not a
new execution fence. Maximum 384 events per scope; the reserved terminal event
reports omitted count. The readback is bounded to 1024 events per request and
seven days. Existing reconciliation maintenance deletes up to 5000 expired
trace events per run, even after trace recording is disabled; physical
retention is best effort if maintenance itself is unavailable. No existing
request, callback or execution journal record is deleted.

Direct raw messages, arguments, results, file content, credentials, exceptions,
tracebacks, source URLs, hidden reasoning and arbitrary custom labels are never
recorded. The opt-in flag is deployment-level metadata tracing only; it is not
consent to record private payloads. Payload capture/sampling would require a
separate explicit owner-controlled, narrowly scoped privacy review, revocation
and deletion policy and is not implemented. Normal existing owner-scoped
checkpoint records are distinct from telemetry.

## Event contract and correlation

The operator-only request evidence source `structured_request_trace` returns
an immutable unique event ID, execution attempt and ordinal, observed UTC
timestamp and writer UTC receipt timestamp, stage/outcome, measured duration
and monotonic offset, reviewed reason/exception categories, and effect
certainty. Existing owner+request ledger uniqueness is required; a duplicate
request ID across owners disables that projection. Missing/expired/denied
records are not treated as zero activity or success.

An actual valid OpenTelemetry trace/span context is recorded where present.
When no active span remains, a previously observed scope trace ID can link
the event to its execution, with span ID null. No synthetic OpenTelemetry
span or trace ID is generated. Exact operation IDs derive from the existing
server-authorized request and real tool-call identity. Model retries reuse the
actual model operation ID and retain attempt/parent-attempt separately.
A callback beginning before actual dispatch is not assumed to have its own
operation ID; returned ToolMessage call IDs can correlate it exactly.
Callback/parent references and dynamic tool capability references are salted
request-local opaque identifiers, never raw provider/model IDs. Only a fixed
reviewed native callable name is exposed; dynamic provider-specific names are
represented by their opaque capability reference; family is not identity.
Never correlate by timestamp, family or similar text alone.

Stages currently include admitted ledger-backed chat request, finalized
representation byte count, native capability admission and selection,
callback-visible context size, actual metered wire preflight (including
separately measured input/schema/role sizes), model and tool callbacks,
middleware dispatch, existing subsystem boundaries and known workflow route
checkpoints, retry attempt and settlement, objective disposition, result
ledger persistence and scope end. Wire schema fingerprint identifies only
a redacted structural shape inventory (no names, private metadata,
descriptions, defaults, enum/const values), not proof of exact contract
identity. No provider receipt or objectively verified result is inferred from
preflight, callback, workflow registration or graph completion. Receipt
observed and external effect verified are different claims.

## Remaining qualification and product direction

This is the first instrumentation increment, not Langfuse parity. It covers
admitted foreground chat irrespective of browser/Android presentation,
and shared callback/journal paths where the existing owner-bound journal is
attached. It does not yet provide pre-auth ingress traces, cross-service
event ingestion, every voice/external/DAG execution scope, independent
provider effect proof, live streaming subscription, sampling/tenancy quotas for
external customers, retention SLOs or OTLP export. The existing OTel/W3C
trace/span context can support future trace/link projection and standalone
product-neutral ingestion/export after explicit schema, isolation, scale,
pricing and retention qualification. Keep high-cardinality IDs in events,
never metrics labels. Require machine-readable graph causality, explicit
authority/effect/verification evidence, and independent request outcome
before advertising a comprehensive observability product.

## Optional conversation title observations

A terminal title-generation observation is separately correlated to the exact
completed owner/request/conversation. It carries a fixed outcome and reason,
duration, observation time, an allowlisted fallback where applicable, and a
candidate-state label. It is not a chat objective failure and uses a separate
synthetic attempt identity, not invented cross-attempt causality. Candidate
capture additionally requires `DRAGONZPYDER_TITLE_TRACE_CANDIDATE_ENABLED=1`.
Only exact, bounded ASCII candidate text whose words are in the reviewed public
vocabulary is admitted. Unfamiliar words, personal details, credentials and
non-reviewed language candidates are redacted rather than copied to telemetry.
Candidate capture is off by default. Existing owner/admin evidence permissions,
seven-day retention, and fail-open behavior apply; no new DDL is introduced.
The stored title itself remains user-owned; telemetry is only an observation.


## Causal native validation observations

Native history and conversation search record reviewed query/limit validation
failures at the source, before reads; reviewed Pydantic schema failures capture
only a fixed field, rule and phase, and unknown dynamic fields are represented as
unknown. Native context read, availability and consent outcomes are separate
from a returned tool callback. Legacy boundary evidence includes the same
fixed fields even when optional structured trace is off. No query value, input
length contents, arbitrary exception string, returned history or secrets are
recorded. Same-operation markers correlate across observations only when the
existing exact operation ID is present. Admin displays the first returned issue
within each trace attempt or legacy receipt, not a fabricated global causal
order. A failed first observation may be recovered later; absent admission or
dispatch evidence does not establish absence of user intent or execution.


## Voice provider stream evidence

The gateway admits a complete single-choice response only after its finish and
SSE terminator. A bounded explicit zero-index empty/null-delta tail and usage
receipt are compatible, including a repeated identical finish marker with a
reviewed empty/null delta within the existing tail bound. A conflicting finish
reason, nonzero/malformed choice or any post-finish content, tools or reasoning
is rejected. Only after [DONE] does a normalized terminal count appear in a
correlated fixed log observation; it is not proof of objective completion. Rejections carry
fixed protocol reason codes into correlated gateway usage and agent diagnostics.
Known numeric usage observed before rejection is not silently discarded, but
unknown cost or missing receipt is not zero. A body interruption after the provider accepted HTTP 200 is also a typed stream rejection, not transport-connect retry. A rejected paid stream is neither
an ordinary transport retry nor a recoverable partial answer: no automatic
non-stream inference fallback, tool execution, or speech from partial output.
Voice logs link fixed transcription, canonical chat, speech and playback
observations to the canonical request UUID. Speech-stream admission is not a
confirmed terminal accounting receipt, and playback registration is not proof
the user heard audio.


OpenRouter documents a terminal Chat Completions accounting chunk at
[Streaming](https://openrouter.ai/docs/api_reference/streaming):
the usage-bearing chunk repeats the normalized and native finish reasons,
with an empty content delta and assistant role. The gateway normalizes this
specific shape only with matching first terminal reasons and bounded numeric
usage; nonempty output/reasoning/tool fragments, unknown keys and conflicts
remain rejected. Only fixed allowlisted key-type labels and unknown-field
counts appear in rejection logs. Native reason values, content, reasoning,
provider frame or arbitrary keys are not persisted. [DONE] remains mandatory.

Voice admission availability is an authenticated owner-scoped local snapshot,
not a provider health check or new session. Existing daily and simultaneous
caps remain; daily resets at UTC midnight and closed/failed-turn sessions
still count. Start rechecks the same guard under its original locks and
returns a fixed reason plus Retry-After on daily exhaustion. The surface
checks admission before microphone acquisition and never automatically
retries a session after denial.


## Foreground end-to-end lifecycle increment

The exact Personal chat and chat/stream API middleware records an in-memory
ingress checkpoint before request parsing. Successful parsing and browser
authentication, preflight, durable ledger reservation, journal initialization,
existing execution stages, response ledger persistence and response readiness
carry a single collector clock into the existing owner/request/attempt journal.
No durable early record is produced for malformed, rejected, replayed, or
non-ledger traffic; a crash before admission can lose early observations.
Direct voice/recovery callers get preflight/reservation checkpoints when
ledger-backed, not fake browser-auth or ingress checkpoints. No new storage
table, exporter, model call or payload capture is introduced. Result readiness
is before final journal flush/HTTP serialization and does not imply delivery.
The existing authenticated delivery receipt now optionally reports first
adapter event and result available, on the same monotonic clock as first
content and state application; values are bounded and ordered. Polling
recovery can contribute to result availability. Client timing cannot be
used as server time or as proof of human perception. Admin separately
displays per-attempt server checkpoint coverage and client-relative timings.

### Next qualification increments (not implemented here)

1. Correlate trusted edge/web proxy and API request identities, including
   denied/malformed requests without exposing untrusted IDs as owner identity.
   Record response-body completion/disconnect and proxy/network intervals.
2. Propagate actual trace context across worker/Hatchet enqueue/lease/start,
   DAG dependencies, retries, MCP discovery/auth/dispatch/readback, Computer
   wake/allocate/execute/release, gateway provider connect/first byte/finish,
   and artifact/stores with exact attempt and operation references.
3. Trace voice admission, STT, canonical request, TTS, first audio, playback
   completion and interruption across web/Android; preserve separate user
   consent for optional client metadata. Never infer playback from TTS success.
4. Expose capture health: per-producer coverage, truncation/drops,
   persistence delay, retention, missing required checkpoints, and per-route
   missing-evidence denominators. Add causal graphs and deployment comparisons
   only from actual recorded links; protect payloads and avoid high-cardinality
   metrics labels.
5. Verify fixture and disposable DB end-to-end flows, real authorized
   production canaries, and telemetry overhead/retention budgets before
   enabling any new capture. Preserve current flags and privacy policies.
