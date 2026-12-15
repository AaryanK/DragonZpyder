from uuid import uuid4
import asyncio
from contextlib import asynccontextmanager
import pytest

from agent_platform.project_planning import ProjectPlan, ProjectPlanUpdate, validate_dependencies, project_plan_view, update_project_plan
from fastapi import HTTPException


def fixture_graph():
    a,b,c=uuid4(),uuid4(),uuid4()
    return (a,b,c),{
        a:{"name":"A","revision":1,"plan":ProjectPlan(dependencies=[b])},
        b:{"name":"B","revision":1,"plan":ProjectPlan(state="active")},
        c:{"name":"C","revision":0,"plan":ProjectPlan()},
    }


def test_project_dependency_owner_scope_and_cycles():
    (a,b,c),graph=fixture_graph()
    assert project_plan_view(graph,a)["pending_dependencies"][0]["project_id"]==str(b)
    validate_dependencies(graph,c,ProjectPlan(dependencies=[a]))
    for p in (ProjectPlan(dependencies=[uuid4()]),ProjectPlan(dependencies=[b]),ProjectPlan(dependencies=[a])):
        with pytest.raises(ValueError):
            validate_dependencies(graph,b,p)
    graph[b]["plan"]=ProjectPlan(state="completed")
    assert project_plan_view(graph,a)["pending_dependencies"]==[]
    del graph[b]
    assert project_plan_view(graph,a)["pending_dependencies"][0]["state"]=="unavailable"


def test_project_plan_revision_fence_and_readback():
    (a,b,c),graph=fixture_graph()
    class DB:
        writes=0
        @asynccontextmanager
        async def transaction(self):yield
        async def execute(self,sql,*args):
            assert "pg_advisory_xact_lock" in sql and args==("dz-personal-projects:owner",)
        async def fetch(self,sql,*args):
            assert "p.owner_id=$1" in sql and "b.owner_id=p.owner_id" in sql and args==("owner",)
            return [{"id":pid,"name":v["name"],"revision":v["revision"],"plan":v["plan"].model_dump_json() if v["revision"] else None} for pid,v in graph.items()]
        async def fetchrow(self,sql,*args):
            import json
            owner,pid,rev,plan=args
            assert owner=="owner" and pid==a
            self.writes+=1
            graph[pid]={**graph[pid],"revision":rev,"plan":ProjectPlan.model_validate(json.loads(plan))}
            return {"revision":rev,"plan":plan}
    async def run():
        db=DB()
        payload=ProjectPlanUpdate(expected_revision=1,objective="Build verified output",priority="high",dependencies=[b])
        result=await update_project_plan(db,owner="owner",project_id=a,payload=payload)
        assert result["revision"]==2 and result["plan"]["priority"]=="high"
        assert db.writes==1
        with pytest.raises(HTTPException) as e:
            await update_project_plan(db,owner="owner",project_id=a,payload=payload)
        assert e.value.status_code==409 and db.writes==1
        with pytest.raises(HTTPException) as e:
            await update_project_plan(db,owner="owner",project_id=uuid4(),payload=payload)
        assert e.value.status_code==404 and db.writes==1
    asyncio.run(run())


def test_project_attention_orders_explicit_deadlines_dependencies_and_priority():
    from datetime import date
    from agent_platform.project_planning import project_attention
    (a,b,c),graph=fixture_graph()
    graph[a]["plan"]=ProjectPlan(objective="Complete report",priority="high",target_date="2026-12-14",dependencies=[b])
    graph[b]["plan"]=ProjectPlan(objective="Check data",priority="critical",target_date="2026-12-18")
    graph[c]["plan"]=ProjectPlan(objective="Paused",priority="critical",target_date="2026-01-01",state="paused")
    graph[c]["revision"]=1
    result=project_attention(graph,today=date(2026,12,15))
    assert [r["project_id"] for r in result["items"]]==[str(a),str(b)]
    assert result["items"][0]["reasons"]==["target_date_passed","pending_dependencies"]
    assert result["items"][1]["reasons"]==["target_date_approaching","blocking_other_projects"]
    assert all(r["requires_user_action"] for r in result["items"])
    assert project_attention(graph,today=date(2026,12,15),limit=1)["truncated"]
    graph[b]["plan"]=ProjectPlan(state="completed")
    assert project_attention(graph,today=date(2026,12,15))["items"][0]["reasons"]==["target_date_passed"]


def test_project_attention_includes_recorded_workflow_issues_even_without_saved_plan():
    from datetime import date
    from agent_platform.project_planning import project_attention
    (a,b,c),graph=fixture_graph()
    graph[a]["plan"]=ProjectPlan(objective="Complete report",target_date="2026-12-14")
    result=project_attention(graph,today=date(2026,12,15),workflow_issues={c:2})
    assert result["items"][0]["project_id"]==str(c)
    assert result["items"][0]["reasons"]==["workflow_requires_review"]
    assert result["items"][0]["workflows_requiring_review"]==2
    assert result["items"][0]["requires_user_action"] is True
    assert result["items"][1]["project_id"]==str(a)


def test_attention_surfaces_transitive_unplanned_and_paused_prerequisites():
    from datetime import date
    from agent_platform.project_planning import project_attention
    (a,b,c),graph=fixture_graph()
    graph[a]["plan"]=ProjectPlan(objective="Ship critical research",priority="critical",state="active",dependencies=[b])
    graph[b]["plan"]=ProjectPlan(state="paused",priority="low",dependencies=[c])
    rows={r["project_id"]:r for r in project_attention(graph,today=date(2026,12,15))["items"]}
    assert rows[str(b)]["reasons"]==["blocking_other_projects"]
    assert rows[str(c)]["reasons"]==["blocking_other_projects"]
    assert rows[str(b)]["dependent_projects_blocked"]==1
    assert rows[str(c)]["dependent_projects_blocked"]==1
    assert rows[str(b)]["priority"]=="low" and rows[str(c)]["revision"]==0
    # Completed branches do not propagate reminders to their prerequisites.
    graph[b]["plan"]=ProjectPlan(state="completed",dependencies=[c])
    rows={r["project_id"]:r for r in project_attention(graph,today=date(2026,12,15))["items"]}
    assert str(b) not in rows and str(c) not in rows
    # Removed prerequisite stays unavailable on the dependent project, not
    # fabricated as a project recommendation.
    graph[a]["plan"]=ProjectPlan(objective="Review missing prerequisite",dependencies=[uuid4()])
    rows=project_attention(graph,today=date(2026,12,15))["items"]
    assert len(rows)==1 and rows[0]["pending_dependencies"][0]["state"]=="unavailable"



def test_attention_inherits_deadline_without_fabricating_prerequisite_target():
    from datetime import date
    from agent_platform.project_planning import project_attention
    (a,b,c),graph=fixture_graph()
    graph[a]["plan"]=ProjectPlan(objective="Urgent launch",target_date="2026-12-15",dependencies=[b],state="active",priority="critical")
    graph[b]["plan"]=ProjectPlan(state="paused",priority="low")
    graph[c]={"name":"Unrelated","revision":1,"plan":ProjectPlan(objective="Unrelated",priority="critical",target_date="2026-12-20")}
    rows=project_attention(graph,today=date(2026,12,15))["items"]
    assert [r["project_id"] for r in rows]==[str(a),str(c),str(b)]
    # When the dependent is overdue, inherited urgency must beat a later
    # unrelated due date even if the prerequisite is low priority.
    graph[a]["plan"]=ProjectPlan(objective="Overdue launch",target_date="2026-12-14",dependencies=[b],state="active",priority="critical")
    rows=project_attention(graph,today=date(2026,12,15))["items"]
    assert [r["project_id"] for r in rows]==[str(a),str(b),str(c)]
    assert rows[1]["target_date"] is None and rows[1]["reasons"]==["blocking_other_projects"]
