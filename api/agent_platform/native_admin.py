"""Verified owner-only native administrator reads; no role assignment.
The current admin allowlist remains authority. Admin data stays in the
isolated admin graph and archive, never ordinary personal checkpoints.
"""
from __future__ import annotations
import hmac
import logging
import os
import re
from hashlib import sha256
from uuid import UUID
import httpx
from fastapi import HTTPException

_ROLE_URL="https://dragonzpyder.xyz/internal/admin/native-authority"
log=logging.getLogger("uvicorn.error")

def admin_intent(message:str)->bool:
    """Conservative foreground routing, no discovery for ordinary chat."""
    text=message[:12000].casefold()
    diagnostics=r"\b(?:telemetry|analytics|requests?|failures?|failed|errors?|retries|costs?|spend|tokens?|users?|accounts?|activity|usage|tool calls?|workflows?|operations?|health|status|metrics|latency|logs?)\b"
    if re.search(r"\b(?:admin(?:istrator)?|platform-wide|all users|global)\b",text) and re.search(diagnostics,text):
        return True
    if re.search(r"\b(?:my|our personal)\s+(?:failed\s+)?(?:requests?|usage|costs?|workflows?|tool calls?|tokens?)\b",text):
        return False
    if re.search(r"\b(?:dragonzpyder|platform)\b",text) and re.search(r"\b(?:telemetry|analytics|failures?|failed|errors?|retries|costs?|spend|users?|accounts?|activity|usage|health|metrics|latency|logs?)\b",text):
        return True
    return bool(re.search(r"\b(?:registered|active|total|distinct|new) users?\b|\bhow many users\b|\b(?:inspect|debug|trace|investigate|diagnose)\b.{0,70}\b(?:request|conversation)\s+[0-9a-f-]{36}\b|\b(?:failed requests?|request failures?|tool failures?|model failures?|platform telemetry|global telemetry|registered accounts?)\b",text))

def owner_opted_in(owner):
    selected=os.getenv("DRAGONZPYDER_NATIVE_ADMIN_OWNER_ID","").strip()
    return bool(isinstance(owner,str) and 1<=len(selected)<=160 and hmac.compare_digest(owner.encode(),selected.encode()))

def _actor(owner):
    return sha256(owner.encode()).hexdigest()[:24]

async def authorize(request,owner,live_authority):
    """Same existing live admin role plus one explicitly opted-in subject.
    Fixed first-party service, no model-supplied URL, credentials or actor.
    A bridge/service bearer or mere native presentation never grants access.
    """
    if not owner_opted_in(owner) or request.headers.get("authorization",""):
        raise PermissionError("Native administrator access denied")
    token=os.getenv("DRAGONZPYDER_ADMIN_TOKEN","")
    cookie=request.cookies.get("__Host-dz_identity","")
    if len(token)<40 or not isinstance(cookie,str) or not re.fullmatch(r"[A-Za-z0-9_-]{40,256}",cookie):
        raise PermissionError("Native administrator access denied")
    await live_authority()
    try:
        response=await request.app.state.http.get(_ROLE_URL,headers={"authorization":"Bearer "+token,"cookie":"__Host-dz_identity="+cookie},timeout=5,follow_redirects=False)
        if response.status_code!=200:
            raise PermissionError("Native administrator access denied")
        payload=response.json()
        if not isinstance(payload,dict) or set(payload)!={"actor"} or not isinstance(payload["actor"],str) or not hmac.compare_digest(payload["actor"],_actor(owner)):
            raise PermissionError("Native administrator access denied")
    except (httpx.HTTPError,ValueError,TypeError):
        raise PermissionError("Native administrator access denied") from None
    if not owner_opted_in(owner):
        raise PermissionError("Native administrator access denied")
    return _actor(owner)

def receipt(conversation_id,*,report=None,denied=False):
    report=report or {};archived=report.get("archived") is True;ident=None
    if archived:
        try: ident=str(UUID(report["request_id"]))
        except (ValueError,KeyError,TypeError): archived=False
    status="completed" if report.get("status")=="completed" and not denied else "incomplete"
    if denied: message="Platform administrator access is not available in this session."
    elif archived: message="Read-only administrator investigation recorded. Open Admin → Investigations to revisit the result."
    else: message="Administrator telemetry is unavailable or a saved report was not confirmed; no privileged result was retained in chat."
    return {"conversation_id":str(conversation_id),"dispatch":"dragonzpyder_first_party","status":status,
        "message":message,"admin_read_only":True,"admin_investigation_id":ident if archived else None,
        "admin_report_archived":archived,"continuation_available":False,"objective_verified":False,
        "thread_checkpointed":False,"termination_reason":"admin_access_denied" if denied else None}

async def run(request,*,owner,request_id,conversation_id,question,modality,live_authority):
    async def verify(): return await authorize(request,owner,live_authority)
    try: actor=await verify()
    except (PermissionError,HTTPException):
        log.info("DZ_NATIVE_ADMIN_ACCESS request_id=%s outcome=denied",request_id)
        return receipt(conversation_id,denied=True),None
    log.info("DZ_NATIVE_ADMIN_ACCESS request_id=%s outcome=admitted",request_id)
    from .admin_assistant import investigate
    from usage_ledger import ledger
    # Do not copy supplied credentials or customer contact addresses into an
    # administrator archive/inference. Preserve exact request UUIDs.
    question=re.sub(r"(?i)\b(?:password|passcode|api[ _-]?key|access[ _-]?token|secret)\s*[:=]\s*[^\s,;]+","[redacted credential]",question[:4000])
    question=re.sub(r"(?i)\bbearer\s+[A-Za-z0-9_.-]{16,}","[redacted credential]",question)
    question=re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}","[redacted contact]",question)
    if modality=="voice":
        question=question[:3750]+"\nReply in a concise spoken summary with numbers and material limitations. Do not read internal identifiers aloud."
    try:
        report=await investigate(request,ledger,actor,question,[],native_authorize=verify,native_origin=(owner,request_id))
        await verify()
    except (PermissionError,HTTPException):return receipt(conversation_id,denied=True),None
    except (ValueError,RuntimeError,TimeoutError):return receipt(conversation_id),None
    result=receipt(conversation_id,report=report)
    if not report.get("admin_reads") or not report.get("sources"):
        return {**result,"status":"incomplete","message":"No administrator telemetry read was confirmed.",
                "admin_report_archived":False,"admin_investigation_id":None},None
    if not result["admin_report_archived"]:
        # No privileged payload may be replayed from ordinary chat or voice
        # if the role-scoped archive could not retain it.
        return result,None
    answer=report.get("answer")
    return result,answer[:32000] if isinstance(answer,str) and answer.strip() else None

async def archived_answer(request,*,owner,saved,live_authority):
    """Rehydrate role-scoped archive only on explicit currently authorized read."""
    if saved.get("admin_read_only") is not True or not saved.get("admin_report_archived"):
        return None
    actor=await authorize(request,owner,live_authority)
    from admin_records import investigations
    try: item=await investigations(actor,UUID(saved["admin_investigation_id"]))
    except (KeyError,ValueError,TypeError):return None
    await authorize(request,owner,live_authority)
    report=item.get("report") if isinstance(item,dict) else None
    if not isinstance(report,dict) or not report.get("admin_reads") or not report.get("sources"):
        return None
    answer=report.get("answer")
    return answer[:32000] if isinstance(answer,str) and answer.strip() else None
