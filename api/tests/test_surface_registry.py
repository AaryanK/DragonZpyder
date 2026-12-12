"""Surface declarations bind exactly one registered client and modality."""
import asyncio
import pytest
from langchain_core.tools import tool
from agent_platform.surfaces import SURFACES
from agent_platform.surfaces.registry import SurfaceDefinition, SurfaceRegistry


def test_builtin_surface_binding():
    web = SURFACES.bind(product="dragonzpyder", name="web", modality="text")
    assert [t.name for t in web.tools] == ["surface_web_describe"]
    assert "surface.web" in web.guidance
    assert asyncio.run(web.tools[0].ainvoke({}))["schema_version"] == 7
    for name, modality in [(None, "text"), ("web", "voice"), ("android", "text"), ("android", "voice")]:
        binding = SURFACES.bind(product="dragonzpyder", name=name, modality=modality)
        assert not binding.tools and not binding.guidance
    assert not SURFACES.recognizes("operly", "web")
    assert not SURFACES.recognizes("dragonzpyder", "unknown")
    with pytest.raises(ValueError):
        SURFACES.bind(product="operly", name="web", modality="text")


def test_new_surface_registration_requires_no_harness_change():
    @tool
    async def surface_desktop_describe() -> dict:
        """Describe the desktop presentation surface."""
        return {"surface": "desktop"}

    definition = SurfaceDefinition("desktop", "dragonzpyder", frozenset({"text"}),
                                   (surface_desktop_describe,), "Desktop guidance")
    registry = SurfaceRegistry((definition,))
    assert registry.recognizes("dragonzpyder", "desktop")
    assert registry.bind(product="dragonzpyder", name="desktop", modality="text").tools == (surface_desktop_describe,)
    assert not registry.bind(product="dragonzpyder", name=None, modality="text").tools
    assert not registry.bind(product="dragonzpyder", name="desktop", modality="voice").tools
    with pytest.raises(ValueError, match="Duplicate surface"):
        SurfaceRegistry((definition, definition))
    with pytest.raises(ValueError, match="namespace"):
        SurfaceRegistry((SurfaceDefinition("android", "dragonzpyder", frozenset({"text"}), (surface_desktop_describe,)),))
