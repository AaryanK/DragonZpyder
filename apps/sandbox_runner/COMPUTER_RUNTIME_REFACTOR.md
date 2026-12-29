# Computer runtime consolidation — qualification candidate

Base: develop `462080fa9b234918a0b73eddbcd18b6f87a006ac`. This is a development-only candidate. **Do not merge/deploy until the Linux image qualification succeeds and the remaining security gates below are addressed.**

## Design

One existing runner, one shared immutable software image, and one durable owner workspace on a real disk. A logical Computer is not a VM or a conversation. The existing signed scope and Postgres admission remain the authorities. `personalFilesIdentity()` derives an owner disk name from a trusted principal and deployment key. `preparePersonalDisk()` validates the root-owned parent and the exact mounted volume. The storage path is never supplied by a model. A second default-off flag, `DRAGONZPYDER_COMPUTER_OWNER_UIDS_ENABLED=1`, reserves a non-recycled physical UID/GID for each first-use owner disk via the existing Postgres coordinator. Every guest still sees virtual UID/GID 10001. Existing fixed-UID disks are rejected in this mode; no implicit migration or recursive chown is performed. Existing snapshot rollback, artifact import/export and legacy paths are retained.

This increment uses independently leased foreground shells on the same authorized Personal disk. Each shell command retains its own private PID/mount/network namespace, including its own PID 1 cleanup boundary. The user can label a command with a canonical UUID `shell_id` and receives a separate opaque `execution_id` from the runner. Labels do not confer authority or evade foreground operation replay fencing; they do not preserve Bash process state. No persistent PTY or background processes are introduced.

```text
authenticated owner + run grant
     -> existing ComputerRun + per-operation admission (Postgres)
     -> existing signed /v2/computer/process transport
     -> namespace launcher (separate invocation, same owner disk)
     -> protected PID 1 -> nondumpable helper
     -> Landlock + existing seccomp -> bounded foreground command
     -> descendant cleanup -> signed result / existing artifact publication
```

The API parallel branch is default-off via `DRAGONZPYDER_COMPUTER_PARALLEL_SHELLS_ENABLED=1`, and is available only with the existing per-operation Personal admission factory. Capacity is min(5, configured owner cap, configured global cap). No increase to production service slots or spend permissions; the existing runner cap is still 8. A duplicate active shell label is rejected, and closing a parent waits for independently admitted children's cleanup receipts. Native file helper calls in the same run remain excluded while named shells are active. Other authorized runs can share the disk; applications must coordinate conflicting file edits. A process-group kill alone is not a final cleanup receipt.

## Changes and security

- The optional owner UID allocator uses a bounded, reserved range 2000000000–2000999999, durable unique mapping, and collision checks against image account records. Never recycle a UID while a dormant disk may retain its files. This is a per-used-owner numeric identity, not an always-running Linux process. Existing data needs separately reviewed migration and backup. Both flags remain default-off.
- `namespace_launch.py` passes reviewed bwrap options in a sealed memfd rather than passing physical paths in the guest-visible bwrap argv. Parent death and independent wall timeout remain. Bubblewrap explicitly asserts nested user namespaces disabled. Physical mount sources may still be visible in mountinfo; no concealment claim.
- `computer_tool.py` applies Landlock ABI >=3 **only to namespace-image helper executions** after validating the existing offline seccomp policy, and fails closed if unsupported. It checks native x86_64/aarch64, explicitly grants access to curated immutable runtime mounts, workspace + private temp, and needed guest proc/dev. The supervisor canary is denied to the helper and its exec descendants; PID 1 independently verifies integrity after cleanup. The helper becomes nondumpable before dispatch. No arbitrary file descriptors or credentials, model-provided UID, network, privileged socket, or host application mount. Landlock is additive, not a replacement for namespace and syscall enforcement.
- Bounded streaming reads both output pipes concurrently, retains exact output below the pre-existing 2 MB per-stream preview threshold, retains head and tail above it and counts omitted bytes. Total observed output is capped at 16 MiB + one evidence byte; exit on exhaustion even when the process could have exited zero. The cap applies per invocation, not an aggregate concurrent I/O quota. Existing artifact transfers are not routed through this limit.
- Launch errno, supervisor budget/deadline, kernel signal and shell/text hints remain distinct. New signed metadata includes execution duration, byte counts, explicit failure reason and evidence. No automatic retry of uncertain writes; stdout cannot establish a kernel limit failure. API failure and telemetry allowlists recognize output-limit and launch failures.
- Bounded changed-file syntax checks (.py, .json, .js/.mjs/.cjs, .sh) are advisory and do not execute code, load project configs or modify sources. A scan caps at 256 entries, checks at most 8 changed source files, reads at most 128 KiB per file with descriptor-relative no-follow resolution and a two-second validator budget. Source/diagnostic paths are virtual; error messages do not include raw content. Incomplete/oversized/unavailable scans are reported. Configured project linting remains separate.
- Resource snapshots group best-effort process RSS and CPU ticks by trusted allocation root and owner internally; PID start time is checked to avoid PID reuse. Only aggregate anonymous maxima/counts leave the worker, not PIDs, owner identities, commands or paths. RSS double-counts shared pages; groups are incomplete if processes exit during a scan. This is not hard per-Computer enforcement.

## Qualification

Run `npm test` and `python3 -m unittest -v test_runtime_expansion` in `apps/sandbox_runner`; run `PYTHONPATH=api python -m pytest -q api/tests/test_computer_readiness.py` from repo root. The existing credential-free CPU workstation workflow builds the exact Dockerfile, runs real isolation/browser/science/CAD/media checks, resolves the durable volume across container restart, then adds `multishell_qualification.mjs`: 10 simultaneous invocations, five per owner, each must observe all five actual shared workspace markers before finishing. It checks distinct PID/mount/network namespaces for the 10 commands and two distinct physical UID/GIDs (consistent virtual UID 10001), stdout/stderr attribution, Bash/Python/Node, timeout of one invocation without interrupting a different owner, and verified durable files. The latter directly exercises the actual namespace guest, not the full signed API and DB admission. PostgreSQL contract checks use the existing separate CI service.

### Local evidence (before image/remote CI)

- Existing and added Node contracts: 35 passed, 4 PostgreSQL-dependent tests skipped locally.
- Python runtime: 14 passed, including small/exact and head/tail previews, 65,537 bytes observed on a 65,536-byte test cap, sealed memfd, ordinary/failed/timed out processes, changed syntax and no source rewrites.
- API readiness: 24 passed; selected existing native Computer/harness regressions: 17 passed. Parallel-path fixture uses real independent admitted child lifecycles with a synthetic transport, not actual production execution.
- Same-host helper-only benchmark, 30 identical Python commands per revision, no namespace creation, no image startup, no resource qualification, no LLM: baseline median 11.44 ms / p95 17.09 ms; candidate median 14.00 ms / p95 24.06 ms. Ten commands with five local process workers and a deliberate 200 ms sleep: baseline 444.03 ms, candidate 439.55 ms. Single small sample, not a meaningful cold/warm production claim.
- This development host denies bwrap network namespace setup (NETLINK_ROUTE operation not permitted) and Landlock syscall returns ENOSYS. The actual candidate cannot be kernel-qualified here. Do not weaken the development host or use production credentials. Existing CI must prove the new Landlock policy alongside Chromium/CAD/media and recovery.

## Remaining acceptance blockers (not solved)

| Requirement | Status |
|---|---|
| Independent foreground named shells and one owner disk | Implemented behind existing admission limits, local fixture passes; real image test pending |
| Five shells per owner, ten total | Real image qualification script; production host capacity unchanged; not yet proven |
| One shared long-lived PID namespace / warm supervisor | Not implemented: equal-UID child code can attack peer processes/shared state; existing PID 1 kills every descendant before a receipt. A shared guest needs separate protected command supervisors, verified command-level reaping and authenticated control channels. Do not trade the working boundary for an unsafe process-tree heuristic. |
| Unique physical identities | New-disk opt-in durable reserved UID mapping implemented; CI synthetic two-owner test pending. Existing production owners use host UID 10001. Existing disk migration, backup, live namespace mapping and safe multi-worker storage ownership require qualification. No UID recycling. Do not recursive-chown guest-controlled existing disks. |
| Hard per-Computer RAM/CPU/PID and total disk budgets | Not qualified on Railway; child cgroup filesystem was read-only in supplied experiment. Existing service aggregate limit and process rlimits remain. Advisory process-group sampling is not guaranteed resource isolation. Need a delegated cgroup v2 hierarchy and filesystem quota capability (or stronger VM/runtime isolation) on target Linux host. |
| Full persistent registry, sleep/wake and crash-safe versions | Existing owner disk/recovery implementation retained; not a new persistent supervisor or cross-worker version/lease protocol. Sleep persists durable files, never Linux PID or in-memory shell state. |
| Safe individual cancellation in a shared PID namespace | Not implemented; the reviewed fresh-command namespace retains its current timeout and descendant cleanup. |
| Full configured linting & adversarial QA | Syntax checks implemented; project-configured lint rules, filesystem API race review, stress and adversarial tests remain. |
| Full production readiness | No. Kernel/image qualification, actual signed parallel requests, workload compatibility, identity enforcement, aggregate budgets, crash recovery and service benchmarks remain. |

If self-hosted on a Linux machine where delegated cgroups and project quotas are available, reuse this exact runtime boundary rather than introducing a second service. Provision cgroup and workspace authority in the trusted manager, never in the guest. Treat stronger kernel boundaries (gVisor/microVMs) as a decision based on multi-tenant risk, not an obligatory VM per registered account.
