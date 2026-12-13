# Native Workspace authoring qualification

Production regression (2026-12-13): the generated spreadsheet had 211 formulas, 46 error cells, zero charts and incorrect relative references; the document lacked native headings and tables; the presentation contained a blank slide. These findings are artifact readback evidence, not root-cause traces.

This change adds bounded readback checks to the existing composite creation tool, preflights the existing action size limit before creating a file, preserves resource IDs, and attempts a safe read when population is uncertain. It does not authorize replay or claim semantic correctness.

Remaining gates before production: authenticated Google Docs/Sheets/Slides acceptance, bounded/paginated readbacks for large files and provider schema variants, multi-batch resumable authoring, independent calculation oracles (including scenario perturbation and expected values), native diagrams and visual rendering/repair, exact mutation reconciliation and delivery, existing-file editing coverage, and CI. The separate objective recovery PR must be reconciled before merge. No permission or scope expansion.
