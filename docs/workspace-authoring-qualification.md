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
