"""Single model-facing MCP entry point for the reduced personal harness."""
from __future__ import annotations

import asyncio
import json
import re
from typing import Annotated

from langchain_core.messages import ToolMessage
from langchain_core.tools import InjectedToolCallId, ToolException, tool
from pydantic import ValidationError

MCP_WORKSPACE_HELPERS = frozenset({
    "create_workspace_document", "verify_workspace_document", "export_workspace_pdf_preview",
})
MCP_PRIMITIVE_NAMES = MCP_WORKSPACE_HELPERS | frozenset({
    "search_apps", "list_app_tools", "inspect_app_access", "request_app_connection",
    "search_tools", "describe_tool", "invoke_tool", "discover_mcp_actions",
    "describe_mcp_action", "prepare_mcp_action", "get_mcp_action_status",
    "discover_mcp_context", "read_mcp_context",
    "load_operation",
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
    bound = {t.name: t for t in delegated_tools or []
             if t.name in MCP_PRIMITIVE_NAMES and t.name != "load_operation"}
    if not bound:
        return []

    # This is request-local metadata only, never a permission or executable grant.
    # The original broker independently resolves current authority and schema at invocation.
    read_digests = {}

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

    def payload(message):
        try:
            return json.loads(message.content)
        except (ValueError, TypeError):
            return None

    def remember_read(message, provider_id, tool_name):
        info = payload(message)
        digest = info.get("schema_sha256") if isinstance(info, dict) else None
        if (message.status != "error" and isinstance(info, dict)
                and info.get("permission") == "reviewed_read_only"
                and isinstance(provider_id, str) and isinstance(tool_name, str)
                and isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)):
            if len(read_digests) >= 64:
                read_digests.pop(next(iter(read_digests)))
            read_digests[(provider_id, tool_name)] = digest
        return info

    async def describe(provider_id, tool_name, call_id, operation="describe_tool"):
        result = await call(operation, {"provider_id": provider_id, "tool_name": tool_name}, call_id)
        if operation == "describe_tool":
            remember_read(result, provider_id, tool_name)
        return result

    async def search_and_load(operation, arguments, call_id):
        # Metadata-only progressive disclosure. Search remains cheap unless the
        # model explicitly requests schemas; never load or execute unrelated tools.
        load_limit = arguments.get("load_limit", 0)
        if type(load_limit) is not int or not 0 <= load_limit <= 2:
            raise ToolException("MCP load_limit must be 0, 1 or 2")
        search_args = {k: v for k, v in arguments.items() if k != "load_limit"}
        found = await call(operation, search_args, call_id)
        if not load_limit or found.status == "error":
            return found
        rows = payload(found)
        if not isinstance(rows, list):
            return found
        candidates = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            provider_id, tool_name = row.get("provider_id"), row.get("tool_name")
            if not isinstance(provider_id, str) or not isinstance(tool_name, str):
                continue
            if operation == "search_tools":
                route = "describe_tool"
            elif row.get("access") == "available":
                route = row.get("describe_with") or ("describe_tool" if row.get("mode") == "read" else None)
            else:
                continue
            if route not in {"describe_tool", "describe_mcp_action"} or route not in bound:
                continue
            candidates.append((row, provider_id, tool_name, route))
            if len(candidates) == load_limit:
                break

        async def load(index, candidate):
            row, provider_id, tool_name, route = candidate
            try:
                result = await describe(provider_id, tool_name, f"{call_id}:schema:{index}", route)
            except (ToolException, ValueError, TypeError):
                row["loaded"] = {"status": "failed", "error_code": "mcp_schema_load_failed"}
                return
            info = payload(result)
            if result.status == "error":
                row["loaded"] = {"status": "failed", "error_code": "mcp_schema_load_failed",
                                 "message": "Schema description failed; inspect the exact capability or account status."}
            elif isinstance(info, dict):
                row["loaded"] = info
            else:
                row["loaded"] = {"status": "failed", "error_code": "mcp_schema_invalid"}

        # The managed catalog's existing quota and concurrency semaphore apply
        # to each description. Never parallelize action invocation here.
        await asyncio.gather(*(load(i, candidate) for i, candidate in enumerate(candidates)))
        content = json.dumps(rows, ensure_ascii=False)
        if len(content.encode()) > 96000:
            raise ToolException("MCP loaded metadata exceeds response bound; load fewer capabilities")
        return found.model_copy(update={"content": content})

    def load_operation(arguments, call_id):
        # Inspect only trusted locally bound operation schemas (not credentials
        # or arbitrary server manifests). Tool-call schemas exclude injected args.
        name = arguments.get("operation")
        if not isinstance(name, str) or name not in bound:
            raise ToolException("MCP operation is unavailable for this request")
        target = bound[name]
        schema = target.tool_call_schema
        if not isinstance(schema, dict):
            schema = schema.model_json_schema()
        value = {"operation": name, "input_schema": schema,
                 "description": str(target.description)[:4000]}
        content = json.dumps(value, ensure_ascii=False)
        if len(content.encode()) > 32000:
            raise ToolException("MCP operation schema exceeds description bound")
        return ToolMessage(content=content, name="mcp", tool_call_id=call_id,
                           additional_kwargs={"mcp_operation": "load_operation"})

    @tool("mcp")
    async def mcp(operation: str, arguments: dict,
                  tool_call_id: Annotated[str, InjectedToolCallId]) -> ToolMessage:
        """Use connected apps only when the user task needs them.
        Pass operation and its arguments object. For a connected-app task, use
        search_tools(query, limit, load_limit=1) to discover reviewed reads and
        load the exact top matching schema in one call. Set load_limit=0 for
        inventory only, or 2 for independent metadata. For other capabilities
        use search_apps(query, limit, offset, load_limit=1) or list_app_tools(service).
        Copy the exact provider_id (account alias) and tool_name from discovery;
        service is a display/routing hint, not an account grant. Use loaded schemas
        only if they match the task. describe_tool(provider_id, tool_name) loads
        another reviewed read. invoke_tool(provider_id, tool_name, arguments,
        optional schema_sha256) reuses the request's loaded digest or resolves it
        on demand; the broker always rechecks current access and schema.
        Follow exact action routing via describe_mcp_action and prepare_mcp_action;
        never execute a write through a read. load_operation(operation) loads the
        typed schema of an available local helper, including create_workspace_document,
        verify_workspace_document, export_workspace_pdf_preview when admitted.
        Other operations: get_mcp_action_status, inspect_app_access,
        request_app_connection, discover_mcp_actions, discover_mcp_context,
        read_mcp_context. Unknown identifiers are not evidence of expired OAuth.
        Do not repeat a denied capability or ask for reconnect without specific
        evidence. Never invent credentials or replay uncertain writes.
        """
        if operation == "load_operation":
            return load_operation(arguments, tool_call_id)
        if operation not in bound:
            raise ToolException("MCP operation is unavailable for this request")
        if operation in {"search_tools", "search_apps"}:
            return await search_and_load(operation, arguments, tool_call_id)
        if operation == "describe_tool":
            result = await call(operation, arguments, tool_call_id)
            remember_read(result, arguments.get("provider_id"), arguments.get("tool_name"))
            return result
        if operation == "invoke_tool" and not arguments.get("schema_sha256"):
            # Resolve only the exact requested capability. The original broker
            # verifies the current schema again at dispatch and rejects mutations.
            if "describe_tool" not in bound:
                raise ToolException("MCP schema discovery is unavailable")
            provider_id, tool_name = arguments.get("provider_id"), arguments.get("tool_name")
            if not isinstance(provider_id, str) or not isinstance(tool_name, str):
                raise ToolException("Provide exact discovered MCP account and tool identifiers")
            digest = read_digests.get((provider_id, tool_name))
            if digest is None:
                schema = await describe(provider_id, tool_name, tool_call_id)
                if schema.status == "error":
                    return schema
                info = payload(schema)
                if not isinstance(info, dict):
                    raise ToolException("MCP schema discovery returned an invalid result")
                if info.get("permission") != "reviewed_read_only":
                    # Preserve action redirects and structured failures; do not execute.
                    return schema
                digest = read_digests.get((provider_id, tool_name))
                if digest is None:
                    raise ToolException("MCP schema digest unavailable")
            arguments = {**arguments, "schema_sha256": digest}
        result = await call(operation, arguments, tool_call_id)
        if operation == "invoke_tool":
            info = payload(result)
            if result.status == "error" or (isinstance(info, dict) and info.get("status") in {"failed", "unknown"}):
                # A stale descriptor is not authority. Never retry automatically.
                if isinstance(arguments.get("provider_id"), str) and isinstance(arguments.get("tool_name"), str):
                    read_digests.pop((arguments["provider_id"], arguments["tool_name"]), None)
        return result

    mcp.handle_tool_error = True
    return [mcp]
