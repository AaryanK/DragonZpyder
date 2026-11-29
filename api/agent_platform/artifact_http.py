"""First-party HTTP adapter for shared encrypted files."""
from urllib.parse import quote
from uuid import UUID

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
    artifacts.cipher()
    async with _conversation_db() as db:
        rows=await db.fetch("""SELECT id,filename,content_type,byte_count,sha256,direction,created_at
            FROM dz_agent_artifacts WHERE owner_id=$1 AND storage_state='ready' ORDER BY created_at DESC,id DESC LIMIT $2 OFFSET $3""",owner,limit+1,offset)
        usage=await artifacts.storage_usage(db,owner=owner)
    return {"files":[{**artifacts.metadata(row),"created_at":row["created_at"].isoformat()} for row in rows[:limit]],"usage":usage,"next_offset":offset+limit if len(rows)>limit else None}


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
        return await artifacts.put(db,owner=owner,name=name,mime=request.headers.get("content-type",""),data=bytes(content))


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
    async with _conversation_db() as db:
        await artifacts.delete(db,owner=owner,file_id=file_id)
    return {"deleted":str(file_id)}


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
