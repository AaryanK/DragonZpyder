# Conversational voice rollout

## Scope and authority
Preserve the existing VoiceOrb, canonical authenticated Personal chat, request ledger, MCP grants, and session cancellation semantics. Voice is a surface, not another autonomous agent. Keep raw audio ephemeral. Do not treat stopping speech as cancellation of a committed action. No silent replay, provider escalation, or paid subscription.

## Implemented in first slice
- Actionable microphone absence/permission/device-loss messages and retry in the existing orb.
- Explicit stop-speaking action; cancel local audio and prefetched segments, preserve committed answer, resume capture after an echo guard.
- Fish S3 Pro Free development-only, opt-in utterance synthesis through the existing provider gateway. Not a streaming integration. Provider requests use the exact free model header, a separate key and a configured licensed reference voice. No paid fallback.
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
