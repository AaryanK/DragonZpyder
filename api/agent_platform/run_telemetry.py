"""Bounded privacy-minimal agent callback telemetry.

No prompts, tool arguments/results, provider credentials, identities, raw
exception messages or account-derived names are retained. Callback observations
are not independent outcome receipts or authoritative billing records.
"""
from __future__ import annotations

import json

from collections import Counter
from hashlib import sha256
from threading import Lock
from time import monotonic_ns

from langchain_core.callbacks import BaseCallbackHandler

from .tool_outcomes import tool_outcome
from .inference_telemetry import current_operation_id, tool_operation_id
from .request_trace import (TraceEvents, fixed_tool, valid_operation, NativeArgumentError,
    native_validation_details,_NATIVE_ARGUMENT_CODES,_NATIVE_STATE_CODES,_FIXED_FIELDS,
    _COMPUTER_NUMBERS,_COMPUTER_BOOLEANS,_COMPUTER_EVIDENCE,_COMPUTER_CANCEL_STATES,COMPUTER_RECEIPT_STAGES)

def computer_receipt_metadata(receipt):
    """Only authenticated runner receipts supplied by the Computer transport.
    Never accept commands, stderr, user-selected shell labels or file names.
    Missing/invalid fields stay absent rather than becoming fabricated zeros."""
    from uuid import UUID
    import math
    if not isinstance(receipt,dict):
        return {}
    safe={}
    for key in _COMPUTER_NUMBERS:
        raw=receipt.get({"process_duration_ms":"duration_ms","exit_status":"exit_code"}.get(key,key))
        if key=="process_duration_ms" and type(raw) in (int,float) and math.isfinite(raw) and 0<=raw<=1_000_000_000:
            safe[key]=round(raw)
        elif type(raw) is int and 0<=raw<=1_000_000_000:
            safe[key]=raw
    for key in _COMPUTER_BOOLEANS:
        if type(receipt.get(key)) is bool:
            safe[key]=receipt[key]
    if isinstance(receipt.get("failure_evidence"),str) and receipt["failure_evidence"] in _COMPUTER_EVIDENCE:
        safe["failure_evidence"]=receipt["failure_evidence"]
    if isinstance(receipt.get("state"),str) and receipt["state"] in _COMPUTER_CANCEL_STATES:
        safe["cancellation_state"]=receipt["state"]
    ref=receipt.get("execution_id")
    try:
        if isinstance(ref,str) and str(UUID(ref))==ref:
            safe["computer_execution_ref"]=UUID(ref).hex
    except ValueError:
        pass
    return safe


_MAX_ACTIVE = 256
_MAX_OBSERVATIONS = 256
_MAX_RELATIONSHIPS = 2048
_MAX_SELECTIONS = 128
_NATIVE = frozenset({"ls","read_file","write_file","edit_file","glob","grep",
                     "write_todos","task","eval","web_search","web_fetch",
                     "check_quadratic_gradient_step","check_trilinear_interpolation"})
_REASONS = frozenset({"graph_recursion_limit","model_call_limit","tool_call_limit",
                      "execution_deadline","repeated_tool_cycle","external_approval_required","external_connection_required",
                      "external_outcome_unconfirmed","external_action_failed","computer_execution_unconfirmed","inference_limit_reached","inference_provider_unavailable",
                      "inference_output_limit_reached","inference_tool_selection_rejected",
                      "inference_invalid_tool_arguments","inference_tool_batch_rejected","inference_payment_required","inference_provider_access_denied","inference_request_rejected",
                      "no_progress","turn_limit","cancelled","workflow_not_confirmed","workflow_not_scheduled","workflow_outcome_unconfirmed","workflow_confirmation_required","event_confirmation_required","artifact_not_delivered","artifact_requirements_unmet","media_not_delivered","execution_requirements_unmet","research_evidence_missing"})


_DIAGNOSTIC_CODES=frozenset(["mcp_action_not_advertised","action_policy_denied","local_permission_denied","invalid_arguments","http_auth_denied","http_not_found","http_rate_limited","http_client_error","http_server_error","http_redirect","transport_connect","transport_timeout","transport_protocol","provider_timeout","sdk_validation","sdk_protocol","tool_unavailable","endpoint_rejected","child_rejected","schema_changed","output_schema","calendar_events_not_returned","contact_confirmation_required","connection_failure","approval_required","source_url_not_granted","source_read_quota_exhausted","research_search_quota_exhausted","source_read_denied","research_provider_unavailable","agent_tool_batch_rejected","filesystem_namespace_mismatch","filesystem_not_found","strategy_change_required","source_excerpt_not_observed","artifact_quality_requirements_unmet"])
_DIAGNOSTIC_CODES=_DIAGNOSTIC_CODES | frozenset(["source_read_failed","source_evidence_unavailable","source_authority_unconfirmed","artifact_correction_unconfirmed","artifact_render_rejected","artifact_storage_quota","artifact_glyph_unsupported","artifact_publication_unconfirmed","database_error","database_timeout","storage_unavailable","computer_cleanup_unconfirmed","computer_operation_unconfirmed","owner_concurrency_exhausted","global_concurrency_exhausted","owner_spend_reservation_exhausted","global_spend_reservation_exhausted","graph_recursion_limit","model_call_limit","tool_call_limit","tool_exposure_limit","cancelled","deadline_exceeded","permission_denied","internal_error","output_limit","provider_unavailable","rate_limited","provider_rejected","authorization_required","effect_unconfirmed","missing_receipt","resource_exhausted","connection_required","retry_exhausted","policy_denied"])
_DIAGNOSTIC_CODES = _DIAGNOSTIC_CODES | frozenset({"computer_deadline","computer_output_limit","computer_launch_failed","computer_shell_cancelled","computer_file_size_limit","computer_cpu_limit","computer_process_killed","computer_process_signal","computer_nonzero_exit","computer_helper_deadline","computer_helper_receipt_unavailable","computer_snapshot_rejected"})
# MCP local admission codes are producer-owned and contain no provider text.
_DIAGNOSTIC_CODES = _DIAGNOSTIC_CODES | frozenset({"mcp_account_unavailable","mcp_connection_revoked","mcp_policy_denied","mcp_consent_denied","mcp_scope_mismatch","mcp_token_refresh_failed","mcp_reconnect_required","mcp_schema_rejected","mcp_catalog_denied","mcp_operation_quota_exhausted"})
# Child-output classification is advisory. Only fixed categories from an error
# receipt for the two execution tools are retained; never stderr or commands.
_COMPUTER_NONZERO_HINTS = {name: "computer_" + name for name in (
    "browser_binary_missing", "headless_display", "python_module_missing", "native_library_error", "workspace_capacity", "offline_network", "browser_launch_failed", "permission_or_policy", "memory_allocation", "syntax_error", "python_import_error", "path_missing", "command_missing", "command_not_executable"
)}
_DIAGNOSTIC_CODES = _DIAGNOSTIC_CODES | frozenset(_COMPUTER_NONZERO_HINTS.values())
_DIAGNOSTIC_CODES = _DIAGNOSTIC_CODES | _NATIVE_ARGUMENT_CODES | _NATIVE_STATE_CODES
from .gateway_protocol import STREAM_FRAME_CODES
_DIAGNOSTIC_CODES = _DIAGNOSTIC_CODES | STREAM_FRAME_CODES
_DIAGNOSTIC_TOOLS=frozenset({"prepare_mcp_action","create_workspace_document","describe_mcp_action","invoke_tool","describe_tool","web_search","web_fetch","verify_source_excerpt","inspect_workspace_document","ls","glob","grep","read_file","write_file","edit_file"})

def safe_tool_error_code(output):
    """Retain only known fixed codes from trusted top-level tool envelopes."""
    from .tool_outcomes import NATIVE_CONTROL
    from .mcp_primitive import mcp_operation
    name=mcp_operation(output)
    if getattr(output,"type",None)!="tool" or not isinstance(name,str) or (
            name not in _DIAGNOSTIC_TOOLS and name not in NATIVE_CONTROL and not name.startswith(("computer_","mcp_read_"))):
        return None
    # A filesystem read can legitimately return JSON that resembles a policy
    # denial. Only a trusted error-status filesystem envelope is diagnostic.
    if name in {"ls","glob","grep","read_file","write_file","edit_file"} and getattr(output,"status",None)!="error":
        return None
    import json
    value=getattr(output,"content",None)
    if isinstance(value,str):
        if len(value)>100000:
            return None
        try:
            value=json.loads(value)
        except (ValueError,RecursionError):
            # Trusted native renderer errors use fixed producer-owned prefixes;
            # only classify the code, never retain message contents.
            if getattr(output,"status",None)=="error" and tool_family(name)=="artifact_capability":
                prefixes={"ARTIFACT_REPAIR_EXHAUSTED:":"artifact_quality_requirements_unmet",
                    "ARTIFACT_PDF_UNSUPPORTED_GLYPH:":"artifact_glyph_unsupported",
                    "ARTIFACT_INVALID_SPECIFICATION:":"artifact_render_rejected",
                    "Artifact storage quota reached":"artifact_storage_quota",
                    "Artifact input or format rejected":"artifact_render_rejected",
                    "Artifact publication unconfirmed":"artifact_publication_unconfirmed"}
                return next((code for prefix,code in prefixes.items() if value.startswith(prefix)),None)
            return None
    if not isinstance(value,dict):
        return None
    code=value.get("error_code") or value.get("code")
    if code is None and isinstance(value.get("receipt"),dict):
        code=value["receipt"].get("error_code")
    if isinstance(code,str) and code in _DIAGNOSTIC_CODES:return code
    if name.startswith("computer_"):
        process_codes = {"deadline": "computer_deadline", "file_size_limit": "computer_file_size_limit",
                         "cpu_limit": "computer_cpu_limit", "process_killed": "computer_process_killed",
                         "output_limit": "computer_output_limit", "launch_failed": "computer_launch_failed", "cancelled":"computer_shell_cancelled",
                         "process_signal": "computer_process_signal", "nonzero_exit": "computer_nonzero_exit"}
        helper_codes = {"HelperDeadline": "computer_helper_deadline",
                        "HelperReceiptUnavailable": "computer_helper_receipt_unavailable", "HelperCancelled":"computer_shell_cancelled",
                        "WorkspaceSnapshotRejected": "computer_snapshot_rejected"}
        if getattr(output,"status",None) == "error":
            reason = value.get("failure_reason")
            if reason == "nonzero_exit" and name in {"computer_python", "computer_shell"} and value.get("exit_code") not in (None,0):
                hint = value.get("failure_category")
                if isinstance(hint,str) and hint in _COMPUTER_NONZERO_HINTS:
                    return _COMPUTER_NONZERO_HINTS[hint]
            if isinstance(reason,str) and reason in process_codes:return process_codes[reason]
            kind = value.get("error_type")
            if isinstance(kind,str) and kind in helper_codes:return helper_codes[kind]
        if value.get("timed_out") is True:return "transport_timeout"
        if value.get("exit_code") not in (None,0):return "child_rejected"
        reason=value.get("reason")
        if isinstance(reason,str) and reason in _DIAGNOSTIC_CODES:return reason
    return None


# Fixed diagnostic classes, not arbitrary module/exception names or messages.
_GRAPH_EXCEPTION_KIND = {
    "KeyError":"key_error", "AttributeError":"attribute_error",
    "RuntimeError":"runtime_error", "AssertionError":"assertion_error",
    "TypeError":"type_error", "ValueError":"value_error", "IndexError":"index_error",
    "ImportError":"import_error", "ModuleNotFoundError":"import_error",
    "NotImplementedError":"not_implemented_error", "RecursionError":"recursion_error",
    "ValidationError":"validation_error", "PydanticSerializationError":"serialization_error",
    "UnicodeEncodeError":"encoding_error", "UnicodeDecodeError":"encoding_error",
    "CancelledError":"cancelled_error", "TimeoutError":"timeout_error",
    "GraphRecursionError":"graph_recursion_error", "GraphInterrupt":"graph_interrupt",
    "InvalidUpdateError":"invalid_graph_update", "InvalidStateError":"invalid_graph_state",
    "ToolException":"tool_exception", "PermissionError":"permission_error", "NativeArgumentError":"validation_error",
    "CapabilityHubError":"capability_hub_error",
    "HTTPException":"http_exception", "UndefinedTableError":"database_schema_error",
    "UndefinedColumnError":"database_schema_error", "InterfaceError":"database_interface_error",
}
def safe_exception_kind(error):
    """Allowlisted class category; never return arbitrary names or text."""
    return _GRAPH_EXCEPTION_KIND.get(type(error).__name__, "other")


def safe_exception_code(error):
    """Classify typed exceptions only; never inspect exception text."""
    import asyncio
    import httpx
    from .gateway_protocol import AgentProtocolError, stream_failure_code
    from .computer_run import ComputerAdmissionDenied
    stream_code=stream_failure_code(error)
    if stream_code is not None:return stream_code
    if isinstance(error,NativeArgumentError):return error.code
    if isinstance(error,(AgentProtocolError,ComputerAdmissionDenied)):
        code=error.code
        if isinstance(code,str) and code in _DIAGNOSTIC_CODES:return code
    if isinstance(error,asyncio.CancelledError):return "cancelled"
    if isinstance(error,(TimeoutError,httpx.TimeoutException)):return "transport_timeout"
    if isinstance(error,httpx.ConnectError):return "transport_connect"
    if isinstance(error,httpx.ProtocolError):return "transport_protocol"
    if isinstance(error,httpx.HTTPStatusError):
        status=error.response.status_code
        if status in (401,403):return "http_auth_denied"
        if status==429:return "http_rate_limited"
        if status==404:return "http_not_found"
        return "http_server_error" if status>=500 else "http_client_error"
    from fastapi import HTTPException
    import asyncpg
    if isinstance(error,HTTPException):
        status=error.status_code
        if status in (401,403):return "http_auth_denied"
        if status==404:return "http_not_found"
        if status==429:return "http_rate_limited"
        if 400<=status<500:return "http_client_error"
        if status>=500:return "http_server_error"
    if isinstance(error,asyncpg.PostgresError):return "database_error"
    if isinstance(error,PermissionError):
        from .mcp_connections import mcp_denial_code
        return mcp_denial_code(error)
    if isinstance(error,(ValueError,TypeError)):return "invalid_arguments"
    return {"GraphRecursionError":"graph_recursion_limit",
        "ModelCallLimitExceededError":"model_call_limit",
        "ToolCallLimitExceededError":"tool_call_limit"}.get(type(error).__name__,"internal_error")


def tool_family(name):
    if not isinstance(name,str):
        return "other"
    if name in _NATIVE or name in {"platform","user_history_search","user_chats_search","workflow","workflow_state_count","verify_source_excerpt","observe_source_claim","inspect_research_claims_for_review","record_research_claim_review","record_research_answer_review","select_capabilities","memory_search","discover_workflow_tools","discover_mcp_actions","describe_mcp_action","prepare_mcp_action","discover_events"}:
        return name
    if name == "mcp":
        return "mcp_capability"
    if name in {"search_apps","search_tools","describe_tool","invoke_tool","operly_search","operly_execute"}:
        return name
    if name in {"create_text_artifact","create_document_artifact","create_document_from_workspace","create_spreadsheet_artifact","inspect_attachment","inspect_generated_artifact_for_review","record_generated_artifact_review","record_artifact_research_review","reconcile_generated_revision","record_artifact_correction_plan","apply_reviewed_artifact_correction","inspect_artifact_correction_plans","verify_artifact_consistency"}:
        return "artifact_capability"
    if name.startswith(("computer_","mcp_read_","operly_")):
        return name.split("_",1)[0]+"_capability"
    if name.startswith(("goal_","graph_","native_canary_")):
        return "persistent_capability"
    return "other"


class RunTelemetry(BaseCallbackHandler):
    def __init__(self, *, clock=monotonic_ns):
        super().__init__()
        self._clock=clock
        self._origin=clock()
        self.trace=TraceEvents(clock=clock)
        self._lock=Lock()
        self._active={}
        self._active_tool_refs={}
        self._counts=Counter()
        self._tool_counts=Counter()
        self._latencies=Counter()
        self._input_tokens=0
        self._output_tokens=0
        self._missing_usage=0
        self._overflow=False
        self._observations=[]
        self._omitted_observations=0
        self._relationships={}
        self._relationship_overflow=False
        self._selection_events=[]
        self._selection_omitted=0
        self._native_admission=[]
        self._native_admission_omitted=0
        self._routing=None
        self._boundaries=[]
        self._boundary_omitted=0
        self._boundary_sequence=0
        self._graph_errors_seen=set()
        self._snippet_sources=set()
        self._direct_sources=set()
        self._context_attribution=[]
        self._context_omitted=0
        self._retry_history=[]
        self._execution_limits={}
        self._execution_started=None
        self._scoped_limits={}
        self._scoped_consumption={}
        self._limit_hits=[]
        self._invocation_limits={}
        self._invocation_limit_omitted=0
        import secrets
        self._invocation_salt=secrets.token_bytes(16)


    def trace_record(self,stage,outcome,**kwargs):
        try:self.trace.record(stage,outcome,**kwargs)
        except Exception:pass

    def record_execution_limits(self,*,deadline_seconds,graph_supersteps):
        with self._lock:
            self._execution_started=self._clock()
            self._execution_limits={"deadline_ms":int(deadline_seconds*1000),"recursion":int(graph_supersteps)}

    def record_scoped_limits(self,scope,limits):
        # Distinguish per-agent limits from global budgets. Do not guess which
        # specialist exhausted its limit from a top-level exception.
        if scope not in {"supervisor","analyst","verifier","builder","researcher","computer","shared_research"}:
            return
        keys={"model_calls","delegations","web_search_calls","eval_calls","memory_search_calls",
              "user_history_search_calls","appearance_update_calls","user_context_get_calls","user_chats_search_calls",
              "computer_calls","deadline_ms","source_reads"}
        bounded={k:v for k,v in limits.items() if k in keys and type(v) is int and 0<v<=1000000}
        with self._lock:self._scoped_limits[scope]=bounded

    def record_scoped_consumption(self,scope,metric,consumed):
        # Producer-owned absolute counters, not estimates from callback totals.
        role_metrics={"model_calls","delegations","web_search_calls","eval_calls","memory_search_calls",
                      "user_history_search_calls","appearance_update_calls","user_context_get_calls","user_chats_search_calls"}
        allowed={"shared_research":{"web_search_calls","source_reads"},
                 "computer":{"computer_calls"},**{role:role_metrics for role in ("supervisor","analyst","verifier","builder","researcher")}}
        if metric not in allowed.get(scope,set()) or type(consumed) is not int or not 0<=consumed<=1000000:
            return
        with self._lock:
            counters=self._scoped_consumption.setdefault(scope,{})
            counters[metric]=max(counters.get(metric,0),consumed)

    def record_limit_hit(self,scope,metric,configured,consumed,*,terminating):
        if scope not in {"supervisor","analyst","verifier","builder","researcher"}:
            return
        if metric not in {"model_calls","delegations","web_search_calls","eval_calls","memory_search_calls",
                          "user_history_search_calls","appearance_update_calls","user_context_get_calls","user_chats_search_calls"}:
            return
        if (type(configured) is not int or type(consumed) is not int
                or not 0<configured<=consumed<=1000000):
            return
        self.record_scoped_consumption(scope,metric,consumed)
        with self._lock:
            if len(self._limit_hits)<128:
                self._limit_hits.append({"scope":scope,"metric":metric,"configured":configured,
                    "consumed":consumed,"terminating":terminating is True})

    def limit_invocation_id(self,scope,parent_namespace):
        if scope not in {"supervisor","analyst","verifier","builder","researcher"} or not isinstance(parent_namespace,str):
            return None
        # Per-collector salt prevents exposing or correlating checkpoint IDs.
        return sha256(self._invocation_salt+b"\x00"+scope.encode()+b"\x00"+parent_namespace.encode()).hexdigest()[:32]

    def record_invocation_limit(self,scope,metric,configured,consumed,*,invocation_id,hit=False,terminating=False):
        import re
        if scope not in {"supervisor","analyst","verifier","builder","researcher"}:
            return
        if metric not in {"model_calls","delegations","web_search_calls","eval_calls","memory_search_calls",
                          "user_history_search_calls","appearance_update_calls","user_context_get_calls","user_chats_search_calls"}:
            return
        if type(configured) is not int or type(consumed) is not int or not 0<configured<=1000000 or not 0<=consumed<=1000000:
            return
        with self._lock:
            if not isinstance(invocation_id,str) or not re.fullmatch(r"[0-9a-f]{32}",invocation_id):
                self._invocation_limit_omitted+=1
                return
            key=(scope,invocation_id,metric)
            row=self._invocation_limits.get(key)
            if row is None:
                if len(self._invocation_limits)>=256:
                    self._invocation_limit_omitted+=1
                    return
                row={"scope":scope,"invocation_id":invocation_id,"metric":metric,
                    "configured":configured,"consumed":0,"observations":0,"hit_count":0,
                    "terminating":False,"configuration_conflict":False}
                self._invocation_limits[key]=row
            if row["configured"]!=configured:
                row["configuration_conflict"]=True
                return
            row["consumed"]=max(row["consumed"],consumed)
            row["observations"]+=1
            if hit:row["hit_count"]+=1
            if terminating:row["terminating"]=True

    def _remember_parent(self,run_id,parent_run_id,index=None,is_task=False):
        if run_id in self._relationships:
            return
        if len(self._relationships)>=_MAX_RELATIONSHIPS:
            self._relationship_overflow=True
            return
        self._relationships[run_id]=(parent_run_id,index,is_task)

    def on_chain_start(self,serialized,inputs,*,run_id,parent_run_id=None,**kwargs):
        # Bridge callback ancestry without retaining names, inputs or metadata.
        with self._lock:
            self._remember_parent(run_id,parent_run_id)

    def on_chain_error(self,error,*,run_id,**kwargs):
        # Graph exceptions can propagate through many ancestor chains. Count
        # the same exception once; never retain its message, traceback or data.
        key=id(error)
        with self._lock:
            if key in self._graph_errors_seen:return
            if len(self._graph_errors_seen)>=256:
                self._boundary_omitted+=1
                return
            self._graph_errors_seen.add(key)
        self.record_boundary("graph_node","failed",error_code=safe_exception_code(error))

    def on_retriever_error(self,error,*,run_id,**kwargs):
        self.record_boundary("retrieval","failed",error_code=safe_exception_code(error))

    def _ancestry(self,parent_run_id):
        parent_sequence=None
        delegation_sequence=None
        seen=set()
        current=parent_run_id
        while current is not None and current not in seen and len(seen)<128:
            seen.add(current)
            entry=self._relationships.get(current)
            if entry is None:
                return parent_sequence,delegation_sequence,False
            current,index,is_task=entry
            if index is not None:
                if parent_sequence is None:
                    parent_sequence=index+1
                if is_task and delegation_sequence is None:
                    delegation_sequence=index+1
        return parent_sequence,delegation_sequence,current is None

    def record_selection(self,action,*,available=None,requested=None,exposed=None,capacity=None):
        # Counts and fixed codes only, no connector aliases or arguments.
        if action not in {"catalog","selection_accepted","selection_unknown","selection_over_capacity",
                          "selection_out_of_bounds","exposure_all","exposure_selected",
                          "exposure_reset","core_over_limit"}:
            return
        def number(n):
            return n if type(n) is int and 0<=n<=100000 else None
        with self._lock:
            if len(self._selection_events)>=_MAX_SELECTIONS:
                self._selection_omitted+=1
                return
            self._selection_events.append({
                "sequence":len(self._selection_events)+1,"action":action,
                "offset_ms":round(max(0,self._clock()-self._origin)/1_000_000,3),
                "available":number(available),"requested":number(requested),
                "exposed":number(exposed),"capacity":number(capacity)})
        self.trace_record("tool_selection","returned",metadata={"action":action,
            "available":number(available),"requested":number(requested),
            "exposed":number(exposed),"capacity":number(capacity)})

    def record_native_capability_admission(self, family, outcome, reason):
        """Record a trusted platform/surface admission decision, never user text."""
        if family not in ("memory","history","genui","shared_app","platform","media_image","media_vision",
                          "media_speech","media_transcription","appearance","workspace","other"):
            return
        if outcome not in ("admitted","excluded","unavailable","not_requested"):
            return
        if reason not in ("explicit_request","relevant_context","consent_denied","scope_denied",
                          "platform_unavailable","surface_unsupported","feature_disabled","not_relevant",
                          "not_ready","reduced_profile","missing_binding","other"):
            return
        with self._lock:
            if len(self._native_admission)>=64:
                self._native_admission_omitted+=1
                return
            self._native_admission.append({
                "sequence":len(self._native_admission)+1, "family":family, "outcome":outcome, "reason":reason,
                "offset_ms":round(max(0,self._clock()-self._origin)/1_000_000,3),
            })
        if outcome!="not_requested":
            self.trace_record("capability_admission",outcome,metadata={"family":family,"admission_reason":reason})

    def record_boundary(self,stage,outcome,*,duration_ms=None,result_count=None,connection_key=None,score_count=None,mean_score=None,resource_id=None,error_code=None,operation_id=None,trace_tool=None,trace_parent=None,exception_kind=None,effect_certainty="unknown",validation_metadata=None,computer_receipt=None):
        # Fixed operational codes only. No raw errors, content, account IDs,
        # connector aliases, computer commands, or model-generated labels.
        if stage not in {"model_escalation","model_provider_fallback","model_provider_retry","pure_discovery_cache",
                         "memory_retrieval","history_retrieval","history_candidates_scanned","history_candidates_unavailable",
                         "native_input_validation","native_context_read","native_chats_search",
                         "history_coverage_truncated","history_context_exposure","mcp_describe","mcp_invoke","mcp_discovery",
                         "computer_admission","computer_readiness","computer_allocate","computer_execute","computer_cleanup","computer_cancel",
                         "computer_warm_claim","memory_context_exposure","attachment_context_exposure","semantic_memory_retrieval","tool_dispatch",
                         "research_search","research_source_read","research_evidence_persist","research_answer_review_persist","graph_node","retrieval"}:
            return
        if outcome not in {"attempted","returned","failed","cancelled","denied","unknown","retained","confirmed","unconfirmed","approval_required"}:
            return
        import math
        duration=duration_ms if type(duration_ms) in (int,float) and math.isfinite(duration_ms) and 0<=duration_ms<=1e9 else None
        count=result_count if type(result_count) is int and 0<=result_count<=100000 else None
        import re
        key=connection_key if stage in {"mcp_describe","mcp_invoke"} and isinstance(connection_key,str) and re.fullmatch(r"[0-9a-f]{64}",connection_key) else None
        scored=score_count if stage=="semantic_memory_retrieval" and type(score_count) is int and 0<=score_count<=100000 else None
        score=mean_score if stage=="semantic_memory_retrieval" and type(mean_score) in (float,int) and math.isfinite(mean_score) and -1e6<=mean_score<=1e6 else None
        safe_native={key:value for key,value in (validation_metadata if isinstance(validation_metadata,dict) else {}).items()
            if stage in {"native_input_validation","native_context_read","native_chats_search","history_retrieval"}
            and key in {"validation_field","validation_rule","validation_phase","context_section"}
            and isinstance(value,str) and value in _FIXED_FIELDS[key]}
        safe_computer=computer_receipt_metadata(computer_receipt) if stage in COMPUTER_RECEIPT_STAGES else {}
        with self._lock:
            self._boundary_sequence+=1
            if len(self._boundaries)>=128:
                self._boundary_omitted+=1
                failures={"failed","cancelled","denied","unknown","unconfirmed"}
                replace=next((i for i,b in enumerate(self._boundaries) if b["outcome"] not in failures),None)
                if outcome not in failures or replace is None:return
                self._boundaries.pop(replace)
            self._boundaries.append({"sequence":self._boundary_sequence,"stage":stage,"outcome":outcome,
                "offset_ms":round(max(0,self._clock()-self._origin)/1_000_000,3),
                "duration_ms":round(duration,3) if duration is not None else None,"result_count":count,"connection_key":key,
                "score_count":scored,"mean_backend_score":round(score,6) if score is not None else None,
                "operation_id":valid_operation(operation_id) or current_operation_id(),
                "error_code":error_code if isinstance(error_code,str) and error_code in _DIAGNOSTIC_CODES else None,
                "resource_id":resource_id if isinstance(resource_id,str) and re.fullmatch(r"[0-9a-f]{32}",resource_id) else None,
                **safe_native,**safe_computer})
        if stage=="computer_readiness" or (stage=="computer_admission" and outcome=="denied"):
            effect_certainty="not_dispatched"
        self.trace_record(stage,outcome,operation_id=operation_id,parent_operation_id=trace_parent,
                          tool_name=trace_tool,duration_ms=duration,
                          reason_code=error_code,exception_kind=exception_kind,
                          effect_certainty=effect_certainty,metadata={"result_count":count,**safe_native,**safe_computer})

    def record_computer_receipt(self,stage,outcome,receipt,**kwargs):
        self.record_boundary(stage,outcome,computer_receipt=receipt,**kwargs)

    def record_retry(self,operation_id,attempt,outcome,reason_code,effect_certainty):
        import re
        if not isinstance(operation_id,str) or not re.fullmatch(r"[0-9a-f]{32}",operation_id):
            return
        if type(attempt) is not int or not 2<=attempt<=4 or outcome not in {"attempted","returned","failed","cancelled","unconfirmed"}:
            return
        if reason_code not in {"output_limit","invalid_arguments","agent_tool_batch_rejected","provider_unavailable"}:
            return
        with self._lock:
            if len(self._retry_history)>=128:
                return
            self._retry_history.append({"sequence":len(self._retry_history)+1,
                "operation_id":operation_id,"attempt":attempt,"parent_attempt":attempt-1,
                "kind":"retry","outcome":outcome,"reason_code":reason_code,
                "offset_ms":int(max(0,self._clock()-self._origin)/1_000_000),
                "backoff_ms":0 if outcome=="attempted" else None,
                "effect_certainty":effect_certainty if effect_certainty in {"not_dispatched","unknown"} else "unknown"})
        self.trace_record("retry",outcome,operation_id=operation_id,reason_code=reason_code,
                          effect_certainty="receipt_observed" if outcome=="returned" else effect_certainty,
                          metadata={"attempt":attempt,"parent_attempt":attempt-1})

    def record_route(self,route):
        tier=getattr(route,"tier",None)
        reason=getattr(route,"reason",None)
        tiers={"default","fast","reasoning","authoring"}
        reasons={"routing_disabled","explicit_artifact_requirements","complex_or_recovery",
                 "reasoning_unavailable","simple_conversation","conservative_default","reviewed_benchmark_profile"}
        with self._lock:
            self._routing={"tier":tier if tier in tiers else "default",
                           "reason":reason if reason in reasons else "not_recorded"}

    @staticmethod
    def _tool_schema_count(kwargs):
        # Missing invocation metadata is unknown, not zero tools.
        params=kwargs.get("invocation_params")
        if not isinstance(params,dict) or not isinstance(params.get("tools"),list):
            return None
        return min(len(params["tools"]),100000)

    def _start(self,run_id,kind,family,parent_run_id=None,exposed_count=None,tool_name=None):
        with self._lock:
            if run_id in self._active:
                self._overflow=True
                return
            self._counts[kind+"_started"]+=1
            if len(self._active)>=_MAX_ACTIVE:
                self._overflow=True
                self._omitted_observations+=1
                return
            started=self._clock()
            index=None
            if len(self._observations)<_MAX_OBSERVATIONS:
                index=len(self._observations)
                self._observations.append({
                    "sequence":index+1,"kind":kind,"family":family,"operation_id":current_operation_id() if kind=="model" else None,
                    **({"tool_name":fixed_tool(tool_name)} if kind=="tool" else {}),
                    "started_offset_ms":round(max(0,started-self._origin)/1_000_000,3),
                    "duration_ms":None,"outcome":"unfinished",
                    "exposed_tool_count":exposed_count,"proposed_tool_count":None,
                    "parent_sequence":None,"delegation_sequence":None,"ancestry_observed":False,
                })
            else:
                self._omitted_observations+=1
            self._remember_parent(run_id,parent_run_id,index,kind=="tool" and family=="task")
            self._active[run_id]=(kind,family,started,index)
            if kind=="tool" and self.trace.active:
                self._active_tool_refs[run_id]=self.trace._ref(tool_name,"tool")
        self.trace_record(kind+"_callback","attempted",tool_name=tool_name,
                          callback_id=run_id,parent_callback_id=parent_run_id,
                          use_current_operation=kind=="model",
                          parent_operation_id=current_operation_id() if kind=="tool" else None,
                          metadata={"family":family,"exposed_tool_count":exposed_count})

    def _measure_context(self,run_id,messages,kwargs):
        """Measure serialized callback-visible content, not provider tokens."""
        import json
        if not isinstance(messages,list) or len(messages)!=1 or not isinstance(messages[0],list):
            return
        parts=Counter()
        def size(value):
            return len(json.dumps(value,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf-8"))
        try:
            rows=messages[0]
            latest=max((i for i,m in enumerate(rows) if getattr(m,"type",None)=="human"),default=-1)
            for i,m in enumerate(rows):
                role=getattr(m,"type",None)
                category=("system" if role=="system" else "developer" if role=="developer" else
                    "current_request" if i==latest else
                    "memory" if role=="tool" and getattr(m,"name",None)=="memory_search" else
                    "tool_results" if role=="tool" else "history")
                value=getattr(m,"content",None)
                if isinstance(value,list): category="multimodal"
                parts[category]+=size(value)
                calls=getattr(m,"tool_calls",None)
                if calls: parts["history"]+=size(calls)
            params=kwargs.get("invocation_params")
            if isinstance(params,dict) and isinstance(params.get("tools"),list):
                parts["tool_definitions"]+=size(params["tools"])
            reserve=params.get("max_tokens") if isinstance(params,dict) else None
        except (TypeError,ValueError,OverflowError,UnicodeError,RecursionError):
            return
        with self._lock:
            active=self._active.get(run_id)
            if not active or active[3] is None: return
            for component,amount in sorted(parts.items()):
                if len(self._context_attribution)>=256:
                    self._context_omitted+=1
                    continue
                self._context_attribution.append({"sequence":len(self._context_attribution)+1,
                    "model_call_sequence":active[3]+1,"component":component,
                    "bytes":amount,"measurement":"exact","tokens":None,
                    "reserved_output_tokens":reserve if type(reserve) is int and 0<reserve<=1000000 else None})
        self.trace_record("model_context","returned",callback_id=run_id,
                          metadata={"model_call_sequence":active[3]+1,
                                    **{key+"_bytes":value for key,value in parts.items()}})

    def on_chat_model_start(self,serialized,messages,*,run_id,**kwargs):
        self._start(run_id,"model","model",kwargs.get("parent_run_id"),self._tool_schema_count(kwargs))
        self._measure_context(run_id,messages,kwargs)
        # Count only tool messages from the explicit native memory tool in the
        # actual callback input. Never retain their contents or approximate
        # causal influence. A later model call may see the same message again.
        if isinstance(messages,list) and len(messages)==1 and isinstance(messages[0],list):
            count=sum(1 for m in messages[0] if getattr(m,"type",None)=="tool"
                      and getattr(m,"name",None)=="memory_search")
            if count:
                self.record_boundary("memory_context_exposure","returned",result_count=count)
            history_count=sum(1 for m in messages[0] if getattr(m,"type",None)=="tool"
                              and getattr(m,"name",None)=="user_history_search")
            if history_count:
                self.record_boundary("history_context_exposure","returned",result_count=history_count)

    def on_llm_start(self,serialized,prompts,*,run_id,**kwargs):
        self._start(run_id,"model","model",kwargs.get("parent_run_id"),self._tool_schema_count(kwargs))

    def on_tool_start(self,serialized,input_str,*,run_id,**kwargs):
        name=(serialized or {}).get("name") or kwargs.get("name")
        self._start(run_id,"tool",tool_family(name),kwargs.get("parent_run_id"),tool_name=name)

    def _finish(self,run_id,status,usage=None,proposed_count=None,error_code=None,tool_name=None,call_id=None,exception_kind=None,validation_error=None):
        with self._lock:
            started=self._active.pop(run_id,None)
            if started is None:
                self._overflow=True
                return
            kind,family,start,index=started
            capability_ref=self._active_tool_refs.pop(run_id,None)
            operation=tool_operation_id(call_id) if kind=="tool" else None
            parent=self._relationships.get(run_id,(None,None,False))[0]
            self._counts[kind+"_"+status]+=1
            elapsed=max(0,self._clock()-start)
            self._latencies[kind]+=elapsed
            if index is not None:
                observation=self._observations[index]
                if operation is not None:
                    # Exact returned ToolMessage call ID, not a guessed sequence.
                    observation["operation_id"]=operation
                operation=observation.get("operation_id") or operation
                if kind=="tool":
                    # The start callback identifies the registered callable;
                    # an output caption cannot change its name.
                    tool_name=observation.get("tool_name")
                self._observations[index]["duration_ms"]=round(elapsed/1_000_000,3)
                self._observations[index]["outcome"]=status
                self._observations[index]["proposed_tool_count"]=proposed_count
                if isinstance(error_code,str) and error_code in _DIAGNOSTIC_CODES:
                    self._observations[index]["error_code"]=error_code
            if kind=="tool":
                self._tool_counts[(family,status)]+=1
            elif status=="returned":
                if usage is None:
                    self._missing_usage+=1
                else:
                    self._input_tokens+=usage[0]
                    self._output_tokens+=usage[1]
        validation=native_validation_details(validation_error,tool_name) if validation_error is not None and kind=="tool" else None
        # Only an actual reviewed schema error changes the callback taxonomy.
        if validation and validation["validation_phase"]=="tool_schema":
            self.record_boundary("native_input_validation","failed",operation_id=operation,trace_tool=tool_name,
                error_code="native_tool_schema_invalid",exception_kind=exception_kind,
                effect_certainty="not_dispatched",validation_metadata=validation)
        self.trace_record(kind+"_callback",status,operation_id=operation,tool_name=tool_name,
                          callback_id=run_id,parent_callback_id=parent,capability_ref=capability_ref,
                          use_current_operation=kind=="model",
                          duration_ms=elapsed/1_000_000,reason_code=error_code,
                          exception_kind=exception_kind,metadata={"family":family,
                              "proposed_tool_count":proposed_count,
                              **({"input_tokens":usage[0],"output_tokens":usage[1]} if usage else {}),
                              **(validation or {})},
                          effect_certainty="receipt_observed" if status=="returned" else "unknown")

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
        proposed_count=None
        try:
            if isinstance(response.generations,list) and response.generations and all(len(row)==1 for row in response.generations):
                calls=[getattr(getattr(row[0],"message",None),"tool_calls",None) for row in response.generations]
                if all(isinstance(c,list) for c in calls):
                    proposed_count=min(sum(len(c) for c in calls),100000)
        except (AttributeError,TypeError,IndexError):
            pass
        self._finish(run_id,"returned",usage,proposed_count)

    def on_llm_error(self,error,*,run_id,**kwargs):
        self._finish(run_id,"failed",error_code=safe_exception_code(error),exception_kind=safe_exception_kind(error))

    def on_tool_end(self,output,*,run_id,**kwargs):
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
                    output = messages[0]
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
        validation=None
        if outcome in {"failed","unknown"} and getattr(output,"name",None)=="platform":
            try:
                raw=json.loads(output.content) if isinstance(output.content,str) and len(output.content)<4000 else {}
                if (isinstance(raw,dict) and raw.get("effect_certainty")=="not_dispatched"
                        and raw.get("validation_field") in {"operation","capability","arguments","unknown"}
                        and raw.get("validation_rule") in _FIXED_FIELDS["validation_rule"]):
                    validation=NativeArgumentError("native_tool_schema_invalid",raw["validation_field"],raw["validation_rule"],"Native platform validation failed",phase=raw.get("validation_phase","handler"))
            except (ValueError,TypeError,AttributeError):pass
        self._finish(run_id,outcome,error_code=safe_tool_error_code(output) if outcome in {"failed","unknown"} else None,
                     tool_name=getattr(output,"name",None),call_id=getattr(output,"tool_call_id",None),validation_error=validation)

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

    def answer_source_evidence(self, answer):
        """Match only answer-visible HTTPS URLs against observed tool receipts.

        No source contents or newly discovered URLs leave telemetry. A direct
        read or search result is evidence of retrieval, not claim accuracy.
        """
        import re
        result = {}
        urls = re.findall(r"""https://[^\s<>\x60"']{1,1024}""", answer[:16000])[:60]
        with self._lock:
            for url in urls:
                # Markdown destinations can end with closing parentheses and
                # ordinary punctuation. Try exact text before bounded trimming.
                for _ in range(12):
                    digest = sha256(url.encode()).digest()
                    kind = ("direct_read" if digest in self._direct_sources else
                            "search_result" if digest in self._snippet_sources else None)
                    if kind:
                        result[digest.hex()] = kind
                        break
                    if not url or url[-1] not in ".,;:!?)]":
                        break
                    url = url[:-1]
                if len(result) >= 20:
                    break
        return result

    def research_evidence(self):
        with self._lock:
            return {"snippet_sources":len(self._snippet_sources),
                    "direct_sources":len(self._direct_sources),
                    "unique_sources":len(self._snippet_sources | self._direct_sources),
                    "semantic_claims_verified":False}

    def on_tool_error(self,error,*,run_id,**kwargs):
        self._finish(run_id,"failed",error_code=safe_exception_code(error),exception_kind=safe_exception_kind(error),validation_error=error)

    def journal_observations(self):
        # Only fixed callback fields, no ancestry IDs or content. The writer
        # snapshots under the same lock as callbacks, then releases it before I/O.
        with self._lock:
            fields=("sequence","kind","family","started_offset_ms","duration_ms","outcome")
            return ([{key:entry[key] for key in fields} for entry in self._observations],
                    self._omitted_observations)

    def snapshot(self,*,status,termination_reason=None):
        with self._lock:
            incomplete=bool(self._active) or self._overflow
            counts={k:self._counts.get(k,0) for k in (
                "model_started","model_returned","model_failed","tool_started",
                "tool_returned","tool_failed","tool_unknown","tool_approval_required")}
            observations=[dict(event) for event in self._observations]
            for parent,index,is_task in self._relationships.values():
                if index is not None:
                    p,d,known=self._ancestry(parent)
                    observations[index].update(parent_sequence=p,delegation_sequence=d,
                                               ancestry_observed=known)
            details=[]
            for event in observations:
                if event.get("outcome") not in ("failed","unknown") or event.get("kind")!="tool": continue
                family=event.get("family","other")
                category=("computer" if family=="computer_capability" else "mcp" if family=="mcp_capability" or family in ("invoke_tool","prepare_mcp_action","describe_mcp_action") else "native" if family in ("platform","ls","glob","grep","read_file","write_file","edit_file","web_search","web_fetch","artifact_capability") else "other")
                details.append({"sequence":len(details)+1,"call_sequence":event["sequence"],
                    "operation_id":event.get("operation_id"),"stage":"admission" if event.get("error_code") in {"filesystem_namespace_mismatch","strategy_change_required"} else "execution","tool_family":category,"reason_code":event.get("error_code","other"),
                    "effect_certainty":"not_dispatched" if event.get("error_code") in {"filesystem_namespace_mismatch","strategy_change_required"} else "unknown"})
            for boundary in self._boundaries:
                if boundary["outcome"] not in ("failed","denied","unconfirmed","cancelled","unknown"):
                    continue
                stage=boundary["stage"]
                family="computer" if stage.startswith("computer_") else "mcp" if stage.startswith("mcp_") else "native" if stage.startswith(("research_","history_","native_")) or stage in {"memory_retrieval","semantic_memory_retrieval"} else "other"
                details.append({"sequence":len(details)+1,"call_sequence":None,
                    "operation_id":boundary.get("operation_id"),"tool_family":family,
                    "stage":"admission" if stage in {"computer_admission","computer_readiness","native_input_validation"} else "cleanup" if stage in {"computer_cleanup","computer_cancel"} else "execution",
                    "reason_code":boundary.get("error_code") or "other",
                    "effect_certainty":"not_dispatched" if stage in {"computer_readiness","native_input_validation"} or (stage=="computer_admission" and boundary["outcome"]=="denied") else "unknown"})
            diagnostics={}
            if self._native_admission:
                diagnostics["native_capability_admission"]=[dict(row) for row in self._native_admission]
                diagnostics["native_capability_admission_omitted"]=self._native_admission_omitted
            if details: diagnostics["tool_failure_details"]=details[:256]
            diagnostics["tool_failure_details_omitted"]=max(0,len(details)-256)
            if self._context_attribution: diagnostics["context_attribution"]=[dict(row) for row in self._context_attribution]
            diagnostics["context_attribution_omitted"]=self._context_omitted
            retry=[{"sequence":i+1,"kind":"retry" if b["stage"]=="model_provider_retry" else "fallback",
                    "outcome":b["outcome"] if b["outcome"] in ("attempted","returned","failed","cancelled","denied","unconfirmed") else "unconfirmed",
                    "offset_ms":int(b["offset_ms"]),"effect_certainty":"unknown"}
                   for i,b in enumerate(self._boundaries) if b["stage"] in ("model_provider_retry","model_provider_fallback")]
            if self._retry_history: diagnostics["retry_history"]=[dict(r) for r in self._retry_history]
            elif retry: diagnostics["retry_history"]=retry
            if termination_reason:
                reasons={"execution_deadline":("deadline_exceeded","harness","tool_execution"),
                    "inference_output_limit_reached":("output_limit","provider","inference"),
                    "inference_tool_batch_rejected":("agent_tool_batch_rejected","provider","inference"),
                    "inference_provider_unavailable":("provider_unavailable","provider","inference"),
                    "inference_invalid_tool_arguments":("invalid_arguments","provider","inference"),
                    "graph_recursion_limit":("graph_recursion_limit","harness",None),
                    "model_call_limit":("model_call_limit","harness","inference"),
                    "tool_call_limit":("tool_call_limit","harness","tool_execution"),
                    "inference_limit_reached":("rate_limited","provider","inference"),
                    "inference_payment_required":("provider_rejected","provider","inference"),
                    "inference_provider_access_denied":("authorization_required","provider","inference"),
                    "inference_request_rejected":("provider_rejected","provider","inference"),
                    "inference_tool_selection_rejected":("policy_denied","provider","inference"),
                    "tool_exposure_limit":("tool_exposure_limit","harness","admission"),
                    "external_approval_required":("approval_required","policy","admission"),
                    "workflow_confirmation_required":("approval_required","policy","admission"),
                    "event_confirmation_required":("approval_required","policy","admission"),
                    "external_connection_required":("connection_required","policy","admission"),
                    "external_outcome_unconfirmed":("effect_unconfirmed","provider","tool_execution"),
                    "computer_execution_unconfirmed":("computer_operation_unconfirmed","harness","tool_execution"),
                    "research_evidence_missing":("missing_receipt","harness","verification"),
                    "artifact_not_delivered":("missing_receipt","harness","verification"),
                    "media_not_delivered":("missing_receipt","harness","verification"),
                    "execution_requirements_unmet":("missing_receipt","harness","verification"),
                    "cancelled":("cancelled","user",None),
                    "artifact_requirements_unmet":("artifact_quality_requirements_unmet","harness","verification")}
                code,source,phase=reasons.get(termination_reason,("other",None,None))
                limit={"execution_deadline":"deadline_ms","graph_recursion_limit":"recursion",
                    "model_call_limit":"model_calls","tool_call_limit":"tool_calls",
                    "inference_output_limit_reached":"output_tokens"}.get(termination_reason)
                configured=self._execution_limits.get(limit)
                consumed=None
                if limit=="deadline_ms" and self._execution_started is not None:
                    consumed=int(max(0,self._clock()-self._execution_started)/1_000_000)
                if limit=="output_tokens" and self._context_attribution:
                    configured=self._context_attribution[-1].get("reserved_output_tokens")
                # Only attribute a terminating limit when one producer reported it.
                matching_hits=[h for h in self._limit_hits if h["terminating"] and
                    (termination_reason=="model_call_limit" and h["metric"]=="model_calls" or
                     termination_reason=="tool_call_limit" and h["metric"]!="model_calls")]
                if len(matching_hits)==1:
                    configured=matching_hits[0]["configured"];consumed=matching_hits[0]["consumed"]
                diagnostics["termination_details"]=[{"sequence":1,"reason_code":code,"source":source,"phase":phase,
                    "limit":limit,"configured":configured,"consumed":consumed,
                    "outstanding_calls":len(self._active),"effect_certainty":"unknown"}]
            if self._execution_limits:diagnostics["configured_execution_limits"]=dict(self._execution_limits)
            if self._scoped_limits:diagnostics["configured_scoped_limits"]={k:dict(v) for k,v in self._scoped_limits.items()}
            if self._scoped_consumption:diagnostics["observed_scoped_consumption"]={k:dict(v) for k,v in self._scoped_consumption.items()}
            if self._limit_hits:diagnostics["observed_limit_hits"]=[dict(hit) for hit in self._limit_hits]
            if self._invocation_limits:diagnostics["observed_invocation_limits"]=[dict(row) for row in self._invocation_limits.values()]
            diagnostics["observed_invocation_limits_omitted"]=self._invocation_limit_omitted
            import os,re
            sha=os.getenv("RAILWAY_GIT_COMMIT_SHA","")
            if re.fullmatch(r"[a-f0-9]{40}",sha):
                diagnostics["deployed_revisions"]=[{"sequence":1,"service":"api","commit_sha":sha}]
            return {
                **diagnostics,
                "status":status if status in {"completed","incomplete","failed","cancelled"} else "unknown",
                "termination_reason":termination_reason if termination_reason in _REASONS else
                    ("other" if termination_reason is not None else None),
                "elapsed_ms":round(max(0,self._clock()-self._origin)/1_000_000,3),
                **counts,"unfinished_callbacks":len(self._active),
                "callback_observation_complete":not incomplete,
                "call_observations":observations,
                "relationship_tracking_complete":not self._relationship_overflow and all(e["ancestry_observed"] for e in observations),
                "selection_events":[dict(event) for event in self._selection_events],
                "selection_events_omitted":self._selection_omitted,
                "initial_route":dict(self._routing) if self._routing else None,
                "boundary_events":[dict(event) for event in self._boundaries],
                "boundary_events_omitted":self._boundary_omitted,
                "call_observations_omitted":self._omitted_observations,
                "call_observations_limit":_MAX_OBSERVATIONS,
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
