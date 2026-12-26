"""First-party HTTP adapter for shared encrypted files."""
from urllib.parse import quote
from uuid import UUID, uuid4
import asyncio
import asyncpg
from pydantic import BaseModel, ConfigDict, Field

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from . import artifacts
from .first_party_chat import _owner, _conversation_db

router=APIRouter(prefix="/v2/personal/files",tags=["agent-artifacts"])


@router.get("")
async def list_files(request: Request, offset: int=0, limit: int=100):
    if not 0<=offset<=10000 or not 1<=limit<=100:
        raise HTTPException(422,"Invalid pagination")
    owner=await _owner(request,changing=False)
    async with _conversation_db() as db:
        inventory=await artifacts.list_owned_file_metadata(db,owner=owner,offset=offset,limit=limit)
        usage=await artifacts.storage_usage(db,owner=owner)
    return {**inventory,"usage":usage}


@router.post("")
async def upload(request: Request, filename: str):
    owner=await _owner(request,changing=True)
    artifacts.cipher()
    name=artifacts.filename(filename)
    content=bytearray()
    async for chunk in request.stream():
        if len(content)+len(chunk)>artifacts.MAX_BYTES:
            raise HTTPException(413,"Attachment exceeds 10 MiB")
        content.extend(chunk)
    async with _conversation_db() as db:
        info=await artifacts.put(db,owner=owner,name=name,mime=request.headers.get("content-type",""),data=bytes(content),publish_library_event=True)
    from .hatchet_library_events import ready,flush_outbox,event_identity
    if ready():
        try:
            await asyncio.wait_for(flush_outbox(event_identity(owner,"library.file.uploaded",UUID(info["id"]))),timeout=6)
        except Exception:
            # The committed outbox is retried by existing Hatchet maintenance.
            pass
    return info


@router.get("/{file_id}")
async def download(file_id: UUID,request: Request):
    owner=await _owner(request,changing=False)
    async with _conversation_db() as db:
        info,data=await artifacts.get(db,owner=owner,file_id=file_id)
    # Never render uploaded HTML, SVG, or arbitrary active content inline.
    return Response(data,media_type="application/octet-stream",headers={
        "Content-Disposition":"attachment; filename*=UTF-8''"+quote(info["filename"],safe=""),
        "Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff",
        "Content-Security-Policy":"default-src 'none'; sandbox"})


@router.delete("/{file_id}")
async def delete(file_id: UUID,request: Request):
    owner=await _owner(request,changing=True)
    artifacts.cipher()
    expected=getattr(request,"query_params",{}).get("expected_sha256")
    if expected is not None:
        import re
        if request.query_params.get("confirm")!="true" or not re.fullmatch(r"[a-f0-9]{64}",expected):
            raise HTTPException(422,"Confirm exact file revision after review")
    async with _conversation_db() as db:
        if expected is None:
            await artifacts.delete(db,owner=owner,file_id=file_id)
            return {"deleted":str(file_id)}
        if await _owner(request,changing=True)!=owner:raise HTTPException(403,"File authority revoked")
        await artifacts.delete(db,owner=owner,file_id=file_id,expected_sha256=expected)
        state=await db.fetchval("SELECT storage_state FROM dz_agent_artifacts WHERE owner_id=$1 AND id=$2",owner,file_id)
        if state not in (None,"deleted"):raise HTTPException(503,"File deletion unconfirmed")
        usage=await artifacts.storage_usage(db,owner=owner)
        return {"deleted":str(file_id),"integrity_verified":True,"usage":usage}


class ArtifactRevision(BaseModel):
    model_config=ConfigDict(extra="forbid")
    filename:str=Field(min_length=1,max_length=180)
    expected_parent_sha256:str|None=Field(default=None,pattern=r"^[a-f0-9]{64}$")
    text:str|None=Field(default=None,max_length=65536)
    specification:dict|None=None
    package_edits:dict[str,str]|None=None

@router.get("/{file_id}/editor")
async def editor_source(file_id:UUID,request:Request):
    owner=await _owner(request,changing=False)
    async with _conversation_db() as db:
        info,original=await artifacts.get(db,owner=owner,file_id=file_id)
        try:
            sealed=await db.fetchval("SELECT editor_source FROM dz_agent_artifacts WHERE owner_id=$1 AND id=$2 AND storage_state='ready'",owner,file_id)
        except Exception:
            raise HTTPException(503,"Document editor storage unavailable") from None
    if not sealed:
        if info["filename"].rsplit(".",1)[-1].lower() not in ("docx","xlsx","pptx"):
            raise HTTPException(404,"No structured source retained for this file")
        from .office_package_editor import inspect_office
        try:
            return await asyncio.to_thread(inspect_office,original,info["filename"].rsplit(".",1)[-1].lower())
        except Exception:
            raise HTTPException(422,"Office package cannot be edited safely; original remains available") from None
    try:
        return artifacts.open_editor_source(owner,file_id,info["sha256"],sealed)
    except Exception:
        raise HTTPException(503,"Editor source integrity check failed") from None

@router.post("/{file_id}/revisions")
async def create_revision(file_id:UUID,request:Request):
    owner=await _owner(request,changing=True)
    content=bytearray()
    async for chunk in request.stream():
        if len(content)+len(chunk)>700000:
            raise HTTPException(413,"Revision request exceeds bounds")
        content.extend(chunk)
    try:
        payload=ArtifactRevision.model_validate_json(content)
    except (ValueError,TypeError):
        raise HTTPException(422,"Invalid revision request") from None
    name=artifacts.filename(payload.filename)
    async with _conversation_db() as db:
        parent,original=await artifacts.get(db,owner=owner,file_id=file_id)
        if payload.expected_parent_sha256 is not None and payload.expected_parent_sha256!=parent["sha256"]:
            raise HTTPException(409,"Source revision changed. Reopen the original before editing.")
        try:
            sealed=await db.fetchval("SELECT editor_source FROM dz_agent_artifacts WHERE owner_id=$1 AND id=$2 AND storage_state='ready'",owner,file_id)
            await db.execute("SELECT parent_artifact_id FROM dz_agent_artifacts LIMIT 0")
        except Exception:
            raise HTTPException(503,"Version storage unavailable") from None
        if sum(v is not None for v in (payload.text,payload.specification,payload.package_edits))!=1:
            raise HTTPException(422,"Exactly one edit representation is required")
        kind=None
        if payload.package_edits is not None:
            from .office_package_editor import edit_office
            from .artifact_formats import MIME
            suffix=parent["filename"].rsplit(".",1)[-1].lower()
            if suffix not in ("docx","xlsx","pptx") or not name.lower().endswith("."+suffix):
                raise HTTPException(422,"Unsupported Office revision")
            try:
                data=await asyncio.to_thread(edit_office,original,suffix,payload.package_edits)
                mime=MIME[suffix]
            except Exception:
                raise HTTPException(422,"Office edit rejected or readback failed") from None
        elif payload.specification is not None:
            if not sealed:
                raise HTTPException(422,"Structured editor source unavailable")
            from .artifact_formats import MIME,render_document
            try:
                source=artifacts.open_editor_source(owner,file_id,parent["sha256"],sealed)
                kind=source["kind"]
                if not name.lower().endswith("."+kind):
                    raise ValueError("Filename format mismatch")
                data=await asyncio.to_thread(render_document,kind,payload.specification)
                mime=MIME[kind]
            except (ValueError,TypeError,KeyError,UnicodeError,OverflowError):
                raise HTTPException(422,"Unsupported document specification") from None
        else:
            suffix=parent["filename"].rsplit(".",1)[-1].lower()
            if suffix not in {"txt","md","csv","json","py","js","ts","log","yaml","yml","xml","html","css"} or not name.lower().endswith("."+suffix):
                raise HTTPException(422,"Unsupported text revision")
            try:
                original.decode("utf-8")
            except UnicodeError:
                raise HTTPException(422,"Original is not UTF-8 text") from None
            data=payload.text.encode()
            if not 0<len(data)<=65536:
                raise HTTPException(422,"Text revision exceeds bounds")
            mime="text/plain"
        info=await artifacts.put(db,owner=owner,name=name,mime=mime,data=data,library_revision_parent=file_id)
        _,readback=await artifacts.get(db,owner=owner,file_id=UUID(info["id"]))
        if readback!=data:
            raise HTTPException(503,"Revision integrity not confirmed")
        try:
            await artifacts.save_editor_metadata(db,owner=owner,info=info,kind=kind,spec=payload.specification,parent=file_id)
        except Exception:
            raise HTTPException(503,"Copy may exist; revision linkage not confirmed. Refresh Library before retrying.") from None
        return {**info,"parent_artifact_id":str(file_id),"editable_source":kind is not None,"integrity_verified":True}

@router.get("/{file_id}/xlsx-fixture")
async def verify_xlsx_fixture(file_id: UUID, request: Request, first_value: int):
    """Owner-scoped readback of the acceptance lab's three-cell workbook."""
    import asyncio
    from .artifact_formats import MIME, verify_workbook_fixture
    owner=await _owner(request,changing=False)
    if not 1<=first_value<=200:
        raise HTTPException(422,"Invalid fixture")
    async with _conversation_db() as db:
        info,data=await artifacts.get(db,owner=owner,file_id=file_id)
    if info["direction"]!="generated" or info["content_type"]!=MIME["xlsx"]:
        return {"verified":False}
    try:
        return {"verified":await asyncio.to_thread(verify_workbook_fixture,data,first_value)}
    except Exception:
        return {"verified":False}
