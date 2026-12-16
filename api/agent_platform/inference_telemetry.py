"""Privacy-minimal, server-derived origin correlation for gateway receipts."""
from contextvars import ContextVar
from hashlib import sha256
import re
from uuid import UUID

origin_context = ContextVar("dz_origin_context", default=None)
operation_context = ContextVar("dz_operation_context", default=None)

def current_operation_id():
    value=operation_context.get()
    return value if isinstance(value,str) and re.fullmatch(r"[0-9a-f]{32}",value) else None

def tool_operation_id(call_id):
    origin=origin_context.get()
    if not origin or not isinstance(call_id,str) or not 1<=len(call_id)<=512:
        return None
    return sha256(("dz-tool-operation-v1\0"+origin_key(origin[0],origin[1])+"\0"+call_id).encode()).hexdigest()[:32]

role_context = ContextVar("dz_agent_role", default="supervisor")
modality_context = ContextVar("dz_interaction_modality", default="text")
ROLES = frozenset({"supervisor","analyst","researcher","builder","verifier","media"})
OPERATIONS = frozenset({"chat","image","speech","transcription","vision","decision"})

def origin_key(owner, request_id):
    return sha256(("dz-usage-origin-v1\0"+owner+"\0"+str(UUID(str(request_id)))).encode()).hexdigest()

def origin_headers(owner, request_id, *, role="supervisor", phase=None):
    if role not in ROLES:
        raise ValueError("Invalid telemetry role")
    headers={"X-DZ-Origin-Key":origin_key(owner,request_id),
             "X-DZ-Origin-Request":str(UUID(str(request_id))),
             "X-DZ-Agent-Role":role}
    if phase is not None:
        headers["X-DZ-Workflow-Phase"]=str(phase)
    return headers

def model_headers():
    context=origin_context.get()
    if context is None:
        return {}
    owner, request_id, phase=context
    headers=origin_headers(owner,request_id,role=role_context.get(),phase=phase)
    from observability import outbound_trace_headers
    headers.update(outbound_trace_headers())
    if modality_context.get()=="voice":
        headers["X-DZ-Interaction-Modality"]="voice"
    return headers

def read_correlation(headers, *, trusted=False, operation="chat"):
    """Only call with trusted=True after private agent gateway authentication."""
    if not trusted:
        return {}
    key=headers.get("x-dz-origin-key","")
    raw=headers.get("x-dz-origin-request","")
    role=headers.get("x-dz-agent-role","")
    phase=headers.get("x-dz-workflow-phase")
    try:
        if str(UUID(raw))!=raw or not re.fullmatch(r"[a-f0-9]{64}",key) or role not in ROLES or operation not in OPERATIONS:
            return {}
        if phase is not None and not re.fullmatch(r"[0-5]",phase):
            return {}
    except (ValueError,TypeError):
        return {}
    return {"origin_key":key,"origin_request_id":raw,"agent_role":role,"workflow_phase":int(phase) if phase is not None else None,"operation":operation}

def span_correlation(span, correlation):
    for field in ("origin_request_id","agent_role","workflow_phase","operation"):
        if correlation.get(field) is not None:
            span.set_attribute("dragonzpyder."+field,correlation[field])
