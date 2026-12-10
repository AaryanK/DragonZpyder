"""Historical signed-user Personal goal receipts and scoped cancellation.

No scheduling, provider dispatch or schema mutation is performed here.
"""
from __future__ import annotations

import os
import re
from uuid import UUID

import asyncpg
from langchain_core.tools import tool

SCHEMA = """
CREATE TABLE IF NOT EXISTS dz_personal_mcp_goals (
    goal_id text PRIMARY KEY,
    user_id text NOT NULL,
    session_id text NOT NULL,
    conversation_id text NOT NULL,
    total_wakes integer NOT NULL,
    objective_hash char(64) NOT NULL,
    next_sequence integer NOT NULL DEFAULT 0,
    state text NOT NULL DEFAULT 'active',
    blocked_reason text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS dz_personal_mcp_receipts (
    goal_id text NOT NULL REFERENCES dz_personal_mcp_goals(goal_id),
    sequence integer NOT NULL,
    status text NOT NULL,
    tool_names jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (goal_id, sequence)
);
ALTER TABLE dz_personal_mcp_goals
    ADD COLUMN IF NOT EXISTS blocked_reason text;
-- Only non-secret hashes. OAuth credentials remain in a separate API-only DB.
CREATE TABLE IF NOT EXISTS dz_mcp_goal_selections (
    goal_id text PRIMARY KEY,
    owner_id text NOT NULL,
    selection_hash char(64) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
"""


def _canonical(value: str) -> str:
    try:
        result = str(UUID(value))
    except (ValueError, TypeError, AttributeError):
        raise RuntimeError("Canonical signed Personal identity required") from None
    if result != value:
        raise RuntimeError("Canonical signed Personal identity required")
    return result


def _goal_db_dsn() -> str:
    if os.getenv("DRAGONZPYDER_PERSONAL_GOAL_TOOLS_ENABLED") != "1":
        raise RuntimeError("Personal goal management is disabled")
    dsn = os.getenv("DRAGONZPYDER_AGENT_DATABASE_URL", "")
    if not dsn.startswith(("postgresql://", "postgres://")):
        raise RuntimeError("Durable goal database is unavailable")
    return dsn


def personal_goal_tools(*, user_id: str, session_id: str, conversation_id: str,
                        mcp_connection_ids: list[str] | None = None,
                        history_only: bool = False):
    """Generate tools bound to a verified service payload, NEVER model input."""
    user_id, session_id, conversation_id = (
        _canonical(value) for value in (user_id, session_id, conversation_id)
    )
    # Preserve signed account validation for compatibility with the Personal bridge.
    selected_accounts = tuple(mcp_connection_ids or ())
    if (len(selected_accounts) > 10 or len(set(selected_accounts)) != len(selected_accounts)
            or any(not isinstance(alias, str) or
                   not re.fullmatch(r"c[a-f0-9]{30}", alias) for alias in selected_accounts)):
        raise RuntimeError("Invalid signed MCP account selection")
    if selected_accounts:
        from .mcp_connections import require_gate
        require_gate()

    @tool("goal_status")
    async def goal_status(goal_id: str) -> dict:
        """Read durable receipts and terminal state of your own goal.

        IMPORTANT: state=blocked or cancelled is terminal, NOT awaiting its
        first run. Do not promise future wake-ups after a blocked status.
        A completed Hatchet step is not a successful Operly tool receipt.
        """
        dsn = _goal_db_dsn()
        try:
            _canonical(goal_id)
        except RuntimeError:
            return {"status":"rejected","reason":"invalid_goal_id"}
        pool = await asyncpg.create_pool(dsn=dsn,min_size=1,max_size=2)
        try:
            async with pool.acquire() as con:
                row = await con.fetchrow(
                    """SELECT goal_id,state,blocked_reason,next_sequence,total_wakes,updated_at
                       FROM dz_personal_mcp_goals WHERE goal_id=$1
                         AND user_id=$2 AND conversation_id=$3""",
                    goal_id,user_id,conversation_id,
                )
                if row is None:
                    return {"status":"not_found"}
                receipts = await con.fetch(
                    """SELECT sequence,status,tool_names,created_at
                       FROM dz_personal_mcp_receipts WHERE goal_id=$1
                       ORDER BY sequence""", goal_id,
                )
                return {"goal_id":goal_id,"state":row["state"],
                        "terminal": row["state"] in ("blocked", "cancelled", "completed"),
                        "blocked_reason": row["blocked_reason"] if row["state"] == "blocked" else None,
                        "completed_wakes":row["next_sequence"],
                        "total_wakes":row["total_wakes"],
                        "receipts":[{"sequence":x["sequence"],"status":x["status"],
                                     "tool_names":x["tool_names"],
                                     "at":x["created_at"].isoformat()} for x in receipts],
                        "verified":row["state"] == "completed"
                                   and len(receipts) == row["total_wakes"]
                                   and all(x["status"] == "completed" for x in receipts)}
        finally:
            await pool.close()

    @tool("goal_cancel")
    async def goal_cancel(goal_id: str) -> dict:
        """Cancel an eligible historical goal. No new wakes are dispatched.

        A currently in-flight external read might already be executing.
        """
        dsn = _goal_db_dsn()
        try:
            _canonical(goal_id)
        except RuntimeError:
            return {"status":"rejected","reason":"invalid_goal_id"}
        pool = await asyncpg.create_pool(dsn=dsn,min_size=1,max_size=2)
        try:
            async with pool.acquire() as con:
                result = await con.execute(
                    """UPDATE dz_personal_mcp_goals SET state='cancelled',
                       updated_at=now() WHERE goal_id=$1 AND user_id=$2
                       AND conversation_id=$3 AND state IN ('preparing','active')""",
                    goal_id,user_id,conversation_id,
                )
                return {"status":"cancelled" if result == "UPDATE 1" else "not_cancellable",
                        "goal_id":goal_id}
        finally:
            await pool.close()

    # Retiring product surfaces retain owner-scoped status and cancellation,
    # but cannot advertise or dispatch the old scheduling tool.
    return [goal_status, goal_cancel]
