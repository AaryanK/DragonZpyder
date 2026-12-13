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

from .capability_hub import WorkflowContract, resolve_workflow_bindings

# Output contracts and permitted data bindings are reviewed explicitly.
CONTRACTS = {
    "workflow_clock": ("Actual UTC timestamp: utc", "pure", ()),
    "workflow_value": ("value (JSON data)", "pure", ("value",)),
    "workflow_compare": ("value (boolean)", "pure", ("left", "right")),
    "workflow_sum": ("value (numeric sum)", "pure", ("values",)),
    "workflow_assert": ("value=true; rejects false", "pure", ("condition",)),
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
}
MAX_RESULT_BYTES = 64000

# The addressable step result is an executor envelope, not the raw tool output.
# Unknown provider payloads stay open rather than inventing output schemas.
PURE_RESULT_PROPERTIES = {
    "workflow_clock": {"utc": {"type": "string"}},
    "workflow_value": {"value": {}},
    "workflow_compare": {"value": {"type": "boolean"}},
    "workflow_sum": {"value": {"type": "number"}},
    "workflow_assert": {"value": {"type": "boolean", "const": True}},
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
        from .first_party_chat import WORKSPACE_VALUE_CONTRACTS
        contracts = {**legacy_workflow_contracts(), **APPEARANCE_WORKFLOW_CONTRACTS, **WORKSPACE_VALUE_CONTRACTS}
    seen={"origin",*("phase:"+name for name in dependencies)}
    previous_steps={}
    for step in chain.steps:
        if step.id in seen or step.tool not in contracts or (available is not None and step.tool not in available):
            raise ChainRejected("chain_tool_or_id_unavailable")
        contract=contracts[step.tool]
        if contract.requires_computer and not allow_computer:
            raise ChainRejected("chain_computer_not_authorized")
        if set(step.arguments)&set(step.bindings) or not set(step.bindings)<=set(contract.bindable_arguments):
            raise ChainRejected("chain_argument_binding_denied")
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
        if step.tool in {"workspace_values_get","workspace_values_update"}:
            from .first_party_chat import WorkspaceValuesPatch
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
                    if set(step.arguments)-set(target)-{"expected_revision","values","value_kind"} or "values" not in step.arguments:
                        raise ValueError("Dataset values must be literal")
                    revision_ref=step.bindings.get("expected_revision")
                    if revision_ref is not None:
                        prior=next((p for p in chain.steps if p.id==revision_ref.source and p.id in previous_steps),None)
                        if prior is None or prior.tool not in {"workspace_values_get","workspace_values_update"} or revision_ref.path!=["result","revision"] or any(prior.arguments.get(k)!=v for k,v in target.items()):
                            raise ValueError("Revision must refer to the same dataset")
                    payload={k:v for k,v in step.arguments.items() if k not in target}
                    if revision_ref is not None:
                        payload["expected_revision"]=1
                    patch=WorkspaceValuesPatch.model_validate(payload)
                    if patch.expected_revision==0:
                        raise ValueError("Only an existing saved dataset can be updated")
            except (ValueError,TypeError,KeyError,AttributeError):
                raise ChainRejected("chain_workspace_values_invalid") from None
        if step.on_error=="continue" and not contract.can_continue_on_error:
            raise ChainRejected("chain_unsafe_failure_continuation")
        for ref in [*step.bindings.values(),*([step.when] if step.when else [])]:
            if ref.source not in seen:
                raise ChainRejected("chain_reference_not_ready")
            validate_step_reference(ref, previous_steps, require_boolean=ref is step.when)
        seen.add(step.id)
        previous_steps[step.id]=step.tool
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
    return [workflow_clock,workflow_value,workflow_compare,workflow_sum,workflow_assert]

def workflow_bindings(tools):
    return resolve_workflow_bindings({"workflow_primitives": pure_tools(), "bound": tools},
                                     legacy_contracts=CONTRACTS)


def reviewed_registry(tools):
    # Compatibility projection for callers inspecting the existing registry.
    return {name: binding.tool for name, binding in workflow_bindings(tools).items()}


def discovery_tool(tools, *, agent_tools=()):
    from langchain_core.tools import tool
    registry=workflow_bindings(tools)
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
        return {"tools":matches,"agent_phase_candidates":agent_candidates,
                "reference_contract":REFERENCE_HELP,"agent_phase":"Omit tool_chain to invoke the canonical scoped agent; live durable authority is still required.",
                "wait":"Hatchet schedules the initial wake; in-chain durable waits are not implemented."}
    return discover_workflow_tools

async def execute_chain(chain:ToolChain,*,tools,dependencies,origin,authorize,allow_computer,telemetry=None):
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
    for step in chain.steps:
        await authorize()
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
        # This is a deterministic dispatch descriptor, not model-generated text.
        messages.append(AIMessage(content="",tool_calls=[call]))
        try:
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
            messages.append(receipt)
            successful.append(step.tool)
            successful_steps.append(step.id)
            outputs[step.id]={"ok":True,"result":result}
        except (ChainFailure,ToolException) as exc:
            if not contract.can_continue_on_error:
                raise ChainOutcomeUnconfirmed("chain_effect_outcome_unconfirmed",step_id=step.id,tool_name=step.tool) from exc
            failed+=1
            messages.append(ToolMessage(content="Known tool contract failure",name=step.tool,tool_call_id=call_id,status="error"))
            if step.on_error!="continue":
                code=str(exc) if isinstance(exc,ChainFailure) else "chain_tool_failed"
                raise ChainFailure(code,step_id=step.id,tool_name=step.tool) from exc
            outputs[step.id]={"ok":False,"error":"tool_failed"}
        except ChainOutcomeUnconfirmed:
            raise
        except TimeoutError as exc:
            raise ChainOutcomeUnconfirmed("chain_tool_timeout",step_id=step.id,tool_name=step.tool) from exc
        except Exception as exc:
            raise ChainOutcomeUnconfirmed("chain_effect_outcome_unconfirmed",step_id=step.id,tool_name=step.tool) from exc
    await authorize()
    value=read_ref(chain.result,outputs)
    packed(value)
    answer=value if isinstance(value,str) else packed(value)
    return {"answer":answer,"output":value,"messages":messages,"successful_tools":successful,"successful_step_ids":successful_steps,"failed_tool_count":failed}
