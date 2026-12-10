"""Historical graph tool scope and retired dispatch contracts."""
from uuid import uuid4
import pytest
from agent_platform.persistent_graph import graph_tools, require_graph_gate

def test_graph_tools_never_advertise_scheduling(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_PERSONAL_MCP_SCHEDULED_ENABLED", "1")
    for mode in (False, True):
        tools = graph_tools(user_id=str(uuid4()), session_id=str(uuid4()),
                            conversation_id=str(uuid4()), history_only=mode)
        assert [t.name for t in tools] == ["graph_status", "graph_cancel"]
        for t in tools:
            assert set(t.args_schema.model_json_schema()["properties"]) == {"goal_id"}
    with pytest.raises(ValueError, match="Canonical"):
        graph_tools(user_id="invalid", session_id=str(uuid4()), conversation_id=str(uuid4()))

def test_historical_graph_gate_does_not_require_retired_scheduler(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_AGENT_DATABASE_URL", "postgresql://offline")
    monkeypatch.setenv("DRAGONZPYDER_PERSONAL_GOAL_TOOLS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_EXECUTION_GRAPH_ENABLED", "0")
    with pytest.raises(RuntimeError, match="disabled"):
        require_graph_gate()
    monkeypatch.setenv("DRAGONZPYDER_EXECUTION_GRAPH_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_PERSONAL_MCP_SCHEDULED_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_EXECUTION_GRAPH_SCHEMA_INSTALL_ALLOWED", "0")
    assert require_graph_gate() == "postgresql://offline"
