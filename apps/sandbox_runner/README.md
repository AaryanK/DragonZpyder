# DragonZpyder isolated computer execution plane

## Candidate: targeted idle image-cache advice and deferred browser qualification

Three independently opt-in flags are **off by default**: `DRAGONZPYDER_COMPUTER_CACHE_RECLAIM_ENABLED=1`, `DRAGONZPYDER_COMPUTER_DEFER_BROWSER_QUALIFICATION=1` and `DRAGONZPYDER_COMPUTER_RESOURCE_PROFILING_ENABLED=1`. The reduced image removes CadQuery and Blender only; Build123d, its separately packaged OCP runtime, FreeCAD, OpenSCAD and all other previously qualified capabilities remain. Core boot preserves namespace, offline interpreter, fresh cross-owner, descendant cleanup, snapshot, personal disk and concurrent-guest gates. Deferring browser still requires the real Chromium/localhost probe before the first allocation, including Python/shell. Concurrent requests share the sticky fail-closed gate. Full qualification never defers it; health reports browser state separately. This shifts rather than eliminates the first-allocation browser cost.

Live Railway operator testing on January 1 found the cgroup mount overlaid read-only and the original `memory.reclaim` approach unavailable. Manual bounded `POSIX_FADV_DONTNEED` tests on Chromium and Blender binaries reclaimed about 61 and 57 MiB respectively; two warm/post-advice trials per app added about 274 and 128 ms on average. These are prior manual measurements, not production rollout evidence or a billing guarantee. The candidate replaces cgroup writes entirely. The existing 30-second sampler can advise at most one 64 MiB page-aligned range in the fixed image-owned Chromium binary after at least 90 seconds without execution requests, with no local allocations or active work, MCP preflight ready and at least 128 MiB inactive file cache. At most one attempt per idle epoch, including failed attempts; no directory sweep, guest/user paths, cache-pressure allocation, swap fallback, remount or privilege escalation. The fixed root runner helper opens only a regular root-owned non-group/world-writable image file read-only. New activity stops new scheduling; a request can race already dispatched advice. Shared cache pages across replicas may be affected. An accepted advisory syscall is not a guaranteed reduction, and the observed delta includes other container activity. No app-specific access tracking or dependency discovery is claimed. Sleep remains unchanged.

Optional profiling records each real Python/shell namespace invocation's duration, cleanup/outcome, available cgroup CPU and disk I/O deltas, sampled peak RAM and bounded launcher descendant RSS/count, baseline/exit RAM and file/anonymous deltas. No settling delay or extra remote polls; samples can miss short operations or multithread children, summed RSS may double-count, overlapping workloads share cgroup metrics and these are not per-user billing. Values are numeric/fixed allowlists with no paths, command text, user identities or output in operational logs. Existing signed 30-second health snapshots expose the latest profile per tool and latest advice, plus CPU/I/O and active-file counters to the existing Admin evidence source. Older snapshot schemas remain accepted; oversized current profiles are omitted to preserve the existing header bound. The latest snapshot is not a durable per-operation timeline or new GUI; Railway logs retain individual profile observations subject to existing log retention.

The real offline image CI retains full/core/deferred qualification and existing persistent/harness checks, then runs nine fixed independent application probes using the real Python execution interface and one Chromium warm/post-advice pair. Both the build and real guest qualification assert CadQuery and Blender are absent. Samples include baseline, observed peak, exit and five-second settled memory and CPU/I/O. Separate containers may share host cache; an accepted advice is not proof of a specific RAM reduction. Fixed failure diagnostics remain bounded and only in credential-free CI; all independent probes run before reporting an aggregate failure. FreeCAD's volume check uses tolerance. Debian LibreOffice package registry/configuration is copied at image build to a fixed immutable path and bound read-only into the guest at /etc/libreoffice, not generic host /etc. The real offline conversion probe checks the resulting PDF contents; the live exception's root cause and fix still require exact-image and production readback.

Normal Computer boot runs core interpreter and shell-descendant offline qualification without heavyweight package smoke imports. The full exact image qualification still tests these imports, and CI exercises both modes. All runtime namespace, Chromium, persistence, process cleanup and rollback gates remain mandatory. The startup profile is logged separately; cold wake performance and idle memory require live measurement.

Operational resource telemetry samples the running process, visible child process families, cgroup RAM/cache, sessions and existing startup phases. Cached numeric snapshots travel only on existing authenticated replies, with a separate nonce-bound signature. No external health probe or wake is added. RSS may double count shared pages; this is not invoice attribution.

## CAD and browser runtime qualification candidate

- Both computer execution interfaces use the shared application Python. The namespace image exposes Debian FreeCAD modules from the immutable `/usr/lib/freecad-python3/lib` directory and defaults Qt to offscreen. Use separate processes for FreeCAD and Python OCP-based engines.
- The reduced candidate includes build123d 0.10.0, its compatible OCP runtime, and Manifold3D for Trimesh Boolean operations. Verify real imports and rendered/exported results before claiming a CAD workload succeeded.
- Use `from dz_runtime import launch_chromium` with Playwright, explicitly selecting the installed Debian browser rather than attempting to download a bundled browser. Use `software_webgl=True` only for local WebGL tests; verify that a WebGL context actually exists. This helper is for the isolated offline Computer, not an online browser entitlement.
- A nonzero exit now carries a fixed advisory `failure_category`, `failure_hint` and a bounded `stderr_tail` in the authorized tool response. Railway and request evidence logs retain only finite categories and exit/signal metadata, never raw subprocess output. Treat the category as a hint, not proof of cause.
- The existing CPU workstation workflow builds the exact image, checks the namespace policy, and exercises both shell and Python CAD, browser rendering, WebGL and error receipt probes. Production rollout and authenticated user-workload verification remain separate gates.

## CPU workstation expansion (candidate)

The expanded candidate uses the same image-owned application Python for shell and Python execution, including child Python processes. It exposes an exact build-generated package inventory on the first command result. Its per-process sparse virtual address-space ceiling is 2 TiB to accommodate Chromium/V8 virtual reservations, with a 4 GiB writable data-segment ceiling, process limit 128 and descriptor limit 512. The sparse address reservation is not a RAM reservation. Railway still enforces aggregate resources; this is not per-user memory accounting. Snapshot mode retains the 20 MB individual snapshot and 32 MB total bounds. All namespace processes have a 256 MiB individual file-write ceiling, including multimedia temporary/shared-memory mappings. Snapshot mode still retains significantly smaller workspace snapshot and tmpfs bounds. Persistent disk mode permits 256 MiB file writes; publication retains the existing artifact transfer limit. Larger media should be compressed or segmented until a separately verified streaming transfer is available.

Chromium and local web-server testing use only a fresh loopback-only network namespace. Nonlocal socket families and host mounts remain blocked, and startup qualification must demonstrate actual browser rendering and network isolation. Legacy environments retain the socket-denying filter. Every command remains foreground bounded; background processes do not survive a tool call.

eSpeak NG and Flite are candidate build-time installations. Three.js, React, Vite, TypeScript, D3, Chart.js, Lucide and esbuild are installed under /opt/dz-web/node_modules (read-only). Use NODE_PATH for CommonJS, an explicit module path or an import map/alias for ESM; copy only requested browser assets into published workspace bundles. No online npm or pip installs from user execution. The build also adds web frameworks, tests, CAD interchange, audio analysis/music, SVG and statistical libraries.

The namespace image adds Manim Community 0.19 (Cairo), TeX/dvisvgm, ImageMagick,
Pandoc and general-purpose scientific, imaging, video, audio and spreadsheet
libraries. Existing FFmpeg, Python, Node and document tools remain. No GPU, external network access, new provider, or privileged user installation.

Build from the repository root using Dockerfile.namespace. Image build checks
pip dependency consistency, imports and CLI presence. On a separate,
credential-free qualification service, run the existing namespace qualification
and then `DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY=1 node workstation_qualification.mjs`
from /app. The latter uses the actual filtered guest Python path, checks package
versions, renders a small original Euler identity clip with MathTex and Cairo,
and checks dimensions, duration and full decoding. Both checks must pass before
rollout. Check image size, cold start, memory and existing MCP/Computer regression
tests before deploying. Build-time imports alone do not prove guest execution.

Additional CPU capabilities are FreeCAD and OpenSCAD. Run `DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY=1 node workstation_extended_qualification.mjs` in the dedicated qualification deployment to test the retained CAD engines, offline packages and extended commands. Speech synthesis and offline JavaScript dependencies retain qualification probes. ManimGL remains excluded. Local sockets are allowed only inside the qualified isolated loopback namespace.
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

The controller prepares root-owned, non-writable owner parent directories and mounts only the authenticated Personal owner's work directory at /workspace/work. Separate guest PID/mount/network namespaces retain private temporary state and the existing seccomp/cleanup boundary. No root process walks guest-controlled trees. Same-user processes have ordinary shared filesystem semantics; independent paths can be modified concurrently without an owner-wide lock or full snapshot restore/capture. Writes are not globally transactional; failed commands can leave ordinary filesystem changes. Existing per-command process limits and artifact-transfer limits still apply. Confirmed helper termination retains files for inspection; snapshot overflow discards the operation changes and returns an explicit rejection while retaining the prior confirmed snapshot. The single signed private `/v2/computer/process` route runs a bounded foreground operation and returns confirmed cleanup. Existing API spend and runner capacity claims fence execution and release the physical slot after each operation; no user-level computer lifecycle is tied to a conversation. Existing pre-reserved native workflow phases retain their lease contract but access the same owner disk. Legacy temporary snapshot execution remains only for rollback when persistence is disabled.

Production remains disabled: qualify an approved isolated test volume, stable key, startup isolation, same-user overlapping execution, cross-owner denial, restart persistence, failed/uncertain cleanup, no accidental ephemeral storage, aggregate resource use, durable scheduling, per-user storage/resource enforcement, backup/recovery and deletion/sharing policy before rollout. The current single-replica host cannot provide multi-replica disk access or unrestricted background processes. Do not interpret the configured physical concurrency bound as a limit on user requests. Foreground admission still uses bounded waiting. Target p95 under two seconds for ordinary small operations when capacity is available; no measured production result yet.

The CPU workstation CI also exercises the actual direct-disk guest with a disposable volume across two separate container lifetimes. It deliberately interrupts a synthetic write after creating a script and 40 MiB file, checks the confirmed signal receipt, verifies cross-owner denial, and verifies the retained bytes in the next container. This does not activate the production volume or change publication-size limits.

## Cross-service trace journal

With the existing structured-trace flag explicitly enabled, Web assigns edge and proxy identities, signs the private API parent, and asynchronously batches metadata into the API-owned journal. API ASGI captures arrival, response headers, first body and terminal send/disconnect; reviewed OTel spans correlate admission, inference, voice, MCP, research, storage, durable worker wake/scheduling, DAG and Computer operations. Worker batches use existing private worker auth; Computer evidence is a verified nonce-bound response receipt. Admin can query exact trace IDs and request-linked workflow goals. The seven-day journal is bounded and best-effort, not an audit ledger: queue loss, reboot, external provider internals, pre-edge network, and unconsented client events remain unknown. Enabling the journal records reviewed OTel spans without sampling; configured external export also receives those spans. No payload capture or tool authorization expansion. CI/live verification pending.


### Computer refactor candidate
See [Computer runtime consolidation](COMPUTER_RUNTIME_REFACTOR.md) for the default-off named shell and owner UID policies, security constraints, measurements and required qualification. Do not enable either experimental flag on production until the documented gates and existing-disk migration are qualified.
