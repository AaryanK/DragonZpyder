"""Bounded privacy-minimal agent callback telemetry.

No prompts, tool arguments/results, provider credentials, identities, raw
exception messages or account-derived names are retained. Callback observations
are not independent outcome receipts or authoritative billing records.
"""
from __future__ import annotations

from collections import Counter
import re
from datetime import datetime, timezone
from hashlib import sha256
from threading import Lock
from time import monotonic_ns

from langchain_core.callbacks import BaseCallbackHandler

from .tool_outcomes import tool_outcome

_MAX_ACTIVE = 256
_MAX_SPANS = 512


def _span_id(value):
    # Keep the same opaque reference for parents and children; never export
    # arbitrary callback-provided IDs or account-derived strings.
    return sha256(str(value).encode()).hexdigest()[:32] if value is not None else None
_NATIVE = frozenset({"ls","read_file","write_file","edit_file","glob","grep",
                     "write_todos","task","eval","web_search","web_fetch",
                     "check_quadratic_gradient_step","check_trilinear_interpolation"})
_REASONS = frozenset({"graph_recursion_limit","model_call_limit","tool_call_limit",
                      "execution_deadline","repeated_tool_cycle","external_approval_required",
                      "external_outcome_unconfirmed","inference_limit_reached","inference_provider_unavailable",
                      "inference_output_limit_reached","inference_tool_selection_rejected",
                      "no_progress","turn_limit","cancelled","workflow_not_confirmed","workflow_not_scheduled","workflow_outcome_unconfirmed","artifact_not_delivered","artifact_requirements_unmet","media_not_delivered","execution_requirements_unmet","research_evidence_missing"})


def tool_family(name):
    if not isinstance(name,str):
        return "other"
    if name in _NATIVE:
        return name
    if name in {"search_tools","describe_tool","invoke_tool","operly_search","operly_execute"}:
        return name
    if name in {"create_text_artifact","create_document_artifact","create_spreadsheet_artifact","inspect_attachment"}:
        return "artifact_capability"
    if name.startswith(("computer_","mcp_read_","operly_")):
        return name.split("_",1)[0]+"_capability"
    if name.startswith(("goal_","graph_","native_canary_")):
        return "persistent_capability"
    return "other"


_GRAPH_NODE = re.compile(
    r"(?:PatchToolCallsMiddleware|CodeInterpreterMiddleware|ModelCallLimitMiddleware|"
    r"ToolCallLimitMiddleware(?:\\[(?:task|eval|web_search|web_fetch)\\])?|"
    r"TodoListMiddleware|_ParentNotifierMiddleware|SummarizationMiddleware|"
    r"FilesystemMiddleware|SubAgentMiddleware|stop_repeating_agent)"
    r"\\.(?:before_agent|after_agent|before_model|after_model)"
)


def graph_label(name):
    if isinstance(name,str) and (name in {
        "LangGraph","model","tools","agent","task","before_model","after_model",
        "before_agent","after_agent","__start__","__end__"
    } or _GRAPH_NODE.fullmatch(name)):
        return name
    return "chain"


def graph_step(metadata):
    value=(metadata or {}).get("langgraph_step") if isinstance(metadata,dict) else None
    return value if type(value) is int and 0<=value<=1000000 else None


def _state_shape(value):
    # Do not serialize arbitrary LangGraph state or object repr (which can
    # embed hidden reasoning, binary snapshots and credentials).
    if not isinstance(value,dict):
        return {"value_type":type(value).__name__}
    allowed=("messages","files","todos","structured_response")
    result={"fields":[key for key in allowed if key in value]}
    for key in allowed:
        item=value.get(key)
        if isinstance(item,(list,dict)):
            result[key+"_count"]=len(item)
    return result


class RunTelemetry(BaseCallbackHandler):
    def __init__(self, *, clock=monotonic_ns, capture_debug=False):
        super().__init__()
        self._clock=clock
        self._origin=clock()
        self._lock=Lock()
        self._active={}
        self._spans=[]
        self._span_overflow=False
        self._capture_debug=capture_debug
        self._debug_events=[]
        self._debug_bytes=0
        self._debug_truncated=False
        self._counts=Counter()
        self._tool_counts=Counter()
        self._latencies=Counter()
        self._input_tokens=0
        self._output_tokens=0
        self._missing_usage=0
        self._overflow=False
        self._snippet_sources=set()
        self._direct_sources=set()

    def debug_event(self, kind, payload, *, run_id=None, parent_run_id=None):
        """Capture bounded observable data only for explicitly enabled runs."""
        if not self._capture_debug:
            return
        import json
        from usage_ledger import debug_projection
        try:
            safe=debug_projection(payload,max_nodes=2500,max_text=24000)
            size=len(json.dumps(safe,ensure_ascii=False).encode())
            with self._lock:
                if len(self._debug_events)>=512 or self._debug_bytes+size>450000:
                    self._debug_truncated=True
                    return
                self._debug_bytes+=size
                self._debug_events.append({"kind":kind,"at":datetime.now(timezone.utc).isoformat(),
                    "span_id":_span_id(run_id),"parent_span_id":_span_id(parent_run_id),**safe})
        except Exception:
            with self._lock:
                self._debug_truncated=True

    def debug_snapshot(self):
        with self._lock:
            return {"events":list(self._debug_events),"truncated":self._debug_truncated}

    def _start(self,run_id,kind,family,parent_run_id=None,metadata=None):
        with self._lock:
            if run_id in self._active:
                self._overflow=True
                return
            self._counts[kind+"_started"]+=1
            if len(self._active)>=_MAX_ACTIVE:
                self._overflow=True
                return
            self._active[run_id]=(kind,family,self._clock(),
                datetime.now(timezone.utc).isoformat(),_span_id(parent_run_id),graph_step(metadata))

    def on_chat_model_start(self,serialized,messages,*,run_id,**kwargs):
        self._start(run_id,"model","model",kwargs.get("parent_run_id"),kwargs.get("metadata"))
        if self._capture_debug:
            # Gateway escrow owns the complete wire payload. This callback
            # records the pre-gateway shape and correlation without duplication.
            self.debug_event("model_input_shape",{
                "batches":[[{"role":getattr(m,"type","unknown"),
                    "content_chars":len(m.content) if isinstance(getattr(m,"content",None),str) else None,
                    "tool_call_count":len(getattr(m,"tool_calls",[]) or [])}
                    for m in batch[:128]] for batch in messages[:8]],
                "model":(kwargs.get("invocation_params") or {}).get("model") if isinstance(kwargs.get("invocation_params"),dict) else None},
                run_id=run_id,parent_run_id=kwargs.get("parent_run_id"))

    def on_llm_start(self,serialized,prompts,*,run_id,**kwargs):
        self._start(run_id,"model","model",kwargs.get("parent_run_id"),kwargs.get("metadata"))

    def on_tool_start(self,serialized,input_str,*,run_id,**kwargs):
        name=(serialized or {}).get("name") or kwargs.get("name")
        self._start(run_id,"tool",tool_family(name),kwargs.get("parent_run_id"),kwargs.get("metadata"))
        self.debug_event("tool_input",{"name":tool_family(name),"arguments":kwargs.get("inputs",input_str)},
                         run_id=run_id,parent_run_id=kwargs.get("parent_run_id"))

    def on_chain_start(self,serialized,inputs,*,run_id,**kwargs):
        # Graph/node labels are restricted to known framework labels. Unknown
        # labels are generic rather than arbitrary customer/provider strings.
        name=kwargs.get("name")
        family=graph_label(name)
        self._start(run_id,"chain",family,kwargs.get("parent_run_id"),kwargs.get("metadata"))
        if self._capture_debug:
            self.debug_event("chain_input_shape",_state_shape(inputs),run_id=run_id,parent_run_id=kwargs.get("parent_run_id"))

    def on_chain_end(self,outputs,*,run_id,**kwargs):
        if self._capture_debug:
            self.debug_event("chain_output_shape",_state_shape(outputs),run_id=run_id,parent_run_id=kwargs.get("parent_run_id"))
        self._finish(run_id,"returned")

    def on_chain_error(self,error,*,run_id,**kwargs):
        self.debug_event("chain_error",{"error_type":type(error).__name__},run_id=run_id,parent_run_id=kwargs.get("parent_run_id"))
        self._finish(run_id,"failed")

    def _finish(self,run_id,status,usage=None,model_meta=None):
        with self._lock:
            started=self._active.pop(run_id,None)
            if started is None:
                self._overflow=True
                return
            kind,family,start,started_at,parent,step=started
            elapsed=max(0,self._clock()-start)
            self._counts[kind+"_"+status]+=1
            self._latencies[kind]+=elapsed
            span={"span_id":_span_id(run_id),"parent_span_id":parent,
                "kind":kind,"name":family,"status":status,"started_at":started_at,
                "ended_at":datetime.now(timezone.utc).isoformat(),
                "duration_ms":round(elapsed/1_000_000,3),"graph_step":step}
            if kind=="model" and model_meta:
                span.update(model_meta)
            if kind=="model" and usage is not None:
                span.update(input_tokens=usage[0],output_tokens=usage[1])
            if len(self._spans)<_MAX_SPANS:
                self._spans.append(span)
            else:
                self._span_overflow=True
            if kind=="tool":
                self._tool_counts[(family,status)]+=1
            elif kind=="model" and status=="returned":
                if usage is None:
                    self._missing_usage+=1
                else:
                    self._input_tokens+=usage[0]
                    self._output_tokens+=usage[1]

    def on_llm_end(self,response,*,run_id,**kwargs):
        # Only aggregate a single known generation per input. Missing or
        # ambiguous metadata is unknown, never free inference.
        usage=None
        try:
            rows=response.generations
            if isinstance(rows,list) and rows and all(len(row)==1 for row in rows):
                pairs=[]
                for row in rows:
                    u=getattr(getattr(row[0],"message",None),"usage_metadata",None)
                    a,b=u.get("input_tokens"),u.get("output_tokens")
                    if type(a) is not int or type(b) is not int or min(a,b)<0:
                        raise ValueError()
                    pairs.append((a,b))
                usage=(sum(a for a,b in pairs),sum(b for a,b in pairs))
        except (AttributeError,TypeError,ValueError,IndexError):
            pass
        model_meta={}
        try:
            if len(response.generations)==1 and len(response.generations[0])==1:
                message=response.generations[0][0].message
                metadata=message.response_metadata or {}
                finish=metadata.get("finish_reason")
                if finish in {"stop","tool_calls","length","content_filter","error","function_call"}:
                    model_meta["finish_reason"]=finish
                model_meta["requested_tool_count"]=len(message.tool_calls or [])
                provider_id=metadata.get("id")
                if isinstance(provider_id,str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}",provider_id):
                    model_meta["provider_generation_id"]=provider_id
        except (AttributeError,TypeError,ValueError,IndexError):
            pass
        if self._capture_debug:
            try:
                candidates=[]
                for row in response.generations[:8]:
                    for generation in row[:4]:
                        m=getattr(generation,"message",None)
                        if m is None:
                            continue
                        metadata=getattr(m,"response_metadata",{}) or {}
                        candidates.append({"content":getattr(m,"content",None),
                            "tool_calls":getattr(m,"tool_calls",[]),
                            "finish_reason":metadata.get("finish_reason"),
                            "served_model":metadata.get("model_name"),
                            "response_id":getattr(m,"id",None)})
                self.debug_event("model_output_and_next_actions",candidates,
                    run_id=run_id,parent_run_id=kwargs.get("parent_run_id"))
            except Exception:
                pass
        self._finish(run_id,"returned",usage,model_meta)

    def on_llm_error(self,error,*,run_id,**kwargs):
        self.debug_event("model_error",{"error_type":type(error).__name__},run_id=run_id,parent_run_id=kwargs.get("parent_run_id"))
        self._finish(run_id,"failed")

    def on_tool_end(self,output,*,run_id,**kwargs):
        if self._capture_debug:
            from langchain_core.messages import ToolMessage
            from langgraph.types import Command
            messages=output.update.get("messages",[]) if isinstance(output,Command) and isinstance(output.update,dict) else [output]
            if isinstance(messages,ToolMessage):
                messages=[messages]
            if isinstance(messages,list):
                values=[{"name":tool_family(m.name),"tool_call_id":m.tool_call_id,
                         "content":m.content,"status":m.status} for m in messages if isinstance(m,ToolMessage)]
                if not values and isinstance(output,(str,dict,list)):
                    values=output
                self.debug_event("tool_output",values,run_id=run_id,parent_run_id=kwargs.get("parent_run_id"))
        outcome=tool_outcome(output)
        if outcome == "unknown":
            # Native state-mutating tools such as write_todos return Command.
            # Accept only an actual single ToolMessage in its messages update.
            from langgraph.types import Command
            from langchain_core.messages import ToolMessage
            if isinstance(output, Command) and isinstance(output.update, dict):
                messages = output.update.get("messages", [])
                if isinstance(messages, ToolMessage):
                    messages = [messages]
                if (isinstance(messages, list) and len(messages) == 1
                        and isinstance(messages[0], ToolMessage)):
                    outcome = tool_outcome(messages[0])
        if outcome=="returned" and getattr(output,"name",None) in {"web_search","web_fetch"}:
            from .execution_contract import research_receipt
            snippets, reads = research_receipt(output)
            with self._lock:
                # Hash identifiers in memory only; never export source URLs or
                # snippets through telemetry. Cap aggregate observation size.
                for target,values in ((self._snippet_sources,snippets),(self._direct_sources,reads)):
                    for value in values:
                        if len(target)<200:
                            target.add(sha256(value.encode()).digest())
        self._finish(run_id,outcome)

    def requested_source_evidence(self, prompt):
        """Compare explicitly requested public HTTPS URLs with direct read receipts.
        Export only hashes of URLs already in the user's prompt, not retrieved content.
        """
        import re
        urls = re.findall(r"""https://[^\s<>\x60"']{1,1024}""", prompt[:16000])[:10]
        with self._lock:
            return {sha256(url.rstrip(".,;:!?)").encode()).hexdigest():
                    sha256(url.rstrip(".,;:!?)").encode()).digest() in self._direct_sources
                    for url in urls}

    def research_evidence(self):
        with self._lock:
            return {"snippet_sources":len(self._snippet_sources),
                    "direct_sources":len(self._direct_sources),
                    "unique_sources":len(self._snippet_sources | self._direct_sources),
                    "semantic_claims_verified":False}

    def on_tool_error(self,error,*,run_id,**kwargs):
        self.debug_event("tool_error",{"error_type":type(error).__name__},run_id=run_id,parent_run_id=kwargs.get("parent_run_id"))
        self._finish(run_id,"failed")

    def snapshot(self,*,status,termination_reason=None):
        with self._lock:
            incomplete=bool(self._active) or self._overflow
            counts={k:self._counts.get(k,0) for k in (
                "model_started","model_returned","model_failed","tool_started",
                "tool_returned","tool_failed","tool_unknown","tool_approval_required")}
            return {
                "status":status if status in {"completed","incomplete","failed","cancelled"} else "unknown",
                "termination_reason":termination_reason if termination_reason in _REASONS else
                    ("other" if termination_reason is not None else None),
                "elapsed_ms":round(max(0,self._clock()-self._origin)/1_000_000,3),
                **counts,"unfinished_callbacks":len(self._active),
                "callback_observation_complete":not incomplete,
                "span_snapshot_truncated":self._span_overflow or len(self._spans)+len(self._active)>_MAX_SPANS,
                "spans":sorted([*self._spans, *[
                    {"span_id":_span_id(rid),"parent_span_id":v[4],"kind":v[0],
                     "name":v[1],"status":"unfinished","started_at":v[3],
                     "ended_at":None,"duration_ms":None,"graph_step":v[5]}
                    for rid,v in self._active.items()]],
                    key=lambda s:s["started_at"])[:_MAX_SPANS],
                "model_latency_ms_sum":round(self._latencies["model"]/1_000_000,3),
                "tool_latency_ms_sum":round(self._latencies["tool"]/1_000_000,3),
                "tool_outcomes_by_family":[{"family":f,"outcome":s,"count":n}
                                           for (f,s),n in sorted(self._tool_counts.items())],
                "observed_input_tokens":self._input_tokens,
                "observed_output_tokens":self._output_tokens,
                "successful_models_missing_usage":self._missing_usage,
                "token_usage_complete":not incomplete and self._missing_usage==0
                    and counts["model_failed"]==0,
                "cost_usd":None, # Only the metered gateway can settle authoritative cost.
                "objective_verified":False,
            }
