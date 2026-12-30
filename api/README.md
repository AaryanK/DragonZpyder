# api

Reduced foreground chat can now expose existing bounded PDF/DOCX/XLSX/PPTX rendering without waking Computer, retaining live owner checks, structural evidence and byte readback.

Production voice daily session starts are uncapped by default; positive `DRAGONZPYDER_VOICE_OWNER_DAILY_SESSIONS` and `DRAGONZPYDER_VOICE_SERVICE_DAILY_SESSIONS` restore the operator-selected cap. Staging defaults remain 3/12; active-session limits, duration/turn bounds and provider accounting are unchanged. Explicit reduced text-file publication uses the existing artifact service without requiring Computer.

Service telemetry now exposes bounded producer health, unique terminal incident candidates and exact goal-linked DAG attempt evidence in the existing admin evidence surface. See the [implementation flow](../docs/codebase/IMPLEMENTATION.md#operational-telemetry-and-incident-evidence) for coverage and qualification limits.

The fixed Personal chat/stream entrypoints create an optional early semantic collector in memory, reused only after authenticated ledger admission; see the structured trace rollout document.

Browser authentication uses the shared [auth dependency](auth/README.md); identity remains authoritative for sessions. Private gateway and admin bearer checks are defined independently in [auth/service.py](auth/service.py); endpoint-specific policy remains in main.py.

The API lifespan initializes the bounded [native HTTP event observer](agent_platform/native_api_events.py) only with the existing native event gate and storage ready. Its ASGI middleware uses registered Personal and reviewed first-party Apps route templates, the trusted browser principal, and successful final responses. It does not observe private service identities or capture request/response content.

Production Personal voice can use Fish S3 Pro for committed answers through the existing OpenRouter gateway. See the [voice rollout](../docs/voice-conversational-rollout.md) for the API setting and rollback.

FastAPI (`main.py`) is the sole standalone inference API entrypoint in this proposed cleanup. The former Node HTTP API and its separate package manifest are retired; existing authenticated `/v1` and `/internal/v1` aliases remain unchanged. Web frontend Node tooling and sandbox runner are separate and unaffected.

The canonical Personal chat API is the native first-party chat router in `agent_platform/first_party_chat.py`. The earlier standalone Personal Core staging experiment is retired in this cleanup branch; the private gateway route and its authorization regression remain unchanged. Production deployment and external-client dependency checks are required before merge.

FastAPI inference/API composition, provider transport, ledgers, service images, staging and implementation packages.

Read [repository instructions](../AGENTS.md) and [codebase navigation](../CODEBASE.md). See the [implementation guide](../docs/codebase/IMPLEMENTATION.md) and [complete baseline file inventory](../docs/codebase/FILE_INDEX.md). This is a navigation note, not proof that a feature is enabled or deployed.

| Local file | Navigation | Evidence |
| --- | --- | --- |
| [`Dockerfile`](Dockerfile) | Non-root Python 3.12 FastAPI service image and Uvicorn entrypoint. | Reviewed |
| [`Dockerfile.business-canary`](Dockerfile.business-canary) | Navigation hint: Dockerfile; source behavior not independently reviewed. | Indexed |
| [`Dockerfile.staging`](Dockerfile.staging) | Navigation hint: Dockerfile; source behavior not independently reviewed. | Indexed |
| [`main.py`](main.py) | FastAPI gateway composition root, lifespan, router registration, caller auth and catch-all inference dispatch. | Reviewed |
| [`observability.py`](observability.py) | Configures OpenTelemetry/Langfuse OTLP export and redacted inference spans; full encrypted payload storage is separate. | Reviewed |
| [`provider_gateway.py`](provider_gateway.py) | Scoped OpenRouter transport, operation classification, provider-key selection, metering and tracing. | Reviewed |
| [`requirements-agent.txt`](requirements-agent.txt) | Extends requirements.txt with the stronger Deep Agents version floor and optional Mem0 dependency; runtime gates remain independent. | Reviewed |
| [`requirements.txt`](requirements.txt) | Navigation hint: requirements; source behavior not independently reviewed. | Indexed |
| [`staging.css`](staging.css) | Stylesheet: staging; inspect selectors and importing page. | Indexed |
| [`staging.js`](staging.js) | Navigation hint: staging; source behavior not independently reviewed. | Indexed |
| [`staging_app.py`](staging_app.py) | Password-gated staging smoke lab for agent, search, memory and Hatchet diagnostics; no workspace/computer grants. | Reviewed |
| [`staging_ui.html`](staging_ui.html) | Navigation hint: staging ui; source behavior not independently reviewed. | Indexed |
| [`usage_ledger.py`](usage_ledger.py) | Append-only PostgreSQL metering, normalized token/cost usage and optional AES-GCM payload escrow; unknown cost is not zero. | Reviewed |

## Modular streaming voice

Historical modular LiveKit/Deepgram voice is retired in this review branch. Existing provider-room teardown and expiry reconciliation remain; no new modular admission or transcript dispatch. OpenRouter is the only native session path.

## OpenRouter-only voice (preferred gated transport)

The browser uses local AudioWorklet energy-based utterance detection, OpenRouter Whisper Large V3 Turbo STT, the canonical authenticated chat graph, and Kokoro 82M / af_alloy MP3 playback. No LiveKit service, Deepgram account, or extra paid subscription is required for this path. The same OpenRouter account can supply the existing DRAGONZPYDER_AGENT_MEDIA_OPENROUTER_API_KEY; the verified non-resetting cap (at most $0.50 for the initial rollout) and persistent usage ledger remain mandatory. Configure DRAGONZPYDER_OPENROUTER_VOICE_ENABLED only after applying the native voice, modular voice and OpenRouter voice SQL migrations, enabling the native chat request ledger, and verifying provider key and budget. Optional LiveKit and native realtime adapters remain separately gated. Speech is request-based per detected utterance and per committed answer segment, not continuous streaming STT or token-to-audio. Barge-in stops playback, but an accepted request is not automatically replayed or replaced. Voice sessions are limited to five minutes and twenty turns, four speech segments maximum per response. Long responses remain in chat. Native Android and measured live latency remain unqualified. No deployment, migration or paid calls performed.

## Transport-neutral voice session contract v1

All supported clients use the same backend: authenticated session creation at POST /v2/personal/voice/sessions; POST /v2/personal/voice/sessions/{session_id}/turn with event_id, base64 audio, format and explicit sample_rate/channels when using raw PCM; POST /v2/personal/voice/sessions/{session_id}/speech/{event_id}/{index} returns the committed answer segment as MP3; POST /v2/personal/voice/sessions/{session_id}/end revokes session authority. Existing provider-specific paths remain compatibility aliases. Browser and native Android/iOS clients use existing DragonZpyder session and CSRF authentication. An authenticated user may explicitly create a short-lived, session-only external bridge grant with source=discord, telephony or external and delegate=true. Return the grant once; pass it as Authorization: Bearer <grant> only to that session's endpoints. Store only a digest; validate original account/session authority on each call. No account mapping from untrusted channel IDs, no login cookie sharing, no arbitrary tool or model authority. The bridge integration must obtain user authorization and protect the token. The backend accepts canonical mono 16 kHz WAV, PCM signed little-endian 16-bit mono/stereo at 8/16/24/48 kHz, and mono G.711 mu-law/A-law at 8 kHz; converts to mono 16 kHz WAV before the same metered OpenRouter STT/harness/TTS path. Each utterance is 0.15–30 seconds. Opus/RTP/WebSocket packet framing, jitter buffering, per-speaker segmentation, consent and output re-encoding belong in transport adapters. These adapters are not implemented by this change. MP3 is the common egress; voice bridges decode/resample for their own transport. Session lifetime and quotas are unchanged. No deployment or paid testing performed.

### Admin operations

Existing independent admin bearer protects /internal/admin/activity and usage. Activity reads bounded aggregate native request, conversation, goal, workflow and memory counts plus runtime initialization; no customer payloads or identity DB grants. The ledger includes daily UTC usage. See OBSERVABILITY.md for limits.


### Admin account analytics

The native admin activity report reads aggregate account states, native signup counts and unexpired session counts using the existing restricted identity database role in a read-only transaction, excluding operator test identities. Distinct request owners are counted across the selected interval, not by summing daily counts. Sessions are not devices or online presence; device/country/referral data are not provided by these stores. No new grants or credentials. CI and live data verification pending.


### Runtime configuration control

Admin Configuration compares reviewed source gate names with API/Web process state and Railway desired-state projection for API/Web/Worker. Existing admin token authenticates API read; native allowlist and same-origin CSRF protect a narrow API-only Railway upsert of web search, fetch, and native chat memory recall. Default-on memory recall retains existing consent and saved-memory management; no permission or budget bypass, no secret or arbitrary variable editor. Railway accepts desired state, not proof of rollout; process SHA and flags refreshed separately. Audit records go to server logs, not an immutable audit ledger. Worker live state and exhaustive repo-wide capability inventory remain pending. Existing project tokens are required on Web; no token creation or live configuration change performed.


### Operations overview and inventory

Add a first-page coverage overview with independent provider checks, GitHub develop tracked-tree inventory with filtering and pagination, optional deployed commit metadata, runtime API literal gate references, bounded campaign tags and optional local MMDB country lookup. Countries are coarse estimates from Railway edge logs, no external IP lookup or raw IP response; requires separately provisioned licensed MMDB path. No data mutation or paid inference by overview. Provider metadata is best effort and not proof of health. Source inventory is not exhaustive behavioral proof. CI and live checks pending.

V4 secondary pages: Memory, Approvals and Customize use existing authorized operations; settings uses responsive card layout. Personal project folders are owner-scoped, additive PostgreSQL storage with authenticated CRUD and assignment; folder deletion preserves conversations; no folder-based execution authority. CI and production checks pending.

## Cross-service trace journal

With the existing structured-trace flag explicitly enabled, Web assigns edge and proxy identities, signs the private API parent, and asynchronously batches metadata into the API-owned journal. API ASGI captures arrival, response headers, first body and terminal send/disconnect; reviewed OTel spans correlate admission, inference, voice, MCP, research, storage, durable worker wake/scheduling, DAG and Computer operations. Worker batches use existing private worker auth; Computer evidence is a verified nonce-bound response receipt. Admin can query exact trace IDs and request-linked workflow goals. The seven-day journal is bounded and best-effort, not an audit ledger: queue loss, reboot, external provider internals, pre-edge network, and unconsented client events remain unknown. Enabling the journal records reviewed OTel spans without sampling; configured external export also receives those spans. No payload capture or tool authorization expansion. CI/live verification pending.
