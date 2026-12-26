"""Owner-scoped, bounded native task and file inventory reads.

These are observations of the same durable records as the Personal Tasks and
Library surfaces. They are not scheduler health probes, content readers, or
new workflow grants. No provider, token, plan body, file bytes or mutation.
"""
from dataclasses import dataclass
import re
from typing import Literal


@dataclass(frozen=True)
class InventoryIntent:
    tasks: bool = False
    files: bool = False
    native_only: bool = False

    @property
    def relevant(self):
        return self.tasks or self.files


_EXTERNAL=re.compile(r"\b(?:google drive|gdrive|dropbox|onedrive|sharepoint|github|gitlab|jira|asana|trello|linear|notion|operly|google calendar|outlook|gmail|slack|teams)\b",re.I)
_NATIVE=re.compile(r"\b(?:dragonzpyder|native|personal library|personal tasks|here in my account)\b",re.I)
_READ=re.compile(r"\b(?:show|list|view|find|see|read|what|which|recent|latest|check|how many|how much|remaining|left|used|usage)\b",re.I)
_TASKS=re.compile(r"\b(?:scheduled tasks?|scheduled work|scheduled jobs?|tasks?|workflows?|automations?|recurring schedules?|event subscriptions?)\b",re.I)
_FILES=re.compile(r"\b(?:files?|file library|library)\b",re.I)
_OWN_STORAGE=re.compile(r"\b(?:my|personal|native|dragonzpyder(?:'s)?|account)\s+(?:storage|(?:file|storage) quota)\b|\bhow much storage (?:do i have|is left|have i used)\b",re.I)
_MUTATE_OR_CONTENT=re.compile(r"\b(?:create|schedule|cancel|delete|rename|modify|edit|update|reschedule|run now|download|upload|open|inspect contents?|contents? of|summarize|transcribe|extract|send|share|publish|connect|integrate|sync|move|copy)\b",re.I)


def inventory_intent(message):
    """Admit first-party list intent only, never a mutation or arbitrary file read."""
    if not isinstance(message,str) or not _READ.search(message):
        return InventoryIntent()
    external=bool(_EXTERNAL.search(message))
    if external and not _NATIVE.search(message):
        return InventoryIntent()
    if _MUTATE_OR_CONTENT.search(message):
        # Other methods need their own reviewed capabilities and authority.
        return InventoryIntent()
    tasks=bool(_TASKS.search(message))
    files=bool(_FILES.search(message) or _OWN_STORAGE.search(message))
    return InventoryIntent(tasks,files,bool((tasks or files) and not external))


# Fixed SQL projections of metadata from the same four owner-bound ledgers
# used by the native Goals/Workflows/Recurring/Event pages. Do not SELECT *:
# sessions, plan bodies, provider IDs, filters, content and grants stay private.
TaskSource=Literal["workflows","recurring","events","legacy_goals"]
_SOURCES={
    "workflows":"""
        SELECT w.goal_id::text AS id,left(w.plan->>'objective',160) AS title,
               w.state,w.next_sequence AS completed_phases,
               CASE WHEN jsonb_typeof(w.plan->'phases')='array'
                    THEN jsonb_array_length(w.plan->'phases') END AS total_phases,
               CASE WHEN w.state='active' AND w.next_sequence=0
                    THEN to_jsonb(w)->>'scheduled_wake_at' END AS next_scheduled_wake,
               coalesce(w.plan->>'execution_mode','serial') AS execution_mode,
               w.cancel_requested,w.updated_at::text AS updated_at
        FROM dz_native_workflows w WHERE w.owner_id=$1
        ORDER BY w.updated_at DESC,w.goal_id LIMIT $2 OFFSET $3
    """,
    "recurring":"""
        SELECT id::text AS id,left(plan->>'objective',160) AS title,state,
               expression AS expression_utc,max_runs,claimed_runs,expires_at::text AS expires_at,
               created_at::text AS created_at
        FROM dz_native_crons WHERE owner_id=$1
        ORDER BY created_at DESC,id LIMIT $2 OFFSET $3
    """,
    "events":"""
        SELECT id::text AS id,left(plan->>'objective',160) AS title,state,event_type,
               max_runs,claimed_runs,expires_at::text AS expires_at,created_at::text AS created_at
        FROM dz_event_subscriptions WHERE owner_id=$1
        ORDER BY created_at DESC,id LIMIT $2 OFFSET $3
    """,
    "legacy_goals":"""
        SELECT g.goal_id::text AS id,left(c.title,160) AS title,g.state,
               g.next_sequence AS completed_wakes,g.total_wakes,
               CASE WHEN g.state='active'
                    THEN (to_jsonb(g)->'scheduled_wakes_at')->>g.next_sequence END AS next_scheduled_wake,
               g.updated_at::text AS updated_at
        FROM dz_personal_mcp_goals g
        LEFT JOIN dz_first_party_conversations c
          ON c.id::text=g.conversation_id::text AND c.owner_id=g.user_id
        WHERE g.user_id=$1 ORDER BY g.updated_at DESC,g.goal_id LIMIT $2 OFFSET $3
    """,
}


async def list_owned_task_metadata(db,owner,*,source:TaskSource|None=None,limit=20,offset=0):
    """Return bounded recorded status per source; missing/disabled is not empty."""
    import asyncio
    import os
    import asyncpg
    from .hatchet_library_events import ready as event_ready
    if source is not None and source not in _SOURCES:
        raise ValueError("Unknown native task source")
    if type(limit) is not int or not 1<=limit<=20 or type(offset) is not int or not 0<=offset<=10000:
        raise ValueError("Invalid native inventory pagination")
    wanted=(source,) if source is not None else tuple(_SOURCES)
    reports={}
    for name in wanted:
        if (name=="legacy_goals" and os.getenv("DRAGONZPYDER_FIRST_PARTY_GOAL_MANAGEMENT_ENABLED")!="1"
                or name=="events" and not event_ready()):
            reports[name]={"status":"unavailable","reason":"feature_not_ready","items":[],"next_offset":None}
            continue
        try:
            async with asyncio.timeout(3):
                rows=await db.fetch(_SOURCES[name],owner,limit+1,offset)
        except (asyncpg.PostgresError,asyncpg.InterfaceError,OSError,TimeoutError):
            reports[name]={"status":"unavailable","reason":"record_read_unavailable","items":[],"next_offset":None}
            continue
        reports[name]={"status":"available","items":[dict(row) for row in rows[:limit]],
                       "next_offset":offset+limit if len(rows)>limit else None}
    available=sum(item["status"]=="available" for item in reports.values())
    return {"coverage":"complete" if available==len(reports) else "partial" if available else "unavailable",
            **({"status":"failed","error_code":"storage_unavailable"} if not available else {}),
            "sources":reports,
            "semantics":"Recorded current states only. Not live scheduler health, and no next cron/event run is inferred. An unavailable source is not an empty schedule. Coverage applies to requested sources; next_offset indicates additional recorded rows."}
