# Conversational voice rollout

## Scope and authority
Preserve the existing VoiceOrb, canonical authenticated Personal chat, request ledger, MCP grants, and session cancellation semantics. Voice is a surface, not another autonomous agent. Keep raw audio ephemeral. Do not treat stopping speech as cancellation of a committed action. No silent replay, provider escalation, or paid subscription.

## Implemented in first slice
- Actionable microphone absence/permission/device-loss messages and retry in the existing orb.
- Explicit stop-speaking action; cancel local audio and prefetched segments, preserve committed answer, resume capture after an echo guard.
- Fish S3 Pro Free development-only, opt-in utterance synthesis through the existing provider gateway. Includes browser PCM playback streaming for committed answer segments; a separate restricted conversational token-to-speech evaluation is described below. Provider requests use the exact free model header, a separate key and a configured licensed reference voice. No paid fallback.
- Capture one bounded, ephemeral follow-up during agent computation; process it sequentially after the prior committed answer, with no automatic replay after uncertain outcomes. Muting or closing discards pending audio.
- Offline browser and gateway regression tests, including sequential follow-up capture.

## Development-only Fish evaluation
The provider describes this model as free under developer fair-use limits. Do not enable in production or staging. For isolated development/test only, set RAILWAY_ENVIRONMENT_NAME=development or test, DRAGONZPYDER_FISH_FREE_TTS_EVALUATION=1, DRAGONZPYDER_FISH_FREE_TTS_API_KEY and DRAGONZPYDER_FISH_FREE_TTS_REFERENCE_ID. The normal capped OpenRouter STT admission and ledger remain required. Use a separate provider account/key with no payment funding or automatic top-ups; the application cannot verify a Fish provider-enforced spend cap. Do not make live calls until authorized. No production deployment or config change is part of this PR.

## Remaining production gates
1. Streaming local/remote ASR with language auto-detection, bounded audio frames, backpressure and interim/final transcript distinction. Local speech models must be qualified per device and language; never call browser-managed cloud ASR "on-device" unless confirmed.
2. Streaming speech from safe committed text and actual playback timestamps. Do not speak unverified claims of tool completion. Keep provider credentials server-side.
3. Full-duplex barge-in with actual acoustic echo rejection, adaptive endpointing and a bounded speech queue; no energy-only echo-triggered tool submissions.
4. Separate fast conversational controller from durable task execution, preserving authority, idempotent receipts and cross-surface conversation state. User interruption stops speech, not arbitrary mutations.
5. Multilingual corpus: English, Hindi, Nepali, Punjabi, Arabic, Mandarin, Japanese and code-switching. Include numbers, names, negation, scientific terminology, spoken corrections, and noisy recordings. Measure word/character error rate, intent accuracy and intelligibility by language. Keep canonical written text separate from speech normalization. Confirm low-confidence consequential instructions.
6. Physical Web and Android device tests: denied/revoked permission, device disconnect, noisy room, speaker echo, headphones, foreground exit, reconnect, session expiry, cancellation, budget exhaustion, concurrent MCP operation, account isolation.
7. Measure end-of-turn to first audio (p50/p95), interruption stop latency, cost per session minute, failure and false-trigger rates; suggested targets for simple replies p50 <= 800ms, p95 <= 2000ms, explicit interruption p95 <= 200ms. Targets are not measured results.
8. Obtain production commercial rights and provider budget guarantees before enabling any external free or paid route. Prefer verified local inference when feasible; retain existing OpenRouter as authorized fallback. No temporary promo as a production dependency.

Sources: https://docs.fish.audio/developer-guide/models-pricing/pricing-and-rate-limits and https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech.

## Fish streaming implementation

The authenticated browser grant advertises `speech_stream: pcm-v1` only in development/test when the Fish free evaluation is enabled. The existing speech attempt fence and canonical answer lookup remain in force. The existing provider gateway sends the exact `s3-pro-free` model header and requests mono 24 kHz 16-bit PCM using balanced latency. Mixed-language text normalization uses provider auto detection rather than a forced language. The gateway emits bounded base64 audio frames in SSE, never logs raw audio or text, and emits completion only after accounting persists. The Web proxy relays that same stream; the existing orb schedules at most five 100 ms audio buffers ahead and stops all scheduled buffers on explicit interruption. No paid model fallback is allowed. The existing MP3 path stays unchanged for non-evaluation sessions and Android.

The API rechecks session authority at stream delivery and terminal completion. Partial audio may have been heard before a transport or accounting error; no playback-completed receipt is sent for an incomplete stream. Physical-device timing, Fish PCM byte ordering/content type, real provider rate limits, and stream disconnect recovery still require live qualification. The Fish REST path streams synthesized audio from committed answer text; it is not continuous ASR, WebSocket LLM token input, or automatic acoustic barge-in. See https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech.md.


## Continuous recognition and early speech evaluation

The existing browser grant optionally advertises `recognition_stream: fish-asr-v1`. The browser AudioWorklet emits 20 ms 16 kHz PCM packets through an exact same-origin WebSocket route; the proxy forwards only the native identity cookies, the API authenticates the session-bound CSRF value, verifies session authority, and reserves a single durable ASR attempt before contacting Fish. Fish receives MessagePack frames with the explicitly selected `transcribe-stream-2` model. A default 60-second wall-clock/audio-duration limit (configurable from 30 to 300 seconds in development/test) and existing daily session/turn quotas bound evaluation usage. An idle watcher closes recognition after 25 seconds by default, unless speech, playback, queued work or active execution is present. A separate metered ASR key and explicit opt-in are required; no automatic reconnection or paid model fallback. Usage receipts contain duration/byte counts, not raw speech or transcript.

Enable only in isolated development/test, never production or staging:
- On API and Web: `DRAGONZPYDER_FISH_STREAM_ASR_EVALUATION=1`.
- On API only: `DRAGONZPYDER_FISH_STREAM_ASR_API_KEY` (dedicated scoped key with operator-configured spend limit). Live recognition incurs provider charges. Application bounds do not prove a provider-enforced hard spend cap.
- Optional API `DRAGONZPYDER_FISH_TOKEN_TTS_EVALUATION=1` with the separate existing free TTS evaluation configuration. Early speech only accepts a small allowlist of neutral social greetings and questions, with no selected MCP connection. The canonical harness emits public root deltas; a bounded phrase buffer selects safe sentences. Fish's TTS socket accepts incremental text and returns PCM. Reset, tool status, user interruption or mismatch with the committed answer invalidates the preview. Complex/factual/tool-bearing responses remain committed-only; generalized model-token speech is not yet qualified.

The orb displays draft captions, consumes only provider-final non-degraded user turns as agent inputs, ignores acknowledgements, and stops speech on the provider's user-turn signal. One follow-up may wait. Mute replaces raw input with silence, drops queued turns and invalidates the observed open turn. Accepted canonical work is shielded from audio-socket cancellation; existing session reauthorization and request receipts still govern execution. No promise of completion after session revocation; reconcile in chat, never automatically replay.

Mock socket and browser frame tests are included. Live Fish credentials, actual network and acoustic echo tests, interruption/turn accuracy, multilingual quality, real spend-limit enforcement, longer sessions, Android, full end-to-end regression and production qualification remain release gates. No production or staging settings were changed.

Provider protocols: https://docs.fish.audio/api-reference/endpoint/websocket/asr-realtime.md and https://docs.fish.audio/api-reference/endpoint/websocket/tts-live.md.

### Conversational hardening increment

Optional API-only settings: `DRAGONZPYDER_FISH_ASR_MAX_SECONDS` (default 60, range 30–300) and `DRAGONZPYDER_FISH_ASR_IDLE_SECONDS` (default 25, range 10–120 and no more than the duration). Malformed settings fail closed. The existing five-minute session authority remains unchanged; elapsed setup time may shorten the usable recording window. The proxy accepts the bounded evaluation window, with no automatic reconnect or extra provider session. At the maximum 300-second setting the existing 3/12 daily grant limits imply nominal recognition exposure of 15 minutes per owner and one hour globally per UTC day (about $0.065 and $0.26 respectively at the January 2027 rate), excluding other calls, rounding and provider policy changes. This is an application estimate, not a verified invoice or provider hard cap.

ASR tracks provider-reported speech starts and recognition watermarks. A recoverable engine error clears the draft; a degraded commit cannot execute. Language codes are carried as optional metadata, not forced language selection. Recognition ends on provider-reported lag above the code threshold (currently five seconds at a reported watermark). Explicit phrase flush events can reduce synthesis delay; their effect on natural prosody and first audio must be measured. Idle closure has an actionable UI state and never silently reopens a billable connection. These changes have mock regression coverage but still require CI, actual credentials, physical-device and cost qualification. Longer grants, automatic resumption, generalized early speech, echo cancellation qualification and native Android remain unfinished.
