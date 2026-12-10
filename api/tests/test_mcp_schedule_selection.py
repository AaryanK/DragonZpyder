"""Signed account validation remains on the historical Personal bridge."""
from uuid import uuid4
import pytest
from agent_platform import personal_goal_tools as scheduling

def test_signed_account_selection_rejects_duplicates_and_untrusted_aliases():
    args = {"user_id": str(uuid4()), "session_id": str(uuid4()),
            "conversation_id": str(uuid4())}
    for selected in (["c" + "a" * 30] * 2, ["not-an-account-id"]):
        with pytest.raises(RuntimeError, match="Invalid signed"):
            scheduling.personal_goal_tools(**args, mcp_connection_ids=selected)
