"""Trusted bounded native Workspace PDF export projection.

Only the exact selected Drive read can supply bytes. Never send binary content,
provider URLs or credentials to inference. No arbitrary remote fetch.
"""
import base64
import hashlib
import re
from uuid import UUID,uuid5

MAX_PREVIEW_BYTES=170000
PDF="application/pdf"

def request(file_id):
    if not isinstance(file_id,str) or not re.fullmatch(r"[A-Za-z0-9_-]{5,200}",file_id):
        raise ValueError("Invalid Drive resource identity")
    return {"fileId":file_id,"exportMimeType":PDF}

def decode(raw,file_id):
    from .workspace_results import result_object
    request(file_id)
    if not isinstance(raw,dict) or raw.get("isError") is True or raw.get("is_error") is True:
        raise ValueError("Provider export unavailable")
    data=result_object(raw)
    if not isinstance(data,dict) or "error" in data:
        raise ValueError("Invalid provider export")
    if "id" not in data and isinstance(data.get("content"),dict):
        data=data["content"]
    encoded=data.get("content")
    if data.get("id")!=file_id or data.get("mimeType")!=PDF or not isinstance(encoded,str):
        raise ValueError("Provider export identity or MIME mismatch")
    if not 1<=len(encoded)<=4*((MAX_PREVIEW_BYTES+2)//3):
        raise ValueError("Provider export exceeds bounded preview transport")
    blob=base64.b64decode(encoded,validate=True)
    if not 1<=len(blob)<=MAX_PREVIEW_BYTES or not blob.startswith(b"%PDF-") or b"%%EOF" not in blob[-2048:]:
        raise ValueError("Invalid PDF preview")
    return blob

async def store(raw,*,owner,run_id,file_id,authorize,db_factory):
    from . import artifacts
    run_id=UUID(str(run_id))
    data=decode(raw,file_id)
    digest=hashlib.sha256(data).hexdigest()
    ident=uuid5(run_id,"workspace-preview-v1:"+file_id+":"+digest)
    name="Workspace-preview-"+hashlib.sha256(file_id.encode()).hexdigest()[:12]+".pdf"
    await authorize()
    async with db_factory() as db:
        info=await artifacts.put(db,owner=owner,name=name,mime=PDF,data=data,direction="generated",
                                 run_id=run_id,artifact_id=ident,internal_preview=True)
        stored,readback=await artifacts.get(db,owner=owner,file_id=ident)
    if info["id"]!=str(ident) or stored["sha256"]!=digest or readback!=data:
        raise ValueError("Preview storage readback mismatch")
    await authorize()
    return {"preview_status":"ready","file_id":file_id,"artifact_id":str(ident),"sha256":digest,
            "size":len(data),"source":"google_drive_pdf_export","visual_verified":False}
