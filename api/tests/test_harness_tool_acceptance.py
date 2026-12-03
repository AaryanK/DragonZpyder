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
    from agent_platform.synthetic_business_tools import SyntheticBusiness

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
    from agent_platform.synthetic_business_tools import SyntheticBusiness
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
    from agent_platform.synthetic_business_tools import SyntheticBusiness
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
    from agent_platform import computer_acceptance as acceptance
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


# Model-independent span acceptance. This is deliberately a local runner
# transport: real helper operations and bytes, not a Railway VM/security test.
# No credentials, external network, paid inference, or production mutation.
def _span_local_helper(tmp_path, monkeypatch):
    import importlib.util
    helper_path = Path(__file__).resolve().parents[2] / "apps/sandbox_runner/computer_tool.py"
    spec = importlib.util.spec_from_file_location("dz_span_local_helper", helper_path)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    root = tmp_path / "work"
    root.mkdir()
    monkeypatch.setattr(helper, "ROOT", root)
    monkeypatch.setattr(helper, "STATE", tmp_path / "state")
    # CI uses its installed Python environment, not the provider's root-owned
    # /opt startup. Only trusted fixed test programs are executed here.
    monkeypatch.setattr(helper, "application_argv",
                        lambda code: [sys.executable, "-I", "-B", "-c", code])
    return helper, root


def test_span_direct_real_file_operations_and_binary_roundtrip(tmp_path, monkeypatch):
    import base64
    import hashlib
    import pytest
    h, root = _span_local_helper(tmp_path, monkeypatch)
    content = "Unicode: café, गणित, 中文\nsecond line"
    h.dispatch("files.write", {"path": "nested/input.txt", "content": content})
    read = h.dispatch("files.read", {"path": "nested/input.txt"})
    assert read["content"] == content and not read["truncated"]
    assert h.dispatch("files.list", {"path": "nested"})["items"][0]["path"] == "nested/input.txt"
    assert any(x.get("line") == 2 for x in h.dispatch("files.search", {
        "path": ".", "query": "second line"})["matches"])
    binary = bytes(range(256)) * 16
    digest = hashlib.sha256(binary).hexdigest()
    receipt = h.dispatch("artifact.import", {"path": "data.bin",
        "content_base64": base64.b64encode(binary).decode("ascii")})
    assert receipt["sha256"] == digest
    exported = h.dispatch("artifact.export", {"path": "data.bin"})
    assert base64.b64decode(exported["content_base64"]) == binary
    assert exported["sha256"] == digest
    assert h.dispatch("files.read", {"path": "nested/input.txt", "max_bytes": 8})["truncated"]
    with pytest.raises(ValueError):
        h.dispatch("files.read", {"path": "../outside"})
    with pytest.raises(FileNotFoundError):
        h.dispatch("files.read", {"path": "missing"})
    with (root / "too-large.bin").open("wb") as f:
        f.truncate(h.MAX_ARTIFACT_BYTES + 1)
    with pytest.raises(ValueError, match="export limit"):
        h.dispatch("artifact.export", {"path": "too-large.bin"})


def _span_local_transport(helper, expected_scope):
    class LocalTransport:
        def __init__(self):
            self.calls = []
        async def create(self, **kwargs):
            assert kwargs["scope"] == expected_scope
            self.calls.append("create")
            return {"id": "local-span-test"}
        async def execute_authorized(self, *, sandbox_id, scope, tool_id, args):
            assert sandbox_id == "local-span-test" and scope == expected_scope
            self.calls.append(tool_id)
            # The real helper is invoked. Only the remote allocation/HTTP/HMAC
            # layer is substituted. Never use this adapter in production.
            try:
                result = await asyncio.to_thread(helper.dispatch, tool_id, args)
            except (ValueError, OSError) as e:
                return {"ok": False, "error": type(e).__name__}
            return {"ok": True, **result}
        async def destroy_authorized(self, sandbox_id, *, scope):
            assert sandbox_id == "local-span-test" and scope == expected_scope
            self.calls.append("destroy")
            return {"destroyed": True}
    return LocalTransport()


def test_span_scripted_graph_real_document_and_data_composition(tmp_path, monkeypatch):
    import csv
    import json
    from docx import Document
    from openpyxl import load_workbook
    from langchain_core.messages import ToolMessage
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun, ComputerRunGrant
    helper, root = _span_local_helper(tmp_path, monkeypatch)
    scope = ComputerScope("personal", "span-test-owner", "span-test-task")
    transport = _span_local_transport(helper, scope)
    program = """
import csv, json
from pathlib import Path
from docx import Document
from openpyxl import Workbook
with open('scores.csv', newline='') as f:
    rows = list(csv.DictReader(f))
scores = [int(r['score']) for r in rows]
book = Workbook()
sheet = book.active
sheet.append(['Name', 'Score'])
for r in rows: sheet.append([r['name'], int(r['score'])])
sheet['B5'] = '=SUM(B2:B4)'
book.save('scores.xlsx')
doc = Document()
doc.add_heading('Score report', 0)
doc.add_paragraph('Total: ' + str(sum(scores)))
doc.save('report.docx')
Path('result.json').write_text(json.dumps({'total': sum(scores), 'count': len(scores)}))
"""
    async def scenario():
        run = ComputerRun(transport, ComputerRunGrant(scope, max_calls=5))
        graph = build_frontier_agent(ToolScript(responses=[
            scripted_call("computer_write_file", {"path": "scores.csv", "content": "name,score\nA,12\nB,30\nC,18\n"}),
            scripted_call("computer_python", {"code": program}),
            scripted_call("computer_list_files", {"path": "."}),
            scripted_call("computer_search_files", {"query": "total", "path": "result.json"}),
            scripted_call("computer_read_file", {"path": "result.json"}),
            AIMessage(content="Test complete."),
        ]), MemorySaver(), computer_run=run)
        try:
            state = await graph.ainvoke({"messages": [{"role": "user", "content": "Create score report."}]},
                config={"configurable": {"thread_id": "span-real-file-composition"}, "recursion_limit": 128})
            messages = [m for m in state["messages"] if isinstance(m, ToolMessage)]
            assert len(messages) == 5 and all(m.status == "success" for m in messages)
            assert transport.calls == ["create", "files.write", "python.exec", "files.list", "files.search", "files.read"]
            # Independent checks of actual bytes, not model assertions.
            assert json.loads((root / "result.json").read_text()) == {"total": 60, "count": 3}
            workbook = load_workbook(root / "scores.xlsx")
            try:
                sheet = workbook.active
                assert [sheet.cell(i, 2).value for i in range(2, 5)] == [12, 30, 18]
                assert sheet["B5"].value == "=SUM(B2:B4)"
            finally:
                workbook.close()
            assert any(p.text == "Total: 60" for p in Document(root / "report.docx").paragraphs)
        finally:
            assert await run.close()
        assert transport.calls[-1] == "destroy"
    monkeypatch.setenv("DRAGONZPYDER_SYNTHETIC_TOOLS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "0")
    asyncio.run(scenario())


def test_span_direct_ffmpeg_static_vs_motion_and_audio(tmp_path, monkeypatch):
    import json
    import shutil
    import pytest
    from fractions import Fraction
    helper, root = _span_local_helper(tmp_path, monkeypatch)
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("FFmpeg/ffprobe not installed in this CI runner")
    common = "ffmpeg -hide_banner -loglevel error -y "
    commands = {
        "static": common + "-f lavfi -i color=c=navy:s=640x360:r=60:d=2 -c:v libx264 -threads 2 -pix_fmt yuv420p static.mp4",
        "motion": common + "-f lavfi -i testsrc2=s=640x360:r=60:d=2 -f lavfi -i sine=frequency=440:duration=2 -c:v libx264 -threads 2 -pix_fmt yuv420p -c:a aac -shortest motion.mp4",
    }
    for name, command in commands.items():
        result = helper.dispatch("terminal.exec", {"command": command, "timeout_seconds": 30})
        assert result["exit_code"] == 0 and not result["timed_out"], result["stderr"]
        path = name + ".mp4"
        result = helper.dispatch("terminal.exec", {"command":
            "ffprobe -v error -count_frames -show_entries stream=codec_type,avg_frame_rate,nb_read_frames,width,height -of json " + path})
        assert result["exit_code"] == 0
        streams = json.loads(result["stdout"])["streams"]
        video = next(s for s in streams if s["codec_type"] == "video")
        assert Fraction(video["avg_frame_rate"]) == 60
        assert int(video["nb_read_frames"]) == 120
        assert (video["width"], video["height"]) == (640, 360)
        assert any(s["codec_type"] == "audio" for s in streams) == (name == "motion")
        result = helper.dispatch("terminal.exec", {"command":
            "ffmpeg -v error -i " + path + " -an -vf fps=1 -f framemd5 -"})
        assert result["exit_code"] == 0
        checksums = {line.split(",")[-1].strip() for line in result["stdout"].splitlines() if line and not line.startswith("#")}
        assert len(checksums) == (1 if name == "static" else 2)
        assert helper.dispatch("artifact.export", {"path": path})["size_bytes"] == (root / path).stat().st_size
