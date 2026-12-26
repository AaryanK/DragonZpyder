# web/frontend/tests

Browser-level frontend regression specs.

Read [repository instructions](../../../AGENTS.md) and [codebase navigation](../../../CODEBASE.md). See the [implementation guide](../../../docs/codebase/IMPLEMENTATION.md) and [complete baseline file inventory](../../../docs/codebase/FILE_INDEX.md). This is a navigation note, not proof that a feature is enabled or deployed.

| Local file | Navigation | Evidence |
| --- | --- | --- |
| [`chat-editorial.spec.js`](chat-editorial.spec.js) | Test target: chat editorial.spec; inspect assertions and fixtures for the exact contract. | Indexed |
| [`native-routing.spec.js`](native-routing.spec.js) | Test target: native routing.spec; inspect assertions and fixtures for the exact contract. | Indexed |
| [`sso-login-entry.spec.js`](sso-login-entry.spec.js) | Test target: sso login entry.spec; inspect assertions and fixtures for the exact contract. | Indexed |
| [`ui.spec.js`](ui.spec.js) | Test target: ui.spec; inspect assertions and fixtures for the exact contract. | Indexed |
| [`voice-browser-fallback.spec.js`](voice-browser-fallback.spec.js) | Test target: voice browser fallback.spec; inspect assertions and fixtures for the exact contract. | Indexed |
| [`voice-orb.spec.js`](voice-orb.spec.js) | Test target: voice orb.spec; inspect assertions and fixtures for the exact contract. | Indexed |
| [`workspace-center.spec.js`](workspace-center.spec.js) | Test target: workspace center.spec; inspect assertions and fixtures for the exact contract. | Indexed |

V2 regressions in `ui.spec.js` cover compact phone layouts and account menu access; `native-routing.spec.js` covers identity-derived initials and the unavailable-chat submission guard. These are mocked browser tests, not production qualification.

V4: native routing fixtures use the actual new rail (Apps, Tasks, Files), and conversation selection targets the sidebar button rather than the duplicated header title. V3-only drawer/layout checks use `/app?ui=v3`; V4 tests exercise phone/desktop rail, composer, context panel and mocked revisioned appearance sync. No production API or paid inference in these fixtures.

V4 secondary navigation regression checks use embedded region or legacy dialog according to entry path; Computer test checks the dedicated workspace and return to chat.

V4 secondary pages: Memory, Approvals and Customize use existing authorized operations; settings uses responsive card layout. Personal project folders are owner-scoped, additive PostgreSQL storage with authenticated CRUD and assignment; folder deletion preserves conversations; no folder-based execution authority. CI and production checks pending.

V4 canonical shell regression covers the four-card welcome, current navigation item and explicit V3 rollback. Existing mobile scroll and offline-disabled assertions recognize either welcome variant. Integrated execution and visual comparisons pending.

The project fixture also exercises V4 sidebar navigation and verifies a draft survives opening the Tasks workspace from the composer. No paid inference or actual scheduling occurs.

The assistant panel regression switches between Assistant and Context and verifies draft retention when returning to chat.

Native-routing fixtures now assert workflow output cards attach to their actual response without duplicating conversation-level inventory; phase timeline distinguishes accepted, running (last recorded), and waiting phases. The New task entry returns focus to the chat composer. Tests use synthetic fixtures and do not perform real scheduler mutations.

V4 secondary workspace fixtures cover file category and layout switching, provider search and existing selected-account chat dispatch, read-only memory recall filtering and exact-action approval review. Fixtures do not connect actual external accounts or mutate production memory.

The project fixture also verifies persisted folder visibility and expandable empty-folder presentation after returning to chat.

The V4 Computer fixture exercises read-only recorded allocation counts, refresh and return to chat; it does not allocate a sandbox or verify live runtime health.

Declarative response fixture verifies valid metrics, local checklist state, malformed schema fallback and absence of generated links. No live inference is performed.

Version-2 browser fixture renders three dashboards covering twelve types, checks exact numeric data and responsive stacking, exercises fixed-operation calculation and local form reset, and ensures invalid nesting, actions, arbitrary formulas and zero-total compositions are not rendered. No actual model inference or external execution.

Governed-reply fixture covers choices, form and checklist staging, invalid action keys/version nesting, preserved existing drafts, draft isolation and restoration on chat navigation, and exactly one request only after explicit Send with the original conversation ID and reviewed draft.

The version-4 live records fixture covers all five fixed source projections, user-initiated GET, rejection of arbitrary endpoint/source/version, no credential or private chat title rendering, stale-data clearing, native workspace navigation and conversation isolation. All source payloads are synthetic fixtures, not actual authenticated production reads.

Widget memory regression covers exact receipt and conversation isolation, explicit remember/forget, restoration on navigation, free-text exclusion, no agent submission and clearing on page reload.

The shared action review fixture verifies explicit inline load, rejected model-injected authority fields, dismiss/confirm, exact backend digests and rotated question answers, CSRF, unconfirmed response handling, isolation on conversation navigation and Apps cancellation. Uses synthetic approval responses, not a live external provider.

A controlled ReadableStream fixture verifies incomplete/complete presentation fences, provisional labels, suppression of action/receipt widgets while streaming, reset and final authoritative receipt rendering with no unsolicited approval request. No live model/provider inference is performed.

Frontend contract regressions cover long CRLF GenUI messages and long provisional streams while retaining malformed widget rejection, plus origin-scoped workflow failure receipts and duplicate suppression. These are mocked browser fixtures; live acceptance and CI pending.

GenUI composition fixtures assert that a widget appears between its surrounding prose, neutral placeholders replace unfinished/deferred UI JSON during streaming, the fourth valid block remains unmounted, and final-only action/evidence panels never execute during preview. CI pending; no live inference.

Mocked browser fixtures cover stale MCP refresh retaining selection, expired account recovery controls, and visible background result read failure followed by explicit read-only retry without inference or duplicate receipt. No live OAuth, paid dispatch, or deployment in these fixtures. CI pending.

Recurring/event task browser fixture covers authenticated owner-record rendering, exact readback before explicit activation/cancellation, CSRF, and distinction between confirmed local cancellation and unconfirmed scheduler deletion. Synthetic responses only; no live Hatchet dispatch. CI pending.

Canonical native voice browser fixture tests session start/end and AudioWorklet setup without WebRTC plus fail-closed readiness. Synthetic API/audio fixtures, not real speech acceptance.

Native approval inbox fixture checks user-initiated inline load, exact trusted receipt filtering and canonical account-wide inbox without automatic mutation. No live external action in tests.

First-paint regression: `app-boot.spec.js` tests the compiled /app prerender before JS, authenticated V4/theme hydration under delayed synthetic reads, responsive layouts, Activity refresh/new-tab and invalid panel locators, failure recovery, explicit V3 and no-JS fallback. This is browser-fixture testing, not live production verification.


### Reviewed memory and project management

native-routing.spec.js includes synthetic mobile memory consent/profile failure and keyboard project deletion tests for dependency block, stale review, confirmation and retained chat. No production user data or actual live mutations are used.



[frontend-diagnostics.spec.js](frontend-diagnostics.spec.js) exercises synthetic opted-in navigation, refresh and safe browser issues, declined consent and responsive Admin timeline.
