# DragonZpyder isolated computer execution plane

Outage recovery (2026-12-04): signed exact-ID provider absence readback supplements scoped destroy for stale ledger allocations; generic failures and unidentified absent inventory never release holds. Existing Hatchet maintenance leases overdue confirmed dispatches and stale in-flight workflows through the advisory-lock/checkpoint recovery path, not an independent queue. See change records and restart tests; live recovery is not yet verified.

Source migration from Operly's apps/sandbox_runner, adapted to DragonZpyder's scope model. This is source and offline test coverage, not a deployed VM capability. No legacy v1 endpoint is exposed by this service.

## Dedicated OCI computer backend (migration; not live)

The same scoped-v2 API, Deep Agents tools and PostgreSQL admission ledger can target a standard rootless Docker container instead of a Railway Sandbox VM. The runner has an operator-selected backend; a container runner never calls the VM creation path and cannot silently fall back to it. Each run gets its own PID, IPC, network and filesystem namespaces; read-only pinned image; private size-limited tmpfs workspace; 1 CPU, 1 GiB memory/no extra swap and 128 PIDs; no host mounts, Docker socket, network or forwarded secrets. Only the trusted controller invokes Docker. User tools run as UID 10001 with zero effective capabilities, an inherited offline syscall filter and no-new-privileges. A fixed privileged-in-container cleanup operation kills residual UID-10001 processes in that container, or removes the whole container on ambiguous cleanup. A bounded root sleep/init, no restart policy and a host-side expiry reaper prevent abandoned running containers; daemon-owned labels preserve scope outside disposable workspace data. Rootless containers share the host kernel; this is not VM-equivalent isolation.

Migration is opt-in. The ledger records the original backend/daemon generation and deterministic container name **before dispatch**. Reconciliation routes only to that original provider and uses exact name/host readback plus a durable retired create fence. Legacy VM holds remain accounted for; separate provider concurrency does not erase spending exposure. Warm leases cannot cross provider boundaries. The old VM runner may be switched to cleanup-only once the new backend is qualified. No live host, cutover, or actual VM deletion is asserted.

### Host and cutover runbook

Railway application services cannot host a nested Docker engine. Deploy the trusted controller on a dedicated Linux execution host (not the API, not a per-task VM). Provision an operator-owned rootless Docker daemon with cgroup v2, systemd delegation of CPU/memory/PIDs and the standard seccomp profile. Use a dedicated unprivileged system account; no other workloads or sensitive host credentials. The controller checks the socket owner, daemon identity and available limits before listening. Run exactly one controller per daemon using a systemd user service with an exclusive local flock and restart-on-failure. Bind the controller to loopback behind a TLS reverse proxy; never expose Docker itself.

Build and pin the job image locally as that user:

```sh
cd apps/sandbox_runner
npm ci
docker build -f Dockerfile.container -t dragonzpyder-computer:oci-v1 .
export DRAGONZPYDER_DOCKER_SOCKET="/run/user/$(id -u)/docker.sock"
export DRAGONZPYDER_CONTAINER_HOST_ID="$(printf '%s' "$(docker info --format '{{.ID}}')" | sha256sum | cut -c1-32)"
export DRAGONZPYDER_CONTAINER_IMAGE_ID="$(docker image inspect --format '{{.Id}}' dragonzpyder-computer:oci-v1)"
export DRAGONZPYDER_CONTAINER_MAX_SESSIONS=4
npm run test:container-live
````

The live test requires an actual rootless daemon and image; it exercises two separate owners, cross-scope refusal, independent files, nonroot execution, detached-process cleanup, restart readback and destruction. The existing offline CI runs the mock/policy tests and disposable PostgreSQL coordination tests, not this live qualification. Do not mark the backend production-ready unless the live test passes on the target host.

Controller configuration: `DRAGONZPYDER_RUNNER_BACKEND=container`, the three Docker host/image/socket variables above, matching `DRAGONZPYDER_CONTAINER_MAX_SESSIONS`, unique `DRAGONZPYDER_RUNNER_TOKEN` and `DRAGONZPYDER_RUNNER_SIGNING_KEY`, and mandatory `DRAGONZPYDER_RUNNER_COORDINATION_DSN` via a restricted PostgreSQL role over TLS or a private tunnel. Keep credentials only in the trusted service's protected environment; no credentials in the job image or command inputs. Reuse the existing dedicated coordination database if a secure route is available. Start with `npm start` only after host qualification; configure a TLS endpoint and verify signed protocol readback.

API rollout: first deploy the additive ledger schema and preserve `DRAGONZPYDER_COMPUTER_RUNNER_*` legacy credentials. After staging/live qualification, set `DRAGONZPYDER_COMPUTER_BACKEND=container`, matching `DRAGONZPYDER_CONTAINER_HOST_ID` and `DRAGONZPYDER_CONTAINER_MAX_SESSIONS`, and `DRAGONZPYDER_CONTAINER_RUNNER_URL` (HTTPS), `DRAGONZPYDER_CONTAINER_RUNNER_TOKEN`, `DRAGONZPYDER_CONTAINER_RUNNER_SIGNING_KEY`. Set the old runner's `DRAGONZPYDER_RUNNER_VM_CREATE_DISABLED=1` to prevent new VM allocations while preserving signed status/destroy/reconciliation. No automatic fallback. Keep existing spend limits and reconcile all legacy holds through their original provider. After independent confirmation that legacy VMs are destroyed and no consumers remain, decommission the VM runner. Rollback requires explicit operator selection; never resolve a lost container against a replacement daemon. Existing unknown VM IDs require provider/operator evidence; this change does not manufacture proof.

### Legacy VM implementation (until cutover)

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
