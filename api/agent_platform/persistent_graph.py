"""Historical owner-scoped execution graph receipts. No execution or scheduling."""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any
from uuid import UUID

import asyncpg
from langchain_core.tools import tool

SCHEMA = """
CREATE TABLE IF NOT EXISTS dz_execution_graphs (
  goal_id text PRIMARY KEY,
  user_id text NOT NULL,
  session_id text NOT NULL,
  conversation_id text NOT NULL,
  plan_sha256 text NOT NULL,
  plan jsonb NOT NULL,
  state text NOT NULL,
  next_sequence integer NOT NULL DEFAULT 0,
  blocked_reason text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS dz_execution_graphs_owner
  ON dz_execution_graphs(user_id,conversation_id,created_at DESC);
CREATE TABLE IF NOT EXISTS dz_execution_graph_steps (
  goal_id text NOT NULL REFERENCES dz_execution_graphs(goal_id),
  sequence integer NOT NULL,
  step_id text NOT NULL,
  kind text NOT NULL,
  tool_name text,
  output_data jsonb NOT NULL,
  output_sha256 char(64) NOT NULL,
  executed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(goal_id,sequence),
  UNIQUE(goal_id,step_id)
);
"""


def _uuid(value: str) -> str:
    try:
        canonical = str(UUID(value))
    except (TypeError, AttributeError, ValueError):
        raise ValueError("Canonical signed identity required") from None
    if canonical != value:
        raise ValueError("Canonical signed identity required")
    return canonical


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str,
                      separators=(",", ":"))


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def require_graph_gate() -> str:
    """Keep historical authorization separate from retired scheduler flags."""
    if os.getenv("DRAGONZPYDER_EXECUTION_GRAPH_ENABLED") != "1":
        raise RuntimeError("Execution graph history is disabled")
    if os.getenv("DRAGONZPYDER_PERSONAL_GOAL_TOOLS_ENABLED") != "1":
        raise RuntimeError("Signed Personal goal history is unavailable")
    dsn = os.getenv("DRAGONZPYDER_AGENT_DATABASE_URL", "")
    if not dsn.startswith(("postgresql://", "postgres://")):
        raise RuntimeError("Personal graph database unavailable")
    return dsn


async def _pool():
    return await asyncpg.create_pool(
        dsn=require_graph_gate(), min_size=1, max_size=2,
        timeout=10, command_timeout=40,
    )


def graph_tools(*, user_id: str, session_id: str, conversation_id: str,
                history_only: bool = False):
    """User/session ownership comes ONLY from the signed internal route."""
    user_id,session_id,conversation_id = [
        _uuid(x) for x in (user_id,session_id,conversation_id)
    ]

    @tool("graph_status")
    async def graph_status(goal_id: str) -> dict:
        """Inspect YOUR graph, receipts, verification and final evidence report.

        A Hatchet success or created plan is not verified task completion.
        """
        try:
            _uuid(goal_id)
        except ValueError:
            return {"status":"invalid_goal_id"}
        pool=await _pool()
        try:
            async with pool.acquire() as con:
                graph=await con.fetchrow(
                    """SELECT state,next_sequence,blocked_reason,plan,plan_sha256
                       FROM dz_execution_graphs
                       WHERE goal_id=$1 AND user_id=$2 AND conversation_id=$3""",
                    goal_id,user_id,conversation_id,
                )
                if graph is None:
                    return {"status":"not_found"}
                plan=graph["plan"]
                if isinstance(plan,str):
                    plan=json.loads(plan)
                if _sha(plan)!=graph["plan_sha256"]:
                    return {"status":"corrupt_plan","verified":False}
                receipts=await con.fetch(
                    """SELECT sequence,step_id,kind,tool_name,output_data,
                              output_sha256,executed_at
                       FROM dz_execution_graph_steps WHERE goal_id=$1
                       ORDER BY sequence""",goal_id,
                )
                result=[]
                ok=True
                report=None
                verifier=False
                for r in receipts:
                    data=r["output_data"]
                    if isinstance(data,str):
                        data=json.loads(data)
                    integrity=_sha(data)==r["output_sha256"]
                    ok=ok and integrity and r["sequence"]==len(result)
                    if r["kind"]=="compose":
                        report=data.get("markdown")
                    if r["kind"]=="verify":
                        verifier=data.get("verified") is True
                    result.append({"sequence":r["sequence"],"step_id":r["step_id"],
                                   "kind":r["kind"],"tool":r["tool_name"],
                                   "output_sha256":r["output_sha256"],
                                   "integrity_valid":integrity,
                                   "executed_at_utc":r["executed_at"].isoformat()})
                verified=(graph["state"]=="completed"
                          and graph["next_sequence"]==len(plan)
                          and len(receipts)==len(plan) and ok and verifier)
                return {"goal_id":goal_id,"state":graph["state"],
                        "blocked_reason":graph["blocked_reason"],
                        "completed_steps":graph["next_sequence"],
                        "total_steps":len(plan),"verified":verified,
                        "receipts":result,
                        "report_markdown":report[:12000] if isinstance(report,str) else None}
        finally:
            await pool.close()

    @tool("graph_cancel")
    async def graph_cancel(goal_id: str) -> dict:
        """Cancel an eligible historical graph. No new wakes are dispatched."""
        try:
            _uuid(goal_id)
        except ValueError:
            return {"status":"invalid_goal_id"}
        pool=await _pool()
        try:
            async with pool.acquire() as con:
                outcome=await con.execute(
                    """UPDATE dz_execution_graphs
                       SET state='cancelled',updated_at=now()
                       WHERE goal_id=$1 AND user_id=$2 AND conversation_id=$3
                         AND state IN ('preparing','active')""",
                    goal_id,user_id,conversation_id,
                )
            return {"goal_id":goal_id,
                    "status":"cancelled" if outcome=="UPDATE 1" else "not_cancellable"}
        finally:
            await pool.close()

    return [graph_status, graph_cancel]
