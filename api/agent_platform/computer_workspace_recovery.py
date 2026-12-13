"""Private, bounded snapshots of a workflow-owned isolated computer.

This is not an owner disk backup, a process-memory image or a model tool.
Archives are checked before storage and again before restoration. All actual
filesystem traversal and extraction execute inside the authorized sandbox.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import stat
from pathlib import PurePosixPath
from uuid import uuid4
import zipfile

from .computer_artifacts import verify_bytes

MAX_WORKSPACE_BYTES=8*1024*1024
MAX_WORKSPACE_ENTRIES=128
PREFIX=".dz-recovery-"


def validate_archive(raw):
    if type(raw) is not bytes or not 0<len(raw)<=MAX_WORKSPACE_BYTES:
        raise ValueError("Workspace snapshot byte bound")
    seen=set()
    kinds={}
    total=0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries=archive.infolist()
        if len(entries)>MAX_WORKSPACE_ENTRIES:
            raise ValueError("Workspace snapshot entry bound")
        for entry in entries:
            name=entry.filename.rstrip("/")
            path=PurePosixPath(name)
            if (not name or len(name)>1024 or path.is_absolute() or str(path)!=name
                    or any(part in (".","..") or part.startswith(PREFIX) for part in path.parts)
                    or "\\" in name or any(ord(c)<32 or ord(c)==127 for c in name)
                    or name in seen or entry.compress_type!=zipfile.ZIP_STORED
                    or entry.flag_bits&1):
                raise ValueError("Unsafe workspace entry")
            mode=entry.external_attr>>16
            if stat.S_IFMT(mode) not in (stat.S_IFDIR if entry.is_dir() else stat.S_IFREG,):
                raise ValueError("Nonregular workspace entry")
            if entry.is_dir() and entry.file_size:
                raise ValueError("Invalid directory entry")
            total+=entry.file_size
            if total>MAX_WORKSPACE_BYTES or entry.compress_size!=entry.file_size:
                raise ValueError("Workspace expansion bound")
            seen.add(name)
            kinds[name]=entry.is_dir()
        for name in seen:
            if any(str(parent) in kinds and not kinds[str(parent)]
                   for parent in PurePosixPath(name).parents):
                raise ValueError("Workspace path collision")
        if archive.testzip() is not None:
            raise ValueError("Workspace archive CRC mismatch")
    return {"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),"entries":len(seen)}


# Fixed, trusted code; never interpolate model-supplied paths or commands.
_CAPTURE=r'''
import json, os, stat, zipfile
from pathlib import Path
root=Path.cwd().resolve()
target=root/ARCHIVE
total=0
count=0
with zipfile.ZipFile(target,"x",compression=zipfile.ZIP_STORED) as archive:
    for current,dirs,files in os.walk(root,followlinks=False):
        for name in sorted(dirs+files):
            p=Path(current)/name
            rel=p.relative_to(root).as_posix()
            if any(part.startswith(".dz-recovery-") for part in Path(rel).parts):
                if p==target:
                    continue
                raise ValueError("Unexpected recovery-reserved path")
            st=p.lstat()
            if not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
                raise ValueError("Unsupported workspace link or special file")
            count+=1
            if count>128:
                raise ValueError("Workspace entry limit")
            zi=zipfile.ZipInfo(rel+("/" if stat.S_ISDIR(st.st_mode) else ""))
            zi.create_system=3
            zi.external_attr=(stat.S_IFDIR|0o700 if stat.S_ISDIR(st.st_mode)
                              else stat.S_IFREG|(0o700 if st.st_mode&0o100 else 0o600))<<16
            if stat.S_ISDIR(st.st_mode):
                archive.writestr(zi,b"")
            else:
                if total+st.st_size>8*1024*1024:
                    raise ValueError("Workspace byte limit")
                fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
                with os.fdopen(fd,"rb") as stream:
                    actual=os.fstat(stream.fileno())
                    if not stat.S_ISREG(actual.st_mode) or actual.st_size!=st.st_size or actual.st_ino!=st.st_ino or actual.st_dev!=st.st_dev:
                        raise ValueError("Workspace changed during snapshot")
                    data=stream.read(st.st_size+1)
                if len(data)!=st.st_size:
                    raise ValueError("Workspace changed during snapshot")
                total+=len(data)
                archive.writestr(zi,data)
print(json.dumps({"captured":True}))
'''

_RESTORE=r'''
import hashlib,json,os,stat,zipfile
from pathlib import Path
root=Path.cwd().resolve()
target=root/ARCHIVE
if any(p!=target for p in root.iterdir()):
    raise ValueError("Restore requires fresh isolated workspace")
if target.is_symlink() or hashlib.sha256(target.read_bytes()).hexdigest()!=DIGEST:
    raise ValueError("Snapshot identity mismatch")
with zipfile.ZipFile(target) as archive:
    for entry in archive.infolist():
        p=root/entry.filename.rstrip("/")
        if root not in p.resolve().parents or p.is_symlink():
            raise ValueError("Unsafe restore path")
        if entry.is_dir():
            p.mkdir(parents=True,exist_ok=True)
        else:
            p.parent.mkdir(parents=True,exist_ok=True)
            with p.open("xb") as stream:
                stream.write(archive.read(entry))
            p.chmod(0o700 if (entry.external_attr>>16)&0o100 else 0o600)
target.unlink()
print(json.dumps({"restored":True,"sha256":DIGEST}))
'''


def capture_program(name):
    return "ARCHIVE="+repr(name)+"\n"+_CAPTURE


def restore_program(name,digest):
    return "ARCHIVE="+repr(name)+"\nDIGEST="+repr(digest)+"\n"+_RESTORE


def _checked(receipt,field):
    if (not isinstance(receipt,dict) or receipt.get("ok") is not True
            or receipt.get("exit_code")!=0 or receipt.get("timed_out")
            or receipt.get("stdout_truncated")):
        raise ValueError("Workspace snapshot operation unconfirmed")
    value=json.loads(receipt["stdout"])
    if value.get(field) is not True:
        raise ValueError("Workspace snapshot receipt missing")
    return value


async def capture_workspace(run):
    if run.persistent_files_enabled:
        raise PermissionError("Never snapshot a shared personal disk")
    name=PREFIX+uuid4().hex+".zip"
    _checked(await run.execute("python.exec",{"code":capture_program(name),"cwd":".","timeout_seconds":30}),"captured")
    packet=await run.execute("artifact.export",{"path":name,"max_bytes":MAX_WORKSPACE_BYTES})
    raw=verify_bytes(packet,path=name,maximum=MAX_WORKSPACE_BYTES)
    validate_archive(raw)
    cleanup="from pathlib import Path\nimport json\nPath("+repr(name)+").unlink()\nprint(json.dumps({'removed':True}))"
    _checked(await run.execute("python.exec",{"code":cleanup,"cwd":".","timeout_seconds":10}),"removed")
    return raw


async def restore_workspace(run,raw):
    if run.persistent_files_enabled:
        raise PermissionError("Never restore over a shared personal disk")
    info=validate_archive(raw)
    name=PREFIX+uuid4().hex+".zip"
    packet=await run.execute("artifact.import",{"path":name,"content_base64":base64.b64encode(raw).decode("ascii"),
                                               "content_type":"application/zip"})
    if (packet.get("ok") is not True or packet.get("path")!=name
            or packet.get("sha256")!=info["sha256"] or packet.get("size_bytes")!=len(raw)):
        raise ValueError("Workspace snapshot import mismatch")
    receipt=_checked(await run.execute("python.exec",{"code":restore_program(name,info["sha256"]),
                                                       "cwd":".","timeout_seconds":30}),"restored")
    if receipt.get("sha256")!=info["sha256"]:
        raise ValueError("Workspace restoration digest mismatch")
    return info
