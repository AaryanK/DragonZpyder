# DragonZpyder

**The model supplies intelligence. The user supplies authority. The platform enforces the boundaries.**

DragonZpyder is a model-independent agent operating and execution platform. It brings together AI models, authorized tools, adaptive interfaces, secure computing and durable workflows so people can turn intent into useful, inspectable work without being locked into one model.

[Website](https://dragonzpyder.xyz/) · [Open Personal](https://dragonzpyder.xyz/app) · [API reference](https://api.dragonzpyder.xyz/docs) · [Architecture](docs/universal-harness-v4.md) · [Issues](https://github.com/AaryanK/DragonZpyder/issues)

## Product direction

| Experience | Purpose | Status |
| --- | --- | --- |
| **DragonZpyder Personal** | Everyday research, creation, connected apps, code and supported tasks through a polished workspace. Curated models and model-specific qualification are the direction; advanced controls are optional. | Personal workspace released; qualification ongoing |
| **DragonZpyder Developer** | Distinct OpenRouter-powered Playground to configure, test, evaluate and deploy custom agents using shared infrastructure. | Planned / in development |
| **Platform services** | Authenticated APIs, SDKs and MCP interfaces, executable capability search, secure computer execution and durable workflows. | Existing foundations; broader interoperability and SDK coverage in development |

Personal does not expose the entire experimental model catalog by default. The Developer direction includes isolated workspaces, versioned agent configurations, reproducible evals, telemetry and controlled promotion, rollback and revocation. Planned access is bounded free experimentation, followed by an explicit BYOK or metered infrastructure choice; no automatic paid conversion. Limits, pricing and launch availability are not yet commitments.

**Release status:** the Personal web workspace is released; individual capabilities depend on account entitlement, provider configuration, authorization and runtime. A merged commit or passing CI is not proof of production readiness. Verify the deployed revision and end-to-end outcome evidence.

## What you can do

| Capability | Experience |
| --- | --- |
| Multimodal conversation | Chat, research, uploaded material, image and voice inputs where supported |
| Artifact creation | Generate and reuse documents, spreadsheets, presentations and media through supported tools; preview files in the library |
| Connected applications | Authorize supported Google Workspace services, GitHub and other apps; discover and invoke eligible tools through MCP or native integrations |
| Computer execution | Run Python and shell in isolated compute; inspect published artifacts and allocation records |
| Durable workflows | Request supported scheduled and multi-stage execution; inspect task history and outcomes |
| Adaptive workspace | Task-oriented layouts, interactive components, supported file editors, projects and appearance settings |
| Context and control | Account-scoped conversations, available memory, permissions, approvals and recorded execution activity |

Provider-specific restrictions, background authorization, file formats and workflow limits still apply. The computer view is not a live remote desktop or machine telemetry monitor.

## Architecture

```text
 Web / native clients / authorized API callers
                    |
           Identity + sessions
                    |
      DragonZpyder agent harness
        Deep Agents + LangGraph
                    |
       Model and capability routing
        /        |        |        \
   Models     MCP/apps   Sandbox   Media/files
                    |
       Execution records and artifacts
                    |
    Hatchet / PostgreSQL / object storage
        Execution telemetry and observability
```

DragonZpyder owns Personal identity, sessions and intelligence. The shared harness coordinates model calls and authorized capabilities rather than depending on one model or protocol. Hatchet handles durable dispatch; PostgreSQL persists state and metadata; isolated compute executes code; object storage handles binary artifacts. External capability providers own their own data, membership, permissions and application policies. Integration does not grant implicit cross-tenant authority.

See [AGENTS.md](AGENTS.md), [Universal Harness V4](docs/universal-harness-v4.md), [platform ownership](docs/platform-ownership.md), [codebase guide](CODEBASE.md), and [security baseline](docs/security-baseline.md) for engineering contracts and constraints. Historical design documents may describe earlier implementation milestones; use current source and verified deployments for release decisions.

## Repository map

| Path | Responsibility |
| --- | --- |
| [web/frontend](web/frontend/) | React/Vite web workspace, marketing pages and account UI |
| [web/main.py](web/main.py) | FastAPI web delivery and governed API routing |
| [api/main.py](api/main.py) | Authenticated inference and platform API |
| [api/agent_platform](api/agent_platform/) | Harness, capability discovery, MCP, execution, artifacts and durable workflows |
| [identity](identity/) | Identity contracts and implementation |
| [docs](docs/) | Architecture, ownership and security documentation |
| [api/tests](api/tests/) | API and harness regression tests |

## Develop and test

The actively integrated branch is **`develop`**. GitHub's default branch is **`develop`** ; do not infer the deployed revision from the branch name. Production services may also be **pinned to specific commits** even when their configured branch is `develop`.

### Frontend

Node.js 22 is the build toolchain. Production serves the compiled React/Vite output from FastAPI rather than running the Vite development server.

```bash
git clone https://github.com/AaryanK/DragonZpyder.git
cd DragonZpyder
git switch develop

npm --prefix web/frontend install
npm --prefix web/frontend run build
npm --prefix web/frontend test
# Optional local frontend preview (backend-dependent features need their services)
npm --prefix web/frontend run dev
```

See [frontend instructions](web/frontend/README.md). A compiled local frontend alone does not create an authenticated account session or supply live provider credentials.

### FastAPI services

Use Python 3.12 and isolated environments. These are **developer smoke tests**, not instructions to expose private endpoints publicly.

```bash
python -m pip install -r api/requirements.txt -r web/requirements.txt pytest

python -m pytest -q \
  api/tests/test_fastapi_gateway.py \
  web/tests/test_fastapi_web.py
```

The web server is launched from `web/` as `uvicorn main:app`, and the inference API from `api/` as `uvicorn main:app`, with separate environment configuration. The inference API's health check may correctly report `unconfigured` when no provider credentials are supplied.

### Agent harness and persistence tests

```bash
python -m pip install -r api/requirements-agent.txt pytest
cd api

pytest -q \
  tests/test_personal_mcp_bridge.py \
  tests/test_harness_v2.py
```

The [API CI workflow](.github/workflows/dragonzpyder-api.yml) additionally launches **disposable PostgreSQL** to test checkpoint restart, concurrent goal fencing, two-wake Personal receipt persistence, replay rejection and cross-user isolation. Those PostgreSQL tests require their CI database and are not part of the no-database smoke command. Provider/model calls are not required by these tests.

**No setup step here authorizes writing to a real user's connected account.** Do not put live tokens in source, browser bundles, test fixtures or agent prompts.

## Deployment and security model

Railway currently hosts **separate** DragonZpyder Web, inference API, agent worker, Hatchet and database services. The Web and API each use explicit root directories and startup commands. A merged commit should be checked against the **actual deployed commit SHA**, not inferred from the branch name.

The agent, MCP, personal delegated execution, schedule registration, model spending, computer execution and mutating tools have independent gates. Their default-off behavior is intentional:

- **Human authority:** authenticate an actual Personal user and separately verify Workspace membership where applicable; neither the LLM nor a caller-provided user ID grants access.
- **Tool authority:** resolve authorized capabilities for the authenticated user and workspace, validate server-side on every call, and reject cross-user data and unauthorized writes.
- **Persistence:** checkpoint messages by a user-and-conversation-isolated key; record immutable goal identity, wake sequence, tool receipts and terminal state in PostgreSQL.
- **Execution:** use Hatchet for scheduled tasks; registration alone does **not** install a cron or authorize background access.
- **Costs:** run inference through an authenticated metered gateway, cap work and model calls, and add end-to-end atomic parent/child budgets before enabling general parallel paid work.
- **Approvals and evidence:** consequential actions require policy/approval paths; a model's completion statement is not independent verification.
- **Revocation and privacy:** expiration, sign-out or revoked capability must prevent later use; memory/history deletion and cloud/local disclosure need explicit lifecycle policies.
- **Computer access:** do not interpret a connected workspace sandbox adapter as permission to control the user's personal machine.

For current security and ownership details, see [security baseline](docs/security-baseline.md), [platform ownership](docs/platform-ownership.md), [agent harness notes](api/agent_platform/AGENT_HARNESS_V3.md), and [long-horizon canary specification](api/agent_platform/REAL_LONG_HORIZON_STAGING.md). Some older engineering notes describe earlier branches; use current source, CI, and deployment evidence to resolve their historical status.

## Development priorities

- Qualify Personal models against actual task outcomes, tool reliability, GEN_UI compatibility, safety, latency and cost.
- Build a distinct Developer Playground with bounded experimentation and secure BYOK/metered resource governance.
- Standardize model-independent GEN_UI schemas and authorized action bindings.
- Index executable capabilities for MCP search; expose authenticated discovery and execution to compatible external agents.
- Strengthen durable DAG workflows, checkpoint recovery, idempotency, approvals and cancellation.
- Simplify the shared harness and platform APIs; improve tenant isolation, resource accounting and outcome evidence.

See current pull requests and the canonical architecture for implementation milestones. Roadmap items are not represented as released capabilities.

**Connect intelligence. Preserve agency. Verify results.**
