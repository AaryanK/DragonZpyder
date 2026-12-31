# DragonZpyder React frontend

Admin request investigations show per-attempt lifecycle coverage independently from client first event, first content, result availability and applied timestamps measured since submit. Missing values are explicitly unknown.

React 19 + Vite 7 with Node.js 22 as the build-time toolchain. FastAPI
continues to serve the compiled frontend and private APIs in production.

## Source of truth

- `src/HomeTemplate.jsx` — canonical public landing page, Personal and planned Developer positioning, standalone branding, navigation and availability boundaries.
- `src/PersonalTemplate.jsx` — authenticated Personal workspace and voice interface, including compatibility surfaces.
- `src/AccountTemplate.jsx` — existing account, sign-in and signup forms.
- `src/pages.jsx` — page orchestration and transitional controllers.
- `src/runtime.jsx` — React runtime status components.
- `index.html`, `app.html`, `account.html` — **minimal Vite entry shells** with metadata
  and styles; page layout is NOT duplicated here.
- `scripts/prerender.mjs` — renders all JSX pages into HTML after Vite compiles them,
  maintaining meaningful content for first paint, crawlers, and no-JavaScript access.
- `web/dist` — build output; FastAPI serves only compiled pages/assets.

## Build and test

```sh
cd web/frontend
npm install
npm run build
npm test
```

The former `web/index.html`, `web/app.html` and `web/account.html`
files have been removed. Visual styles remain in `web/*.css`, and
historical authentication/chat/voice logic in `web/{account,app,mesh,companion,dictation}.js`
is loaded as a compatibility adapter after React hydration. Migrate
these controllers incrementally to React-owned hooks/components without
weakening the server-side auth, CSRF or permission controls.

Do not expose provider credentials via `VITE_` variables or browser bundles.

## Usage admin

`/admin` is a React page but the FastAPI server refuses to serve it without a
verified Operly account whose email is included in `DRAGONZPYDER_ADMIN_EMAILS`.
It does **not** expose the gateway's private admin token to the browser.

## Frontend V2 (first increment)

The local `src/dz-mark.svg` defines the shared DZ mark. The desktop preparation script generates favicon, logo and PWA icon sizes; Android derives its vector from the same master. The compact shell uses semantic light/dark tokens and outline icons. Keep compatibility IDs until controllers are migrated. Future increments: authenticated provider avatars (requires identity contract and safe image serving), React-owned state, remaining secondary surfaces, accessible responsive and visual regression qualification. Do not enable production capability flags in a presentation PR.


## Operations control center (source candidate, November 27, 2026)

The existing /admin page retains inference usage and adds lazy, read-only panels
for Railway deployment inventory (DragonZpyder and Operly), recent Web edge-log
samples, GitHub develop commits/PRs/CI, and Langfuse v2 observation metadata.
New endpoints require an allowlisted native DragonZpyder session; legacy-only
Operly login cannot read these panels. Each response is bounded, no-store,
uses fixed provider endpoints, and sends neither browser cookies nor provider
credentials to the frontend. No mutations or arbitrary provider queries.

Configure **Web service** secrets separately:
- DRAGONZPYDER_ADMIN_RAILWAY_DRAGONZPYDER_TOKEN and DRAGONZPYDER_ADMIN_RAILWAY_OPERLY_TOKEN:
  dedicated environment-scoped Railway project tokens, not a workspace token.
  The implementation performs only fixed GraphQL reads; provider tokens may
  carry broader authority and must remain server-side. Inventory IDs are fixed
  to the current production environments.
- DRAGONZPYDER_ADMIN_GITHUB_TOKEN: optional fine-grained repository read token
  for Contents, Pull requests and Actions; otherwise public API limits apply.
- DRAGONZPYDER_ADMIN_LANGFUSE_HOST, DRAGONZPYDER_ADMIN_LANGFUSE_PUBLIC_KEY,
  DRAGONZPYDER_ADMIN_LANGFUSE_SECRET_KEY: dedicated project credentials for a
  supported HTTPS Langfuse cloud origin; do not paste tokens into code.

Traffic is limited to 200 recent edge requests from the latest Web deployment.
Edge regions are not visitor countries; no raw paths, source IPs, unique users,
referrers or historical totals are inferred. Langfuse reads up to 50 recent
observations, excludes payloads and identifiers of users, and does not claim
complete coverage. No personal conversations, memory contents, secrets, or
workspace records are exposed. Support access to individual customer content
requires a separate durable audit, purpose/permission/retention controls and
authorization review. Future phases: durable aggregated traffic and geolocation,
resource time series, workflow health, trace pagination, identity aggregates,
correlation, and audited support access. CI and live credential-backed
validation are pending; do not claim production deployment or complete analytics.

### Product and harness activity

The native-admin operations tab proxies the existing independent admin service
token to /internal/admin/activity. This endpoint queries only static, aggregate
SELECTs against the existing agent database, with read-only transactions and
8-second source deadlines. It reports request states and UTC daily distinct
request owners, active conversation counts, workflow and Personal goal states,
recent native memory-entry counts and runtime initialization/capability flags.
These are not registered-account totals, historical imported conversations, or
verified execution results. Each missing table/source remains unavailable;
no identity DB role is widened. Existing usage summary adds UTC daily tokens,
provider cost, missing-cost counts, call failures and p95 inference duration.
Langfuse observation search and pagination remain metadata-only and use existing
LANGFUSE_BASE_URL/PUBLIC_KEY/SECRET_KEY on Web if dedicated overrides are absent.
The new operations path requires a stable ID from the verified native profile
and logs a hashed admin actor with the source on successful reads; this is
operational logging, not a durable support-content access audit. No customer
conversation or memory bodies are returned. No provider calls incur inference
cost. Additional tests assert bearer scope and protected Web proxying. CI and
credential-backed tests are required before claiming deployment.

### Historical traffic and resource metrics

The additional Resources and Traffic history sections request fixed Railway
GraphQL metrics over 1, 7 or 30 days with bounded sampling windows. Environment
and project IDs are fixed; service names are dynamically resolved from the
provider project. Resource data includes CPU, memory, disk and network summary
and time series grouped by service. HTTP histories include request count,
status buckets and duration percentiles for the native Web and API services
across deployments, within provider retention. No unique visitors, referrers,
visitor-country estimates, inferred zero intervals or billing charges are
derived from these sources. Existing latest-deployment traffic sample remains
a separate panel. Actual runtime credentials, schema compatibility and
production verification remain required; provider failures are not represented
as zero activity.


## Adaptive extensions SDK v1 (source candidate)

Extensions are installed per authenticated account in Projects → Extensions.
The manifest is a JSON object containing exactly these fields:

```json
{
  "sdk_version": 1,
  "identifier": "example.table",
  "version": "1.0.0",
  "title": "Example table",
  "description": "Local component",
  "capabilities": ["shared_table_read"],
  "html": "<p>Local component</p>"
}
```

The HTML resource is bounded to 256 KiB, reviewed by the installer, and
SHA-256 pinned. Install is disabled by default; enable explicitly. A changed
manifest must have a newer version and is disabled until reviewed and enabled.
Uninstall does not delete application data. There is no remote registry or
automatic installation, update, or host-code execution.

Use the MCP Apps SDK (bundle its app-side code into the HTML resource; external
network resources are unavailable). The existing opaque-origin MCP Apps relay
provides the initialized app bridge. A local app may call these host tools
only if declared and an application was explicitly selected when opening:

| Tool | Arguments | Result |
| --- | --- | --- |
| shared_table_read | empty object | Current bound table, role, revision |
| shared_table_stage | expected_revision, data | Staged replacement only; the trusted host reviews and applies separately |
| shared_table_stage | expected_revision, edits | Bounded zero-based cell edits against the last verified read; same explicit host review and apply |

Table data consists of columns with label and kind (text or number), and
rows of strings conforming to that schema. The server rechecks the current
extension revision, enabled state, declared capability, principal membership,
edit role, and application revision. No app ID can be selected by the iframe.
No provider tools, cookies, private artifacts, or chat history are granted by
the extension. Actual hostile-extension security qualification remains a
release gate.

## Authenticated collaboration qualification

Run `npm run acceptance:live` with `DZ_ACCEPTANCE_CASE=collaboration` and
the existing exact-SHA isolated staging configuration, including two expiring
operator-test identities. The runner creates and removes temporary shared data
and extensions. It verifies owner isolation, one-time invitation replay,
revocation, stale writes, disabled code, and host readback. The default staging
read-latency budget is 3000 ms for the 95th percentile of ten sequential reads;
override with DZ_ACCEPTANCE_READ_P95_MS only as a documented test budget.

Set DZ_ACCEPTANCE_DURABLE=1 and DZ_ACCEPTANCE_CONVERSATION_ID to a dedicated
fixture conversation to test a real scheduled wake after browser pages close.
Optionally set DZ_ACCEPTANCE_MCP_FIXTURE to JSON describing a disposable,
already-authorized, reviewed-read MCP fixture with provider_id, tool_name,
arguments, records_path (relative to the raw provider result), columns (literal
field/label/kind mapping), and expected_table. The workflow reads the real
schema, invokes the reviewed read, projects exact structured records, and
writes the disposable application with revision readback. This test must not
use customer data or production credentials. It is not evidence until executed
on the exact staging release.


### Cell edits and durable worksheet projection

An extension that declares both table capabilities may read its bound table,
then stage `{"expected_revision":3,"edits":[{"row":0,"column":1,"value":"12.5"}]}`.
Duplicate or out-of-range cells, invalid typed values, extra fields, no-op
patches, stale reads and viewer-role edits are rejected. The host materializes
the complete proposed replacement for explicit review. It neither expands
authority nor bypasses the existing server-side revision and membership checks.

For a reviewed durable chain, bind the exact structured record array from
an earlier read step into `workflow_dataset.records`. Supply literal
`labels`, `label_field`, `value_field` and `value_kind`. The pure tool
returns `{"values":[...]}` in the supplied order, rejecting incomplete,
duplicate or unexpected labels and invalid typed values. Bind
`["result","values"]` into an existing `workspace_values_update` with
the identical literal `expected_labels` and kind; bind the revision from
the same target's `workspace_values_get`. Under the existing write lock
the server verifies the actual saved worksheet schema digest and label
order. No provider is granted authority by projection. Existing provider
grants and explicit workflow confirmation remain mandatory.

### Spatial authoring and controls

Files → Create CAD solid generates a bounded rectangular prism in millimetres
using analytic planar STEP B-rep topology. Before enabling a local download,
the existing local Open CASCADE worker must import the STEP and return the
requested bounds. The source candidate is not a general-purpose parametric
CAD kernel, does not support arbitrary Boolean operations, and does not
overwrite or upload the original file. Kernel round-trip qualification is
required. Spatial inspection also accepts a finite local camera command
vocabulary through text and optional browser on-device English speech.
Speech is user-started, requires installed local support, never falls back to
cloud speech, and stops on visibility loss or close. Real microphone/camera
and assistive technology qualification remain necessary.


### Personalized task-native workspace

The existing Web workspace can use eight task categories: research, authoring,
analysis, engineering, business/no-code, learning, spatial and connected apps.
In a workspace, open **Personal task workspaces**, select a task type, preview
a layout, customize its native panels, and explicitly remember it. Preferences
are stored under the authenticated account's existing appearance revision.
Remove individual templates in the same control. Resetting appearance does not
erase the templates.

An explicit compatible saved task template can shape a fresh validated
structured result; optional structured-result discovery enables suggestions
without a saved template. Explicit chat/project layouts, user locks and
recorded application bindings take precedence. Templates contain layout only,
not response IDs, source data, credentials or execution grants. Feedback is
opt-in and category-specific. Local typed or optional on-device English voice
commands focus panels, restore all panels or preview task types, but never
save, submit, approve or execute. Native panels expose existing editors,
shared apps, reviewed extensions and bounded STEP authoring under their
existing authorization and integrity contracts. Full Android parity, broad
CAD authoring, physical assistive-device and real provider acceptance remain
release gates.


### Native MCP-backed adaptive workspaces

In Apps or a workspace's Interactive apps panel, choose an active connected
account and discover its native tools. The host lists configured read tools,
configured approval actions and, where the existing live-action gate permits,
live-discovered actions. A provider need not expose a ui:// resource. Opening
a tool fetches its exact current schema, without running it. Primitive fields
receive native controls; complex schemas use an explicit bounded JSON editor.
Provider-specific recorded cards, value matrices and generic structured record
tables are rendered from the returned read receipt. Three independent tools
may remain open, including across providers. A typed value may be staged from
a returned record into a compatible argument field in another tool; this
does not submit the destination operation. User confirmation and all existing
owner, account, schema, isolation and approval fences remain mandatory.
An assistant can propose a dockable `native_mcp_tool` version 7 component with
only a discovered account alias and exact tool name; it cannot provide the
schema, authority, initial arguments or automatic execution.

This uses the existing reviewed OAuth provider registry, MCP SDK/network
boundary, broker and one-shot approval ledger. It does not register arbitrary
server URLs or locally hosted engines and does not give ordinary native reads
background authority. Live-discovered unknown capabilities are never
classified as reads. External writes always prepare an exact approval here,
even if chat has routine foreground authorization.

Live qualification: use the existing staging runner with
`DZ_ACCEPTANCE_CASE=native-mcp`, a disposable operator-test connected account
alias in `DZ_ACCEPTANCE_MCP_ACCOUNT`, exact approved read tool in
`DZ_ACCEPTANCE_MCP_READ` and explicit nonsensitive fixture object JSON in
`DZ_ACCEPTANCE_MCP_ARGUMENTS`. Existing isolated staging origin,
exact-release SHA and two disposable identities are mandatory. The case
measures one actual provider read and checks CSRF, owner isolation and stale
schema rejection without executing an external mutation. UI and action tests
are separate browser/backend regression cases. Do not claim production or
specialist CAD/graphics support from a generic form; review each engine's
license, tenancy, endpoint, schema, domain adapter, state and artifact
round-trip, permissions, performance and authenticated acceptance first.

## Cross-service trace journal

With the existing structured-trace flag explicitly enabled, Web assigns edge and proxy identities, signs the private API parent, and asynchronously batches metadata into the API-owned journal. API ASGI captures arrival, response headers, first body and terminal send/disconnect; reviewed OTel spans correlate admission, inference, voice, MCP, research, storage, durable worker wake/scheduling, DAG and Computer operations. Worker batches use existing private worker auth; Computer evidence is a verified nonce-bound response receipt. Admin can query exact trace IDs and request-linked workflow goals. The seven-day journal is bounded and best-effort, not an audit ledger: queue loss, reboot, external provider internals, pre-edge network, and unconsented client events remain unknown. Enabling the journal records reviewed OTel spans without sampling; configured external export also receives those spans. No payload capture or tool authorization expansion. CI/live verification pending.
