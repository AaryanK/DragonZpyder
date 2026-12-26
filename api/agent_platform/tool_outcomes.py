"""Conservative classification of observed tool responses.

A successful protocol return is not objective verification. Only trusted
tool-message status and structured top-level envelopes affect this policy;
business records nested in result/data are not interpreted as control signals.
No model prose, provider error strings or credentials are logged.
"""
from __future__ import annotations

import json
from typing import Any
from .mcp_primitive import mcp_operation

APPROVAL = frozenset({"approval_required", "waiting_for_approval", "pending_approval"})
FAILURE = frozenset({"error", "failed", "denied", "blocked", "cancelled", "timeout"})
UNKNOWN = frozenset({"unknown", "uncertain", "outcome_unknown", "outcome_unconfirmed"})
NATIVE_CONTROL = frozenset({"platform","workflow","schedule_workflow", "inspect_workflow", "stop_workflow",
                            "schedule_cron_workflow", "inspect_cron_workflow", "confirm_workflow",
                            "prepare_event_workflow", "confirm_event_workflow",
                            "inspect_image", "transcribe_audio", "generate_image", "generate_speech",
                            "select_capabilities", "discover_workflow_tools", "describe_workflow_engine",
                            "appearance_get", "appearance_update",
                            "prepare_mcp_action", "create_workspace_document", "request_app_connection", "inspect_app_access",
                            "inspect_attachment", "create_text_artifact", "create_document_artifact",
                            "create_spreadsheet_artifact","create_document_from_workspace","inspect_workspace_document","verify_source_excerpt","observe_source_claim","inspect_research_claims_for_review","record_research_claim_review","inspect_generated_artifact_for_review","record_generated_artifact_review","record_artifact_research_review","record_research_answer_review","reconcile_generated_revision","record_artifact_correction_plan","apply_reviewed_artifact_correction","inspect_artifact_correction_plans","verify_artifact_consistency"})


def _structured_outcome(value: Any, depth: int = 0) -> str:
    if depth > 6:
        return "unknown"
    if isinstance(value, str):
        # Parse only structured JSON, never natural-language instructions.
        if len(value) > 100_000 or value.lstrip()[:1] not in ("{", "["):
            return "returned"
        try:
            return _structured_outcome(json.loads(value), depth + 1)
        except (ValueError, RecursionError):
            return "returned"
    if isinstance(value, list):
        # MCP text-block envelopes, not arbitrary arrays of business records.
        states = [_structured_outcome(item.get("text"), depth + 1)
                  for item in value[:100] if isinstance(item, dict)
                  and item.get("type") == "text"]
        return _combine(states)
    if not isinstance(value, dict):
        return "returned"
    status = value.get("status")
    code = value.get("error_code", value.get("code"))
    tokens = {x for x in (status, code) if isinstance(x, str)}
    if (tokens & APPROVAL or value.get("approval_required") is True
            or value.get("waiting_for_approval") is True):
        return "approval_required"
    if tokens & UNKNOWN:
        return "unknown"
    if (tokens & FAILURE or value.get("isError") is True
            or value.get("ok") is False):
        return "failed"
    states = []
    for key in ("structured_content", "structuredContent"):
        if key in value:
            states.append(_structured_outcome(value[key], depth + 1))
    if isinstance(value.get("content"), list):
        states.append(_structured_outcome(value["content"], depth + 1))
    return _combine(states)


def _combine(states) -> str:
    for state in ("approval_required", "unknown", "failed"):
        if state in states:
            return state
    return "returned"


def tool_outcome(message: Any) -> str:
    """Classify actual tool messages; no arbitrary model-created text accepted."""
    if getattr(message, "type", None) != "tool":
        return "unknown"
    name = mcp_operation(message)
    status = getattr(message, "status", None)
    if not isinstance(name, str) or not name:
        return "unknown"
    # Deep Agents filesystem middleware can encode denials/missing files
    # as successful transport messages. Never credit these as actual reads.
    if name in {"ls","glob","grep","read_file","write_file","edit_file"}:
        content=getattr(message,"content",None)
        if isinstance(content,str) and content.lstrip().lower().startswith((
                "error:", "permission denied", "file not found", "no files found",
                "no matches found", "no matching files")):
            return "failed"
    if name in {"web_search","web_fetch"} and status=="success":
        try:
            payload=json.loads(message.content)
            if isinstance(payload,dict) and ("error" in payload or payload.get("ok") is False):
                return "failed"
        except (ValueError,TypeError,AttributeError):
            pass
    # Native filesystem and compute tools have their own schemas. Restrict
    # structured business-envelope detection to known broker/capability tools.
    structured = (name.startswith(("operly_", "ext_"))
                  or name.startswith("mcp_read_") or name in {"invoke_tool", "search_tools", "describe_tool"})
    if name in NATIVE_CONTROL or name.startswith("computer_"):
        # These native tools own their top-level envelope; do not interpret arbitrary business records.
        for value in (getattr(message, "content", None), getattr(message, "artifact", None)):
            if isinstance(value, str):
                try:
                    value = json.loads(value)
                except ValueError:
                    continue
            if isinstance(value, dict):
                state = value.get("state")
                if name=="platform" and value.get("error_code") in {"native_file_not_found","native_file_ambiguous","native_file_unsupported"}:
                    return "failed"
                if name in {"workflow","prepare_event_workflow"} and state == "draft":
                    return "approval_required"
                if isinstance(state, str) and state in UNKNOWN:
                    return "unknown"
                if isinstance(state, str) and state in FAILURE:
                    return "failed"
                if (value.get("error") not in (None, False, "") or value.get("timed_out") is True
                        or (name.startswith("computer_") and value.get("exit_code") not in (None, 0))):
                    return "failed"
                outcome = _structured_outcome(value)
                if outcome != "returned":
                    return outcome
    if structured:
        states = [_structured_outcome(getattr(message, "content", None)),
                  _structured_outcome(getattr(message, "artifact", None))]
        if status == "error":
            states.append("failed")
        result = _combine(states)
        if result != "returned":
            return result
    return "returned" if status == "success" else ("failed" if status == "error" else "unknown")


def mcp_connection_request(messages: list) -> dict | None:
    """Project only explicit, server-owned connector control envelopes."""
    import re
    requests=[]
    for message in messages:
        if (getattr(message,"type",None)!="tool" or
                mcp_operation(message) not in {"request_app_connection","prepare_mcp_action","create_workspace_document"}):
            continue
        try:
            payload=getattr(message,"content",None)
            value=json.loads(payload) if isinstance(payload,str) else payload
        except (ValueError,TypeError):
            continue
        if not isinstance(value,dict) or value.get("state")!="connection_authorization_required" or value.get("status")!="connection_required":
            continue
        provider=value.get("provider_id")
        mode=value.get("mode")
        alias=value.get("connection_id")
        if not isinstance(provider,str) or not re.fullmatch(r"[a-z][a-z0-9_-]{1,30}",provider):
            continue
        if mode=="connect" and alias is None:
            item={"provider_id":provider,"mode":mode}
        elif mode=="enable" and isinstance(alias,str) and re.fullmatch(r"c[a-f0-9]{30}",alias):
            item={"provider_id":provider,"mode":mode,"connection_id":alias}
        else:
            continue
        if item not in requests:
            requests.append(item)
    return requests[0] if len(requests)==1 else None


def mcp_approval_request(messages: list) -> dict | None:
    """Only a single exact pending server action may drive auto-continuation."""
    from uuid import UUID
    ids=set()
    for message in messages:
        name=mcp_operation(message) or ""
        if getattr(message,"type",None)!="tool" or not (name in ("prepare_mcp_action","invoke_tool","create_workspace_document") or name.startswith("mcp_read_")):
            continue
        try:
            raw=message.content
            value=json.loads(raw) if isinstance(raw,str) else raw
            if isinstance(value,dict) and value.get("status")=="approval_required" and value.get("state")=="pending_user_approval":
                ids.add(str(UUID(value["action_id"])))
        except (KeyError,ValueError,TypeError,AttributeError):
            continue
    return {"action_id":next(iter(ids))} if len(ids)==1 else None


def unresolved_external_control(messages: list) -> str | None:
    """Stop before the next model call if an external action needs intervention.

    This does not undo or prevent other operations in the same dispatched tool
    batch. It is a bounded post-observation guard, not an authorization system.
    """
    # The guard is scoped by the caller to the current human turn.
    for message in messages:
        name = mcp_operation(message)
        if (getattr(message, "type", None) != "tool"
                or not isinstance(name, str)
                or not (name.startswith(("operly_", "ext_", "mcp_read_")) or name == "invoke_tool" or name in NATIVE_CONTROL)):
            continue
        outcome = tool_outcome(message)
        if outcome == "approval_required":
            return "external_approval_required"
        if outcome == "unknown":
            return "external_outcome_unconfirmed"
    if mcp_connection_request(messages):
        return "external_connection_required"
    return None
