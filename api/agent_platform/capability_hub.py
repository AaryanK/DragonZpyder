"""DragonZpyder-owned capability hub for a single authorized agent run.

The hub owns *tool discovery and binding* for the LangGraph harness.
Operly is a remote provider of business/workspace capabilities, never a
second agent runtime. Future MCP adapters register through the same interface.

Do not cache a hub across user runs: tools hold delegated, expiring authority.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

_NAME = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]{0,79}$")
_PROVIDER = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")


class CapabilityHubError(RuntimeError):
    pass


@dataclass(frozen=True)
class ToolBinding:
    name: str
    provider: str
    risk: str  # Operly read-only, MCP operator reviewed, or local.
    tool: Any


class CapabilityHub:
    """Ephemeral, auditable binding catalogue; not an authorization server."""

    def __init__(self, *, max_tools: int = 40) -> None:
        if not 1 <= max_tools <= 100:
            raise ValueError("Invalid tool capacity")
        self._max_tools = max_tools
        self._bindings: dict[str, ToolBinding] = {}

    def register(self, *, provider: str, tools: Iterable, risk: str) -> None:
        if not _PROVIDER.fullmatch(provider):
            raise CapabilityHubError("Invalid capability provider")
        if risk not in {"read_only", "approved", "local"}:
            raise CapabilityHubError("Unclassified tool risk")
        pending = list(tools)
        if len(pending) + len(self._bindings) > self._max_tools:
            raise CapabilityHubError("Capability tool budget exceeded")
        names = [getattr(tool, "name", None) for tool in pending]
        if any(not isinstance(name, str) or not _NAME.fullmatch(name) for name in names):
            raise CapabilityHubError("Invalid tool name")
        if len(set(names)) != len(names) or any(name in self._bindings for name in names):
            raise CapabilityHubError("Duplicate or conflicting capability names")
        if any(not callable(getattr(tool, "ainvoke", None)) for tool in pending):
            raise CapabilityHubError("Tool must support asynchronous invocation")
        for name, tool in zip(names, pending):
            self._bindings[name] = ToolBinding(name, provider, risk, tool)

    def tools(self) -> list:
        # Public-to-LLM tools never carry this hub's provider credentials as
        # metadata, and a user cannot add/register tools from a chat prompt.
        return [binding.tool for binding in self._bindings.values()]

    def catalog(self) -> list[dict[str, str]]:
        return [{"name": binding.name, "provider": binding.provider,
                 "risk": binding.risk} for binding in self._bindings.values()]


# Optional first-party capabilities are registered only by the trusted caller.
# The model may select which of those schemas it wants in its own next turn.
_CAPABILITY_DESCRIPTIONS = {
    "workflows": "Delayed, staged, recurring, resumable work; workflow inspection and control.",
    "computer": "Real isolated shell, Python, files, attachment inspection and publication.",
    "artifacts": "Native document, spreadsheet, presentation, text and file skills.",
    "media": "Image, speech, transcription and vision operations when authorized.",
    "external_apps": "Selected authenticated MCP/API app tools, subject to their own permissions.",
    "memory": "Consent-scoped saved memory reads.",
    "account": "Current personal context, conversation lookup and supported appearance settings.",
    "surface": "Current client presentation capabilities; no additional account or execution authority.",
}


def _capability_name(item):
    if isinstance(item,dict):
        return (item.get("function") or {}).get("name") or item.get("name")
    return getattr(item,"name",None)


def collect_authorized_tools(groups):
    """Assemble one run-local root registry from trusted provider bindings.

    No provider discovery, permission decision, invocation or schema cap occurs
    here. Preserve the exact authorized tool objects and their order. Reject
    collisions before building a graph rather than letting one provider replace
    another tool under the same name. The gateway ceiling applies to exposed
    schemas, not to this candidate registry.
    """
    bound = {}
    for family, items in groups.items():
        for item in items:
            name = _capability_name(item)
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,79}", name):
                raise CapabilityHubError("Invalid root capability name")
            if name in bound:
                raise CapabilityHubError("Duplicate or conflicting root capability names")
            bound[name] = item
    return list(bound.values())


# Only trusted provider adapters attach these objects. A remote schema or
# model-supplied metadata dict is not a durable execution contract.
_WORKFLOW_CONTRACT_KEY = "dz_workflow_contract"


@dataclass(frozen=True)
class WorkflowContract:
    """Deterministic execution requirements for a bound capability.

    A declaration is not authorization: the provider must bind the actual
    tool again in the execution context, including its invocation guards.
    """
    output_contract: str
    effect: str
    bindable_arguments: tuple[str, ...] = ()
    requires_computer: bool = False

    def __post_init__(self):
        if self.effect not in {"pure", "read", "publish", "computer", "write", "inference", "unknown"}:
            raise CapabilityHubError("Invalid workflow effect")
        if not isinstance(self.output_contract, str) or not self.output_contract:
            raise CapabilityHubError("Missing workflow output contract")
        if (not isinstance(self.bindable_arguments, tuple)
                or any(not isinstance(arg, str) or not arg for arg in self.bindable_arguments)
                or len(set(self.bindable_arguments)) != len(self.bindable_arguments)):
            raise CapabilityHubError("Invalid workflow argument contract")
        if type(self.requires_computer) is not bool:
            raise CapabilityHubError("Invalid workflow resource requirement")

    @property
    def can_continue_on_error(self):
        return self.effect in {"pure", "read"}


@dataclass(frozen=True)
class WorkflowBinding:
    tool: Any
    contract: WorkflowContract


def with_workflow_contract(tool, contract: WorkflowContract):
    """Attach a trusted contract without altering a tool's invocation guard."""
    if not isinstance(contract, WorkflowContract):
        raise CapabilityHubError("Invalid workflow contract")
    return tool.model_copy(update={
        "metadata": {**(getattr(tool, "metadata", None) or {}),
                     _WORKFLOW_CONTRACT_KEY: contract},
    })


def declared_workflow_contracts(tools):
    """Read contracts from trusted bound tools, excluding untyped remote metadata."""
    result = {}
    for tool in tools:
        contract = (getattr(tool, "metadata", None) or {}).get(_WORKFLOW_CONTRACT_KEY)
        if isinstance(contract, WorkflowContract):
            name = _capability_name(tool)
            if name in result:
                raise CapabilityHubError("Duplicate workflow capability")
            result[name] = contract
    return result


def resolve_workflow_bindings(groups, *, legacy_contracts):
    """Project already-authorized bindings into deterministic capabilities.

    The legacy contracts preserve existing workflows during migration. New
    provider tools can declare their own contracts without editing the chain
    executor. Unclassified tools remain candidates, not executable steps.
    """
    bindings = {}
    for tool in collect_authorized_tools(groups):
        name = _capability_name(tool)
        contract = (getattr(tool, "metadata", None) or {}).get(_WORKFLOW_CONTRACT_KEY)
        legacy = legacy_contracts.get(name)
        if legacy is not None:
            output, effect, arguments = legacy
            # Existing reviewed semantics may not be weakened by metadata.
            contract = WorkflowContract(output, effect, tuple(arguments),
                                        requires_computer=name.startswith("computer_"))
        elif not isinstance(contract, WorkflowContract):
            continue
        if not callable(getattr(tool, "ainvoke", None)):
            raise CapabilityHubError("Workflow capability must support asynchronous invocation")
        bindings[name] = WorkflowBinding(tool, contract)
    return bindings


def capability_family_catalog(groups):
    """Project trusted, already-bound tools into their model-facing families.

    This is a schema inventory, not an authorization decision. Keep the
    provider-specific bound tools and their invocation guards unchanged.
    """
    return {family: sorted({_capability_name(t) for t in items if _capability_name(t)})
            for family, items in groups.items() if items}


def initial_capability_names(groups, messages, *, capacity: int, maximum: int = 12):
    """Rank only current, already-authorized optional bindings.

    This is schema exposure, not execution or account selection. Missing
    relevance falls back to the existing explicit discovery tool.
    """
    from .tool_relevance import rank_candidates

    messages=list(messages or [])
    start=next((i for i in range(len(messages)-1,-1,-1) if getattr(messages[i],"type",None)=="human"),-1)
    query=messages[start].content if start>=0 and isinstance(messages[start].content,str) else ""
    # Use only the latest user objective and the model's own recent plan text.
    # Never rank against untrusted provider/tool results or private history.
    phase=[]
    for m in messages[max(start+1,len(messages)-12):]:
        if getattr(m,"type",None)!="ai":continue
        for call in getattr(m,"tool_calls",[]) or []:
            if not isinstance(call,dict) or call.get("name")!="write_todos":continue
            todos=call.get("args",{}).get("todos",[])
            if isinstance(todos,list):
                phase=[t.get("content","")[:300] for t in todos[:20]
                       if isinstance(t,dict) and t.get("status")=="in_progress" and isinstance(t.get("content"),str)]
    if phase:
        query=(" ".join(phase)+" "+query[:4000])[:12000]
    if capacity <= 0:
        return set()
    # Only trusted fixed native-tool failure envelopes affect automatic
    # alternatives; never treat arbitrary provider content as instructions.
    import json
    from .tool_outcomes import tool_outcome
    alternatives=[]
    for message in reversed(messages[max(start+1,len(messages)-8):]):
        if getattr(message,"type",None)!="tool" or getattr(message,"name",None) not in {"ls","glob","grep","read_file"}:
            continue
        if tool_outcome(message)!="failed":
            break
        try:
            content=message.content
            if not isinstance(content,str) or len(content)>16000:continue
            envelope=json.loads(content)
            code=envelope.get("previous_error_code") if envelope.get("error_code")=="strategy_change_required" else envelope.get("error_code")
        except (AttributeError,TypeError,ValueError,RecursionError):
            continue
        if code in {"filesystem_namespace_mismatch","local_permission_denied","filesystem_not_found"}:
            alternatives=["computer_list_files","computer_read_file","computer_search_files","inspect_attachment"]
            break
    live={_capability_name(t) for items in groups.values() for t in items}
    suggested=[n for n in alternatives if n in live][:min(capacity,maximum)]
    if not query.strip():
        return set(suggested)
    entries, descriptions = [], {}
    for family, items in groups.items():
        names = []
        for item in items:
            name = _capability_name(item)
            if not name:
                continue
            names.append(name)
            description = (item.get("function") or {}).get("description") if isinstance(item, dict) else getattr(item, "description", "")
            if isinstance(description, str):
                descriptions[(family, name)] = description
        entries.append((family, _CAPABILITY_DESCRIPTIONS.get(family, ""), names))
    ranked = rank_candidates(query[:12000], entries, capability_descriptions=descriptions)
    ranked_names=[c.tool_name for c in ranked if c.substantive_overlap and c.score >= 5]
    return set(list(dict.fromkeys(suggested+ranked_names))[:min(capacity,maximum)])


def model_capability_selector(groups, *, telemetry=None):
    """Per-run schema exposure, not a new authorization or execution layer.

    The tool can select only families already constructed by the trusted API.
    The middleware intersects the selection with the current ModelRequest,
    so failure/revocation guards cannot be bypassed by requesting a family.
    Core tools remain directly available. Selection is reset for each run.
    """
    from langchain_core.tools import tool
    from langchain.agents.middleware import wrap_model_call

    registry=capability_family_catalog(groups)
    all_optional={name for names in registry.values() for name in names}
    selected=set()
    selected_names=set()
    selection_made=False
    from .gateway_protocol import MAX_AGENT_TOOLS, AgentProtocolError, TOOL_COUNT_CODE
    import logging
    logger = logging.getLogger(__name__)
    capacity = 0  # Established by the actual model request before selection.

    def observe(action, **counts):
        if telemetry is not None:
            telemetry.record_selection(action, available=len(all_optional), capacity=capacity, **counts)

    @tool
    async def select_capabilities(families:list[str]|None=None,tool_names:list[str]|None=None,replace:bool=False)->dict:
        """Discover and choose optional tool schemas to expose for this run.
        Request one or more catalog family names, exact candidate tool names,
        or both. Omit both to list the catalog. Selection is additive unless
        replace=true. No new permissions, connector grants, scheduling consent,
        or spending are created. Never select a tool absent from the catalog.
        """
        nonlocal selection_made
        families=families or []
        tool_names=tool_names or []
        if not families and not tool_names and not replace:
            observe("catalog")
            return {"status":"catalog","candidate_tools":registry,"optional_slots":capacity,
                    "tool_limit":MAX_AGENT_TOOLS,"all_available":len(all_optional)<=capacity,
                    "note":"All authorized candidates are discoverable. Selection does not grant permissions."}
        if len(families)>len(_CAPABILITY_DESCRIPTIONS) or len(tool_names)>len(all_optional):
            observe("selection_out_of_bounds")
            return {"status":"failed","message":"Selection exceeds catalog bounds"}
        missing=sorted((set(families)-set(registry)) | (set(tool_names)-all_optional))
        if missing:
            observe("selection_unknown")
            return {"status":"failed","unavailable":missing,"available_families":sorted(registry)}
        next_families = (set() if replace else selected) | set(families)
        next_names = (set() if replace else selected_names) | set(tool_names)
        requested = next_names | {n for f in next_families for n in registry[f]}
        if len(requested) > capacity:
            observe("selection_over_capacity", requested=len(requested))
            return {"status":"failed","message":"Selection exceeds available schema slots; use replace=true and select exact tool names.",
                    "requested_count":len(requested),"optional_slots":capacity,
                    "tool_limit":MAX_AGENT_TOOLS,"candidate_tools":registry}
        observe("selection_accepted", requested=len(requested))
        selection_made=True
        selected.clear()
        selected.update(next_families)
        selected_names.clear()
        selected_names.update(next_names)
        return {"selected_families":sorted(selected),
                "optional_slots":capacity,"tool_limit":MAX_AGENT_TOOLS,
                "selected_tools":sorted(requested),
                "candidate_tools":registry,
                "available_families":sorted(registry),
                "note":"Only already authorized candidate tools can be exposed; live execution guards still apply."}

    @wrap_model_call
    async def expose_selected_capabilities(request,handler):
        nonlocal capacity
        core=[item for item in request.tools if _capability_name(item) not in all_optional]
        if len(core) > MAX_AGENT_TOOLS:
            observe("core_over_limit", requested=len(core))
            logger.warning("Tool exposure rejected category=core_tool_count tool_count=%d tool_limit=%d",len(core),MAX_AGENT_TOOLS)
            raise AgentProtocolError(400, "Core tool count exceeds gateway limit", code=TOOL_COUNT_CODE)
        capacity = MAX_AGENT_TOOLS - len(core)
        # Rank the authorized candidate registry instead of using the provider's
        # maximum schema count as the desired context size. Explicit selection
        # remains additive and can replace the initial shortlist by phase.
        if not selection_made:
            live_names = {_capability_name(item) for item in request.tools}
            live_groups = {family: [t for t in items if _capability_name(t) in live_names]
                           for family, items in groups.items()}
            selected_names.clear()
            selected_names.update(initial_capability_names(
                live_groups, getattr(request, "messages", ()), capacity=capacity))
        active = selected_names | {name for family in selected for name in registry[family]}
        tools=[item for item in request.tools
               if _capability_name(item) not in all_optional or _capability_name(item) in active]
        if len(tools) > MAX_AGENT_TOOLS:
            # A later middleware/guard changed capacity. Return to discovery,
            # never silently choose an arbitrary subset.
            logger.warning("Tool selection reset category=tool_count tool_count=%d tool_limit=%d",len(tools),MAX_AGENT_TOOLS)
            selected.clear()
            selected_names.clear()
            tools=core
            observe("exposure_reset", requested=len(active), exposed=len(tools))
        else:
            observe("exposure_selected", requested=len(active), exposed=len(tools))
        return await handler(request.override(tools=tools))

    catalog="; ".join(f"{family}: {_CAPABILITY_DESCRIPTIONS[family]} (tools: {', '.join(registry[family])})" for family in sorted(registry))
    return select_capabilities,expose_selected_capabilities,catalog


@dataclass(frozen=True)
class DurableCapabilityProvider:
    """Trusted declarations and live rebinding for a provider family."""
    provider_id: str
    declare: Any
    bind: Any = None


class DurableCapabilityRegistry:
    def __init__(self, providers):
        self.providers = tuple(providers)
        ids = [p.provider_id for p in self.providers]
        if len(ids) != len(set(ids)):
            raise CapabilityHubError("Duplicate durable capability provider")

    def declarations(self, plan):
        result = {}
        for provider in self.providers:
            for name, contract in provider.declare(plan).items():
                if name in result or not isinstance(contract, WorkflowContract):
                    raise CapabilityHubError("Conflicting durable capability declaration")
                result[name] = contract
        return result

    async def bind(self, plan, context, names, *, discovery=False):
        requested = set(names)
        self.declarations(plan)
        result = []
        for provider in self.providers:
            declarations = provider.declare(plan)
            selected = requested.intersection(declarations)
            if not selected or provider.bind is None:
                continue
            try:
                tools = await provider.bind(plan, context, selected)
            except PermissionError:
                if discovery:
                    continue
                raise
            bindings = resolve_workflow_bindings({"provider": tools}, legacy_contracts={})
            for name in sorted(selected):
                if name not in bindings or bindings[name].contract != declarations[name]:
                    raise CapabilityHubError("Durable capability unavailable or contract changed")
                result.append(bindings[name].tool)
        return collect_authorized_tools({"durable": result})
