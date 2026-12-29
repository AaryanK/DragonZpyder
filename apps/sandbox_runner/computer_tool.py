from __future__ import annotations

import ast
import base64
import ctypes
import errno
import fnmatch
import hashlib
import ipaddress
import json
import os
import shutil
import selectors
import shlex
import signal
import socket
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse


ROOT = Path('/workspace/work').resolve()
STATE = Path('/workspace/.operly').resolve()
PYTHON = '/usr/bin/python3'
APP_PYTHON = '/opt/operly-py/bin/python'
APP_BIN = '/opt/operly-py/bin'
WEB_ROOT = '/opt/dz-web'

# Both execution interfaces use the image-owned application interpreter.
# -I -S bypass environment, user-site and automatic .pth/sitecustomize startup.
# Installed packages are added explicitly only AFTER the parent installs seccomp.
APPLICATION_STARTUP = r'''
import os, sys, stat, json
namespace_image = False
try:
    with open('/opt/dz-computer-public.json', encoding='utf-8') as stream:
        namespace_image = json.load(stream).get('isolation') == 'railway_linux_namespace_v1'
except (OSError, ValueError, AttributeError):
    pass
if namespace_image and not (os.statvfs('/opt/dz-computer-public.json').f_flag & os.ST_RDONLY):
    raise SystemExit(102)
package_dir = '/opt/operly-py/lib/python%d.%d/site-packages' % sys.version_info[:2]
for path in ('/opt', '/opt/operly-py', '/opt/operly-py/lib', os.path.dirname(package_dir), package_dir):
    try:
        info = os.lstat(path)
    except OSError:
        raise SystemExit(102)
    if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o022:
        raise SystemExit(102)
    if namespace_image:
        # Read-only image binds have unmapped host root (overflow UID)
        # in a non-root user namespace. The root of the private mount tree
        # may belong to the mapped UID, but must itself be immutable.
        if not (os.statvfs(path).f_flag & os.ST_RDONLY):
            raise SystemExit(102)
        if path != '/opt' and info.st_uid == os.getuid():
            raise SystemExit(102)
    elif info.st_uid != 0:
        raise SystemExit(102)
sys.path.append(package_dir)
if namespace_image:
    # Debian FreeCAD is built for the system Python ABI, which also backs
    # this venv. Only this image-owned, immutable native directory is added.
    native_dir = '/usr/lib/freecad-python3/lib'
    if os.path.isdir(native_dir) and os.statvfs(native_dir).f_flag & os.ST_RDONLY:
        sys.path.append(native_dir)
    sys.prefix = sys.exec_prefix = '/opt/operly-py'
code = sys.argv[1]
sys.argv = ['-c', *sys.argv[2:]]
sys.path.append(os.getcwd())
exec(compile(code, '<string>', 'exec'), {'__name__':'__main__','__package__':None,'__builtins__':__builtins__})
'''


def application_argv(code: str) -> list[str]:
    return [APP_PYTHON if session_meta().get('isolation') == 'railway_linux_namespace_v1' else PYTHON, '-I', '-B', '-S', '-c', APPLICATION_STARTUP, code]
MAX_STDIO = 2_000_000
# Keep the previous exact-output contract below the preview limit. Bound total
# bytes independently so an output flood cannot monopolize the helper.
MAX_PROCESS_OUTPUT = 16 * 1024 * 1024
MAX_FILE_BYTES = 5_000_000
MAX_ARTIFACT_BYTES = 20_000_000
MAX_DOWNLOAD_BYTES = 50_000_000
MAX_REDIRECTS = 6


def emit(value: dict[str, Any]) -> None:
    print(json.dumps(value, separators=(',', ':'), sort_keys=True, default=str))


def load_args(path: str) -> dict[str, Any]:
    data = json.loads(Path(path).read_text('utf-8'))
    if not isinstance(data, dict):
        raise ValueError('tool arguments must be an object')
    return data


def session_meta() -> dict[str, Any]:
    try:
        value = json.loads(Path('/opt/dz-computer-public.json').read_text('utf-8'))
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def network_policy() -> str:
    return str(session_meta().get('networkPolicy') or 'off')


def network_allowed() -> None:
    if network_policy() == 'off':
        raise PermissionError('network access is disabled for this Computer session')


def safe_path(raw: Any, default: str = '.') -> Path:
    value = str(raw if raw is not None else default).strip() or default
    if '\x00' in value or value.startswith('/'):
        raise ValueError('paths must be relative to the Computer workspace')
    lexical=Path(value)
    if '..' in lexical.parts:
        raise ValueError('parent traversal forbidden')
    candidate=ROOT
    for part in lexical.parts:
        candidate=candidate / part
        if candidate.is_symlink():
            raise ValueError('symlink paths are not permitted')
    resolved=candidate.resolve()
    if resolved != ROOT and ROOT not in resolved.parents:
        raise ValueError('path escaped the Computer workspace')
    return resolved


def rel(path: Path) -> str:
    value = path.resolve().relative_to(ROOT)
    return '.' if str(value) == '.' else str(value)


def bounded_text(value: bytes, limit: int = MAX_STDIO) -> tuple[str, bool]:
    truncated = len(value) > limit
    return value[:limit].decode('utf-8', 'replace'), truncated


def clean_env(extra: dict[str, Any] | None = None) -> dict[str, str]:
    env = {
        'PATH': APP_BIN + ':/opt/dz-web/node_modules/.bin:/usr/bin:/bin' if session_meta().get('isolation') == 'railway_linux_namespace_v1' else os.getenv('PATH', '/usr/local/bin:/usr/bin:/bin'),
        'NODE_PATH': WEB_ROOT + '/node_modules',
        'HOME': str(ROOT),
        'TMPDIR': str(STATE / 'tmp'),
        'LANG': 'C.UTF-8',
        'LC_ALL': 'C.UTF-8',
        'OPENBLAS_NUM_THREADS': '1',
        'OMP_NUM_THREADS': '1',
        'MKL_NUM_THREADS': '1',
        'NUMEXPR_NUM_THREADS': '1',
        'MALLOC_ARENA_MAX': '2',
        'LP_NUM_THREADS': '1',
        'MESA_SHADER_CACHE_DISABLE': 'true',
        'MPLBACKEND': 'Agg',
        'QT_QPA_PLATFORM': 'offscreen',
        'PYTHONNOUSERSITE': '1',
        # Offline rendering writes audio files; never attempt host sound-server IPC.
        'PULSE_SERVER': 'unix:/nonexistent',
        'SDL_AUDIODRIVER': 'dummy',
        'ALSOFT_DRIVERS': 'null',
        'PYTHONDONTWRITEBYTECODE': '1',
        'OPERLY_COMPUTER_NETWORK_POLICY': network_policy(),
    }
    (STATE / 'tmp').mkdir(parents=True, exist_ok=True)
    if session_meta().get('isolation') == 'railway_linux_namespace_v1':
        native_dir = '/usr/lib/freecad-python3/lib'
        if os.path.isdir(native_dir) and os.statvfs(native_dir).f_flag & os.ST_RDONLY:
            env['PYTHONPATH'] = native_dir
    for key, value in (extra or {}).items():
        clean_key = str(key)[:120]
        upper = clean_key.upper()
        if clean_key.startswith('OPERLY_') or upper.endswith(('TOKEN', 'SECRET', 'PASSWORD', 'KEY')):
            continue
        env[clean_key] = str(value)[:8000]
    return env


# An advisory category from bounded *child* output, never a trusted claim about
# the cause. Only fixed categories and hints leave the scoped result as logs.
def process_failure_hint(reason: str | None, exit_code: int | None, stderr: str) -> tuple[str | None, str | None]:
    if not reason:
        return None, None
    if reason == "deadline":
        return "deadline", "Inspect existing outputs; split the work or request an authorized longer deadline."
    if reason != "nonzero_exit":
        return reason, "Inspect the termination signal and partial outputs before retrying."
    lower = stderr.lower()
    rules = (
        (("executable doesn't exist at", "playwright install"), "browser_binary_missing",
         "Use the installed system Chromium via dz_runtime.launch_chromium; no network browser download."),
        (("qt.qpa", "could not connect to display", "no qt platform plugin"), "headless_display",
         "Use the headless/offscreen configuration; never require a graphical display."),
        (("modulenotfounderror", "no module named"), "python_module_missing",
         "Check the application interpreter and preinstalled package inventory. Do not download offline."),
        (("cannot open shared object file", "undefined symbol", "wrong elf class", "glibc_"), "native_library_error",
         "Check the image-owned native binary or library and its ABI; do not install or modify system files."),
        (("no space left on device", "disk quota exceeded"), "workspace_capacity",
         "Inspect the workspace and remove only your own disposable intermediates; use smaller batches."),
        (("temporary failure in name resolution", "network is unreachable", "network is disabled", "failed to establish a new connection"), "offline_network",
         "External network is disabled; use preinstalled packages and authorized inputs."),
        (("target page, context or browser has been closed", "targetclosederror", "browser has been closed"), "browser_launch_failed",
         "Use the qualified system Chromium launcher and inspect the scoped browser stderr."),
        (("permission denied", "operation not permitted", "read-only file system"), "permission_or_policy",
         "Use authorized workspace-relative paths and supported operations; do not bypass isolation."),
        (("memoryerror", "cannot allocate memory", "out of memory"), "memory_allocation",
         "Reduce peak work size, parallelism or mesh resolution before retrying."),
        (("syntaxerror", "syntax error"), "syntax_error", "Correct the code or command syntax."),
        (("importerror",), "python_import_error", "Inspect the exception and use compatible installed packages."),
        (("filenotfounderror", "no such file or directory"), "path_missing", "List the actual workspace before using a file path."),
    )
    for tokens, category, hint in rules:
        if any(token in lower for token in tokens):
            return category, hint
    if exit_code == 127 or "command not found" in lower:
        return "command_missing", "Check command -v and use the installed CLI or shared application Python."
    if exit_code == 126:
        return "command_not_executable", "Check the executable path and permissions."
    return "unclassified_nonzero", "Inspect the scoped stderr and correct the actual failure before retrying."


class BoundedOutput:
    """Keep exact small output; retain the head and tail of large output."""
    def __init__(self, capacity: int):
        if capacity < 2:
            raise ValueError("Invalid output preview capacity")
        self.capacity = capacity
        self.head_capacity = capacity // 2
        self.tail_capacity = capacity - self.head_capacity
        self.head = bytearray()
        self.tail = bytearray()
        self.total = 0

    def append(self, chunk: bytes) -> None:
        self.total += len(chunk)
        take = min(len(chunk), self.head_capacity - len(self.head))
        self.head.extend(chunk[:take])
        if take < len(chunk):
            self.tail.extend(chunk[take:])
            if len(self.tail) > self.tail_capacity:
                del self.tail[:-self.tail_capacity]

    def result(self) -> tuple[str, bool, int]:
        omitted = self.total - len(self.head) - len(self.tail)
        marker = f"\n[... {omitted} bytes omitted ...]\n".encode() if omitted else b""
        return (bytes(self.head) + marker + bytes(self.tail)).decode("utf-8", "replace"), omitted > 0, omitted


def run_process(argv: list[str], *, cwd: Path, timeout: int, env: dict[str, str] | None = None) -> dict[str, Any]:
    # A process group is an early stop, not the isolation boundary; PID 1
    # still reaps all descendants before this invocation can settle.
    started = time.monotonic()
    try:
        process = subprocess.Popen(argv, cwd=str(cwd), env=env or clean_env(),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=True, bufsize=0, close_fds=True)
    except OSError as error:
        category = {errno.ENOENT: "command_missing", errno.EACCES: "command_not_executable",
                    errno.EMFILE: "descriptor_limit", errno.ENFILE: "descriptor_limit",
                    errno.EAGAIN: "resource_unavailable", errno.ENOMEM: "memory_allocation"}.get(error.errno, "launch_failed")
        return {"exit_code": None, "process_returncode": None, "termination_signal": None,
                "shell_signal_hint": None, "failure_reason": "launch_failed",
                "failure_category": category, "failure_hint": "Inspect the command, working directory and available resources.",
                "failure_evidence": "launch_errno", "launch_errno": error.errno,
                "duration_ms": round((time.monotonic()-started)*1000, 3),
                "timed_out": False, "stdout": "", "stderr": "", "stderr_tail": "",
                "stdout_truncated": False, "stderr_truncated": False,
                "stdout_bytes": 0, "stderr_bytes": 0, "output_limit_exceeded": False}
    selector = selectors.DefaultSelector()
    captures = {name: BoundedOutput(MAX_STDIO) for name in ("stdout", "stderr")}
    stderr_tail = bytearray()
    total = 0
    limit = 480 if session_meta().get("isolation") == "railway_linux_namespace_v1" else 60
    deadline = time.monotonic() + max(1, min(timeout, limit))
    timed_out = output_limit = False
    try:
        for name, stream in (("stdout", process.stdout), ("stderr", process.stderr)):
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ, name)
        while selector.get_map() or process.poll() is None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                break
            if not selector.get_map():
                time.sleep(min(remaining, .02))
                continue
            for key, _ in selector.select(min(remaining, .1)):
                # One excess byte is sufficient evidence. Never drain an
                # unbounded queue during termination, even if both pipes flood.
                try:
                    chunk = os.read(key.fileobj.fileno(), min(65536, MAX_PROCESS_OUTPUT-total+1))
                except BlockingIOError:
                    continue
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                total += len(chunk)
                if key.data == "stderr":
                    stderr_tail.extend(chunk)
                    if len(stderr_tail) > 8192:
                        del stderr_tail[:-8192]
                captures[key.data].append(chunk)
                if total > MAX_PROCESS_OUTPUT:
                    output_limit = True
                    break
            if output_limit:
                break
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        selector.close()
        for stream in (process.stdout, process.stderr):
            stream.close()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            # Namespace PID 1 owns the final cleanup receipt.
            timed_out = timed_out or not output_limit
    exit_code = process.returncode
    terminated_signal = -exit_code if exit_code is not None and exit_code < 0 else None
    shell_signal_hint = exit_code - 128 if argv[0] == "/bin/bash" and exit_code is not None and 128 < exit_code < 193 else None
    signal_number = terminated_signal or shell_signal_hint
    reason = ("output_limit" if output_limit else "deadline" if timed_out else
              "file_size_limit" if signal_number == signal.SIGXFSZ else
              "cpu_limit" if signal_number == signal.SIGXCPU else
              "process_killed" if signal_number == signal.SIGKILL else
              "process_signal" if signal_number else "nonzero_exit" if exit_code else None)
    stdout_text, stdout_truncated, stdout_omitted = captures["stdout"].result()
    stderr_text, stderr_truncated, stderr_omitted = captures["stderr"].result()
    tail_text = stderr_tail.decode("utf-8", "replace")
    category, hint = process_failure_hint(reason, exit_code, stderr_text + "\n" + tail_text)
    if output_limit:
        category, hint = "output_limit", "Reduce output or write results to an authorized workspace file."
    evidence = ("supervisor_output_budget" if output_limit else "supervisor_deadline" if timed_out else
                "observed_signal" if terminated_signal else "shell_signal_hint" if shell_signal_hint else
                "output_hint" if reason else None)
    return {
        "exit_code": None if timed_out or output_limit else exit_code,
        "process_returncode": exit_code,
        "termination_signal": terminated_signal,
        "shell_signal_hint": shell_signal_hint,
        "failure_reason": reason,
        "failure_category": category,
        "failure_hint": hint,
        "failure_evidence": evidence,
        "duration_ms": round((time.monotonic()-started)*1000, 3),
        "stderr_tail": tail_text if reason else "",
        "timed_out": timed_out,
        "stdout": stdout_text, "stderr": stderr_text,
        "stdout_truncated": stdout_truncated or output_limit,
        "stderr_truncated": stderr_truncated or output_limit,
        "stdout_bytes": captures["stdout"].total,
        "stderr_bytes": captures["stderr"].total,
        "stdout_omitted_bytes": stdout_omitted,
        "stderr_omitted_bytes": stderr_omitted,
        "output_limit_exceeded": output_limit,
        "output_budget_bytes": MAX_PROCESS_OUTPUT,
    }


# Advisory syntax checks on bounded changed source. Never execute the source,
# run project-supplied configs, or rewrite files. Use descriptor-relative reads
# because another authorized command may be writing the shared workspace.
_DIAGNOSTIC_EXTENSIONS = {".py", ".js", ".mjs", ".cjs", ".sh", ".json"}
_DIAGNOSTIC_IGNORE = {".git", "node_modules", ".venv", "__pycache__", "build", "dist"}


def diagnostic_snapshot():
    entries, scanned, complete = {}, 0, True
    pending = [ROOT]
    while pending and scanned < 256:
        directory = pending.pop()
        try:
            with os.scandir(directory) as children:
                for item in children:
                    scanned += 1
                    if scanned > 256:
                        complete = False
                        break
                    if item.name in _DIAGNOSTIC_IGNORE or item.is_symlink():
                        continue
                    if item.is_dir(follow_symlinks=False):
                        pending.append(Path(item.path))
                    elif Path(item.name).suffix.lower() in _DIAGNOSTIC_EXTENSIONS and item.is_file(follow_symlinks=False):
                        info = item.stat(follow_symlinks=False)
                        entries[Path(item.path).relative_to(ROOT).as_posix()] = (info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size)
        except OSError:
            complete = False
    return entries, complete and not pending and scanned <= 256


def diagnostic_source(relative):
    parts = relative.split("/")
    if not parts or any(p in ("", ".", "..") for p in parts):
        raise ValueError("Invalid diagnostic path")
    fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        for part in parts[:-1]:
            nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
            os.close(fd)
            fd = nxt
        source = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=fd)
        try:
            info = os.fstat(source)
            if not stat.S_ISREG(info.st_mode) or info.st_size > 131072:
                raise ValueError("Diagnostic source exceeds policy")
            with os.fdopen(os.dup(source), "rb") as stream:
                data = stream.read(131073)
            after = os.fstat(source)
            if len(data) > 131072 or (info.st_size, info.st_mtime_ns, info.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError("Diagnostic source changed")
            return data
        finally:
            os.close(source)
    finally:
        os.close(fd)


def changed_file_diagnostics(before):
    old, old_complete = before
    new, complete = diagnostic_snapshot()
    changed = sorted(name for name, stamp in new.items() if (old_complete or name in old) and old.get(name) != stamp)
    diagnostics, checked, skipped = [], 0, 0
    deadline = time.monotonic() + 2
    for name in changed[:8]:
        if time.monotonic() >= deadline:
            break
        suffix = Path(name).suffix.lower()
        source, line, column = suffix[1:], None, None
        try:
            data = diagnostic_source(name)
            if suffix == ".py":
                source = "python-ast"
                ast.parse(data, filename="/workspace/work/" + name)
            elif suffix == ".json":
                source = "json"
                json.loads(data)
            else:
                source = "bash" if suffix == ".sh" else "node"
                argv = ["/bin/bash", "--noprofile", "--norc", "-n"] if suffix == ".sh" else ["/usr/bin/node", "--check", *(["--input-type=module"] if suffix == ".mjs" else [])]
                # Input is bounded and source is parsed, not executed.
                parsed = subprocess.run(argv, input=data, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}, cwd=ROOT,
                                        timeout=max(.05, deadline-time.monotonic()), check=False)
                if parsed.returncode:
                    raise SyntaxError("Syntax check failed")
            checked += 1
        except (SyntaxError, json.JSONDecodeError) as error:
            checked += 1
            line = getattr(error, "lineno", None)
            column = getattr(error, "offset", None) or getattr(error, "colno", None)
            diagnostics.append({"path": "/workspace/work/" + name, "line": line, "column": column,
                                "severity": "error", "source": source, "code": "SYNTAX_ERROR",
                                "message": "Source did not pass the syntax check."})
        except (OSError, ValueError, UnicodeError, subprocess.TimeoutExpired, RecursionError):
            skipped += 1
    return {"diagnostics": diagnostics, "diagnostic_files_checked": checked,
            "diagnostic_files_skipped": max(skipped, len(changed)-checked),
            "diagnostics_complete": old_complete and complete and checked == len(changed)}


def terminal_exec(args: dict[str, Any]) -> dict[str, Any]:
    command = str(args.get('command') or '')
    if not command:
        raise ValueError('command is required')
    cwd = safe_path(args.get('cwd'))
    timeout = max(1, min(int(args.get('timeout_seconds') or 120), 900))
    env = clean_env(dict(args.get('env') or {}))
    if bool(args.get('background')):
        process_id = hashlib.sha256(os.urandom(32)).hexdigest()[:24]
        process_dir = STATE / 'processes'
        process_dir.mkdir(parents=True, exist_ok=True)
        log_path = process_dir / f'{process_id}.log'
        log_handle = log_path.open('ab', buffering=0)
        process = subprocess.Popen(
            ['/bin/bash', '--noprofile', '--norc', '-c', command],
            cwd=str(cwd),
            env=env,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        meta = {
            'process_id': process_id,
            'pid': process.pid,
            'command': command[:4000],
            'cwd': rel(cwd),
            'log_path': str(log_path),
            'started_at': time.time(),
        }
        (process_dir / f'{process_id}.json').write_text(json.dumps(meta), encoding='utf-8')
        return {'background': True, **meta}
    return {'background': False, **run_process(['/bin/bash', '--noprofile', '--norc', '-c', command], cwd=cwd, timeout=timeout, env=env)}


def python_exec(args: dict[str, Any]) -> dict[str, Any]:
    code = str(args.get('code') or '')
    if not code:
        raise ValueError('code is required')
    cwd = safe_path(args.get('cwd'))
    timeout = max(1, min(int(args.get('timeout_seconds') or 120), 900))
    return run_process(application_argv(code), cwd=cwd, timeout=timeout)


def files_list(args: dict[str, Any]) -> dict[str, Any]:
    target = safe_path(args.get('path'))
    if not target.exists():
        raise FileNotFoundError('path not found')
    limit = max(1, min(int(args.get('max_entries') or 500), 5000))
    recursive = bool(args.get('recursive'))
    paths = target.rglob('*') if target.is_dir() and recursive else target.iterdir() if target.is_dir() else [target]
    items = []
    for examined,path in enumerate(paths):
        if len(items)>=limit or examined>=20000:
            break
        try:
            path=safe_path(str(path.relative_to(ROOT)))
            stat=path.stat()
        except (OSError,ValueError):
            continue
        items.append({
            'path': rel(path),
            'type': 'directory' if path.is_dir() else 'file',
            'size_bytes': stat.st_size if path.is_file() else None,
            'modified_at': stat.st_mtime,
        })
    return {'path': rel(target), 'items': items, 'truncated': len(items) >= limit}


def files_read(args: dict[str, Any]) -> dict[str, Any]:
    target = safe_path(args.get('path'))
    if not target.is_file():
        raise FileNotFoundError('file not found')
    maximum = max(1, min(int(args.get('max_bytes') or 2_000_000), MAX_FILE_BYTES))
    with target.open('rb') as handle:
        raw=handle.read(maximum+1)
        size=os.fstat(handle.fileno()).st_size
    content,truncated=bounded_text(raw,maximum)
    return {'path':rel(target),'content':content,'size_bytes':size,'truncated':truncated or size>maximum}


def files_write(args: dict[str, Any]) -> dict[str, Any]:
    target = safe_path(args.get('path'))
    raw = str(args.get('content') or '').encode('utf-8')
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError('file write exceeds Computer limit')
    target.parent.mkdir(parents=True, exist_ok=True)
    mode = 'ab' if bool(args.get('append')) else 'wb'
    with target.open(mode) as handle:
        handle.write(raw)
    return {'path': rel(target), 'size_bytes': target.stat().st_size}


def files_mkdir(args: dict[str, Any]) -> dict[str, Any]:
    target = safe_path(args.get('path'))
    target.mkdir(parents=True, exist_ok=True)
    return {'path': rel(target), 'created': True}


def files_remove(args: dict[str, Any]) -> dict[str, Any]:
    target = safe_path(args.get('path'))
    if target == ROOT:
        raise ValueError('cannot remove the Computer workspace root')
    if not target.exists():
        return {'path': rel(target), 'removed': False, 'missing': True}
    if target.is_dir():
        if any(target.iterdir()) and not bool(args.get('recursive')):
            raise ValueError('directory is not empty; recursive=true is required')
        shutil.rmtree(target)
    else:
        target.unlink()
    return {'path': rel(target), 'removed': True}


def files_move(args: dict[str, Any]) -> dict[str, Any]:
    source = safe_path(args.get('source'))
    destination = safe_path(args.get('destination'))
    if not source.exists():
        raise FileNotFoundError('source path not found')
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(destination))
    return {'source': rel(source), 'destination': rel(destination), 'moved': True}


def files_search(args: dict[str, Any]) -> dict[str, Any]:
    target = safe_path(args.get('path'))
    query = str(args.get('query') or '')
    if not query:
        raise ValueError('query is required')
    pattern = str(args.get('glob') or '*')
    limit = max(1, min(int(args.get('max_matches') or 200), 1000))
    matches: list[dict[str, Any]] = []
    candidates = target.rglob('*') if target.is_dir() else [target]
    needle = query.lower()
    for examined,path in enumerate(candidates):
        if len(matches)>=limit or examined>=20000:
            break
        try:
            path=safe_path(str(path.relative_to(ROOT)))
        except (OSError,ValueError):
            continue
        if not path.is_file() or not fnmatch.fnmatch(path.name, pattern):
            continue
        if needle in path.name.lower():
            matches.append({'path': rel(path), 'kind': 'filename'})
        try:
            if path.stat().st_size > 2_000_000:
                continue
            with path.open('rb') as handle:
                text=handle.read(2_000_001).decode('utf-8','replace')
        except OSError:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if needle in line.lower():
                matches.append({'path': rel(path), 'kind': 'content', 'line': number, 'text': line[:1000]})
                if len(matches) >= limit:
                    break
    return {'query': query, 'matches': matches, 'truncated': len(matches) >= limit}


def process_list(_: dict[str, Any]) -> dict[str, Any]:
    process_dir = STATE / 'processes'
    process_dir.mkdir(parents=True, exist_ok=True)
    items = []
    for meta_path in sorted(process_dir.glob('*.json')):
        try:
            meta = json.loads(meta_path.read_text('utf-8'))
            pid = int(meta.get('pid') or 0)
            running = False
            if pid > 0:
                try:
                    os.kill(pid, 0)
                    running = True
                except OSError:
                    pass
            items.append({**meta, 'state': 'running' if running else 'exited'})
        except Exception:
            continue
    return {'processes': items}


def process_kill(args: dict[str, Any]) -> dict[str, Any]:
    process_id = str(args.get('process_id') or '')
    meta_path = STATE / 'processes' / f'{process_id}.json'
    if not meta_path.is_file():
        raise FileNotFoundError('background process not found')
    meta = json.loads(meta_path.read_text('utf-8'))
    pid = int(meta.get('pid') or 0)
    sig = {'TERM': signal.SIGTERM, 'KILL': signal.SIGKILL, 'INT': signal.SIGINT}.get(str(args.get('signal') or 'TERM'), signal.SIGTERM)
    try:
        os.killpg(pid, sig)
        stopped = True
    except ProcessLookupError:
        stopped = False
    return {'process_id': process_id, 'pid': pid, 'stopped': stopped}


GIT_ALLOWED = {
    'status', 'diff', 'log', 'show', 'branch', 'checkout', 'switch', 'restore', 'add', 'commit',
    'init', 'clone', 'fetch', 'pull', 'rev-parse', 'ls-files', 'remote', 'tag', 'merge', 'rebase',
}
NETWORK_GIT = {'clone', 'fetch', 'pull'}


def git_tool(tool: str, args: dict[str, Any]) -> dict[str, Any]:
    cwd = safe_path(args.get('cwd'))
    if tool == 'git.status':
        git_args = ['status', '--short', '--branch']
    elif tool == 'git.diff':
        git_args = ['diff']
        if bool(args.get('staged')):
            git_args.append('--cached')
        if args.get('path'):
            git_args.extend(['--', str(args['path'])])
    else:
        git_args = [str(v) for v in list(args.get('args') or [])]
        if not git_args:
            raise ValueError('git args are required')
        if git_args[0] not in GIT_ALLOWED:
            raise PermissionError(f'git subcommand is not enabled: {git_args[0]}')
        if git_args[0] in NETWORK_GIT:
            network_allowed()
    timeout = max(1, min(int(args.get('timeout_seconds') or 120), 900))
    return run_process(['git', *git_args], cwd=cwd, timeout=timeout)


def public_url(raw: str) -> str:
    parsed = urlparse(raw)
    if parsed.scheme not in {'http', 'https'} or not parsed.hostname:
        raise ValueError('only public HTTP(S) URLs are allowed')
    host = parsed.hostname.lower()
    if host in {'localhost', 'localhost.localdomain'} or host.endswith('.local'):
        raise PermissionError('local/private network targets are blocked')
    port = parsed.port or (443 if parsed.scheme == 'https' else 80)
    for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
        address = ipaddress.ip_address(item[4][0])
        if (
            address.is_private or address.is_loopback or address.is_link_local or address.is_multicast
            or address.is_reserved or address.is_unspecified
        ):
            raise PermissionError('private/link-local network targets are blocked')
    return raw


def public_request(method: str, url: str, timeout: int = 30) -> requests.Response:
    network_allowed()
    current = public_url(url)
    import requests  # Optional web-only dependency; offline startup must not import it.
    session = requests.Session()
    request_method = method.upper()
    for redirect_count in range(MAX_REDIRECTS + 1):
        response = session.request(request_method, current, allow_redirects=False, timeout=timeout, headers={'User-Agent': 'Operly-Agent-Computer/2'})
        if response.status_code not in {301, 302, 303, 307, 308}:
            return response
        location = response.headers.get('location')
        if not location:
            return response
        if redirect_count >= MAX_REDIRECTS:
            raise ValueError('too many redirects')
        current = public_url(urljoin(response.url, location))
        if response.status_code == 303 and request_method != 'HEAD':
            request_method = 'GET'
    raise ValueError('too many redirects')


def web_fetch(args: dict[str, Any]) -> dict[str, Any]:
    method = str(args.get('method') or 'GET').upper()
    if method not in {'GET', 'HEAD'}:
        raise ValueError('method must be GET or HEAD')
    response = public_request(method, str(args.get('url') or ''), timeout=30)
    maximum = max(1, min(int(args.get('max_bytes') or 2_000_000), 5_000_000))
    raw = response.content
    content, truncated = bounded_text(raw, maximum)
    return {
        'url': response.url,
        'status_code': response.status_code,
        'content_type': response.headers.get('content-type'),
        'content': '' if method == 'HEAD' else content,
        'size_bytes': len(raw),
        'truncated': truncated,
    }


def web_download(args: dict[str, Any]) -> dict[str, Any]:
    response = public_request('GET', str(args.get('url') or ''), timeout=60)
    response.raise_for_status()
    maximum = max(1, min(int(args.get('max_bytes') or MAX_DOWNLOAD_BYTES), MAX_DOWNLOAD_BYTES))
    raw = response.content
    if len(raw) > maximum:
        raise ValueError('download exceeds Computer limit')
    target = safe_path(args.get('destination'))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return {'url': response.url, 'path': rel(target), 'size_bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def browser_state_path() -> Path:
    path = STATE / 'browser'
    path.mkdir(parents=True, exist_ok=True)
    return path


def browser_current_url() -> str | None:
    path = browser_state_path() / 'url.txt'
    if not path.is_file():
        return None
    value = path.read_text('utf-8').strip()
    return value or None


def save_browser_url(value: str) -> None:
    (browser_state_path() / 'url.txt').write_text(value, encoding='utf-8')


def locator(page: Any, selector: str):
    raw = str(selector or '').strip()
    if not raw:
        raise ValueError('selector is required')
    if raw.startswith('text='):
        return page.get_by_text(raw[5:], exact=False).first
    if raw.startswith('role='):
        spec = raw[5:]
        if '[name=' in spec and spec.endswith(']'):
            role, name = spec.split('[name=', 1)
            return page.get_by_role(role, name=name[:-1]).first
        return page.get_by_role(spec).first
    return page.locator(raw).first


def with_browser(action):
    network_allowed()
    from playwright.sync_api import sync_playwright

    state_dir = browser_state_path()
    storage = state_dir / 'storage.json'
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path='/usr/bin/chromium', args=['--no-sandbox', '--disable-dev-shm-usage'])
        context_args: dict[str, Any] = {}
        if storage.is_file():
            context_args['storage_state'] = str(storage)
        context = browser.new_context(**context_args)

        def guard(route, request):
            try:
                parsed = urlparse(request.url)
                if parsed.scheme in {'data', 'blob', 'about'}:
                    route.continue_()
                    return
                public_url(request.url)
                route.continue_()
            except Exception:
                route.abort()

        context.route('**/*', guard)
        page = context.new_page()
        current = browser_current_url()
        if current:
            page.goto(public_url(current), wait_until='domcontentloaded', timeout=60_000)
        result = action(page, context)
        context.storage_state(path=str(storage))
        save_browser_url(page.url)
        context.close()
        browser.close()
        return result


def browser_tool(tool: str, args: dict[str, Any]) -> dict[str, Any]:
    if tool == 'browser.open':
        network_allowed()
        browser_state_path()
        return {'state': 'ready', 'url': browser_current_url() or 'about:blank', 'engine': 'chromium-playwright'}
    if tool == 'browser.close':
        shutil.rmtree(browser_state_path(), ignore_errors=True)
        return {'state': 'closed'}

    def action(page, context):
        if tool == 'browser.navigate':
            url = public_url(str(args.get('url') or ''))
            wait_until = str(args.get('wait_until') or 'domcontentloaded')
            timeout = max(1, min(int(args.get('timeout_seconds') or 60), 900)) * 1000
            response = page.goto(url, wait_until=wait_until, timeout=timeout)
            return {'url': page.url, 'title': page.title(), 'status_code': response.status if response else None}
        if tool == 'browser.snapshot':
            maximum = max(1000, min(int(args.get('max_chars') or 40000), 100000))
            data = page.evaluate("""() => {
                const clean = s => String(s || '').replace(/\\s+/g,' ').trim();
                const items = [...document.querySelectorAll('a,button,input,textarea,select,[role]')].slice(0,500).map((el,i) => ({
                    index:i, tag:el.tagName.toLowerCase(), role:el.getAttribute('role') || '',
                    text:clean(el.innerText || el.value || el.getAttribute('aria-label') || el.getAttribute('placeholder') || '').slice(0,300),
                    id:el.id || '', name:el.getAttribute('name') || '', href:el.getAttribute('href') || ''
                }));
                return {title:document.title,url:location.href,text:clean(document.body?.innerText || ''),interactive:items};
            }""")
            text = str(data.get('text') or '')
            data['text'] = text[:maximum]
            data['truncated'] = len(text) > maximum
            return data
        if tool == 'browser.click':
            locator(page, str(args.get('selector') or '')).click(timeout=max(1, min(int(args.get('timeout_seconds') or 30), 900)) * 1000)
            return {'url': page.url, 'title': page.title(), 'clicked': True}
        if tool == 'browser.type':
            loc = locator(page, str(args.get('selector') or ''))
            loc.fill(str(args.get('text') or ''), timeout=max(1, min(int(args.get('timeout_seconds') or 30), 900)) * 1000)
            if bool(args.get('press_enter')):
                loc.press('Enter')
            return {'url': page.url, 'typed': True}
        if tool == 'browser.press':
            key = str(args.get('key') or '')
            if args.get('selector'):
                locator(page, str(args.get('selector'))).press(key)
            else:
                page.keyboard.press(key)
            return {'url': page.url, 'pressed': key}
        if tool == 'browser.evaluate':
            expression = str(args.get('expression') or '')
            return {'url': page.url, 'value': page.evaluate(expression)}
        if tool == 'browser.screenshot':
            target = safe_path(args.get('path') or 'screenshots/page.png')
            if target.suffix.lower() != '.png':
                target = target.with_suffix('.png')
            target.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(target), full_page=bool(args.get('full_page', True)))
            return {'url': page.url, 'path': rel(target), 'size_bytes': target.stat().st_size}
        raise ValueError(f'unknown browser tool: {tool}')

    return with_browser(action)


def artifact_import(args: dict[str, Any]) -> dict[str, Any]:
    target = safe_path(args.get('path'))
    raw = base64.b64decode(str(args.get('content_base64') or ''), validate=True)
    if len(raw) > MAX_ARTIFACT_BYTES:
        raise ValueError('artifact exceeds Computer import limit')
    if args.get('create_only') is True:
        # Request-scoped staging only: descriptor-relative atomic creation at
        # the workspace root. Existing files, symlinks and races fail closed.
        path = args.get('path')
        if not isinstance(path,str) or not path.startswith('dz-input-') or '/' in path or chr(92) in path:
            raise ValueError('Invalid staging filename')
        root_fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=root_fd)
            with os.fdopen(fd, 'w+b') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
                stream.seek(0)
                observed=stream.read(len(raw)+1)
                opened=os.fstat(stream.fileno())
                named=os.stat(path,dir_fd=root_fd,follow_symlinks=False)
                if (observed!=raw or (opened.st_dev,opened.st_ino)!=(named.st_dev,named.st_ino)):
                    raise ValueError('Staged input readback mismatch')
        finally:
            os.close(root_fd)
        return {'path': path, 'size_bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'content_type': args.get('content_type')}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return {'path': rel(target), 'size_bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'content_type': args.get('content_type')}


def artifact_export(args: dict[str, Any]) -> dict[str, Any]:
    target = safe_path(args.get('path'))
    if not target.is_file():
        raise FileNotFoundError('artifact file not found')
    maximum = max(1, min(int(args.get('max_bytes') or MAX_ARTIFACT_BYTES), MAX_ARTIFACT_BYTES))
    with target.open('rb') as handle:
        if os.fstat(handle.fileno()).st_size>maximum:
            raise ValueError('artifact exceeds Computer export limit')
        raw=handle.read(maximum+1)
    if len(raw) > maximum:
        raise ValueError('artifact exceeds Computer export limit')
    return {'path': rel(target), 'size_bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'content_base64': base64.b64encode(raw).decode('ascii')}


def environment_info(_: dict[str, Any]) -> dict[str, Any]:
    commands = ['python', 'manim', 'blender', 'espeak-ng', 'flite', 'freecadcmd', 'openscad', 'ffprobe', 'latex', 'vite', 'python3', 'node', 'npm', 'git', 'rg', 'jq', 'curl', 'wget', 'chromium', 'ffmpeg', 'docker']
    return {
        'workspace': str(ROOT),
        'python': sys.version.split()[0],
        'application_python': APP_PYTHON,
        'python_packages': json.loads(Path('/opt/dz-python-packages.json').read_text()) if Path('/opt/dz-python-packages.json').is_file() else [],
        'web_packages': WEB_ROOT + '/node_modules',
        'local_network': session_meta().get('localNetwork') is True,
        'network_policy': network_policy(),
        'commands': {name: shutil.which(name, path=clean_env()['PATH']) for name in commands},
        'profile': session_meta().get('profile'),
    }


def dispatch(tool: str, args: dict[str, Any]) -> dict[str, Any]:
    if tool == 'terminal.exec':
        return terminal_exec(args)
    if tool == 'python.exec':
        return python_exec(args)
    if tool == 'files.list':
        return files_list(args)
    if tool == 'files.read':
        return files_read(args)
    if tool == 'files.write':
        return files_write(args)
    if tool == 'files.mkdir':
        return files_mkdir(args)
    if tool == 'files.remove':
        return files_remove(args)
    if tool == 'files.move':
        return files_move(args)
    if tool == 'files.search':
        return files_search(args)
    if tool == 'process.list':
        return process_list(args)
    if tool == 'process.kill':
        return process_kill(args)
    if tool in {'git.status', 'git.diff', 'git.exec'}:
        return git_tool(tool, args)
    if tool == 'web.fetch':
        return web_fetch(args)
    if tool == 'web.download':
        return web_download(args)
    if tool.startswith('browser.'):
        return browser_tool(tool, args)
    if tool == 'artifact.import':
        return artifact_import(args)
    if tool == 'artifact.export':
        return artifact_export(args)
    if tool == 'environment.info':
        return environment_info(args)
    raise ValueError(f'unknown Computer tool: {tool}')



# Installed by a root-owned helper running as the scoped unprivileged UID.
# libseccomp's default native architecture filter rejects other ABI calls.
# Deny the network syscall family (including UNIX sockets), descriptor
# retrieval and io_uring, which could otherwise bypass individual checks.
# The irreversible no_new_privs/filter state is inherited across fork/exec.
_OFFLINE_SYSCALLS = (
    "socket", "socketpair", "connect", "bind", "listen", "accept", "accept4",
    "sendto", "sendmsg", "sendmmsg", "recvfrom", "recvmsg", "recvmmsg",
    "getsockopt", "setsockopt", "getsockname", "getpeername", "shutdown",
    "io_uring_setup", "io_uring_enter", "io_uring_register", "pidfd_getfd",
    "ptrace", "process_vm_readv", "process_vm_writev", "bpf",
    "unshare", "setns",
)
def namespace_local_network() -> bool:
    meta = session_meta()
    if meta.get("isolation") != "railway_linux_namespace_v1" or meta.get("localNetwork") is not True:
        return False
    if not os.statvfs('/opt/dz-computer-public.json').f_flag & os.ST_RDONLY:
        raise RuntimeError("Local network image metadata is writable")
    interfaces = {line.split(":", 1)[0].strip() for line in Path("/proc/net/dev").read_text().splitlines()[2:] if ":" in line}
    if interfaces != {"lo"}:
        raise RuntimeError("Private loopback network required")
    routes = Path("/proc/net/route").read_text().splitlines()[1:]
    if any(line.split()[0] != "lo" for line in routes if line.strip()):
        raise RuntimeError("Unexpected network route")
    return True


def install_offline_filter() -> None:
    # Close inherited descriptors other than stdin/stdout/stderr (the runner
    # supplies /dev/null and a root-owned output file). Failure is fatal.
    local = namespace_local_network()
    for name in os.listdir("/proc/self/fd"):
        fd = int(name)
        if fd > 2:
            try:
                os.close(fd)
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong,
                           ctypes.c_ulong, ctypes.c_ulong]
    libc.prctl.restype = ctypes.c_int
    if libc.prctl(38, 1, 0, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS
        raise RuntimeError("Cannot enforce no_new_privs")
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_attr_set.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
    lib.seccomp_attr_set.restype = ctypes.c_int
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                     ctypes.c_int, ctypes.c_uint]
    lib.seccomp_rule_add.restype = ctypes.c_int
    class ArgCmp(ctypes.Structure):
        _fields_ = [("arg", ctypes.c_uint), ("op", ctypes.c_int), ("datum_a", ctypes.c_uint64), ("datum_b", ctypes.c_uint64)]
    lib.seccomp_rule_add_array.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint, ctypes.POINTER(ArgCmp)]
    lib.seccomp_rule_add_array.restype = ctypes.c_int
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_load.restype = ctypes.c_int
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.restype = None
    ctx = lib.seccomp_init(0x7fff0000)  # SCMP_ACT_ALLOW
    if not ctx:
        raise RuntimeError("Cannot create offline syscall policy")
    try:
        if lib.seccomp_attr_set(ctx, 2, 0x80000000) != 0:  # ACT_BADARCH: kill process
            raise RuntimeError("Cannot enforce native syscall architecture")
        for name in _OFFLINE_SYSCALLS:
            if local and name in _OFFLINE_SYSCALLS[:18]:
                if name in ("socket", "socketpair"):
                    nr = lib.seccomp_syscall_resolve_name(name.encode("ascii"))
                    allowed = {socket.AF_UNIX, socket.AF_INET, socket.AF_INET6} if name == "socket" else {socket.AF_UNIX}
                    # Reject every other address family, including packet, netlink and vsock.
                    for family in range(11):
                        if family not in allowed:
                            cmp = ArgCmp(0, 4, family, 0) # SCMP_CMP_EQ
                            if lib.seccomp_rule_add_array(ctx, 0x00050000 | errno.EPERM, nr, 1, ctypes.byref(cmp)) != 0:
                                raise RuntimeError("Cannot add local socket rule")
                    cmp = ArgCmp(0, 5, 11, 0) # SCMP_CMP_GE
                    if lib.seccomp_rule_add_array(ctx, 0x00050000 | errno.EPERM, nr, 1, ctypes.byref(cmp)) != 0:
                        raise RuntimeError("Cannot add local socket rule")
                continue
            nr = lib.seccomp_syscall_resolve_name(name.encode("ascii"))
            # A negative pseudo-number denotes a non-native syscall. All
            # modern native syscall names above must resolve except accept
            # on architectures that implement accept4 only.
            if nr < 0:
                if name == "accept":
                    continue
                raise RuntimeError("Offline syscall policy not supported")
            if lib.seccomp_rule_add(ctx, 0x00050000 | errno.EPERM, nr, 0) != 0:
                raise RuntimeError("Cannot add offline syscall rule")
        if lib.seccomp_load(ctx) != 0:
            raise RuntimeError("Cannot load offline syscall policy")
    finally:
        lib.seccomp_release(ctx)
    if libc.prctl(39, 0, 0, 0, 0) != 1:  # PR_GET_NO_NEW_PRIVS
        raise RuntimeError("No-new-privileges verification failed")


# Landlock ABI 3 is the minimum for this reviewed filesystem policy. Use
# native x86_64/aarch64 syscall numbers only; unknown architectures fail closed.
# Mount namespaces remain the primary authority; Landlock is additional
# inherited protection against access even to a mistakenly mounted pathname.
def install_namespace_landlock() -> int:
    if os.uname().machine not in {"x86_64", "aarch64"}:
        raise RuntimeError("Unsupported Landlock architecture")
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    def call(number, *args):
        result = libc.syscall(ctypes.c_long(number), *args)
        if result < 0:
            raise OSError(ctypes.get_errno(), "Landlock policy syscall failed")
        return result
    abi = call(444, ctypes.c_void_p(), ctypes.c_size_t(0), ctypes.c_uint(1))
    if abi < 3:
        raise RuntimeError("Landlock ABI 3 required")
    class Ruleset(ctypes.Structure):
        _fields_ = [("handled_access_fs", ctypes.c_uint64)]
    class Rule(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]
    execute, write, read, list_dir = (1 << n for n in range(4))
    read_exec = execute | read | list_dir
    # Regular files, dirs, sockets and private temporary state only; no new
    # block/character devices. REFER and TRUNCATE are explicitly handled.
    workspace_rights = read_exec | write | sum(1 << n for n in (4, 5, 7, 8, 9, 10, 12, 13, 14))
    attr = Ruleset((1 << 15) - 1)
    ruleset = call(444, ctypes.byref(attr), ctypes.c_size_t(ctypes.sizeof(attr)), ctypes.c_uint(0))
    try:
        def allow(path, rights, *, optional=False):
            try:
                fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
            except FileNotFoundError:
                if optional:
                    return
                raise
            try:
                rule = Rule(rights, fd)
                call(445, ctypes.c_int(ruleset), ctypes.c_int(1), ctypes.byref(rule), ctypes.c_uint(0))
            finally:
                os.close(fd)
        allow("/usr", read_exec)
        allow("/etc", read | list_dir)
        allow("/proc", read | list_dir)
        allow("/dev", read | write | list_dir)
        allow("/dev/shm", workspace_rights)
        allow("/tmp", workspace_rights)
        allow(str(ROOT), workspace_rights)
        allow(str(STATE / "tmp"), workspace_rights)
        for path in ("/opt/operly-py", "/opt/dz-web", "/opt/dz-wheelhouse", "/var/lib/texmf"):
            allow(path, read_exec, optional=True)
        for path in ("/opt/dz-computer-public.json", "/opt/dz-python-packages.json",
                     "/opt/operly-computer-tool.py", "/opt/dz-namespace-guest.py"):
            allow(path, read, optional=True)
        # Directory traversal and stat are still possible. Do not grant broad
        # file reads to the synthetic root or the supervisor request area.
        call(446, ctypes.c_int(ruleset), ctypes.c_uint(0))
    finally:
        os.close(ruleset)
    return abi


def offline_probe(*, full_packages: bool = True) -> None:
    """Verify inherited network policy in every interpreter; package smoke is image qualification."""
    # Test direct socket creation and an exec'ed descendant. No traffic is sent.
    snippet = """import errno,socket
for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
    try:
        s=socket.socket(family,socket.SOCK_STREAM)
    except OSError as e:
        assert e.errno==errno.EPERM, e.errno
    else:
        s.close()
        raise RuntimeError("socket unexpectedly allowed")
try:
    a,b=socket.socketpair()
except OSError as e:
    assert e.errno==errno.EPERM, e.errno
else:
    a.close(); b.close()
    raise RuntimeError("socketpair unexpectedly allowed")
"""
    if namespace_local_network():
        snippet = """import socket, errno
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as local:
    local.bind(('127.0.0.1', 0))
    local.listen()
    with socket.create_connection(local.getsockname(), timeout=1) as client:
        peer, _ = local.accept()
        with peer:
            client.sendall(b'local')
            assert peer.recv(5) == b'local'
for family in (getattr(socket, 'AF_PACKET', 17), getattr(socket, 'AF_NETLINK', 16)):
    try:
        socket.socket(family, socket.SOCK_RAW)
    except OSError as e:
        assert e.errno == errno.EPERM
    else:
        raise RuntimeError('nonlocal socket unexpectedly allowed')
"""
    if session_meta().get("isolation") == "railway_linux_namespace_v1":
        snippet += """
from pathlib import Path
canary = Path('/workspace/.operly/landlock-canary')
for action in (lambda: canary.read_bytes(), lambda: canary.write_bytes(b'bad')):
    try:
        action()
    except PermissionError:
        pass
    else:
        raise RuntimeError("Landlock supervisor canary unexpectedly accessible")
"""
    exec(compile(snippet, "<offline-probe>", "exec"), {})
    # Exercise the exact application argv used by python_exec. No arbitrary
    # guest stderr or paths are exposed; use fixed diagnostic categories.
    system = subprocess.run([PYTHON, "-I", "-B", "-S", "-c", snippet],
                            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,timeout=5,check=False)
    if system.returncode != 0:
        raise RuntimeError("Descendant offline policy failed")
    package_check = """
import importlib.util
for name in ('numpy','openpyxl','requests'):
    if importlib.util.find_spec(name) is None:
        raise SystemExit(103)
import numpy, openpyxl, requests
assert int(numpy.array([2,3]).sum()) == 5
assert openpyxl.Workbook().active is not None
""" if full_packages else ""
    application = subprocess.run(application_argv(snippet + package_check + "\nprint('DZ_APPLICATION_PROBE_PASS')\n"),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        timeout=7,check=False)
    if application.returncode==102:
        raise RuntimeError("Application package directory invalid")
    if application.returncode==103:
        raise RuntimeError("Application packages missing")
    if application.returncode!=0 or application.stdout!=b"DZ_APPLICATION_PROBE_PASS\n":
        if b"AssertionError" in application.stderr or b"unexpectedly allowed" in application.stderr:
            raise RuntimeError("Application socket verification failed")
        if b"ModuleNotFoundError" in application.stderr or b"ImportError" in application.stderr:
            raise RuntimeError("Application import failed")
        raise RuntimeError("Application interpreter offline policy failed")
    shell_command = "printf DZ_SHELL_PROBE_PASS"
    if session_meta().get("isolation") == "railway_linux_namespace_v1":
        # Exercise the real shell-descendant socket policy even in the core probe.
        shell_code = snippet + ("\nimport numpy, trimesh, manim\n" if full_packages else "") + "\nprint('DZ_SHELL_PROBE_PASS', end='')"
        shell_command = "python -c " + shlex.quote(shell_code)
    shell = subprocess.run(["/bin/bash","--noprofile","--norc","-c",shell_command], env=clean_env(),
                           stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=12,check=False)
    if shell.returncode != 0 or shell.stdout!=b"DZ_SHELL_PROBE_PASS":
        raise RuntimeError("Shell offline policy failed")


def main() -> int:
    # Run this before reading any caller-controlled arguments or dispatching
    # a command; there is no unfiltered fallback path in scoped v2.
    try:
        if network_policy() != "off":
            raise RuntimeError("Offline policy required")
        install_offline_filter()
        namespace_mode = session_meta().get("isolation") == "railway_linux_namespace_v1"
        probing = sys.argv[1:] in (["--offline-probe"], ["--offline-probe-core"])
        args = None
        if namespace_mode:
            # The helper owns the trusted result pipe. Do not let a same-UID
            # command access its memory or file descriptors through /proc.
            libc = ctypes.CDLL(None, use_errno=True)
            if libc.prctl(4, 0, 0, 0, 0) != 0:
                raise RuntimeError("Cannot protect Computer helper")
            # Load only the fixed supervisor-provided request, before removing
            # access to its directory. No user code has run yet.
            if not probing:
                if len(sys.argv) != 3 or Path(sys.argv[2]) != STATE / "request.json":
                    raise RuntimeError("Invalid namespace request source")
                args = load_args(sys.argv[2])
            install_namespace_landlock()
        if probing:
            offline_probe(full_packages=sys.argv[1:]==["--offline-probe"])
            print("DZ_OFFLINE_KERNEL_PROBE_PASS")
            return 0
    except Exception as error:
        # Only fixed diagnostic categories, never arbitrary exception strings.
        stage = {"Cannot enforce no_new_privs": 91, "Cannot create offline syscall policy": 92,
                 "Cannot enforce native syscall architecture": 93, "Offline syscall policy not supported": 94,
                 "Cannot add offline syscall rule": 95, "Cannot load offline syscall policy": 96,
                 "No-new-privileges verification failed": 97, "Descendant offline policy failed": 98, "Application interpreter offline policy failed": 100,
                 "Shell offline policy failed":101,"Cannot protect Computer helper":106,
                 "Unsupported Landlock architecture":107,"Landlock ABI 3 required":107,"[Errno 38] Landlock policy syscall failed":107, "Application package directory invalid":102,
                 "Application packages missing":103, "Application socket verification failed":104,
                 "Application import failed":105}.get(str(error), 99)
        emit({"ok":False,"error":"Offline isolation not established","error_type":"IsolationError"})
        return stage
    if len(sys.argv) != 3:
        emit({'ok': False, 'error': 'usage: computer_tool.py TOOL REQUEST_JSON'})
        return 2
    tool, request_path = sys.argv[1], sys.argv[2]
    try:
        ROOT.mkdir(parents=True, exist_ok=True)
        STATE.mkdir(parents=True, exist_ok=True)
        before = diagnostic_snapshot() if namespace_mode and tool in {"terminal.exec", "python.exec", "files.write"} else None
        result = dispatch(tool, args if args is not None else load_args(request_path))
        if before is not None:
            # Diagnostics are advisory; do not turn an executed user command
            # into a retryable failure merely because a validator is unavailable.
            try:
                result.update(changed_file_diagnostics(before))
            except Exception:
                result["diagnostics_complete"] = False
        emit({'ok': True, 'result': result})
        return 0
    except Exception as error:
        emit({'ok': False, 'error': str(error), 'error_type': type(error).__name__})
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
