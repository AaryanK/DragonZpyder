# Native Workspace authoring qualification

Production regression (2026-12-13): spreadsheet with 211 formulas, 46 error cells, no charts and incorrect relative references; document without native headings/tables; presentation with blank slide. This is artifact readback evidence, not root-cause traces.

## Current implementation

- Native structured authoring: Docs title/subtitle/heading/body; Sheets grids, formulas, inputs, charts and conditional formatting; Slides native styled text and card shapes. Existing exact raw provider requests remain supported.
- Bound ordered batches, preflight size/schema checks, stable original-request ledger stages and whole-plan digest. Stop on unresolved writes; retain resource ID and completed-batch count. Provider batches are independently atomic, not a transaction across the entire plan.
- Resource identity checks, formula error detection, missing formula/grid evidence, exact planned cell/formula/text comparison, optional independent numeric assertions, feature counts, blank-slide and off-canvas geometry checks.
- Schema-aware bounded sheet-range verification, with incomplete results never represented as complete; separate read-only verification for existing native files.

## Release gates

1. All changed code and integration tests green; validate package/runtime imports and PostgreSQL replay fences.
2. Real authorized Drive/editor tests: native creation, existing file edits, provider approvals, uncertain mutations, multiple batches, continuation, resource/account mismatches, large readbacks, and correct file delivery.
3. Full authoring capabilities: native Docs tables and diagrams, page layout and pagination; presentation visual variety, actual rendering and bounded repair; richer Sheets formula-generation and independent scenario perturbation/calculation oracles.
4. Verify actual rendered pixels from provider export or equivalent authoritative render using approved compute/vision; structural and geometry checks are not visual approval.
5. Exact external-effect reconciliation on timeout after commit, including lost create identity, provider-specific proof and recovery. Integrate #404 and transport/media work before merge. No automatic uncertain mutation replay, permission expansion or deployment.


## Provider contracts

The official MCP references document repeated string field masks for Sheets and Slides, and nested content resources for editor reads. The verifier handles these shapes while checking the exact live schema. Docs does not currently advertise a field-mask input. Drive create supports Office uploads, but native conversion with full visual verification requires the separately qualified artifact-binding path in #404; native pre-generated IDs are not supported. References:

- https://developers.google.com/workspace/sheets/api/reference/mcp/tools_list/get_spreadsheet
- https://developers.google.com/workspace/slides/api/reference/mcp/tools_list/read_presentation
- https://developers.google.com/workspace/docs/api/reference/mcp/tools_list/read_doc
- https://developers.google.com/workspace/drive/api/reference/mcp/tools_list/create_file


## SaaS forecast regression

The structured `saas_forecast` template generates shared editable assumptions, three independently calculated scenario worksheets and a dashboard with native charts. Its formulas use current-row coordinates, and a separate numeric recurrence supplies more than 80 expected-cell checks including customer counts, ending cash and KPIs. It explicitly distinguishes ending MRR from revenue recognized over the average customer count. Default assumptions are hypothetical. No live financial data or mutation of user assumptions is required to test the numerical oracle.


## Professional templates and safe visual rendering (2026-12-14)

- Nine versioned built-in profiles: executive report, technical whitepaper, proposal, memo, letter, board presentation, technical presentation, financial model, operations tracker. Native local PDF/DOCX/PPTX/XLSX and structured Google authoring use compatible profile settings. Local reports have editable cover and header/footer fields, table styling and margins; Google Docs profiles apply native text and paragraph styles, not identical pagination.
- Native slide card layouts include comparison, two-by-two grid and stack. Layout geometry is not proof of readability.
- The isolated Office render tool converts selected or same-run DOCX/XLSX/PPTX to PDF in a fresh LibreOffice profile, then rasterizes individual pages with PyMuPDF. The source digest, page count and image digest are returned. Use the existing authorized vision review with the exact image digest; review again after revision. No unrestricted template downloads or arbitrary template engines.
- Package preflight rejects active and linked content, unsafe archive names, DTD/entity declarations, macro parts and excessive expansion. Plain embedded XLSX chart workbooks receive recursive inspection. Structured spreadsheet formulas use a local function allowlist; raw authorized MCP calls retain their existing capability and are not protected by that compiler.
- Render only inside the existing network-isolated computer. Direct fixture tests use synthetic files, not private user files or production credentials. The renderer is compatibility evidence, not a native Google export. Authenticated Google rendering, exact external mutation recovery, broader document templates, automatic repair orchestration and full production qualification remain release gates. No merge or deployment.

## Native Google PDF rendering adapter

Google documents the reviewed Drive read `download_file_content` with fileId and exportMimeType and a base64 FileContent response (https://developers.google.com/workspace/drive/api/reference/mcp/tools_list/download_file_content). A dedicated foreground preview tool uses the selected Drive account and original approval ledger, verifies exact ID and PDF MIME, and stores bounded decoded bytes as an intermediate same-run artifact; binary content is not presented to the model. The 170 KB decoded cap conservatively respects existing namespace transport limits. Actual export/render and provider approval continuation must be qualified with live authorized accounts. Larger exports remain explicitly unsupported by this adapter; no broader network allowance or response limit increase is introduced.


## General-purpose everyday authoring expansion (2026-12-14)

- Structured native Google Docs sections now accept level 1–3, flat list_items, optional list_style (bullet or numbered), and page_break_before. Apply list requests after all text insertion with exact UTF-16 ranges; reject tabs/newlines that would shift the plan. Verify list membership, requested heading styles, page breaks and content on readback.
- Native Google Slides accept freeform editable text/card elements with explicit bounded point geometry, font size, boldness and non-overlap checks. Cards remain available. Read back exact element text; geometry checks do not establish visual approval, arbitrary image/diagram support or exact typography.
- Native Google Sheets support custom pixel column widths, frozen columns and a basic filter on the data range. Read back filter, width and frozen-column metadata, including inventory/striped reads for large grids.
- Downloadable PDF/DOCX use heading levels, list items, and explicit section page breaks. DOCX independently reopens and checks native list styles and requested section breaks. XLSX may name the primary worksheet rather than requiring Data; quality evidence follows the actual primary sheet. Existing format schemas and publication remain intact.
- Agent skill and tool descriptions expose these features. Regression cases cover correct and missing readback, invalid inputs, actual PDF/DOCX rendering and named worksheet evidence.
- Live Google tables and diagrams, richer Office block ordering and editing, custom media, automatic bounded visual repair, large export transport, authenticated approvals/delivery and reconciliation with #407 remain release gates. New tests have been added; no claim of success before exact-head CI. Do not merge or deploy.


## Bounded authoring preflight and repair expansion (2026-12-14)

- Structured Google plans now reject requested features they cannot generate before any file creation. Readback arguments and planned striped fallback requests are validated against the discovered editor schema before creation; unsupported features must use a separately authorized capable route, not a silent downgrade.
- Structured Google formula admission rejects quoted external workbook references, broken error literals and unbalanced delimiters, and allows additional common local calculation functions. Downloadable XLSX supports absolute/mixed local references and additional verified aggregate functions, preserving original Excel formula text. Neither is a universal spreadsheet engine; external references, arbitrary add-ons, broad cross-workbook formulas and unsupported evaluator expressions remain outside the respective structured boundaries.
- Native Slides and editable local PPTX elements use bounded conservative text fitting before rendering. No text is dropped; impossible layouts fail preflight rather than reducing native text below its floor. This heuristic cannot prove font fidelity, clipping, intended word wraps or actual visual correctness.
- Office rasterization emits source-bound near-uniform-page diagnostics, including non-white blank pages, as an advisory. The receipt explicitly does not establish visual verification. Reopen, render and review the actual revised bytes.
- End-to-end automatic render/inspect/repair/re-render orchestration, authoritative native Google rendering, approval continuation, exact delivery, independent calculation coverage, general layout and feature completeness remain qualification gates. No merge/deployment or new permissions.


## Source-bound automatic document review and repair (2026-12-14)

- Existing computer_review_render supports file_id, optional expected source hash and an explicit repair flag for PDF, DOCX, XLSX and PPTX. It uses existing isolated page rendering, image byte verification and the metered vision tool; page assessment requires an actual persisted media receipt and a strict bounded verdict.
- An explicit one-cycle repair uses only the same run's encrypted native editor source, and can only switch the renderer-owned compact layout profile. It cannot accept model-supplied source edits, change facts or formulas, rewrite an uploaded document, modify a remote Workspace resource, or replay an uncertain mutation. The revised bytes are structurally checked, privately rendered and visually assessed before immutable publication and storage readback. The original remains accessible.
- Current media grants allow up to four reviewed pages in review-only mode, or two pages per version when repair is requested. Existing quotas and execution deadlines still apply; incomplete coverage, near-uniform ambiguity, unsupported defects and unknown publication return explicit non-success. The authorized native Google export can be reviewed as a PDF; it cannot be repaired in place by this local tool.
- Downloadable XLSX now calculates every admitted formula with the bounded local evaluator even without declared independent expected values. Known calculation failures prevent publication; separately report calculated results versus independently checked expectations. No claims of full Excel formula engine coverage or cached calculation results.
- Unit regressions cover the repair decision cycle, receipt/identity binding, incomplete coverage, unknown publication and content preservation across four formats. Local orchestration tests passed against exact source blob 8ad2383b50ead11c14fb1d145872098ef2365fce. Exact-head full CI and authenticated integration remain required. Core inference, context and shared retry middleware are unchanged; no merge or deployment.


## Expanded authoring qualification (2026-12-14)

- Native Docs: page size, orientation and margins; up to four editable tables/linear process diagrams per plan. Tables require explicit multi-batch authorization, exact empty-skeleton readback, then reverse-index content population. Actual Google provider behavior must be tested; a mismatched skeleton must stop without guessing indexes.
- Local XLSX: workbook-wide bounded calculation and dependency oracle for cross-sheet arithmetic, exact lookup, conditional aggregation, text/statistics/finance functions. It is not a universal Excel implementation; unsupported functions and approximate lookups fail closed. A targeted exact-source workbook smoke test passed on evaluator blob 17d7c482483a595f01b6389205418f0b4e5977d1 before the subsequent approximate-lookup guard change.
- Presentation: adaptive grids, native editable process arrows, explicit freeform reflow and readback. Local PPTX repair reflows supported elements, avoids protected chart/title regions and corrects low contrast. PDF/DOCX/XLSX wide-table repair changes layout/printing without changing text, numbers or formulas. No candidate is delivered as verified until the existing review gate passes. Unsupported visual defects remain explicit.
- Large-document coverage: optional `continue_review` accumulates up to 100 actual page observations across individually authorized runs, retaining the existing four-call vision budget per run. Immutable artifact, renderer and review criteria identify the ledger; media receipt persistence is mandatory. Requires the additive conversation database migration `20261214_document_visual_pages.sql`, **not applied**. Large-document automatic repair across runs remains unqualified; immediate repair retains the bounded two-page-per-version contract.
- Added regression fixtures for native table placement, process layouts, large review windows, wide repair, collision/contrast correction and calculation boundaries. Full exact-head CI and authenticated create/edit/read/export/delivery on the actual provider are still release gates. Do not merge, deploy or apply the migration independently. No shared inference, context-management, retry or authorization changes.


## Durable multi-run document repair and integration regression

- Large native documents now support continue_review=true with repair=true. Once all original pages have qualifying persisted observations and repairable defects, the existing native renderer stages exactly one immutable candidate in quota-bound encrypted artifact storage, marks it intermediate and suppresses normal generation events. Reserved internal candidate names cannot be designated final. The original must remain explicitly selected or same-run authorized, have a native encrypted editor source, and retain its exact digest.
- Candidate page review uses the existing metered vision and isolated computer grants. Full coverage of the candidate, not the original, is mandatory before publication. The final copy uses a deterministic ID and exact storage readback; previously published bytes can be recovered without creating a second copy. No replay of pending/unconfirmed publication. Intermediate candidate storage consumes quota, and a final copy also consumes quota. Unsupported defects, missing source, quota failures, renderer changes and ambiguous receipts remain non-success.
- Page identity is included in each visual request so identical pages still have independent observations. Durable reads join the original artifact and persisted returned vision attempts; mismatches cannot qualify.
- Added mocked end-to-end staged repair and native Docs foreground phase/guard tests plus real isolated PostgreSQL page-evidence tests. These tests must pass exact-head CI; they do not constitute authenticated Google provider acceptance. No production migration was applied; the actual provider and integrated repair transport/storage behavior must still be qualified. No merge/deploy, changes to core inference/context management or shared retry middleware.


## Conversational budget workbench and future media action contracts (2026-12-26)

The reviewed Web GenUI v7 `budget_workspace` schema is a client-rendered
workbench, not a workbook generator or an external banking integration. The
model provides bounded categories and integer minor currency amounts. The
client presents editable category/type/plan/scenario rows, local exact
minor-unit calculations, two-scenario balance comparisons and live expense
bars. It can be nested at a state-path-compatible depth or docked into the
existing adaptive workspace. Incomplete, duplicate or hidden nonzero rows
prevent saving.

Persistence reuses four fixed-length, typed conversation datasets (category
labels, category types, planned values and scenario values); removing a row
clears its hidden slot. The user reviews the exact visible rows, then explicitly
confirms a single existing batch write. All four known revisions, including
unchanged companion datasets, are included as compare-and-set fences. The
server validates owner, conversation, completed originating request, widget path
and schema digest, and either commits the batch with exact readback or rolls it
back. A conflict or uncertain outcome requires readback/review before retry.
There is no new API, schema migration, model call, bank/account action or
generated script/CSS.

`surface_web_describe(component=media_timecode)` exposes a versioned **proposed
action inventory only**, not a registered executable surface tool. Supported
audio/video artifact previews already offer manual browser controls; no
conversational seek, play/pause, timecode receipt or Blender editing is claimed.
The inventory describes future exact artifact/revision-bound playback
inspection, local seek/play/segment preview, reviewed edit proposal, and
separately approved immutable artifact publication. Timecodes are finite
integer milliseconds checked against a measured duration; stale selection,
revision mismatch, unknown duration and arbitrary command/script inputs must
be rejected. Future adapters can connect an approved editing plan to existing
authorized media or Computer capabilities without allowing a model to bypass
the platform. Playback observation is not proof the user heard or saw media.
