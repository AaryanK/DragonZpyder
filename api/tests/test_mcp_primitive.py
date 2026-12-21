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
