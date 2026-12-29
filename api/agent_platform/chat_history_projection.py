"""Read-only projection of committed Personal chat history evidence.

The HTTP caller must authenticate the owner and obtain owner-scoped ledger and
ready-artifact rows before invoking these helpers. This module never admits a
request, queries storage, replays tools, or grants authority. Keep the existing
exact-match and ambiguity/privacy fences when restoring visible history.
"""
from __future__ import annotations

import json
from uuid import UUID

from .gateway_protocol import MAX_AGENT_RESPONSE_TEXT


def _restore_ledger_answers(rows, evidence_rows):
    """Use the committed user-visible result for exact checkpoint turn IDs.

    Older receipts without turn identity may be displayed as separately
    recovered incomplete answers, never attributed to a guessed user turn.
    """
    from collections import Counter
    by_turn={}
    counts=Counter(row.get("history_turn_id") for row in evidence_rows if row.get("history_turn_id"))
    for receipt in evidence_rows:
        tid=receipt.get("history_turn_id")
        if tid and counts[tid]==1 and isinstance(receipt.get("request_id"),UUID) and isinstance(receipt.get("message"),str) and receipt["message"].strip():
            by_turn[tid]=receipt
    def answer(receipt,tid=None,recovered=False):
        row={"role":"assistant","content":receipt["message"][:MAX_AGENT_RESPONSE_TEXT],
             "widget_request_id":str(receipt["request_id"])}
        if tid:
            row["_history_turn_id"]=tid
        if recovered:
            row["recovered_response"]=True
        if (receipt.get("response_status")=="incomplete" and not receipt.get("mcp_connection_request")
                and not receipt.get("mcp_approval_request") and receipt.get("continuation_available") not in ("false",False)
                and not receipt.get("recovery_successor_request_id")):
            row["continuation_available"]=True
            row["recovery_requires_reconciliation"]=receipt.get("recovery_requires_reconciliation")=="true"
        # This control was projected by the trusted server and persisted
        # in this owner's committed request; never infer it from prose.
        connection=receipt.get("mcp_connection_request")
        if isinstance(connection,str):
            try:
                connection=json.loads(connection)
            except (ValueError,TypeError):
                connection=None
        if isinstance(connection,dict) and connection.get("mode") in ("connect","enable"):
            row["mcp_connection_request"]=connection
        # An exact committed proposal is reviewable, never an authorization.
        # Preserve its original expiry and all frozen phase/scope details.
        proposal=receipt.get("workflow_draft")
        if isinstance(proposal,str):
            try:
                proposal=json.loads(proposal)
            except (ValueError,TypeError,RecursionError):
                proposal=None
        if (isinstance(proposal,dict) and proposal.get("kind") in ("finite","cron")
                and isinstance(proposal.get("plan"),dict)
                and proposal["plan"].get("request_id")==str(receipt["request_id"])
                and isinstance(proposal.get("expires_at"),str)
                and len(json.dumps(proposal,ensure_ascii=False))<=12000):
            row["workflow_draft"]=proposal
        # Only exact turn-ID restoration may carry provider result data. Legacy
        # content matching and recovered/ambiguous answers do not qualify.
        if tid and not recovered:
            from .mcp_managed_catalog import validated_app_results
            records=validated_app_results(receipt.get("mcp_app_results"))
            if records:
                row["mcp_app_results"]=records
            cards=receipt.get("workspace_cards")
            if isinstance(cards,str):
                try:cards=json.loads(cards)
                except (ValueError,TypeError):cards=[]
            if isinstance(cards,list):row["workspace_cards"]=cards[:24]
        return row
    restored=[]
    present=set()
    for row in rows:
        tid=row.get("_history_turn_id")
        if row["role"]=="user" and tid in by_turn:
            # Only the server-created continuation turn marker can hide a synthetic input.
            if not tid.startswith("connection-resume:"):
                restored.append(row)
            restored.append(answer(by_turn[tid],tid))
            present.add(tid)
        elif row["role"]=="assistant" and tid in present:
            continue
        else:
            restored.append(row)
    # Legacy recovery messages may not exist in the graph at all.
    # Keep them visible without inventing their position among old turns.
    existing=Counter(row["content"] for row in restored if row["role"]=="assistant")
    legacy=[r for r in evidence_rows if not r.get("history_turn_id")
            and (r.get("response_status")=="incomplete" or r.get("admin_read_only") in ("true",True)) and isinstance(r.get("request_id"),UUID)
            and isinstance(r.get("message"),str) and r["message"].strip()]
    for receipt in reversed(legacy):
        message=receipt["message"][:MAX_AGENT_RESPONSE_TEXT]
        if existing[message]:
            existing[message]-=1
        else:
            restored.append(answer(receipt,recovered=True))
    return restored


def _attach_history_progress(rows, evidence_rows):
    """Restore bounded server-recorded lifecycle metadata, not raw tool I/O."""
    from collections import Counter
    import math
    import re
    def decode(value):
        if isinstance(value,str):
            try:
                return json.loads(value)
            except (ValueError,RecursionError):
                return None
        return value
    def duration(value):
        return value if type(value) in (int,float) and math.isfinite(value) and 0<=value<=86400000 else None
    counts=Counter(str(row.get("request_id")) for row in evidence_rows)
    projections={}
    for receipt in evidence_rows:
        rid=str(receipt.get("request_id"))
        if counts[rid]!=1 or not isinstance(receipt.get("request_id"),UUID):
            continue
        raw=decode(receipt.get("response_progress"))
        status=receipt.get("response_status")
        if not isinstance(raw,list) or status not in ("completed","incomplete"):
            continue
        events=[]
        seq=0
        for event in raw[-512:]:
            if not isinstance(event,dict):
                continue
            n=event.get("sequence")
            if type(n) is not int or n<=seq or n>1000000:
                continue
            kind=event.get("type")
            projected={"type":kind,"sequence":n}
            if kind=="tool_status":
                cid,name,state=event.get("id"),event.get("name"),event.get("status")
                if (not isinstance(cid,str) or not 1<=len(cid)<=200 or
                    not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",name) or
                    state not in ("dispatched","returned","failed")):
                    continue
                projected.update(id=cid,name=name,status=state)
                outcome=event.get("outcome")
                if outcome in ("returned","failed","uncertain","approval_required","authorization_required","provider_response"):
                    projected["outcome"]=outcome
                operation=event.get("operation")
                if isinstance(operation,str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}",operation):
                    projected["operation"]=operation
                elapsed=duration(event.get("elapsed_ms"))
                if elapsed is not None:
                    projected["elapsed_ms"]=elapsed
            elif kind=="plan_status" and isinstance(event.get("items"),list):
                projected["items"]=[{"title":item["title"][:240],"status":item["status"]} for item in event["items"][:40]
                    if isinstance(item,dict) and isinstance(item.get("title"),str) and item.get("status") in ("pending","in_progress","completed")]
            else:
                # Artifacts use the separate owner-scoped ready-file projection.
                continue
            seq=n
            events.append(projected)
        if not events:
            continue
        metrics=decode(receipt.get("response_stream_metrics"))
        elapsed=duration(metrics.get("collector_to_stop_ms")) if isinstance(metrics,dict) else None
        projections[rid]={"events":events,"status":status,"elapsed_ms":elapsed,
                          "truncated":bool(raw and isinstance(raw[0],dict) and type(raw[0].get("sequence")) is int and raw[0]["sequence"]>1)}
    row_counts=Counter(row.get("widget_request_id") for row in rows if row["role"]=="assistant")
    for row in rows:
        rid=row.get("widget_request_id")
        if row["role"]=="assistant" and row_counts[rid]==1 and rid in projections:
            row["recorded_progress"]=projections[rid]


def _attach_history_artifacts(rows, evidence_rows, outputs):
    """Attach ready owner-scoped artifacts only to an exact committed request."""
    from collections import Counter
    allowed = {str(item["id"]):item for item in outputs}
    counts = Counter(str(row.get("request_id")) for row in evidence_rows)
    by_request = {}
    for receipt in evidence_rows:
        rid = str(receipt.get("request_id"))
        if counts[rid] != 1 or not isinstance(receipt.get("request_id"), UUID):
            continue
        values = receipt.get("response_artifacts")
        if isinstance(values,str):
            try:
                values = json.loads(values)
            except (ValueError,RecursionError):
                continue
        if not isinstance(values,list):
            continue
        ids = dict.fromkeys(str(item.get("id")) for item in values[:100] if isinstance(item,dict))
        by_request[rid] = []
        for aid in ids:
            if aid not in allowed:continue
            output=allowed[aid]
            exact=[item for item in values[:100] if isinstance(item,dict) and str(item.get("id"))==aid and item.get("sha256")==output.get("sha256")]
            state=exact[0].get("delivery_state") if len(exact)==1 else None
            by_request[rid].append({**output,**({"delivery_state":state} if state in ("verified_revision","draft_or_unconfirmed") else {})})
    row_counts = Counter(row.get("widget_request_id") for row in rows if row["role"]=="assistant")
    for row in rows:
        rid = row.get("widget_request_id")
        if row["role"]=="assistant" and row_counts[rid]==1 and by_request.get(rid):
            row["artifacts"] = by_request[rid]


def _attach_history_source_evidence(rows, evidence_rows):
    from collections import Counter
    import re
    counts = Counter(row["content"] for row in rows if row["role"] == "assistant")
    receipt_counts = Counter(row["message"] for row in evidence_rows)
    by_message = {}
    request_by_message = {}
    execution_by_message = {}
    for row in evidence_rows:
        message = row["message"]
        if counts[message] != 1 or receipt_counts[message] != 1:
            continue
        # The receipt identifier is useful only for a unique exact answer.
        # This is presentation identity, never a grant or a confirmation.
        request_id = row.get("request_id")
        if isinstance(request_id, UUID):
            request_by_message[message] = str(request_id)
        # Expose only the existing privacy-minimal receipt projection, not
        # arbitrary persisted response data, arguments or connector results.
        execution = row.get("execution_receipts")
        if isinstance(execution, str):
            try:
                execution = json.loads(execution)
            except (ValueError, RecursionError):
                execution = None
        if (isinstance(execution, dict) and execution.get("status") in ("completed", "incomplete")
                and execution.get("objective_verified") is False
                and type(execution.get("failed_tool_count")) is int
                and 0 <= execution["failed_tool_count"] <= 100
                and isinstance(execution.get("tool_names"), list)):
            def names(key):
                items = execution.get(key)
                return [n for n in items[:40] if isinstance(n, str)
                        and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", n)] if isinstance(items, list) else []
            from .execution_contract import validated_objective_checks, validated_reconciliation_fields
            execution_by_message[message] = {
                **validated_reconciliation_fields(execution),
                "tool_names": names("tool_names"),
                "failed_tool_names": names("failed_tool_names"),
                "failed_tool_count": execution["failed_tool_count"],
                **({"pending_approval_tool_count": execution["pending_approval_tool_count"],
                    "pending_approval_tool_names": names("pending_approval_tool_names")}
                   if type(execution.get("pending_approval_tool_count")) is int
                   and 0 <= execution["pending_approval_tool_count"] <= 100 else {}),
                "status": execution["status"], "objective_verified": False,
                **({"objective_checks":validated_objective_checks(execution["objective_checks"])} if execution.get("objective_checks") else {}),
            }
        values = row["source_hashes"]
        if isinstance(values, str):
            try:
                values = json.loads(values)
            except (ValueError, RecursionError):
                continue
        if not isinstance(values, dict):
            continue
        valid = {key: value for key, value in list(values.items())[:20]
                 if isinstance(key, str) and re.fullmatch(r"[0-9a-f]{64}", key)
                 and value in ("direct_read", "search_result")}
        if valid:
            by_message[message] = valid
    for row in rows:
        if row["role"] != "assistant":
            continue
        if row["content"] in request_by_message:
            row["widget_request_id"] = request_by_message[row["content"]]
        if row["content"] in by_message:
            row["source_hashes"] = by_message[row["content"]]
        if row["content"] in execution_by_message:
            row["execution_receipts"] = execution_by_message[row["content"]]
