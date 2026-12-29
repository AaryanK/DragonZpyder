"""Disjoint, authenticated Personal storage routes; no local host filesystem.

State is conversation/checkpoint-local; notes are a separate durable owner
namespace; Computer files are only in the admitted Computer's actual disk.
"""
from hashlib import sha256
import asyncio
from pathlib import PurePosixPath

from deepagents.backends import CompositeBackend, StateBackend, StoreBackend
from deepagents.backends.protocol import LsResult, ReadResult, WriteResult, EditResult, GlobResult, GrepResult

from .computer_filesystem import ComputerFilesystem

MAX_TEXT = 200_000


class PersonalFilesystem(CompositeBackend):
    def __init__(self, run, *, state=None, store=None, authorize=None):
        self.state = state if state is not None else StateBackend()
        # Composite recognition ensures Deep Agents installs the StateBackend
        # checkpoint files channel. All tool routing is overridden below.
        super().__init__(default=self.state,routes={},artifacts_root="/scratch")
        self.computer = ComputerFilesystem(run) if run is not None else None
        self.notes = None
        self.authorize = authorize
        self._notes_write_lock=asyncio.Lock()
        if store is not None:
            if run is None or run.scope.kind != "personal" or not run.persistent_files_enabled or not callable(authorize):
                raise ValueError("Trusted persistent Personal scope required")
            namespace = ("dragonzpyder", "personal-harness-notes-v1", sha256(run.scope.principal_id.encode()).hexdigest())
            self.notes = StoreBackend(store=store, namespace=lambda _runtime: namespace)

    def _sync_denied(self,*args,**kwargs):
        raise RuntimeError("Personal storage requires the authenticated async tool entry point.")

    ls=read=write=edit=grep=glob=upload_files=download_files=_sync_denied
    async def aupload_files(self,*args,**kwargs):
        raise ValueError("Use the authorized Computer artifact import.")
    async def adownload_files(self,*args,**kwargs):
        raise ValueError("Use the authorized Computer artifact publication.")

    @property
    def roots(self):
        return ["/scratch", *(["/notes"] if self.notes else []), *(["/workspace"] if self.computer else [])]

    async def _route(self, path):
        if (not isinstance(path,str) or not path.startswith("/") or len(path)>1024 or
                "\x00" in path or "\\" in path or path!=path.strip()):
            raise ValueError("Use an absolute path under an available storage root.")
        if ".." in path.split("/") or path.startswith("//"):
            raise ValueError("Parent traversal is forbidden.")
        path = str(PurePosixPath(path))
        for root, backend in (("/scratch",self.state),("/notes",self.notes),("/workspace",self.computer)):
            if path == root or path.startswith(root+"/"):
                if backend is None:
                    raise ValueError("Storage root unavailable.")
                if root == "/notes":
                    try:
                        await self.authorize()
                    except Exception:
                        raise ValueError("Personal notes authority revoked.") from None
                return backend,path
        raise ValueError("Use an explicit available storage root.")

    async def als(self, path):
        if path == "/":
            return LsResult(entries=[{"path":p,"is_dir":True,"size":0} for p in self.roots])
        try:
            b,p=await self._route(path)
            return await b.als(p)
        except ValueError as e:
            return LsResult(error=str(e))

    async def aread(self,file_path,offset=0,limit=2000):
        try:
            b,p=await self._route(file_path)
            return await b.aread(p,offset=offset,limit=min(limit,2000))
        except ValueError as e:
            return ReadResult(error=str(e))

    async def awrite(self,file_path,content):
        try:
            b,p=await self._route(file_path)
            if p in self.roots or len(content.encode("utf-8"))>MAX_TEXT:
                raise ValueError("Write a bounded text file below a storage root.")
            if b is self.notes:
                if len(content.encode("utf-8"))>16384 or "/" in p.removeprefix("/notes/"):
                    raise ValueError("Durable notes are flat text files of at most 16 KiB.")
                async with self._notes_write_lock:
                    listed=await b.als("/notes")
                    if listed.error or len(listed.entries or [])>=32:
                        raise ValueError("Durable notes capacity reached or unavailable.")
                    try:
                        await self.authorize()
                    except Exception:
                        raise ValueError("Personal notes authority revoked.") from None
                    return await b.awrite(p,content)
            return await b.awrite(p,content)
        except ValueError as e:
            return WriteResult(error=str(e))

    async def aedit(self,file_path,old_string,new_string,replace_all=False):
        try:
            b,p=await self._route(file_path)
            if p in self.roots or not old_string or len(new_string.encode("utf-8"))>MAX_TEXT:
                raise ValueError("Edit requires an existing bounded text file.")
            # Do not permit store/state edits to amplify a tiny replacement
            # into an unbounded persisted document.
            if b is not self.computer:
                raise ValueError("Use bounded write_file on a new scratch or notes file; edits require Computer.")
            return await b.aedit(p,old_string,new_string,replace_all)
        except ValueError as e:
            return EditResult(error=str(e))

    async def aglob(self,pattern,path=None):
        try:
            b,p=await self._route(path)
            return await b.aglob(pattern,p)
        except ValueError as e:
            return GlobResult(error=str(e))

    async def agrep(self,pattern,path=None,glob=None,*,max_count=None,ignore_case=False):
        try:
            b,p=await self._route(path)
            return await b.agrep(pattern,p,glob,max_count=min(max_count or 40,40),ignore_case=ignore_case)
        except ValueError as e:
            return GrepResult(error=str(e))
