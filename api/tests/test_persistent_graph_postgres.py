"""Real disposable PostgreSQL historical receipts, integrity and owner isolation."""
import asyncio
import json
import os
from uuid import uuid4
from unittest.mock import patch
import asyncpg
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_platform.persistent_graph import SCHEMA, _sha, graph_tools
from agent_platform.personal_goal_tools import SCHEMA as GOAL_SCHEMA, personal_goal_tools

def test_legacy_history_owner_scope_and_integrity():
    dsn = os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    uid, sid, cid, other, goal, personal = (str(uuid4()) for _ in range(6))
    async def scenario():
        con = await asyncpg.connect(dsn)
        try:
            await con.execute(SCHEMA)
            await con.execute(GOAL_SCHEMA)
            plan = [{"id":"compose"}, {"id":"verify"}]
            await con.execute("""INSERT INTO dz_execution_graphs
                (goal_id,user_id,session_id,conversation_id,plan_sha256,plan,state,next_sequence)
                VALUES($1,$2,$3,$4,$5,$6::jsonb,'completed',2)""",
                goal,uid,sid,cid,_sha(plan),json.dumps(plan))
            for seq, kind, data in [(0,"compose",{"markdown":"Stored report"}),(1,"verify",{"verified":True})]:
                await con.execute("""INSERT INTO dz_execution_graph_steps
                    (goal_id,sequence,step_id,kind,output_data,output_sha256)
                    VALUES($1,$2,$3,$3,$4::jsonb,$5)""",
                    goal,seq,kind,json.dumps(data),_sha(data))
            await con.execute("""INSERT INTO dz_personal_mcp_goals
                (goal_id,user_id,session_id,conversation_id,total_wakes,objective_hash,state,next_sequence)
                VALUES($1,$2,$3,$4,1,$5,'completed',1)""", personal,uid,sid,cid,_sha("fixture"))
            await con.execute("""INSERT INTO dz_personal_mcp_receipts
                (goal_id,sequence,status,tool_names) VALUES($1,0,'completed','[]'::jsonb)""", personal)
            owner = graph_tools(user_id=uid,session_id=sid,conversation_id=cid)
            outsider = graph_tools(user_id=other,session_id=sid,conversation_id=cid)
            assert (await outsider[0].ainvoke({"goal_id":goal}))["status"] == "not_found"
            assert (await outsider[1].ainvoke({"goal_id":goal}))["status"] == "not_cancellable"
            status = await owner[0].ainvoke({"goal_id":goal})
            assert status["verified"] and status["report_markdown"] == "Stored report"
            await con.execute("UPDATE dz_execution_graph_steps SET output_data='{}'::jsonb WHERE goal_id=$1 AND sequence=0",goal)
            assert not (await owner[0].ainvoke({"goal_id":goal}))["verified"]
            pg = personal_goal_tools(user_id=uid,session_id=sid,conversation_id=cid)
            outsider_pg = personal_goal_tools(user_id=other,session_id=sid,conversation_id=cid)
            assert (await pg[0].ainvoke({"goal_id":personal}))["verified"]
            assert (await outsider_pg[0].ainvoke({"goal_id":personal}))["status"] == "not_found"
            assert (await outsider_pg[1].ainvoke({"goal_id":personal}))["status"] == "not_cancellable"
        finally:
            await con.execute("DELETE FROM dz_personal_mcp_receipts WHERE goal_id=$1",personal)
            await con.execute("DELETE FROM dz_personal_mcp_goals WHERE goal_id=$1",personal)
            await con.execute("DELETE FROM dz_execution_graph_steps WHERE goal_id=$1",goal)
            await con.execute("DELETE FROM dz_execution_graphs WHERE goal_id=$1",goal)
            await con.close()
    with patch.dict(os.environ, {"DRAGONZPYDER_AGENT_DATABASE_URL":dsn,
        "DRAGONZPYDER_EXECUTION_GRAPH_ENABLED":"1","DRAGONZPYDER_PERSONAL_GOAL_TOOLS_ENABLED":"1",
        "DRAGONZPYDER_PERSONAL_MCP_SCHEDULED_ENABLED":"0"},clear=False):
        asyncio.run(scenario())
