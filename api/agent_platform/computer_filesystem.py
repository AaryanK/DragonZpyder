"""Deep Agents file I/O over an admitted Computer workspace.

The model sees /workspace as the root of the same disk used by Python, shell
and artifact transfer. The API never opens or executes workspace paths.
"""
import json
from pathlib import PurePosixPath

from deepagents.backends.protocol import (
    BackendProtocol, EditResult, GlobResult, GrepResult, LsResult, ReadResult, WriteResult,
)
from deepagents.backends.utils import compile_grep_include_glob

from .computer_run import ComputerRun
from .computer_contract import computer_receipt_error_code


WORKSPACE = PurePosixPath("/workspace")
_TEXT_LIMIT = 200_000
_LIST_LIMIT = 200
_PAGE_LIMIT = 24_000

# A single admitted operation avoids a read/write race between runners. Only
# the fixed program executes; the path and edit strings are Python literals.
_EDIT_PROGRAM = """
import json, os, stat, tempfile
from pathlib import Path

path, old, new, replace_all = args
root = Path.cwd()
target = root
for part in Path(path).parts:
    target = target / part
    if target.is_symlink():
        raise ValueError("Symlink paths are not permitted")
if not target.is_file() or root not in target.resolve().parents:
    raise ValueError("Workspace file not found")
with target.open("rb") as source:
    data = source.read(200001)
    mode = stat.S_IMODE(os.fstat(source.fileno()).st_mode)
if len(data) > 200000:
    raise ValueError("This file exceeds the inline edit limit")
content = data.decode("utf-8")
if old not in content and "\\r\\n" in content:
    old = old.replace("\\r\\n", "\\n").replace("\\n", "\\r\\n")
    new = new.replace("\\r\\n", "\\n").replace("\\n", "\\r\\n")
count = content.count(old)
if not count or (count != 1 and not replace_all):
    print(json.dumps({"error": "Expected an exact, unique match unless replace_all is set."}))
else:
    replacement = content.replace(old, new).encode("utf-8")
    if len(replacement) > 200000:
        raise ValueError("Edited file exceeds the inline edit limit")
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(replacement)
            output.flush()
            os.fchmod(output.fileno(), mode & 0o777)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
    print(json.dumps({"occurrences": count}))
"""


def _relative(path: str | None) -> str:
    if path in (None, "/"):
        return "."
    if not path or len(path) > 1024 or "\x00" in path or "\\" in path or path != path.strip():
        raise ValueError("Invalid Computer workspace path.")
    parsed = PurePosixPath(path)
    if ".." in parsed.parts or not parsed.is_relative_to(WORKSPACE):
        raise ValueError("Use an absolute path under /workspace.")
    relative = str(parsed.relative_to(WORKSPACE))
    if relative != relative.strip():
        raise ValueError("Invalid Computer workspace path.")
    return relative


def _mounted(path: str) -> str:
    relative = PurePosixPath(path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Invalid path in Computer receipt.")
    return str(WORKSPACE / relative)


class ComputerFilesystem(BackendProtocol):
    """Async filesystem operations using the same ComputerRun and limits."""

    def __init__(self, run: ComputerRun | None):
        self.run = run

    async def _execute(self, operation: str, args: dict) -> dict:
        if self.run is None:
            raise ValueError("Computer access is unavailable for this request.")
        try:
            result = await self.run.execute(operation, args)
        except Exception:
            reason = self.run.failure_code
            message = f"Computer stopped ({reason})." if reason else "Computer operation unavailable or unconfirmed."
            raise ValueError(message + " Do not replay unconfirmed writes.") from None
        if not isinstance(result, dict) or result.get("ok") is not True:
            error_code = computer_receipt_error_code(result, operation=operation)
            # The trusted virtual filesystem preflight recognizes these fixed
            # prefixes and relays only approved reason codes to telemetry.
            if error_code == "filesystem_not_found":
                raise ValueError("File not found in Computer workspace. Check the exact virtual path under /workspace.")
            if error_code == "permission_denied":
                raise ValueError("Permission denied by Computer workspace policy.")
            raise ValueError("Computer refused the file operation. Check the path and permissions.")
        return result

    async def _list(self, path, recursive):
        result = await self._execute("files.list", {
            "path": _relative(path), "max_entries": _LIST_LIMIT, "recursive": recursive,
        })
        entries = [
            {"path": _mounted(item["path"]), "is_dir": item["type"] == "directory",
             "size": item.get("size_bytes") or 0}
            for item in result["items"]
        ]
        return entries, result.get("truncated") is True

    async def als(self, path: str) -> LsResult:
        try:
            entries, truncated = await self._list(path, False)
            if truncated:
                return LsResult(error="Directory listing exceeded the bound. Use a narrower path or computer_shell.")
            return LsResult(entries=entries)
        except (KeyError, TypeError, ValueError) as error:
            return LsResult(error=str(error) if isinstance(error, ValueError) else "Invalid Computer listing receipt.")

    async def aread(self, file_path: str, offset: int = 0, limit: int = 2000) -> ReadResult:
        try:
            path = _relative(file_path)
            if limit <= 0:
                return ReadResult(file_data={"content": "", "encoding": "utf-8"}, no_lines_requested=True)
            result = await self._execute("files.read", {"path": path, "max_bytes": _TEXT_LIMIT})
            content = result.get("content")
            if not isinstance(content, str):
                return ReadResult(error="Invalid Computer file receipt.")
            if result.get("truncated") or "\x00" in content or "\ufffd" in content:
                return ReadResult(error="Use computer_python or computer_shell for large or non-text files.")
            lines = content.splitlines(keepends=True)
            offset = max(offset, 0)
            if offset >= len(lines):
                return ReadResult(file_data={"content": "", "encoding": "utf-8"})
            end = offset
            size = 0
            for line in lines[offset:offset + limit]:
                size += len(line.encode("utf-8"))
                if size > _PAGE_LIMIT:
                    break
                end += 1
            if end == offset:
                return ReadResult(error="Use computer_python or computer_shell to read this unusually long line.")
            return ReadResult(
                file_data={"content": "".join(lines[offset:end]), "encoding": "utf-8"},
                start_line=offset + 1, end_line=end, total_lines=len(lines),
                next_offset=end if end < len(lines) else None,
            )
        except ValueError as error:
            return ReadResult(error=str(error))

    async def awrite(self, file_path: str, content: str) -> WriteResult:
        try:
            path = _relative(file_path)
            if path == "." or len(content.encode("utf-8")) > _TEXT_LIMIT:
                return WriteResult(error="Write a text file under /workspace within the 200 KB limit.")
            await self._execute("files.write", {"path": path, "content": content})
            return WriteResult(path=_mounted(path))
        except ValueError as error:
            return WriteResult(error=str(error))

    async def aedit(self, file_path: str, old_string: str, new_string: str, replace_all: bool = False) -> EditResult:
        try:
            path = _relative(file_path)
            if path == "." or not old_string or old_string == new_string:
                return EditResult(error="Specify an existing text file and a nonempty string to replace.")
            code = f"args = {(path, old_string, new_string, replace_all)!r}\n" + _EDIT_PROGRAM
            if len(code.encode("utf-8")) > 32_000:
                return EditResult(error="Use computer_python or computer_shell for larger edits.")
            result = await self._execute("python.exec", {"code": code, "cwd": ".", "timeout_seconds": 30})
            if result.get("exit_code") != 0 or result.get("timed_out") or result.get("stdout_truncated"):
                return EditResult(error="Computer could not complete the edit. Check the file before retrying.")
            receipt = json.loads(result.get("stdout", ""))
            if not isinstance(receipt, dict):
                return EditResult(error="Invalid Computer edit receipt. Check the file before retrying.")
            if receipt.get("error"):
                return EditResult(error="Expected an exact, unique match unless replace_all is set.")
            count = receipt.get("occurrences")
            if type(count) is not int or count < 1:
                return EditResult(error="Invalid Computer edit receipt. Check the file before retrying.")
            return EditResult(path=_mounted(path), occurrences=count)
        except (TypeError, ValueError) as error:
            return EditResult(error=str(error) if isinstance(error, ValueError) else "Invalid Computer edit receipt.")

    async def aglob(self, pattern: str, path: str | None = None) -> GlobResult:
        try:
            root = WORKSPACE / _relative(path)
            matcher = compile_grep_include_glob(pattern)
            entries, truncated = await self._list(path, True)
            matches = [entry for entry in entries if matcher(str(PurePosixPath(entry["path"]).relative_to(root)))]
            return GlobResult(matches=matches, truncated=truncated, truncation_reason="budget" if truncated else None)
        except (KeyError, TypeError, ValueError) as error:
            return GlobResult(error=str(error) if isinstance(error, ValueError) else "Invalid Computer listing receipt.")

    async def agrep(self, pattern: str, path: str | None = None, glob: str | None = None,
                    *, max_count: int | None = None, ignore_case: bool = False) -> GrepResult:
        try:
            relative = _relative(path)
            root = WORKSPACE / relative
            matcher = compile_grep_include_glob(glob) if glob else None
            if not pattern or len(pattern) > 500 or (max_count is not None and max_count <= 0):
                return GrepResult(error="Use a nonempty search string of up to 500 characters and a positive match limit.")
            limit = min(max_count or 40, 40)
            result = await self._execute("files.search", {
                "path": relative, "query": pattern, "max_matches": limit,
            })
            matches = []
            truncated = result.get("truncated") is True
            for item in result["matches"]:
                if item["kind"] != "content":
                    continue
                found = _mounted(item["path"])
                if matcher and not matcher(str(PurePosixPath(found).relative_to(root))):
                    continue
                line = item["text"]
                truncated = truncated or len(line) >= 1000
                if ignore_case or pattern in line:
                    matches.append({"path": found, "line": item["line"], "text": line[:500]})
            return GrepResult(matches=matches, truncated=truncated)
        except (KeyError, TypeError, ValueError) as error:
            return GrepResult(error=str(error) if isinstance(error, ValueError) else "Invalid Computer search receipt.")
