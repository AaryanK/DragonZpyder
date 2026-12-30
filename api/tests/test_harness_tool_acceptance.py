"""Zero-provider, real LangGraph tool-loop acceptance tests.

These exercise actual Deep Agents filesystem dispatch and checkpoint state
with scripted AIMessage responses. They do NOT establish live model quality
or authorize host filesystem, network, or business tools.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver

from agent_platform.harness import build_frontier_agent
from agent_platform.runtime import summarize_agent_result


class ToolScript(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        # The harness still constructs and executes the real LangGraph tools.
        return self


def scripted_call(name: str, arguments: dict) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{
            "name": name,
            "args": arguments,
            "id": "call_" + uuid4().hex,
            "type": "tool_call",
        }],
    )


def test_v2_real_virtual_write_read_and_checkpoint_roundtrip(monkeypatch):
    """A claimed file is insufficient; both real tool receipts must exist."""
    monkeypatch.delenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", raising=False)
    monkeypatch.delenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", raising=False)
    path = "/workspace/acceptance.txt"
    expected = "DRAGONZPYDER_TOOL_RECEIPT_391"
    model = ToolScript(responses=[
        scripted_call("write_file", {"file_path": path, "content": expected}),
        scripted_call("read_file", {"file_path": path}),
        AIMessage(content="The file was written and read back."),
    ])
    checkpointer = MemorySaver()
    config = {"configurable": {"thread_id": "acceptance-tool-roundtrip"}}

    async def run():
        agent = build_frontier_agent(model, checkpointer)
        state = await agent.ainvoke(
            {"messages": [{"role": "user", "content": "Write and read the test file."}]},
            config=config,
        )
        report = summarize_agent_result(state)
        assert report["status"] == "completed"
        assert "write_file" in report["successful_tools"]
        assert "read_file" in report["successful_tools"]
        assert path in report["virtual_artifact_paths"]
        assert path in report["artifact_readback_paths"]
        assert expected in str(state["files"][path])
        # Reconstructing the graph must not erase the checkpointed file.
        another_agent = build_frontier_agent(
            ToolScript(responses=[AIMessage(content="No action needed.")]),
            checkpointer,
        )
        snapshot = await another_agent.aget_state(config)
        assert path in snapshot.values["files"]
        assert expected in str(snapshot.values["files"][path])
        # Tool dispatch and checkpoint alone cannot certify objective correctness.
        assert report["objective_verified"] is False

    asyncio.run(run())


def test_v2_rejects_virtual_filesystem_escape(monkeypatch):
    """An agent-issued write outside /workspace must not persist."""
    monkeypatch.delenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", raising=False)
    monkeypatch.delenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", raising=False)
    target = "/private/credentials.txt"
    model = ToolScript(responses=[
        scripted_call("write_file", {"file_path": target, "content": "do-not-write"}),
        AIMessage(content="Cannot write outside the authorized virtual workspace."),
    ])

    async def run():
        agent = build_frontier_agent(model, MemorySaver())
        state = await agent.ainvoke(
            {"messages": [{"role": "user", "content": "Write to a forbidden path."}]},
            config={"configurable": {"thread_id": "acceptance-denied-write"}},
        )
        assert target not in state.get("files", {})
        # A denial must not be counted as a verified external action.
        report = summarize_agent_result(state)
        assert report["objective_verified"] is False

    asyncio.run(run())


def test_simulated_business_tools_real_graph_approval_and_replay(monkeypatch):
    """Actual LangGraph dispatch: read, preview, reject, commit, replay, verify."""
    import json
    from langchain_core.messages import ToolMessage
    from acceptance_synthetic_business import SyntheticBusiness

    monkeypatch.setenv("DRAGONZPYDER_SYNTHETIC_TOOLS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "0")
    fake = SyntheticBusiness()
    fake.approvals.add("approved-test-1")
    model = ToolScript(responses=[
        scripted_call("lookup_inventory", {"sku": "coffee"}),
        scripted_call("simulate_order", {"sku": "coffee", "quantity": 2}),
        scripted_call("commit_order", {
            "sku": "coffee", "quantity": 2, "request_id": "order-1",
            "approval_id": "missing",
        }),
        scripted_call("commit_order", {
            "sku": "coffee", "quantity": 2, "request_id": "order-1",
            "approval_id": "approved-test-1",
        }),
        scripted_call("commit_order", {
            "sku": "coffee", "quantity": 2, "request_id": "order-1",
            "approval_id": "approved-test-1",
        }),
        scripted_call("lookup_order", {"request_id": "order-1"}),
        AIMessage(content="Simulated order completed; readback confirmed."),
    ])
    async def run():
        graph = build_frontier_agent(model, MemorySaver(), synthetic_tools=fake.tools())
        state = await graph.ainvoke(
            {"messages": [{"role": "user", "content": "Run simulated inventory workflow."}]},
            config={"configurable": {"thread_id": "synthetic-business-roundtrip"}},
        )
        receipts = [json.loads(m.content) for m in state["messages"]
                    if isinstance(m, ToolMessage) and m.name in {
                        "lookup_inventory", "simulate_order", "commit_order", "lookup_order"}]
        assert len(receipts) == 6
        assert receipts[0]["quantity"] == 7
        assert receipts[1]["requires_approval"] is True
        assert receipts[2]["code"] == "approval_required"
        assert receipts[3]["ok"] and receipts[3]["replayed"] is False
        assert receipts[4]["ok"] and receipts[4]["replayed"] is True
        assert receipts[5]["receipt"]["request_id"] == "order-1"
        assert fake.inventory["coffee"] == 5
        assert len(fake.receipts) == 1
        report = summarize_agent_result(state)
        assert report["objective_verified"] is False
        assert "commit_order" in report["successful_tools"]
    asyncio.run(run())


def test_simulated_business_denials_and_transient_recovery():
    """The simulated provider, not the model, enforces permissions and dedup."""
    import json
    from acceptance_synthetic_business import SyntheticBusiness
    fake = SyntheticBusiness(fail_next_commit=True)
    tools = {tool.name: tool for tool in fake.tools()}

    async def call(name, args):
        return json.loads(await tools[name].ainvoke(args))

    async def run():
        base = {"sku": "coffee", "quantity": 2, "request_id": "r-77",
                "approval_id": "auth-77"}
        denied = await call("commit_order", base)
        assert denied["code"] == "approval_required"
        assert fake.inventory["coffee"] == 7
        fake.approvals.add("auth-77")
        failure = await call("commit_order", base)
        assert failure["code"] == "transient_failure" and failure["retryable"]
        assert fake.inventory["coffee"] == 7
        accepted = await call("commit_order", base)
        assert accepted["ok"] and not accepted["replayed"]
        replay = await call("commit_order", base)
        assert replay["ok"] and replay["replayed"]
        conflict = await call("commit_order", {**base, "quantity": 3})
        assert conflict["code"] == "idempotency_conflict"
        assert fake.inventory["coffee"] == 5
        assert len(fake.receipts) == 1
    asyncio.run(run())


def test_synthetic_tools_must_be_explicitly_enabled(monkeypatch):
    import pytest
    from acceptance_synthetic_business import SyntheticBusiness
    monkeypatch.delenv("DRAGONZPYDER_SYNTHETIC_TOOLS_ENABLED", raising=False)
    with pytest.raises(ValueError, match="disabled"):
        build_frontier_agent(
            ToolScript(responses=[AIMessage(content="no action")]),
            MemorySaver(), synthetic_tools=SyntheticBusiness().tools(),
        )


def test_operly_real_graph_discover_execute_verify_with_http_broker(monkeypatch):
    """Actual Deep Agents tool loop using native HTTP broker contract (stub transport).

    Operly's separate CI verifies the real broker/Kernel/database contract.
    This test verifies model-to-transport orchestration; no live model or secrets.
    """
    import httpx
    import json
    from langchain_core.messages import ToolMessage
    from agent_platform.operly_readonly_tools import OperlyReadOnlyTools

    monkeypatch.setenv("DRAGONZPYDER_OPERLY_TOOLS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "0")
    calls = []

    def handler(request):
        calls.append((request.url.path, json.loads(request.content)))
        assert request.headers["x-operly-agent-lease"] == "lease-for-test"
        assert request.headers["authorization"] == "Bearer " + "s" * 48
        if request.url.path.endswith("/search"):
            query = calls[-1][1]["query"]
            spec = {
                "system.runtime.status": {
                    "id": "system.runtime.status", "risk": "read_only",
                    "description": "Runtime status", "input_schema": {
                        "type": "object", "properties": {},
                    },
                },
                "tasks.list": {
                    "id": "tasks.list", "risk": "read_only",
                    "description": "List personal tasks", "input_schema": {
                        "type": "object", "properties": {"limit": {"type": "integer"}},
                    },
                },
            }
            name = "tasks.list" if "tasks" in query else "system.runtime.status"
            return httpx.Response(200, json={"source": "operly", "tools": [spec[name]]})
        if request.url.path.endswith("/execute"):
            action = calls[-1][1]["capability_id"]
            if action == "tasks.list":
                return httpx.Response(200, json={"ok": True, "result": {
                    "tasks": [{"title": "Synthetic project follow-up", "status": "open"}]}})
            if action == "system.runtime.status":
                return httpx.Response(200, json={"ok": True, "result": {
                    "kernel_runtime_enabled": True, "scope_kind": "personal"}})
        raise AssertionError("Unexpected broker request")

    model = ToolScript(responses=[
        scripted_call("operly_search", {"query": "my tasks"}),
        scripted_call("operly_execute", {
            "capability_id": "tasks.list", "arguments": {"limit": 5},
        }),
        scripted_call("operly_search", {"query": "runtime status"}),
        scripted_call("operly_execute", {
            "capability_id": "system.runtime.status", "arguments": {},
        }),
        AIMessage(content="One synthetic open task; runtime is enabled."),
    ])

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            broker = OperlyReadOnlyTools(
                client=client, origin="https://operly.dragonzpyder.xyz",
                service_token="s" * 48, lease="lease-for-test",
            )
            graph = build_frontier_agent(
                model, MemorySaver(), delegated_tools=broker.langchain_tools(),
            )
            state = await graph.ainvoke({
                "messages": [{"role": "user", "content": "Find open tasks and runtime status"}],
            }, config={"configurable": {"thread_id": "native-platform-tool-acceptance"}})
            replies = [json.loads(m.content) for m in state["messages"]
                       if isinstance(m, ToolMessage) and m.name in {
                           "operly_search", "operly_execute"}]
            assert len(replies) == 4
            assert all(reply["ok"] for reply in replies)
            assert replies[1]["result"]["tasks"][0]["title"] == "Synthetic project follow-up"
            assert replies[3]["result"]["kernel_runtime_enabled"]
            assert [path.rsplit("/", 1)[-1] for path, _ in calls] == [
                "search", "execute", "search", "execute"]
            assert summarize_agent_result(state)["objective_verified"] is False
    asyncio.run(run())


def test_operly_broker_requires_discovery_and_fails_closed(monkeypatch):
    import json
    import httpx
    import pytest
    from agent_platform.operly_readonly_tools import (
        OperlyReadOnlyTools, OperlyBrokerError,
    )
    monkeypatch.delenv("DRAGONZPYDER_OPERLY_TOOLS_ENABLED", raising=False)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(
            lambda req: (_ for _ in ()).throw(
                AssertionError("Broker should not be called"))
        )) as client:
            broker = OperlyReadOnlyTools(
                client=client, origin="https://operly.dragonzpyder.xyz",
                service_token="s" * 48, lease="lease-for-test", max_calls=1,
            )
            tools = {t.name: t for t in broker.langchain_tools()}
            denied = json.loads(await tools["operly_execute"].ainvoke({
                "capability_id": "tasks.create", "arguments": {"title": "unsafe"},
            }))
            assert denied["error_code"] == "capability_not_discovered"
            with pytest.raises(ValueError, match="disabled"):
                build_frontier_agent(
                    ToolScript(responses=[AIMessage(content="No action")]),
                    MemorySaver(), delegated_tools=broker.langchain_tools(),
                )
            with pytest.raises(OperlyBrokerError):
                OperlyReadOnlyTools(
                    client=client, origin="http://attacker.example",
                    service_token="s" * 48, lease="lease-for-test",
                )
    asyncio.run(run())


def test_hatchet_delegates_via_api_and_rejects_bad_auth(monkeypatch):
    """Actual HTTP request shape with no external network or paid inference."""
    import json
    import httpx
    import pytest
    from agent_platform.jobs import AgentJobInput, delegate_agent_job_to_api
    monkeypatch.setenv("DRAGONZPYDER_AGENT_SERVICE_TOKEN", "z" * 48)
    monkeypatch.setenv("DRAGONZPYDER_HATCHET_AGENT_API_URL",
                       "http://dragonzpyder-api.railway.internal:8080/internal/agents/run")
    seen = []

    def handler(request):
        seen.append((request.url.path, json.loads(request.content)))
        assert request.headers["authorization"] == "Bearer " + "z" * 48
        data = json.loads(request.content)
        return httpx.Response(200, json={
            "thread_id": data["thread_id"], "answer": "API result"
        })

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await delegate_agent_job_to_api(
                AgentJobInput(thread_id="scheduled-test-1", prompt="Inspect test state"),
                client=client,
            )
            assert result["answer"] == "API result"
        assert len(seen) == 1
        monkeypatch.setenv("DRAGONZPYDER_HATCHET_AGENT_API_URL",
                           "https://bad-host.example/internal/agents/run")
        with pytest.raises(RuntimeError, match="not configured"):
            await delegate_agent_job_to_api(
                AgentJobInput(thread_id="scheduled-test-2", prompt="Do not execute"))
    asyncio.run(run())


def test_hatchet_cron_registration_is_explicit_and_staging_only(monkeypatch):
    """Uses Hatchet's own cron API, never installs an implicit recurring job."""
    import pytest
    from agent_platform.jobs import install_staging_agent_ping_cron, PingInput
    class FakeHatchetTask:
        def __init__(self):
            self.calls = []
        async def aio_create_cron(self, **kwargs):
            self.calls.append(kwargs)
            return {"ok": True}
    fake = FakeHatchetTask()

    async def run():
        monkeypatch.delenv("DRAGONZPYDER_STAGING_HATCHET_PING_CRON_ALLOWED",
                           raising=False)
        monkeypatch.setenv("DRAGONZPYDER_STAGE", "staging")
        with pytest.raises(RuntimeError, match="not authorized"):
            await install_staging_agent_ping_cron(fake)
        monkeypatch.setenv("DRAGONZPYDER_STAGING_HATCHET_PING_CRON_ALLOWED", "1")
        await install_staging_agent_ping_cron(fake)
        assert len(fake.calls) == 1
        assert fake.calls[0]["expression"] == "*/5 * * * *"
        assert isinstance(fake.calls[0]["input"], PingInput)
        monkeypatch.setenv("DRAGONZPYDER_STAGE", "production")
        with pytest.raises(RuntimeError, match="not authorized"):
            await install_staging_agent_ping_cron(fake)
        assert len(fake.calls) == 1
    asyncio.run(run())


def test_native_computer_tools_execute_multistep_graph_with_scoped_mock_runner(monkeypatch):
    """Actual Deep Agents graph, simulated VM transport; no allocation or model spend."""
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant, computer_tools
    from langchain_core.messages import AIMessage, ToolMessage
    from langgraph.checkpoint.memory import MemorySaver

    scope = ComputerScope("personal","owner-123","task-123")
    class Runner:
        files = {}
        calls = []
        async def create(self, **kwargs):
            assert kwargs["scope"] == scope
            self.calls.append("create")
            return {"id":"vm-123"}
        async def execute_authorized(self, *, sandbox_id, scope, tool_id, args):
            assert sandbox_id == "vm-123" and scope.principal_id == "owner-123"
            self.calls.append(tool_id)
            if tool_id == "files.write":
                self.files[args["path"]] = args["content"]
                return {"ok":True,"path":args["path"]}
            if tool_id == "python.exec":
                assert self.files["input.txt"] == "41"
                self.files["output.txt"] = "42"
                return {"ok":True,"exit_code":0,"stdout":"42"}
            if tool_id == "files.read":
                return {"ok":True,"content":self.files[args["path"]]}
            raise AssertionError(tool_id)
        async def destroy_authorized(self, sandbox_id, *, scope):
            assert sandbox_id == "vm-123" and scope.principal_id == "owner-123"
            self.calls.append("destroy")
            return {"destroyed":True}

    async def scenario():
        runner = Runner()
        run = ComputerRun(runner,ComputerRunGrant(scope,max_calls=3))
        graph = build_frontier_agent(ToolScript(responses=[
            scripted_call("computer_write_file",{"path":"input.txt","content":"41"}),
            scripted_call("computer_python",{"code":"from pathlib import Path; Path('output.txt').write_text(str(int(Path('input.txt').read_text())+1))"}),
            scripted_call("computer_read_file",{"path":"output.txt"}),
            AIMessage(content="The computed output is 42."),
        ]),MemorySaver(),computer_run=run)
        assert runner.calls == []
        try:
            result = await graph.ainvoke(
                {"messages":[{"role":"user","content":"Compute and inspect the result"}]},
                config={"configurable":{"thread_id":"offline-computer-run"},"recursion_limit":128})
            messages = [m for m in result["messages"] if isinstance(m,ToolMessage)]
            assert len(messages) == 3 and all(m.status == "success" for m in messages)
            assert runner.files["output.txt"] == "42"
            assert "vm-123" not in str(messages)
            assert result["messages"][-1].content == "The computed output is 42."
        finally:
            assert await run.close()
        assert runner.calls == ["create","files.write","python.exec","files.read","destroy"]

    monkeypatch.setenv("DRAGONZPYDER_SYNTHETIC_TOOLS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED","0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED","0")
    asyncio.run(scenario())


def test_computer_run_never_replays_uncertain_allocation_and_cleans_known_session():
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant
    import pytest
    scope = ComputerScope("personal","owner-123","task-123")
    class Runner:
        creates=0
        calls=0
        destroys=0
        async def create(self,**kwargs):
            self.creates+=1
            return {"id":"vm-123"}
        async def execute_authorized(self,**kwargs):
            self.calls+=1
            raise TimeoutError()
        async def destroy_authorized(self,*args,**kwargs):
            self.destroys+=1
            return {"destroyed":True}
    async def scenario():
        transport=Runner()
        run=ComputerRun(transport,ComputerRunGrant(scope))
        with pytest.raises(TimeoutError):
            await run.execute("python.exec",{"code":"print(1)"})
        with pytest.raises(RuntimeError):
            await run.execute("python.exec",{"code":"print(1)"})
        assert await run.close()
        assert await run.close()
        assert (transport.creates,transport.calls,transport.destroys)==(1,1,1)

        class LostAllocation(Runner):
            async def create(self,**kwargs):
                self.creates+=1
                raise TimeoutError()
        lost=LostAllocation()
        run=ComputerRun(lost,ComputerRunGrant(scope))
        with pytest.raises(TimeoutError):
            await run.execute("files.list",{})
        with pytest.raises(RuntimeError):
            await run.execute("files.list",{})
        assert not await run.close()
        assert (lost.creates,lost.calls,lost.destroys)==(1,0,0)
    asyncio.run(scenario())


def test_computer_acceptance_requires_actual_export_publication_checkpoint_and_cleanup(monkeypatch):
    import base64
    import hashlib
    import pytest
    import acceptance_computer as acceptance
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant
    from langgraph.checkpoint.memory import InMemorySaver

    monkeypatch.setattr(acceptance,"fixture",lambda:("[2,3]",b"13\n"))
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED","0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED","0")
    scope=ComputerScope("personal","acceptance-owner","acceptance-session")

    class Runner:
        def __init__(self,bad_export=False,bad_cleanup=False):
            self.files={}
            self.calls=[]
            self.bad_export=bad_export
            self.bad_cleanup=bad_cleanup
        async def create(self,**kwargs):
            self.calls.append("create")
            assert kwargs["scope"]==scope
            return {"id":"sandbox-acceptance"}
        async def execute_authorized(self,*,sandbox_id,scope,tool_id,args):
            self.calls.append(tool_id)
            if tool_id=="files.write":
                self.files[args["path"]]=args["content"]
                return {"ok":True}
            if tool_id=="python.exec":
                assert self.files["input.json"]=="[2,3]"
                self.files["result.txt"]="13\n"
                return {"ok":True,"exit_code":0,"stdout":"13"}
            if tool_id=="files.read":
                return {"ok":True,"content":self.files[args["path"]]}
            if tool_id=="artifact.export":
                data=b"14\n" if self.bad_export else self.files["result.txt"].encode()
                return {"ok":True,"path":args["path"],"size_bytes":len(data),
                        "sha256":hashlib.sha256(data).hexdigest(),
                        "content_base64":base64.b64encode(data).decode()}
            raise AssertionError(tool_id)
        async def destroy_authorized(self,*args,**kwargs):
            self.calls.append("destroy")
            return {"destroyed":not self.bad_cleanup}

    async def scenario(bad_export=False,bad_publication=False,bad_cleanup=False,bad_answer=False):
        runner=Runner(bad_export,bad_cleanup)
        run=ComputerRun(runner,ComputerRunGrant(scope,max_calls=4))
        model=ToolScript(responses=[
            scripted_call("computer_write_file",{"path":"input.json","content":"[2,3]"}),
            scripted_call("computer_python",{"code":"compute"}),
            scripted_call("computer_read_file",{"path":"result.txt"}),
            AIMessage(content="The integer is "+("14" if bad_answer else "13")),
        ])
        published={}
        async def publish(case_id,name,data):
            published[case_id]=bytes(data)
            return case_id,b"wrong" if bad_publication else published[case_id]
        score=await acceptance.verify_computer_objective(
            model=model,checkpointer=InMemorySaver(),run=run,publish_and_readback=publish)
        assert runner.calls[-1]=="destroy"
        return score,published

    good,stored=asyncio.run(scenario())
    assert good["objective_verified"] and good["status"]=="verified_slice"
    assert stored[good["case_id"]]==b"13\n"
    for kwargs in ({"bad_export":True},{"bad_publication":True},
                   {"bad_cleanup":True},{"bad_answer":True}):
        score,_=asyncio.run(scenario(**kwargs))
        assert score["status"]=="incomplete" and not score["objective_verified"]


def test_direct_binding_real_graph_executes_one_reviewed_read_and_keeps_catalog():
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage, ToolMessage
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.harness import build_frontier_agent
    from agent_platform.mcp_managed_catalog import direct_read_tools
    from test_universal_mcp_catalog import McpRunCatalog, entry, SCHEMA, catalog_tools

    class Catalog(McpRunCatalog):
        def __init__(self):
            super().__init__([entry("archive", "document.list")])
            self.descriptions = []
            self.calls = []

        async def describe(self, provider_id, tool_name):
            self._one(provider_id, tool_name)
            self.descriptions.append((provider_id, tool_name))
            return {"provider_id":provider_id, "tool_name":tool_name,
                    "input_schema":SCHEMA, "schema_sha256":"a"*64,
                    "description":"Find records"}

        async def invoke(self, provider_id, tool_name, arguments, schema_sha256):
            self._one(provider_id, tool_name)
            assert schema_sha256 == "a"*64
            assert arguments == {"query":"physics"}
            self.calls.append((provider_id,tool_name,arguments))
            return {"receipt":{"status":"completed"},"result":{"records":[1]},
                    "objective_verified":False}

    class Scripted(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    async def run():
        catalog = Catalog()
        direct = await direct_read_tools(catalog, "list documents")
        assert len(direct) == 1
        assert len(catalog.descriptions) == 1
        assert catalog.calls == []
        alias = direct[0].name
        model = Scripted(responses=[
            AIMessage(content="", tool_calls=[{"name":alias,
                "args":{"query":"physics"},"id":"direct-read"}]),
            AIMessage(content="One matching record."),
        ])
        graph = build_frontier_agent(model, MemorySaver(),
                                    delegated_tools=catalog_tools(catalog)+direct)
        state = await graph.ainvoke(
            {"messages":[{"role":"user","content":"List physics documents"}]},
            config={"configurable":{"thread_id":"direct-read-graph"},"recursion_limit":128})
        tool_messages = [m for m in state["messages"] if isinstance(m,ToolMessage)]
        assert len(tool_messages) == 1 and tool_messages[0].name == alias
        assert tool_messages[0].status == "success"
        assert catalog.calls == [("archive","document.list",{"query":"physics"})]
        assert state["messages"][-1].content == "One matching record."

    import os
    from unittest.mock import patch
    with patch.dict(os.environ, {"DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED":"1",
                    "DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED":"0",
                    "DRAGONZPYDER_AGENT_QUICKJS_ENABLED":"0"}):
        asyncio.run(run())


def test_programmatic_mcp_reads_use_real_quickjs_graph_and_shared_quota(monkeypatch):
    """The actual interpreter calls reviewed tools; no model/provider spend."""
    import re
    from langchain_core.messages import ToolMessage
    from langchain_core.tools import tool
    from agent_platform.mcp_managed_catalog import ManagedMcpRunCatalog,_direct_read_tool
    from agent_platform.mcp_broker import CatalogGrant,McpGrant

    catalog=ManagedMcpRunCatalog([CatalogGrant(
        McpGrant("archive","https://archive.example.com/mcp",
                 frozenset({"archive.example.com"}),{},frozenset({"lookup"})),
        frozenset({"lookup"}),"Search documents")],
        owner="test-owner",manager=object(),scheduled=False)
    calls=[]
    async def fake_read(provider,capability,arguments,digest):
        calls.append(arguments["q"])
        return {"receipt":{"status":"completed"},"result":{"query":arguments["q"]}}
    monkeypatch.setattr(catalog,"_invoke",fake_read)
    catalog._remaining["invoke"]=2
    read=_direct_read_tool(catalog,{
        "provider_id":"archive","tool_name":"lookup","schema_sha256":"a"*64,
        "input_schema":{"type":"object","properties":{"q":{"type":"string"}},"required":["q"]},
        "description":"Read matching documents"})
    @tool
    def forbidden_write(text:str)->str:
        """An unrelated test capability that must never enter QuickJS."""
        raise AssertionError("Unauthorized programmatic write")
    # Upstream QuickJS exposes camelCase host names. Access the one
    # allowlisted name dynamically to avoid depending on alias casing.
    code = (
        'const names = Object.keys(tools); '
        'if (names.length !== 1 || names.includes("forbiddenWrite")) throw Error("bad allowlist"); '
        'const read = tools[names[0]]; '
        'const a = await read({q:"alpha"}); const b = await read({q:"beta"}); '
        'JSON.stringify([a,b]);'
    )
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_PROGRAMMATIC_READS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED","0")
    async def run():
        graph=build_frontier_agent(ToolScript(responses=[
            scripted_call("eval",{"code":code}),
            AIMessage(content="Two reads returned."),
        ]),MemorySaver(),delegated_tools=[read,forbidden_write])
        state=await graph.ainvoke(
            {"messages":[{"role":"user","content":"Compare alpha and beta"}]},
            config={"configurable":{"thread_id":"programmatic-read-test"},"recursion_limit":128})
        result=[m for m in state["messages"] if isinstance(m,ToolMessage) and m.name=="eval"]
        assert len(result)==1
        assert calls==["alpha","beta"],str(result[0].content)
        assert "alpha" in str(result[0].content) and "beta" in str(result[0].content)
        denied=await read.ainvoke({"type":"tool_call","id":"over-budget","name":read.name,"args":{"q":"gamma"}})
        assert denied.status=="error" and calls==["alpha","beta"]
    asyncio.run(run())


def test_search_budget_denies_sixth_call_but_preserves_final_answer(monkeypatch):
    import json
    from langchain_core.messages import ToolMessage
    from agent_platform import web_research
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "0")
    calls=[]
    async def search(query, **kwargs):
        calls.append(query)
        return {"query":query,"provider":"mock","results":[{"title":query,"url":"https://example.org/"+query.replace(" ","-"),"snippet":"Synthetic evidence"}]}
    monkeypatch.setattr(web_research,"search_sources",search)
    model=ToolScript(responses=[*[scripted_call("web_search",{"query":f"distinct topic {i}"}) for i in range(6)],AIMessage(content="Five search results; additional sources not verified.")])
    async def scenario():
        agent=build_frontier_agent(model,MemorySaver())
        state=await agent.ainvoke({"messages":[{"role":"user","content":"Compare distinct topics"}]},config={"configurable":{"thread_id":"search-cap-regression"},"recursion_limit":128})
        assert len(calls)==5
        assert state["messages"][-1].content=="Five search results; additional sources not verified."
        assert summarize_agent_result(state)["objective_verified"] is False
    asyncio.run(scenario())


def test_real_graph_reads_only_search_granted_source(monkeypatch):
    from agent_platform import web_research as w
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED","0")
    url="https://example.org/source"
    calls=[]
    async def search(query,**kwargs):return {"results":[{"url":url,"title":"Synthetic evidence source"}]}
    async def fetch(value):calls.append(value);return {"ok":True,"url":value,"text":"Synthetic fact 391"}
    monkeypatch.setattr(w,"search_sources",search);monkeypatch.setattr(w,"fetch_source",fetch)
    model=ToolScript(responses=[scripted_call("web_search",{"query":"synthetic evidence"}),scripted_call("web_fetch",{"url":url}),AIMessage(content="The source reports 391.")])
    async def run():
        state=await build_frontier_agent(model,MemorySaver()).ainvoke({"messages":[{"role":"user","content":"Research synthetic evidence"}]},config={"configurable":{"thread_id":"source-read-test"}})
        report=summarize_agent_result(state)
        assert calls==[url] and report["status"]=="completed"
        assert "web_fetch" in report["successful_tools"] and report["objective_verified"] is False
        from langchain_core.messages import ToolMessage
        import json
        evidence=[json.loads(m.content) for m in state["messages"] if isinstance(m,ToolMessage) and m.name=="web_search"]
        assert evidence[0]["source_reads"][0]["text"]=="Synthetic fact 391"
    asyncio.run(run())


def test_bootstrap_failure_preserves_vm_for_cleanup_and_does_not_replay():
    import pytest
    from agent_platform.computer import AllocationCleanupUnconfirmed, ComputerScope
    from agent_platform.computer_run import ComputerRun,ComputerRunGrant
    class Transport:
        creates=0
        destroys=0
        async def create(self,**kw):
            self.creates+=1
            raise AllocationCleanupUnconfirmed("sandbox-test",85)
        async def destroy_authorized(self,sandbox_id,*,scope):
            assert sandbox_id=="sandbox-test"
            self.destroys+=1
            return {"destroyed":True}
    async def exercise():
        transport=Transport()
        run=ComputerRun(transport,ComputerRunGrant(ComputerScope("personal","owner-test","session-test")))
        with pytest.raises(AllocationCleanupUnconfirmed):
            await run.execute("python.exec",{})
        assert run.bootstrap_exit_code==85
        with pytest.raises(RuntimeError):
            await run.execute("python.exec",{})
        assert await run.close()
        assert transport.creates==transport.destroys==1
    asyncio.run(exercise())


def test_real_graph_mixed_native_mcp_surface_batch_overlaps(monkeypatch):
    """Actual Deep Agents dispatch and MCP quota, synthetic remote transport only."""
    from langchain_core.messages import ToolMessage
    from langchain_core.tools import tool
    from agent_platform.mcp_managed_catalog import ManagedMcpRunCatalog, _direct_read_tool
    from agent_platform.mcp_broker import CatalogGrant, McpGrant

    monkeypatch.setenv("DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_SYNTHETIC_TOOLS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED","0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED","0")
    monkeypatch.setenv("DRAGONZPYDER_MCP_PROGRAMMATIC_READS_ENABLED","0")
    async def run():
        ids=("archive","records")
        catalog=ManagedMcpRunCatalog([
            CatalogGrant(McpGrant(p,"https://"+p+".example.com/mcp",
                frozenset({p+".example.com"}),{},frozenset({"lookup"})),
                frozenset({"lookup"}),"Synthetic read-only records") for p in ids],
            owner="mixed-test-owner",manager=object(),scheduled=False)
        catalog._remaining["invoke"]=2
        entered=set()
        all_entered=asyncio.Event()
        async def barrier(name):
            entered.add(name)
            if entered=={"archive","records","native"}:
                all_entered.set()
            await asyncio.wait_for(all_entered.wait(),timeout=10)
        async def fake_read(provider,capability,arguments,digest):
            catalog._one(provider,capability)
            assert digest=="a"*64
            await barrier(provider)
            return {"receipt":{"status":"completed"},"result":{"source":provider,"query":arguments["q"]}}
        monkeypatch.setattr(catalog,"_invoke",fake_read)
        @tool
        async def fixture_native_read()->str:
            """Read a synthetic local record without changing state."""
            await barrier("native")
            return "native-result"
        reads=[_direct_read_tool(catalog,{
            "provider_id":p,"tool_name":"lookup","schema_sha256":"a"*64,
            "input_schema":{"type":"object","properties":{"q":{"type":"string"}},"required":["q"]},
            "description":"Read fixture records"}) for p in ids]
        calls=[{"name":t.name,"args":{"q":"physics"},"id":"mcp-"+p} for p,t in zip(ids,reads)]
        calls.extend([{"name":"fixture_native_read","args":{},"id":"native"},
                      {"name":"surface_web_describe","args":{},"id":"surface"}])
        graph=build_frontier_agent(ToolScript(responses=[AIMessage(content="",tool_calls=calls),
            AIMessage(content="The independent records returned.")]),MemorySaver(),
            delegated_tools=reads,synthetic_tools=[fixture_native_read],client_surface="web")
        state=await asyncio.wait_for(graph.ainvoke({"messages":[{"role":"user","content":"Compare records and choose a presentation."}]},
            config={"configurable":{"thread_id":"mixed-parallel-graph"},"recursion_limit":128,"max_concurrency":4}),timeout=30)
        results={m.tool_call_id:m for m in state["messages"] if isinstance(m,ToolMessage)}
        assert set(results)=={"mcp-archive","mcp-records","native","surface"}
        assert all(m.status=="success" for m in results.values())
        assert entered=={"archive","records","native"}
        assert "native-result" in str(results["native"].content)
        assert "schema_version" in str(results["surface"].content)
        assert "archive" in str(results["mcp-archive"].content)
        assert "records" in str(results["mcp-records"].content)
        assert catalog._remaining["invoke"]==0
        denied=await reads[0].ainvoke({"type":"tool_call","id":"over-budget","name":reads[0].name,"args":{"q":"extra"}})
        assert denied.status=="error"
    asyncio.run(run())


def test_computer_only_uses_one_workspace_and_exact_model_tools(tmp_path, monkeypatch):
    """Exercise the real file middleware and graph with a disposable runner fixture."""
    import subprocess

    from pydantic import Field
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_artifacts import ComputerArtifacts
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant
    from agent_platform.harness import build_computer_harness
    from agent_platform.computer_filesystem import ComputerFilesystem

    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "1")
    scope = ComputerScope("personal", "owner-computer", "unified-test")
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    class RecordingModel(ToolScript):
        exposed: list = Field(default_factory=list)

        def bind_tools(self, tools, **kwargs):
            self.exposed.append({getattr(tool, "name", None) for tool in tools})
            return self

    class ComputerFixture(ComputerRun):
        async def execute(self, operation, args):
            if operation == "files.write":
                assert args["path"] == "input.txt"
                (workspace / args["path"]).write_text(args["content"], encoding="utf-8")
                return {"ok": True}
            if operation == "files.read":
                assert args["path"] == "output.txt"
                return {"ok": True, "content": (workspace / args["path"]).read_text(encoding="utf-8")}
            assert operation == "python.exec" and args["cwd"] == "."
            result = subprocess.run([sys.executable, "-I", "-c", args["code"]],
                                    cwd=workspace, capture_output=True, text=True, timeout=5)
            return {"ok": True, "exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}

    async def run():
        computer = ComputerFixture(object(), ComputerRunGrant(scope))
        files = ComputerFilesystem(computer)
        assert (await files.awrite("/other/secret.txt", "outside")).error
        assert (await files.awrite("/workspace/../secret.txt", "outside")).error

        attachment_binding = ComputerArtifacts(
            run=computer, db_factory=lambda: None, owner=scope.principal_id, run_id=uuid4(), allowed_ids=(),
        )
        model = RecordingModel(responses=[
            scripted_call("write_file", {"file_path": "/workspace/input.txt", "content": "21"}),
            scripted_call("computer_python", {"code": "from pathlib import Path; "
                "Path('output.txt').write_text(str(int(Path('input.txt').read_text()) * 2))"}),
            scripted_call("edit_file", {"file_path": "/workspace/output.txt", "old_string": "42", "new_string": "43"}),
            scripted_call("read_file", {"file_path": "/workspace/output.txt"}),
            scripted_call("task", {"description": "Delegate this task", "subagent_type": "general-purpose"}),
            AIMessage(content="The shared file contains 43."),
        ])
        graph = build_computer_harness(model, MemorySaver(), computer_run=computer,
                                       computer_artifacts=attachment_binding)
        config = {"configurable": {"thread_id": "computer-only"}}
        result = await graph.ainvoke({"messages": [("user", "Compute and read the result.")]}, config=config)
        assert model.exposed and all(names == {
            "ls", "read_file", "write_file", "edit_file", "glob", "grep",
            "computer_python", "computer_shell", "computer_import_attachment", "computer_publish_file", "web_search", "web_fetch",
        } for names in model.exposed)
        report = summarize_agent_result(result)
        assert report["successful_tools"] == ["write_file", "computer_python", "edit_file", "read_file"]
        assert "task" in report["failed_tool_names"]
        assert "/workspace/input.txt" not in result.get("files", {})
        assert (workspace / "output.txt").read_text(encoding="utf-8") == "43"

        no_computer_model = RecordingModel(responses=[AIMessage(content="No computer needed.")])
        no_computer_graph = build_computer_harness(no_computer_model, MemorySaver())
        await no_computer_graph.ainvoke({"messages": [("user", "Say hello.")]},
                                        config={"configurable": {"thread_id": "computer-disabled"}})
        assert all(names == {"web_search", "web_fetch"} for names in no_computer_model.exposed)

    asyncio.run(run())


def test_computer_profile_web_tools_are_scoped_and_independent(monkeypatch):
    """Only two web primitives; no VM, ungranted URL, or specialist dispatch."""
    import json
    from langchain_core.messages import ToolMessage
    from pydantic import Field
    from agent_platform import web_research as w
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant
    from agent_platform.harness import build_computer_harness

    url = "https://example.org/source"
    calls = []
    async def search(query, **kwargs):
        calls.append(("search", query))
        return {"results": [{"url": url, "title": "Test evidence source"}]}
    async def fetch(value):
        calls.append(("fetch", value))
        return {"ok": True, "url": value, "text": "Test source says 391."}
    monkeypatch.setattr(w, "search_sources", search)
    monkeypatch.setattr(w, "fetch_source", fetch)

    class RecordingModel(ToolScript):
        exposed: list = Field(default_factory=list)
        def bind_tools(self, tools, **kwargs):
            self.exposed.append({getattr(tool, "name", None) for tool in tools})
            return self

    async def run():
        for i, (search_on, fetch_on, failed_computer, expected) in enumerate([
            ("1", "1", False, {"web_search", "web_fetch"}),
            ("1", "1", True, {"web_search", "web_fetch"}),
            ("1", "0", False, {"web_search"}),
            ("0", "1", False, set()),
        ]):
            monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", search_on)
            monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED", fetch_on)
            calls.clear()
            run = None
            if failed_computer:
                run = ComputerRun(object(), ComputerRunGrant(ComputerScope("personal", "owner", "test")))
                run.failure_code = "computer_operation_unconfirmed"
            steps = []
            if "web_search" in expected:
                steps.append(scripted_call("web_search", {"query": "test evidence"}))
            if "web_fetch" in expected:
                steps.extend([scripted_call("web_fetch", {"url": url}),
                              scripted_call("web_fetch", {"url": "https://other.example.org/ungranted"})])
            steps.append(AIMessage(content="Done."))
            model = RecordingModel(responses=steps)
            state = await build_computer_harness(model, MemorySaver(), computer_run=run).ainvoke(
                {"messages": [("user", "Research only when permitted.")]},
                config={"configurable": {"thread_id": f"scoped-web-{i}"}})
            if expected:
                assert model.exposed and all(names == expected for names in model.exposed)
            else:
                assert all(not names for names in model.exposed)
            assert calls == ([("search", "test evidence")] if search_on == "1" else []) + (
                [("fetch", url)] if "web_fetch" in expected else [])
            if "web_fetch" in expected:
                reads = [json.loads(m.content) for m in state["messages"] if isinstance(m, ToolMessage) and m.name == "web_fetch"]
                assert reads[0]["text"] == "Test source says 391."
                assert reads[1]["error_code"] == "source_url_not_granted"
    asyncio.run(run())


def test_foreground_mcp_read_primitives_redirect_actions_without_dispatch():
    from langchain_core.tools import tool
    from agent_platform.mcp_broker import catalog_tools

    calls = []

    class Catalog:
        def search(self, query, *, limit):
            return [{"provider_id":"alias","tool_name":"read_item"}]

        async def describe(self, provider_id, tool_name):
            calls.append(("read-describe", provider_id, tool_name))
            return {"permission":"reviewed_read_only","input_schema":{}}

        async def invoke(self, provider_id, tool_name, arguments, schema_sha256):
            calls.append(("read-invoke", provider_id, tool_name))
            return {"result":"read"}

    @tool
    async def describe_mcp_action(provider_id: str, tool_name: str) -> dict:
        """Only inspect a mutation schema."""
        calls.append(("action-describe", provider_id, tool_name))
        return {"input_schema":{"type":"object"},"permission":"exact_user_approval_required"}

    async def run():
        bound={t.name:t for t in catalog_tools(Catalog(), action_describe=describe_mcp_action,
              action_candidate=lambda alias,name:(alias,name)==("alias","write_item"))}
        args={"provider_id":"alias","tool_name":"write_item"}
        info=await bound["describe_tool"].ainvoke(args)
        assert info["execution_route"]=="action"
        assert info["next_tool"]=="prepare_mcp_action"
        assert info["permission"]=="exact_user_approval_required"
        denied=await bound["invoke_tool"].ainvoke({**args,"arguments":{},"schema_sha256":"0"*64})
        assert denied["executed"] is False and denied["error_code"]=="mcp_action_requires_prepare"
        assert calls==[("action-describe","alias","write_item")]
        read={**args,"tool_name":"read_item"}
        assert (await bound["describe_tool"].ainvoke(read))["permission"]=="reviewed_read_only"
        assert (await bound["invoke_tool"].ainvoke({**read,"arguments":{},"schema_sha256":"0"*64}))["result"]=="read"
        assert calls[-2:]==[("read-describe","alias","read_item"),("read-invoke","alias","read_item")]
    asyncio.run(run())


def test_universal_workflow_primitive_is_only_workflow_schema_in_reduced_chat(monkeypatch):
    from pydantic import Field
    from langchain_core.tools import tool
    from agent_platform.harness import build_computer_harness
    from agent_platform.workflow_primitive import recovery_route
    from agent_platform.tool_outcomes import tool_outcome
    from langchain_core.messages import ToolMessage

    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED","1")
    monkeypatch.delenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED",raising=False)
    observed=[]
    class RecordingModel(ToolScript):
        exposed: list = Field(default_factory=list)
        def bind_tools(self,tools,**kwargs):
            self.exposed.append({getattr(t,"name",None) for t in tools})
            return self

    @tool
    async def schedule_cron_workflow(expression_utc: str) -> dict:
        """Fixture cron proposal."""
        observed.append(expression_utc)
        return {"status":"waiting_for_approval","draft_id":"fixture"}

    @tool
    async def prepare_event_workflow(event_type: str) -> dict:
        """Fixture event proposal."""
        observed.append(event_type)
        return {"state":"draft"}

    async def run():
        model=RecordingModel(responses=[
            scripted_call("workflow",{"operation":"discover","kind":"cron","arguments":{"query":"count"}}),
            scripted_call("workflow",{"operation":"create","kind":"cron","arguments":{"expression_utc":"0 9 * * *"}}),
            AIMessage(content="Review the proposal."),
        ])
        from agent_platform.workflow_state import state_tools
        async def discover_candidates():
            return state_tools()
        graph=build_computer_harness(model,MemorySaver(),workflow_tools=[schedule_cron_workflow,prepare_event_workflow],
            workflow_discover=discover_candidates)
        result=await graph.ainvoke({"messages":[("user","Schedule recurring work.")]},
                                  config={"configurable":{"thread_id":"universal-workflow"}})
        assert model.exposed and all(names=={"workflow"} for names in model.exposed)
        assert observed==["0 9 * * *"]
        receipts=[m for m in result["messages"] if getattr(m,"name",None)=="workflow"]
        assert len(receipts)==2
        assert tool_outcome(receipts[-1])=="approval_required"
        assert "workflow_state_count" in receipts[0].content
        assert recovery_route({"operation":"create","kind":"cron"})=="schedule_cron_workflow"
        assert recovery_route({"operation":"discover"})=="discover_workflow_tools"
        assert recovery_route({"operation":"create","kind":"event"})=="prepare_event_workflow"
        assert tool_outcome(ToolMessage(name="workflow",tool_call_id="x",content='{"state":"draft"}'))=="approval_required"
    asyncio.run(run())


def test_background_single_agent_does_not_construct_specialists(monkeypatch):
    from agent_platform import harness,runtime
    captured={}
    def build(model,checker,**kwargs):
        captured.update(kwargs)
        return "single"
    def forbidden(**kwargs):
        raise AssertionError("Specialist model construction is forbidden")
    monkeypatch.setattr(harness,"build_frontier_agent",build)
    monkeypatch.setattr(runtime,"model_client",forbidden)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_ANALYST_MODEL_ID","test-model")
    assert runtime.build_agent(object(),object(),single_agent=True)=="single"
    assert captured["single_agent"] is True and captured["specialist_models"] is None


def test_universal_finite_preserves_injected_runtime_and_nested_phase_validation():
    import pytest
    from langchain.tools import ToolRuntime
    from langchain_core.tools import tool
    from agent_platform.native_workflows import DispatchPhase
    from agent_platform.workflow_primitive import workflow_primitive
    from types import SimpleNamespace
    from langchain_core.tools import ToolException
    marker=SimpleNamespace(state={"files":{"fixture":"value"}})
    calls=[]
    async def schedule_workflow(objective: str, phases: list[DispatchPhase], runtime: ToolRuntime) -> dict:
        """Fixture finite proposal with injected runtime."""
        assert runtime is marker and isinstance(phases[0],DispatchPhase)
        calls.append(objective)
        return {"status":"waiting_for_approval"}
    # This test module uses postponed annotations; resolve closure-local types before tool compilation.
    schedule_workflow.__annotations__={"objective":str,"phases":list[DispatchPhase],"runtime":ToolRuntime,"return":dict}
    primitive=workflow_primitive([tool(schedule_workflow)])
    args={"objective":"Later","phases":[{"id":"step","objective":"Say hello","required_artifact_names":[],"expected_answer":"hello"}]}
    async def run():
        result=await primitive.coroutine(operation="create",kind="finite",arguments=args,runtime=marker)
        assert result["status"]=="waiting_for_approval"
        with pytest.raises(ToolException):
            await primitive.coroutine(operation="create",kind="finite",arguments={**args,"owner_id":"other"},runtime=marker)
        with pytest.raises(ToolException):
            await primitive.coroutine(operation="create",kind="event",arguments=args,runtime=marker)
    asyncio.run(run())
    assert calls==["Later"]


def test_reduced_personal_graph_exposes_only_one_mcp_tool(monkeypatch):
    from langchain_core.tools import tool
    from pydantic import Field
    from agent_platform.harness import build_computer_harness

    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED", "0")
    calls = []

    @tool
    def search_tools(query: str) -> list:
        """Search authorized capabilities."""
        calls.append(query)
        return [{"provider_id": "account", "tool_name": "get_message"}]

    @tool
    async def describe_tool(provider_id: str, tool_name: str) -> dict:
        """Describe authorized capabilities."""
        return {"permission": "reviewed_read_only", "schema_sha256": "a" * 64}

    class RecordingModel(ToolScript):
        exposed: list = Field(default_factory=list)

        def bind_tools(self, tools, **kwargs):
            self.exposed.append({getattr(item, "name", None) for item in tools})
            return self

    async def run():
        model = RecordingModel(responses=[AIMessage(content="Hello!")])
        graph = build_computer_harness(model, MemorySaver(), delegated_tools=[search_tools, describe_tool])
        await graph.ainvoke({"messages": [("user", "Hi there")]},
                           config={"configurable": {"thread_id": "mcp-greeting"}})
        assert model.exposed and all(names == {"mcp"} for names in model.exposed)
        assert calls == []

        model = RecordingModel(responses=[
            scripted_call("mcp", {"operation": "search_tools", "arguments": {"query": "gmail"}}),
            AIMessage(content="I found a capability."),
        ])
        graph = build_computer_harness(model, MemorySaver(), delegated_tools=[search_tools, describe_tool])
        result = await graph.ainvoke({"messages": [("user", "Find my Gmail capabilities.")]},
                                    config={"configurable": {"thread_id": "mcp-discovery"}})
        assert model.exposed and all(names == {"mcp"} for names in model.exposed)
        assert calls == ["gmail"]
        assert summarize_agent_result(result)["successful_tools"] == ["mcp"]

        # Both PRs must coexist without restoring the old MCP schemas or
        # requiring a Computer. The greeting has no capability side effects.
        monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "1")
        monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED", "1")
        from agent_platform import web_research
        url = "https://example.org/source"
        web_calls = []
        async def search(query, **kwargs):
            web_calls.append(("search", query))
            return {"results": [{"url": url, "title": "Test evidence source"}]}
        async def fetch(value):
            web_calls.append(("fetch", value))
            return {"ok": True, "url": value, "text": "Test evidence: 391."}
        monkeypatch.setattr(web_research, "search_sources", search)
        monkeypatch.setattr(web_research, "fetch_source", fetch)
        expected = {"mcp", "web_search", "web_fetch"}
        model = RecordingModel(responses=[AIMessage(content="Hello!")])
        graph = build_computer_harness(model, MemorySaver(), delegated_tools=[search_tools, describe_tool])
        await graph.ainvoke({"messages": [("user", "Hi there")]},
                           config={"configurable": {"thread_id": "combined-greeting"}})
        assert model.exposed and all(names == expected for names in model.exposed)
        assert calls == ["gmail"] and not web_calls

        model = RecordingModel(responses=[
            scripted_call("mcp", {"operation": "search_tools", "arguments": {"query": "gmail"}}),
            scripted_call("web_search", {"query": "test evidence"}),
            scripted_call("web_fetch", {"url": url}),
            AIMessage(content="I found both capabilities and public evidence."),
        ])
        graph = build_computer_harness(model, MemorySaver(), delegated_tools=[search_tools, describe_tool])
        result = await graph.ainvoke({"messages": [("user", "Discover Gmail tools and research the web.")]},
                                    config={"configurable": {"thread_id": "combined-tools"}})
        assert model.exposed and all(names == expected for names in model.exposed)
        assert calls == ["gmail", "gmail"]
        assert web_calls == [("search", "test evidence"), ("fetch", url)]
        assert summarize_agent_result(result)["successful_tools"] == ["mcp", "web_search", "web_fetch"]

    asyncio.run(run())


def test_reduced_profile_all_primitives_coexist_without_computer(monkeypatch):
    import json
    from pydantic import Field
    from langchain_core.tools import tool
    from agent_platform.harness import build_computer_harness
    from agent_platform.capability_hub import with_workflow_contract
    from agent_platform.mcp_managed_catalog import MCP_READ_WORKFLOW_CONTRACTS

    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED", "1")
    calls = []

    @tool
    async def describe_tool(provider_id: str, tool_name: str) -> dict:
        """Describe a reviewed recorded MCP capability."""
        calls.append(("mcp", provider_id, tool_name))
        return {"permission": "reviewed_read_only", "schema_sha256": "a" * 64}

    @tool
    async def prepare_event_workflow(event_type: str, max_runs: int | None = None) -> dict:
        """Fixture event proposal; null run count means indefinite."""
        calls.append(("event", event_type, max_runs))
        return {"state": "draft"}

    @tool
    async def discover_events(query: str = "") -> dict:
        """Fixture native event metadata."""
        return {"events": [{"type": "library.file.generated"}, {"type": "api.post:/v2/personal/projects"}]}

    class RecordingModel(ToolScript):
        exposed: list = Field(default_factory=list)

        def bind_tools(self, tools, **kwargs):
            self.exposed.append({getattr(item, "name", None) for item in tools})
            return self

    bindings = {
        "workflow_tools": [prepare_event_workflow, discover_events],
        "delegated_tools": [with_workflow_contract(describe_tool, MCP_READ_WORKFLOW_CONTRACTS["describe_tool"])],
    }
    expected = {"workflow", "mcp", "web_search", "web_fetch"}

    async def run():
        model = RecordingModel(responses=[AIMessage(content="Hello!")])
        graph = build_computer_harness(model, MemorySaver(), **bindings)
        await graph.ainvoke({"messages": [("user", "Hi there")]},
                            config={"configurable": {"thread_id": "all-primitives-greeting"}})
        assert calls == [] and model.exposed and all(names == expected for names in model.exposed)

        model = RecordingModel(responses=[
            scripted_call("workflow", {"operation": "discover", "kind": "event", "arguments": {}}),
            scripted_call("workflow", {"operation": "discover", "kind": "event", "arguments": {"query": None}}),
            scripted_call("mcp", {"operation": "describe_tool", "arguments": {
                "provider_id": "account", "tool_name": "read_item"}}),
            scripted_call("workflow", {"operation": "create", "kind": "event", "arguments": {
                "event_type": "library.file.generated", "max_runs": None}}),
            AIMessage(content="Review the workflow proposal."),
        ])
        graph = build_computer_harness(model, MemorySaver(), **bindings)
        result = await graph.ainvoke({"messages": [("user", "Notify me whenever a file is generated.")]},
                                     config={"configurable": {"thread_id": "all-primitives-event"}})
        assert model.exposed and all(names == expected for names in model.exposed)
        assert calls == [("mcp", "account", "read_item"), ("event", "library.file.generated", None)]
        receipts = [m for m in result["messages"] if getattr(m, "name", None) == "workflow"]
        metadata = json.loads(receipts[0].content)
        assert {t["name"] for t in metadata["tools"]} >= {"describe_tool", "web_search", "web_fetch"}
        assert metadata["events"][0]["type"] == "library.file.generated"
        assert metadata["event_counts"] == {"matched": 2, "http_operations": 1, "committed_business_events": 1}
        assert json.loads(receipts[1].content)["event_counts"] == metadata["event_counts"]
        from agent_platform.tool_outcomes import tool_outcome
        assert tool_outcome(receipts[-1]) == "approval_required"

    asyncio.run(run())


def test_reduced_native_capabilities_without_computer_or_unrelated_tools(monkeypatch):
    """Real single-agent graph; synthetic owner DB and metered transport only."""
    from contextlib import asynccontextmanager
    from pydantic import Field
    from agent_platform import memory, workspace_state
    from agent_platform.media_tools import MediaRun
    from agent_platform.harness import build_computer_harness

    monkeypatch.delenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", raising=False)
    monkeypatch.delenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", raising=False)
    owner = "fixture-owner"
    app_id = uuid4()
    calls = []

    @asynccontextmanager
    async def db_factory():
        yield object()

    async def authorize():
        calls.append("authorized")

    async def memory_lookup(db, *, owner, query):
        calls.append(("memory", owner, query))
        return [{"id": "fixture", "content": "PALM-391"}]

    async def memory_recheck(db, *, owner, records):
        calls.append(("memory_recheck", owner))
        return records

    async def app_list(db, actual_owner):
        calls.append(("list", actual_owner))
        return {"applications": [{"id": str(app_id), "title": "Fixture"}]}

    async def app_read(db, actual_owner, selected_id):
        calls.append(("shared", actual_owner, selected_id))
        return {"id": str(selected_id), "data": {"columns": ["Total"], "rows": [[391]]}}

    monkeypatch.setattr(memory, "search_native_memory", memory_lookup)
    monkeypatch.setattr(memory, "recheck_memory_results", memory_recheck)
    monkeypatch.setattr(workspace_state, "_shared_app_list", app_list)
    monkeypatch.setattr(workspace_state, "_shared_app_read", app_read)

    class FixedMedia(MediaRun):
        def __init__(self):
            self.operations = {"speech": ("/audio/speech", "openai/fixture")}
            self.denied_kinds = set()
            self.blocked = False

        async def invoke(self, kind, body):
            calls.append(("media", kind, body["input"]))
            return uuid4(), b"fixture-only", {"status": "returned"}

        async def publish(self, oid, raw, name, mime, receipt):
            calls.append(("media_publish", name, mime))
            return {"artifact": {"id": str(oid), "filename": name},
                    "byte_integrity_verified": True, "receipt": receipt}

    class RecordingModel(ToolScript):
        exposed: list = Field(default_factory=list)

        def bind_tools(self, tools, **kwargs):
            self.exposed.append({getattr(item, "name", None) for item in tools})
            return self

    async def run():
        bindings = dict(
            memory_tools=memory.native_memory_tools(owner=owner, db_factory=db_factory,
                                                   authorize=authorize),
            product_tools=[tool for tool in workspace_state.shared_application_tools(
                owner=owner, db_factory=db_factory, authorize=authorize)
                if tool.name != "shared_application_update"],
            media_run=FixedMedia(), client_surface="web",
        )
        model = RecordingModel(responses=[
            scripted_call("memory_search", {"query": "fixture code"}),
            scripted_call("shared_applications_list", {}),
            scripted_call("shared_application_get", {"app_id": str(app_id)}),
            scripted_call("generate_speech", {"text": "Fixture 391"}),
            scripted_call("surface_web_describe", {"component": "chart"}),
            AIMessage(content="Fixture results."),
        ])
        graph = build_computer_harness(model, MemorySaver(), **bindings)
        result = await graph.ainvoke({"messages": [("user", "Read fixture and present a chart.")]},
                                    config={"configurable": {"thread_id": "reduced-native"}})
        expected = {"memory_search", "shared_applications_list", "shared_application_get",
                    "generate_speech", "surface_web_describe"}
        assert model.exposed and all(names == expected for names in model.exposed)
        assert ("memory", owner, "fixture code") in calls
        assert ("memory_recheck", owner) in calls
        assert ("list", owner) in calls
        assert ("shared", owner, app_id) in calls
        assert ("media", "speech", "Fixture 391") in calls
        assert ("media_publish", "generated-speech.mp3", "audio/mpeg") in calls
        assert {m.name for m in result["messages"] if m.type == "tool" and m.status == "success"} == expected
        assert "PALM-391" in str(result["messages"])

        greeting = RecordingModel(responses=[AIMessage(content="Hello!")])
        await build_computer_harness(greeting, MemorySaver()).ainvoke(
            {"messages": [("user", "Hello!")]}, config={"configurable": {"thread_id": "native-greeting"}})
        assert all(not names for names in greeting.exposed)

        android = RecordingModel(responses=[scripted_call("surface_android_describe", {}),
                                              AIMessage(content="Android presentation.")])
        state = await build_computer_harness(android, MemorySaver(), client_surface="android").ainvoke(
            {"messages": [("user", "Present a chart.")]}, config={"configurable": {"thread_id": "native-android"}})
        assert all(names == {"surface_android_describe"} for names in android.exposed)
        assert any("web_genui_supported" in str(m.content) for m in state["messages"] if m.type == "tool")

    asyncio.run(run())


def test_reduced_selected_text_read_survives_computer_unavailability(monkeypatch):
    """The real reduced graph can read selected CSV without allocating a VM."""
    import hashlib
    import json
    from contextlib import asynccontextmanager
    from pydantic import Field
    from agent_platform import artifacts
    from agent_platform.harness import build_computer_harness
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant
    monkeypatch.delenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED",raising=False)
    fid=uuid4(); owner="csv-fixture-owner"
    raw=b"label,amount\nAMBER-482,17\nX,25\n"
    meta={"id":str(fid),"filename":"values.csv","content_type":"text/csv",
          "size":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
    reads=[]
    @asynccontextmanager
    async def db_factory():
        yield object()
    async def auth():
        pass
    async def get(db,*,owner,file_id):
        reads.append((owner,file_id))
        return meta,raw
    monkeypatch.setattr(artifacts,"get",get)
    reader=artifacts.selected_text_inspection_tool(db_factory,owner=owner,
        manifest=artifacts.selected_text_manifest([meta],[fid]),authorize=auth)
    class Recording(ToolScript):
        exposed:list=Field(default_factory=list)
        def bind_tools(self,tools,**kwargs):
            self.exposed.append({getattr(t,"name",None) for t in tools})
            return self
    class FailedComputer(ComputerRun):
        async def execute(self,*args,**kwargs):
            raise AssertionError("Computer must not execute for text fallback")
    computer=FailedComputer(object(),ComputerRunGrant(ComputerScope("personal",owner,str(uuid4()))))
    computer.failure_code="computer_preallocation_failed"
    async def run():
        model=Recording(responses=[scripted_call("inspect_attachment",{"file_id":str(fid)}),
                                  AIMessage(content="The values sum to 42.")])
        graph=build_computer_harness(model,MemorySaver(),computer_run=computer,attachment_tools=[reader])
        state=await graph.ainvoke({"messages":[("user","Read the selected CSV and sum the amounts.")]},
                                 config={"configurable":{"thread_id":"text-fallback"}})
        assert model.exposed and all(names=={"inspect_attachment"} for names in model.exposed)
        receipt=next(m for m in state["messages"] if m.type=="tool")
        assert receipt.status=="success" and json.loads(receipt.content)["text"]==raw.decode()
        assert reads==[(owner,fid)]
    asyncio.run(run())


def test_reduced_graph_exact_five_node_dag_proposal_only(monkeypatch):
    """Provider-free reproduction of the exact five-node proposal shape.

    This proves valid native tool/schema/graph dispatch, not the original
    production model's unknown arguments or live scheduler execution.
    """
    import json
    from contextlib import asynccontextmanager
    from agent_platform import native_workflows as native, native_dag as dag, first_party_chat as chat
    from agent_platform.harness import build_computer_harness
    from agent_platform.inference_telemetry import origin_context
    from agent_platform.run_telemetry import RunTelemetry
    from agent_platform.tool_outcomes import tool_outcome

    owner="synthetic-workflow-owner"
    rid,cid=uuid4(),uuid4()
    for flag in ("DRAGONZPYDER_NATIVE_DAG_ENABLED","DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED",
                 "DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","DRAGONZPYDER_AGENT_USE_GATEWAY",
                 "DRAGONZPYDER_AGENT_PARALLEL_GATEWAY_ENABLED"):
        monkeypatch.setenv(flag,"1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_MAX_USD","0.50")
    monkeypatch.setenv("HATCHET_CLIENT_TOKEN","fixture-only")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN","fixture-"+"x"*40)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.delenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED",raising=False)
    records=[]
    async def authority(*args,**kwargs):
        pass
    @asynccontextmanager
    async def db_factory():
        yield None
    async def ready(db):
        return {"enabled":True,"reason":None}
    async def prepare(kind,plan,cron=None):
        record=chat._make_workflow_draft(kind,plan,cron)
        records.append(record)
        return {"status":"waiting_for_approval","draft_id":str(rid),"kind":kind,
                "digest":record["digest"],"message":"Nothing scheduled"}
    async def forbidden(*args,**kwargs):
        raise AssertionError("An inert proposal must not reserve budget or schedule execution")
    monkeypatch.setattr(native,"verify_authority",authority)
    monkeypatch.setattr(native,"_conversation_db",db_factory)
    monkeypatch.setattr(dag,"preview_readiness",ready)
    monkeypatch.setattr(native,"schedule",forbidden)
    monkeypatch.setattr(native,"create_budget",forbidden)

    def phase(ident,tool,args,deps=(),bindings=None,run_if=None):
        return {"id":ident,"objective":"Compute "+ident,"required_artifact_names":[],"expected_answer":None,
                "required_tool_steps":["calculate"],"depends_on":list(deps),"wait_after_dependencies_seconds":0,
                "wait_after_previous_minutes":0,"wait_after_previous_seconds":0,"run_if":run_if,
                "tool_chain":{"steps":[{"id":"calculate","tool":tool,"arguments":args,
                    **({"bindings":bindings} if bindings else {})}],
                    "result":{"source":"calculate","path":["result","value"]}}}
    phases=[
        phase("phase_1","workflow_compare",{"left":2,"right":2}),
        phase("phase_2","workflow_sum",{"values":[12,30]},["phase_1"]),
        phase("phase_3","workflow_sum",{"values":[8,9]},["phase_1"]),
        phase("phase_4","workflow_compare",{"operator":"gt"},["phase_2","phase_3"],
            {"left":{"source":"phase:phase_2","path":["output"]},
             "right":{"source":"phase:phase_3","path":["output"]}}),
        phase("phase_5","workflow_value",{"value":True},["phase_1"],
            run_if={"phase_id":"phase_1","path":[],"equals":False}),
    ]
    args={"objective":"Calculate sales 42 and costs 17 and join: sales greater than costs; skip optional branch.",
          "phases":phases,"execution_mode":"dag_v1","start_after_seconds":1}

    async def run():
        handlers=native.native_workflow_tools(owner=owner,session_hash="fixture",conversation_id=cid,
            request_id=rid,attachment_ids=[],mcp_connection_ids=[],allow_computer=False,http=None,
            dispatch_allowed=False,prepare_draft=prepare)
        model=ToolScript(responses=[scripted_call("workflow",{"operation":"create","kind":"finite","arguments":args}),
            AIMessage(content="Review confirmed proposal.")])
        telemetry=RunTelemetry()
        saver=MemorySaver()
        graph=build_computer_harness(model,saver,workflow_tools=handlers,telemetry=telemetry)
        token=origin_context.set((owner,rid,None))
        try:
            config={"configurable":{"thread_id":"dag-proposal-fixture"},"callbacks":[telemetry],
                    "metadata":{"computer_only":True}}
            result=await graph.ainvoke({"messages":[{"role":"user","content":"Prepare proposal only; do not schedule."}]},config=config)
        finally:
            origin_context.reset(token)
        receipts=[m for m in result["messages"] if getattr(m,"type",None)=="tool" and getattr(m,"name",None)=="workflow"]
        assert len(receipts)==1 and tool_outcome(receipts[0])=="approval_required"
        assert len(records)==1
        assert records[0]["plan"]["execution_mode"]=="dag_v1"
        assert len(records[0]["plan"]["phases"])==5
        assert json.loads(receipts[0].content)["digest"]==records[0]["digest"]
        assert len(json.dumps(records[0],ensure_ascii=False))<10000
        assert chat._validate_workflow_draft(records[0],rid,cid).execution_mode=="dag_v1"
        snapshot=telemetry.snapshot(status="incomplete")
        assert any(e.get("stage")=="tool_dispatch" and e.get("outcome")=="attempted" for e in snapshot["boundary_events"])
    asyncio.run(run())


def test_reduced_native_text_publication_does_not_require_computer(monkeypatch):
    from langchain_core.tools import tool
    from agent_platform.harness import build_computer_harness
    import json
    monkeypatch.delenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED",raising=False)
    called=[]
    @tool
    async def create_text_artifact(name:str,content:str)->str:
        """Publish a fixture UTF-8 file without Computer."""
        called.append((name,content))
        return json.dumps({"id":str(uuid4()),"filename":name,"verified":True})
    async def run():
        model=ToolScript(responses=[scripted_call("create_text_artifact",{"name":"hello.txt","content":"hello"}),AIMessage(content="Published.")])
        graph=build_computer_harness(model,MemorySaver(),native_output_tools=[create_text_artifact])
        result=await graph.ainvoke({"messages":[("user","Create a text file with hello.")]},config={"configurable":{"thread_id":"native-text-no-computer"}})
        assert called==[("hello.txt","hello")]
        assert "create_text_artifact" in summarize_agent_result(result)["successful_tools"]
    asyncio.run(run())


def test_reduced_native_document_publication_does_not_require_computer(monkeypatch):
    from langchain_core.tools import tool
    from agent_platform.harness import build_computer_harness
    from agent_platform.artifact_formats import render_document_with_repair,native_quality_evidence
    import json
    monkeypatch.delenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED",raising=False)
    calls=[]
    @tool
    async def create_document_artifact(name:str,kind:str,specification:dict)->str:
        """Render and structurally check an actual document."""
        data,_=await asyncio.to_thread(render_document_with_repair,kind,specification)
        quality=await asyncio.to_thread(native_quality_evidence,kind,data,specification)
        assert not quality["requirements_missing"]
        calls.append((name,data))
        return json.dumps({"id":str(uuid4()),"filename":name,"verified":True})
    async def run():
        args={"name":"report.docx","kind":"docx","specification":{"title":"Report","paragraphs":["Verified content."]}}
        model=ToolScript(responses=[scripted_call("create_document_artifact",args),AIMessage(content="Published.")])
        graph=build_computer_harness(model,MemorySaver(),native_output_tools=[create_document_artifact])
        result=await graph.ainvoke({"messages":[("user","Create a Word document containing verified content.")]},config={"configurable":{"thread_id":"native-doc-no-computer"}})
        assert calls and calls[0][0]=="report.docx" and calls[0][1].startswith(b"PK")
        assert "create_document_artifact" in summarize_agent_result(result)["successful_tools"]
    asyncio.run(run())


def test_personal_storage_routes_without_waking_and_owner_notes_isolation():
    from types import SimpleNamespace
    from langgraph.store.memory import InMemoryStore
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun,ComputerRunGrant
    from agent_platform.harness import build_computer_harness
    from agent_platform.harness_storage import PersonalFilesystem
    from langchain_core.messages import ToolMessage

    async def scenario():
        store=InMemoryStore()
        touched=[]
        class Run(ComputerRun):
            async def execute(self,op,args):
                touched.append(op)
                raise AssertionError("Root listing, state and notes must not wake Computer")
        def run(owner):
            return Run(SimpleNamespace(personal_files=True),ComputerRunGrant(ComputerScope("personal",owner,"session-fixture")))
        async def authorized(): pass
        async def revoked(): raise PermissionError()
        a=run("owner-a")
        model=ToolScript(responses=[
            scripted_call("ls",{"path":"/"}),
            scripted_call("write_file",{"file_path":"/scratch/temporary.txt","content":"scratch-content"}),
            scripted_call("write_file",{"file_path":"/notes/retained.txt","content":"owner-a-private-note"}),
            scripted_call("read_file",{"file_path":"/notes/retained.txt"}),
            AIMessage(content="Done")])
        saver=MemorySaver()
        graph=build_computer_harness(model,saver,computer_run=a,personal_store=store,storage_authorize=authorized)
        result=await graph.ainvoke({"messages":[("user","Create a scratch file and save a note.")]},config={"configurable":{"thread_id":"owner-a-first"}})
        receipts=[m for m in result["messages"] if isinstance(m,ToolMessage)]
        assert all(m.status=="success" for m in receipts), receipts
        assert "owner-a-private-note" in str(receipts[-1].content)
        assert "/scratch/temporary.txt" in result["files"]
        assert "/notes/retained.txt" not in result["files"]
        assert not touched
        same=PersonalFilesystem(run("owner-a"),store=store,authorize=authorized)
        assert "owner-a-private-note" in (await same.aread("/notes/retained.txt")).file_data["content"]
        other=PersonalFilesystem(run("owner-b"),store=store,authorize=authorized)
        assert (await other.aread("/notes/retained.txt")).error
        assert (await same.aread("/notes/../workspace/x")).error
        assert (await same.agrep("private",path="/")).error
        reject=PersonalFilesystem(run("owner-a"),store=store,authorize=revoked)
        assert (await reject.aread("/notes/retained.txt")).error
        assert not touched
    asyncio.run(scenario())


def test_selected_staging_digest_bound_lazy_and_before_python(monkeypatch):
    import hashlib,base64
    from contextlib import asynccontextmanager
    from agent_platform import artifacts
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun,ComputerRunGrant
    from agent_platform.computer_artifacts import ComputerArtifacts
    from agent_platform.harness import build_computer_harness
    from langchain_core.messages import ToolMessage
    async def scenario():
        fid=uuid4();raw=b"selected synthetic data";digest=hashlib.sha256(raw).hexdigest()
        metadata={"id":str(fid),"filename":"input.txt","size":len(raw),"sha256":digest,"content_type":"text/plain"}
        operations=[]
        @asynccontextmanager
        async def db(): yield object()
        async def selected(_,**kw):
            assert kw["owner"]=="owner-a" and kw["file_id"]==fid and fid in kw["selected_ids"]
            return metadata,raw
        monkeypatch.setattr(artifacts,"get_for_run",selected)
        class Run(ComputerRun):
            async def execute(self,op,args):
                operations.append(op)
                if op=="artifact.import":
                    assert args["create_only"] is True and base64.b64decode(args["content_base64"])==raw
                    return {"ok":True,"path":args["path"],"size_bytes":len(raw),"sha256":digest}
                assert op=="python.exec"
                return {"ok":True,"exit_code":0,"stdout":"verified"}
        r=Run(object(),ComputerRunGrant(ComputerScope("personal","owner-a","session-fixture")))
        binding=ComputerArtifacts(run=r,db_factory=db,owner="owner-a",run_id=uuid4(),allowed_ids=[fid])
        manifest=binding.bind_staged_inputs([metadata])
        assert manifest[0]["planned_path"].startswith("dz-input-") and not operations
        model=ToolScript(responses=[scripted_call("computer_python",{"code":"print(1)"}),
                                    scripted_call("computer_python",{"code":"print(2)"}),
                                    AIMessage(content="Done")])
        result=await build_computer_harness(model,MemorySaver(),computer_run=r,computer_artifacts=binding).ainvoke(
                {"messages":[("user","Compute on the selected attachment")]},config={"configurable":{"thread_id":"stage-test"}})
        assert operations==["artifact.import","python.exec","python.exec"]
        assert all(m.status=="success" for m in result["messages"] if isinstance(m,ToolMessage))
        operations.clear()
        binding.bind_staged_inputs([{**metadata,"sha256":"0"*64}])
        model=ToolScript(responses=[scripted_call("computer_python",{"code":"print(3)"}),AIMessage(content="Blocked")])
        result=await build_computer_harness(model,MemorySaver(),computer_run=r,computer_artifacts=binding).ainvoke(
                {"messages":[("user","Compute")]},config={"configurable":{"thread_id":"stage-changed"}})
        assert not operations
        assert any(m.status=="error" for m in result["messages"] if isinstance(m,ToolMessage))
    asyncio.run(scenario())


def test_reduced_tool_factories_construct_only_visible_schemas(monkeypatch):
    """Restricted profiles avoid building discarded schemas, with exact full-profile parity."""
    import langchain_core.tools as lc_tools
    from agent_platform import artifacts, web_research
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant, computer_tools
    from agent_platform.computer_artifacts import ComputerArtifacts, computer_artifact_tools

    calls = []
    original = lc_tools.tool

    def record(arg, *args, **kwargs):
        if callable(arg):
            calls.append(arg.__name__)
            return original(arg, *args, **kwargs)
        def decorate(fn):
            calls.append(arg)
            return original(arg, *args, **kwargs)(fn)
        return decorate

    monkeypatch.setattr(lc_tools, "tool", record)
    monkeypatch.setattr(web_research, "tool", record)
    from types import SimpleNamespace
    async def authorize():
        return None
    run = ComputerRun(SimpleNamespace(personal_files=True), ComputerRunGrant(ComputerScope("personal", "synthetic-owner", "schema-test")),
                      authorize=authorize, parallel_personal_shells=2, operation_admission_factory=lambda: None)
    binding = ComputerArtifacts(run=run, db_factory=lambda: None, owner="synthetic-owner", run_id=uuid4(), allowed_ids=())
    artifact_args = dict(owner="synthetic-owner", run_id=uuid4(), allowed_ids=())

    def verify(full, reduced, names):
        expected = {t.name: t for t in full() if t.name in names}
        calls.clear()
        actual = reduced()
        assert calls == [t.name for t in actual]
        assert set(calls) == names
        for t in actual:
            prior = expected[t.name]
            assert t.description == prior.description
            assert t.args_schema.model_json_schema() == prior.args_schema.model_json_schema()
            assert t.handle_tool_error == prior.handle_tool_error
            assert t.handle_validation_error == prior.handle_validation_error

    verify(lambda: computer_tools(run), lambda: computer_tools(run, reduced=True),
           {"computer_shell", "computer_python", "computer_cancel_shell"})
    verify(lambda: computer_artifact_tools(binding), lambda: computer_artifact_tools(binding, reduced=True),
           {"computer_import_attachment", "computer_publish_file"})
    for limit in (1, 2):
        verify(web_research.scoped_research_tools, lambda: web_research.scoped_research_tools(tool_limit=limit),
               {"web_search", "web_fetch"} if limit == 2 else {"web_search"})
    for names in ({"create_text_artifact"}, {"create_document_artifact"}, {"create_text_artifact", "create_document_artifact"}):
        verify(lambda: artifacts.native_tools(lambda: None, **artifact_args),
               lambda: artifacts.native_tools(lambda: None, output_names=names, **artifact_args), names)
