"""Historical Personal goal scope; no new legacy admission."""
from uuid import uuid4
import pytest
from agent_platform.personal_goal_tools import personal_goal_tools

def test_goal_tools_never_advertise_scheduling(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_PERSONAL_MCP_SCHEDULED_ENABLED", "1")
    for mode in (False, True):
        tools = personal_goal_tools(user_id=str(uuid4()), session_id=str(uuid4()),
                                     conversation_id=str(uuid4()), history_only=mode)
        assert {t.name for t in tools} == {"goal_status", "goal_cancel"}
        for t in tools:
            assert set(t.args_schema.model_json_schema()["properties"]) == {"goal_id"}

def test_noncanonical_scope_fails_closed():
    with pytest.raises(RuntimeError, match="Canonical"):
        personal_goal_tools(user_id="another-user", session_id=str(uuid4()),
                            conversation_id=str(uuid4()))
