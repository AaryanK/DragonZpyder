"""Trusted PID-1 worker inside a fresh, unprivileged Linux namespace.

Legacy mode transfers bounded snapshots. Personal mode directly mounts only
its own durable workspace. Neither mode receives service credentials, network
access or other users' files.
"""
from __future__ import annotations

import base64
import ctypes
import json
import os
import resource
import select
import struct
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path, PurePosixPath

ROOT = Path("/workspace/work")
STATE = Path("/workspace/.operly")
MAX_FILE = 20_000_000
MAX_TOTAL = 32_000_000
MAX_ENTRIES = 1024
MAX_PACKET = 80 * 1024 * 1024
HELPER = "/opt/operly-computer-tool.py"


def enforce_namespace():
    if os.getpid() != 1 or os.getuid() != 10001 or os.getgid() != 10001:
        raise RuntimeError("Private PID namespace and unprivileged UID required")
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong,
                           ctypes.c_ulong, ctypes.c_ulong]
    libc.prctl.restype = ctypes.c_int
    if libc.prctl(38, 1, 0, 0, 0) or libc.prctl(4, 0, 0, 0, 0):
        raise RuntimeError("Cannot protect namespace supervisor")
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    if int(status["CapEff"].strip(), 16) or status["NoNewPrivs"].strip() != "1":
        raise RuntimeError("Unexpected namespace privileges")
    if Path("/var/run/docker.sock").exists() or Path("/sys/fs/cgroup").exists():
        raise RuntimeError("Unexpected host resources")
    if any("TOKEN" in key or "SECRET" in key or "DATABASE_URL" in key for key in os.environ):
        raise RuntimeError("Unexpected credential environment")
    initialize_workspace()


def initialize_workspace():
    # Personal mode mounts an existing authorized owner directory before PID 1
    # starts. Snapshot mode creates the private directory on first use.
    ROOT.mkdir(parents=True, mode=0o700, exist_ok=True)
    if not stat.S_ISDIR(ROOT.lstat().st_mode):
        raise RuntimeError("Invalid workspace mount")
    STATE.mkdir(parents=True, mode=0o700)
    (STATE / "tmp").mkdir(mode=0o700)
    (STATE / "landlock-canary").write_bytes(b"synthetic-supervisor-canary")


def safe_relative(value):
    if not isinstance(value, str) or not value or len(value) > 512 or "\x00" in value:
        raise ValueError("Invalid snapshot path")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts) or len(parts) > 32:
        raise ValueError("Invalid snapshot path")
    return ROOT.joinpath(*PurePosixPath(value).parts)


def restore(entries):
    if not isinstance(entries, list) or len(entries) > MAX_ENTRIES:
        raise ValueError("Workspace entry bound exceeded")
    total = 0
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) - {"path", "kind", "data", "executable"}:
            raise ValueError("Invalid workspace entry")
        path = safe_relative(entry.get("path"))
        if path in seen:
            raise ValueError("Duplicate workspace path")
        seen.add(path)
        if entry.get("kind") == "dir":
            path.mkdir(parents=True, exist_ok=True, mode=0o700)
            continue
        if entry.get("kind") != "file" or not isinstance(entry.get("data"), str):
            raise ValueError("Invalid workspace file")
        if len(entry["data"]) > 4 * ((MAX_FILE + 2) // 3):
            raise ValueError("Workspace file bound exceeded")
        data = base64.b64decode(entry["data"], validate=True)
        total += len(data)
        if len(data) > MAX_FILE or total > MAX_TOTAL:
            raise ValueError("Workspace byte bound exceeded")
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with path.open("xb") as stream:
            stream.write(data)
        path.chmod(0o700 if entry.get("executable") is True else 0o600)


def capture():
    entries = []
    total = 0
    for directory, dirs, files in os.walk(ROOT, followlinks=False):
        dirs.sort()
        files.sort()
        for name in dirs + files:
            path = Path(directory) / name
            if len(entries) >= MAX_ENTRIES:
                raise ValueError("Workspace entry bound exceeded")
            rel = path.relative_to(ROOT).as_posix()
            safe_relative(rel)
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                entries.append({"path": rel, "kind": "dir"})
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                if info.st_size > MAX_FILE or total + info.st_size > MAX_TOTAL:
                    raise ValueError("Workspace byte bound exceeded")
                data = path.read_bytes()
                if len(data) != info.st_size:
                    raise ValueError("Workspace changed during capture")
                total += len(data)
                entries.append({"path": rel, "kind": "file", "data": base64.b64encode(data).decode("ascii"),
                                "executable": bool(info.st_mode & stat.S_IXUSR)})
            else:
                raise ValueError("Workspace symlinks, hardlinks and special files are not retained")
    return entries


def resource_limits(cpu_seconds=75, persistent=False):
    # Railway caps aggregate service CPU/RAM. One invocation at a time; the
    # additional per-process limits are not misrepresented as task cgroups.
    # Chromium/V8 reserves a very large sparse virtual address range. The
    # writable data-segment bound and Railway aggregate memory cap remain
    # in force; virtual address reservations do not represent RAM usage.
    # Multimedia libraries use large temporary/shared-memory file mappings.
    # Snapshot capture and private tmpfs bounds separately constrain storage.
    for kind, value in ((resource.RLIMIT_AS, 2 * 1024**4), (resource.RLIMIT_DATA, 4 * 1024**3),
                        (resource.RLIMIT_NPROC, 128),
                        (resource.RLIMIT_NOFILE, 512), (resource.RLIMIT_FSIZE, 256 * 1024**2),
                        (resource.RLIMIT_CPU, cpu_seconds), (resource.RLIMIT_CORE, 0)):
        resource.setrlimit(kind, (value, value))


def drain_children():
    # PID 1 in a fresh PID namespace: no process outside it can be targeted.
    # This also kills double-forked/setsid children that escaped a tool's
    # process group. Do not snapshot until all descendants are gone.
    if os.getpid() != 1:
        raise RuntimeError("Unsafe process cleanup")
    until = time.monotonic() + 3
    while time.monotonic() < until:
        try:
            os.kill(-1, signal.SIGKILL)
        except ProcessLookupError:
            pass
        while True:
            try:
                pid, _ = os.waitpid(-1, os.WNOHANG)
                if not pid:
                    break
            except ChildProcessError:
                break
        if not any(p.isdigit() and p != "1" for p in os.listdir("/proc")):
            return
        time.sleep(0.025)
    raise RuntimeError("Namespace descendant cleanup unconfirmed")


class GuestCancelled(Exception):
    """Private supervisor control channel requested cancellation."""


def read_exact(fd, length):
    chunks = bytearray()
    while len(chunks) < length:
        part = os.read(fd, min(65536, length-len(chunks)))
        if not part:
            raise ValueError("Incomplete framed namespace request")
        chunks.extend(part)
    return bytes(chunks)


def wait_for_helper(child, timeout, control_fd=0):
    """The host writes a single cancellation byte only after the request frame.
    No caller-controlled program receives this pipe or a supervisor descriptor.
    """
    deadline = time.monotonic() + timeout
    try:
        pidfd = os.pidfd_open(child.pid)
    except (AttributeError, OSError):
        pidfd = None
    try:
        while True:
            code = child.poll()
            if code is not None:
                return code
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(child.args, timeout)
            # A pidfd makes normal short commands event-driven rather than
            # imposing a polling interval on every invocation.
            watched = [control_fd] + ([pidfd] if pidfd is not None else [])
            ready, _, _ = select.select(watched, [], [], remaining if pidfd is not None else min(.025, remaining))
            code = child.poll()
            if code is not None:
                return code
            if control_fd in ready:
                control = os.read(control_fd, 16)
                if control not in (b"\x01", b""):
                    raise ValueError("Invalid supervisor control frame")
                # EOF from a broken host pipe is also safe to stop, but cannot
                # produce a verified host receipt if the host has disappeared.
                raise GuestCancelled()
    finally:
        if pidfd is not None:
            os.close(pidfd)


def call_helper(argv, timeout, cpu_seconds=75, persistent=False):
    with tempfile.TemporaryFile(dir=STATE) as out, tempfile.TemporaryFile(dir=STATE) as err:
        try:
            child = subprocess.Popen(["/usr/bin/python3", "-I", "-B", "-S", HELPER, *argv],
                                     stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                     cwd=ROOT, close_fds=True, preexec_fn=lambda: resource_limits(cpu_seconds, persistent))
            code = wait_for_helper(child, timeout)
        finally:
            drain_children()
            if (STATE / "landlock-canary").read_bytes() != b"synthetic-supervisor-canary":
                raise RuntimeError("Supervisor canary changed")
        out.seek(0)
        data = out.read(25 * 1024**2 + 1)
        if len(data) > 25 * 1024**2:
            raise ValueError("Helper output exceeds bound")
        return code, data


def main():
    enforce_namespace()
    # Read exactly one bounded frame without buffered read-ahead. The pipe
    # remains private and open for a cancellation byte while execution runs.
    length = struct.unpack(">I", read_exact(0, 4))[0]
    if not 0 < length <= MAX_PACKET:
        raise ValueError("Namespace request exceeds bound")
    raw = read_exact(0, length)
    packet = json.loads(raw)
    if packet in ({"probe": True}, {"probe": "core"}):
        code, data = call_helper(["--offline-probe" if packet["probe"] is True else "--offline-probe-core"], 32)
        if code or data.strip() != b"DZ_OFFLINE_KERNEL_PROBE_PASS":
            raise RuntimeError("Offline helper qualification failed")
        print(json.dumps({"probe": True, "pid": 1, "uid": os.getuid(), "cleanup": True,
                          "namespaces": {n: os.readlink("/proc/self/ns/"+n) for n in ("pid","mnt","net","ipc","user","uts")}}))
        return
    persistent = isinstance(packet, dict) and packet.get("persistent") is True
    if not isinstance(packet, dict) or set(packet) != ({"tool", "arguments", "persistent"} if persistent else {"tool", "arguments", "workspace"}):
        raise ValueError("Invalid namespace request")
    if persistent:
        # Exact mount is established by the trusted host, never by the model.
        mounts = Path("/proc/self/mountinfo").read_text().splitlines()
        if not any(row.split(" ")[4] == str(ROOT) for row in mounts):
            raise RuntimeError("Persistent workspace mount unavailable")
    else:
        restore(packet["workspace"])
    request = STATE / "request.json"
    request.write_text(json.dumps(packet["arguments"]), encoding="utf-8")
    os.chmod(request, 0o400)
    # The trusted supervisor is nondumpable and PID 1. User code is launched
    # only by the existing helper, which installs inherited seccomp first.
    requested = packet["arguments"].get("timeout_seconds", 30)
    if type(requested) is not int or not 1 <= requested <= 480:
        raise ValueError("Invalid guest deadline")
    try:
        code, data = call_helper([packet["tool"], str(request)], max(80, requested+15), max(75, requested+10), persistent=persistent)
        try:
            result = json.loads(data)
        except (ValueError, UnicodeError):
            result = None
        if code in range(91,108) and result == {"ok":False,"error":"Offline isolation not established","error_type":"IsolationError"}:
            # The fixed helper returned before dispatch. Preserve a typed
            # policy failure rather than treating it as an unknown operation.
            code = 1
        if (code not in (0, 1) or not isinstance(result, dict) or
                type(result.get("ok")) is not bool or (code == 0) != result["ok"]):
            # call_helper returned only after confirmed descendant cleanup.
            # Preserve actual files; never imply the interrupted command had no effects.
            result = {"ok": False, "error_type": "HelperReceiptUnavailable",
                      "error": f"Computer helper ended with code {code}; descendants stopped. Inspect files before retrying."}
    except GuestCancelled:
        # The trusted PID 1 has already reaped all descendants. Disk writes
        # may have occurred; do not treat cancellation as rollback.
        result = {"ok": False, "error_type": "HelperCancelled",
                  "error": "Shell cancelled; descendants stopped. Inspect existing files before retrying.",
                  "cancelled": True, "failure_reason": "cancelled", "failure_evidence": "supervisor_cancel"}
    except subprocess.TimeoutExpired:
        # The finally block in call_helper already verified descendants were gone.
        result = {"ok": False, "error_type": "HelperDeadline",
                  "error": "Computer helper deadline exceeded; descendants stopped. Inspect files before retrying."}
    if persistent:
        storage = {"persistent": True}
    else:
        try:
            storage = {"workspace": capture()}
        except ValueError:
            # The transient namespace is discarded. Keep the last confirmed snapshot
            # rather than invalidating the whole request whenever capture is too large.
            result = {"ok": False, "error_type": "WorkspaceSnapshotRejected",
                      "error": "Workspace snapshot exceeds policy or contains unsupported entries. This operation's workspace changes were discarded; the previous snapshot is retained."}
            storage = {"workspace": packet["workspace"]}
    print(json.dumps({"packet": result, **storage, "cleanup": True},
                     separators=(",", ":"), ensure_ascii=True))


if __name__ == "__main__":
    try:
        main()
    except BaseException as error:
        # Only enumerated categories; no user-controlled strings or arguments.
        reasons = {"TimeoutExpired": "helper_deadline", "MemoryError": "supervisor_memory_error",
                   "JSONDecodeError": "invalid_helper_receipt", "ValueError": "invalid_or_oversized_packet",
                   "OSError": "supervisor_os_error", "RuntimeError": "supervisor_policy_or_cleanup"}
        print(json.dumps({"namespace_failure": True,
                          "reason": reasons.get(type(error).__name__, "supervisor_os_error" if isinstance(error, OSError) else "supervisor_failure")}), flush=True)
        sys.exit(1)
