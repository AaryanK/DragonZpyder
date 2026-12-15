"""Disposable PostgreSQL project plan isolation and revision/concurrency evidence."""
import asyncio
import os
import sys
from pathlib import Path
from uuid import uuid4

import pytest
import asyncpg
from fastapi import HTTPException

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform.project_planning import ProjectPlanUpdate, prepare_project_plans, read_project_plan, update_project_plan


@pytest.mark.skipif(not os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN"),reason="Disposable PostgreSQL fixture required")
def test_project_plans_postgres_owner_concurrency_and_recovery():
    dsn=os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    schema="project_plan_test_"+uuid4().hex
    a,b,foreign=uuid4(),uuid4(),uuid4()
    async def run():
        db=await asyncpg.connect(dsn)
        second=None
        try:
            await db.execute(f'CREATE SCHEMA "{schema}"')
            await db.execute(f'SET search_path TO "{schema}"')
            await db.execute("""CREATE TABLE dz_personal_projects (
                owner_id text NOT NULL, id uuid NOT NULL, name text NOT NULL,
                PRIMARY KEY(owner_id,id))""")
            await prepare_project_plans(db)
            await db.executemany("INSERT INTO dz_personal_projects VALUES($1,$2,$3)",
                [("owner-a",a,"Project A"),("owner-a",b,"Project B"),("owner-b",a,"Other owner's A"),("owner-b",foreign,"Other project")])
            second=await asyncpg.connect(dsn)
            await second.execute(f'SET search_path TO "{schema}"')
            def plan(revision,objective,**kw):
                return ProjectPlanUpdate(expected_revision=revision,objective=objective,**kw)
            async def update(conn,owner,pid,payload):
                return await update_project_plan(conn,owner=owner,project_id=pid,payload=payload)
            with pytest.raises(ValueError):
                await update(db,"owner-a",a,plan(0,"Invalid",dependencies=[foreign]))
            with pytest.raises(HTTPException) as err:
                await read_project_plan(db,owner="owner-a",project_id=foreign)
            assert err.value.status_code==404
            initial=await update(db,"owner-a",a,plan(0,"Initial",dependencies=[b]))
            assert initial["revision"]==1
            assert (await read_project_plan(second,owner="owner-b",project_id=a))["revision"]==0
            with pytest.raises(ValueError):
                await update(second,"owner-a",b,plan(0,"Cycle",dependencies=[a]))
            concurrent=await asyncio.gather(
                update(db,"owner-a",a,plan(1,"First",dependencies=[b])),
                update(second,"owner-a",a,plan(1,"Second",dependencies=[b])),
                return_exceptions=True)
            success=[r for r in concurrent if isinstance(r,dict)]
            rejected=[r for r in concurrent if isinstance(r,HTTPException)]
            assert len(success)==1 and len(rejected)==1 and rejected[0].status_code==409
            assert success[0]["revision"]==2
            await second.close();second=None
            second=await asyncpg.connect(dsn)
            await second.execute(f'SET search_path TO "{schema}"')
            assert await read_project_plan(second,owner="owner-a",project_id=a)==success[0]
            await update(second,"owner-a",b,plan(0,"Finished",state="completed"))
            assert (await read_project_plan(db,owner="owner-a",project_id=a))["pending_dependencies"]==[]
            from datetime import date
            from agent_platform.project_planning import read_project_attention
            await update(db,"owner-a",a,plan(2,"Critical milestone",target_date="2026-12-14",priority="critical",state="active",dependencies=[b]))
            await update(second,"owner-a",b,plan(1,"Reopened prerequisite",priority="low",state="paused"))
            attention=await read_project_attention(second,owner="owner-a",today=date(2026,12,15))
            assert [r["project_id"] for r in attention["items"]]==[str(a),str(b)]
            assert attention["items"][1]["reasons"]==["blocking_other_projects"]
            assert attention["items"][1]["target_date"] is None
            assert (await read_project_attention(second,owner="owner-b",today=date(2026,12,15)))["items"]==[]
            await db.execute("DELETE FROM dz_personal_projects WHERE owner_id=$1 AND id=$2","owner-a",b)
            assert (await read_project_plan(second,owner="owner-a",project_id=a))["pending_dependencies"][0]["state"]=="unavailable"
            assert not await db.fetchval("SELECT EXISTS(SELECT 1 FROM dz_personal_project_plans WHERE owner_id=$1 AND project_id=$2)","owner-a",b)
        finally:
            if second is not None:
                await second.close()
            try:
                await db.execute("RESET search_path")
                await db.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            finally:
                await db.close()
    asyncio.run(run())
