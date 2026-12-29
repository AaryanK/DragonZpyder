"""Run-local middleware construction for the canonical Deep Agents graphs.

Graph builders select and order these policies; this module does not construct
a graph, grant tools, dispatch external actions or own checkpoints.
"""
from __future__ import annotations

import asyncio
import os


def reuse_pure_discovery(telemetry=None):
    """Memoize only graph-local, non-authorizing documentation reads."""
    import asyncio
    import json
    from time import monotonic
    from langchain.agents.middleware import wrap_tool_call
    from langchain_core.messages import ToolMessage
    cache = {}
    locks = {}

    @wrap_tool_call
    async def reuse(request, handler):
        call = request.tool_call
        name = call.get("name")
        if name not in {"surface_web_describe", "describe_workflow_engine"}:
            return await handler(request)
        key = (name, json.dumps(call.get("args", {}), sort_keys=True))
        if key not in locks and len(locks)>=16:
            return await handler(request)
        started=monotonic()
        async with locks.setdefault(key,asyncio.Lock()):
            if key in cache:
                if telemetry is not None:
                    telemetry.record_boundary("pure_discovery_cache","retained",duration_ms=(monotonic()-started)*1000)
                return cache[key].model_copy(update={"tool_call_id": call["id"]}, deep=True)
            try:
                result = await handler(request)
            except BaseException:
                if telemetry is not None:
                    telemetry.record_boundary("pure_discovery_cache","unconfirmed",duration_ms=(monotonic()-started)*1000)
                raise
            if isinstance(result, ToolMessage) and result.status == "success" and len(cache) < 16:
                cache[key] = result.model_copy(deep=True)
            if telemetry is not None:
                telemetry.record_boundary("pure_discovery_cache","returned",duration_ms=(monotonic()-started)*1000)
            return result
    return reuse


def compact_duplicate_research(receipt_cache=None):
    """Compact exact duplicate source responses for inference only."""
    from langchain.agents.middleware import wrap_model_call
    from .progress_guard import compact_research_messages, compact_model_history
    @wrap_model_call
    async def compact(request, handler):
        original=request.messages
        messages = compact_model_history(compact_research_messages(original))
        if receipt_cache is not None:
            from .progress_guard import compact_active_receipts
            messages=compact_active_receipts(messages,receipt_cache)
        return await handler(request if messages is original else request.override(messages=messages))
    return compact


def early_gateway_compaction(model, backend):
    """Replace the existing Deep Agents summary middleware by its public name.

    Keep the same backend and canonical checkpoint. Use a smaller trigger than
    upstream's model-window default because the gateway has independent
    message/byte ceilings. The shared model client also bounds internal summaries.
    """
    from .gateway_client import BoundedGatewayChatOpenAI
    if not isinstance(model, BoundedGatewayChatOpenAI):
        return []
    import inspect
    from deepagents.middleware.summarization import SummarizationMiddleware
    headers = model.default_headers or {}
    scoped = (os.getenv("RAILWAY_ENVIRONMENT_NAME") != "production"
              or bool(headers.get("X-DragonZpyder-Parent-Job-Id")))
    trigger = 12_000 if scoped else 32_000
    options = {
        "model": model, "backend": backend, "trigger": ("tokens", trigger),
        "keep": ("messages", 12), "trim_tokens_to_summarize": None,
        "truncate_args_settings": {
            "trigger": ("tokens", trigger * 3 // 4), "keep": ("messages", 12),
        },
    }
    # Newer upstream versions can reuse the full tool-bearing prompt for a
    # summary. Prefer its standalone tool-free summary path when available.
    parameters = inspect.signature(SummarizationMiddleware).parameters
    if "reuse_agent_prompt" in parameters:
        options["reuse_agent_prompt"] = False
    if "summarizer" in parameters:
        from .gateway_client import bounded_summary_runnable
        options["summarizer"] = bounded_summary_runnable(model)
    return [SummarizationMiddleware(**options)]


def correlated_tool_dispatch(telemetry):
    """Bind one actual admitted callback to its trusted operation ID; no replay."""
    from langchain.agents.middleware import wrap_tool_call
    from .inference_telemetry import operation_context,tool_operation_id,current_operation_id
    from .tool_outcomes import tool_outcome
    from .run_telemetry import safe_exception_code,safe_exception_kind,safe_tool_error_code
    from time import monotonic
    @wrap_tool_call
    async def correlate(request,handler):
        operation=tool_operation_id(request.tool_call.get("id"))
        parent=current_operation_id()
        # ToolCallRequest.tool is the server-resolved callable. An unknown model
        # proposed name is not a registered capability or authoritative label.
        name=getattr(getattr(request,"tool",None),"name",None)
        token=operation_context.set(operation)
        started=monotonic()
        def error_code(value):
            try:return safe_tool_error_code(value)
            except Exception:return None
        def exception_fields(error):
            try:return {"error_code":safe_exception_code(error),"exception_kind":safe_exception_kind(error)}
            except Exception:return {"error_code":"internal_error"}
        try:
            if telemetry is not None:
                telemetry.record_boundary("tool_dispatch","attempted",trace_tool=name,trace_parent=parent)
            result=await handler(request)
            if telemetry is not None:
                outcome=tool_outcome(result)
                telemetry.record_boundary("tool_dispatch",outcome if outcome in {"returned","failed","unknown","approval_required"} else "unknown",
                    duration_ms=(monotonic()-started)*1000,trace_tool=name,trace_parent=parent,
                    error_code=error_code(result) if outcome in {"failed","unknown"} else None,
                    effect_certainty="receipt_observed" if outcome=="returned" else "unknown")
            return result
        except BaseException as error:
            if telemetry is not None:
                telemetry.record_boundary("tool_dispatch","unconfirmed",trace_tool=name,trace_parent=parent,
                    duration_ms=(monotonic()-started)*1000,**exception_fields(error))
            raise
        finally:
            operation_context.reset(token)
    return correlate


def adaptive_output_schedule(request):
    """Use the already configured model ceiling, never grant more spending authority."""
    model=getattr(request,"model",None)
    ceiling=getattr(model,"max_tokens",None)
    settings=getattr(request,"model_settings",None) or {}
    if not isinstance(settings,dict) or type(ceiling) is not int or ceiling<768:
        return None
    existing=settings.get("max_tokens")
    if type(existing) is int and existing>0:
        # Leave an explicitly smaller valid budget untouched; do not upgrade
        # it merely to qualify for adaptive scheduling or output repairs.
        if existing<4096 and existing<=ceiling:
            return None
        ceiling=min(ceiling,existing)
    raw=os.getenv("DRAGONZPYDER_AGENT_GATEWAY_INITIAL_OUTPUT_TOKENS","8192")
    if not raw.isascii() or not raw.isdecimal() or len(raw)>6 or int(raw)<768:
        return None
    # Use the current dependency/phase, not a fixed large reservation on
    # every inference. All chosen budgets remain within the same provider cap.
    import re
    from .progress_guard import current_turn_messages
    history=getattr(request,"messages",[]) or []
    messages=current_turn_messages(history if isinstance(history,list) else list(history))
    prompt=next((m.content for m in messages if getattr(m,"type",None)=="human" and isinstance(m.content,str)),"")
    latest=next((m for m in reversed(messages) if getattr(m,"type",None)=="ai"),None)
    pending=getattr(latest,"tool_calls",None) or []
    names={c.get("name") for c in pending if isinstance(c,dict)}
    drafting=bool(names & {"write_file","edit_file","create_document_artifact","create_document_from_workspace","create_spreadsheet_artifact","computer_write_file"})
    complex_task=bool(re.search(r"\b(?:document|spreadsheet|workbook|presentation|report|research|financial model|implement|code|analy[sz]e|dashboard)\b",prompt,re.I))
    synthesis=(getattr(request,"tool_choice",None)=="none" or
               (getattr(request,"tools",None) is not None and not request.tools))
    if drafting or (synthesis and complex_task):
        preferred=max(8192,int(raw))
    elif complex_task:
        preferred=max(4096,min(int(raw),8192))
    else:
        # Short answers and discovery calls have no reason to reserve the
        # full authoring budget. A genuinely truncated output can grow below.
        preferred=min(int(raw),3072 if synthesis and prompt else 4096)
    headers=getattr(model,"default_headers",None) or {}
    parent=bool(headers.get("X-DragonZpyder-Parent-Job-Id"))
    if parent or os.getenv("RAILWAY_ENVIRONMENT_NAME")!="production":
        ceiling=min(ceiling,4096 if parent else 16384)
    initial=min(ceiling,preferred)
    return initial,ceiling,settings


def compact_foreground_action_step(request):
    """Only a short foreground turn with a trusted, just-described action.

    This is inference economy guidance, not authorization or tool forcing.
    The description's exact schema is still supplied and validated at prepare.
    Large artifacts, multi-step work and unrelated messages keep their budgets.
    """
    import json,re
    from .progress_guard import current_turn_messages
    from .mcp_primitive import mcp_operation
    history=getattr(request,"messages",[]) or []
    if not history or getattr(history[-1],"type",None)!="tool":
        return False
    messages=current_turn_messages(history if isinstance(history,list) else list(history))
    prompt=next((m.content for m in messages if getattr(m,"type",None)=="human" and isinstance(m.content,str)),"")
    if not 1<=len(prompt)<=1200 or re.search(r"\b(?:attachment|file|document|spreadsheet|presentation|workflow|research|implement|report|code|multiple)\b",prompt,re.I):
        return False
    msg=messages[-1]
    if mcp_operation(msg) not in {"describe_mcp_action","describe_tool"} or getattr(msg,"status",None)=="error":
        return False
    try:
        if not isinstance(msg.content,str) or len(msg.content)>20000:return False
        row=json.loads(msg.content)
        schema=row.get("input_schema")
        props=schema.get("properties") if isinstance(schema,dict) else None
        if not (row.get("permission") in {"routine_if_explicit_else_approval","account_write_consent_required","exact_user_approval_required"}
                and isinstance(row.get("schema_sha256"),str) and re.fullmatch(r"[a-f0-9]{64}",row["schema_sha256"])
                and schema.get("type")=="object" and isinstance(props,dict) and len(props)<=16):
            return False
        return True
    except (ValueError,TypeError,AttributeError):
        return False


def bounded_inference_recovery(telemetry=None):
    """Repair rejected inference steps within a bounded graph-wide allowance.

    One transport retry per graph; up to three rejected-output repairs, at most
    two for a single invocation. Reuse the original gateway, configured token
    ceiling and deadline. Never replay tools or retry denials/unknown errors.
    """
    from langchain.agents.middleware import wrap_model_call
    from .execution_contract import inference_failure_code

    transport_retried = False
    remaining_repairs = 3
    next_output_budget = None

    @wrap_model_call
    async def retry_provider_failure(request, handler):
        nonlocal transport_retried, remaining_repairs, next_output_budget
        schedule=adaptive_output_schedule(request)
        output_limit=schedule[0] if schedule else None
        # Carry an observed output repair forward for one invocation only.
        # A new graph or an explicitly smaller request cap cannot inherit it.
        if schedule and next_output_budget is not None:
            output_limit=min(schedule[1], max(output_limit, next_output_budget))
        next_output_budget = None
        compact_action=compact_foreground_action_step(request)
        if compact_action and output_limit is not None:
            output_limit=min(output_limit,3072)
        def with_budget(candidate):
            if schedule is None:
                return candidate
            return candidate.override(model_settings={**schedule[2],"max_tokens":output_limit})
        prepared=request
        if compact_action:
            from langchain_core.messages import SystemMessage
            guidance=SystemMessage(content=("For this short foreground action step, use the already described exact tool and schema. "
                "Emit at most one compact complete prepare_mcp_action call containing only necessary arguments, "
                "or ask one targeted question if recipient, objective, permission or other required data is ambiguous. "
                "Do not reproduce the schema, invent fields, repeat discovery, include long reasoning, or self-approve. "
                "Only act if the current user explicitly requested the effect. Report the actual returned approval or provider receipt."))
            prepared=request.override(messages=[guidance,*request.messages])
        attempt = with_budget(prepared)
        repairs = 0
        retrying = False
        from uuid import uuid4
        from .inference_telemetry import operation_context
        operation=uuid4().hex
        retry_number=1
        retry_reason=None
        certainty="unknown"
        while True:
            try:
                token=operation_context.set(operation)
                try:
                    result = await handler(attempt)
                finally:
                    operation_context.reset(token)
            except asyncio.CancelledError:
                if retrying and telemetry is not None:
                    telemetry.record_boundary("model_provider_retry","cancelled",operation_id=operation)
                    telemetry.record_retry(operation,retry_number,"cancelled",retry_reason,"unknown")
                raise
            except Exception as exc:
                code = inference_failure_code(exc)
                repair = code in {"INFERENCE_OUTPUT_LIMIT_REACHED", "INFERENCE_INVALID_TOOL_ARGUMENTS",
                                  "INFERENCE_TOOL_BATCH_REJECTED"}
                if retrying and telemetry is not None:
                    settlement="failed" if repair else "unconfirmed"
                    effect="not_dispatched" if repair else "unknown"
                    telemetry.record_boundary("model_provider_retry",settlement,operation_id=operation,effect_certainty=effect)
                    telemetry.record_retry(operation,retry_number,settlement,retry_reason,effect)
                if repair:
                    if remaining_repairs <= 0 or repairs >= (1 if compact_action else 2):
                        raise
                    remaining_repairs -= 1
                    repairs += 1
                    # The gateway rejected this model output before dispatch.
                    # Completed tools in the checkpoint must not be replayed.
                    from langchain_core.messages import SystemMessage
                    instruction = SystemMessage(content=(
                        "The last model response was rejected before dispatch. "
                        "Make exactly one small, complete tool call for the next unfinished dependency, "
                        "or a brief truthful final response if no further action is possible. "
                        "Never emit binary bytes, base64 files, full prior tool results or huge inline scripts. "
                        "Use authorized artifact IDs, existing workspace paths and incremental file writes. "
                        "Do not regenerate completed work or retry an uncertain external mutation."
                        + (" This is the final repair for this step; use only compact arguments." if repairs == 2 else "")
                    ))
                    if schedule and code=="INFERENCE_OUTPUT_LIMIT_REACHED" and not compact_action:
                        output_limit=min(schedule[1],max(output_limit*2,output_limit+1024))
                        next_output_budget = output_limit
                    # Repair within the same model request, retaining all earlier
                    # successful tool receipts. Never reconstruct a failed mutation.
                    attempt = with_budget(prepared.override(messages=[instruction, *prepared.messages]))
                    if code == "INFERENCE_TOOL_BATCH_REJECTED":
                        # The rejected batch was never dispatched. Request serial
                        # calls, preserving the original model and authorized tools.
                        attempt = attempt.override(model_settings={
                            **(attempt.model_settings or {}), "parallel_tool_calls": False})
                elif code == "INFERENCE_PROVIDER_UNAVAILABLE" and not transport_retried:
                    transport_retried = True
                else:
                    raise
                retrying = True
                retry_number += 1
                retry_reason={"INFERENCE_OUTPUT_LIMIT_REACHED":"output_limit","INFERENCE_INVALID_TOOL_ARGUMENTS":"invalid_arguments","INFERENCE_TOOL_BATCH_REJECTED":"agent_tool_batch_rejected","INFERENCE_PROVIDER_UNAVAILABLE":"provider_unavailable"}[code]
                certainty="not_dispatched" if repair else "unknown"
                if telemetry is not None:
                    telemetry.record_retry(operation,retry_number,"attempted",retry_reason,certainty)
                    telemetry.record_boundary("model_provider_retry","attempted",operation_id=operation)
                continue
            if retrying and telemetry is not None:
                telemetry.record_boundary("model_provider_retry","returned",operation_id=operation,effect_certainty="receipt_observed")
                telemetry.record_retry(operation,retry_number,"returned",retry_reason,certainty)
            return result

    return retry_provider_failure
