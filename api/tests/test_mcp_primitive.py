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


def test_combined_inbox_and_agenda_reads_use_exact_canonical_routes_and_correction():
    from agent_platform.workspace_results import cards
    from agent_platform.mcp_broker import schema_digest
    from datetime import datetime,timezone
    from agent_platform.tool_relevance import primary_calendar_day
    aliases={"mail":"c"+"a"*30,"calendar":"c"+"b"*30}
    objective="Can you show my five latest emails and tell me what is on my calendar tomorrow?"
    day=primary_calendar_day(objective,"America/Chicago",now=datetime(2026,12,27,3,tzinfo=timezone.utc))
    reads=[]
    descriptions=[]
    schemas={
       "search_threads":{"type":"object","properties":{"pageSize":{"type":"integer"},"view":{"type":"string"}},"required":["pageSize","view"],"additionalProperties":False},
       "list_events":{"type":"object","properties":{k:{"type":"string"} for k in day},"required":list(day),"additionalProperties":False}
    }
    @tool
    def search_tools(query: str)->list:
        """Search fixture catalog."""
        raise AssertionError("canonical routes should need no repeat search")
    search_tools.metadata={"dz_mcp_read_routes":[
        {"provider_id":aliases["mail"],"service":"googlegmail","tool_name":"search_threads"},
        {"provider_id":aliases["calendar"],"service":"googlecalendar","tool_name":"list_events"}],
        "dz_mcp_primary_calendar_day":{"provider_id":aliases["calendar"],"service":"googlecalendar","tool_name":"list_events","arguments":day}}
    @tool
    async def describe_tool(provider_id: str,tool_name: str)->dict:
        """Exact fixture description."""
        descriptions.append((provider_id,tool_name))
        schema=schemas[tool_name]
        return {"provider_id":provider_id,"tool_name":tool_name,"permission":"reviewed_read_only","input_schema":schema,"schema_sha256":schema_digest(schema)}
    @tool
    async def invoke_tool(provider_id: str,tool_name: str,arguments: dict,schema_sha256: str)->dict:
        """Exact fixture read."""
        reads.append((provider_id,tool_name,arguments,schema_sha256))
        if tool_name=="search_threads":
            assert provider_id==aliases["mail"]
            data={"threads":[{"messages":[{"id":"synthetic-mail-"+str(i),"subject":"Fixture "+str(i),"viewUrl":"https://mail.google.com/mail/u/0/#inbox/fixture"+str(i)}]} for i in range(5)]}
            service="gmail"
        else:
            assert tool_name=="list_events" and provider_id==aliases["calendar"]
            assert arguments==day
            data={"events":[{"id":"event-fixture","summary":"Fixture meeting","start":{"dateTime":"2026-12-27T10:00:00-06:00"},"end":{"dateTime":"2026-12-27T11:00:00-06:00"}}]}
            service="calendar"
        return {"receipt":{"capability_id":tool_name,"status":"completed"},"result":cards(service,tool_name,arguments,{"structuredContent":data}),"operation_kind":"reviewed_read"}
    async def exercise():
        [primitive]=unified_mcp_tool([search_tools,describe_tool,invoke_tool])
        assert "search_threads" in primitive.description and "list_events" in primitive.description and "2026-12-27" in primitive.description
        async def call(provider,name,args,**extra):
            return await primitive.ainvoke({"type":"tool_call","name":"mcp","id":name,
                "args":{"operation":"invoke_tool","arguments":{"provider_id":provider,"tool_name":name,"arguments":args,**extra}}})
        mail,agenda=await asyncio.gather(call(aliases["mail"],"search_threads",{"pageSize":5,"view":"THREAD_VIEW_SUMMARY"}),
            call(aliases["calendar"],"list_calendars",{}))
        assert len(json.loads(mail.content)["result"])==5
        result=json.loads(agenda.content)
        assert result["receipt"]["capability_id"]=="list_events" and result["result"][0]["title"]=="Fixture meeting"
        assert result["route_resolution"]=="primary_calendar_day_list_events"
        assert len(reads)==len(descriptions)==2
        assert (await call(aliases["calendar"],"list_calendars",{})).status=="error"
        assert len(reads)==2
        # Missing live schema key fails before dispatch, even though the user
        # requested this exact agenda and the account was admitted.
        schemas["list_events"]["properties"].pop("timeZone")
        [bad]=unified_mcp_tool([search_tools,describe_tool,invoke_tool])
        blocked=await bad.ainvoke({"type":"tool_call","name":"mcp","id":"bad",
          "args":{"operation":"invoke_tool","arguments":{"provider_id":aliases["calendar"],"tool_name":"list_calendars","arguments":{}}}})
        assert json.loads(blocked.content)["executed"] is False
        assert len(reads)==2
    asyncio.run(exercise())


def test_contact_search_direct_hint_and_described_action_digest_fence():
    from agent_platform.mcp_broker import schema_digest
    alias="c"+"a"*30;mail="c"+"b"*30
    contact_schema={"type":"object","properties":{"query":{"type":"string"},"maxResults":{"type":"integer"}},"required":["query"],"additionalProperties":False}
    action_schema={"type":"object","properties":{"to":{"type":"array","items":{"type":"string"}}},"required":["to"],"additionalProperties":False}
    seen=[]
    @tool
    def search_tools(query:str)->list:
        """No redundant discovery."""
        raise AssertionError("unnecessary search")
    search_tools.metadata={"dz_mcp_read_routes":[{"provider_id":alias,"service":"googlepeople","tool_name":"search_contacts"}],
        "dz_mcp_contact_email_query":{"provider_id":alias,"service":"googlepeople","tool_name":"search_contacts","arguments":{"query":"dad","maxResults":5}}}
    @tool
    async def describe_tool(provider_id:str,tool_name:str)->dict:
        """Exact contact schema."""
        seen.append(("describe",provider_id,tool_name))
        return {"permission":"reviewed_read_only","schema_sha256":schema_digest(contact_schema),"input_schema":contact_schema}
    @tool
    async def invoke_tool(provider_id:str,tool_name:str,arguments:dict,schema_sha256:str)->dict:
        """Fixture returned candidates, no identity proof."""
        seen.append(("read",provider_id,tool_name,arguments))
        return {"result":{"structuredContent":{"results":[{"name":"Dad fixture","email":"dad@example.test"}]}},"receipt":{"status":"completed"}}
    @tool
    async def describe_mcp_action(provider_id:str,tool_name:str)->dict:
        """Exact action schema."""
        seen.append(("action_description",provider_id,tool_name))
        return {"permission":"exact_user_approval_required","schema_sha256":schema_digest(action_schema),"input_schema":action_schema}
    @tool
    async def prepare_mcp_action(provider_id:str,tool_name:str,arguments:dict,schema_sha256:str|None=None)->dict:
        """Inert review only."""
        seen.append(("prepare",provider_id,tool_name,schema_sha256))
        return {"state":"pending_user_approval","status":"approval_required","executed":False}
    async def exercise():
        [primitive]=unified_mcp_tool([search_tools,describe_tool,invoke_tool,describe_mcp_action,prepare_mcp_action])
        assert "search_contacts" in primitive.description and "not a Gmail message search" in primitive.description
        assert "confirm the selected person" in primitive.description
        async def call(op,arguments):
            return await primitive.ainvoke({"type":"tool_call","name":"mcp","id":op,"args":{"operation":op,"arguments":arguments}})
        result=await call("invoke_tool",{"provider_id":alias,"tool_name":"search_contacts","arguments":{"query":"dad","maxResults":5}})
        assert json.loads(result.content)["result"]["structuredContent"]["results"][0]["email"]=="dad@example.test"
        assert seen==[("describe",alias,"search_contacts"),("read",alias,"search_contacts",{"query":"dad","maxResults":5})]
        # Independent synthetic action description; no use of returned contact data.
        await call("describe_mcp_action",{"provider_id":mail,"tool_name":"send_message"})
        await call("prepare_mcp_action",{"provider_id":mail,"tool_name":"send_message","arguments":{"to":["other@example.test"]}})
        assert seen[-1]==("prepare",mail,"send_message",schema_digest(action_schema))
        count=len(seen)
        denied=await call("prepare_mcp_action",{"provider_id":mail,"tool_name":"send_message","arguments":{"to":["other@example.test"]},"schema_sha256":"0"*64})
        assert denied.status=="error" and len(seen)==count
    asyncio.run(exercise())
