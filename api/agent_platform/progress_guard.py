"""Bound a stuck supervisor by *observed tool actions*, not more paid calls.

LangChain's before_model hook sees checkpointed messages and checks for
identical tool-call cycles. No prompts, tool arguments or fingerprints are
logged, exported, or persisted. Terminations are NEVER benchmark passes.
"""
from __future__ import annotations

import hashlib
import json
import os
import re

from langchain.agents.middleware import after_model, before_model, wrap_model_call
from langchain_core.messages import AIMessage
from langchain.tools import ToolRuntime

STOP_PREFIX = "DRAGONZPYDER_INCOMPLETE:"
MAX_NORMAL_TURNS = 16
MAX_STRESS_TURNS = 24


def current_turn_messages(messages: list) -> list:
    """Only messages after the most recent HumanMessage belong to this turn.

    LangGraph checkpoints keep prior completed turns. Their model calls and
    tool actions must not consume the new request's independent run budget.
    For internal/unit states without a HumanMessage, retain original behavior.
    """
    if not isinstance(messages, list):
        return []
    for idx in range(len(messages) - 1, -1, -1):
        if getattr(messages[idx], "type", None) == "human":
            return messages[idx:]
    return messages


def action_fingerprints(messages: list) -> list[str]:
    observed: list[str] = []
    for message in messages[-80:]:
        if getattr(message, "type", None) != "ai":
            continue
        for call in getattr(message, "tool_calls", []) or []:
            if not isinstance(call, dict):
                continue
            name = call.get("name")
            if not isinstance(name, str) or not name:
                continue
            # All hashes remain local to this decision; never log/hash back
            # out or use them as user-independent replay identifiers.
            arguments = call.get("args", {})
            try:
                packed = json.dumps(arguments, sort_keys=True, separators=(",", ":"), default=str)
            except (TypeError, ValueError):
                continue
            observed.append(hashlib.sha256((name + "\0" + packed).encode()).hexdigest())
    return observed[-24:]


def repeated_action_cycle(actions: list[str]) -> bool:
    # Four identical single actions, or three identical 2- / 3-action
    # cycles. A simple duplicate read alone is not sufficient.
    for width, cycles in ((1, 4), (2, 3), (3, 3)):
        count = width * cycles
        if len(actions) < count:
            continue
        tail = actions[-count:]
        if all(tail[i:i+width] == tail[:width] for i in range(0, count, width)):
            return True
    return False


def stagnant_action_fingerprints(messages: list) -> list[str]:
    """Include observable tool results when detecting repeated cycles.

    Repeated reads whose outputs actually change may be legitimate progress.
    Missing receipts still count as the original action; do not use timestamps
    or callback IDs as evidence of progress. Digests never leave this hook.
    """
    observed = []
    receipts = {
        getattr(message, "tool_call_id", None): message
        for message in messages[-80:]
        if getattr(message, "type", None) == "tool"
        and isinstance(getattr(message, "tool_call_id", None), str)
    }
    for message in messages[-80:]:
        if getattr(message, "type", None) != "ai":
            continue
        for call in getattr(message, "tool_calls", []) or []:
            if not isinstance(call, dict) or not isinstance(call.get("name"), str):
                continue
            response = receipts.get(call.get("id"))
            value = {"name": call["name"], "args": call.get("args", {})}
            if response is not None:
                # Compare only content, not per-call metadata or volatile
                # artifact handles. All computation is local and bounded.
                content = getattr(response, "content", None)
                if isinstance(content, str) and len(content) > 65536:
                    content = content[:32768] + content[-32768:]
                value["observation"] = {
                    "status": getattr(response, "status", None),
                    "content": content,
                }
            try:
                packed = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
                observed.append(hashlib.sha256(packed.encode()).hexdigest())
            except (ValueError, TypeError, RecursionError):
                continue
    return observed[-24:]


def stop_reason(messages: list, *, stress_mode: bool, production: bool=False) -> str | None:
    messages = current_turn_messages(messages)
    from .tool_outcomes import unresolved_external_control
    blocker = unresolved_external_control(messages)
    if blocker:
        return blocker
    actions = stagnant_action_fingerprints(messages)
    if repeated_action_cycle(actions):
        return "repeated_tool_cycle"
    turns = sum(getattr(msg, "type", None) == "ai" for msg in messages)
    from .execution_contract import PRODUCTION_MODEL_TURNS
    limit = PRODUCTION_MODEL_TURNS if production else (MAX_STRESS_TURNS if stress_mode else MAX_NORMAL_TURNS)
    if turns >= limit:
        return "step_budget_exhausted"
    return None


def progress_guard_decision(state: dict) -> dict | None:
    is_stress = (
        os.getenv("DRAGONZPYDER_AGENT_STRESS_EVAL_ENABLED") == "1"
        and os.getenv("DRAGONZPYDER_AGENT_EVAL_ALLOW_PAID") == "1"
        and os.getenv("DRAGONZPYDER_AGENT_USE_GATEWAY") == "1"
    )
    reason = stop_reason(state.get("messages", []), stress_mode=is_stress,
                         production=os.getenv("RAILWAY_ENVIRONMENT_NAME")=="production")
    if reason is None:
        return None
    explanation = {
        "external_connection_required": "Connect the requested account to continue. No new external action has been submitted by this connection request.",
        "external_approval_required": "Review the pending action in the approval interface. No approval or completion is asserted.",
        "external_outcome_unconfirmed": "An external operation has an uncertain outcome. Reconcile its status before retrying.",
    }.get(reason, "Task stopped within execution limits. Any virtual artifacts are partial and not independently verified.")
    return {
        "messages": [AIMessage(content=(
            STOP_PREFIX + " " + reason + "; " + explanation
        ))],
        "jump_to": "end",
    }


@before_model(can_jump_to=["end"])
def stop_repeating_agent(state, runtime):
    return progress_guard_decision(state)



MAX_SPECIALIST_TURNS = 7


def specialist_progress_decision(state: dict) -> dict | None:
    """Terminate a subagent before it consumes the full recursion budget.

    A short specialist should return useful evidence, not recursively ask
    the same questions or chain long independent sub-tasks.
    """
    from .execution_contract import PRODUCTION_SPECIALIST_TURNS
    messages=state.get("messages",[])
    actions=action_fingerprints(messages)
    if repeated_action_cycle(actions):
        reason="specialist_repeated_tool_cycle"
    elif sum(getattr(msg,"type",None)=="ai" for msg in messages)>=(PRODUCTION_SPECIALIST_TURNS if os.getenv("RAILWAY_ENVIRONMENT_NAME")=="production" else MAX_SPECIALIST_TURNS):
        reason="specialist_step_budget_exhausted"
    else:
        return None
    return {
        "messages":[AIMessage(content=(
            STOP_PREFIX+" "+reason+
            "; delegated task incomplete. Evidence requires independent checks."
        ))],
        "jump_to":"end",
    }


@before_model(can_jump_to=["end"])
def stop_repeating_specialist(state, runtime):
    return specialist_progress_decision(state)


_NUMERICAL_VERIFICATION_TOOLS = frozenset({
    "check_quadratic_gradient_step", "check_trilinear_interpolation",
})


def _valid_numerical_receipt(name: str, content) -> bool:
    """A computed verdict is evidence, including a negative verdict, not a pass."""
    if not isinstance(content, str) or len(content) > 16384:
        return False
    try:
        result = json.loads(content)
    except (TypeError, ValueError, RecursionError):
        return False
    if not isinstance(result, dict):
        return False
    if name == "check_quadratic_gradient_step":
        return (
            set(result) == {"arithmetic_valid", "objective_improves", "gradient",
                            "expected_next", "optimum", "correction_needed", "scope"}
            and all(type(result[key]) is bool for key in
                    ("arithmetic_valid", "objective_improves", "correction_needed"))
            and result["arithmetic_valid"] is not result["correction_needed"]
            and all(isinstance(result[key], str) for key in
                    ("gradient", "expected_next", "optimum"))
            and result["scope"] == "one convex quadratic gradient step only"
        )
    if name == "check_trilinear_interpolation":
        vector = result.get("interpolated_vector")
        return (
            set(result) == {"interpolated_vector", "scope"}
            and isinstance(vector, list) and len(vector) == 3
            and all(isinstance(value, str) for value in vector)
            and result["scope"] == "interpolation arithmetic only; no Geant4 or physical units proof"
        )
    return False


def repeated_successful_numerical_verification(messages: list) -> bool:
    """Detect one redundant, fully observed numerical check in a pure verifier turn.

    Narrow by design: no mixed tools, parallel batches, unmatched receipts,
    failed/unsupported checks, or earlier turns. Do not infer objective
    completion; only request synthesis of the evidence already obtained.
    """
    turn = current_turn_messages(messages)
    if not turn or len(turn) > 80:
        return False
    if getattr(turn[0], "type", None) == "human":
        turn = turn[1:]
    observed = []
    seen_ids = set()
    pending = None
    for message in turn:
        kind = getattr(message, "type", None)
        if kind == "ai":
            calls = getattr(message, "tool_calls", None) or []
            if pending is not None or len(calls) != 1 or getattr(message, "invalid_tool_calls", None):
                return False
            call = calls[0]
            if not isinstance(call, dict):
                return False
            name, call_id, args = call.get("name"), call.get("id"), call.get("args")
            if (not isinstance(name, str) or name not in _NUMERICAL_VERIFICATION_TOOLS
                    or not isinstance(call_id, str) or not call_id or call_id in seen_ids
                    or not isinstance(args, dict)):
                return False
            try:
                packed = json.dumps(args, sort_keys=True, separators=(",", ":"), allow_nan=False)
            except (TypeError, ValueError, RecursionError):
                return False
            seen_ids.add(call_id)
            pending = (name, call_id, packed)
        elif kind == "tool":
            if pending is None:
                return False
            name, call_id, packed = pending
            content = getattr(message, "content", None)
            if (getattr(message, "tool_call_id", None) != call_id
                    or getattr(message, "name", None) != name
                    or getattr(message, "status", None) != "success"
                    or not _valid_numerical_receipt(name, content)):
                return False
            observed.append((name, packed, content))
            pending = None
        else:
            return False
    return pending is None and len(observed) >= 2 and observed[-1] == observed[-2]


def bounded_finalization(limit: int, *, finalize_repeated_verification: bool = False):
    """Reserve the last model call for synthesis; repair one rejected model batch.

    A verifier-only opt-in also reserves synthesis after a redundant,
    successfully observed pure numerical check. It never certifies a result.

    A typed gateway rejection proves no tool in that response was dispatched.
    A model-only retry is still metered and cannot call any tool. Never retry
    generic 502s, timeouts, authorization failures, or uncertain tool effects.
    """
    repaired = False

    @wrap_model_call
    async def finalize_or_repair(request, handler):
        nonlocal repaired
        messages = request.state.get("messages", [])
        turns = sum(getattr(m, "type", None) == "ai" for m in current_turn_messages(messages))
        if (finalize_repeated_verification and turns < limit
                and repeated_successful_numerical_verification(messages)):
            # One metered synthesis, not another execution. Remove schemas as
            # well as tool choice; fail closed if the provider ignores this.
            response = await handler(request.override(tools=[], tool_choice=None))
            for message in response.result:
                if getattr(message, "tool_calls", None) or getattr(message, "invalid_tool_calls", None):
                    raise ValueError("Verification synthesis emitted an unexpected tool call")
            return response
        if turns >= limit - 1 and request.tools:
            request = request.override(tool_choice="none")
        try:
            return await handler(request)
        except Exception as exc:
            from .execution_contract import inference_failure_code
            if (repaired or not request.tools or turns >= limit - 1 or
                    inference_failure_code(exc) != "INFERENCE_TOOL_SELECTION_REJECTED"):
                raise
            repaired = True
            # No side-effect replay. The original batch was rejected before
            # graph dispatch; force a text-only synthesis from existing state.
            return await handler(request.override(tool_choice="none"))
    return finalize_or_repair


def compact_research_messages(messages):
    """Remove repeated identical large web receipts only from a model view.

    The first complete copy and tool-call IDs remain present; no checkpoint
    messages, tool actions, or different evidence are removed. No paid summary.
    """
    seen=set()
    result=[]
    for message in messages:
        content=getattr(message,"content",None)
        name=getattr(message,"name",None)
        if (getattr(message,"type",None)=="tool" and name in {"web_search","web_fetch"}
                and getattr(message,"status",None)=="success"
                and isinstance(content,str) and len(content)>2000):
            key=(name,hashlib.sha256(content.encode()).hexdigest())
            if key in seen:
                message=message.model_copy(update={"content":
                    "Identical web result already present in an earlier tool message in this model context. Reuse that complete result; no new evidence."})
            else:
                seen.add(key)
        result.append(message)
    return result


def failed_research_finalization(messages: list) -> dict | None:
    """Reject final factual synthesis when this turn has only rejected searches.

    This is a narrow deterministic negative-evidence guard, not a general
    factual verifier. Raw retrieval requests remain inspectable.
    """
    turn = current_turn_messages(messages)
    if not turn or getattr(turn[-1], "type", None) != "ai":
        return None
    final = turn[-1]
    if getattr(final, "tool_calls", None):
        return None
    user = next((m for m in turn if getattr(m, "type", None) == "human"), None)
    if user is None or not isinstance(user.content, str):
        return None
    if re.search(r"\b(raw search results|raw results|do not summarize)\b", user.content, re.I):
        return None
    if not re.search(r"\b(latest|recent|current|today|this week|this month|right now|past \d+ days)\b", user.content, re.I):
        return None
    reports = []
    for msg in turn:
        if getattr(msg, "type", None) != "tool":
            continue
        name = getattr(msg, "name", None)
        if name not in {"web_search", "web_fetch", "write_todos", "ls", "read_file", "glob", "grep"}:
            # Other tools may have supplied independent evidence.
            return None
        if name == "web_fetch":
            return None
        if name == "web_search":
            try:
                data = json.loads(msg.content)
            except (TypeError, ValueError):
                continue
            if isinstance(data, dict):
                reports.append(data)
    if not reports or not all(r.get("evidence_status") == "insufficient" or r.get("error")
                              for r in reports):
        return None
    replacement = final.model_copy(update={"content":
        "I searched for current information, but the retrieved sources were irrelevant or unavailable. "
        "I cannot verify the requested current facts from this search, so I will not present older information as current. "
        "The research is incomplete."})
    return {"messages": [replacement]}


@after_model
def reject_unsupported_research(state, runtime):
    return failed_research_finalization(state.get("messages", []))


def compact_model_history(messages, *, target_count=160, target_chars=85000):
    """Compact previous complete turns in the inference view, never the checkpoint.

    Retain the original user and final assistant messages where possible;
    remove whole earlier tool-call/result groups, never individual tool IDs.
    The active turn is kept intact, even when it exceeds the target.
    """
    def cost(items):
        return sum(len(str(getattr(m,"content","")))+
                   len(str(getattr(m,"tool_calls",[]))) for m in items)
    if len(messages)<=target_count and cost(messages)<=target_chars:
        return messages
    starts=[i for i,m in enumerate(messages) if getattr(m,"type",None)=="human"]
    if len(starts)<2:
        return messages
    prefix=list(messages[:starts[0]])
    current=list(messages[starts[-1]:])
    older=[]
    for left,right in zip(starts[:-1],starts[1:]):
        group=list(messages[left:right])
        last=group[-1]
        if (getattr(last,"type",None)=="ai"
                and not getattr(last,"tool_calls",None)
                and getattr(last,"content",None)):
            older.append([group[0],last])
        else:
            # An incomplete previous turn is not a completed answer.
            # Do not summarize or remove its potentially unresolved tools.
            older.append(group)
    retained=list(current)
    for group in reversed(older):
        candidate=prefix+group+retained
        if len(candidate)>target_count or cost(candidate)>target_chars:
            break
        retained=group+retained
    return prefix+retained



def compact_active_receipts(messages, cache, *, trigger_chars=80000, receipt_chars=4000,
                            keep_recent=2, cache_chars=4000000):
    """Bound model-facing active receipts without changing execution evidence.

    Full original receipts remain in the checkpoint and the current graph's
    read-only paging cache. Never compact failed/unknown control messages.
    """
    from .tool_outcomes import tool_outcome
    active=current_turn_messages(messages)
    # Do not invalidate receipts already handed to the model when the next
    # context projection shrinks or upstream compaction changes its window.
    if sum(len(str(getattr(msg,"content",""))) + len(str(getattr(msg,"tool_calls",[])))
           for msg in active)<=trigger_chars:
        return messages
    offset=len(messages)-len(active)
    eligible=[i for i,msg in enumerate(active) if getattr(msg,"type",None)=="tool"
              and getattr(msg,"status",None)=="success" and tool_outcome(msg)=="returned"
              and isinstance(getattr(msg,"content",None),str)
              and len(msg.content)>receipt_chars
              and isinstance(getattr(msg,"tool_call_id",None),str)]
    recent=set(i for i,msg in enumerate(active) if getattr(msg,"type",None)=="tool")
    recent=set(sorted(recent)[-keep_recent:]) if keep_recent else set()
    result=list(messages)
    used=sum(len(value) for value in cache.values())
    for i in eligible:
        msg=active[i]
        raw=msg.content
        # Protect ordinary recent evidence, but a very large returned receipt
        # would itself threaten the gateway boundary. Keep its exact pageable
        # copy even when it is the newest result.
        if i in recent and len(raw)<=120000:
            continue
        ident=msg.tool_call_id
        if ident in cache:
            if cache[ident] != raw:
                # Never replace the exact original evidence under an old ID.
                continue
        else:
            if used+len(raw)>cache_chars:
                continue
            used+=len(raw)
            cache[ident]=raw
        digest=hashlib.sha256(raw.encode()).hexdigest()
        preview={"receipt_compacted":True,"tool_call_id":ident,"tool":msg.name,
                 "characters":len(raw),"sha256":digest,"prefix":raw[:1000],
                 "suffix":raw[-400:],
                 "instruction":"Read exact original content using read_execution_receipt; preview is incomplete."}
        result[offset+i]=msg.model_copy(update={"content":json.dumps(preview,ensure_ascii=False)})
    return result


def checkpoint_receipt_content(state, tool_call_id):
    """Find exact successful evidence in the current trusted checkpoint turn.

    The graph runtime supplies state after its owner/thread admission. Do not
    search other conversations or previous user turns using model-supplied IDs.
    A projected preview, error or uncertain result is not an original receipt.
    """
    from .tool_outcomes import tool_outcome
    matches = [m for m in current_turn_messages(state.get("messages", []))
               if getattr(m, "type", None) == "tool"
               and getattr(m, "tool_call_id", None) == tool_call_id]
    if len(matches) != 1:
        return None
    msg = matches[0]
    raw = getattr(msg, "content", None)
    if (getattr(msg, "status", None) != "success"
            or tool_outcome(msg) != "returned" or not isinstance(raw, str)):
        return None
    if raw.startswith('{"receipt_compacted":') or raw.startswith('{"receipt_compacted" :'):
        return None
    return raw


def execution_receipt_tool(cache):
    from langchain_core.tools import tool,ToolException

    @tool
    def read_execution_receipt(tool_call_id:str, offset:int=0, limit:int=10000,
                               runtime:ToolRuntime=None)->dict:
        """Page through exact successful evidence from this authorized active checkpoint turn."""
        if (not isinstance(tool_call_id, str) or type(offset) is not int or offset<0
                or type(limit) is not int or not 1<=limit<=12000):
            raise ToolException("Receipt unavailable or invalid page")
        if runtime is not None:
            # A reconstructed graph has an empty process-local cache. Read
            # directly from its canonical checkpoint, not an unscoped lookup.
            value=checkpoint_receipt_content(runtime.state, tool_call_id)
        else:
            # Direct in-process calls (offline tests) have no injected state.
            value=cache.get(tool_call_id)
        if value is None:
            raise ToolException("Receipt unavailable or invalid page")
        end=min(len(value),offset+limit)
        return {"tool_call_id":tool_call_id,"offset":offset,"content":value[offset:end],
                "next_offset":end if end<len(value) else None,"characters":len(value)}
    read_execution_receipt.handle_tool_error=True
    return read_execution_receipt


def virtual_namespace_error(name, args):
    """Reject explicit paths outside the virtual workspace before dispatch.
    
    Do not infer which filesystem owns an ambiguous path or grant a new tool.
    The existing Deep Agents permission middleware remains authoritative.
    """
    from pathlib import PurePosixPath
    if name not in {"ls","glob","grep","read_file","write_file","edit_file"} or not isinstance(args,dict):
        return None
    for key in ("path","file_path"):
        raw=args.get(key)
        if not isinstance(raw,str):
            continue
        if "\x00" in raw or ".." in PurePosixPath(raw).parts:
            return "local_permission_denied"
        if raw.startswith("/") and raw!="/workspace" and not raw.startswith("/workspace/"):
            return "filesystem_namespace_mismatch"
    return None


def virtual_filesystem_preflight(*, computer_bound=False, artifacts_bound=False):
    from langchain.agents.middleware import wrap_tool_call
    from langchain_core.messages import ToolMessage

    @wrap_tool_call
    async def preflight(request,handler):
        call=request.tool_call
        name=call.get("name")
        if name not in {"ls","glob","grep","read_file","write_file","edit_file"}:
            return await handler(request)
        code=virtual_namespace_error(name,call.get("args",{}))
        result=None
        if code is None:
            result=await handler(request)
            if not isinstance(result,ToolMessage) or not isinstance(result.content,str):
                return result
            content=result.content.lstrip().casefold()
            if content.startswith(("error: permission denied","permission denied")):
                code="local_permission_denied"
            elif content.startswith(("error: file not found","file not found")):
                code="filesystem_not_found"
            else:
                return result
        alternatives=["Use ls with /workspace to discover virtual drafts."]
        if computer_bound and name in {"ls","glob","grep","read_file"}:
            alternatives.append("For real computer files, use authorized computer_list_files and computer_read_file with relative paths.")
        if artifacts_bound and name in {"ls","glob","grep","read_file"}:
            alternatives.append("For selected or published artifacts, use exact authorized artifact IDs with inspect_attachment.")
        return ToolMessage(name=name,tool_call_id=call["id"],status="error",
            content=json.dumps({"status":"failed","error_code":code,"namespace":"virtual_workspace",
                                "effect_certainty":"not_dispatched" if result is None else "unknown",
                                "guidance":" ".join(alternatives)}))
    return preflight


# A strategy fence is not a general retry engine. Only fixed read-only methods
# and known pre-dispatch rejections qualify; writes and uncertain effects retain
# their existing approval/reconciliation boundaries.
_PERMANENT_READ_CODES=frozenset({"filesystem_namespace_mismatch","local_permission_denied",
    "source_url_not_granted","source_read_quota_exhausted","research_search_quota_exhausted",
    "http_auth_denied","action_policy_denied","tool_unavailable","invalid_arguments","strategy_change_required"})
_STRATEGY_READS=frozenset({"ls","glob","grep","read_file","web_search","web_fetch",
    "inspect_attachment","computer_list_files","computer_search_files","computer_read_file",
    "computer_inspect_attachment","describe_tool","describe_mcp_action","inspect_workspace_document",
    "verify_artifact_consistency"})

def failure_aware_tool_strategy():
    """Avoid dispatching an identical permanently rejected read again.

    Files can be created or modified between calls; this guard only blocks a
    repeat when the current checkpoint has no intervening potentially changing
    operation. It never substitutes or automatically dispatches another tool.
    """
    from langchain.agents.middleware import wrap_tool_call
    from langchain_core.messages import ToolMessage
    @wrap_tool_call
    async def route(request,handler):
        call=request.tool_call
        name=call.get("name")
        args=call.get("args",{})
        if name not in _STRATEGY_READS or not isinstance(args,dict):
            return await handler(request)
        try:
            from .effect_reconciliation import digest
            identity=digest([name,args])
            messages=current_turn_messages(request.state.get("messages",[]))[-60:]
            calls={}
            for message in messages:
                if getattr(message,"type",None)=="ai":
                    for prior in getattr(message,"tool_calls",[]) or []:
                        if isinstance(prior,dict) and isinstance(prior.get("id"),str):
                            calls[prior["id"]]=prior
            for message in reversed(messages):
                if getattr(message,"type",None)!="tool":continue
                prior=calls.get(getattr(message,"tool_call_id",None))
                if not prior:break
                if prior.get("name") not in _STRATEGY_READS:break
                if digest([prior.get("name"),prior.get("args",{})])!=identity:continue
                from .tool_outcomes import tool_outcome
                if tool_outcome(message)!="failed":break
                value=json.loads(message.content) if isinstance(message.content,str) and len(message.content)<16000 else {}
                code=value.get("error_code") if isinstance(value,dict) else None
                if code not in _PERMANENT_READ_CODES:break
                return ToolMessage(name=name,tool_call_id=call["id"],status="error",
                    content=json.dumps({"status":"failed","error_code":"strategy_change_required",
                    "previous_error_code":code,"effect_certainty":"not_dispatched",
                    "guidance":"Identical read was permanently rejected; do not retry it. Use authorized discovery to choose the correct namespace, source or capability, or record the unmet requirement."}))
        except (AttributeError,KeyError,TypeError,ValueError,RecursionError):
            pass
        return await handler(request)
    return route
