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


def capability_name(item):
    """Resolve a bound tool or provider function schema without executing it."""
    if isinstance(item, dict):
        function = item.get("function")
        return (function.get("name") if isinstance(function, dict) else None) or item.get("name")
    return getattr(item, "name", None)


def index_capabilities(items):
    """Index trusted run-local bindings; reject ambiguous names, never overwrite.

    This is identity validation only. A binding or schema is not execution
    authority, and foreground discovery does not imply durable eligibility.
    """
    indexed = {}
    for item in items:
        name = capability_name(item)
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise CapabilityHubError("Invalid tool name")
        if name in indexed:
            raise CapabilityHubError("Duplicate or conflicting capability names")
        indexed[name] = item
    return indexed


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
        indexed = index_capabilities(pending)
        if any(name in self._bindings for name in indexed):
            raise CapabilityHubError("Duplicate or conflicting capability names")
        if any(not callable(getattr(tool, "ainvoke", None)) for tool in pending):
            raise CapabilityHubError("Tool must support asynchronous invocation")
        for name, tool in indexed.items():
            self._bindings[name] = ToolBinding(name, provider, risk, tool)

    def tools(self) -> list:
        # Public-to-LLM tools never carry this hub's provider credentials as
        # metadata, and a user cannot add/register tools from a chat prompt.
        return [binding.tool for binding in self._bindings.values()]

    def catalog(self) -> list[dict[str, str]]:
        return [{"name": binding.name, "provider": binding.provider,
                 "risk": binding.risk} for binding in self._bindings.values()]
