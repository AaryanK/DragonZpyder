"""Built-in Surface registrations. New surfaces declare their own contracts here.

Presentation markers never grant account, tool, or execution authority.
"""
from .registry import SurfaceRegistry
from .android import ANDROID_SURFACE
from .web import WEB_SURFACE
from .admin import ADMIN_SURFACE

SURFACES = SurfaceRegistry((
    WEB_SURFACE,
    ANDROID_SURFACE,
    ADMIN_SURFACE,
))
