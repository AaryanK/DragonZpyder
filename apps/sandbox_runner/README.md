# DragonZpyder isolated computer execution plane

## Specialist CPU workstation (stacked candidate)

The expanded service may use the operator-only variable
`DRAGONZPYDER_NAMESPACE_GUEST_MEMORY_MIB=3072` **only** with
`DRAGONZPYDER_NAMESPACE_MAX_SESSIONS=1`. Default remains 1024 MiB. This is the
hard per-process virtual address-space limit; it is not a per-task cgroup,
memory reservation, or guarantee of usable resident memory. Operator must
measure aggregate service memory and leave controller/guest headroom. Existing
process count, file size, filesystem quotas, timeouts, offline syscall filter,
UID, cleanup and no-secret mounts remain unchanged. No user/model request can
set this variable. The guest receives only the bounded value via trusted
namespace arguments. The only additional configuration bind is the read-only
image-owned /etc/R directory for Debian R.

The candidate adds Blender (CPU/background), R and ggplot2/data.table/jsonlite,
QGIS and Debian PyQGIS, KiCad 6 pcbnew plus symbol and footprint data,
ngspice and Icarus Verilog, CadQuery and build123d, Music21 and MuseScore 3,
PptxGenJS 4.0.1 under /usr/local/share/dz-js, and pinned experimental PyROOT
6.42.2a1 (upstream PyPI distribution is alpha; not certified stable ROOT).
Use /usr/bin/python3 for Debian QGIS/pcbnew bindings; Python package imports
under computer_python still require actual guest verification. Do not promise
newer KiCad CLI or broad native desktop support. ManimGL and GPU remain deferred.

CI builds the candidate image, runs the unchanged default-profile gates, then
runs `DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY=1 DRAGONZPYDER_NAMESPACE_GUEST_MEMORY_MIB=3072 DRAGONZPYDER_NAMESPACE_MAX_SESSIONS=1 node workstation_heavy_qualification.mjs`
in a separate credential-free container. Each specialist uses a new bounded
guest and checks actual file or numerical readback. A failure in Blender or
Qt-based engines under offline/no-socket policy or the unchanged 32 MiB
per-file resource limit blocks qualification rather than changing those
boundaries. Prior Blender SIGXFSZ and ManimGL GL/memory failures remain
historical evidence. Before release verify exact image build, sizes, licenses,
vulnerabilities, workload limits, cold start, actual Railway deployment and
signed synthetic readback; do not execute customer work via direct SSH.
Do not enable the expanded profile until approved following qualification.

## Extended open-source productivity toolkit (candidate, 2026-12-19)

This additive image increment builds on the prior CPU workstation candidate. It
adds PDF manipulation/validation and HTML-to-PDF (QPDF, Ghostscript, pikepdf,
pdfplumber, WeasyPrint); diagrams/vector graphics (Graphviz, Inkscape, CairoSVG,
SVGWrite); Noto fonts and OCR for Spanish, French, German, Hindi, Nepali, Arabic
and Simplified Chinese alongside English; EPUB, Markdown, barcode/QR; local
SQLite/XML/archive and calendar/OFX file processing; statistics, HDF5, NetCDF,
ROOT, astronomy, sequence processing and medical imaging file parsers;
GIS raster/vector/coordinate transforms, DXF/mesh exchange and SoX/MIDI/audio
metadata. See Dockerfile.namespace for actual dependencies and version ranges.
Formats are not promises of lossless round-trip, clinical advice, or engineering
qualification.

The existing CPU-workstation CI builds the same image, checks imports and
commands, then runs the existing extended qualification with small synthetic
Office/PDF, vector image, SQLite, audio, OCR language, HTML/PDF, EPUB, QR, HDF5,
ROOT, NetCDF, regression, GeoTIFF, DXF, calendar and MIDI readback cases in the actual offline guest.
A failed dependency, oracle or receipt blocks qualification. No test is run in
a customer session. No new sockets, capabilities, secrets, network, writable
image paths, time/memory quotas or external services are authorized. Test build
size, cold start and aggregate resource use before operator-approved release.
Heavy desktop engines are separately covered by the stacked specialist candidate; ManimGL and GPU
workloads remain deferred; a reviewed specialist runtime is preferable to
inflating the 1 GiB guest budget or relaxing isolation. Audit dependency
licenses and vulnerabilities before distribution. Build and live qualification
are pending.

## CPU workstation expansion (candidate)

The guest retains the ordinary 1 GiB virtual address-space hard limit. The candidate enlarged CAD/GL profile is deferred together with Blender and ManimGL; no new resource entitlement is introduced.

The namespace image adds Manim Community 0.19 (Cairo), TeX/dvisvgm, ImageMagick,
Pandoc and general-purpose scientific, imaging, video, audio and spreadsheet
libraries. Existing FFmpeg, Python, Node and document tools remain. No GPU,
network policy change, new provider, or privileged user installation.

Build from the repository root using Dockerfile.namespace. Image build checks
pip dependency consistency, imports and CLI presence. On a separate,
credential-free qualification service, run the existing namespace qualification
and then `DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY=1 node workstation_qualification.mjs`
from /app. The latter uses the actual filtered guest Python path, checks package
versions, renders a small original Euler identity clip with MathTex and Cairo,
and checks dimensions, duration and full decoding. Both checks must pass before
rollout. Check image size, cold start, memory and existing MCP/Computer regression
tests before deploying. Build-time imports alone do not prove guest execution.

Additional CPU capabilities are FreeCAD and OpenSCAD. Run `DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY=1 node workstation_extended_qualification.mjs` in the dedicated qualification deployment to test the retained CAD engines, offline packages and extended commands. Blender was excluded from the baseline gate; the specialist candidate adds an independent CPU Blender check. ManimGL remains excluded and earlier failures remain recorded. No relaxation of UNIX socket or network isolation is introduced.
The candidate wheelhouse supports offline project-local Python installation
from a small reviewed cache; approved local wheels can also be used. Arbitrary
online package fetching and system package installation by users are not supported.

An opt-in 120-second namespace command limit requires
`DRAGONZPYDER_COMPUTER_EXTENDED_COMMANDS_ENABLED=1` on both runner and API/worker.
The default remains 60 seconds. The signed transport, namespace watchdog,
guest supervisor and per-process CPU deadline are extended together. Existing
run budgets and admission limits continue to apply. No background process
survival, durable render queue or cancellation semantics are claimed.

The existing authorized visual review tool now also samples six video frames
with timestamps, checks source and preview digests, and invokes the same
metered vision operation. It does not verify every frame, audio or mathematical
correctness; the harness must repair identified issues and re-review.
No production availability is claimed. Image build, real namespace tests,
capacity and regression checks remain rollout gates.

### Durable multi-minute compute and stronger artifact review (candidate)
Set DRAGONZPYDER_COMPUTER_DURABLE_LONG_COMMANDS_ENABLED=1 on runner, API and
Hatchet worker only after qualification. Existing pre-reserved authorized
workflow phases may run for 600 seconds, with individual commands capped at
480 seconds and remaining-time headroom. Foreground commands remain at 60 or
opt-in 120 seconds. Hatchet's wake transport is bounded at 660 seconds and
queues the next persisted phase separately. For longer workloads, split into
checkpointed phases with explicit artifact handoffs. Existing cancellation
checks, admission, spend reservations, no-replay fences and watchdog remain.
A cancellation during a running command does not yet guarantee immediate guest
termination: it can run until its watchdog expires and cleanup is confirmed.
This is not arbitrary hours-long single-process execution or resumable process
memory. Qualify actual multi-minute compute, authority revocation, cancellation,
phase continuation, restart and timeout behavior on a separate service.

Video review also reports bounded full-stream decoding when time permits,
black/silent intervals, sampled luminance and audio/video stream durations.
The vision tool accepts task-specific criteria and ties review evidence to the
published source digest; changed bytes invalidate the review. These are advisory
signals, not full frame-by-frame or semantic audio review. Model-guided correction
requires rerendering and reviewing again. No arbitrary online dependency fetching,
privileged install, host/device access or new network entitlement is introduced.


## 2026-12-04 — Railway-native Computer service (qualification pending)

The dedicated Railway Computer service uses Bubblewrap and Linux namespaces, not a host Docker socket, nested Docker daemon or per-task Railway Sandbox VM. The image build recipe is packaging only. It uses a single live session per service, an unprivileged PID-1 supervisor, private bounded tmpfs workspace, sanitized environment, read-only curated image paths, inherited offline syscall filter and independent watchdog/parent-death handling. Only bounded workspace snapshots cross the process boundary; no guest content is extracted on the controller filesystem. Railway's service CPU and memory limits bound aggregate resources; per-task cgroup delegation was not available in the live probe, so do not claim per-task cgroups or VM-equivalent isolation.

The provider-scoped admission ledger preserves legacy VM holds and routes their cleanup to the original provider. Namespace reservations have an independent service-capacity budget bucket; they do not release or overwrite the legacy financial records. Logical session and operation states are fenced in PostgreSQL; a lost in-flight invocation is not automatically replayed or declared destroyed. Idle records can be retired atomically; an uncertain running record requires positive termination evidence. One replica, no overlap/draining and no public endpoint are rollout constraints.

Production API computer gates remain OFF until the replacement is independently qualified and the API/service transport is deployed. The legacy runner is cleanup-only; actual old VM destruction remains unconfirmed. The basic Railway namespace test passed; full synthetic qualification did not yet pass. The new service is qualification-only, with no user credentials or traffic. Source and mock CI are not proof of production isolation.

### Railway Computer service deployment gate

Set the root directory to `apps/sandbox_runner`, use `Dockerfile.namespace` as the build input and `node namespace_entry.mjs` as the start command. Qualification runs with `DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY=1` and no credentials; it must independently verify the exact process boundary, package execution, separate user workspaces, detached process cleanup and snapshot handoff. Stop the test instance on completion. Do not use a Docker socket or privileged workload.

Only after actual qualification, use one replica with no overlap or draining, fixed aggregate CPU/RAM, private network only, `DRAGONZPYDER_RUNNER_BACKEND=namespace`, `DRAGONZPYDER_NAMESPACE_HOST_ID` (stable 32-hex service identity), dedicated runner bearer/HMAC secrets and the restricted coordination DSN. The API must have the matching namespace host ID, private `DRAGONZPYDER_NAMESPACE_RUNNER_*` URL/credentials, `DRAGONZPYDER_COMPUTER_BACKEND=namespace`, and `DRAGONZPYDER_NAMESPACE_MAX_SESSIONS=1`. Enable the computer gates only after signed end-to-end verification. Keep the old runner credentials for original-provider cleanup, with VM creation OFF. Never enable fallback or delete unresolved allocation rows.


**Legacy VM retirement:** new VM creation and startup template warming are disabled unless explicitly re-enabled by the operator with `DRAGONZPYDER_RUNNER_VM_CREATE_ENABLED=1`. Signed cleanup, status and reconciliation remain available for original VM records. The API computer gates stay disabled until an independently qualified replacement is configured; do not clear uncertain allocations or delete provider resources without ownership and termination evidence.

Outage recovery (2026-12-04): signed exact-ID provider absence readback supplements scoped destroy for stale ledger allocations; generic failures and unidentified absent inventory never release holds. Existing Hatchet maintenance leases overdue confirmed dispatches and stale in-flight workflows through the advisory-lock/checkpoint recovery path, not an independent queue. See change records and restart tests; live recovery is not yet verified.

Source migration from Operly's apps/sandbox_runner, adapted to DragonZpyder's scope model. This is source and offline test coverage, not a deployed VM capability. No legacy v1 endpoint is exposed by this service.

## Contract

- The trusted API constructs a scope: Personal principal + task session, or Workspace principal + workspace + task session. The runner checks the exact scope on every status, execute and destroy request. Personal must not carry a workspace identity.
- POST /v2/computer/sessions creates an isolated Railway Sandbox VM; POST /v2/computer/sessions/{id}/status, /destroy, and /tools/{tool_id} require that scope in the signed payload. Tools require a nested arguments object.
- Separate bearer and HMAC secrets; timestamp/nonce replay protection; response signature binds nonce, HTTP status and bytes. Run exactly one replica; the process-local replay cache is not a cluster-wide or restart-durable replay ledger.
- Root-owned scope metadata, public network-policy metadata, helper and request directory; untrusted Python/shell run under uid 10001, not on the API or runner host. The VM has provider network isolation plus mandatory no-new-privileges/libseccomp syscall denial on every helper invocation, limited TTL and bounded command deadlines. The bootstrap probes direct and inherited network socket denial; unsupported kernel policy fails closed. Browser/network/background execution are not exposed by scoped v2.
- ComputerRun lazily allocates once, serializes calls, enforces a finite run call/deadline grant and explicitly destroys known sessions. Ambiguous operations block further execution; a lost allocation can remain until provider TTL. A signed destroy response is required for a cleanup claim.
- Native tools expose shell/Python/file list/read/write/search and preserve bounded outputs. Files are task-VM data, not user-downloadable artifacts or durable storage.

## File processing image

The coding template includes local English Tesseract OCR alongside PyMuPDF and Poppler. OCR is scoped to rendered pages and remains bounded by existing process and VM deadlines. No automatic network access, macro execution or archive extraction is introduced. Rebuilt template availability must be verified before claiming live OCR.

## Configuration (not applied by this PR)

Runner: DRAGONZPYDER_RUNNER_TOKEN, DRAGONZPYDER_RUNNER_SIGNING_KEY (different), RAILWAY_ENVIRONMENT_ID, Railway SDK authentication. Control plane: DRAGONZPYDER_COMPUTER_RUNNER_URL, DRAGONZPYDER_COMPUTER_RUNNER_TOKEN, DRAGONZPYDER_COMPUTER_RUNNER_SIGNING_KEY. Use private networking and new service secrets. Do not share Operly's credentials. Configure one replica and monitor actual template/VM readiness.

## Gates before any live use

1. Verify exact source/deployment and runner service configuration; do not retire Operly's still-used runner on the basis of this code.
2. Prove real VM allocation, tool result, firewall isolation, root-file protection, cross-scope denial, deadline/cleanup and TTL behavior on a separately approved spend-limited staging run. Offline tests do not establish these properties.
3. Wire trusted per-principal sandbox spend reservations, capability policy, cancellation and user grant into the shared harness call sites; never expose model-supplied runtime IDs or principal IDs. Integrate approved artifact import/export and durable receipts. No public chat activation in this PR.
4. Review restart-durable nonce/idempotency and orphan cleanup before multi-replica or sustained autonomous use.

Implementation uses the existing Railway Sandbox SDK, migrated Python helpers and the same Deep Agents graph. No competing host shell or sandbox orchestrator.

## Production rollout evidence — 2026-11-26

Railway runner deployment `6e4bbb6c-3cdc-4ee3-8d01-a84d91590af2` from `develop` SHA `1dbe06518850256fa8ebd054e137cc267e401d48` passed HTTP health. One private replica, separate runner credentials, port 3000. Template warm failed with `Missing Railway credential`; a DragonZpyder production-scoped Railway project token remains required. Do not reuse Operly's token. API deployment `6d6ce1f4-172e-404f-a569-bff6a8d78d17` passed healthz after runner and S3 bucket/encryption references were configured. Computer and artifact flags remain gated pending migration, budget, VM/isolation and encrypted-object readback tests. HTTP health is not VM readiness.

## Production test — 2026-11-26 23:38 UTC

Runner deployment 4b69123b-445d-48e9-bb4d-b5ec914367cc warmed the template successfully. API pre-deploy 02118523-d36f-417b-b1f6-a851cf5c2846 applied request-ledger, artifact, computer and workflow migrations; encrypted S3 readback, owner denial and deletion passed. Private runner health and unauthenticated denial passed. One authorized synthetic VM allocation failed HTTP 503; cleanup unconfirmed. Do not replay uncertain allocation; computer remains gated. This patch adds fixed-stage diagnostics, numeric exit status, and cleanup outcome logging without exposing credentials or SDK error bodies. It does not relax firewall, scope or tool policy. Actual root cause remains unverified.

## 2026-11-27 — VM allocation failure and offline isolation replacement

Operator Railway deployment 75c26d7f-a4e8-4dec-b474-993d5ea61c91 performed a signed synthetic allocation. The VM reached bootstrap; iptables network hardening returned exit 4, cleanup confirmed. No Python execution occurred. The replacement uses the same Railway isolated VM, a root-owned helper invoked with a clean environment, irreversible no_new_privs and mandatory libseccomp socket/io_uring/descriptor and cross-process restrictions on all child processes. It denies even local sockets; browser/network mode remains unavailable. Every session runs a kernel probe before it becomes active; no iptables or unfiltered fallback. Offline CI plus real VM, filesystem, network, privilege, cancellation and cleanup acceptance are required before enabling customer computer tools. This is not a complete security audit; verify provider isolation and adversarial policy tests independently.

## 2026-11-27 — privilege transition repair

Live replacement VM bootstrap reached network verification but failed exit 126; destruction confirmed. Replace su/PAM/login shell transition with a fixed root-owned system Python launcher. It irreversibly drops supplementary groups, GID and UID before executing the isolated helper with a clean environment; failed privilege drop, helper access or exec aborts (71–74). The inherited kernel offline filter remains mandatory. No root helper execution or unfiltered fallback. Live qualification pending.

## 2026-11-27 — template access repair

The signed VM test returned 503 at network hardening (launcher exit 73; cleanup confirmed). Normalize permissions only on the trusted root-owned virtual environment, preserve non-writability for the scoped user, and check interpreter presence separately from helper access. No change to UID drop, kernel isolation, or scope permissions. Actual template qualification is pending.

## 2026-11-27 — copied interpreter template

The signed probe against deployed ab7ec4c failed with launcher exit 73 despite root-owned venv permission normalization; VM destruction confirmed. Build the venv using copied interpreter binaries instead of symlinks. Fail closed if the template still uses a symlink, and distinguish unprivileged directory traversal failures (81–84). This is a targeted repair hypothesis, not a proven root cause; actual VM qualification remains required.

## P0 capacity backpressure — 2026-11-29

The API-side `ComputerRun` uses the existing database admission transaction with a bounded jittered wait on explicit transient capacity rejection, checks authority again before allocation, and does not replay ambiguous provider requests. No runner protocol or provider quota changes. This is not a persistent wait queue: a process restart can interrupt it. The runner still requires one replica until shared replay protection and session fencing are deployed and qualified. CI and production load validation pending.

## P0 stale allocation recovery — 2026-11-29

The API admission ledger can claim one stale allocation atomically; global pressure only considers known VM IDs, while owner-scoped maintenance can recover exact inventory matches. Original scope is reconstructed from trusted ledger data; unconfirmed or missing destruction keeps the hold. Recovery is pressure-driven and bounded, not a periodic durable Hatchet job. Runner replica count and protocol remain unchanged. PostgreSQL regression added; CI and live recovery validation pending.

## P0 shared coordination candidate — 2026-11-29

`DRAGONZPYDER_RUNNER_COORDINATION_DSN` selects a dedicated private PostgreSQL database/role for runner-only nonce and operation tables. The role needs table/index creation rights within that dedicated database; do not reuse broad application or admin credentials. Start one replica, verify `/health` reports `coordination: postgres`, test across process restarts and exact-scope destruction readback before scaling. Configured database errors fail closed; absence of the DSN retains the original one-replica mode. All replicas must share the same ledger; a mixed rollout is not safe for scaling. Persistent create claims and destruction receipts are retained; no automatic uncertain execution replay, no provider-level fencing guarantee, and no periodic cleanup or durable queue yet. CI tests use disposable PostgreSQL without VM creation. Live qualification pending.

## Production coordination verification — 2026-11-29

PR #228 deployed commit 92c6bcac1f1967f22a545f5366cddfc6adc28486. Railway runner deployment 945161ee-91a3-4107-962c-e2c7428a30e2 initialized the dedicated coordination database, warmed its template and passed health. Private acceptance deployment 9f45e377-a69a-4ea6-b321-5d97d0d5cfc9 verified 1,000/1,000 signed nonmutating control-plane requests at concurrency 20 (9.220s), 1 accepted and 15 rejected repeated nonces, one VM allocation, Python output 42, duplicate scope rejection, cross-scope denial, confirmed destruction and persistent receipt readback. Two-replica runner deployment b2ea3dc9-03d1-45fa-bc6c-2c373b922d30 passed both healthchecks. Repeat probe 389e63e5-27e1-4808-86f8-ee80c2a97608 passed 1,000/1,000 at concurrency 20 (9.831s) and identical VM checks. These are control-plane tests, not 1,000 concurrent full agents or proof of distribution across both replicas. Hatchet maintenance ran at 14:52 UTC. Actual provider quota discovery and sustained end-to-end task load remain unverified.

### Configurable namespace concurrency (qualification increment)
The same namespace backend can host 1–8 independent logical sessions on a **single** service replica. `DRAGONZPYDER_NAMESPACE_MAX_SESSIONS` defaults to 1 and must match on the runner and the API/worker; effective global API admission also respects its configured global limit and spend holds. The namespace backend does not apply a separate same-owner active limit. Each session retains its own bounded snapshot and per-session lock; the shared coordination transaction fences capacity and uncertain executions across overlapping boots. No per-task cgroup isolation is claimed. Do not increase production capacity until aggregate CPU/RAM, concurrent process isolation, MCP co-residency, timeout/cleanup and same-owner load are qualified at the intended setting. Multiple replicas require durable workspace storage and deterministic dispatch and are not supported by this increment. Foreground admission still uses bounded in-request waiting, not durable scheduling. The 100+ submitted-request acceptance criterion remains outstanding.


### Persistent Personal Computer disk and process dispatch — qualification only
The existing offline namespace runner can mount a single persistent user-owned disk into independent processes. The prior undeployed encrypted whole-snapshot database design is retired, not an alternative runtime. Mount a dedicated persistent volume at exactly `/dz-computer-data`; no fallback to container-local ephemeral storage. Set `DRAGONZPYDER_COMPUTER_PERSISTENT_FILES_ENABLED=1` on API/worker and runner, and a stable dedicated 32-byte random `DRAGONZPYDER_COMPUTER_WORKSPACE_KEY` (64 hex digits) on the runner only. It derives opaque owner identities; a root-owned volume marker fences accidental key changes. This is not application-layer encryption of disk contents. Confirm storage encryption, backups, access policy and retention before real user data. Keep the volume and identity key stable across deployment. No public API or new provider credentials.

The controller prepares root-owned, non-writable owner parent directories and mounts only the authenticated Personal owner's work directory at /workspace/work. Separate guest PID/mount/network namespaces retain private temporary state and the existing seccomp/cleanup boundary. No root process walks guest-controlled trees. Same-user processes have ordinary shared filesystem semantics; independent paths can be modified concurrently without an owner-wide lock or full snapshot restore/capture. Writes are not globally transactional; failed commands can leave ordinary filesystem changes. Existing per-command process limits and artifact-transfer limits still apply. The single signed private `/v2/computer/process` route runs a bounded foreground operation and returns confirmed cleanup. Existing API spend and runner capacity claims fence execution and release the physical slot after each operation; no user-level computer lifecycle is tied to a conversation. Existing pre-reserved native workflow phases retain their lease contract but access the same owner disk. Legacy temporary snapshot execution remains only for rollback when persistence is disabled.

Production remains disabled: qualify an approved isolated test volume, stable key, startup isolation, same-user overlapping execution, cross-owner denial, restart persistence, failed/uncertain cleanup, no accidental ephemeral storage, aggregate resource use, durable scheduling, per-user storage/resource enforcement, backup/recovery and deletion/sharing policy before rollout. The current single-replica host cannot provide multi-replica disk access or unrestricted background processes. Do not interpret the configured physical concurrency bound as a limit on user requests. Foreground admission still uses bounded waiting. Target p95 under two seconds for ordinary small operations when capacity is available; no measured production result yet.
