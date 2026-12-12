"""Trusted declarations for client presentation capabilities, not authorization."""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Iterable
import re


@dataclass(frozen=True)
class SurfaceDefinition:
    name: str
    product: str
    modalities: frozenset[str]
    tools: tuple[Any, ...] = ()
    guidance: str = ""


@dataclass(frozen=True)
class SurfaceBinding:
    tools: tuple[Any, ...] = ()
    guidance: str = ""


class SurfaceRegistry:
    """Immutable server-owned registry. Bind only an explicitly selected surface."""

    def __init__(self, definitions: Iterable[SurfaceDefinition]):
        entries = {}
        for definition in definitions:
            key = (definition.product, definition.name)
            if not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", definition.name):
                raise ValueError("Invalid surface name")
            if key in entries:
                raise ValueError("Duplicate surface registration")
            if not definition.modalities or not definition.modalities <= {"text", "voice"}:
                raise ValueError("Invalid surface modalities")
            names = [getattr(t, "name", None) for t in definition.tools]
            if any(not isinstance(n, str) or not n.startswith("surface_" + definition.name + "_") for n in names):
                raise ValueError("Invalid surface tool namespace")
            if len(set(names)) != len(names) or any(not callable(getattr(t, "ainvoke", None)) for t in definition.tools):
                raise ValueError("Invalid or duplicate surface tools")
            entries[key] = definition
        self._entries = MappingProxyType(entries)

    def recognizes(self, product: str, name: str | None) -> bool:
        return name is not None and (product, name) in self._entries

    def bind(self, *, product: str, name: str | None, modality: str) -> SurfaceBinding:
        if name is None:
            return SurfaceBinding()
        definition = self._entries.get((product, name))
        if definition is None:
            raise ValueError("Unknown or incompatible client surface")
        if modality not in definition.modalities:
            return SurfaceBinding()
        return SurfaceBinding(definition.tools, definition.guidance)
