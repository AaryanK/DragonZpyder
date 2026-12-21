"""Single model-facing MCP entry point for the reduced personal harness."""
from __future__ import annotations

import json
from typing import Annotated

from langchain_core.messages import ToolMessage
from langchain_core.tools import InjectedToolCallId, ToolException, tool
from pydantic import ValidationError

MCP_PRIMITIVE_NAMES = frozenset({
    "search_apps", "list_app_tools", "inspect_app_access", "request_app_connection",
    "search_tools", "describe_tool", "invoke_tool", "discover_mcp_actions",
    "describe_mcp_action", "prepare_mcp_action", "get_mcp_action_status",
    "discover_mcp_context", "read_mcp_context",
})


def mcp_operation(message):
    """Recover the server-attached operation, not a provider-controlled result field."""
    name = getattr(message, "name", None)
    if name == "mcp":
        operation = getattr(message, "additional_kwargs", {}).get("mcp_operation")
        if isinstance(operation, str) and operation in MCP_PRIMITIVE_NAMES:
            return operation
    return name


def unified_mcp_tool(delegated_tools):
    bound = {t.name: t for t in delegated_tools or [] if t.name in MCP_PRIMITIVE_NAMES}
    if not bound:
        return []

    async def call(operation, arguments, call_id):
        try:
            result = await bound[operation].ainvoke({
                "type": "tool_call", "name": operation, "args": arguments, "id": call_id,
            })
        except ValidationError:
            raise ToolException("Invalid MCP operation arguments") from None
        return result.model_copy(update={"name": "mcp", "additional_kwargs": {
            **result.additional_kwargs, "mcp_operation": operation,
        }})

    @tool("mcp")
    async def mcp(operation: str, arguments: dict,
                  tool_call_id: Annotated[str, InjectedToolCallId]) -> ToolMessage:
        """Use connected apps only when the user task needs them.
        Pass operation and its arguments object. Prefer search_tools(query, limit)
        for reads; search_apps(query, limit, offset) or list_app_tools(service)
        for account/capability discovery only when needed. describe_tool(provider_id,
        tool_name) returns the exact schema. invoke_tool(provider_id, tool_name,
        arguments, optional schema_sha256) executes a reviewed read; the backend
        resolves a missing schema digest. Use exact discovered account aliases.
        For actions use describe_mcp_action and prepare_mcp_action, preserving
        approval/consent; use get_mcp_action_status(action_id) to check status.
        Other operations: inspect_app_access(service), request_app_connection(service),
        discover_mcp_actions(provider_id), discover_mcp_context(provider_id),
        read_mcp_context(provider_id, kind, identifier). Follow backend routing
        and approval results via this same mcp tool; never invent credentials or
        repeat uncertain mutations. Do not call MCP for greetings or unrelated chat.
        """
        if operation not in bound:
            raise ToolException("MCP operation is unavailable for this request")
        if operation == "invoke_tool" and not arguments.get("schema_sha256"):
            # Resolve only the exact requested capability. The original broker
            # verifies the current schema again at dispatch and rejects mutations.
            if "describe_tool" not in bound:
                raise ToolException("MCP schema discovery is unavailable")
            schema = await call("describe_tool", {
                "provider_id": arguments.get("provider_id"),
                "tool_name": arguments.get("tool_name"),
            }, tool_call_id)
            if schema.status == "error":
                return schema
            try:
                info = json.loads(schema.content)
            except (TypeError, ValueError):
                raise ToolException("MCP schema discovery returned an invalid result") from None
            if not isinstance(info, dict) or info.get("permission") != "reviewed_read_only":
                # Preserve action redirects and structured failures; do not execute.
                return schema
            digest = info.get("schema_sha256")
            if not isinstance(digest, str) or len(digest) != 64:
                raise ToolException("MCP schema digest unavailable")
            arguments = {**arguments, "schema_sha256": digest}
        return await call(operation, arguments, tool_call_id)

    mcp.handle_tool_error = True
    return [mcp]
