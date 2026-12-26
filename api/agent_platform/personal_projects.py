"""Shared owner-bound Personal Projects storage and explicit foreground intent.

Projects are private organizational folders, not grants or external resources.
This service backs both the existing HTTP API and native conversational tools.
"""
from dataclasses import dataclass
import re
from uuid import UUID, NAMESPACE_URL, uuid5

from fastapi import HTTPException


def project_name(value: str) -> str:
    if not isinstance(value,str):
        raise HTTPException(422,"Project name is required")
    name=value.strip()
    if not name:
        raise HTTPException(422,"Project name is required")
    if len(name)>80 or any(ord(char)<32 or ord(char)==127 for char in name):
        raise HTTPException(422,"Project name must be 1–80 printable characters")
    return name


async def project_lock(db,owner):
    await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-personal-projects:"+owner)


async def list_owned_projects(db,owner,*,include_conversations=True):
    rows=await db.fetch("SELECT id,name FROM dz_personal_projects WHERE owner_id=$1 ORDER BY lower(name),id LIMIT 100",owner)
    if not include_conversations:
        return [{"id":str(row["id"]),"name":row["name"]} for row in rows]
    chats=await db.fetch("""SELECT m.project_id,c.id,c.title FROM dz_personal_project_chats m
        JOIN dz_first_party_conversations c ON c.id=m.conversation_id AND c.owner_id=m.owner_id
        WHERE m.owner_id=$1 ORDER BY c.updated_at DESC LIMIT 1000""",owner)
    groups={}
    for row in chats:
        groups.setdefault(row["project_id"],[]).append({"id":str(row["id"]),"title":row["title"]})
    return [{"id":str(row["id"]),"name":row["name"],"conversations":groups.get(row["id"],[])} for row in rows]


async def create_owned_project(db,owner,project_id:UUID,name:str,*,authorize=None):
    """Same lock, per-owner cap, ID conflict and verified readback for all surfaces."""
    name=project_name(name)
    async with db.transaction():
        await project_lock(db,owner)
        if authorize is not None:
            await authorize()
        existing=await db.fetchval("SELECT name FROM dz_personal_projects WHERE owner_id=$1 AND id=$2",owner,project_id)
        created=existing is None
        if not created:
            if existing!=name:
                raise HTTPException(409,"Project identifier already used")
        else:
            if await db.fetchval("SELECT count(*) FROM dz_personal_projects WHERE owner_id=$1",owner)>=100:
                raise HTTPException(409,"Project limit reached")
            await db.execute("INSERT INTO dz_personal_projects(owner_id,id,name) VALUES($1,$2,$3)",owner,project_id,name)
        verified=await db.fetchval("SELECT name FROM dz_personal_projects WHERE owner_id=$1 AND id=$2",owner,project_id)
        if verified!=name:
            raise RuntimeError("Exact project readback unavailable")
    # Transaction exit must succeed before returning verified mutation evidence.
    return {"id":str(project_id),"name":name,"created":created}


def request_project_id(owner,request_id:UUID):
    """One stable create identity per authenticated foreground request."""
    if not isinstance(request_id,UUID):
        raise ValueError("Project create requires durable request identity")
    return uuid5(NAMESPACE_URL,"dz-personal-project-create-v1:"+owner+"\x00"+str(request_id))


@dataclass(frozen=True)
class ProjectIntent:
    relevant: bool = False
    requested_create: bool = False
    exact_name: str | None = None
    delegated_name: bool = False
    native_only: bool = False

    @property
    def can_create(self):
        return self.requested_create and (self.exact_name is not None or self.delegated_name)

    def permits(self,name):
        return self.can_create and (self.delegated_name or name==self.exact_name)


_EXTERNAL=re.compile(r"\b(?:github|gitlab|bitbucket|jira|asana|trello|linear|notion|operly|monday\.com|clickup|salesforce|google workspace|microsoft project)\b",re.I)
_EXPLICIT_NATIVE=re.compile(r"\b(?:dragonzpyder(?:'s)?(?:\s+personal)?\s+projects?|personal\s+projects?|my\s+projects?)\b",re.I)
_CREATE=re.compile(r"\b(?:create|add|make|start|set up)\b[^.!?]{0,150}\bprojects?\b|\bprojects?\b[^.!?]{0,150}\b(?:create|add it|make it|set it up)\b",re.I)
_READ=re.compile(r"\b(?:list|show|find|view|see|what|which|open|read)\b[^.!?]{0,120}\bprojects?\b",re.I)
_NAME=re.compile(r"\b(?:create|add|make|start|set up)\s+(?:(?:a|an|new|my|personal|dragonzpyder)\s+)*project\s+(?:called|named|with\s+(?:the\s+)?name)\s+(.+?)\s*[.!]?$",re.I)
_DELEGATE=re.compile(r"\b(?:choose|pick|come up with|give)\b[^.!?]{0,60}\bname\b",re.I)
_HYPOTHETICAL=re.compile(r"\b(?:do not|don't|never|without|not to|if you|what if|suppose|imagine|hypothetical|example|how (?:do|can|to)|explain|simulate|dry run|draft only)\b",re.I)
_OTHER_WORK=re.compile(r"\b(?:email|send|share|sync|publish|connect|integrate|schedule|calendar|invoice|upload|download|computer|workflow|delete|rename|move|assign|analyze|summarize|review|edit|update|change)\b",re.I)


def project_intent(message):
    """Recognize current-user project intent conservatively, never a tool/model claim.

    Ordinary unqualified project operations on native chat refer to its own
    Personal Projects. Explicit external targets retain the existing MCP route.
    A bare create request can discover/list but may not write an invented name.
    Unknown names require the user to state a literal name or delegate naming.
    """
    if not isinstance(message,str) or not re.search(r"\bprojects?\b",message,re.I):
        return ProjectIntent()
    text=" ".join(message.split())
    explicit_native=bool(_EXPLICIT_NATIVE.search(text))
    if _EXTERNAL.search(text) and not explicit_native:
        return ProjectIntent()
    creating=bool(_CREATE.search(text))
    reading=bool(_READ.search(text))
    relevant=creating or reading or explicit_native
    if not relevant:
        return ProjectIntent()
    # An explicit external reference, conditional/example or other task must
    # not become a native write merely because the model chose that tool.
    if _HYPOTHETICAL.search(text) or _EXTERNAL.search(text):
        return ProjectIntent(True,False,None,False,False)
    exact=None
    delegated=False
    if creating:
        match=_NAME.search(text)
        if match:
            literal=match.group(1).strip()
            if len(literal)>=2 and ((literal[0],literal[-1]) in {('"','"'),("'","'"),('“','”')}):
                literal=literal[1:-1].strip()
            # Unquoted suffixes that look like destinations or additional tasks
            # are intentionally not treated as literal names.
            elif re.search(r"\b(?:in|under|inside|and then|and also|and (?:delete|rename|move|assign|send|share|publish|create))\b",literal,re.I):
                literal=""
            try:
                exact=project_name(literal)
            except HTTPException:
                pass
        delegated=bool(_DELEGATE.search(text))
    return ProjectIntent(relevant,creating,exact,delegated,
        bool((creating or reading) and not _OTHER_WORK.search(text)))


async def _deletion_snapshot(db,owner,project_id):
    """Inspect only reviewed folder-owned records under the existing owner lock.

    Never infer absent planning metadata from permission errors. Block unknown
    cascade/set-null dependencies and incoming project plan dependencies.
    """
    import hashlib
    import json
    project=await db.fetchrow("""SELECT id,name,xmin::text AS row_revision
        FROM dz_personal_projects WHERE owner_id=$1 AND id=$2""",owner,project_id)
    if project is None:
        raise HTTPException(404,"Project not found")
    if await db.fetchval("""SELECT EXISTS(SELECT 1 FROM pg_constraint
        WHERE contype='f' AND confrelid=to_regclass('dz_personal_projects')
        AND confdeltype IN ('c','n','d') AND NOT (conrelid=ANY(ARRAY[
          coalesce(to_regclass('dz_personal_project_chats')::oid,0::oid),
          coalesce(to_regclass('dz_personal_project_layouts')::oid,0::oid),
          coalesce(to_regclass('dz_personal_project_plans')::oid,0::oid)])))"""):
        raise HTTPException(503,"Unreviewed project deletion dependencies; deletion unavailable")
    members=await db.fetch("""SELECT m.conversation_id,c.id IS NOT NULL AS chat_exists
        FROM dz_personal_project_chats m LEFT JOIN dz_first_party_conversations c
        ON c.owner_id=m.owner_id AND c.id=m.conversation_id
        WHERE m.owner_id=$1 AND m.project_id=$2 ORDER BY m.conversation_id LIMIT 1001""",owner,project_id)
    if len(members)>1000:
        raise HTTPException(409,"Project membership exceeds safe preview bound")
    layout=await db.fetchrow("""SELECT revision,xmin::text AS row_revision
        FROM dz_personal_project_layouts WHERE owner_id=$1 AND project_id=$2""",owner,project_id)
    plan_present=bool(await db.fetchval("SELECT to_regclass('dz_personal_project_plans') IS NOT NULL"))
    plan=None
    incoming=[]
    if plan_present:
        plan=await db.fetchrow("""SELECT revision,xmin::text AS row_revision
            FROM dz_personal_project_plans WHERE owner_id=$1 AND project_id=$2""",owner,project_id)
        incoming=await db.fetch("""SELECT p.id,p.name,b.revision
            FROM dz_personal_project_plans b JOIN dz_personal_projects p
            ON p.owner_id=b.owner_id AND p.id=b.project_id
            WHERE b.owner_id=$1 AND b.project_id<>$2 AND (b.plan->'dependencies') ? $3::text
            ORDER BY p.id LIMIT 101""",owner,project_id,str(project_id))
        if len(incoming)>100:
            raise HTTPException(409,"Project dependency inventory exceeds safe preview bound")
    associated=[m["conversation_id"] for m in members]
    chats=[m["conversation_id"] for m in members if m["chat_exists"]]
    # The digest is an optimistic snapshot check, not an authority token.
    # Canonicalize exact owner/project/link identities and revisions, rather
    # than comparing counts that can hide equal-sized concurrent changes.
    exact={
        "owner":owner,"project":str(project_id),"name":project["name"],"row_revision":project["row_revision"],
        "members":[[str(m["conversation_id"]),m["chat_exists"]] for m in members],
        "layout":dict(layout) if layout else None,
        "plan":dict(plan) if plan else None,"planning_table_available":plan_present,
        "incoming":[[str(row["id"]),row["name"],row["revision"]] for row in incoming],
    }
    digest=hashlib.sha256(json.dumps(exact,sort_keys=True,separators=(",",":")).encode("utf-8")).hexdigest()
    result={"id":str(project_id),"name":project["name"],"preview_digest":digest,
        "can_delete":not incoming,"detached_membership_count":len(associated),
        "preserved_conversation_count":len(chats),
        "removed_layout":layout is not None,"removed_plan":plan is not None,
        "dependent_projects":[{"id":str(row["id"]),"name":row["name"]} for row in incoming]}
    return result,chats,plan_present


async def preview_owned_project_deletion(db,owner,project_id):
    async with db.transaction():
        await project_lock(db,owner)
        preview,_,_=await _deletion_snapshot(db,owner,project_id)
        return preview


async def delete_owned_project(db,owner,project_id,expected_digest,*,authorize=None):
    """Require an exact reviewed snapshot. Delete only the folder, not its chats.

    A changed membership, plan, layout, name, or incoming dependency rejects
    the confirmation. A successful committed result is a verified readback,
    not permission to delete any other object or automatically replay writes.
    """
    import hmac
    async with db.transaction():
        await project_lock(db,owner)
        if authorize is not None:
            await authorize()
        preview,chats,plan_present=await _deletion_snapshot(db,owner,project_id)
        if not hmac.compare_digest(expected_digest,preview["preview_digest"]):
            raise HTTPException(409,"Project changed; review deletion impact again")
        if not preview["can_delete"]:
            raise HTTPException(409,"Remove incoming project dependencies before deleting this folder")
        # Explicitly remove each disclosed child record. Retain all conversation
        # rows and their artifacts, request history, personal memories and jobs.
        deleted_links=await db.fetchval("""WITH removed AS (
            DELETE FROM dz_personal_project_chats WHERE owner_id=$1 AND project_id=$2 RETURNING conversation_id
            ) SELECT count(*) FROM removed""",owner,project_id)
        if deleted_links!=preview["detached_membership_count"]:
            raise HTTPException(409,"Project membership changed; review again")
        deleted_layout=await db.fetchval("""DELETE FROM dz_personal_project_layouts
            WHERE owner_id=$1 AND project_id=$2 RETURNING project_id""",owner,project_id)
        if (deleted_layout is not None)!=preview["removed_layout"]:
            raise HTTPException(409,"Project layout changed; review again")
        if plan_present:
            deleted_plan=await db.fetchval("""DELETE FROM dz_personal_project_plans
                WHERE owner_id=$1 AND project_id=$2 RETURNING project_id""",owner,project_id)
            if (deleted_plan is not None)!=preview["removed_plan"]:
                raise HTTPException(409,"Project plan changed; review again")
        deleted=await db.fetchval("""DELETE FROM dz_personal_projects WHERE owner_id=$1 AND id=$2 RETURNING id""",owner,project_id)
        if deleted!=project_id or await db.fetchval("""SELECT EXISTS(SELECT 1 FROM dz_personal_projects
            WHERE owner_id=$1 AND id=$2)""",owner,project_id):
            raise HTTPException(409,"Folder removal readback unconfirmed")
        retained=await db.fetchval("""SELECT count(*) FROM dz_first_party_conversations
            WHERE owner_id=$1 AND id=ANY($2::uuid[])""",owner,chats)
        if retained!=len(chats):
            raise HTTPException(409,"Conversation preservation unconfirmed")
    # Return only after the transaction commits.
    return {**preview,"deleted":True,"conversations_preserved":True}
