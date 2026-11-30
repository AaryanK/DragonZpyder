# DragonZpyder — repository instructions

Before changing agent/runtime, tools, providers, media, filesystem, workflows, identity, or clients, read [the canonical Universal Harness V4 contract](docs/universal-harness-v4.md) and [platform ownership](docs/platform-ownership.md). Apply these instructions across the repository. For implementation, inspect current source, pending PRs, dependencies and tests; historical docs are evidence, not authority on present runtime.

- Mission: humans express objectives; DragonZpyder orchestrates available intelligence and authorized computing resources to deliver verified work. It is not merely chat or coding.
- Retain Deep Agents + LangGraph as the one core harness; use LangChain middleware, backend and skill primitives. Hatchet handles durable dispatch; PostgreSQL stores state and metadata; gateway routes/meters models; object storage stores binary artifacts. Do not introduce competing frameworks, planners, queues or voice agents.
- Generalize capability discovery and execution across MCP/API, native files/sandbox, programmatic tools, browser/GUI, media and specialist models. Reuse existing components before adding dependencies.
- Keep Personal identity and intelligence owned by DragonZpyder; Operly owns business tenancy, authorization, data, policies and application-specific workflow execution. Never infer workspace authority from a Personal login.
- Enforce trusted identity, scope, live authorization, consent, approval, idempotency, atomic budgets, bounded execution, cancellation and verifiable receipts. Never expose secrets in model context, checkpoints or sandbox; never execute untrusted commands on the API host.
- Use real sandbox/artifact readback and objective-specific oracles. Test unauthorized access, revocation, replay, restart, cancellation and budget exhaustion. Do not claim deployed or verified features from source, mocks, green CI, or assistant prose.
- Implement V4 in small dependency-ordered PRs. Keep the architecture document and status current as changes land. Confirm actual deployed SHA and acceptance evidence before claiming production readiness. Preserve rollback and do not remove live dependencies prematurely.

Do not treat a design decision as authorization to enable production flags, incur unapproved paid tests, deploy services or widen permissions.

## Mandatory codebase documentation maintenance

- Start implementation work with [CODEBASE.md](CODEBASE.md), the relevant directory guide, [execution flows](docs/codebase/IMPLEMENTATION.md), [file inventory](docs/codebase/FILE_INDEX.md), and a fresh source index. These do not replace the canonical goal or relevant source/tests.
- **Every implementation, test, configuration, schema, interface or infrastructure change must update codebase documentation in the same PR.** Record each changed, added, renamed or removed path explicitly in [change records](docs/codebase/CHANGES.md), with actual responsibility/behavior, reason, affected callers/dependencies, authorization or failure boundaries where relevant, tests and verification status. Keep the file inventory and directory guides current; update execution flows and CODEBASE.md when relationships or entrypoints change. Pure documentation changes need no recursive change record.
- Document substantive new or changed modules with accurate module/public-interface docstrings or nearby explanatory notes. Do not merely restate code or label inferred behavior as verified. Regenerate the checkout-specific source index using `python scripts/build_codebase_index.py --directory /tmp/dragonzpyder-codebase`; use generated directory and file pages to locate symbols and references. Do not commit secrets, user content or runtime data.
- The documentation CI gate requires path-specific change records, complete current tracked-file inventory and folder guides, and produces an index from the exact checkout. Fix stale records or missing coverage before declaring work complete. A passing structural gate does not certify semantic accuracy or deployment. Keep mission and V4 acceptance criteria unchanged unless explicitly authorized.

## Frontier evaluation maintenance

Keep `/tests` aligned with the canonical harness capability inventory. Preserve regression cases, distinguish generated prompts from independently verified outcomes and mark blocked or untested capabilities explicitly. Use synthetic account fixtures for MCP, record the exact deployment and provider evidence, and separate actual elapsed durable workflows from simulated clock or acknowledgment tests. Export available trace timestamps, receipt IDs, and missing/truncated evidence; do not claim access to private model reasoning or unrestricted tool payloads.
