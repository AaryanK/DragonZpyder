"""Server-owned foreground request identities and checkpoint/ledger projections.

These functions inspect already-admitted request metadata, exact checkpoint
messages and independently verified artifact receipts. They neither perform
storage I/O nor grant authority, dispatch inference, or recover external effects.
The HTTP router and recovery worker remain responsible for owner-scoped input,
authorization, durable claims and execution.
"""
from __future__ import annotations

import json
from uuid import UUID, uuid5

from fastapi import HTTPException


def _ledger_response(row, fingerprint: str | None = None):
    if fingerprint is not None and row["fingerprint"] != fingerprint:
        raise HTTPException(409, "Request ID is already bound to different input")
    result = {"request_id": str(row["request_id"]),
              "conversation_id": str(row["conversation_id"]), "status": row["status"],
              "cancel_requested": bool(row.get("cancel_requested", False))}
    if row["status"] == "completed":
        value = row["response"]
        decoded = json.loads(value) if isinstance(value, str) else value
        result["response"] = {k:v for k,v in decoded.items() if k not in {"connection_resume","incomplete_resume","objective_admission","recovery_source_records"}} if isinstance(decoded,dict) else decoded
    return result


def admitted_objective(request_id, message, *, parent=None, previous=None):
    """Retain the server-owned original objective independently of inference."""
    if parent is None:
        if not isinstance(message,str) or not 1<=len(message.strip())<=12000:
            return None
        return {"root_request_id":str(request_id),"message":message,"parent_request_id":None}
    if not isinstance(previous,dict):
        return None
    source=previous.get("objective_admission") or previous.get("incomplete_resume")
    if not isinstance(source,dict):
        return None
    try:
        root=UUID(source["root_request_id"])
        original=source["message"]
        if root==request_id or parent==request_id or not isinstance(original,str) or not 1<=len(original.strip())<=12000:
            return None
    except (ValueError,TypeError,AttributeError,KeyError):
        return None
    return {"root_request_id":str(root),"message":original,"parent_request_id":str(parent)}


def admission_recovery_fields(snapshot, request_id):
    if not isinstance(snapshot,dict):
        return {}
    try:
        root=UUID(snapshot["root_request_id"])
        parent=UUID(snapshot["parent_request_id"]) if snapshot["parent_request_id"] is not None else None
        message=snapshot["message"]
        if (not isinstance(message,str) or not 1<=len(message.strip())<=12000
                or parent==request_id or (parent is None and root!=request_id)):
            return {}
    except (ValueError,TypeError,AttributeError,KeyError):
        return {}
    return {"incomplete_resume":{"root_request_id":str(root),"message":message},
            **({"resumed_from_request_id":str(parent)} if parent is not None else {})}


def checkpoint_turn_id(request_id):
    """Stable server-derived turn identity; never use a client-supplied turn ID."""
    return str(uuid5(request_id,"dz-first-party-checkpoint-turn-v1"))


def recoverable_checkpoint_turn(values,request_id):
    turn_id=checkpoint_turn_id(request_id)
    messages=values.get("messages") if isinstance(values,dict) else None
    if not isinstance(messages,list):
        return None
    aliases=(turn_id,"connection-resume:"+turn_id)
    matching=[i for i,m in enumerate(messages) if getattr(m,"id",None) in aliases and getattr(m,"type",None)=="human"]
    if len(matching)!=1 or not isinstance(messages[matching[0]].content,str):
        return None
    # Unique server-generated identity must also be the latest human turn.
    if any(getattr(messages[i],"type",None)=="human" for i in range(matching[0]+1,len(messages))):
        return None
    return {**values,"messages":messages[matching[0]:]}


def checkpoint_recovery_objective(current, request_id):
    """Read only the exact server-authored human message's private metadata.

    Never derive authorization or the original objective from generated text,
    an augmented prompt, a provider response, or an older conversation turn.
    """
    messages=current.get("messages",[]) if isinstance(current,dict) else []
    if not messages:
        return {}
    turn=messages[0]
    expected=checkpoint_turn_id(request_id)
    if getattr(turn,"type",None)!="human" or getattr(turn,"id",None) not in (expected,"connection-resume:"+expected):
        return {}
    meta=getattr(turn,"response_metadata",{})
    snapshot=meta.get("dz_recovery_objective") if isinstance(meta,dict) else None
    if not isinstance(snapshot,dict) or set(snapshot)!={"root_request_id","message","parent_request_id"}:
        return {}
    try:
        root=UUID(snapshot["root_request_id"])
        parent=UUID(snapshot["parent_request_id"]) if snapshot["parent_request_id"] is not None else None
        original=snapshot["message"]
        if (not isinstance(original,str) or not 1<=len(original.strip())<=12000
                or parent==request_id or (parent is None and root!=request_id)):
            return {}
    except (ValueError,TypeError,AttributeError):
        return {}
    return {"incomplete_resume":{"root_request_id":str(root),"message":original},
            **({"resumed_from_request_id":str(parent)} if parent is not None else {})}


def checkpoint_video_quality(current, verified):
    """Recover exact native and video structural receipts bound to stored bytes."""
    from .tool_outcomes import tool_outcome
    by_id={f.get("id"):f.get("sha256") for f in verified}
    receipts={}
    for message in current.get("messages",[]):
        name=getattr(message,"name",None)
        if (getattr(message,"type",None)!="tool" or name not in ("computer_publish_file","create_document_artifact","create_document_from_workspace","create_spreadsheet_artifact")
                or tool_outcome(message)!="returned"):
            continue
        try:
            raw=message.content
            value=json.loads(raw) if isinstance(raw,str) and len(raw)<=32000 else raw
            if name!="computer_publish_file" or isinstance(value.get("quality_evidence"),dict):
                q=value.get("quality_evidence"); fid=value.get("id")
                if (fid in by_id and isinstance(q,dict) and q.get("sha256")==by_id[fid]
                        and q.get("structural_readback") is True and q.get("format") in ("pdf","docx","xlsx","pptx")):
                    metrics={k:v for k,v in q.items() if k in ("pages","tables","sections","slides","charts","words","rows","columns","formulas","expected_values_checked","sheets","table_sections_requested","populated_months","monthly_formula_periods","formula_results_calculated","assumptions_tested","assumptions_affecting_formulas","cash_flow_formula_periods")
                        and type(v) is int and 0<=v<=10000000}
                    flags={k:v for k,v in q.items() if k in ("widescreen","all_formula_values_checked","all_formula_results_calculated","assumption_sensitivity_verified","break_even_formula_present") and type(v) is bool}
                    receipts[fid]={"id":fid,"sha256":q["sha256"],"format":q["format"],"structural_readback":True,
                        **metrics,**flags,"semantic_verified":False,"visual_reviewed":False}
                continue
            q=value.get("media_validation")
            fid=value.get("id")
            if (fid not in by_id or not isinstance(q,dict) or q.get("sha256")!=by_id[fid]
                    or q.get("structural_readback") is not True or q.get("decode_checked") is not True
                    or type(q.get("duration_ms")) is not int or not 0<q["duration_ms"]<=600000
                    or type(q.get("video_frames")) is not int or q["video_frames"]<1
                    or type(q.get("audio_stream")) is not bool or type(q.get("audio_signal")) is not bool):
                continue
            receipts[fid]={"id":fid,"sha256":q["sha256"],"structural_readback":True,"decode_checked":True,
                **{k:q[k] for k in ("duration_ms","video_frames","audio_stream","audio_signal")},
                "semantic_verified":False,"visual_reviewed":False}
        except (ValueError,TypeError,AttributeError,KeyError):
            continue
    # Recover full-page and numeric checks only from exact trusted tool returns.
    for message in current.get("messages",[]):
        name=getattr(message,"name",None)
        if name not in ("computer_review_render","verify_artifact_consistency") or tool_outcome(message)!="returned":
            continue
        try:
            value=json.loads(message.content)
            if not isinstance(value,dict):continue
            if name=="computer_review_render":
                q=value.get("verified_quality_receipt") or {}
                fid=q.get("id")
                if fid in by_id and q.get("sha256")==by_id[fid] and q.get("visual_coverage_complete") is True and q.get("visual_reviewed") is True:
                    if q.get("visual_reviewed_pages")==q.get("visual_total_pages") and type(q.get("visual_total_pages")) is int and 1<=q["visual_total_pages"]<=100:
                        prior=receipts.get(fid,{})
                        receipts[fid]={**prior,**q,"semantic_verified":False}
            else:
                for q in value.get("consistency_receipts",[])[:4]:
                    fid=q.get("target_id")
                    if fid not in receipts or q.get("target_sha256")!=by_id.get(fid) or q.get("workbook_sha256")!=by_id.get(q.get("workbook_id")):continue
                    old=receipts[fid].get("numeric_consistency",{})
                    rows={x["claim_id"]:x for x in old.get("checks",[]) if old.get("workbook_sha256")==q["workbook_sha256"]}
                    for x in q.get("checks",[])[:24]:
                        if isinstance(x,dict) and isinstance(x.get("claim_id"),str) and x.get("status") in ("matched","mismatch","missing","source_not_numeric") and type(x.get("formula_backed")) is bool:
                            rows[x["claim_id"]]={k:x[k] for k in ("claim_id","status","formula_backed")}
                    if len(rows)<=24:receipts[fid]["numeric_consistency"]={**q,"checks":list(rows.values())}
        except (ValueError,TypeError,AttributeError,KeyError,RecursionError):
            continue
    return list(receipts.values())
