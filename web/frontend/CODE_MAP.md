# web/frontend — navigation

React/Vite UI, prerender scripts and browser tests. Browser voice uses the canonical session contract; the retired LiveKit browser adapter and its orphaned npm packages are no longer included.

Start at [CODEBASE.md](../../CODEBASE.md), [file inventory](../../docs/codebase/FILE_INDEX.md) and [execution flows](../../docs/codebase/IMPLEMENTATION.md). For current checkout-specific symbols, dependency candidates and tests, generate the source index. Keep this guide current with changes to this directory.

## Child directories

- [scripts](scripts/)
- [src](src/)
- [tests](tests/)

## Files

| Path | Responsibility / navigation | Evidence |
| --- | --- | --- |
| [`PROTOTYPE-REVIEW.md`](PROTOTYPE-REVIEW.md) | Documentation: PROTOTYPE REVIEW; check date and canonical status. | Indexed |
| [`README.md`](README.md) | Documentation: README; check date and canonical status. | Indexed |
| [`UI-1-RELEASE.md`](UI-1-RELEASE.md) | Documentation: UI 1 RELEASE; check date and canonical status. | Indexed |
| [`account.html`](account.html) | Navigation hint: account; source behavior not independently reviewed. | Indexed |
| [`admin.html`](admin.html) | Navigation hint: admin; source behavior not independently reviewed. | Indexed |
| [`app.html`](app.html) | Navigation hint: app; source behavior not independently reviewed. | Indexed |
| [`index.html`](index.html) | Navigation hint: index; source behavior not independently reviewed. | Indexed |
| [`package.json`](package.json) | Data/configuration fixture: package; inspect schema and consumers. | Indexed |
| [`playwright.config.mjs`](playwright.config.mjs) | Navigation hint: playwright.config; source behavior not independently reviewed. | Indexed |
| [`vite.config.js`](vite.config.js) | Navigation hint: vite.config; source behavior not independently reviewed. | Indexed |

Reviewed entries are source-inspected summaries; indexed entries are navigation only. Neither proves deployment.

## Workflow execution analysis

- [NativeGoals.jsx](src/NativeGoals.jsx): owner-scoped workflow list/detail polling; recorded node state, timing, attempts, diagnostics, receipt and artifact inspection; legacy serial labels; selected-run refresh.
- [WorkflowReview.jsx](src/WorkflowReview.jsx): layered dependency graph and local, non-executing revision editor. Finite pure DAG preview is gated by recorded readiness or an existing DAG record; other workflows remain serial.
- [transcript-store.js](src/transcript-store.js): exact server proposal metadata validation, including the finite DAG branch and timing shape.
- [native-routing.spec.js](tests/native-routing.spec.js): synthetic owner/browser contract for fork/join, diagnostics, keyboard/mobile and updated detail. This does not establish live parallel execution.
