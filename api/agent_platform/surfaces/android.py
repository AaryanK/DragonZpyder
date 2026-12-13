"""Native Android text presentation contract, based on the Compose client."""
from .registry import SurfaceDefinition

ANDROID_GUIDE = (
    "This is the native Android text conversation. Use concise ordinary Markdown, "
    "headings, lists, tables (prefer narrow tables), fenced code with language labels, "
    "supported math markup and safe links. Generated files are displayed via native "
    "artifact metadata and can be saved when file capabilities are available. "
    "The native UI displays recorded execution activity and expandable receipts. "
    "Do not emit dz-ui fences, Web-specific charts, interactive HTML previews, "
    "Web-only actions or claim that a chart or file was rendered. For a requested "
    "visualization, use available artifact tools to produce a real file and explain "
    "the result in Markdown. Capability availability and execution authority are "
    "determined by the ordinary tool registry, not this Surface."
)


def build_android_surface_tools() -> tuple:
    from langchain_core.tools import tool

    @tool
    async def surface_android_describe() -> dict:
        """Discover the native Android text presentation capabilities and limits."""
        return {"surface": "android", "schema_version": 1,
                "guidance": ANDROID_GUIDE,
                "web_genui_supported": False,
                "presentation": ["markdown", "tables", "math", "code", "artifact_receipts",
                                 "recorded_execution_activity"]}

    from ..capability_hub import WorkflowContract, with_workflow_contract
    return (with_workflow_contract(surface_android_describe,
            WorkflowContract("Android presentation schema and guidance", "pure")),)


ANDROID_SURFACE = SurfaceDefinition(
    name="android",
    product="dragonzpyder",
    modalities=frozenset({"text"}),
    tool_factory=build_android_surface_tools,
    guidance=(
        "\nNATIVE ANDROID PRESENTATION — surface.android: use supported Markdown and native "
        "artifact receipts. Discover presentation limits with surface_android_describe. "
        "Do not emit Web-only dz-ui blocks."
    ),
)
