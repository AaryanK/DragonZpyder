"""Reviewed deterministic tool chains for the canonical Hatchet workflow.

Plans are data, not executable interpolation. The trusted phase binds existing
tools. No model call is needed to execute a chain, and uncertain effects are
never automatically replayed.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import math
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from .capability_hub import (CapabilityHubError, WorkflowContract,
                             collect_authorized_tools, resolve_workflow_bindings)

# Output contracts and permitted data bindings are reviewed explicitly.
CONTRACTS = {
    "workflow_clock": ("Actual UTC timestamp: utc", "pure", ()),
    "workflow_value": ("value (JSON data)", "pure", ("value",)),
    "workflow_json": ("Bounded JSON text serialization", "pure", ("value",)),
    "workflow_arithmetic": ("Numeric calculation", "pure", ("left","right")),
    "workflow_json_parse": ("Validated JSON value from bounded text", "pure", ("text",)),
    "workflow_inference": ("Metered single model response; no model tools", "inference", ("data",)),
    "workflow_platform_read": ("Versioned reviewed native platform read", "read", ()),
    "workflow_platform_write": ("Versioned reviewed native write and committed receipt", "write", ()),
    "workflow_compare": ("value (boolean)", "pure", ("left", "right")),
    "workflow_sum": ("value (numeric sum)", "pure", ("values",)),
    "workflow_assert": ("value=true; rejects false", "pure", ("condition",)),
    "workflow_table": ("Validated shared application table from selected JSON records", "pure", ("records",)),
    "workflow_dataset": ("Exact ordered typed worksheet values from uniquely labelled structured records", "pure", ("records",)),
    "web_search": ("Search report: results, source_reads, sources_read", "read", ("query",)),
    "web_fetch": ("Granted source read: url, text, ok, digest when present", "read", ("url",)),
    "inspect_attachment": ("Selected file metadata and text chunk, next_offset", "read", ("file_id", "offset")),
    "create_text_artifact": ("Verified artifact metadata: id, filename, sha256, size", "publish", ("content",)),
    "create_document_artifact": ("Verified artifact metadata and structural quality evidence", "publish", ()),
    "create_spreadsheet_artifact": ("Verified workbook metadata and quality evidence", "publish", ("rows", "expected_values")),
    "computer_write_file": ("Isolated workspace operation receipt", "computer", ("content",)),
    "computer_read_file": ("Bounded isolated file content receipt", "computer", ()),
    "computer_list_files": ("Bounded directory listing receipt", "computer", ()),
    "computer_search_files": ("Bounded isolated search receipt", "computer", ("query",)),
    "computer_python": ("Isolated execution receipt: ok, exit_code, stdout/stderr", "computer", ()),
    "computer_shell": ("Isolated command execution receipt", "computer", ()),
    "computer_import_attachment": ("Verified selected attachment import receipt", "computer", ("file_id",)),
    "computer_inspect_attachment": ("Bounded extraction with attachment identity", "computer", ("file_id", "unit", "offset")),
    "computer_read_pdf_page": ("Selected page preview and bounded OCR evidence", "computer", ("file_id", "page", "offset")),
    "computer_publish_file": ("Verified published artifact metadata", "publish", ()),
    "computer_probe_media": ("Actual media stream types, codecs and durations", "computer", ("path",)),
    "computer_mux_media": ("Validated new audiovisual MP4; no semantic approval", "computer", ("video","audio","output")),
    "computer_compose_storyboard": ("Narration-timed storyboard MP4 and verified scene timeline", "computer", ("scenes","output")),
}
MAX_RESULT_BYTES = 64000

# The addressable step result is an executor envelope, not the raw tool output.
# Unknown provider payloads stay open rather than inventing output schemas.
PURE_RESULT_PROPERTIES = {
    "workflow_state_count": {"resource": {"type": "string"}, "count": {"type": "integer"}},
    "workflow_clock": {"utc": {"type": "string"}},
    "workflow_value": {"value": {}},
    "workflow_json": {"value": {"type": "string"}},
    "workflow_arithmetic": {"value": {"type": "number"}},
    "workflow_json_parse": {"value": {}},
    "workflow_inference": {"value": {"type":"string"}},
    "workflow_compare": {"value": {"type": "boolean"}},
    "workflow_sum": {"value": {"type": "number"}},
    "workflow_assert": {"value": {"type": "boolean", "const": True}},
    "workflow_table": {"data": {}},
    "workflow_dataset": {"values": {"type": "array", "items": {"type": "string"}}},
}
STEP_ENVELOPE_FIELDS = frozenset({"ok", "result", "skipped", "error"})
REFERENCE_HELP = (
    'Step paths address the execution envelope: {"ok":true,"result":<tool output>}. '
    'Use ["result","value"] for workflow_value, workflow_sum, workflow_compare '
    'and workflow_assert; ["ok"] checks success. Skipped steps have '
    '{"ok":false,"skipped":true}; known continued failures have '
    '{"ok":false,"error":"tool_failed"}. Guard conditional references.'
)


def step_output_schema(tool_name):
    properties = PURE_RESULT_PROPERTIES.get(tool_name)
    raw = {"type": "object"} if properties is None else {
        "type": "object", "properties": properties,
        "required": list(properties), "additionalProperties": False,
    }
    return {"oneOf": [
        {"type": "object", "properties": {"ok": {"const": True}, "result": raw},
         "required": ["ok", "result"], "additionalProperties": False},
        {"type": "object", "properties": {"ok": {"const": False}, "skipped": {"const": True}},
         "required": ["ok", "skipped"], "additionalProperties": False},
        {"type": "object", "properties": {"ok": {"const": False}, "error": {"type": "string"}},
         "required": ["ok", "error"], "additionalProperties": False},
    ]}


def reference_examples(tool_name):
    paths = {"success": ["ok"], "raw_output": ["result"]}
    for key in PURE_RESULT_PROPERTIES.get(tool_name, {}):
        paths[key] = ["result", key]
    return paths

class ChainRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(pattern=r"^(?:origin|phase:[a-z][a-z0-9_]{0,39}|[a-z][a-z0-9_]{0,39})$")
    path: list[str | int] = Field(default_factory=list, max_length=12)

class ChainStep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    tool: str = Field(min_length=1, max_length=100)
    arguments: dict[str, Any] = Field(default_factory=dict, max_length=24)
    bindings: dict[str, ChainRef] = Field(default_factory=dict, max_length=24)
    when: ChainRef | None = None
    on_error: Literal["stop", "continue"] = "stop"

class ToolChain(BaseModel):
    model_config = ConfigDict(extra="forbid")
    steps: list[ChainStep] = Field(min_length=1, max_length=12)
    result: ChainRef
    monitor_condition: ChainRef | None = None
    monitor_key: ChainRef | None = None

class ChainRejected(ValueError):
    pass

class ChainFailure(RuntimeError):
    """Known contract failure, not an uncertain external effect."""

    def __init__(self, code, *, step_id=None, tool_name=None):
        super().__init__(code)
        self.step_id = step_id
        self.tool_name = tool_name


class ChainOutcomeUnconfirmed(RuntimeError):
    """A dispatched operation may have taken effect; never replay it."""

    def __init__(self, code, *, step_id, tool_name):
        super().__init__(code)
        self.step_id = step_id
        self.tool_name = tool_name

def packed(value):
    try:
        raw=json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    except (ValueError,TypeError,RecursionError) as exc:
        raise ChainFailure("invalid_chain_result") from exc
    if len(raw.encode("utf-8"))>MAX_RESULT_BYTES:
        raise ChainFailure("chain_result_bound")
    return raw

def validate_step_reference(ref, previous_steps, *, require_boolean=False):
    """Reject provably invalid paths; unknown payloads are checked at runtime."""
    if ref.source not in previous_steps:
        return
    tool_name = previous_steps[ref.source]
    path = ref.path
    if not path:
        if require_boolean:
            raise ChainRejected("chain_condition_not_boolean")
        return
    first = path[0]
    if first not in STEP_ENVELOPE_FIELDS:
        raise ChainRejected("chain_reference_path_invalid")
    if first != "result":
        if len(path) != 1:
            raise ChainRejected("chain_reference_path_invalid")
        if require_boolean and first == "error":
            raise ChainRejected("chain_condition_not_boolean")
        return
    properties = PURE_RESULT_PROPERTIES.get(tool_name)
    if len(path) == 1:
        if require_boolean:
            raise ChainRejected("chain_condition_not_boolean")
        return
    if properties is None:
        return
    if not isinstance(path[1], str) or path[1] not in properties:
        raise ChainRejected("chain_reference_path_invalid")
    kind = properties[path[1]].get("type")
    if kind and len(path) > 2:
        raise ChainRejected("chain_reference_path_invalid")
    if require_boolean and kind and kind != "boolean":
        raise ChainRejected("chain_condition_not_boolean")


def legacy_workflow_contracts():
    return {
        name: WorkflowContract(output, risk, tuple(dynamic),
                               requires_computer=name.startswith("computer_"))
        for name, (output, risk, dynamic) in CONTRACTS.items()
    }


def validate_chain(chain: ToolChain, *, dependencies, allow_computer, available=None, contracts=None):
    if contracts is None:
        from .product_appearance import APPEARANCE_WORKFLOW_CONTRACTS
        from .first_party_chat import WORKSPACE_VALUE_CONTRACTS,WORKSPACE_LAYOUT_CONTRACTS,SHARED_APPLICATION_CONTRACTS
        contracts = {**legacy_workflow_contracts(), **APPEARANCE_WORKFLOW_CONTRACTS, **WORKSPACE_VALUE_CONTRACTS, **WORKSPACE_LAYOUT_CONTRACTS, **SHARED_APPLICATION_CONTRACTS}
    seen={"origin",*("phase:"+name for name in dependencies)}
    previous_steps={}
    condition=chain.monitor_condition
    if condition is not None and condition.source not in {step.id for step in chain.steps}:
        raise ChainRejected("chain_monitor_condition_requires_step")
    if chain.monitor_key is not None and condition is None:
        raise ChainRejected("chain_monitor_key_requires_condition")
    observed=False
    for step in chain.steps:
        if step.id in seen or step.tool not in contracts or (available is not None and step.tool not in available):
            raise ChainRejected("chain_tool_or_id_unavailable")
        contract=contracts[step.tool]
        if condition is not None and not observed:
            if contract.effect not in {"read","pure"} or step.on_error!="stop" or step.when is not None:
                raise ChainRejected("chain_monitor_observation_requires_read_or_pure")
        if contract.requires_computer and not allow_computer:
            raise ChainRejected("chain_computer_not_authorized")
        if set(step.arguments)&set(step.bindings) or not set(step.bindings)<=set(contract.bindable_arguments):
            raise ChainRejected("chain_argument_binding_denied")
        if step.tool=="workflow_dataset":
            try:
                args=step.arguments
                if set(args)-{"records","labels","label_field","value_field","value_kind"} or ("records" not in args and "records" not in step.bindings):
                    raise ValueError("Invalid projection arguments")
                _validate_dataset_projection(args.get("labels"),args.get("label_field"),args.get("value_field"),args.get("value_kind","numeric"))
                if "records" in args:
                    _project_dataset_values(args["records"],args["labels"],args["label_field"],args["value_field"],args.get("value_kind","numeric"))
            except (ValueError,TypeError,KeyError):
                raise ChainRejected("chain_dataset_projection_invalid") from None
        if step.tool=="appearance_update":
            from .product_appearance import AppearancePatch, AppearanceInput
            from pydantic import ValidationError
            try:
                if set(step.arguments)-{"patch","expected_revision"} or "patch" not in step.arguments:
                    raise ValueError("Missing literal patch")
                AppearancePatch.model_validate(step.arguments["patch"])
                revision_ref=step.bindings.get("expected_revision")
                if revision_ref is not None:
                    if previous_steps.get(revision_ref.source) not in {"appearance_get","appearance_update"} or revision_ref.path!=["result","revision"]:
                        raise ValueError("Revision must come from earlier appearance operation")
                else:
                    AppearanceInput.model_validate(step.arguments)
            except (ValidationError,ValueError):
                raise ChainRejected("chain_appearance_patch_invalid") from None
        if step.tool in {"workspace_layout_get","workspace_layout_update"}:
            from .first_party_chat import ConversationLayoutPatch
            try:
                if step.tool=="workspace_layout_get":
                    if step.arguments or step.bindings:
                        raise ValueError("Layout read is conversation-bound")
                else:
                    if "layout" not in step.arguments or set(step.arguments)-{"layout","expected_revision"}:
                        raise ValueError("Layout must be literal")
                    payload=dict(step.arguments)
                    revision_ref=step.bindings.get("expected_revision")
                    if revision_ref is not None:
                        if previous_steps.get(revision_ref.source) not in {"workspace_layout_get","workspace_layout_update"} or revision_ref.path!=["result","revision"]:
                            raise ValueError("Layout revision must be read from same conversation")
                        payload["expected_revision"]=0
                    ConversationLayoutPatch.model_validate(payload)
            except (ValueError,TypeError,KeyError):
                raise ChainRejected("chain_workspace_layout_invalid") from None
        if step.tool in {"workspace_values_get","workspace_values_update"}:
            from .first_party_chat import WorkspaceValuesPatch, _workspace_scalar_values
            from uuid import UUID
            import re
            try:
                target={key:step.arguments[key] for key in ("request_id","path","digest")}
                if str(UUID(target["request_id"]))!=target["request_id"] or not re.fullmatch(r"(?:[0-9]|[1-5][0-9]|6[0-3])(?:\.[0-7]){0,3}",target["path"]) or not re.fullmatch(r"[a-f0-9]{64}",target["digest"]):
                    raise ValueError("Invalid dataset identity")
                if step.tool=="workspace_values_get":
                    if set(step.arguments)!=set(target) or step.bindings:
                        raise ValueError("Dataset identity must be literal")
                else:
                    if set(step.arguments)-set(target)-{"expected_revision","values","value_kind","expected_labels"} or ("values" not in step.arguments and "values" not in step.bindings):
                        raise ValueError("Dataset values are required")
                    value_ref=step.bindings.get("values")
                    if value_ref is not None and (value_ref.source not in previous_steps or not value_ref.path or value_ref.path[0]!="result"):
                        raise ValueError("Dataset values must bind an earlier structured step result")
                    labels=step.arguments.get("expected_labels")
                    if labels is not None:
                        if not isinstance(labels,list) or not 1<=len(labels)<=24 or any(type(label) is not str or not label.strip() or len(label)>120 for label in labels) or len(set(labels))!=len(labels):
                            raise ValueError("Invalid expected dataset labels")
                    if value_ref is not None and previous_steps.get(value_ref.source)=="workflow_dataset":
                        projection=next(p for p in chain.steps if p.id==value_ref.source)
                        if value_ref.path!=["result","values"] or labels!=projection.arguments.get("labels") or step.arguments.get("value_kind","numeric")!=projection.arguments.get("value_kind","numeric"):
                            raise ValueError("Projected values must match literal target labels and kind")
                    revision_ref=step.bindings.get("expected_revision")
                    if revision_ref is not None:
                        prior=next((p for p in chain.steps if p.id==revision_ref.source and p.id in previous_steps),None)
                        if prior is None or prior.tool not in {"workspace_values_get","workspace_values_update"} or revision_ref.path!=["result","revision"] or any(prior.arguments.get(k)!=v for k,v in target.items()):
                            raise ValueError("Revision must refer to the same dataset")
                    payload={k:v for k,v in step.arguments.items() if k not in target and k!="expected_labels"}
                    if revision_ref is not None:
                        payload["expected_revision"]=1
                    if value_ref is not None:
                        payload["values"]=["0"]*(len(labels) if labels is not None else 2)
                    else:
                        payload["values"]=_workspace_scalar_values(payload.get("values"),payload.get("value_kind","numeric"))
                    patch=WorkspaceValuesPatch.model_validate(payload)
                    if labels is not None and len(labels)!=len(patch.values):
                        raise ValueError("Target labels and values must have the same length")
                    if patch.expected_revision==0:
                        raise ValueError("Only an existing saved dataset can be updated")
            except (ValueError,TypeError,KeyError,AttributeError):
                raise ChainRejected("chain_workspace_values_invalid") from None
        if step.tool in {"shared_application_get","shared_application_update"}:
            from uuid import UUID
            from .first_party_chat import SharedApplicationPatch
            try:
                aid=step.arguments["app_id"]
                if str(UUID(aid))!=aid:
                    raise ValueError("Literal application identity required")
                if step.tool=="shared_application_get":
                    if set(step.arguments)!={"app_id"} or step.bindings:
                        raise ValueError("Read identity must be literal")
                else:
                    if set(step.arguments)-{"app_id","expected_revision","data"}:
                        raise ValueError("Invalid application arguments")
                    payload={k:v for k,v in step.arguments.items() if k!="app_id"}
                    revision_ref=step.bindings.get("expected_revision")
                    if revision_ref is not None:
                        prior=next((p for p in chain.steps if p.id==revision_ref.source and p.id in previous_steps),None)
                        if prior is None or prior.tool not in {"shared_application_get","shared_application_update"} or prior.arguments.get("app_id")!=aid or revision_ref.path!=["result","revision"]:
                            raise ValueError("Revision must come from same application")
                        payload["expected_revision"]=1
                    if "data" in step.bindings:
                        value_ref=step.bindings["data"]
                        if value_ref.source not in previous_steps or value_ref.path[0:1]!=["result"]:
                            raise ValueError("Data must come from a previous structured result")
                        payload["data"]={"columns":[{"label":"Value","kind":"text"}],"rows":[["placeholder"]]}
                    SharedApplicationPatch.model_validate(payload)
            except (ValueError,TypeError,KeyError,AttributeError):
                raise ChainRejected("chain_shared_application_invalid") from None
        if step.on_error=="continue" and not contract.can_continue_on_error:
            raise ChainRejected("chain_unsafe_failure_continuation")
        for ref in [*step.bindings.values(),*([step.when] if step.when else [])]:
            if ref.source not in seen:
                raise ChainRejected("chain_reference_not_ready")
            validate_step_reference(ref, previous_steps, require_boolean=ref is step.when)
        seen.add(step.id)
        previous_steps[step.id]=step.tool
        if condition is not None and step.id==condition.source:
            validate_step_reference(condition,previous_steps,require_boolean=True)
            if chain.monitor_key is not None:
                if chain.monitor_key.source not in previous_steps:
                    raise ChainRejected("chain_monitor_key_not_ready")
                validate_step_reference(chain.monitor_key,previous_steps)
            observed=True
    if chain.result.source not in seen:
        raise ChainRejected("chain_result_not_ready")
    validate_step_reference(chain.result, previous_steps)
    try:
        packed(chain.model_dump(mode="json"))
    except ChainFailure as exc:
        raise ChainRejected("chain_plan_bound") from exc

def read_ref(ref: ChainRef, outputs):
    if ref.source not in outputs:
        raise ChainFailure("chain_reference_unavailable")
    value=outputs[ref.source]
    for part in ref.path:
        if isinstance(value,dict) and isinstance(part,str) and part in value:
            value=value[part]
        elif isinstance(value,list) and type(part) is int and 0<=part<len(value):
            value=value[part]
        else:
            raise ChainFailure("chain_reference_path_invalid")
    return value

def _validate_dataset_projection(labels,label_field,value_field,value_kind):
    if (not isinstance(labels,list) or not 1<=len(labels)<=24 or
        any(type(label) is not str or not label.strip() or len(label)>120 for label in labels) or len(set(labels))!=len(labels) or
        any(type(field) is not str or not field.strip() or len(field)>120 for field in (label_field,value_field)) or
        label_field==value_field or value_kind not in ("numeric","text","toggle","tasks")):
        raise ValueError("Invalid literal dataset projection")

def _project_dataset_values(records,labels,label_field,value_field,value_kind):
    from .first_party_chat import WorkspaceValuesPatch, _workspace_scalar_values
    _validate_dataset_projection(labels,label_field,value_field,value_kind)
    if not isinstance(records,list) or len(records)!=len(labels):
        raise ValueError("Source records must cover precisely the target labels")
    by_label={}
    for record in records:
        if not isinstance(record,dict) or label_field not in record or value_field not in record:
            raise ValueError("Source field unavailable")
        label=record[label_field]
        if type(label) is not str or label not in labels or label in by_label:
            raise ValueError("Duplicate or unexpected source label")
        by_label[label]=record[value_field]
    if set(by_label)!=set(labels):
        raise ValueError("Incomplete source labels")
    values=_workspace_scalar_values([by_label[label] for label in labels],value_kind)
    patch=WorkspaceValuesPatch.model_validate({"expected_revision":1,"values":values,"value_kind":value_kind})
    packed(patch.values)
    return patch.values

def pure_tools():
    from langchain_core.tools import tool, ToolException
    @tool
    def workflow_clock()->dict:
        """Return actual UTC clock time. Does not wait or schedule."""
        return {"utc":datetime.now(timezone.utc).isoformat()}
    @tool
    def workflow_value(value:Any)->dict:
        """Return a JSON value, including one selected through a result binding."""
        packed(value)
        return {"value":value}
    @tool
    def workflow_json(value:Any)->dict:
        """Serialize bound structured data as bounded JSON text, never executable code."""
        return {"value":packed(value)}
    @tool
    def workflow_json_parse(text:str)->dict:
        """Parse bounded JSON emitted by a tool; never execute it. Invalid JSON fails."""
        try:
            if len(text.encode("utf-8"))>MAX_RESULT_BYTES:
                raise ValueError("JSON bound")
            value=json.loads(text,parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite JSON")))
            packed(value)
        except (ValueError,TypeError,RecursionError):
            raise ToolException("Invalid bounded JSON") from None
        return {"value":value}
    @tool
    def workflow_arithmetic(left:Any,right:Any,operator:Literal["add","subtract","multiply","divide"])->dict:
        """Compute two finite numbers; bind left and right separately to actual parent outputs."""
        try:
            if any(type(x) not in (int,float) or not math.isfinite(x) for x in (left,right)):
                raise ValueError("Expected finite numbers")
            if operator=="add":
                result=left+right
            elif operator=="subtract":
                result=left-right
            elif operator=="multiply":
                result=left*right
            else:
                result=left/right
            if not math.isfinite(result):
                raise ValueError("Nonfinite result")
            return {"value":result}
        except (ValueError,OverflowError,ZeroDivisionError):
            raise ToolException("Invalid finite arithmetic") from None
    @tool
    def workflow_compare(left:Any,right:Any,operator:Literal["eq","ne","gt","ge","lt","le"]="eq")->dict:
        """Compare JSON values for equality or finite numbers for ordering."""
        if operator in {"eq","ne"}:
            equal=left==right and type(left) is type(right)
            return {"value":equal if operator=="eq" else not equal}
        if any(type(x) not in (int,float) or not math.isfinite(x) for x in (left,right)):
            raise ToolException("Numeric comparison requires finite numbers")
        return {"value":{"gt":left>right,"ge":left>=right,"lt":left<right,"le":left<=right}[operator]}
    @tool
    def workflow_sum(values:list[float])->dict:
        """Sum up to 2000 finite numbers, returning a numeric value."""
        if len(values)>2000 or not all(math.isfinite(x) for x in values):
            raise ToolException("Numeric input limit exceeded")
        result=sum(values,0.0)
        if not math.isfinite(result):
            raise ToolException("Nonfinite result")
        return {"value":int(result) if result.is_integer() else result}
    @tool
    def workflow_assert(condition:bool)->dict:
        """Fail the chain unless a boolean condition is true."""
        if condition is not True:
            raise ToolException("Workflow assertion failed")
        return {"value":True}
    @tool
    def workflow_table(records:list[dict[str,Any]],columns:list[dict[str,str]])->dict:
        """Project exact top-level JSON record fields into a bounded shared table. Each literal column has field, label and kind (text or number). Missing fields fail; no inferred values, expressions, or executable mappings."""
        from .first_party_chat import SharedTable
        if not 1<=len(columns)<=12 or len(records)>200 or any(set(c)!={"field","label","kind"} or not c["field"] or len(c["field"])>120 or c["kind"] not in ("text","number") for c in columns):
            raise ToolException("Invalid table projection schema")
        rows=[]
        for record in records:
            row=[]
            for col in columns:
                if col["field"] not in record:
                    raise ToolException("Projected source field unavailable")
                value=record[col["field"]]
                if value is None:
                    row.append("")
                elif type(value) is str:
                    row.append(value)
                elif type(value) in (int,float) and math.isfinite(value):
                    row.append(str(value))
                elif type(value) is bool and col["kind"]=="text":
                    row.append("true" if value else "false")
                else:
                    raise ToolException("Only scalar source fields can enter a table")
            rows.append(row)
        data=SharedTable.model_validate({"columns":[{"label":c["label"],"kind":c["kind"]} for c in columns],"rows":rows})
        packed(data.model_dump(mode="json"))
        return {"data":data.model_dump(mode="json")}
    @tool
    def workflow_dataset(records:list[dict[str,Any]],labels:list[str],label_field:str,value_field:str,value_kind:Literal["numeric","text","toggle","tasks"]="numeric")->dict:
        """Map a bounded provider result to exactly the literal target worksheet labels in order. Reject missing, duplicate, unexpected or invalid typed values. Returns values; does not save data or invoke any provider."""
        try:
            return {"values":_project_dataset_values(records,labels,label_field,value_field,value_kind)}
        except (ValueError,TypeError,KeyError):
            raise ToolException("Dataset projection rejected; source labels or typed values did not match") from None
    return [workflow_clock,workflow_value,workflow_json,workflow_json_parse,workflow_arithmetic,workflow_compare,workflow_sum,workflow_assert,workflow_table,workflow_dataset]

def workflow_bindings(tools):
    return resolve_workflow_bindings({"workflow_primitives": pure_tools(), "bound": tools},
                                     legacy_contracts=CONTRACTS)


def reviewed_registry(tools):
    # Compatibility projection for callers inspecting the existing registry.
    return {name: binding.tool for name, binding in workflow_bindings(tools).items()}


def merge_discovery_candidates(foreground, durable):
    """Combine independently authorized schema-only candidates, not tool grants.

    The same built-in capability may be bound in foreground now and in the
    future-workflow discovery scope. Only exact reviewed contracts and schemas
    may overlap. Prefer the durable binding for its future execution contract.
    Unknown or conflicting names remain a hard failure; the actual execution
    registry still rejects every duplicate and is not changed by discovery.
    """
    current=collect_authorized_tools({"foreground":foreground})
    future=collect_authorized_tools({"durable":durable})
    current_bindings=resolve_workflow_bindings({"foreground":current},legacy_contracts=CONTRACTS)
    future_bindings=resolve_workflow_bindings({"durable":future},legacy_contracts=CONTRACTS)
    by_name={item.name:item for item in current}
    for item in future:
        name=item.name
        if name in by_name:
            previous=current_bindings.get(name)
            rebound=future_bindings.get(name)
            if (previous is None or rebound is None
                    or previous.contract!=rebound.contract
                    or previous.tool.tool_call_schema.model_json_schema()!=rebound.tool.tool_call_schema.model_json_schema()
                    or previous.tool.args_schema.model_json_schema()!=rebound.tool.args_schema.model_json_schema()):
                raise CapabilityHubError("Conflicting workflow discovery binding")
        by_name[name]=item
    return list(by_name.values())


def discovery_tool(tools, *, agent_tools=()):
    from langchain_core.tools import tool
    from .native_dag import inference_enabled,dag_inference_tools,platform_enabled
    from .platform_capabilities import dag_platform_tools,dag_platform_descriptors
    registry=workflow_bindings([*tools,*(dag_inference_tools() if inference_enabled() else []),
        *(dag_platform_tools() if platform_enabled() else [])])
    @tool
    def discover_workflow_tools(query:str="")->dict:
        """Discover reviewed deterministic workflow tools, actual input schemas, output contracts and error policies. Does not grant permission."""
        q=query.casefold().strip()
        matches=[]
        for name,binding in registry.items():
            t=binding.tool
            contract=binding.contract
            output=contract.output_contract
            if q and not any(word in (name+" "+t.description+" "+output).casefold() for word in q.split()):
                continue
            matches.append({"name":name,"description":t.description,"input_schema":t.args_schema.model_json_schema(),
                            "output_contract":output,"output_schema":step_output_schema(name),
                            "reference_examples":reference_examples(name),
                            "effect":contract.effect,"bindable_arguments":list(contract.bindable_arguments),
                            "requires_computer":contract.requires_computer,
                            "on_error":["stop","continue"] if contract.can_continue_on_error else ["stop"]})
        # A foreground binding is only a candidate for a future authorized agent phase;
        # it is not a reviewed deterministic step or a durable connector grant.
        agent_candidates=[{"name":t.name,"description":t.description,
                           "execution_kind":"agent_phase_candidate"}
                          for t in agent_tools if t.name not in registry
                          and (not q or any(word in (t.name+" "+t.description).casefold() for word in q.split()))]
        from .native_dag import mixed_enabled
        return {"tools":matches,"agent_phase_candidates":agent_candidates,
                "mixed_dag_enabled":mixed_enabled(),
                "dag_platform_descriptors":list(dag_platform_descriptors().values()) if platform_enabled() else [],
                "mixed_dag_limits":"Reviewed typed tool chains only. Bounded workflow_inference and reviewed artifact handoff require separate server flags. Native platform capabilities require versioned descriptors; media requires its own bounded gateway and artifact gate. No tool-using agent phases or interactive UI-only capabilities. Exact MCP identity and selected account required. No automatic replay of non-pure nodes.",
                "reference_contract":REFERENCE_HELP+' A direct parent output uses source="phase:<id>", path=["output"]. For a budget join use workflow_arithmetic operator subtract and bind left and right to respective parent outputs; never copy their expected literal values.',"agent_phase":"Omit tool_chain to invoke the canonical scoped agent; live durable authority is still required.",
                "wait":"Hatchet schedules the initial wake; in-chain durable waits are not implemented.",
                "monitor_condition":"Optional boolean step reference in a single-phase tool_chain. Only read/pure steps before it; false ends the occurrence without invoking subsequent actions. Optional monitor_key is a stable string/integer observation ID from the read prefix; cron claims it once across occurrences."}
    return discover_workflow_tools

class ChainCheckpoint:
    """Encrypted step receipts, committed independently of the phase cursor.

    Only the trusted worker holding the workflow advisory lock uses this store.
    A pending record is never proof of no effect. Do not replay it.
    """
    def __init__(self, db, *, owner, run_id, plan_sha256):
        self.db,self.owner,self.run_id,self.plan_sha256=db,owner,run_id,plan_sha256
        self.entries={}
        self.terminal=None
        self.revision=0
        self.workspace=None
        self.workspace_digest=None
        self.snapshot_mode=False
        self.allocation_id=run_id
        self.reconciliation_attempts=0

    def _aad(self):
        return json.dumps(["dz-chain-checkpoint-v1",self.owner,str(self.run_id),self.plan_sha256],
                          separators=(",",":")).encode()

    def _seal(self):
        import os
        from .artifacts import cipher
        raw=json.dumps({"entries":self.entries,"terminal":self.terminal,
                        "snapshot_mode":self.snapshot_mode,"workspace_digest":self.workspace_digest,
                        "allocation_id":str(self.allocation_id),
                        "reconciliation_attempts":self.reconciliation_attempts},
                       ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
        if len(raw)>4*1024*1024:
            raise ValueError("Chain checkpoint exceeds bound")
        nonce=os.urandom(12)
        return nonce+cipher().encrypt(nonce,raw,self._aad())

    async def open(self, *, recovering):
        from .artifacts import cipher
        row=await self.db.fetchrow("""SELECT plan_sha256,revision,payload,workspace FROM dz_chain_checkpoints
            WHERE owner_id=$1 AND run_id=$2""",self.owner,self.run_id)
        if row is None:
            if recovering:
                return False
            self.revision=1
            inserted=await self.db.fetchval("""INSERT INTO dz_chain_checkpoints
                (owner_id,run_id,plan_sha256,revision,payload) VALUES($1,$2,$3,1,$4)
                ON CONFLICT DO NOTHING RETURNING revision""",
                self.owner,self.run_id,self.plan_sha256,self._seal())
            return inserted==1
        if not recovering or row["plan_sha256"]!=self.plan_sha256:
            return False
        raw=bytes(row["payload"])
        value=json.loads(cipher().decrypt(raw[:12],raw[12:],self._aad()))
        self.entries,self.terminal=value["entries"],value["terminal"]
        self.revision=row["revision"]
        from uuid import UUID
        self.allocation_id=UUID(value.get("allocation_id",str(self.run_id)))
        self.snapshot_mode=value.get("snapshot_mode") is True
        self.reconciliation_attempts=value.get("reconciliation_attempts",0)
        self.workspace_digest=value.get("workspace_digest")
        if self.workspace_digest is not None:
            from .computer_workspace_recovery import validate_archive
            sealed=bytes(row["workspace"])
            self.workspace=cipher().decrypt(sealed[:12],sealed[12:],self._aad()+b":workspace")
            if validate_archive(self.workspace)["sha256"]!=self.workspace_digest:
                raise ValueError("Workspace checkpoint identity mismatch")
        return True

    async def _commit(self):
        import os
        from .artifacts import cipher
        workspace=None
        if self.workspace is not None:
            nonce=os.urandom(12)
            workspace=nonce+cipher().encrypt(nonce,self.workspace,self._aad()+b":workspace")
        async with self.db.transaction():
            if workspace is not None:
                await self.db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-workspace-recovery:"+self.owner)
                other=await self.db.fetchval("""SELECT COALESCE(sum(octet_length(workspace)),0)
                    FROM dz_chain_checkpoints WHERE owner_id=$1 AND run_id<>$2""",self.owner,self.run_id)
                if other+len(workspace)>64*1024*1024:
                    raise ValueError("Workspace recovery storage quota reached")
            revision=await self.db.fetchval("""UPDATE dz_chain_checkpoints SET revision=revision+1,payload=$5,
                workspace=$6,updated_at=now() WHERE owner_id=$1 AND run_id=$2 AND plan_sha256=$3
                AND revision=$4 RETURNING revision""",self.owner,self.run_id,self.plan_sha256,self.revision,self._seal(),workspace)
        if revision!=self.revision+1:
            raise RuntimeError("Chain checkpoint fence lost")
        self.revision=revision

    def lookup(self,step,args):
        entry=self.entries.get(step.id)
        if entry is None:
            return None
        if entry["tool"]!=step.tool or entry["args"]!=args or entry["state"]!="settled":
            raise ChainOutcomeUnconfirmed("chain_checkpoint_step_unconfirmed",step_id=step.id,tool_name=step.tool)
        return entry

    def attempt(self,step):
        from .effect_reconciliation import EffectAttempt
        entry=self.entries[step.id]
        if entry["tool"]!=step.tool:
            raise ValueError("Checkpoint attempt tool changed")
        return EffectAttempt(self.owner,self.run_id,self.plan_sha256,step.id,step.tool,
                             entry["call_id"],entry["args"])

    async def observe(self,step,proof):
        from dataclasses import asdict
        entry=self.entries[step.id]
        if entry["state"]!="pending":
            raise RuntimeError("Effect observation outside pending step")
        proof.validate(self.attempt(step))
        previous=entry.get("observation")
        value=asdict(proof)
        if previous is not None and previous!=value:
            raise ValueError("Conflicting effect observations")
        entry["observation"]=value
        await self._commit()

    async def reconcile_pending(self,step,args,registry,authorize):
        entry=self.entries.get(step.id)
        if entry is None or entry["state"]!="pending":
            return
        if entry["tool"]!=step.tool or entry["args"]!=args:
            raise ChainOutcomeUnconfirmed("chain_checkpoint_step_unconfirmed",step_id=step.id,tool_name=step.tool)
        from .effect_reconciliation import EffectProof
        attempt=self.attempt(step)
        await authorize()
        proof=EffectProof(**entry["observation"]).validate(attempt) if entry.get("observation") else None
        if proof is None and registry is not None:
            proof=await registry.prove(attempt,authorize)
        if proof is None or proof.disposition=="unknown":
            return
        if proof.disposition=="verified_not_dispatched":
            # Only a trusted authoritative pre-dispatch proof permits retry.
            del self.entries[step.id]
            await self._commit()
            return
        await self.observe(step,proof)
        await self.settle(step,{"ok":True,"result":proof.result})

    async def begin(self,step,args,call_id):
        if step.id in self.entries:
            raise ChainOutcomeUnconfirmed("chain_checkpoint_step_unconfirmed",step_id=step.id,tool_name=step.tool)
        self.entries[step.id]={"tool":step.tool,"args":args,"call_id":call_id,"state":"pending"}
        await self._commit()

    async def settle(self,step,output,*,workspace=None):
        if workspace is not None:
            from .computer_workspace_recovery import validate_archive
            self.workspace_digest=validate_archive(workspace)["sha256"]
            self.workspace=workspace
        entry=self.entries[step.id]
        if entry["state"]!="pending":
            raise RuntimeError("Chain checkpoint already settled")
        entry.update(state="settled",output=output)
        await self._commit()

    async def replace_allocation(self,allocation_id,*,contracts):
        if not self.snapshot_mode:
            raise PermissionError("Isolated workspace recovery was not enabled")
        # Only local isolated computer operations can be rolled back with a
        # destroyed sandbox. Publication and external writes are distinct.
        for key,entry in list(self.entries.items()):
            contract=contracts.get(entry["tool"])
            if entry["state"]=="pending" and contract and contract.effect=="computer" and contract.requires_computer:
                del self.entries[key]
        self.allocation_id=allocation_id
        await self._commit()

    async def complete(self,result):
        from langchain_core.messages import messages_to_dict
        self.terminal={**result,"messages":messages_to_dict(result["messages"])}
        await self._commit()

    def completed_result(self):
        if self.terminal is None:
            return None
        from langchain_core.messages import messages_from_dict
        return {**self.terminal,"messages":messages_from_dict(self.terminal["messages"])}


def verify_mcp_chain_result(tool_name,args,result):
    """Validate a complete exact MCP read before it can become a durable input.

    Never reinterpret redacted or truncated provider data as the original
    receipt. A returned read is evidence of invocation, not objective truth.
    """
    if tool_name not in ("describe_tool","invoke_tool"):
        return
    from .mcp_broker import schema_digest,tool_alias,_json_bytes
    import hashlib
    import re
    def valid_digest(value):
        return isinstance(value,str) and re.fullmatch(r"[a-f0-9]{64}",value) is not None
    try:
        provider=args["provider_id"];capability=args["tool_name"]
        alias=tool_alias(provider,capability)
        if tool_name=="describe_tool":
            if (result.get("provider_id")!=provider or result.get("tool_name")!=capability
                    or result.get("permission")!="reviewed_read_only"
                    or not isinstance(result.get("input_schema"),dict)
                    or not valid_digest(result.get("schema_sha256"))
                    or schema_digest(result["input_schema"])!=result["schema_sha256"]):
                raise ValueError("Invalid schema evidence")
            return
        receipt=result["receipt"]
        if (not isinstance(receipt,dict) or receipt.get("status")!="completed"
                or receipt.get("provider_id")!=provider or receipt.get("capability_id")!=capability
                or receipt.get("alias")!=alias or not valid_digest(args.get("schema_sha256"))
                or receipt.get("schema_sha256")!=args["schema_sha256"]
                or type(args.get("arguments")) is not dict
                or receipt.get("arguments_sha256")!=hashlib.sha256(_json_bytes(args["arguments"])).hexdigest()
                or result.get("result_truncated") is not False or "result" not in result
                or receipt.get("result_sha256")!=hashlib.sha256(_json_bytes(result["result"])).hexdigest()):
            raise ValueError("Invalid read evidence")
    except (KeyError,TypeError,ValueError,AttributeError,RecursionError):
        raise ChainFailure("chain_mcp_read_evidence_invalid") from None


async def execute_chain(chain:ToolChain,*,tools,dependencies,origin,authorize,allow_computer,telemetry=None,checkpoint=None,workspace_capture=None,reconcilers=None,claim_observation=None):
    """Execute bound tools once, collecting real tool receipts and selected output."""
    from langchain_core.messages import AIMessage, ToolMessage
    from langchain_core.tools import ToolException
    from pydantic import ValidationError
    from .tool_outcomes import tool_outcome
    registry=workflow_bindings(tools)
    contracts={name: binding.contract for name,binding in registry.items()}
    validate_chain(chain,dependencies=dependencies,allow_computer=allow_computer,
                   available=registry,contracts=contracts)
    outputs={"origin":origin,**{"phase:"+name:value for name,value in dependencies.items()}}
    messages=[]
    successful=[]
    successful_steps=[]
    failed=0
    matched=None
    async def evaluate_monitor():
        matched=read_ref(chain.monitor_condition,outputs)
        if type(matched) is not bool:
            raise ChainFailure("chain_monitor_condition_not_boolean")
        if matched and chain.monitor_key is not None:
            key=read_ref(chain.monitor_key,outputs)
            if claim_observation is None or type(key) not in (str,int) or not str(key).strip() or len(str(key))>512:
                raise ChainFailure("chain_monitor_key_unavailable")
            matched=await claim_observation(key)
        return matched
    for step in chain.steps:
        await authorize()
        if matched is None and chain.monitor_condition is not None and chain.monitor_condition.source in outputs:
            matched=await evaluate_monitor()
            if not matched:
                break
        if step.when is not None:
            condition=read_ref(step.when,outputs)
            if type(condition) is not bool:
                raise ChainFailure("chain_condition_not_boolean",step_id=step.id,tool_name=step.tool)
            if not condition:
                outputs[step.id]={"ok":False,"skipped":True}
                continue
        try:
            args={**step.arguments,**{key:read_ref(ref,outputs) for key,ref in step.bindings.items()}}
            packed(args)
        except ChainFailure as exc:
            raise ChainFailure(str(exc),step_id=step.id,tool_name=step.tool) from exc
        if checkpoint is not None:
            await checkpoint.reconcile_pending(step,args,reconcilers,authorize)
            prior=checkpoint.lookup(step,args)
            if prior is not None:
                call={"name":step.tool,"args":args,"id":prior["call_id"],"type":"tool_call"}
                messages.append(AIMessage(content="",tool_calls=[call]))
                output=prior["output"]
                outputs[step.id]=output
                if output["ok"]:
                    try:
                        verify_mcp_chain_result(step.tool,args,output["result"])
                    except ChainFailure as exc:
                        raise ChainFailure(str(exc),step_id=step.id,tool_name=step.tool) from exc
                    messages.append(ToolMessage(content=packed(output["result"]),name=step.tool,tool_call_id=call["id"]))
                    successful.append(step.tool)
                    successful_steps.append(step.id)
                else:
                    messages.append(ToolMessage(content="Known tool contract failure",name=step.tool,tool_call_id=call["id"],status="error"))
                    failed+=1
                continue
        binding=registry[step.tool]
        contract=binding.contract
        actual=binding.tool.model_copy(update={"handle_tool_error":False,"handle_validation_error":False})
        # Validate before dispatch. Do not interpret a validation exception raised
        # inside a dispatched tool as proof that it had no side effect.
        try:
            schema=actual.get_input_schema()
            if isinstance(schema,dict):
                from jsonschema.validators import validator_for
                from jsonschema.exceptions import ValidationError as JSONValidationError
                from referencing import Registry
                validator=validator_for(schema)
                validator.check_schema(schema)
                try:
                    validator(schema,registry=Registry()).validate(args)
                except JSONValidationError:
                    raise ValueError("Tool schema arguments invalid") from None
            else:
                schema.model_validate(args)
        except (ValidationError,ValueError) as exc:
            if step.on_error=="continue" and contract.can_continue_on_error:
                failed+=1
                outputs[step.id]={"ok":False,"error":"tool_failed"}
                continue
            raise ChainFailure("chain_tool_arguments_invalid",step_id=step.id,tool_name=step.tool) from exc
        call_id=str(uuid4())
        call={"name":step.tool,"args":args,"id":call_id,"type":"tool_call"}
        # Persist before dispatch, so an interrupted external effect cannot replay.
        if checkpoint is not None:
            await checkpoint.begin(step,args,call_id)
        # This is a deterministic dispatch descriptor, not model-generated text.
        messages.append(AIMessage(content="",tool_calls=[call]))
        try:
            from .effect_reconciliation import observe_attempt
            with observe_attempt(checkpoint,step):
                receipt=await asyncio.wait_for(actual.ainvoke(call, config={"callbacks":[telemetry]}) if telemetry is not None
                                               else actual.ainvoke(call),timeout=70)
            if not isinstance(receipt,ToolMessage):
                raise ChainFailure("chain_receipt_missing")
            try:
                result=json.loads(receipt.content) if isinstance(receipt.content,str) else receipt.content
            except ValueError:
                raise ChainFailure("chain_nonstructured_result") from None
            if not isinstance(result,dict):
                raise ChainFailure("chain_nonstructured_result")
            packed(result)
            status=result.get("status")
            rejected=(tool_outcome(receipt)!="returned" or "error" in result or result.get("ok") is False
                      or isinstance(status,str) and status in {"error","failed","denied","blocked","timeout","unknown","uncertain","outcome_unconfirmed","unavailable","requires_isolated_computer","requires_format_identification","specialized_processing_required"}
                      or result.get("timed_out") is True or ("exit_code" in result and result["exit_code"]!=0))
            if rejected:
                if not contract.can_continue_on_error:
                    raise ChainOutcomeUnconfirmed("chain_effect_outcome_unconfirmed",step_id=step.id,tool_name=step.tool)
                raise ChainFailure("chain_tool_rejected")
            verify_mcp_chain_result(step.tool,args,result)
            messages.append(receipt)
            successful.append(step.tool)
            successful_steps.append(step.id)
            outputs[step.id]={"ok":True,"result":result}
            if checkpoint is not None:
                snapshot=await workspace_capture() if workspace_capture is not None and contract.requires_computer and contract.effect=="computer" else None
                await checkpoint.settle(step,outputs[step.id],workspace=snapshot)
        except (ChainFailure,ToolException) as exc:
            if not contract.can_continue_on_error:
                raise ChainOutcomeUnconfirmed("chain_effect_outcome_unconfirmed",step_id=step.id,tool_name=step.tool) from exc
            failed+=1
            messages.append(ToolMessage(content="Known tool contract failure",name=step.tool,tool_call_id=call_id,status="error"))
            if step.on_error!="continue":
                code=str(exc) if isinstance(exc,ChainFailure) else "chain_tool_failed"
                raise ChainFailure(code,step_id=step.id,tool_name=step.tool) from exc
            outputs[step.id]={"ok":False,"error":"tool_failed"}
            if checkpoint is not None:
                await checkpoint.settle(step,outputs[step.id])
        except ChainOutcomeUnconfirmed:
            raise
        except TimeoutError as exc:
            raise ChainOutcomeUnconfirmed("chain_tool_timeout",step_id=step.id,tool_name=step.tool) from exc
        except Exception as exc:
            raise ChainOutcomeUnconfirmed("chain_effect_outcome_unconfirmed",step_id=step.id,tool_name=step.tool) from exc
    await authorize()
    if matched is None and chain.monitor_condition is not None:
        matched=await evaluate_monitor()
    value={"condition_matched":False} if matched is False else read_ref(chain.result,outputs)
    packed(value)
    answer=value if isinstance(value,str) else packed(value)
    result={"answer":answer,"output":value,"messages":messages,"successful_tools":successful,"successful_step_ids":successful_steps,"failed_tool_count":failed}
    if matched is not None:
        result["condition_matched"]=matched
    if checkpoint is not None:
        await checkpoint.complete(result)
    return result
