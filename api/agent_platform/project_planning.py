"""User-maintained project planning metadata, not scheduler state or grants."""
from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from fastapi import HTTPException


class ProjectPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    objective: str = Field(default="", max_length=2000)
    priority: Literal["low", "normal", "high", "critical"] = "normal"
    state: Literal["planned", "active", "paused", "completed"] = "planned"
    target_date: str | None = None
    dependencies: list[UUID] = Field(default_factory=list, max_length=20)

    @field_validator("target_date")
    @classmethod
    def canonical_date(cls, value):
        if value is not None and date.fromisoformat(value).isoformat() != value:
            raise ValueError("Use an ISO calendar date")
        return value

    @field_validator("dependencies")
    @classmethod
    def distinct_dependencies(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("Duplicate project dependency")
        return value


class ProjectPlanUpdate(ProjectPlan):
    expected_revision: int = Field(ge=0, lt=9007199254740991, strict=True)


async def prepare_project_plans(db):
    async with db.transaction():
        await db.execute("SELECT pg_advisory_xact_lock(hashtextextended('dz-personal-project-plan-schema',0))")
        await db.execute("""CREATE TABLE IF NOT EXISTS dz_personal_project_plans (
            owner_id text NOT NULL, project_id uuid NOT NULL,
            revision bigint NOT NULL CHECK(revision>0), plan jsonb NOT NULL,
            PRIMARY KEY(owner_id,project_id),
            FOREIGN KEY(owner_id,project_id) REFERENCES dz_personal_projects(owner_id,id) ON DELETE CASCADE)""")
    for privilege in ("SELECT","INSERT","UPDATE","DELETE"):
        if not await db.fetchval("SELECT has_table_privilege(current_user,$1,$2)", "dz_personal_project_plans", privilege):
            raise RuntimeError("Project plan storage permissions missing")


def owner_graph(rows):
    if len(rows)>100:
        raise ValueError("Project graph exceeds bound")
    result={}
    for row in rows:
        pid=row["id"]
        raw=row["plan"]
        plan=ProjectPlan.model_validate(json.loads(raw) if isinstance(raw,str) else raw) if raw is not None else ProjectPlan()
        result[pid]={"name":row["name"],"revision":int(row["revision"] or 0),"plan":plan}
    return result


async def load_graph(db,owner):
    rows=await db.fetch("""SELECT p.id,p.name,b.revision,b.plan FROM dz_personal_projects p
        LEFT JOIN dz_personal_project_plans b ON b.owner_id=p.owner_id AND b.project_id=p.id
        WHERE p.owner_id=$1 ORDER BY p.id LIMIT 101""",owner)
    return owner_graph(rows)


def validate_dependencies(graph,project_id,plan):
    """Reject unknown/other-owner dependencies and cycles before mutation."""
    if project_id not in graph or any(d not in graph or d==project_id for d in plan.dependencies):
        raise ValueError("Dependency must be a different existing personal project")
    edges={pid:entry["plan"].dependencies for pid,entry in graph.items()}
    edges[project_id]=plan.dependencies
    visited=set()
    visiting=set()
    def visit(pid):
        if pid in visiting:
            raise ValueError("Project dependencies would form a cycle")
        if pid in visited or pid not in edges:
            return
        visiting.add(pid)
        for dependency in edges[pid]:
            visit(dependency)
        visiting.remove(pid)
        visited.add(pid)
    for pid in edges:
        visit(pid)


def project_plan_view(graph,project_id):
    if project_id not in graph:
        raise HTTPException(404,"Project not found")
    entry=graph[project_id]
    plan=entry["plan"]
    deps=[]
    for pid in plan.dependencies:
        linked=graph.get(pid)
        deps.append({"project_id":str(pid),"name":linked["name"] if linked else None,
            "state":linked["plan"].state if linked and linked["revision"] else "unplanned" if linked else "unavailable"})
    pending=[d for d in deps if d["state"]!="completed"]
    return {"project_id":str(project_id),"revision":entry["revision"],"plan":plan.model_dump(mode="json"),
        "dependencies":deps,"pending_dependencies":pending,
        "note":"User-maintained planning status. It does not verify execution or authorize any action."}


def project_attention(graph, *, today, limit=20, workflow_issues=None):
    """Prioritize incomplete user-maintained goals without scheduling actions."""
    if not isinstance(today,date) or type(limit) is not int or not 1<=limit<=20:
        raise ValueError("Invalid attention query")
    priorities={"critical":0,"high":1,"normal":2,"low":3}
    rows=[]
    workflow_issues=workflow_issues or {}
    # A pending prerequisite may itself have no explicit plan or due date.
    # Derive reverse reachability from existing owner-scoped records only.
    # Completed prerequisites are terminal; never infer their execution status.
    blockers={}
    for root,entry in graph.items():
        p=entry["plan"]
        if not entry["revision"] or p.state not in ("planned","active") or not (p.objective.strip() or p.dependencies):
            continue
        pending=list(p.dependencies)
        visited={root}
        while pending:
            dependency=pending.pop()
            if dependency in visited:
                continue
            visited.add(dependency)
            linked=graph.get(dependency)
            if linked is None or (linked["revision"] and linked["plan"].state=="completed"):
                continue
            blockers.setdefault(dependency,set()).add(root)
            pending.extend(linked["plan"].dependencies)
    for pid,entry in graph.items():
        p=entry["plan"]
        issue_count=workflow_issues.get(pid,0)
        blocked_roots=blockers.get(pid,set())
        if not issue_count and not blocked_roots and (not entry["revision"] or p.state not in ("planned","active") or not (p.objective.strip() or p.dependencies)):
            continue
        view=project_plan_view(graph,pid)
        target=date.fromisoformat(p.target_date) if p.target_date else None
        overdue=target is not None and target<today
        due_soon=target is not None and today<=target<=today+timedelta(days=7)
        reasons=[]
        if issue_count:reasons.append("workflow_requires_review")
        if entry["revision"] and p.state in ("planned","active"):
            if overdue:reasons.append("target_date_passed")
            elif due_soon:reasons.append("target_date_approaching")
            if view["pending_dependencies"]:reasons.append("pending_dependencies")
            if not reasons and p.priority in ("critical","high"):reasons.append("high_priority")
        if blocked_roots and len(reasons)<3:
            reasons.append("blocking_other_projects")
        if not reasons:continue
        # Rank a prerequisite using the most important dependent goal while
        # preserving its own user-maintained priority in the response.
        effective_priority=min([priorities[p.priority],*(priorities[graph[root]["plan"].priority] for root in blocked_roots)])
        # Propagate deadlines as ordering evidence only. An inherited
        # deadline is never displayed as this project's own target date.
        inherited=[date.fromisoformat(graph[root]["plan"].target_date) for root in blocked_roots
                   if graph[root]["plan"].target_date]
        urgency_target=min([target or date.max,*inherited])
        urgency=1 if urgency_target<today else 2 if urgency_target<=today+timedelta(days=7) else 3
        own_urgency=1 if overdue else 2 if due_soon else 3
        key=(0 if issue_count else urgency,own_urgency,effective_priority,urgency_target,
             0 if not view["pending_dependencies"] else 1,-len(blocked_roots),str(pid))
        rows.append((key,{"project_id":str(pid),"name":entry["name"],"revision":entry["revision"],
            "priority":p.priority,"state":p.state,"target_date":p.target_date,
            "objective":p.objective[:400],"reasons":reasons,
            "pending_dependencies":view["pending_dependencies"],"workflows_requiring_review":issue_count,
            "dependent_projects_blocked":len(blocked_roots),"requires_user_action":True}))
    rows.sort(key=lambda r:r[0])
    return {"as_of_utc_date":today.isoformat(),"items":[r[1] for r in rows[:limit]],
        "truncated":len(rows)>limit,
        "note":"Derived planning reminders only; no background execution, notification or verified completion is implied."}


async def read_project_attention(db,*,owner,today,workflows_ready=False):
    graph=await load_graph(db,owner)
    available=workflows_ready and bool(await db.fetchval("SELECT COALESCE(has_table_privilege(current_user,to_regclass('dz_native_workflows'),'SELECT'),false)"))
    issues={}
    if available:
        rows=await db.fetch("""SELECT m.project_id, count(*)::bigint AS issue_count FROM dz_native_workflows w
            JOIN dz_personal_project_chats m ON m.owner_id=w.owner_id AND m.conversation_id::text=w.conversation_id::text
            JOIN dz_first_party_conversations c ON c.owner_id=m.owner_id AND c.id=m.conversation_id
            WHERE w.owner_id=$1 AND w.state IN ('blocked','uncertain') AND NOT w.cancel_requested
            GROUP BY m.project_id ORDER BY m.project_id LIMIT 101""",owner)
        issues={r["project_id"]:int(r["issue_count"]) for r in rows if r["project_id"] in graph}
    return {**project_attention(graph,today=today,workflow_issues=issues),
            "workflow_coverage":"native_durable_only" if available else "unavailable"}


async def read_project_plan(db,*,owner,project_id):
    return project_plan_view(await load_graph(db,owner),project_id)


async def update_project_plan(db,*,owner,project_id,payload):
    plan=ProjectPlan.model_validate(payload.model_dump(exclude={"expected_revision"}))
    async with db.transaction():
        # Serialize with existing project create, rename, delete and membership writes.
        await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-personal-projects:"+owner)
        graph=await load_graph(db,owner)
        current=project_plan_view(graph,project_id)
        if current["revision"]!=payload.expected_revision:
            raise HTTPException(409,"Project plan changed; refresh before saving")
        validate_dependencies(graph,project_id,plan)
        if current["revision"] and graph[project_id]["plan"]==plan:
            return current
        revision=current["revision"]+1
        saved=await db.fetchrow("""INSERT INTO dz_personal_project_plans(owner_id,project_id,revision,plan)
            VALUES($1,$2,$3,$4::jsonb) ON CONFLICT(owner_id,project_id) DO UPDATE
            SET revision=excluded.revision,plan=excluded.plan RETURNING revision,plan""",
            owner,project_id,revision,plan.model_dump_json())
        raw=saved["plan"]
        if saved["revision"]!=revision or ProjectPlan.model_validate(json.loads(raw) if isinstance(raw,str) else raw)!=plan:
            raise RuntimeError("Project plan readback mismatch")
        graph[project_id]={**graph[project_id],"revision":revision,"plan":plan}
        return project_plan_view(graph,project_id)
