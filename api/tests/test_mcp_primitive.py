import asyncio
import json

from langchain_core.tools import tool, ToolException
from agent_platform.mcp_primitive import unified_mcp_tool, mcp_operation
from agent_platform.tool_outcomes import mcp_approval_request, mcp_connection_request, tool_outcome, unresolved_external_control


def test_unified_mcp_routes_exact_bound_capabilities_and_preserves_receipts():
    calls = []

    @tool
    def search_tools(query: str) -> list:
        """Search authorized tools."""
        calls.append(("search", query))
        return [{"provider_id": "account", "tool_name": "read"}]

    @tool
    async def describe_tool(provider_id: str, tool_name: str) -> dict:
        """Describe exact capability."""
        calls.append(("describe", provider_id, tool_name))
        if tool_name == "write":
            return {"permission": "exact_user_approval_required", "next_tool": "prepare_mcp_action"}
        return {"permission": "reviewed_read_only", "schema_sha256": "a" * 64}

    @tool
    async def invoke_tool(provider_id: str, tool_name: str, arguments: dict, schema_sha256: str) -> dict:
        """Invoke with existing schema fence."""
        calls.append(("invoke", provider_id, tool_name, arguments, schema_sha256))
        return {"receipt": {"status": "completed"}, "result": "observed"}

    @tool
    async def prepare_mcp_action(provider_id: str, tool_name: str, arguments: dict) -> dict:
        """Prepare existing approval."""
        return {"status": "approval_required", "state": "pending_user_approval",
                "action_id": "8cb834dd-f990-4de2-98d4-9aa06e76fced"}

    @tool
    async def request_app_connection(service: str) -> dict:
        """Request connection."""
        return {"state": "connection_authorization_required", "status": "connection_required",
                "provider_id": service, "mode": "connect"}

    @tool
    def forbidden() -> str:
        """Excluded tool."""
        raise AssertionError("must not dispatch")

    async def exercise():
        tools = unified_mcp_tool([search_tools, describe_tool, invoke_tool, prepare_mcp_action,
                                 request_app_connection, forbidden])
        assert [t.name for t in tools] == ["mcp"]
        assert unified_mcp_tool([forbidden]) == []

        async def dispatch(operation, arguments):
            result = await tools[0].ainvoke({"type": "tool_call", "name": "mcp", "id": "outer",
                "args": {"operation": operation, "arguments": arguments}})
            assert result.name == "mcp" and result.tool_call_id == "outer"
            return result

        await dispatch("search_tools", {"query": "mail"})
        args = {"provider_id": "account", "tool_name": "read", "arguments": {"q": "inbox"}}
        read = await dispatch("invoke_tool", args)
        assert json.loads(read.content)["result"] == "observed"
        assert mcp_operation(read) == "invoke_tool"
        assert calls == [("search", "mail"), ("describe", "account", "read"),
                         ("invoke", "account", "read", {"q": "inbox"}, "a" * 64)]
        assert tool_outcome(read) == "returned"

        redirect = await dispatch("invoke_tool", {**args, "tool_name": "write"})
        assert json.loads(redirect.content)["next_tool"] == "prepare_mcp_action"
        assert calls[-1] == ("describe", "account", "write")
        approval = await dispatch("prepare_mcp_action", {**args, "tool_name": "write"})
        assert tool_outcome(approval) == "approval_required"
        assert unresolved_external_control([approval]) == "external_approval_required"
        assert mcp_approval_request([approval]) == {"action_id": "8cb834dd-f990-4de2-98d4-9aa06e76fced"}
        connection = await dispatch("request_app_connection", {"service": "googlegmail"})
        assert mcp_connection_request([connection]) == {"provider_id": "googlegmail", "mode": "connect"}
        assert unresolved_external_control([connection]) == "external_connection_required"
        denied = await dispatch("forbidden", {})
        assert denied.status == "error"

    asyncio.run(exercise())


def test_progressive_mcp_schema_loading_is_bounded_and_reuses_exact_read_digest():
    calls = []
    fail = False

    @tool
    def search_tools(query: str, limit: int = 10) -> list:
        """Return authorized metadata only."""
        calls.append(("search", query))
        return [{"provider_id": "account", "tool_name": name}
                for name in ("inbox", "list_files", "calendar")][:limit]

    @tool
    async def describe_tool(provider_id: str, tool_name: str) -> dict:
        """Describe the selected schema."""
        calls.append(("describe", provider_id, tool_name))
        return {"provider_id": provider_id, "tool_name": tool_name,
                "permission": "reviewed_read_only", "schema_sha256": "b" * 64,
                "input_schema": {"type": "object", "properties": {"query": {"type": "string"}},
                                 "required": ["query"]}}

    @tool
    async def invoke_tool(provider_id: str, tool_name: str, arguments: dict, schema_sha256: str) -> dict:
        """Read through the broker."""
        calls.append(("invoke", provider_id, tool_name, schema_sha256))
        return {"status": "failed", "error_code": "local_permission_denied"} if fail else {"result": "ok"}

    async def exercise():
        nonlocal fail
        primitive, = unified_mcp_tool([search_tools, describe_tool, invoke_tool])

        async def dispatch(op, args):
            message = await primitive.ainvoke({"type": "tool_call", "name": "mcp",
                "id": "test", "args": {"operation": op, "arguments": args}})
            return message

        inventory = json.loads((await dispatch("search_tools", {"query": "mail"})).content)
        assert len(inventory) == 3 and "loaded" not in inventory[0]
        assert calls == [("search", "mail")]
        loaded = json.loads((await dispatch("search_tools", {"query": "mail", "load_limit": 1})).content)
        assert loaded[0]["loaded"]["input_schema"]["properties"]["query"]["type"] == "string"
        assert "loaded" not in loaded[1] and "loaded" not in loaded[2]
        assert calls[-2:] == [("search", "mail"), ("describe", "account", "inbox")]
        args = {"provider_id": "account", "tool_name": "inbox", "arguments": {"query": "unread"}}
        await dispatch("invoke_tool", args)
        assert calls[-1] == ("invoke", "account", "inbox", "b" * 64)
        assert sum(c[0] == "describe" for c in calls) == 1
        fail = True
        denied = await dispatch("invoke_tool", args)
        assert tool_outcome(denied) == "failed"
        assert sum(c[0] == "invoke" for c in calls) == 2
        # A failed dispatch evicts metadata and never retries implicitly.
        fail = False
        await dispatch("invoke_tool", args)
        assert calls[-2:] == [("describe", "account", "inbox"), ("invoke", "account", "inbox", "b" * 64)]
        assert (await dispatch("search_tools", {"query": "all", "load_limit": 3})).status == "error"

    asyncio.run(exercise())


def test_app_schema_routing_and_bound_workspace_helpers_do_not_execute_on_load():
    calls = []

    @tool
    async def search_apps(query: str) -> list:
        """Find app capabilities."""
        return [{"service": "drive", "tool_name": "hidden", "access": "connection_required"},
                {"provider_id": "account", "tool_name": "create", "access": "available",
                 "describe_with": "describe_mcp_action"}]

    @tool
    async def describe_mcp_action(provider_id: str, tool_name: str) -> dict:
        """Read an action schema without executing it."""
        calls.append(("describe", provider_id, tool_name))
        return {"input_schema": {"type": "object"}, "permission": "exact_user_approval_required"}

    @tool
    async def create_workspace_document(title: str, body: str) -> dict:
        """Create the admitted workspace document."""
        calls.append(("create", title, body))
        return {"status": "approval_required"}

    async def exercise():
        primitive, = unified_mcp_tool([search_apps, describe_mcp_action, create_workspace_document])
        async def dispatch(op, args):
            return await primitive.ainvoke({"type": "tool_call", "name": "mcp", "id": "test",
                "args": {"operation": op, "arguments": args}})
        rows = json.loads((await dispatch("search_apps", {"query": "drive", "load_limit": 1})).content)
        assert "loaded" not in rows[0]
        assert rows[1]["loaded"]["permission"] == "exact_user_approval_required"
        schema = json.loads((await dispatch("load_operation", {"operation": "create_workspace_document"})).content)
        assert set(schema["input_schema"]["required"]) == {"title", "body"}
        assert (await dispatch("load_operation", {"operation": "verify_workspace_document"})).status == "error"
        assert calls == [("describe", "account", "create")]
        result = await dispatch("create_workspace_document", {"title": "Hello", "body": "World"})
        assert tool_outcome(result) == "approval_required"
        assert calls[-1] == ("create", "Hello", "World")

    asyncio.run(exercise())
