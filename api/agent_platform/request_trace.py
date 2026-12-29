"""Small privacy-minimal semantic event collector; never execution authority.

Only server-owned stage and tool labels, numeric metadata, opaque callback
references, and actual valid OpenTelemetry context are retained. The existing
execution journal batches immutable observations; no network exporter here.
"""
from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
import re
from threading import Lock
from time import monotonic_ns
from uuid import UUID, uuid4

TRACE_LIMIT = 384
trace_context = ContextVar("dz_request_trace", default=None)
_STAGES = frozenset({
    "api_ingress","request_parsed","request_authentication","request_preflight",
    "request_ledger_reservation","journal_initialization","response_ready",
    "request_admission","representation_prepared","capability_admission","tool_selection","title_generation",
    "model_context","model_callback","model_wire_preflight","tool_callback","tool_dispatch",
    "retry","objective_outcome","ledger_persistence","scope_final",
    "model_escalation","model_provider_fallback","model_provider_retry","pure_discovery_cache",
    "memory_retrieval","history_retrieval","history_candidates_scanned","history_candidates_unavailable",
    "native_input_validation","native_context_read","native_chats_search",
    "history_coverage_truncated","history_context_exposure","mcp_describe","mcp_invoke","mcp_discovery","computer_admission",
    "computer_readiness","computer_allocate","computer_execute","computer_cleanup","computer_cancel",
    "computer_warm_claim","memory_context_exposure","attachment_context_exposure",
    "semantic_memory_retrieval","research_search","research_source_read","research_evidence_persist",
    "research_answer_review_persist","graph_node","retrieval",
    *("workflow."+name for name in ("route_entered","schema_validated","observer_returned",
        "handler_entered","authority_verified","dag_readiness_verified","plan_validated",
        "draft_prepared","draft_persisted","handler_returned","discovery_entered",
        "discovery_candidates_bound","discovery_candidates_merged","discovery_returned")),
})
_OUTCOMES = frozenset({"attempted","returned","failed","cancelled","denied","unknown",
                       "approval_required","unconfirmed","retained","confirmed","not_requested",
                       "admitted","excluded","unavailable"})
_CERTAINTY = frozenset({"unknown","not_dispatched","receipt_observed","not_applicable"})
_HEX = re.compile(r"^[0-9a-f]{32}$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_FIXED_TOOLS = frozenset({
    "platform","workflow","describe_workflow_engine","mcp","ls","read_file","write_file","edit_file","glob","grep","write_todos","task","eval",
    "web_search","web_fetch","inspect_attachment","memory_search","user_history_search","user_chats_search","user_context_get","user_chat_rename",
    "workflow_state_count","discover_workflow_tools","discover_events","schedule_workflow",
    "schedule_cron_workflow","prepare_event_workflow","confirm_workflow","confirm_cron_workflow",
    "confirm_event_workflow","inspect_workflow","stop_workflow","inspect_cron_workflow",
    "stop_cron_workflow","run_cron_workflow","inspect_event_workflow","stop_event_workflow",
    "search_apps","search_tools","describe_tool","invoke_tool","describe_mcp_action","prepare_mcp_action",
    "discover_mcp_actions","get_mcp_action_status","invoke_workflow_mcp_action",
    "invoke_workflow_mcp_artifact_action","computer_python","computer_shell","computer_cancel_shell","computer_read_file",
    "computer_write_file","computer_list_files","computer_search_files","computer_import_attachment",
    "computer_publish_file","computer_inspect_attachment","computer_read_pdf_page","computer_probe_media",
    "computer_mux_media","computer_compose_storyboard","computer_render_office_page",
    "create_text_artifact","create_document_artifact","create_document_from_workspace",
    "create_spreadsheet_artifact","inspect_workspace_document","shared_application_get",
    "shared_applications_list","shared_application_update","workspace_values_get","workspace_values_update",
    "workspace_layout_get","workspace_layout_update","appearance_get","appearance_update",
    "surface_web_describe","surface_android_describe","generate_image","generate_speech",
    "inspect_image","transcribe_audio","workflow_clock","workflow_value","workflow_compare",
    "workflow_sum","workflow_assert","workflow_table","workflow_dataset","verify_source_excerpt",
    "verify_artifact_consistency","record_generated_artifact_review",
})
_NUMERIC_FIELDS = frozenset({"message_bytes","attachment_count","model_call_sequence","exposed_tool_count",
    "proposed_tool_count","schema_bytes","schema_count","instruction_bytes","user_bytes","assistant_bytes",
    "tool_result_bytes","wire_bytes","input_tokens","output_tokens","attempt","parent_attempt",
    "available","requested","exposed","capacity","result_count","omitted","system_bytes",
    "developer_bytes","history_bytes","memory_bytes","current_request_bytes","multimodal_bytes",
    "tool_results_bytes","tool_definitions_bytes"})
_COMPUTER_NUMBERS = frozenset({"stdout_bytes","stderr_bytes","stdout_omitted_bytes","stderr_omitted_bytes","output_budget_bytes","process_duration_ms","exit_status","termination_signal","launch_errno","diagnostic_files_checked","diagnostic_files_skipped"})
_COMPUTER_BOOLEANS = frozenset({"stdout_truncated","stderr_truncated","output_limit_exceeded","timed_out","diagnostics_complete","cancel_requested","cancel_confirmed","cancelled","cleanup_confirmed"})
_COMPUTER_EVIDENCE = frozenset({"supervisor_output_budget","supervisor_deadline","observed_signal","shell_signal_hint","output_hint","launch_errno","supervisor_cancel"})
_COMPUTER_CANCEL_STATES = frozenset({"cancelled","already_completed","not_active","unconfirmed"})
COMPUTER_RECEIPT_STAGES = frozenset({"computer_execute","computer_cancel"})
_BOOLEAN_FIELDS = frozenset({"objective_verified","persisted","schema_fingerprint_available"})
_FIXED_FIELDS = {
    "validation_field": {"query","limit","section","operation","capability","arguments","unknown"},
    "validation_rule": {"missing","wrong_type","empty","too_long","out_of_range","unsupported","extra_field","invalid_shape"},
    "validation_phase": {"tool_schema","handler"},
    "context_section": {"profile","session","apps","appearance","memory","project","project_attention"},
    "modality": {"text","voice"},
    "family": {"model","platform","workflow","user_history_search","user_chats_search","computer_capability","mcp_capability","artifact_capability","other",
        "memory","history","genui","shared_app","media_image","media_vision","media_speech",
        "media_transcription","appearance","workspace"},
    "status": {"completed","incomplete","blocked","uncertain","cancelled","failed","scope_returned",
        "scope_raised","scope_cancelled","scope_ended_unconfirmed","phase_committed","phase_stopped"},
    "action": {"catalog","selection_accepted","selection_unknown","selection_over_capacity","selection_out_of_bounds",
               "exposure_all","exposure_selected","exposure_reset","core_over_limit"},
    "admission_reason": {"explicit_request","relevant_context","consent_denied","scope_denied",
        "platform_unavailable","surface_unsupported","feature_disabled","not_relevant","not_ready",
        "reduced_profile","missing_binding","other"},
}


# These codes and fields are authored by the native schema/handlers, never
# copied from an exception string, input value, provider or model payload.
_NATIVE_ARGUMENT_CODES=frozenset({"native_history_query_invalid","native_history_limit_invalid",
    "native_chat_query_invalid","native_chat_limit_invalid","native_context_section_invalid","native_tool_schema_invalid"})
_NATIVE_STATE_CODES=frozenset({"native_history_not_ready","native_history_consent_disabled",
    "native_context_not_ready","native_history_no_matches","native_file_not_found","native_file_ambiguous","native_file_unsupported"})
_NATIVE_VALIDATION_TOOLS={
    "user_history_search": {"query","limit"},
    "user_chats_search": {"query","limit"},
    "user_context_get": {"section"},
    "memory_search": {"query","limit"},
    "platform": {"operation","capability","arguments"},
}

class NativeArgumentError(ValueError):
    """Fixed source-level validation receipt; the public message stays generic."""
    def __init__(self, code, field, rule, message, *, phase="handler"):
        super().__init__(message)
        self.code=code if code in _NATIVE_ARGUMENT_CODES else "native_tool_schema_invalid"
        self.field=field if field in _FIXED_FIELDS["validation_field"] else "unknown"
        self.rule=rule if rule in _FIXED_FIELDS["validation_rule"] else "invalid_shape"
        self.phase=phase if phase in _FIXED_FIELDS["validation_phase"] else "handler"

def native_validation_details(error,tool_name):
    if tool_name not in _NATIVE_VALIDATION_TOOLS:
        return None
    if isinstance(error,NativeArgumentError):
        return {"validation_field":error.field if error.field in _NATIVE_VALIDATION_TOOLS[tool_name] else "unknown",
                "validation_rule":error.rule,"validation_phase":error.phase}
    # Pydantic location keys can be arbitrary input. Only the exact top-level
    # fields of reviewed native tools may cross this telemetry boundary.
    from pydantic import ValidationError
    if not isinstance(error,ValidationError):
        return None
    try:
        errors=error.errors(include_input=False,include_context=False,include_url=False)
        first=errors[0] if errors else {}
        loc=first.get("loc",())
        field=loc[0] if len(loc)==1 and isinstance(loc[0],str) and loc[0] in _NATIVE_VALIDATION_TOOLS[tool_name] else "unknown"
        kind=first.get("type")
        rule={"missing":"missing","string_type":"wrong_type","int_type":"wrong_type",
            "int_parsing":"wrong_type","string_too_short":"empty","string_too_long":"too_long",
            "greater_than":"out_of_range","less_than":"out_of_range","greater_than_equal":"out_of_range",
            "less_than_equal":"out_of_range","literal_error":"unsupported","extra_forbidden":"extra_field"}.get(kind,"invalid_shape")
        return {"validation_field":field,"validation_rule":rule,"validation_phase":"tool_schema"}
    except Exception:
        return {"validation_field":"unknown","validation_rule":"invalid_shape","validation_phase":"tool_schema"}


def enabled():
    return os.getenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED") == "1"


def fixed_tool(name):
    return name if isinstance(name,str) and name in _FIXED_TOOLS else None


def valid_operation(value):
    return value if isinstance(value,str) and _HEX.fullmatch(value) and value!="0"*32 else None


def _span_refs():
    try:
        from opentelemetry import trace
        ctx = trace.get_current_span().get_span_context()
        if ctx.is_valid:
            return f"{ctx.trace_id:032x}",f"{ctx.span_id:016x}"
    except Exception:
        pass
    return None,None


def schema_shape_fingerprint(tools):
    """Fingerprint a redacted structural inventory, not an exact schema contract.

    No property names, descriptions, defaults, enum/const values or arguments
    are retained or hashed. Limit traversal and input to avoid telemetry cost.
    """
    if not isinstance(tools,list) or len(tools)>128:
        return None
    budget=512
    types={"object","array","string","integer","number","boolean","null"}
    def shape(value,depth=0):
        nonlocal budget
        budget-=1
        if budget<0 or depth>6 or not isinstance(value,dict):
            return None
        kind=value.get("type")
        props=value.get("properties")
        children=[shape(item,depth+1) for item in props.values()] if isinstance(props,dict) and len(props)<=64 else []
        if budget<0:
            return None
        items=shape(value["items"],depth+1) if isinstance(value.get("items"),dict) else None
        return [kind if isinstance(kind,str) and kind in types else None,
                sorted(children,key=lambda x:json.dumps(x,sort_keys=True)),
                len(value["required"]) if isinstance(value.get("required"),list) else 0,
                items]
    inventory=[]
    for item in tools:
        func=item.get("function") if isinstance(item,dict) else None
        if not isinstance(func,dict):
            return None
        inventory.append(shape(func.get("parameters")))
        if budget<0:return None
    return sha256(json.dumps(inventory,separators=(",",":"),sort_keys=True).encode()).hexdigest()


class TraceEvents:
    def __init__(self, *, clock=monotonic_ns, active=None):
        self.active=enabled() if active is None else bool(active)
        self.clock=clock
        self.started=clock()
        self._rows=[]
        self._omitted=0
        self._lock=Lock()
        self._salt=uuid4().bytes
        self._scope_trace_id=None

    def _ref(self, value, kind):
        if isinstance(value,UUID):
            value=str(value)
        if not isinstance(value,str) or not 1<=len(value)<=512:
            return None
        return sha256(self._salt+kind.encode()+b"\0"+value.encode("utf-8","replace")).hexdigest()[:32]

    def record(self,stage,outcome,*,operation_id=None,parent_operation_id=None,tool_name=None,
               callback_id=None,parent_callback_id=None,capability_ref=None,use_current_operation=True,duration_ms=None,reason_code=None,
               exception_kind=None,effect_certainty="unknown",metadata=None):
        if not self.active or stage not in _STAGES or outcome not in _OUTCOMES:
            return
        from .inference_telemetry import current_operation_id
        from .run_telemetry import _DIAGNOSTIC_CODES, _GRAPH_EXCEPTION_KIND
        import math
        safe={}
        if isinstance(metadata,dict):
            for key,value in metadata.items():
                if key in _NUMERIC_FIELDS and type(value) is int and 0<=value<=1_000_000_000:
                    safe[key]=value
                elif key in _BOOLEAN_FIELDS and type(value) is bool:
                    safe[key]=value
                elif key in _FIXED_FIELDS and isinstance(value,str) and value in _FIXED_FIELDS[key]:
                    safe[key]=value
                elif stage in COMPUTER_RECEIPT_STAGES and key in _COMPUTER_NUMBERS and type(value) is int and 0<=value<=1_000_000_000:
                    safe[key]=value
                elif stage in COMPUTER_RECEIPT_STAGES and key in _COMPUTER_BOOLEANS and type(value) is bool:
                    safe[key]=value
                elif stage=="computer_cancel" and key=="cancellation_state" and isinstance(value,str) and value in _COMPUTER_CANCEL_STATES:
                    safe[key]=value
                elif stage in COMPUTER_RECEIPT_STAGES and key=="failure_evidence" and isinstance(value,str) and value in _COMPUTER_EVIDENCE:
                    safe[key]=value
                elif stage in COMPUTER_RECEIPT_STAGES and key=="computer_execution_ref" and isinstance(value,str) and _HEX.fullmatch(value):
                    safe[key]=value
                elif key=="schema_shape_sha256" and isinstance(value,str) and _DIGEST.fullmatch(value):
                    safe[key]=value
        trace_id,span_id=_span_refs()
        ident=valid_operation(operation_id) or (current_operation_id() if use_current_operation else None)
        parent=valid_operation(parent_operation_id)
        elapsed=duration_ms if type(duration_ms) in (int,float) and math.isfinite(duration_ms) and 0<=duration_ms<=1e9 else None
        with self._lock:
            if trace_id is not None and self._scope_trace_id is None:
                self._scope_trace_id=trace_id
            # Reserve one event for terminal settlement. Report omissions.
            if len(self._rows)>=(TRACE_LIMIT if stage=="scope_final" else TRACE_LIMIT-1):
                self._omitted+=1
                return
            if stage=="scope_final":
                safe["omitted"]=self._omitted
            self._rows.append({"event_id":uuid4(),"ordinal":len(self._rows)+1,
                "stage":stage,"outcome":outcome,"operation_id":ident,
                "parent_operation_id":parent if parent!=ident else None,
                "trace_id":trace_id or self._scope_trace_id,"span_id":span_id,
                "tool_name":fixed_tool(tool_name),
                "capability_ref":valid_operation(capability_ref) or (self._ref(tool_name,"tool") if isinstance(tool_name,str) else None),
                "callback_ref":self._ref(callback_id,"callback"),
                "parent_callback_ref":self._ref(parent_callback_id,"callback"),
                "offset_ms":round(max(0,self.clock()-self.started)/1_000_000,3),
                "duration_ms":round(elapsed,3) if elapsed is not None else None,
                "reason_code":reason_code if isinstance(reason_code,str) and reason_code in _DIAGNOSTIC_CODES else None,
                "exception_kind":exception_kind if isinstance(exception_kind,str) and exception_kind in _GRAPH_EXCEPTION_KIND.values() else None,
                "effect_certainty":effect_certainty if effect_certainty in _CERTAINTY else "unknown",
                "metadata":safe,"observed_at":datetime.now(timezone.utc)})

    def lifecycle(self, stage, outcome="returned", *, started=None, **kwargs):
        """Record a server-side checkpoint without affecting request handling."""
        try:
            duration = (self.clock()-started)/1_000_000 if started is not None else None
            self.record(stage,outcome,duration_ms=duration,use_current_operation=False,**kwargs)
        except Exception:
            pass

    def rows(self):
        with self._lock:
            return [dict(row,metadata=dict(row["metadata"])) for row in self._rows]


def trace_event(stage,outcome,**kwargs):
    """Observation only: instrumentation errors cannot affect execution."""
    collector=trace_context.get()
    if collector is not None:
        try:collector.record(stage,outcome,**kwargs)
        except Exception:pass
