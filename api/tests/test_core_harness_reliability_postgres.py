"""Real PostgreSQL checkpoint and recovery qualification; no paid inference.

Each scenario closes its first saver, discards the first compiled graph and
constructs a second graph with a fresh empty in-memory receipt cache.
"""
import asyncio
import os
from uuid import uuid4

import pytest

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

from agent_platform.orchestration import build_parallel_graph
from agent_platform.progress_guard import execution_receipt_tool
from agent_platform.runtime import thread_key


def _config():
    return {"configurable": {"thread_id": thread_key("core-harness-ci", uuid4().hex)}}


def _receipt_graph(saver):
    # Never populate the process-local cache; the tool must use trusted state.
    reader = execution_receipt_tool({})
    assert "runtime" not in reader.tool_call_schema.model_json_schema()["properties"]
    def prepare(state):
        return {"messages": [AIMessage(content="", tool_calls=[{
            "name": "read_execution_receipt", "id": "page-call",
            "args": {"tool_call_id": "persisted-receipt", "offset": 11, "limit": 80},
        }])]}
    graph = StateGraph(MessagesState)
    graph.add_node("prepare", prepare)
    graph.add_node("read", ToolNode([reader]))
    graph.add_edge(START, "prepare")
    graph.add_edge("prepare", "read")
    graph.add_edge("read", END)
    return graph.compile(checkpointer=saver)


def test_exact_receipt_survives_postgres_restart_and_isolation():
    dsn = os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    config, foreign = _config(), _config()
    raw = "persisted exact evidence;" * 5000

    async def scenario():
        async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
            await saver.setup()
            graph = _receipt_graph(saver)
            await graph.ainvoke({"messages": [
                HumanMessage(content="Original objective; retain exact receipt."),
                AIMessage(content="", tool_calls=[{
                    "id": "persisted-receipt", "name": "computer_read_file", "args": {}
                }]),
                ToolMessage(content=raw, name="computer_read_file",
                            tool_call_id="persisted-receipt", status="success"),
            ]}, config=config, interrupt_before=["read"])
            saved = await graph.aget_state(config)
            assert "read" in saved.next
        async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
            graph = _receipt_graph(saver)
            assert not (await graph.aget_state(foreign)).values
            state = await graph.ainvoke(None, config=config)
            import json
            page = json.loads(state["messages"][-1].content)
            assert page["content"] == raw[11:91]
            assert page["next_offset"] == 91
            assert any(m.content == raw for m in state["messages"])
            assert not (await graph.aget_state(config)).next
    asyncio.run(scenario())


def test_dependency_wave_resumes_after_postgres_restart_without_repeating_completed_tracks():
    dsn = os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    config = _config()
    tracks = [
        {"id": "research", "prompt": "Research source"},
        {"id": "finance", "prompt": "Calculate assumptions"},
        {"id": "compose", "prompt": "Compose from both reports",
         "depends_on": ["research", "finance"]},
    ]
    first_calls, second_calls = [], []

    async def first_worker(track):
        first_calls.append(track["id"])
        assert track["id"] != "compose"
        return {"answer": "committed " + track["id"], "status": "completed"}

    async def second_worker(track):
        second_calls.append(track["id"])
        assert track["id"] == "compose"
        assert {r["answer"] for r in track["dependency_reports"]} == {
            "committed research", "committed finance"}
        return {"answer": "composed", "status": "completed"}

    async def scenario():
        async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
            await saver.setup()
            graph = build_parallel_graph(first_worker, checkpointer=saver)
            await graph.ainvoke({"tracks": tracks, "results": []},
                                config=config, interrupt_after=["investigate"])
            saved = await graph.aget_state(config)
            assert {r["id"] for r in saved.values["results"]} == {"research", "finance"}
            assert "plan_wave" in saved.next
        async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
            graph = build_parallel_graph(second_worker, checkpointer=saver)
            result = await graph.ainvoke(None, config=config)
            assert len(result["results"]) == 3
            assert all(r["status"] == "reported" for r in result["results"])
            assert not (await graph.aget_state(config)).next
    asyncio.run(scenario())
    assert sorted(first_calls) == ["finance", "research"]
    assert second_calls == ["compose"]
