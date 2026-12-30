# DragonZpyder agent platform — universal harness

A chat history refresh checks owner first, then uses [the runtime checkpoint reader](runtime.py) to hydrate message channels directly with the installed Deep Agents schema and LangGraph native delta replay, without constructing an inference graph or model. Live pending writes use the existing task-aware graph snapshot; crash recovery reads committed messages and relevant file channels without applying pending writes. The ledger and workflow projections share one subsequent conversation connection. The projection groups artifact references once per receipt. Managed foreground MCP search validates bounds without repeating generic ranking; exact workspace routes can satisfy the entire limit. Public-only setup does not fetch private inventory; selected and automatic accounts retain the fresh owner/consent check, and describe/invoke still reauthorize.

Personal inbound dependencies live in [personal_dependencies.py](personal_dependencies.py): the existing chat surface gates, browser principal and owned conversation DB boundary. [workspace_state.py](workspace_state.py) holds project, layout, shared application, extension, named workspace and saved dataset models, storage, and tools; [workspace_http.py](workspace_http.py) is the thin HTTP adapter. The API composition root mounts the workspace and chat routers independently; chat binds the same tool factories. Workflow providers import state directly. Domain state is not execution authority. [computer_http.py](computer_http.py) owns explicit console/preview routes with a shared one-operation run lifecycle; [personal_status.py](personal_status.py) supplies non-authorizing rollout signals to chat, Computer and admin.

The [graph builders](harness.py) construct the canonical Deep Agents graph. [Run-local middleware](harness_middleware.py) owns discovery caching, inference-only compaction, dispatch tracing and bounded recovery; the builders retain existing ordering and authorization. Before-model cycle detection hashes only its nine-call comparison suffix, long context compaction accounts for each retained group once, and unchanged model contexts need no replacement. Exact admission-derived artifact criteria are reused for foreground selection and final checks when the effective objective is unchanged.

Reduced graph bindings construct only the selected Computer, publication, research and native-output tool schemas rather than constructing and discarding full sets. The graph builder chooses the trusted profile; factories preserve the existing schemas, tool order, scope and error handling. Admin, read-only voice and single-agent graph construction also skip unused specialist clients. Foreground chat shares live authority revalidation, native receipt-bound arguments, and common graph bindings without combining distinct admission policies. Read-only voice still binds no execution capabilities. Durable outcomes use one owner-scoped status readback path; finite 404 remains distinct from uncertain cron/event status. Native response projection selects first committed receipts and reuses the direct renderer, not model assertions. An attachment-free new conversation does not open an artifact metadata database connection; existing conversations and explicitly selected files retain their owner-bound metadata checks.

Completed and interrupted reports share the same current-turn receipt counts. Final acceptance derives explicit original objective requirements once, applies structural checks to exact individual artifact revisions, and reuses a request-local claim index after execution settles. Standalone research validation recomputes current evidence; no index is cached across users, requests or mutable tool execution. Account and shared-table factories construct only the selected profile's schemas (full and durable contracts are unchanged).

Reduced chat may bind the existing native document renderer for explicit PDF/DOCX/XLSX/PPTX deliverables, in addition to text. Use Computer for actual execution, workspace operations and unsupported requirements; native structural evidence is not visual acceptance.

Reduced Personal chat can bind direct native UTF-8 publication for an explicitly requested standalone artifact. Production voice daily session-start policy is independently configurable, with uncapped defaults and unchanged active-session/provider controls.

Operational telemetry correlates DAG waves and opaque attempts, measures Fish realtime voice boundaries and authenticates cached Computer resource evidence without changing execution authority. See the [implementation flow](../../docs/codebase/IMPLEMENTATION.md#operational-telemetry-and-incident-evidence).

The [Computer contract](computer_contract.py) owns path normalization and authenticated runner receipt interpretation independently of allocation, including bounded output/launch failures and cancellation only with confirmed cleanup. The [run lifecycle](computer_run.py) retains trusted scope, per-call authorization, budget, dispatch and cleanup.

The [foreground request contract](foreground_request_contract.py) owns objective lineage, stable server-derived turn identity and exact checkpoint/ledger projections, including recovered artifact evidence. The router and foreground recovery worker use the same functions; storage, authority verification and dispatch remain with those callers.

Committed conversation history projection lives in [chat_history_projection.py](chat_history_projection.py). The first-party HTTP router retains owner validation and storage queries; the projection restores exact committed answers and bounded evidence without executing tools or granting access.

Foreground chat reuses the optional ingress collector through ledger reservation, journal initialization, execution and response readiness; rejected and replayed requests do not append a new owner-bound execution attempt.

> **Canonical direction:** Read [Universal Harness V4](../../docs/universal-harness-v4.md) and [repository instructions](../../AGENTS.md) before implementing or modifying the harness. The following staged-integration notes preserve historical setup and test evidence; they are not a current deployment inventory. The V4 plan owns the target architecture and acceptance sequence.

DragonZpyder owns the shared inference, agent harness, durable jobs, personal
memory, and tool adapters. **Operly retains workspaces, business data, business
authorization, approvals and workspace-specific capabilities.**

The original integration slice below was staging-only. Later first-party chat, voice, identity, MCP and goal paths exist in source; verify current deployment and gates rather than inferring rollout from these historical notes.

## Namespace Computer cold-start readiness

The existing scoped namespace runner health endpoint is checked after admission
and before allocation/foreground process dispatch. The maximum readiness wait
is 30 seconds within the existing run deadline; only the credential-free
health GET can retry. Live authorization is rechecked after the wait. The
actual command still needs its signed nonce-bound receipt. A readiness failure
is a pre-dispatch failure and the undispatched reservation is released. Existing
warm sessions and legacy runner behavior are unchanged. This is a review
candidate; Railway sleep/wake acceptance is pending.

## Current-turn Computer artifact acceptance

A successful file publication must return the existing immutable store-readback
metadata. The runtime matches later verified publication against the exact
current-turn target; unrelated successful files cannot erase a failure or
missing receipt. A response may still retain independent answer content, but
its task is incomplete when publication is unconfirmed. This is distinct from
measuring user intent or validating artifact quality. Actual storage and live
download acceptance remain separate release gates.

## Universal MCP execution boundary

[mcp_network_boundary.py](mcp_network_boundary.py) is the shared opt-in namespace transport for reviewed managed OAuth grants, public reads and signed HTTPS Operly delegates. It uses the same broker and separate pinned SDK v2 interpreter without replacing the legacy adapter. The API retains identity, credential persistence and exact approval authority. GitHub App write policy is explicit; no unattended writes. Current revision requires CI and live qualification.

## External MCP network qualification

See [MCP_EGRESS_QUALIFICATION.md](MCP_EGRESS_QUALIFICATION.md) for the proposed independently enforced execution boundary and staging acceptance requirements. [mcp_egress_probe.py](mcp_egress_probe.py) is an operator-only controlled-canary diagnostic; it cannot attest to network enforcement. Neither file enables any runtime path or production flag.

## Luna native-harness development benchmark

From the repository root, source `api/agent_platform/luna_benchmark.env.sh` in an isolated test shell before starting the API and worker or the existing acceptance runners. The supervisor and four specialist roles use `openai/gpt-6-luna`; GPT-OSS remains allowlisted for explicit control runs. The retired adaptive and Jev shadow experiments are no longer invoked. No prompts, tools, limits, authorization, or gateway paths change. For a control run, explicitly set the supervisor and every specialist override to the control model in a fresh shell. Restart test processes after changing model settings. Supply existing approved test credentials and metered gateway separately; this profile neither authorizes paid tests nor provisions services. It is never loaded automatically and refuses to load when the Railway environment is named production. Compare actual inference receipts, verified outcomes, latency and billed costs. Full integration and provider-gateway validation are pending.

## Structured native authoring

PDF/DOCX accept sections and real tables; PPTX uses widescreen slides and
optional native charts. XLSX accepts number_formats and independently
computed expected_values for the supported formula subset. Native checks
establish structure and declared numeric values, not visual quality or the
truth of source data.

## P2 autonomous authoring foundation

Automatic ordinary tool binding is request-scoped and lazy; media and computer
operations retain their independent admission controls. Approved authoring model
routing and progressive read-only skill instructions reuse the core harness.
The retired shadow classifier and adaptive router are no longer runtime selection paths. Reviewed benchmark aggregates remain available for offline model evaluation and approved startup preflight. Model selection uses the configured supervisor and explicit, allowlisted specialist role overrides.
Durable and voice grants remain explicit.

## Native renderer reliability

PDF embeds a Unicode font where installed, rejects missing glyphs and accepts
longer bounded document blocks. XLSX validates same-sheet arithmetic and SUM
formulas and their dependency graph. Complex-script shaping and actual formula
evaluation are outside this native renderer.

## Explicit artifact delivery

Explicit named downloadable output lists and direct format requests are checked
against independently read-back current-run artifacts. This limited guard
prevents a tool-free completion claim for covered requests; it does not establish
semantic content correctness or production readiness.

## Inference recovery and artifact orchestration

The supervisor retries a classified transient provider failure at most once per
graph, within the original execution deadline and gateway authority.
It does not replay tools or retry rate limits and unrelated errors. First-party
chat can return incomplete exact-turn checkpoint evidence after provider failure.
Native artifact publication is independent of sandbox execution;
QuickJS eval is not Python. Production qualification remains outstanding.

## Six components

1. **Deep Agents + LangGraph:** `runtime.py` creates a bounded, read-only
   deep agent with virtual files and PostgreSQL checkpoints. It does not
   provide direct host shell, network, writes or real-world tools.
2. **OpenRouter:** the existing API provider gateway remains the public model
   gateway; the agent runtime uses the first-party `ChatOpenRouter` client
   inside the same protected DragonZpyder service. It requires a valid key.
3. **Langfuse:** the existing inference gateway retains OpenTelemetry export.
   Deep Agents can additionally use Langfuse's LangChain callback handler.
4. **Hatchet:** `jobs.py` defines a named bounded internal task;
   `worker.py` boots a dedicated worker. Hatchet provides scheduling,
   cron and task recovery; no custom timer/queue code is added.
5. **Mem0 + PostgreSQL:** `memory.py` provides explicit-consent personal
   memory via Mem0 and pgvector. This is NOT yet wired to the chat route;
   the DragonZpyder identity provider and deletion/retention policies
   must be finished before it is exposed to users.
6. **Existing Operly sandbox:** `computer.py` implements the existing
   Bearer + HMAC request/response protocol. The current sandbox runner
   REQUIRES an Operly workspace ID; it cannot be used as a personal computer
   by inventing a fake workspace. It is not registered as an agent tool.

## Install in a separate agent-enabled image

```sh
python -m pip install -r api/requirements-agent.txt
```

A service may enable the internal smoke endpoint with the following secrets:

- `DRAGONZPYDER_AGENTS_ENABLED=1` — default is off
- `OPENROUTER_API_KEY` — a rotated working key with a HARD upstream spend cap
- `DRAGONZPYDER_RUNTIME_ALLOWED_MODELS` — comma-separated model allowlist
- `DRAGONZPYDER_AGENT_MODEL_ID` — a tool-capable allowlisted model
- `DRAGONZPYDER_AGENT_DATABASE_URL` — a backed-up PostgreSQL checkpoint DSN
- `DRAGONZPYDER_AGENT_SERVICE_TOKEN` — separate, random 40+ character token
- Optional `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`,
  `LANGFUSE_BASE_URL` for agent traces

The guarded `POST /internal/agents/run` accepts only the internal Bearer token
and `{"thread_id":"smoke-1","prompt":"Explain rate limiting"}`.
It runs in a service-scoped thread, not a user/workspace scope. Do not publish
this route as a paid or multi-tenant service.

To test Hatchet separately, configure `HATCHET_CLIENT_TOKEN`,
`DRAGONZPYDER_AGENTS_ENABLED=1`, and
`DRAGONZPYDER_AGENT_WORKER_ALLOWED=1`; then launch
`python -m agent_platform.worker` from `api/`. The returned task object in
`make_agent_task(Hatchet())` supports `schedule()` and `create_cron()`,
but schedule-creation endpoints are intentionally not public yet.

For Mem0 set `DRAGONZPYDER_MEMORY_DATABASE_URL` to a pgvector-enabled
Postgres database, `DRAGONZPYDER_EMBEDDING_API_KEY`,
`DRAGONZPYDER_MEM0_LLM_MODEL`, `DRAGONZPYDER_MEM0_EMBED_MODEL`, and
`DRAGONZPYDER_EMBEDDING_DIMENSIONS` matching the model output. Optional:
`DRAGONZPYDER_EMBEDDING_BASE_URL`. Enable `CREATE EXTENSION vector` in a
properly authorized migration. Standard PostgreSQL images may not contain
pgvector. Do not store user memories until identity, consent and erasure work.

## Isolated Railway staging provisioned on November 7, 2026

- **Agent Test Lab**: password-protected browser harness, backed by the
  existing staging PostgreSQL checkpoint service.
- **Hatchet Lite**: independent Hatchet control plane, an independent Postgres,
  and a generated-secret dashboard at
  `https://hatchet-staging.up.railway.app/`. Sign-up is disabled. An administrator
  still needs to create an unrestricted worker token under **Settings → API Tokens**.
  Store it in the dedicated worker service as `HATCHET_CLIENT_TOKEN`.
  Do not paste it into an issue, chat, or browser test page.
- **Memory Postgres**: separate PostgreSQL 18 instance with pgvector installed;
  the staging lab uses a Railway variable reference, not copied credentials.
  The memory smoke endpoint writes only synthetic data, searches it and deletes it.
- **OpenRouter embeddings**: explicitly enabled in staging, reuses the
  already rate/spend-limited staging OpenRouter key for
  `openai/text-embedding-3-small` at dimension 1536.
- **Langfuse**: agent callback integration is ready, but requires Langfuse
  project public/secret keys and base URL in staging before traces can be verified.
- **Mem0 SDK compatibility:** recent OSS releases require `filters={"user_id": scope}`
  in `search()`. The v3 signature is covered by a no-credit unit test.
  Synthetic add/search/delete can be executed from the password-gated
  staging lab; **passing a vector-record deletion check does not prove
  complete erasure of Mem0's separate raw session/history records**.
  This remains a production privacy blocker; see upstream
  [Mem0 issue #7452](https://github.com/mem0ai/mem0/issues/7452).
- **Operly computer**: retained as an adapter only; do not cross the production
  workspace trust boundary from this staging project.

### Staging acceptance

Open the lab and inspect the Hatchet and pgvector readiness indicators.
Use **Run synthetic memory test** only with fictional/test data; it verifies
add/search/delete and may make a small charged inference and embedding request.

A dedicated worker should use:
- `HATCHET_CLIENT_TOKEN` (created inside Hatchet Dashboard)
- `HATCHET_CLIENT_HOST_PORT=${{hatchet.HATCHET_CLIENT_HOST_PORT}}`
- `HATCHET_CLIENT_TLS_STRATEGY=none` (Railway-private network only)
- `DRAGONZPYDER_AGENT_WORKER_ALLOWED=1`
- `DRAGONZPYDER_AGENTS_ENABLED=1`
- staging PostgreSQL checkpoint DSN and OpenRouter test key as Railway references.

Only then test the zero-model-cost `dragonzpyder-staging-ping` task, followed
by one bounded agent job. Neither personal cron creation nor workspace
execution is exposed to untrusted users.

Mem0 OSS uses SQLite for some history by default. Staging can test pgvector
storage, but production requires a durable history/retention and erasure
design. Agent outputs must be billed through the shared DragonZpyder
accounting boundary before multi-tenant release.

## Release gates

- Repair and verify the November 7 OpenRouter 401 → gateway 502 incident.
- Run a real model/tool-calling smoke in an isolated test environment.
- Validate provider spend caps, atomic user budgets and usage reconciliation.
- Reconcile canonical source branches and existing Railway duplicates.
- Implement verified DragonZpyder identity and signed, short-lived Operly
  capability delegation before any workspace tools reach the harness.
- Test Hatchet worker/schedules, failure recovery, quotas and cancellation.
- Test Mem0 embeddings, pgvector migrations and user deletion.
- Test Operly runner with correct workspace permissions and signed responses.
- Add personal-computer authority separately; do NOT bypass workspace scope.
- Keep old Node servers until the combined-project Railway services no
  longer depend on `npm start`; only then delete the obsolete runtime code.

## Modular streaming voice

Historical modular LiveKit/Deepgram voice is retired in this review branch. Existing provider-room teardown and expiry reconciliation remain; no new modular admission or transcript dispatch. OpenRouter is the only native session path.

## OpenRouter-only voice (preferred gated transport)

The browser uses local AudioWorklet energy-based utterance detection, OpenRouter Whisper Large V3 Turbo STT, the canonical authenticated chat graph, and Kokoro 82M / af_alloy MP3 playback. No LiveKit service, Deepgram account, or extra paid subscription is required for this path. The same OpenRouter account can supply the existing DRAGONZPYDER_AGENT_MEDIA_OPENROUTER_API_KEY; the verified non-resetting cap (at most $0.50 for the initial rollout) and persistent usage ledger remain mandatory. Configure DRAGONZPYDER_OPENROUTER_VOICE_ENABLED only after applying the native voice, modular voice and OpenRouter voice SQL migrations, enabling the native chat request ledger, and verifying provider key and budget. Optional LiveKit and native realtime adapters remain separately gated. Speech is request-based per detected utterance and per committed answer segment, not continuous streaming STT or token-to-audio. Barge-in stops playback, but an accepted request is not automatically replayed or replaced. Voice sessions are limited to five minutes and twenty turns, four speech segments maximum per response. Long responses remain in chat. Native Android and measured live latency remain unqualified. No deployment, migration or paid calls performed.

## Transport-neutral voice session contract v1

All supported clients use the same backend: authenticated session creation at POST /v2/personal/voice/sessions; POST /v2/personal/voice/sessions/{session_id}/turn with event_id, base64 audio, format and explicit sample_rate/channels when using raw PCM; POST /v2/personal/voice/sessions/{session_id}/speech/{event_id}/{index} returns the committed answer segment as MP3; POST /v2/personal/voice/sessions/{session_id}/end revokes session authority. Existing provider-specific paths remain compatibility aliases. Browser and native Android/iOS clients use existing DragonZpyder session and CSRF authentication. An authenticated user may explicitly create a short-lived, session-only external bridge grant with source=discord, telephony or external and delegate=true. Return the grant once; pass it as Authorization: Bearer <grant> only to that session's endpoints. Store only a digest; validate original account/session authority on each call. No account mapping from untrusted channel IDs, no login cookie sharing, no arbitrary tool or model authority. The bridge integration must obtain user authorization and protect the token. The backend accepts canonical mono 16 kHz WAV, PCM signed little-endian 16-bit mono/stereo at 8/16/24/48 kHz, and mono G.711 mu-law/A-law at 8 kHz; converts to mono 16 kHz WAV before the same metered OpenRouter STT/harness/TTS path. Each utterance is 0.15–30 seconds. Opus/RTP/WebSocket packet framing, jitter buffering, per-speaker segmentation, consent and output re-encoding belong in transport adapters. These adapters are not implemented by this change. MP3 is the common egress; voice bridges decode/resample for their own transport. Session lifetime and quotas are unchanged. No deployment or paid testing performed.


### Production voice readiness (current policy)

Production reuses `OPENROUTER_API_KEY`; no new voice feature variable or dedicated credential is needed. The existing native chat, identity, agent and request-ledger prerequisites remain. The API lifespan probes the existing schema and DML permissions first; only missing voice/ledger schema triggers the four existing additive migrations in one bounded advisory-locked transaction using the configured agent database role. A complete schema is reused without DDL; failure leaves voice unavailable, not text chat. Voice is advertised only after schema readback and usage-ledger readiness. Each production STT/TTS request consumes an atomic shared hourly call allowance in PostgreSQL, in addition to existing duration/turn/session limits and accounting. This is a call-count budget, **not** a provider-enforced $0.50 dollar cap. The nonproduction opt-in path retains its capped test key and cap preflight. Existing explicit voice value `0` remains an emergency rollback, not a required activation setting. No role grants, identity changes, or paid test calls are included. CI and production verification pending.


### Runtime configuration control

Admin Configuration compares reviewed source gate names with API/Web process state and Railway desired-state projection for API/Web/Worker. Existing admin token authenticates API read; native allowlist and same-origin CSRF protect a narrow API-only Railway upsert of web search, fetch, and native chat memory recall. Default-on memory recall retains existing consent and saved-memory management; no permission or budget bypass, no secret or arbitrary variable editor. Railway accepts desired state, not proof of rollout; process SHA and flags refreshed separately. Audit records go to server logs, not an immutable audit ledger. Worker live state and exhaustive repo-wide capability inventory remain pending. Existing project tokens are required on Web; no token creation or live configuration change performed.

## V4 product appearance
`product_appearance.py` shares typed deterministic GET/PATCH state with the Personal harness appearance tools. `GUIDANCE` teaches explicitly requested customization; each interactive invocation rechecks session/CSRF. The existing agent DB stores owner-scoped revisions. Startup is additive and failure-isolated. No durable grants or production verification in this increment.

## Unified Personal context (first increment)
`user_context.py` is a lazy owner-bound facade for profile display name, trusted session modality/current chat, connected-provider metadata, appearance and memory recall availability, plus bounded native title search. It supplies two read-only tools with live session rechecks. No IP, credentials, full transcript, archive, inferred profiling or durable delegated authority is exposed. Existing services remain authoritative. Tests and deployment pending.

V4 secondary pages: Memory, Approvals and Customize use existing authorized operations; settings uses responsive card layout. Personal project folders are owner-scoped, additive PostgreSQL storage with authenticated CRUD and assignment; folder deletion preserves conversations; no folder-based execution authority. CI and production checks pending.

MCP Apps discovery (candidate): the modern SDK recognizes model-visible tools with valid UI resource metadata. The existing account-aware catalog reports presence but no URI, HTML or rendering authority. App-only tools are excluded from modern model discovery and its invocation recheck. Two independent ranked metadata reads may overlap; no write parallelization or new execution engine. Legacy metadata support, isolated AppBridge rendering, app actions and live interoperability remain unqualified.

Reviewed app resource candidate: server-internal only, exact pre-reviewed resource grant and live model-visible tool association; fetch through the MCP SDK, not HTTP. Strict MCP Apps MIME and bounded HTML digest. Raw HTML remains untrusted, not model-facing, and no renderer or public route is enabled. AppBridge, CSP policy, per-view grants and browser security qualification remain outstanding.

Mixed capability concurrency: existing graph batching with managed MCP per-run semaphore/quota, not a new scheduler. The candidate graph fixture uses an event barrier to distinguish overlap from sequential calls and includes real Web Surface discovery. Production model routing, remote transport and simultaneous app rendering remain separately qualified.

MCP Apps host candidate: browser-only owner-scoped routes in mcp_connection_http.py, exact reviewed UI association discovery and resource retrieval, short-lived session-bound view proof, fresh account/policy checks and app-audience reviewed read invocation through the existing broker/isolated transport. DRAGONZPYDER_MCP_APPS_ENABLED defaults off. Browser UI uses official ext-apps SDK. No provider-specific runtime, direct credentials, arbitrary writes or live release claim.

### Independent Luna execution diagnostic

In an isolated, approved metered-gateway shell with a disposable checkpoint database,
source the existing Luna benchmark profile. Set the existing paid evaluation flags
and separately opt in with `DZ_LUNA_BENCHMARK=1` and
`DZ_LUNA_DISPOSABLE_TEST_DATABASE=1`. Run from `api`:

```sh
python -m pytest -q -s tests/test_agent_evaluation.py -k actual_gateway_luna_execution
```

The four fixed synthetic cases require actual model-return telemetry, matching
gateway-returned model metadata, exact answers or independently read checkpoint
file content, and a matching artifact readback.
The diagnostic refuses the named production environment. It does not provision
credentials or services, settle gateway costs, qualify adaptive routing, or replace
full personalized and authenticated specialist acceptance. The existing offline
Qwen diagnostic remains distinct from hosted product qualification.

The API workflow now offers a manually dispatched `generative_diagnostic=luna`
job using an ephemeral PostgreSQL service and a dedicated `luna-qualification`
GitHub Actions environment. The operator must provision approved, isolated
metered gateway credentials `DZ_LUNA_EVAL_GATEWAY_URL` and
`DZ_LUNA_EVAL_GATEWAY_TOKEN` and protect that environment with appropriate
reviewers. No provider credentials, services, production flags or Railway
settings are changed by the workflow definition. Automatic PR runs never
spend on hosted inference. Qwen is retained only as an explicit local
diagnostic; skipping it is not Luna qualification.

Consensus anonymous initialization returned HTTP 401, so the unauthenticated
public preset is retired. The former public flag is inert; generic public and
direct-binding manifests cannot admit the Consensus endpoint or provider ID.
The authenticated OAuth provider stays absent from the reviewed registry until
an operator has independently qualified its real user OAuth flow and explicitly
sets `DRAGONZPYDER_CONSENSUS_AUTHENTICATED_QUALIFIED=1` in addition to reviewed
OAuth configuration. All existing account authorization and foreground-only
search restrictions remain; no flag has been enabled here.

The MCP security workflow still requires network isolation, all other live
provider checks, and the Consensus admission-denial check. Its separate manual
`run_scholarly_authenticated` option requires a separately approved disposable
`DZ_CONSENSUS_CI_TOKEN` API key, delivered on stdin only into the restricted CI
namespace; a requested live failure is fatal. Ordinary PR runs report live
scholarly qualification NOT RUN / UNQUALIFIED. API-key success would not
qualify user OAuth or authorize a production rollout.

## Native HTTP workflow observations

- [native_api_events.py](native_api_events.py): automatic eligible mounted route discovery, trusted request owner, complete successful HTTP response observation, bounded pool and conditional outbox insert; immediate existing Hatchet wake on insert only.
- [event_registry.py](event_registry.py): shared live operation catalogue and existing semantic typed events; plain-language titles, categories, aliases, explicit event semantics and deterministic ranked discovery. Retired HTTP observations remain deliverable from the trusted outbox.
- [hatchet_library_events.py](hatchet_library_events.py): durable outbox, typed named Hatchet task submission, owner subscriptions, confirmation, filtered and idempotent dispatch, revocation and lineage. HTTP observations do not replace transactional domain publications.

Confirmed contextual HTTP subscriptions receive bounded classified metadata under the existing event grant; existing subscriptions stay status-only. The durable executor accepts second-level starts and phase delays, commits due timestamps before dispatch, and binds event data as untrusted origin context. A confirmed triggering-file grant may use only the existing isolated inspection reader by default, subject to durable compute admission; no arbitrary computer permission is inferred.


### Reviewed memory and project management

Projects deletion uses owner-scoped advisory locking in personal_projects.py. The impact preview digest is a stale-review fence, not authorization; DELETE rechecks identity and CSRF and confirms that retained conversations still exist. Unexpected cascading foreign keys and incoming project dependencies block deletion.


### Capability overview (native foreground text)

Standalone questions such as “What all can you do?” use the existing empty-argument personal platform read and canonical checkpoint/ledger path, without unrelated Computer allocation, remote MCP discovery or provider inference on a quiescent graph. The owner-specific inventory reports feature configuration, surface availability, memory/history consent, and known connected account readiness only. It does not expose aliases, labels, tokens, provider payloads, tool schemas, underlying configuration secrets or another owner's records. Each future task independently binds and revalidates relevant capabilities, approval, and actual outcome; configuration is not verified execution. Mixed requests keep the normal authorization path. No new routes, grants, schema or production flags.

Optional consented [browser session diagnostics](frontend_diagnostics.py) records fixed-category, owner-scoped frontend observations independently of execution receipts; no automatic DDL.

## Cross-service trace journal

With the existing structured-trace flag explicitly enabled, Web assigns edge and proxy identities, signs the private API parent, and asynchronously batches metadata into the API-owned journal. API ASGI captures arrival, response headers, first body and terminal send/disconnect; reviewed OTel spans correlate admission, inference, voice, MCP, research, storage, durable worker wake/scheduling, DAG and Computer operations. Worker batches use existing private worker auth; Computer evidence is a verified nonce-bound response receipt. Admin can query exact trace IDs and request-linked workflow goals. The seven-day journal is bounded and best-effort, not an audit ledger: queue loss, reboot, external provider internals, pre-edge network, and unconsented client events remain unknown. Enabling the journal records reviewed OTel spans without sampling; configured external export also receives those spans. No payload capture or tool authorization expansion. CI/live verification pending.

`computer_browser_preview.py` implements the fixed Chromium snapshot program and bounded PNG completion checks for `POST /v2/personal/computer/browser-preview`. The endpoint resolves the selected owner artifact and digest before admission, requires the isolated namespace backend, and publishes a PNG only after successful render, confirmed cleanup, fresh authorization and source readback. Chromium is offline with JavaScript disabled and requests intercepted; its viewport is fixed at 960×640. Raw browser errors, process handles and source content are not exposed in receipts. This static snapshot path is not interactive browsing. The image CI executes the exact API-generated synthetic program via the namespace runner; provider deployment and production acceptance remain separate.
