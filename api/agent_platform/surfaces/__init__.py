"""Built-in Surface registrations. New surfaces declare their own contracts here.

Presentation markers never grant account, tool, or execution authority.
"""
from .registry import SurfaceDefinition, SurfaceRegistry
from .web import WEB_SURFACE

SURFACES = SurfaceRegistry((
    WEB_SURFACE,
    SurfaceDefinition(name="android", product="dragonzpyder",
                      modalities=frozenset({"text", "voice"})),
))
