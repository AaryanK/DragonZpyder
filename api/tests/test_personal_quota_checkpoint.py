"""Current-turn isolation for paused Personal runs under quota pressure."""
from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_platform.execution_contract import exact_turn_state
import pytest
from agent_platform.runtime import summarize_checkpoint_evidence


def snap(*messages):
    return SimpleNamespace(values={"messages": list(messages)})


def message(kind, content="", *, name="", status="success", turn_id=None):
    return SimpleNamespace(type=kind, content=content, name=name, status=status, id=turn_id)


def test_new_user_turn_is_persisted_before_reporting_quota_pause():
    prior = snap(message("human", "older", turn_id="old"),
                 message("tool", name="operly_tasks_list"))
    current = message("human", "new objective", turn_id="new")
    after = snap(*prior.values["messages"], current)
    result = exact_turn_state(after.values, turn_id="new", prompt="new objective",
                              require_answer=False)
    assert result["messages"] == [current]
    with pytest.raises(ValueError):
        exact_turn_state(after.values, turn_id="new", prompt="different objective",
                         require_answer=False)


def test_no_new_checkpoint_is_not_represented_as_paused_execution():
    prior = snap(message("human", "older", turn_id="old"))
    for values in (prior.values, None, {}, snap().values):
        with pytest.raises(ValueError):
            exact_turn_state(values, turn_id="new", prompt="older",
                             require_answer=False)


def test_superseded_checkpoint_is_not_represented_as_paused_execution():
    state = snap(message("human", "same", turn_id="new"),
                 message("human", "same", turn_id="later"))
    with pytest.raises(ValueError, match="superseded"):
        exact_turn_state(state.values, turn_id="new", prompt="same",
                         require_answer=False)


def test_paused_checkpoint_excludes_historical_tool_receipts():
    state = {"messages": [
        message("human", "previous objective"),
        message("tool", name="operly_tasks_list"),
        message("tool", name="write_file"),
        message("human", "new objective"),
        message("tool", name="eval"),
    ], "files": {}}
    result = summarize_checkpoint_evidence(state, termination_reason="inference_limit_reached")
    assert result["status"] == "incomplete"
    assert result["termination_reason"] == "inference_limit_reached"
    assert result["successful_tools"] == ["eval"]
    assert not result["objective_verified"]


def test_paused_checkpoint_with_no_new_tool_calls_is_not_prior_success():
    state = {"messages": [
        message("human", "previous objective"),
        message("tool", name="operly_tasks_list"),
        message("human", "new objective"),
    ], "files": {}}
    result = summarize_checkpoint_evidence(state, termination_reason="inference_limit_reached")
    assert result["successful_tools"] == []
    assert result["status"] == "incomplete"

def test_shared_readback_requires_exact_new_turn_even_with_repeated_prompt():
    import asyncio
    import pytest
    from agent_platform.execution_contract import read_current_turn
    class Agent:
        async def aget_state(self, config):
            return snap(SimpleNamespace(type="human", content="same", id="old"),
                        message("ai", "previous answer"))
    with pytest.raises(ValueError, match="uniquely"):
        asyncio.run(read_current_turn(Agent(), {}, turn_id="new", prompt="same",
                                      require_answer=False))
