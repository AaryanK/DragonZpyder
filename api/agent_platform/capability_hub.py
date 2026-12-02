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

    def discover(self, query: str, *, limit: int = 8, alternatives=()) -> list[dict[str, str]]:
        """Rank only already-bound capabilities; descriptions never grant authority."""
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 300:
            raise ValueError("Provide a bounded capability query")
        if type(limit) is not int or not 1 <= limit <= 12:
            raise ValueError("Invalid capability search limit")
        from .tool_relevance import terms, query_term_sets
        queries = query_term_sets(query, alternatives)
        matches = []
        for binding in self._bindings.values():
            names = terms(binding.name)
            description = str(getattr(binding.tool, "description", "") or "")[:500]
            description_terms = terms(description)
            score = max(5 * len(wanted & names) + len(wanted & description_terms)
                        for wanted in queries)
            if score:
                matches.append((score, binding, description))
        matches.sort(key=lambda row: (-row[0], row[1].name))
        return [{"name": item.name, "provider": item.provider,
                 "risk": item.risk, "description": description}
                for _, item, description in matches[:limit]]

    def catalog(self) -> list[dict[str, str]]:
        return [{"name": binding.name, "provider": binding.provider,
                 "risk": binding.risk} for binding in self._bindings.values()]

# Framework tools are installed by Deep Agents, not registered twice here.
# This is the actual model-facing ceiling, distinct from catalog capacity.
FRAMEWORK_TOOLS = frozenset({
    "ls", "read_file", "write_file", "edit_file", "glob", "grep",
    "write_todos", "task", "eval",
})
DISCOVERY_TOOLS = frozenset({
    "discover_capabilities", "search_tools", "describe_tool", "invoke_tool",
})


def visible_tools(available, *, activated=(), maximum=40):
    """Select only the tools still present after upstream permission/failure filters.

    Keep framework/discovery tools reachable. Activation changes visibility, not
    permissions. Never restore a tool removed by another middleware.
    """
    available = list(available)
    if len(available) <= maximum:
        return available
    active = set(activated)
    def priority(item):
        name = getattr(item, "name", None)
        if name in FRAMEWORK_TOOLS or name in DISCOVERY_TOOLS:
            return 0
        if name in active:
            return 1
        return 2
    return sorted(available, key=priority)[:maximum]


def bind_capability_discovery(hub, *, initial_queries=(), decision_selector=None, decision_trial=None):
    """Return native discovery and a LangChain model-call visibility middleware.

    All implementations remain ordinary registered LangChain tools. No generic
    invocation bypasses ToolRuntime, authorization, budgets or receipts.
    Activation is a run-local hint; it never changes the trusted registry.
    """
    from langchain_core.tools import tool
    from langchain.agents.middleware import wrap_model_call
    activated = []
    # Explicit isolated evaluation only; production callers retain existing visibility.
    decision = ProgressiveVisibility(decision_selector) if decision_selector is not None else None
    if initial_queries:
        # Search hints only prioritize already-authorized tools.
        activated[:] = [row["name"] for row in hub.discover(
            initial_queries[0], alternatives=initial_queries[1:])]

    @tool
    def discover_capabilities(query: str, limit: int = 8,
                              alternatives: list[str] | None = None) -> list[dict]:
        """Find additional native or directly bound capabilities by task description.
        Matching tools are prioritized for the next model call. For non-English
        or indirect requests add up to three short translated/paraphrased
        alternatives. For external MCP catalogs use search_tools, describe_tool
        and invoke_tool instead. Never include credentials or private records.
        """
        try:
            matches = hub.discover(query, limit=limit, alternatives=alternatives or ())
        except ValueError:
            return []
        names = [row["name"] for row in matches]
        activated[:] = list(dict.fromkeys([*activated, *names])) if decision else names
        return matches

    @wrap_model_call
    async def limit_visible_capabilities(request, handler):
        if decision_trial is not None:
            selected = await decision_trial.select(request.tools, request.state.get("messages", []), activated)
            response = await handler(decision_trial.guidance(request.override(tools=selected)))
            await decision_trial.observe_final(response, request.state.get("messages", []))
            return response
        if decision is not None:
            selected = await decision.select(request.tools, request.state.get("messages", []), activated)
        else:
            selected = visible_tools(request.tools, activated=activated)
        if len(selected) == len(request.tools):
            return await handler(request)
        return await handler(request.override(tools=selected))

    return discover_capabilities, limit_visible_capabilities


class ProgressiveVisibility:
    """Experimental per-run, event-driven narrowing of already authorized tools.

    The injected selector receives only candidate names and coarse failure
    metadata, never messages, arguments, tool outputs or credentials. It is
    not an authorization mechanism or a completion judge. A bad decision
    restores ordinary visibility; discovery remains accessible at all times.
    """

    def __init__(self, selector):
        if not callable(selector):
            raise TypeError("A trusted decision selector is required")
        self.selector = selector
        self.scope = None
        self.started = False
        self.recovered = False
        self.seen_failures = set()

    async def _choose(self, names, reason, failures):
        import asyncio
        try:
            async with asyncio.timeout(12):
                result = await self.selector(tuple(names), reason, tuple(failures))
            if not isinstance(result, (list, tuple, set, frozenset)):
                return None
            if any(not isinstance(n, str) or n not in names for n in result):
                return None
            # Abstention is not proof that external tools are unnecessary.
            return set(result) or None
        except asyncio.CancelledError:
            raise
        except Exception:
            return None

    async def select(self, available, messages, activated=()):
        from .progress_guard import current_turn_messages
        from .tool_outcomes import tool_outcome

        available = list(available)
        always = FRAMEWORK_TOOLS | DISCOVERY_TOOLS
        names = tuple(dict.fromkeys(t.name for t in available
                                   if getattr(t, "name", None) and t.name not in always))
        failures = {
            (getattr(m, "tool_call_id", None), getattr(m, "name", None))
            for m in current_turn_messages(messages)
            if getattr(m, "type", None) == "tool" and tool_outcome(m) == "failed"
        }
        fresh = failures - self.seen_failures
        self.seen_failures.update(failures)
        if not self.started:
            self.started = True
            if names:
                self.scope = await self._choose(names, "initial", ())
        elif fresh and self.scope is not None:
            # At most one additional classification; successful observations
            # require no decision call. Later failure restores the normal cap.
            if self.recovered:
                self.scope = None
            else:
                self.recovered = True
                failed_names = sorted({n for _, n in fresh if n in names})
                extra = await self._choose(names, "recovery", failed_names)
                self.scope = self.scope | extra if extra and extra - self.scope else None
        if self.scope is None:
            return visible_tools(available, activated=activated)
        active = self.scope | set(activated)
        # Never restore a tool removed by upstream denial or failure guards.
        narrowed = [t for t in available if getattr(t, "name", None) in active | always]
        if not any(getattr(t, "name", None) in active for t in narrowed):
            return visible_tools(available, activated=activated)
        return visible_tools(narrowed, activated=activated)
