# web/frontend/src

Fish realtime voice optionally acknowledges a server-issued audio receipt after browser Web Audio scheduling. This confirms scheduling, not audible playback, and adds no new HTTP request.

## Frontier observability and saved-memory probe

The coverage table maps reported boolean runtime flags to fixture families; unmapped flags are explicitly shown, and no flag or mapping proves execution. The opt-in saved-memory probe seeds a synthetic random secret, submits a new chat with only the lookup topic, verifies a memory_search receipt and the returned secret, and attempts deletion in finally. Failed cleanup is visible and the exported memory ID can be used for reconciliation. The All selection excludes hour/day deferred fixtures; select frontier-deferred explicitly for these. Server-observed UTC progress timestamps, terminal queue-loss metadata and client capture timestamps are public root projections, not exhaustive tool execution traces. Build and live checks pending.


## 2026-11-30 — Frontier acceptance increment

The existing lab adds 400 generated cases (8,000 total), plus an operator-configured two-account MCP test. Select `frontier-reconciliation` for six native-language randomized CSV reconciliation tasks with independent exact artifact bytes. Select `frontier-deferred` for a three-phase dependency workflow; case indices cycle through 1-minute, 60-minute and 1,440-minute initial delays. Run long delays individually; record case and origin request IDs and use persistent workflow lookup after actual elapsed time. Phase-only verification after reload does not certify the original scheduling receipt. Select Frontier MCP only with dedicated synthetic read-only accounts, two reviewed capability names and independent expected bytes; distinct direct tool aliases are required, and generic invocation without per-account evidence is not a pass. Event timestamps are client receive times; backend event streams can be incomplete. Failed-assertion categories are symptoms, not proven root causes. No external event trigger, forced restart, live voice device coverage or general objective verifier is claimed. Paid dispatch requires existing explicit confirmation. CI and live verification are pending.

## Multilingual acceptance lab

Select Multilingual (all capabilities) and All languages, then 120 cases for one case in each of the 15 language/input profiles × eight capability families. Select a specific language and eight cases for a focused pass. Use 240 multilingual cases to exercise both simple and complex routing per profile. Unicode exact-text files are byte-verified; structural document receipts do not establish visual script rendering or response fluency. Research direct-source evidence depends on the acceptance repair. All requests retain existing paid-run confirmation and account storage limits.



## 2026-11-29 — Acceptance lab V2

Historical acceptance lab V2 (before shadow retirement): 30 families × 200 = 6,000 cases. First batch defaults to one per category. Adds independent randomized text/CSV/PDF/DOCX/XLSX/ZIP uploads, exact secret readback with inspect_attachment, automatic Python and text artifact fixtures, native PDF/DOCX/PPTX and four-format artifact pack checks (authenticated download SHA-256 plus native structural receipts), reasoning/authoring route tier and actual gateway model receipts, and Jev shadow candidate plus metered decision receipt checks. The retired shadow benchmark is no longer offered; former routing fixtures now verify the configured route and metered model receipts rather than experimental tiers. No cross-document semantic or visual quality claim, or live qualification. Uploaded fixtures are retained and count against storage; use a dedicated account. Ledger recovery verifies completed responses without resubmission.


React source, UI components, runtime context, markdown and voice renderer.

Read [repository instructions](../../../AGENTS.md) and [codebase navigation](../../../CODEBASE.md). See the [implementation guide](../../../docs/codebase/IMPLEMENTATION.md) and [complete baseline file inventory](../../../docs/codebase/FILE_INDEX.md). This is a navigation note, not proof that a feature is enabled or deployed.

| Local file | Navigation | Evidence |
| --- | --- | --- |
| [`AccountTemplate.jsx`](AccountTemplate.jsx) | Navigation hint: AccountTemplate; source behavior not independently reviewed. | Indexed |
| [`HomeTemplate.jsx`](HomeTemplate.jsx) | Navigation hint: HomeTemplate; source behavior not independently reviewed. | Indexed |
| [`NativeMcpCenter.jsx`](NativeMcpCenter.jsx) | React first-party OAuth MCP connection UI; CSRF-protected requests and opaque selected aliases, never bearer credentials. | Reviewed |
| [`PersonalTemplate.jsx`](PersonalTemplate.jsx) | Navigation hint: PersonalTemplate; source behavior not independently reviewed. | Indexed |
| [`VoiceOrb.jsx`](VoiceOrb.jsx) | React-owned voice interface/lifecycle and artwork renderer integration; visual canvas does not request microphone itself. | Reviewed |
| [`WorkspaceCenter.jsx`](WorkspaceCenter.jsx) | React account-scoped workspace center and same-origin API requests; includes native MCP UI. | Reviewed |
| [`WorkspaceControls.jsx`](WorkspaceControls.jsx) | Accessible modal focus and progressive-disclosure chat controls, command palette, capture/add menus and desktop install; delegates to existing adapters. | Reviewed |
| [`admin.css`](admin.css) | Responsive operations navigation, tables, metrics and distribution bars. | Indexed |
| [`admin.jsx`](admin.jsx) | Read-only operations console: usage, Railway deployments, bounded traffic, failure-group/request drill-down, checkpoint evidence and model/deployment log-correlation anchors. | Indexed |
| [`main.jsx`](main.jsx) | React mount/hydrate entrypoint selecting page by route. | Reviewed |
| [`markdown.js`](markdown.js) | Navigation hint: markdown; source behavior not independently reviewed. | Indexed |
| [`pages.jsx`](pages.jsx) | React page selection and compatibility-adapter orchestration. | Reviewed |
| [`runtime.jsx`](runtime.jsx) | Shared JSON transport, immutable workspace store and request consent. | Reviewed |
| [`workspace-controller.js`](workspace-controller.js) | Lifecycle-owned transport, request ledger, workflow watch and compatibility bridges. | Reviewed |
| [`voice-canvas-renderer.js`](voice-canvas-renderer.js) | Navigation hint: voice canvas renderer; source behavior not independently reviewed. | Indexed |
| [`voice-orb.css`](voice-orb.css) | Stylesheet: voice orb; inspect selectors and importing page. | Indexed |
| [`workspace-center.css`](workspace-center.css) | Stylesheet: workspace center; inspect selectors and importing page. | Indexed |

## V2 foundation

- `dz-mark.svg`: canonical monogram consumed by the desktop asset build and Android resource generation.
- `UiIcon.jsx`: outline icon geometry, used by the Personal shell and workspace controls.
- `PersonalTemplate.jsx`: compact shell; preserves controller IDs. React owns identity and chat capability presentation; the workspace controller owns request transport.

`NativeGoals.jsx` renders first-party goal list, wake counts, receipts and explicit cancellation through the existing owner-scoped API. `NativeMcpCenter.jsx` provides the native connections/goals navigation; no legacy execution fallback.

V2 shared tokens live in `design-tokens.css`; `ui-preferences.js` defines a versioned allowlisted browser-local presentation contract and `AppearanceSettings.jsx` is its user-facing editor. Account synchronization and agent-mediated updates require a separate authenticated API, preview/approval and rollback contract.

The chat no longer owns a duplicate credential form. `workspace-controller.js` redirects known signed-out sessions to the canonical account entrypoint and shows a retry state for connection failures. `AccountTemplate.jsx` uses compact utility layouts; the sidebar prioritizes chat and capability navigation.

## Modular streaming voice

The optional modular route uses LiveKit WebRTC, Deepgram Flux STT and Aura streaming TTS, with no separate reasoning model. The canonical chat ledger and owner-scoped harness execute completed transcripts; original session authority is checked repeatedly. The browser prefers modular when the operator flag is enabled. Existing realtime transport remains independently gated. The worker uses a dedicated internal service credential and room nonce, not user cookies. Configure LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET and DRAGONZPYDER_VOICE_WORKER_TOKEN; worker additionally needs DEEPGRAM_API_KEY and DRAGONZPYDER_VOICE_API_ORIGIN. Apply the modular voice session migration after the native voice migration before enabling DRAGONZPYDER_MODULAR_VOICE_ENABLED. The duration/session quotas are admission bounds, not a verified provider-dollar ceiling. No live call, production migration or deployment has been performed. Full confirmed answer playback is streamed by TTS, but agent generation is not yet streamed into TTS; interruption does not replay an accepted task. Android modular transport and latency benchmarks remain pending.

## OpenRouter-only voice (preferred gated transport)

The browser uses local AudioWorklet energy-based utterance detection, OpenRouter Whisper Large V3 Turbo STT, the canonical authenticated chat graph, and Kokoro 82M / af_alloy MP3 playback. No LiveKit service, Deepgram account, or extra paid subscription is required for this path. The same OpenRouter account can supply the existing DRAGONZPYDER_AGENT_MEDIA_OPENROUTER_API_KEY; the verified non-resetting cap (at most $0.50 for the initial rollout) and persistent usage ledger remain mandatory. Configure DRAGONZPYDER_OPENROUTER_VOICE_ENABLED only after applying the native voice, modular voice and OpenRouter voice SQL migrations, enabling the native chat request ledger, and verifying provider key and budget. Optional LiveKit and native realtime adapters remain separately gated. Speech is request-based per detected utterance and per committed answer segment, not continuous streaming STT or token-to-audio. Barge-in stops playback, but an accepted request is not automatically replayed or replaced. Voice sessions are limited to five minutes and twenty turns, four speech segments maximum per response. Long responses remain in chat. Native Android and measured live latency remain unqualified. No deployment, migration or paid calls performed.

## Transport-neutral voice session contract v1

All supported clients use the same backend: authenticated session creation at POST /v2/personal/voice/sessions; POST /v2/personal/voice/sessions/{session_id}/turn with event_id, base64 audio, format and explicit sample_rate/channels when using raw PCM; POST /v2/personal/voice/sessions/{session_id}/speech/{event_id}/{index} returns the committed answer segment as MP3; POST /v2/personal/voice/sessions/{session_id}/end revokes session authority. Existing provider-specific paths remain compatibility aliases. Browser and native Android/iOS clients use existing DragonZpyder session and CSRF authentication. An authenticated user may explicitly create a short-lived, session-only external bridge grant with source=discord, telephony or external and delegate=true. Return the grant once; pass it as Authorization: Bearer <grant> only to that session's endpoints. Store only a digest; validate original account/session authority on each call. No account mapping from untrusted channel IDs, no login cookie sharing, no arbitrary tool or model authority. The bridge integration must obtain user authorization and protect the token. The backend accepts canonical mono 16 kHz WAV, PCM signed little-endian 16-bit mono/stereo at 8/16/24/48 kHz, and mono G.711 mu-law/A-law at 8 kHz; converts to mono 16 kHz WAV before the same metered OpenRouter STT/harness/TTS path. Each utterance is 0.15–30 seconds. Opus/RTP/WebSocket packet framing, jitter buffering, per-speaker segmentation, consent and output re-encoding belong in transport adapters. These adapters are not implemented by this change. MP3 is the common egress; voice bridges decode/resample for their own transport. Session lifetime and quotas are unchanged. No deployment or paid testing performed.

Admin console also renders internal native product/harness aggregates, daily inference usage and trace filtering/pagination; production verification pending.

Resources and Traffic history sections use bounded fixed provider queries, time-series SVG charts and table readbacks; external schema/credentials and live production verification pending.


### Admin account analytics

The native admin activity report reads aggregate account states, native signup counts and unexpired session counts using the existing restricted identity database role in a read-only transaction, excluding operator test identities. Distinct request owners are counted across the selected interval, not by summing daily counts. Sessions are not devices or online presence; device/country/referral data are not provided by these stores. No new grants or credentials. CI and live data verification pending.


### Recent client distribution

Recent traffic now projects Railway clientUa to coarse device, OS and browser/client counts for the bounded deployment request sample. Unknown or ambiguous UA is explicitly classified; no raw UA or IP is emitted or stored. Request counts are not device or user counts. No country lookup or acquisition tracking; Railway edge region is not visitor country. Source field documented at https://docs.railway.com/cli/logs; credential-backed provider verification pending.


### Runtime configuration control

Admin Configuration compares reviewed source gate names with API/Web process state and Railway desired-state projection for API/Web/Worker. Existing admin token authenticates API read; native allowlist and same-origin CSRF protect a narrow API-only Railway upsert of web search, fetch, and native chat memory recall. Default-on memory recall retains existing consent and saved-memory management; no permission or budget bypass, no secret or arbitrary variable editor. Railway accepts desired state, not proof of rollout; process SHA and flags refreshed separately. Audit records go to server logs, not an immutable audit ledger. Worker live state and exhaustive repo-wide capability inventory remain pending. Existing project tokens are required on Web; no token creation or live configuration change performed.


### Operations overview and inventory

Add a first-page coverage overview with independent provider checks, GitHub develop tracked-tree inventory with filtering and pagination, optional deployed commit metadata, runtime API literal gate references, bounded campaign tags and optional local MMDB country lookup. Countries are coarse estimates from Railway edge logs, no external IP lookup or raw IP response; requires separately provisioned licensed MMDB path. No data mutation or paid inference by overview. Provider metadata is best effort and not proof of health. Source inventory is not exhaustive behavioral proof. CI and live checks pending.


Expand historic and recent HTTP analytics to selected public services in both DragonZpyder and Operly; fixed project/service allowlist, no arbitrary provider targets. Overview checks history separately for each. Tests cover rejection of unknown project and private service selections. Production verification pending.

`AccountTemplate.jsx` owns the React DragonZpyder identity flow for both account entry URLs. The chat and marketing visual changes were reverted to the PR base; visual changes are limited to the account interface. Legacy active runtime compatibility is separate from credential collection.

The auth-only layout uses `AccountTemplate.jsx` and `web/account.css`; password reveal is React-owned, Google signup availability remains controlled by the identity endpoint.


### Harness test surface

PersonalTemplate and the workspace controller expose native capabilities and request cancellation; engineering tests live at /tests. The user explicitly sends drafts and grants existing per-request consent; no synthetic tools, alternate runtime or flag changes. Browser tests and live acceptance pending.


### Operator acceptance lab

`admin.jsx` selects the native-admin-only `/tests` route and renders the 2,400 generated synthetic cases. Explicit start, configurable bounded concurrency, public SSE evidence, request-ledger reconciliation and JSONL export use the existing Personal chat API. Browser session only; no automatic execution on load or retries. Production acceptance pending.

The acceptance lab interleaves case families in All mode: the first 12 cases contain one of each family, and the batch preview shows exactly how many cases of each family will be selected. Single-family filters retain ascending case order.

Acceptance lab fixtures use numeric expected markers, required successful/failed tool names, and authenticated file readback with SHA-256. These assertions are not general objective verification; spreadsheet/media checks currently establish byte integrity and declared format only. The selected operations must be advertised by the API.

Workbook acceptance checks exact Data!A1, A2 and A3 formula against a bounded owner-scoped readback in addition to downloadable byte integrity. Native computer failures include a typed admission/execution category; the fixture cannot substitute a different runtime.

The workflow acceptance categories cover immediate multi-tool orchestration and two-phase native scheduled work. Scheduled tests use a single serial lane, read persisted receipts and verify artifact bytes; export the origin request UUID to recheck a goal after refresh. Polling stops after six minutes or an uncertain state; actual scheduled work can continue. This does not simulate a forced worker restart.

The acceptance lab exports per-origin gateway observations and shows actual model distribution, known provider cost and missing usage counts. Inspect a fixture for individual calls and refresh persisted receipts after a durable phase. Admin Inference calls offers recent observations and UUID search; Langfuse Traces remains the separate trace viewer. Historical requests before the correlation rollout cannot be reconstructed from the new fields.

The acceptance lab adds a separate native shell family (3,000 total fixtures, 15 families), and uses typed spreadsheet generation without unnecessary VM opt-in for its supported XLSX fixture. Admin Product & harness shows current sandbox hold exposure, unknown-ID count and configured limits. This is reservation exposure, not provider billing.

V3 foundation: `PersonalTemplate.jsx` and `workspace-controller.js` expose compact tools, independent voice and request cancellation plus trusted output cards. `NativeMcpCenter.jsx` displays connection service errors without enabling or impersonating providers. UI remains backed by owner-scoped APIs.

`NativeGoals.jsx` now renders native workflow activity from the owner-scoped list and existing phase receipts in addition to scheduled goals; a 15-second visible-view refresh does not dispatch work.

`NativeMcpCenter.jsx` adds a read-only Library view (search, generated/uploaded filter, authenticated downloads). `WorkspaceCenter.jsx` routes native library navigation without introducing new backend storage.

Test account storage shows owner file count and byte quota, paginated ready files, downloads and explicit selected generated-file deletion. No automatic cleanup; deleting a file removes binary readback while historical receipts remain. Persistent fixtures supply explicit schema fields and distinguish known failed scheduling from uncertain pending work. Admin Product & harness shows live image-key admission without generating images.

## V4 Luminous migration (first increment)
`PersonalTemplate.jsx` retains existing state, DOM IDs, authenticated requests, voice, artifacts and consent; adds desktop rail, mobile dock and a truthful computer availability panel. `UiIcon.jsx` supplies navigation glyphs; `design-tokens.css` owns scoped glass and dark form rules. V4 is the matching server/client default; a content-free boot scaffold covers selection/theme restoration, and `?ui=v3` alone selects the explicit rollback. See the V4 shell presentation boundary in the implementation guide for remaining compatibility dependencies. No new API or native Android functionality in this increment. Build, browser and device tests pending.

## Account appearance increment
`ProductAppearance.jsx` consumes the first-party GET/PATCH contract and polls on visible screens; `AppearanceSettings.jsx` saves account preferences through the same endpoint as the harness. The V4 shell reads the persisted result and never writes arbitrary CSS. V3 device-local fallback remains. Mobile left navigation falls back to the bottom dock. Live and browser verification pending.

V4 secondary surfaces: native Tasks, Activity, Files and Apps can render inside the Personal shell via NativeMcpCenter embedded mode; legacy modal remains for V3. Computer page displays real capability availability only; direct VM controls and metrics not implemented. Chat DOM stays mounted while secondary pages are active.

V4 secondary pages: Memory, Approvals and Customize use existing authorized operations; settings uses responsive card layout. Personal project folders are owner-scoped, additive PostgreSQL storage with authenticated CRUD and assignment; folder deletion preserves conversations; no folder-based execution authority. CI and production checks pending.

## Canonical Luminous shell increment
`LuminousShell.jsx` owns the presentation shell and prototype-inspired welcome; `PersonalTemplate.jsx` supplies navigation and chat callbacks, retains the live composer/transcript and secondary surfaces, and keeps the `?ui=v3` rollback. The four quick actions enter the existing chat prompt path and are disabled when sending is unavailable. No standalone demo records or simulated API are imported. Scoped styling lives in design-tokens.css. CI and authenticated browser fidelity remain pending.

The V4 chat sidebar follows the consumer prototype's compact heading and search, with an authenticated project management shortcut and icon-led conversation rows. The composer opens the existing Tasks workspace without submitting or discarding the draft. Actual project folder contents remain in the Projects workspace; no demo list or speculative data is shown. V3 remains available unchanged.

The Luminous assistant/context pane now consumes actual runtime state and draft/request/approval counts. Links use the shared V4 navigation callback, and the Context view does not substitute fake memories or activity.

The V4 transcript displays response-local artifacts only when a validated row explicitly carries the file metadata. Unassociated files remain in conversation outputs; already rendered progress cards are not duplicated inline. Artifact preview/download uses the existing owner-scoped path. Tasks and Activity use recorded workflow/goal state cards and phase plan/receipt timelines. New task returns to chat rather than bypassing the harness or scheduling authorization.

V4 Files displays real inventory as grid/list with extension-based categories, search, source filter and sorting; preview, attachment and revision behavior is unchanged. Apps displays actual connected accounts and reviewed providers with search and existing authorization controls. Memory uses explicit recall consent, storage/recall counts and search; no global preference is fabricated. Approvals displays the current queue and exact-action review with the existing authority boundary.

The V4 sidebar loads owner-scoped project folders and conversation links using the same project inventory endpoint as the project manager. The sidebar remounts when returning from management, so changes are reread; failures are displayed rather than fabricated.

Computer workspace reads recorded owner allocation counts through the first-party Personal endpoint and refreshes while visible. Counts are not live CPU/storage telemetry, and the screen has no direct terminal or session mutation. Existing governed chat and published-file paths remain authoritative.

`GenerativeUI.jsx` recognizes complete top-level `dz-ui` fenced v1 objects only in completed V4 assistant Markdown. Valid bounded metrics, bars and local checklists render through trusted React; malformed, unknown and excess blocks remain code. Original response stays canonical. No generated HTML, network calls, tool actions or durable local widget state.

Version 2 expands GenerativeUI to twelve types. Metrics/bar/checklist remain version-1 compatible; table, line, donut, timeline, cards, accordion, form, calculator and layout require version 2. Form fields: choice, toggle, range, text. Calculators use sum, product, difference, ratio or percent_change only; a zero denominator yields unavailable. Layout: one or two columns, up to four validated children, no layout child; stack on mobile. JSON is parsed only from complete top-level dz-ui fences (max three), no arbitrary execution or server actions. The original Markdown is retained, generated text is escaped, charts expose numerical values, local state is not saved. See harness.py for the semantic selection and exact schema guide.

Version 3 adds reply_choices, reply_form and reply_checklist for structured follow-up questions. Their visible values are validated and serialized into an editable chat draft only on "Review reply in composer". NativeTranscript passes a trusted origin-bound callback; workspace-controller refuses stale, busy, archived, recovery, mesh and nonempty-draft/attachment/consent cases. Explicit Send is required through the existing chat path. No widget invokes a tool or sends a request, grants approval, or persists selection state. Earlier versions remain supported.

Version 4 adds live_records panels for workflows, files, projects, computer and connections. LiveRecords.jsx owns the five fixed same-origin GET routes and validated projections. The widget initiates reads only after user action in the visible native originating chat; data clears on context change and errors. No raw provider content, credentials, arbitrary query or direct action is allowed; the user can open the corresponding native workspace. Source labels/read time distinguish retrieved records from generated content. Earlier schema versions remain supported.

WidgetState.jsx adds explicit Remember/Forget controls for receipt-bound checklist, calculator, choice and non-text form values. State survives chat navigation within the current signed-in tab, not reload or sign-out. Keys include the exact widget schema and position; ambiguous history has no receipt identity. No localStorage, account storage, free-text memory or automatic submissions.

Version 5 adds the top-level action_review component, backed by shared McpActionReview.jsx in native Apps and inline chat. Explicit load displays real account-wide approval records; existing exact digest, CSRF, user confirmation and provider-question endpoints remain authoritative. No model-supplied execution fields or automatic retries. Ambiguous outcomes require authoritative refresh. Earlier versions remain compatible.

Version 6 supports provisional read-only static widgets from complete streaming fences and exact execution_records panels bound to final current-response backend receipts and existing public lifecycle events. Preview resets and final reconciliation use existing SSE; interactive/live/action widgets wait for final text. Raw connector data and arbitrary tool queries are not exposed.
## 2026-12-10 — Frontend contract fixes

GenUI normalizes CRLF and accepts up to 131072 response characters; the controller uses the same bounded provisional limit. Per-widget limits and final-only execution controls remain unchanged. Workflow failure receipt IDs use the canonical `workflow-result:<uuid>:failure:<sequence>` shape and display as needs attention in their originating chat. CI pending.

GenUI composition preserves the original prose/widget order for independently renderable prose sections. Reference-style definitions retain combined prose. Recognized incomplete and final-only valid panels show neutral streaming placeholders, while malformed and excess blocks remain literal. The three accepted-block budget is shared by provisional and final rendering. CI pending.

Connected Apps now uses the existing shared JSON/CSRF client and workspace-owned session catalog rather than global selection events. Recorded inactive account states and scope strings are visible; failed reads preserve last verified selections as stale until a full read succeeds, with backend authorization still authoritative. Background receipt polling explicitly marks stale selected-chat data and permits read-only retry. CI pending.

`NativeTriggers.jsx`: Tasks uses canonical recurring/event list/read endpoints and explicit review of existing records before confirm/cancel. No client scheduler, new trigger plan creation, fabricated next-run times or automatic mutation replay. See the implementation guide for readiness and authorization boundaries. CI pending.

Native browser voice uses the canonical session contract exclusively; ordinary text chat no longer contains retired voice dispatch. Canonical readiness gates the launch control. CI and live acceptance pending.

`transcript-store.js` owns native transcript and execution evidence independent of React. Native Approvals and trusted inline receipt review reuse the exact-action reviewer with explicit load and digest-backed decisions. Context Execution displays existing selected-transcript evidence; no speculative state. CI/live acceptance pending.

## Web Surface and GenUI v7
The same renderer accepts v7 text, scatter with exact accessible values, measured progress and layouts nested to depth three. The response budget charges one unit per widget plus one per eight data items, recursively for layouts, capped at 64. Existing byte limits and fallback behavior remain. Widget session memory accepts bounded nested paths. The Web chat harness discovers schemas with `surface_web_describe`. No custom JS runtime or Android renderer claim.

## HTML previews and evidence presentation
`NativeFileLibrary.jsx` reuses verified owner-scoped artifact bytes for bounded HTML visual, source and explicit interactive previews. No same-origin or parent action privileges; CSP limits resource loads, but the frame can navigate itself. `PersonalTemplate.jsx` normalizes known file links, shows recorded retrieval evidence only, explains empty tool receipts and places model routing details behind disclosure. Browser regressions and CI qualification pending.

UI08 adds bounded CSV grid editing, exact-source JSON field replacement and sanitized Markdown preview to `NativeFileLibrary.jsx`. The existing 64 KiB revision mechanism retains originals; no new backend permission or execution capability. Browser regression tests are committed but exact-head CI and live acceptance are pending.

## Explicit surface and tool outcome presentation
The Web request adapters explicitly mark Web chat; sharing a proxy does not imply Web. Transcript state stores the additive server-projected operation/outcome fields, and both execution cards and GenUI use the same labels. A provider response is not independent effect verification; waiting authorization and uncertainty remain distinct. CI/live qualification pending.

## Curated typography
The Web font catalog accepts bounded account preference IDs and supplies the same font stack to the picker and Web rendering. `fonts/README.md` lists pinned upstream blobs and notices. Font files are emitted by Vite and loaded on selection, not preloaded. Search and previews do not persist changes; existing revision-checked appearance save remains authoritative. Font styling may synthesize unavailable styles; Android requires its own rendering implementation.

## Web exploration widgets
Version 7 adds nested tabs, same-unit multi-series charts and local sortable/filterable data grids. All validate exact keys and consume the existing rendering budget. Keyboard tab navigation is supported; inactive panels unmount. Authored HTML frames request credentialless behavior where supported and deny camera, microphone, location and other delegated browser features; self-navigation remains possible and no tool or account authority is granted.

The Web schema guide is maintained in `api/agent_platform/surfaces/web.py`, registered through the server-owned Surface registry. The generic harness consumes only the selected surface's tools and guidance; transport adapters must explicitly identify the client.

### Frontend production-readiness increment
Submitted user text uses the existing neutral outer bubble; the inner content has no accent-derived fill or border. Recorded tool events now map to semantic activity labels and icons, aggregate routine calls across intervening operations, show at most six summary rows, preserve failure/authorization counts and provide full operations and technical diagnostics. Only actual recorded events are used. Artifact cards remain bound to published response evidence. Browser regressions cover accent isolation and long recorded execution. Live source-result cards, Android parity and authenticated acceptance remain separate gates.

Provider presentation uses `UiIcon.jsx`'s local mark and display-name helper in both app discovery and the quick-add picker. Unrecognized providers retain generic marks; authorization and discovery remain backend-owned. Compact menu descriptions are ellipsized, not allowed to overlap. Mocked and live verification pending.

`WorkspaceDesk.jsx` and `workspace-layout.js` are a candidate first-party research-desk presentation layer. They reuse the existing chat DOM, response widgets, recorded source hashes and project APIs; only user-selected project layout writes persist. The editable comparison copy and chat override are session-local. Browser fixture and signed-in acceptance remain separate.

Adaptive desk registry: trusted optional Files and Activity reuse recorded artifact cards and execution evidence. Automatic layouts are fresh final-response previews, reversible, disabled per chat on automatic cancel, never persisted without the existing save. Keyboard and drag order share the typed draft. No external renderer yet.

McpAppHost.jsx implements the official ext-apps 2.1.0 AppBridge over double opaque sandbox frames and a source-checked bounded relay. The browser never connects directly to the provider or receives OAuth credentials; only the authenticated host routes reviewed read calls. Up to two independent views per account picker; no writes or network permissions. Apps panel and catalogue reuse the same component. Disabled until backend host gate enabled and qualified.


### Reviewed memory and project management

Personal Memory separates saved records and verified consent, while ProjectDeletionReview.jsx renders a current impact preview and exact confirmed receipt. Unknown outcomes require inventory refresh; do not replay them. Both management surfaces use responsive V4 layout tokens.



[frontend-diagnostics.js](frontend-diagnostics.js) and [DiagnosticConsent.jsx](DiagnosticConsent.jsx) implement optional, server-consented browser diagnostics, independent of the request lifecycle; admin.jsx provides bounded session/request evidence.

The signed-in V4 Computer surface includes an explicit offline Chromium snapshot panel. It lists eligible HTML files among the latest 100 authenticated file records, asks the user to select a revision, and runs the fixed isolated screenshot endpoint only after **Render and save PNG**. The resulting image is displayed using the existing digest-checked owner artifact reader. No iframe, interactive browser, external URL, CDP transport or live desktop is exposed.
