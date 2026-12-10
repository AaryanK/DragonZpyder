# web/frontend/scripts

Frontend build validation, prerender and desktop/markdown checks.

Read [repository instructions](../../../AGENTS.md) and [codebase navigation](../../../CODEBASE.md). See the [implementation guide](../../../docs/codebase/IMPLEMENTATION.md) and [complete baseline file inventory](../../../docs/codebase/FILE_INDEX.md). This is a navigation note, not proof that a feature is enabled or deployed.

| Local file | Navigation | Evidence |
| --- | --- | --- |
| [`check-build.mjs`](check-build.mjs) | Navigation hint: check build; source behavior not independently reviewed. | Indexed |
| [`prepare-desktop.mjs`](prepare-desktop.mjs) | Navigation hint: prepare desktop; source behavior not independently reviewed. | Indexed |
| [`prerender.mjs`](prerender.mjs) | Navigation hint: prerender; source behavior not independently reviewed. | Indexed |
| [`test-desktop.mjs`](test-desktop.mjs) | Navigation hint: test desktop; source behavior not independently reviewed. | Indexed |
| [`test-markdown.mjs`](test-markdown.mjs) | Navigation hint: test markdown; source behavior not independently reviewed. | Indexed |

`prepare-desktop.mjs` generates DragonZpyder brand sizes from `../src/dz-mark.svg`; only the unrelated Operly brand remains a pinned network fetch. `test-desktop.mjs` verifies asset structure and manifest compatibility.

## OpenRouter-only voice (preferred gated transport)

The browser uses local AudioWorklet energy-based utterance detection, OpenRouter Whisper Large V3 Turbo STT, the canonical authenticated chat graph, and Kokoro 82M / af_alloy MP3 playback. No LiveKit service, Deepgram account, or extra paid subscription is required for this path. The same OpenRouter account can supply the existing DRAGONZPYDER_AGENT_MEDIA_OPENROUTER_API_KEY; the verified non-resetting cap (at most $0.50 for the initial rollout) and persistent usage ledger remain mandatory. Configure DRAGONZPYDER_OPENROUTER_VOICE_ENABLED only after applying the native voice, modular voice and OpenRouter voice SQL migrations, enabling the native chat request ledger, and verifying provider key and budget. Optional LiveKit and native realtime adapters remain separately gated. Speech is request-based per detected utterance and per committed answer segment, not continuous streaming STT or token-to-audio. Barge-in stops playback, but an accepted request is not automatically replayed or replaced. Voice sessions are limited to five minutes and twenty turns, four speech segments maximum per response. Long responses remain in chat. Native Android and measured live latency remain unqualified. No deployment, migration or paid calls performed.

## Opt-in isolated staging acceptance

`npm run acceptance:live` runs a real Chromium password login and native HTTP isolation checks, without mocked routes. It requires `DZ_ACCEPTANCE_ENVIRONMENT=staging`, `DZ_ACCEPTANCE_ORIGIN` (HTTPS hostname containing a staging label), `DZ_ACCEPTANCE_SHA` (the exact 40-character integrated Web/API commit), and two distinct expiring operator-test credentials (`DZ_ACCEPTANCE_EMAIL_A`, `DZ_ACCEPTANCE_PASSWORD_A`, `DZ_ACCEPTANCE_EMAIL_B`, `DZ_ACCEPTANCE_PASSWORD_B`). Provision these in a separate staging identity database; never copy production database URLs or credentials. Supply through protected environment variables, not command arguments or source control. Install Chromium using `npx playwright install chromium`.

Default `DZ_ACCEPTANCE_CASE=auth` uses real owner-scoped test-file publication/readback, second-owner denial and invalid CSRF rejection; no model inference. Explicit `computer` adds one real browser chat request, request-ledger readback, independent arithmetic and artifact-byte/digest verification, and cross-owner request/chat/file denial. Explicit `voice` adds one canonical session, an operator-supplied non-sensitive `DZ_ACCEPTANCE_WAV`, expected phrase `DZ_ACCEPTANCE_EXPECTED_TRANSCRIPT`, provider STT, committed agent receipt, actual MP3, browser decode and hangup. It does not verify physical speaker output or live microphone capture. Real paid cases require separate budget-limited provider and runner credentials. The runner never retries mutations; failure is a nonzero exit. Test-file cleanup and logout are attempted; unconfirmed cleanup fails acceptance. No secrets or raw response bodies logged.

Before running, confirm Railway staging Web and API use this exact candidate, separate staging-only databases, private network destinations, provider budget limits and isolated runner; staging Web refuses native proxying to a public/default API. Run auth against the candidate, then computer and voice individually. Exercise rollback on staging only: record the previously healthy Web/API/worker deployment IDs and commit, restore the compatible baseline using Railway, verify the baseline health/auth and owner isolation, redeploy candidate and repeat. Railway metadata and actual browser results must both be retained. Merely running the script against an unrelated revision is rejected; the script does not itself change deployments.
