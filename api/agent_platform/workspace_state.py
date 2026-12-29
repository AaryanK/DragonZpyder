"""Personal workspace presentation and authored application state services.

Project folders, layouts, named workspaces, shared tables, extension manifests
and saved dataset values are independent of chat execution. HTTP adapters and
workflow tools share these owner-scoped services and exact revision
readback; presentation state never grants authority to run capabilities.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import secrets
from typing import Literal
from uuid import UUID, uuid5, NAMESPACE_URL

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .personal_dependencies import _require_conversation


# Personal project folders are organization only, never an execution permission.
class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    name: str = Field(min_length=1, max_length=80)

class ProjectRename(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)

async def _require_storage_permissions(db, tables, denial):
    """Check every required privilege, stopping on the first missing grant."""
    for table in tables:
        for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
            if not await db.fetchval("SELECT has_table_privilege(current_user,$1,$2)", table, privilege):
                raise RuntimeError(denial)


async def prepare_projects(db):
    if not await db.fetchval("SELECT to_regclass('dz_personal_projects') IS NOT NULL AND to_regclass('dz_personal_project_chats') IS NOT NULL"):
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended('dz-personal-project-schema',0))")
            await db.execute("""CREATE TABLE IF NOT EXISTS dz_personal_projects (
                owner_id text NOT NULL, id uuid NOT NULL,
                name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 80),
                PRIMARY KEY(owner_id,id));
                CREATE TABLE IF NOT EXISTS dz_personal_project_chats (
                owner_id text NOT NULL, conversation_id uuid NOT NULL, project_id uuid NOT NULL,
                PRIMARY KEY(owner_id,conversation_id),
                FOREIGN KEY(owner_id,project_id) REFERENCES dz_personal_projects(owner_id,id) ON DELETE CASCADE);""")
    if not await db.fetchval("SELECT to_regclass('dz_personal_project_layouts') IS NOT NULL"):
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended('dz-personal-project-schema',0))")
            await db.execute("""CREATE TABLE IF NOT EXISTS dz_personal_project_layouts (
                owner_id text NOT NULL, project_id uuid NOT NULL,
                revision bigint NOT NULL CHECK (revision > 0),
                layout jsonb, previous_layout jsonb,
                PRIMARY KEY(owner_id,project_id),
                FOREIGN KEY(owner_id,project_id) REFERENCES dz_personal_projects(owner_id,id) ON DELETE CASCADE);""")
    await _require_storage_permissions(db, ("dz_personal_projects","dz_personal_project_chats","dz_personal_project_layouts"), "Project storage permissions missing")

async def prepare_conversation_layouts(db):
    # Isolated readiness: missing migration privileges must not disable projects.
    if not await db.fetchval("SELECT to_regclass('dz_personal_conversation_layouts') IS NOT NULL"):
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended('dz-personal-conversation-layout-schema',0))")
            await db.execute("""CREATE TABLE IF NOT EXISTS dz_personal_conversation_layouts (
                owner_id text NOT NULL, conversation_id uuid NOT NULL,
                revision bigint NOT NULL CHECK (revision > 0),
                layout jsonb, previous_layout jsonb,
                PRIMARY KEY(owner_id,conversation_id),
                FOREIGN KEY(conversation_id) REFERENCES dz_first_party_conversations(id) ON DELETE CASCADE);""")
    await _require_storage_permissions(db, ("dz_personal_conversation_layouts",), "Conversation layout storage permissions missing")


async def prepare_personal_extensions(db):
    if not await db.fetchval("SELECT to_regclass('dz_personal_extensions') IS NOT NULL"):
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended('dz-personal-extension-schema-v1',0))")
            await db.execute("""CREATE TABLE IF NOT EXISTS dz_personal_extensions (
                owner_id text NOT NULL, identifier text NOT NULL,
                revision bigint NOT NULL CHECK (revision>0), manifest jsonb NOT NULL,
                sha256 char(64) NOT NULL, enabled boolean NOT NULL DEFAULT false,
                updated_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY(owner_id,identifier))""")
    await _require_storage_permissions(db, ("dz_personal_extensions",), "Extension storage permissions missing")


async def prepare_shared_applications(db):
    # Independent application objects contain only explicitly authored data.
    # A grant never conveys the creator's chat, account, artifact or MCP access.
    async with db.transaction():
        await db.execute("SELECT pg_advisory_xact_lock(hashtextextended('dz-shared-app-schema-v1',0))")
        if not await db.fetchval("SELECT to_regclass('dz_shared_applications') IS NOT NULL AND to_regclass('dz_shared_application_members') IS NOT NULL AND to_regclass('dz_shared_application_invites') IS NOT NULL"):
            await db.execute("""CREATE TABLE IF NOT EXISTS dz_shared_applications (
                id uuid PRIMARY KEY, owner_id text NOT NULL, title text NOT NULL,
                revision bigint NOT NULL CHECK (revision>0), data jsonb NOT NULL,
                updated_at timestamptz NOT NULL DEFAULT now());
                CREATE TABLE IF NOT EXISTS dz_shared_application_members (
                app_id uuid NOT NULL REFERENCES dz_shared_applications(id) ON DELETE CASCADE,
                principal_id text NOT NULL, role text NOT NULL CHECK (role IN ('viewer','editor')),
                label text NOT NULL, PRIMARY KEY(app_id,principal_id));
                CREATE TABLE IF NOT EXISTS dz_shared_application_invites (
                token_hash char(64) PRIMARY KEY, app_id uuid NOT NULL REFERENCES dz_shared_applications(id) ON DELETE CASCADE,
                role text NOT NULL CHECK (role IN ('viewer','editor')),
                expires_at timestamptz NOT NULL);""")
    await _require_storage_permissions(db, ("dz_shared_applications","dz_shared_application_members","dz_shared_application_invites"), "Shared application storage permissions missing")


async def prepare_named_workspaces(db):
    # Named configurations reference the canonical conversation and its
    # datasets, rather than copying them into a second application store.
    if not await db.fetchval("SELECT to_regclass('dz_personal_named_workspaces') IS NOT NULL"):
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended('dz-personal-named-workspaces-schema',0))")
            await db.execute("""CREATE TABLE IF NOT EXISTS dz_personal_named_workspaces (
                owner_id text NOT NULL, id uuid NOT NULL, conversation_id uuid NOT NULL,
                name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 80),
                revision bigint NOT NULL CHECK (revision > 0),
                layout jsonb NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY(owner_id,id),
                FOREIGN KEY(conversation_id) REFERENCES dz_first_party_conversations(id) ON DELETE CASCADE)""")
    await _require_storage_permissions(db, ("dz_personal_named_workspaces",), "Named workspace storage permissions missing")


async def prepare_workspace_values(db):
    if not await db.fetchval("SELECT to_regclass('dz_personal_workspace_values') IS NOT NULL"):
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended('dz-personal-workspace-values-schema',0))")
            await db.execute("""CREATE TABLE IF NOT EXISTS dz_personal_workspace_values (
                owner_id text NOT NULL, conversation_id uuid NOT NULL, request_id uuid NOT NULL,
                widget_path text NOT NULL, schema_hash char(64) NOT NULL,
                revision bigint NOT NULL CHECK (revision > 0), values_json jsonb NOT NULL,
                value_kind text CHECK (value_kind IN ('numeric','text','toggle','tasks')),
                PRIMARY KEY(owner_id,conversation_id,request_id,widget_path,schema_hash),
                FOREIGN KEY(conversation_id) REFERENCES dz_first_party_conversations(id) ON DELETE CASCADE);""")
    if not await db.fetchval("""SELECT EXISTS (SELECT 1 FROM pg_attribute
        WHERE attrelid='dz_personal_workspace_values'::regclass AND attname='value_kind' AND NOT attisdropped)"""):
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended('dz-personal-workspace-values-schema',0))")
            await db.execute("""ALTER TABLE dz_personal_workspace_values ADD COLUMN IF NOT EXISTS
                value_kind text CHECK (value_kind IN ('numeric','text','toggle','tasks'))""")
    if not await db.fetchval("""SELECT EXISTS (SELECT 1 FROM pg_attribute
        WHERE attrelid='dz_personal_workspace_values'::regclass AND attname='schema_json' AND NOT attisdropped)"""):
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended('dz-personal-workspace-values-schema',0))")
            await db.execute("ALTER TABLE dz_personal_workspace_values ADD COLUMN IF NOT EXISTS schema_json text")
    await _require_storage_permissions(db, ("dz_personal_workspace_values",), "Workspace value storage permissions missing")


def _projects_ready(request):
    if not getattr(request.app.state,"personal_projects_ready",False):
        raise HTTPException(503,"Project storage unavailable")

# Preserve one shared project name, storage and lock contract for HTTP/chat.
from .personal_projects import project_name as _project_name, project_lock as _project_lock

async def _require_project(db,owner,project_id):
    if not await db.fetchval("SELECT 1 FROM dz_personal_projects WHERE owner_id=$1 AND id=$2",owner,project_id):
        raise HTTPException(404,"Project not found")


def _project_plans_ready(request):
    _projects_ready(request)
    if not getattr(request.app.state,"personal_project_plans_ready",False):
        raise HTTPException(503,"Project planning unavailable")


class ProjectDeleteConfirmation(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    expected_digest:str=Field(pattern=r"^[0-9a-f]{64}$")
    confirm:Literal[True]


# Project layout is presentation state only. It never grants execution authority.
class DeskPanel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1,max_length=26)
    size: int = Field(ge=1, le=4, strict=True)
    locked: bool|None=Field(default=None,strict=True)

class DeskApplicationRef(BaseModel):
    model_config=ConfigDict(extra="forbid")
    request_id: UUID
    widget_index: int=Field(ge=0,le=63,strict=True)

class DeskComponentBinding(DeskApplicationRef):
    id:str=Field(pattern=r"^c_[a-z][a-z0-9_]{0,23}$")
    component_id:str=Field(pattern=r"^c_[a-z][a-z0-9_]{0,23}$")

class DeskLayout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    panels: list[DeskPanel] = Field(min_length=2, max_length=10)
    columns: list[list[str]] | None = Field(default=None,min_length=1,max_length=10)
    tree: dict | None = None
    application: DeskApplicationRef | None = None
    bindings:list[DeskComponentBinding]|None=Field(default=None,min_length=1,max_length=8)

    @model_validator(mode="after")
    def unique_panels(self):
        ids = {p.id for p in self.panels}
        native={"chat","work","sources","files","activity","apps"}
        dynamic=ids-native
        bound=self.application is not None or self.bindings is not None
        if self.application is not None and self.bindings is not None:
            raise ValueError("Choose one application binding format")
        if dynamic and (not bound or len(dynamic)>8 or any(not re.fullmatch(r"c_[a-z][a-z0-9_]{0,23}",p) for p in dynamic)) or bound and not dynamic or not bound and len(ids)>6:
            raise ValueError("Invalid application component binding")
        if self.bindings is not None:
            if {b.id for b in self.bindings}!=dynamic or len(self.bindings)!=len(dynamic) or len({(b.request_id,b.widget_index,b.component_id) for b in self.bindings})!=len(dynamic):
                raise ValueError("Every dynamic panel must bind a distinct recorded component")
        if len(ids) != len(self.panels) or "chat" not in ids:
            raise ValueError("Include chat exactly once and do not repeat any panel")
        if self.tree is not None:
            if self.columns is not None:
                raise ValueError("Choose columns or a layout tree, not both")
            def walk(node, depth=0):
                if depth>4 or not isinstance(node,dict):
                    raise ValueError("Invalid layout tree")
                kind=node.get("type")
                if kind=="panel" and set(node)=={"type","id"} and isinstance(node.get("id"),str) and node["id"] in ids:
                    return [node["id"]]
                children=node.get("children")
                if not isinstance(children,list) or not 2<=len(children)<=10:
                    raise ValueError("Invalid layout children")
                if kind=="tabs" and set(node)=={"type","children"}:
                    return [p for c in children for p in walk(c,depth+1)]
                if kind=="split" and set(node)=={"type","axis","children"} and node.get("axis") in ("horizontal","vertical"):
                    return [p for c in children for p in walk(c,depth+1)]
                raise ValueError("Invalid layout tree")
            flat=walk(self.tree)
            if len(flat)!=len(ids) or set(flat)!=ids:
                raise ValueError("Every panel must occur exactly once")
        if self.columns is not None:
            flat=[p for column in self.columns for p in column]
            if any(not column or len(column)>10 for column in self.columns) or len(flat)!=len(ids) or set(flat)!=ids:
                raise ValueError("Every panel must occur in exactly one nonempty column")
        return self

class DeskLayoutPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=0, le=9007199254740990, strict=True)
    layout: DeskLayout | None
    conversation_id: UUID

    @model_validator(mode="after")
    def reusable_project_only(self):
        if self.layout is not None and (self.layout.application is not None or self.layout.bindings is not None):
            raise ValueError("Response-bound applications are saved to a conversation, not a project")
        return self

def _desk_snapshot(row):
    if row is None:
        return {"revision": 0, "layout": None, "previous_layout": None}
    def decode(value):
        if value is None:
            return None
        return DeskLayout.model_validate(json.loads(value) if isinstance(value, str) else value).model_dump(mode="json",exclude_none=True)
    return {"revision": int(row["revision"]), "layout": decode(row["layout"]),
            "previous_layout": decode(row["previous_layout"])}

async def _read_desk(db, owner, project_id):
    await _require_project(db, owner, project_id)
    return _desk_snapshot(await db.fetchrow(
        "SELECT revision,layout,previous_layout FROM dz_personal_project_layouts WHERE owner_id=$1 AND project_id=$2",
        owner, project_id))

async def _write_desk(db, owner, project_id, payload):
    async with db.transaction():
        await _project_lock(db, owner)
        prior = await _read_desk(db, owner, project_id)
        if not await db.fetchval("SELECT 1 FROM dz_personal_project_chats WHERE owner_id=$1 AND project_id=$2 AND conversation_id=$3", owner, project_id, payload.conversation_id):
            raise HTTPException(409, "Conversation is no longer in this project")
        if prior["revision"] != payload.expected_revision:
            raise HTTPException(409, "Project layout changed; refresh before saving")
        layout = payload.layout.model_dump(mode="json",exclude_none=True) if payload.layout is not None else None
        if layout == prior["layout"]:
            return prior
        revision = prior["revision"] + 1
        await db.execute("""INSERT INTO dz_personal_project_layouts(owner_id,project_id,revision,layout,previous_layout)
            VALUES($1,$2,$3,$4::jsonb,$5::jsonb) ON CONFLICT(owner_id,project_id) DO UPDATE
            SET revision=excluded.revision,layout=excluded.layout,previous_layout=excluded.previous_layout""",
            owner, project_id, revision, json.dumps(layout) if layout is not None else None,
            json.dumps(prior["layout"]) if prior["layout"] is not None else None)
        return {"revision": revision, "layout": layout, "previous_layout": prior["layout"]}

class ConversationLayoutPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=0, le=9007199254740990, strict=True)
    layout: DeskLayout | None


async def _read_conversation_desk(db, owner, cid):
    await _require_conversation(db,user=owner,conversation_id=cid)
    return _desk_snapshot(await db.fetchrow(
        "SELECT revision,layout,previous_layout FROM dz_personal_conversation_layouts WHERE owner_id=$1 AND conversation_id=$2",
        owner,cid))


def _locked_layout_signature(layout,panel_id):
    if layout is None:
        return None
    panels=layout["panels"]
    index=next((i for i,p in enumerate(panels) if p["id"]==panel_id),None)
    if index is None:
        return None
    panel=panels[index]
    def path(node,route=()):
        if node["type"]=="panel":
            return route if node["id"]==panel_id else None
        for i,child in enumerate(node["children"]):
            found=path(child,route+((node["type"],node.get("axis"),i),))
            if found is not None:
                return found
        return None
    placement=path(layout["tree"]) if "tree" in layout else (
        next(((i,col.index(panel_id)) for i,col in enumerate(layout["columns"]) if panel_id in col),None)
        if "columns" in layout else (index,))
    binding=next((b for b in layout.get("bindings",[]) if b["id"]==panel_id),None)
    if binding is None and panel_id.startswith("c_") and layout.get("application"):
        binding={"id":panel_id,**layout["application"],"component_id":panel_id}
    return (index,panel["size"],panel.get("locked") is True,placement,binding)

def _layout_respects_locks(prior,next_layout):
    return prior is None or all(
        not panel.get("locked") or _locked_layout_signature(prior,panel["id"])==_locked_layout_signature(next_layout,panel["id"])
        for panel in prior["panels"])

async def _write_conversation_desk(db, owner, cid, payload, *,respect_locks=False):
    async with db.transaction():
        await _project_lock(db,owner)
        prior=await _read_conversation_desk(db,owner,cid)
        if payload.layout is not None:
            refs=({payload.layout.application.request_id} if payload.layout.application is not None else
                  {b.request_id for b in payload.layout.bindings or []})
            for rid in refs:
                if not await db.fetchval("SELECT 1 FROM dz_first_party_chat_requests WHERE owner_id=$1 AND conversation_id=$2 AND request_id=$3 AND status='completed'",owner,cid,rid):
                    raise HTTPException(404,"Application response not found in this conversation")
        if prior["revision"]!=payload.expected_revision:
            raise HTTPException(409,"Conversation layout changed; refresh before saving")
        layout=payload.layout.model_dump(mode="json",exclude_none=True) if payload.layout is not None else None
        if respect_locks and not _layout_respects_locks(prior["layout"],layout):
            raise HTTPException(409,"A locked workspace panel would change; unlock it explicitly before scheduling this change")
        if layout==prior["layout"]:
            return prior
        revision=prior["revision"]+1
        await db.execute("""INSERT INTO dz_personal_conversation_layouts(owner_id,conversation_id,revision,layout,previous_layout)
            VALUES($1,$2,$3,$4::jsonb,$5::jsonb) ON CONFLICT(owner_id,conversation_id) DO UPDATE
            SET revision=excluded.revision,layout=excluded.layout,previous_layout=excluded.previous_layout""",
            owner,cid,revision,json.dumps(layout) if layout is not None else None,
            json.dumps(prior["layout"]) if prior["layout"] is not None else None)
        return {"revision":revision,"layout":layout,"previous_layout":prior["layout"]}


def _conversation_layouts_ready(request):
    if not getattr(request.app.state,"personal_conversation_layouts_ready",False):
        raise HTTPException(503,"Conversation layout storage unavailable")


class SharedColumn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    label:str=Field(min_length=1,max_length=80)
    kind:Literal["text","number"]

class SharedTable(BaseModel):
    model_config=ConfigDict(extra="forbid")
    columns:list[SharedColumn]=Field(min_length=1,max_length=12)
    rows:list[list[str]]=Field(max_length=200)

    @model_validator(mode="after")
    def typed_cells(self):
        for row in self.rows:
            if len(row)!=len(self.columns):
                raise ValueError("Row width differs from the column schema")
            for value,column in zip(row,self.columns):
                if len(value)>500 or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]",value):
                    raise ValueError("Invalid cell text")
                if column.kind=="number" and value!="":
                    if len(value)>32 or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?",value) or not math.isfinite(float(value)) or abs(float(value))>1e12:
                        raise ValueError("Invalid numeric cell")
        if len(self.model_dump_json().encode("utf-8"))>131072:
            raise ValueError("Application data exceeds size limit")
        return self

class SharedApplicationCreate(BaseModel):
    model_config=ConfigDict(extra="forbid")
    id:UUID
    title:str=Field(min_length=1,max_length=80)
    data:SharedTable

class SharedApplicationPatch(BaseModel):
    model_config=ConfigDict(extra="forbid")
    expected_revision:int=Field(ge=1,le=9007199254740990,strict=True)
    data:SharedTable

class SharedInvite(BaseModel):
    model_config=ConfigDict(extra="forbid")
    role:Literal["viewer","editor"]

class SharedJoin(BaseModel):
    model_config=ConfigDict(extra="forbid")
    token:str=Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    label:str=Field(min_length=1,max_length=80)

def _shared_ready(request):
    if not getattr(request.app.state,"personal_shared_applications_ready",False):
        raise HTTPException(503,"Shared application storage unavailable")

async def _shared_app_lock(db,app_id):
    await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-shared-app:"+str(app_id))

async def _shared_app_read(db,principal,app_id):
    row=await db.fetchrow("""SELECT a.id,a.owner_id,a.title,a.revision,a.data,
        CASE WHEN a.owner_id=$1 THEN 'owner' ELSE m.role END AS role
        FROM dz_shared_applications a LEFT JOIN dz_shared_application_members m
        ON m.app_id=a.id AND m.principal_id=$1
        WHERE a.id=$2 AND (a.owner_id=$1 OR m.principal_id IS NOT NULL)""",principal,app_id)
    if row is None:
        raise HTTPException(404,"Application not found")
    raw=row["data"]
    data=SharedTable.model_validate(json.loads(raw) if isinstance(raw,str) else raw)
    return {"id":str(row["id"]),"title":row["title"],"revision":int(row["revision"]),
            "role":row["role"],"data":data.model_dump(mode="json")}

async def _shared_app_list(db,principal):
    rows=await db.fetch("""SELECT a.id,a.title,a.revision,
        CASE WHEN a.owner_id=$1 THEN 'owner' ELSE m.role END AS role
        FROM dz_shared_applications a LEFT JOIN dz_shared_application_members m
        ON m.app_id=a.id AND m.principal_id=$1
        WHERE a.owner_id=$1 OR m.principal_id IS NOT NULL
        ORDER BY a.updated_at DESC,a.id LIMIT 100""",principal)
    return {"applications":[{"id":str(r["id"]),"title":r["title"],"revision":int(r["revision"]),"role":r["role"]} for r in rows]}

async def _shared_app_create(db,principal,payload):
    title=_project_name(payload.title)
    data=payload.data.model_dump(mode="json")
    async with db.transaction():
        await _project_lock(db,principal)
        await _shared_app_lock(db,payload.id)
        if await db.fetchval("SELECT 1 FROM dz_shared_applications WHERE id=$1",payload.id):
            old=await _shared_app_read(db,principal,payload.id)
            if old["role"]!="owner" or old["title"]!=title or old["data"]!=data:
                raise HTTPException(409,"Application identifier already used")
            return old
        if await db.fetchval("SELECT count(*) FROM dz_shared_applications WHERE owner_id=$1",principal)>=100:
            raise HTTPException(409,"Application limit reached")
        await db.execute("INSERT INTO dz_shared_applications(id,owner_id,title,revision,data) VALUES($1,$2,$3,1,$4::jsonb)",payload.id,principal,title,json.dumps(data))
        return await _shared_app_read(db,principal,payload.id)

async def _shared_app_update(db,principal,app_id,payload):
    async with db.transaction():
        await _shared_app_lock(db,app_id)
        old=await _shared_app_read(db,principal,app_id)
        if old["role"] not in ("owner","editor"):
            raise HTTPException(403,"Application is read-only")
        if old["revision"]!=payload.expected_revision:
            raise HTTPException(409,"Application changed; review latest values")
        data=payload.data.model_dump(mode="json")
        if data!=old["data"]:
            await db.execute("UPDATE dz_shared_applications SET data=$2::jsonb,revision=revision+1,updated_at=now() WHERE id=$1",app_id,json.dumps(data))
        return await _shared_app_read(db,principal,app_id)

async def _shared_app_invite(db,principal,app_id,role):
    async with db.transaction():
        await _shared_app_lock(db,app_id)
        if (await _shared_app_read(db,principal,app_id))["role"]!="owner":
            raise HTTPException(403,"Only the application owner can invite")
        await db.execute("DELETE FROM dz_shared_application_invites WHERE app_id=$1 AND expires_at<=now()",app_id)
        if await db.fetchval("SELECT count(*) FROM dz_shared_application_invites WHERE app_id=$1",app_id)>=20:
            raise HTTPException(409,"Pending invitation limit reached")
        token=secrets.token_urlsafe(32)
        digest=hashlib.sha256(token.encode()).hexdigest()
        await db.execute("INSERT INTO dz_shared_application_invites(token_hash,app_id,role,expires_at) VALUES($1,$2,$3,now()+interval '1 day')",digest,app_id,role)
        return {"token":token,"role":role,"expires_in_seconds":86400}

async def _shared_app_join(db,principal,payload):
    digest=hashlib.sha256(payload.token.encode()).hexdigest()
    label=_project_name(payload.label)
    async with db.transaction():
        app_id=await db.fetchval("SELECT app_id FROM dz_shared_application_invites WHERE token_hash=$1 AND expires_at>now()",digest)
        if app_id is None:
            raise HTTPException(404,"Invitation unavailable or expired")
        await _shared_app_lock(db,app_id)
        invite=await db.fetchrow("SELECT role FROM dz_shared_application_invites WHERE token_hash=$1 AND app_id=$2 AND expires_at>now() FOR UPDATE",digest,app_id)
        if invite is None:
            raise HTTPException(404,"Invitation unavailable or expired")
        if await db.fetchval("SELECT 1 FROM dz_shared_applications WHERE id=$1 AND owner_id=$2",app_id,principal):
            raise HTTPException(409,"Already the application owner")
        if await db.fetchval("SELECT count(*) FROM dz_shared_application_members WHERE app_id=$1",app_id)>=50:
            raise HTTPException(409,"Application member limit reached")
        # Joining never silently upgrades an existing role; the owner must revoke
        # and issue a new invitation if the participant's authority should change.
        await db.execute("""INSERT INTO dz_shared_application_members(app_id,principal_id,role,label)
            VALUES($1,$2,$3,$4) ON CONFLICT(app_id,principal_id) DO NOTHING""",app_id,principal,invite["role"],label)
        await db.execute("DELETE FROM dz_shared_application_invites WHERE token_hash=$1",digest)
        return await _shared_app_read(db,principal,app_id)


def shared_application_tools(*,owner,db_factory,authorize,durable=False,read_only=False):
    """Bind selected shared-table schemas without constructing a discarded write."""
    from langchain_core.tools import tool, ToolException
    async def shared_applications_list()->dict:
        """List independent shared data applications that the current principal may access."""
        await authorize()
        async with db_factory() as db:
            return await _shared_app_list(db,owner)
    async def shared_application_get(app_id:UUID)->dict:
        """Read a shared application and its current revision. Discover ids through the list tool."""
        await authorize()
        async with db_factory() as db:
            return await _shared_app_read(db,owner,app_id)
    async def shared_application_update(app_id:UUID,expected_revision:int,data:SharedTable)->dict:
        """Update the independent shared table only when requested by the user and their role permits editing. Use the exact current revision; never retry a conflict without review."""
        await authorize()
        async with db_factory() as db:
            receipt=await _shared_app_update(db,owner,app_id,SharedApplicationPatch(expected_revision=expected_revision,data=data))
            checked=await _shared_app_read(db,owner,app_id)
            if checked!=receipt or checked['data']!=data.model_dump(mode='json'):
                raise ToolException('Application write outcome unconfirmed; do not replay')
        from .effect_reconciliation import record_observation
        return await record_observation(checked,source='shared_application_readback',verified=True)
    functions=[shared_application_get] if read_only else [shared_application_get,shared_application_update]
    bound=[with_workflow_contract(tool(fn),SHARED_APPLICATION_CONTRACTS[fn.__name__]) for fn in functions]
    return bound if durable else [tool(shared_applications_list),*bound]


class ExtensionManifest(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    sdk_version:Literal[1]
    identifier:str=Field(pattern=r"^[a-z][a-z0-9_-]{0,39}\.[a-z][a-z0-9_-]{0,39}$")
    version:str=Field(pattern=r"^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$")
    title:str=Field(min_length=1,max_length=80)
    description:str=Field(max_length=500)
    capabilities:list[Literal["shared_table_read","shared_table_stage"]]=Field(max_length=2)
    html:str=Field(min_length=1,max_length=262144)

    @model_validator(mode="after")
    def bounded(self):
        if len(self.html.encode("utf-8"))>262144 or not self.html.strip() or len(set(self.capabilities))!=len(self.capabilities):
            raise ValueError("Invalid extension resource or capability list")
        return self

class ExtensionInstall(BaseModel):
    model_config=ConfigDict(extra="forbid")
    manifest:ExtensionManifest
    expected_revision:int=Field(ge=0,le=9007199254740990,strict=True)
    expected_sha256:str=Field(pattern=r"^[a-f0-9]{64}$")

class ExtensionToggle(BaseModel):
    model_config=ConfigDict(extra="forbid")
    expected_revision:int=Field(ge=1,le=9007199254740990,strict=True)
    enabled:bool=Field(strict=True)

class ExtensionRead(BaseModel):
    model_config=ConfigDict(extra="forbid")
    extension_revision:int=Field(ge=1,le=9007199254740990,strict=True)
    app_id:UUID

class ExtensionApply(ExtensionRead):
    expected_revision:int=Field(ge=1,le=9007199254740990,strict=True)
    data:SharedTable

def _extensions_ready(request):
    if not getattr(request.app.state,"personal_extensions_ready",False):
        raise HTTPException(503,"Extension storage unavailable")

async def _extension_lock(db,owner,identifier):
    await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-extension:"+owner+":"+identifier)

def _extension_receipt(row,*,include_html=False):
    raw=row["manifest"]
    manifest=ExtensionManifest.model_validate(json.loads(raw) if isinstance(raw,str) else raw)
    digest=hashlib.sha256(manifest.html.encode()).hexdigest()
    if not secrets.compare_digest(digest,str(row["sha256"])):
        raise HTTPException(503,"Extension resource integrity mismatch")
    return {"manifest":manifest.model_dump(mode="json",exclude=set() if include_html else {"html"}),
            "sha256":digest,"revision":int(row["revision"]),"enabled":bool(row["enabled"])}

async def _extension_get(db,owner,identifier,*,include_html=False):
    row=await db.fetchrow("SELECT manifest,sha256,revision,enabled FROM dz_personal_extensions WHERE owner_id=$1 AND identifier=$2",owner,identifier)
    if row is None:
        raise HTTPException(404,"Extension not found")
    return _extension_receipt(row,include_html=include_html)

async def _extension_install(db,owner,payload):
    manifest=payload.manifest
    digest=hashlib.sha256(manifest.html.encode()).hexdigest()
    if not secrets.compare_digest(digest,payload.expected_sha256):
        raise HTTPException(422,"Reviewed extension digest differs")
    async with db.transaction():
        await _project_lock(db,owner)
        await _extension_lock(db,owner,manifest.identifier)
        row=await db.fetchrow("SELECT manifest,sha256,revision,enabled FROM dz_personal_extensions WHERE owner_id=$1 AND identifier=$2",owner,manifest.identifier)
        if row is None:
            if payload.expected_revision!=0:
                raise HTTPException(409,"Extension changed or removed")
            if await db.fetchval("SELECT count(*) FROM dz_personal_extensions WHERE owner_id=$1",owner)>=30:
                raise HTTPException(409,"Installed extension limit reached")
            await db.execute("""INSERT INTO dz_personal_extensions(owner_id,identifier,revision,manifest,sha256,enabled)
                VALUES($1,$2,1,$3::jsonb,$4,false)""",owner,manifest.identifier,manifest.model_dump_json(),digest)
        else:
            old=_extension_receipt(row,include_html=True)
            if old["revision"]!=payload.expected_revision:
                raise HTTPException(409,"Extension changed; review latest version")
            if old["manifest"]==manifest.model_dump(mode="json"):
                return _extension_receipt(row)
            if tuple(map(int,manifest.version.split(".")))<=tuple(map(int,old["manifest"]["version"].split("."))):
                raise HTTPException(409,"Changed extension requires a newer version")
            # A code or permission update always disables execution until the
            # user explicitly enables that exact reviewed version again.
            await db.execute("""UPDATE dz_personal_extensions SET revision=revision+1,manifest=$3::jsonb,
                sha256=$4,enabled=false,updated_at=now() WHERE owner_id=$1 AND identifier=$2""",
                owner,manifest.identifier,manifest.model_dump_json(),digest)
        return await _extension_get(db,owner,manifest.identifier)

async def _require_extension_capability(db,owner,identifier,revision,capability):
    extension=await _extension_get(db,owner,identifier)
    if not extension["enabled"] or extension["revision"]!=revision:
        raise HTTPException(409,"Extension disabled or changed; reopen the reviewed version")
    if capability not in extension["manifest"]["capabilities"]:
        raise HTTPException(403,"Extension capability not declared")
    return extension


class NamedWorkspaceCreate(BaseModel):
    model_config=ConfigDict(extra="forbid")
    id:UUID
    conversation_id:UUID
    name:str=Field(min_length=1,max_length=80)
    layout:DeskLayout

class NamedWorkspacePatch(BaseModel):
    model_config=ConfigDict(extra="forbid")
    expected_revision:int=Field(ge=1,le=9007199254740990,strict=True)
    name:str=Field(min_length=1,max_length=80)
    layout:DeskLayout|None=None

def _named_workspace_ready(request):
    if not getattr(request.app.state,"personal_named_workspaces_ready",False):
        raise HTTPException(503,"Named workspace storage unavailable")

def _named_workspace_receipt(row):
    layout=row["layout"]
    return {"id":str(row["id"]),"conversation_id":str(row["conversation_id"]),
            "name":row["name"],"revision":int(row["revision"]),
            "layout":DeskLayout.model_validate(json.loads(layout) if isinstance(layout,str) else layout).model_dump(mode="json",exclude_none=True)}

async def _named_workspace_source(db,owner,cid,layout):
    await _require_conversation(db,user=owner,conversation_id=cid)
    refs={layout.application.request_id} if layout.application else {b.request_id for b in layout.bindings or []}
    for rid in refs:
        if not await db.fetchval("SELECT 1 FROM dz_first_party_chat_requests WHERE owner_id=$1 AND conversation_id=$2 AND request_id=$3 AND status='completed'",owner,cid,rid):
            raise HTTPException(404,"Application response not found in this conversation")

async def _named_workspace_get(db,owner,workspace_id):
    row=await db.fetchrow("""SELECT w.id,w.conversation_id,w.name,w.revision,w.layout
        FROM dz_personal_named_workspaces w JOIN dz_first_party_conversations c
        ON c.id=w.conversation_id AND c.owner_id=w.owner_id
        WHERE w.owner_id=$1 AND w.id=$2""",owner,workspace_id)
    if row is None:
        raise HTTPException(404,"Named workspace not found")
    return _named_workspace_receipt(row)

async def _named_workspace_create(db,owner,payload):
    name=_project_name(payload.name)
    layout=payload.layout.model_dump(mode="json",exclude_none=True)
    async with db.transaction():
        await _project_lock(db,owner)
        await _named_workspace_source(db,owner,payload.conversation_id,payload.layout)
        existing=await db.fetchval("SELECT 1 FROM dz_personal_named_workspaces WHERE owner_id=$1 AND id=$2",owner,payload.id)
        if existing:
            prior=await _named_workspace_get(db,owner,payload.id)
            if prior["conversation_id"]!=str(payload.conversation_id) or prior["name"]!=name or prior["layout"]!=layout:
                raise HTTPException(409,"Named workspace identifier already used")
            return prior
        if await db.fetchval("SELECT count(*) FROM dz_personal_named_workspaces WHERE owner_id=$1",owner)>=100:
            raise HTTPException(409,"Named workspace limit reached")
        await db.execute("""INSERT INTO dz_personal_named_workspaces(owner_id,id,conversation_id,name,revision,layout)
            VALUES($1,$2,$3,$4,1,$5::jsonb)""",owner,payload.id,payload.conversation_id,name,json.dumps(layout))
        return await _named_workspace_get(db,owner,payload.id)

async def _named_workspace_patch(db,owner,workspace_id,payload):
    name=_project_name(payload.name)
    async with db.transaction():
        await _project_lock(db,owner)
        prior=await _named_workspace_get(db,owner,workspace_id)
        if prior["revision"]!=payload.expected_revision:
            raise HTTPException(409,"Named workspace changed; refresh before saving")
        layout=payload.layout.model_dump(mode="json",exclude_none=True) if payload.layout else prior["layout"]
        await _named_workspace_source(db,owner,UUID(prior["conversation_id"]),DeskLayout.model_validate(layout))
        if prior["name"]==name and prior["layout"]==layout:
            return prior
        await db.execute("""UPDATE dz_personal_named_workspaces SET name=$3,layout=$4::jsonb,
            revision=revision+1,updated_at=now() WHERE owner_id=$1 AND id=$2""",owner,workspace_id,name,json.dumps(layout))
        return await _named_workspace_get(db,owner,workspace_id)


class WorkspaceValuesPatch(BaseModel):
    model_config=ConfigDict(extra="forbid")
    expected_revision:int=Field(ge=0,le=9007199254740990,strict=True)
    values:list[str]=Field(min_length=1,max_length=24)
    value_kind:Literal["numeric","text","toggle","tasks"]="numeric"
    schema_json:str|None=Field(default=None,max_length=8192)

    @model_validator(mode="after")
    def numeric_values(self):
        for v in self.values:
            if self.value_kind=="text":
                if len(v)>500 or any(ord(c)<32 and c not in "\t\n\r" for c in v):
                    raise ValueError("Invalid text value")
                continue
            if self.value_kind in ("toggle","tasks"):
                if v not in (("0","1") if self.value_kind=="toggle" else ("0","1","2")):
                    raise ValueError("Invalid state value")
                continue
            if len(v)>32 or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?",v):
                raise ValueError("Invalid numeric worksheet value")
            if not math.isfinite(float(v)) or abs(float(v))>1e12:
                raise ValueError("Worksheet value outside bounds")
        return self


async def _workspace_value_key(db,owner,cid,rid,path,digest):
    if not re.fullmatch(r"(?:[0-9]|[1-5][0-9]|6[0-3])(?:\.[0-7]){0,3}",path) or not re.fullmatch(r"[a-f0-9]{64}",digest):
        raise HTTPException(422,"Invalid widget identity")
    await _require_conversation(db,user=owner,conversation_id=cid)
    if not await db.fetchval("""SELECT 1 FROM dz_first_party_chat_requests
            WHERE owner_id=$1 AND conversation_id=$2 AND request_id=$3 AND status='completed'""",owner,cid,rid):
        raise HTTPException(404,"Completed response not found")
    return owner,cid,rid,path,digest


async def _read_workspace_values(db,key):
    row=await db.fetchrow("""SELECT revision,values_json FROM dz_personal_workspace_values
        WHERE owner_id=$1 AND conversation_id=$2 AND request_id=$3 AND widget_path=$4 AND schema_hash=$5""",*key)
    if row is None:
        return {"revision":0,"values":None}
    values=row["values_json"]
    values=json.loads(values) if isinstance(values,str) else values
    return {"revision":int(row["revision"]),"values":values}


def _workspace_object_id(key):
    # An alias for the existing owner/conversation/response-backed record,
    # never a bearer grant or a separate state store.
    return uuid5(NAMESPACE_URL,"dragonzpyder:workspace-object:"+json.dumps([str(x) for x in key],separators=(",",":")))


def _workspace_object_schema(raw,digest,kind,length):
    try:
        if not isinstance(raw,str) or len(raw)>8192 or hashlib.sha256(raw.encode("utf-8")).hexdigest()!=digest:
            raise ValueError("Schema digest mismatch")
        def unique(pairs):
            out={}
            for k,v in pairs:
                if k in out:
                    raise ValueError("Duplicate schema key")
                out[k]=v
            return out
        data=json.loads(raw,object_pairs_hook=unique)
        if (not isinstance(data,dict) or set(data)!=({"version","type","title","items"} | ({"value_kind"} if kind!="numeric" else set()))
                or type(data["version"]) is not int or data["version"]!=7 or data["type"]!="workspace_sheet"
                or data.get("value_kind","numeric")!=kind or not isinstance(data["title"],str)
                or not data["title"].strip() or len(data["title"])>120
                or not isinstance(data["items"],list) or len(data["items"])!=length):
            raise ValueError("Invalid dataset schema")
        labels=set()
        values=[]
        for item in data["items"]:
            if (not isinstance(item,dict) or set(item)!={"label","value"} or not isinstance(item["label"],str)
                    or not item["label"].strip() or len(item["label"])>120 or item["label"] in labels):
                raise ValueError("Invalid dataset item")
            labels.add(item["label"])
            value=item["value"]
            if kind=="text":
                if not isinstance(value,str):
                    raise ValueError("Invalid text item")
                values.append(value)
            elif type(value) not in (int,float) or abs(value)>1e12 or not math.isfinite(value):
                raise ValueError("Invalid numeric item")
            elif kind in ("tasks","toggle"):
                if value not in ((0,1,2) if kind=="tasks" else (0,1)):
                    raise ValueError("Invalid state item")
                values.append(str(int(value)))
            else:
                values.append(str(value))
        WorkspaceValuesPatch(expected_revision=0,values=values,value_kind=kind)
        return data
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        raise HTTPException(422,"Invalid workspace object schema") from None


async def _read_workspace_object(db,owner,cid,object_id):
    await _require_conversation(db,user=owner,conversation_id=cid)
    # Existing per-conversation quota bounds this scan; no global ID lookup.
    rows=await db.fetch("""SELECT request_id,widget_path,schema_hash,revision,values_json,value_kind,schema_json
        FROM dz_personal_workspace_values WHERE owner_id=$1 AND conversation_id=$2 AND schema_json IS NOT NULL LIMIT 129""",owner,cid)
    if len(rows)>128:
        raise HTTPException(409,"Workspace object inventory exceeds limit")
    for row in rows:
        key=(owner,cid,row["request_id"],row["widget_path"],str(row["schema_hash"]))
        if _workspace_object_id(key)!=object_id:
            continue
        await _workspace_value_key(db,*key)
        values=row["values_json"]
        values=json.loads(values) if isinstance(values,str) else values
        _workspace_object_schema(row["schema_json"],key[-1],row["value_kind"],len(values))
        return {"object_id":str(object_id),"request_id":str(key[2]),"path":key[3],"digest":key[4],
                "schema_json":row["schema_json"],"revision":int(row["revision"]),"values":values}
    raise HTTPException(404,"Saved workspace object not found")


async def _write_workspace_values(db,owner,cid,rid,path,digest,payload,*,require_existing_kind=False,expected_labels=None):
    async with db.transaction():
        await _project_lock(db,owner)
        key=await _workspace_value_key(db,owner,cid,rid,path,digest)
        prior=await _read_workspace_values(db,key)
        if prior["revision"]!=payload.expected_revision:
            raise HTTPException(409,"Workspace values changed; review latest before saving")
        kind=await db.fetchval("""SELECT value_kind FROM dz_personal_workspace_values
            WHERE owner_id=$1 AND conversation_id=$2 AND request_id=$3 AND widget_path=$4 AND schema_hash=$5""",*key)
        if (kind is not None and kind!=payload.value_kind) or (require_existing_kind and kind!=payload.value_kind):
            raise HTTPException(409,"Dataset type does not match; review and save from the original editor")
        if prior["revision"] and len(prior["values"])!=len(payload.values):
            raise HTTPException(409,"Saved dataset length does not match")
        if expected_labels is not None:
            schema=await db.fetchval("""SELECT schema_json FROM dz_personal_workspace_values
                WHERE owner_id=$1 AND conversation_id=$2 AND request_id=$3 AND widget_path=$4 AND schema_hash=$5""",*key)
            if not schema:
                raise HTTPException(409,"A verified saved worksheet schema is required for labelled projection")
            verified=_workspace_object_schema(schema,digest,payload.value_kind,len(payload.values))
            if [item["label"] for item in verified["items"]]!=expected_labels:
                raise HTTPException(409,"Projected labels do not match the saved worksheet")
        if payload.schema_json is not None:
            _workspace_object_schema(payload.schema_json,digest,payload.value_kind,len(payload.values))
        if prior["values"]==payload.values and kind is not None:
            if payload.schema_json is not None:
                await db.execute("""UPDATE dz_personal_workspace_values SET schema_json=$6
                    WHERE owner_id=$1 AND conversation_id=$2 AND request_id=$3 AND widget_path=$4 AND schema_hash=$5""",*key,payload.schema_json)
            return prior
        if prior["revision"]==0:
            count=await db.fetchval("SELECT count(*) FROM dz_personal_workspace_values WHERE owner_id=$1 AND conversation_id=$2",owner,cid)
            total=await db.fetchval("SELECT count(*) FROM dz_personal_workspace_values WHERE owner_id=$1",owner)
            if count>=128 or total>=4096:
                raise HTTPException(429,"Saved workspace value quota reached")
        revision=prior["revision"]+1
        await db.execute("""INSERT INTO dz_personal_workspace_values
            (owner_id,conversation_id,request_id,widget_path,schema_hash,revision,values_json,value_kind,schema_json)
            VALUES($1,$2,$3,$4,$5,$6,$7::jsonb,$8,$9) ON CONFLICT(owner_id,conversation_id,request_id,widget_path,schema_hash)
            DO UPDATE SET revision=excluded.revision,values_json=excluded.values_json,value_kind=excluded.value_kind,
                schema_json=COALESCE(excluded.schema_json,dz_personal_workspace_values.schema_json)""",*key,revision,json.dumps(payload.values),payload.value_kind,payload.schema_json)
        return {"revision":revision,"values":payload.values}


# Durable workspace operations target existing saved datasets in one bound
# conversation. Neither the model nor an external provider selects the owner.
from .capability_hub import WorkflowContract, with_workflow_contract

SHARED_APPLICATION_CONTRACTS={
    'shared_application_get':WorkflowContract('Authorized shared application identity, table and revision','read'),
    'shared_application_update':WorkflowContract('Committed shared table and revision','write',('expected_revision','data')),
}

WORKSPACE_VALUE_CONTRACTS={
    "workspace_values_get":WorkflowContract("Saved dataset identity, revision and scalar values","read"),
    "workspace_values_update":WorkflowContract("Committed saved dataset revision and exact scalar values","write",("expected_revision","values")),
}


WORKSPACE_LAYOUT_CONTRACTS={
    "workspace_layout_get":WorkflowContract("Saved conversation layout and revision","read"),
    "workspace_layout_update":WorkflowContract("Committed saved conversation layout and revision","write",("expected_revision",)),
}


def workspace_layout_tools(*,owner,conversation_id,db_factory,authorize,durable=False):
    from langchain_core.tools import tool,ToolException

    @tool
    async def workspace_layout_get()->dict:
        """Read the saved layout and revision of this conversation. Not the current unsaved client preview."""
        await authorize()
        async with db_factory() as db:
            return await _read_conversation_desk(db,owner,conversation_id)

    @tool
    async def workspace_layout_update(expected_revision:int,layout:dict|None)->dict:
        """Confirmed durable plan only: save the literal layout for this conversation, or null to reset. No account, project, permission or provider mutation."""
        if not durable:
            raise ToolException("Use the native layout preview for immediate edits, or confirm a durable plan for scheduled changes")
        await authorize()
        payload=ConversationLayoutPatch(expected_revision=expected_revision,layout=layout)
        async with db_factory() as db:
            receipt=await _write_conversation_desk(db,owner,conversation_id,payload,respect_locks=True)
            checked=await _read_conversation_desk(db,owner,conversation_id)
            if checked!=receipt:
                raise ToolException("Layout write outcome unconfirmed; do not replay")
        from .effect_reconciliation import record_observation
        return await record_observation(checked,source="workspace_layout_readback",verified=True)

    return [with_workflow_contract(t,WORKSPACE_LAYOUT_CONTRACTS[t.name]) for t in (workspace_layout_get,workspace_layout_update)]


def _workspace_scalar_values(values,kind):
    """Convert JSON scalars only, preserving the declared dataset type."""
    if not isinstance(values,list) or not 1<=len(values)<=24:
        raise ValueError("Invalid dataset values")
    result=[]
    for value in values:
        if isinstance(value,str):
            result.append(value)
        elif kind=="numeric" and type(value) in (int,float) and abs(value)<=1e12 and math.isfinite(value):
            result.append(str(value))
        elif kind=="toggle" and type(value) is bool:
            result.append("1" if value else "0")
        elif kind=="toggle" and type(value) is int and value in (0,1):
            result.append(str(value))
        elif kind=="tasks" and type(value) is int and value in (0,1,2):
            result.append(str(value))
        else:
            raise ValueError("Invalid typed dataset value")
    return result


def workspace_value_tools(*,owner,conversation_id,db_factory,authorize,durable=False):
    from langchain_core.tools import tool, ToolException

    @tool
    async def workspace_values_list()->dict:
        """List saved dataset identities and current revisions for this conversation only."""
        await authorize()
        async with db_factory() as db:
            await _require_conversation(db,user=owner,conversation_id=conversation_id)
            rows=await db.fetch("""SELECT request_id,widget_path,schema_hash,revision,value_kind,schema_json
                FROM dz_personal_workspace_values WHERE owner_id=$1 AND conversation_id=$2
                ORDER BY request_id,widget_path,schema_hash LIMIT 128""",owner,conversation_id)
        return {"datasets":[{"request_id":str(row["request_id"]),"path":row["widget_path"],
            "digest":str(row["schema_hash"]),"revision":int(row["revision"]),"value_kind":row["value_kind"],
            **({"object_id":str(_workspace_object_id((owner,conversation_id,row["request_id"],row["widget_path"],str(row["schema_hash"])))),"title":json.loads(row["schema_json"])["title"]} if row.get("schema_json") else {})} for row in rows]}

    @tool
    async def workspace_values_get(request_id:UUID,path:str,digest:str)->dict:
        """Read an exact existing saved dataset in the bound conversation. Use list to discover identities."""
        await authorize()
        async with db_factory() as db:
            key=await _workspace_value_key(db,owner,conversation_id,request_id,path,digest)
            receipt=await _read_workspace_values(db,key)
        if receipt["revision"]==0:
            raise ToolException("Saved dataset not found")
        return {"request_id":str(request_id),"path":path,"digest":digest,**receipt}

    @tool
    async def workspace_values_update(request_id:UUID,path:str,digest:str,expected_revision:int,values:list[str|int|float|bool],value_kind:Literal["numeric","text","toggle","tasks"]="numeric",expected_labels:list[str]|None=None)->dict:
        """For a confirmed workflow only: replace the exact saved dataset values with literal or earlier bound typed scalar values. Preserve its length and revision. For workflow_dataset results, supply identical literal expected_labels; the saved schema is rechecked under the write lock. Never create a dataset or mutate an external app."""
        if not durable:
            raise ToolException("Use an explicitly confirmed workflow for unattended dataset updates; the foreground editor is unchanged")
        await authorize()
        payload=WorkspaceValuesPatch(expected_revision=expected_revision,values=_workspace_scalar_values(values,value_kind),value_kind=value_kind)
        async with db_factory() as db:
            key=await _workspace_value_key(db,owner,conversation_id,request_id,path,digest)
            prior=await _read_workspace_values(db,key)
            if prior["revision"]==0 or prior["revision"]!=expected_revision or len(prior["values"])!=len(payload.values):
                raise ToolException("Saved dataset missing, changed or incompatible; no update")
            # Existing values must also satisfy the same bounded scalar contract.
            WorkspaceValuesPatch(expected_revision=expected_revision,values=prior["values"],value_kind=value_kind)
            receipt=await _write_workspace_values(db,owner,conversation_id,request_id,path,digest,payload,require_existing_kind=True,expected_labels=expected_labels)
            checked=await _read_workspace_values(db,key)
            if checked!=receipt or checked["values"]!=payload.values:
                raise ToolException("Dataset write outcome unconfirmed; do not replay")
        from .effect_reconciliation import record_observation
        return await record_observation({"request_id":str(request_id),"path":path,"digest":digest,**checked},
                                        source="workspace_dataset_readback",verified=True)

    bound=[with_workflow_contract(t,WORKSPACE_VALUE_CONTRACTS[t.name]) for t in (workspace_values_get,workspace_values_update)]
    return bound if durable else [workspace_values_list,*bound]


class WorkspaceBatchItem(WorkspaceValuesPatch):
    request_id:UUID
    path:str=Field(pattern=r"^(?:[0-9]|[1-5][0-9]|6[0-3])(?:\.[0-7]){0,3}$")
    digest:str=Field(pattern=r"^[a-f0-9]{64}$")


class WorkspaceBatchPatch(BaseModel):
    model_config=ConfigDict(extra="forbid")
    datasets:list[WorkspaceBatchItem]=Field(min_length=2,max_length=4)

    @model_validator(mode="after")
    def distinct_targets(self):
        if len({(x.request_id,x.path,x.digest) for x in self.datasets})!=len(self.datasets):
            raise ValueError("Duplicate workspace dataset target")
        return self


async def _write_workspace_batch(db,owner,cid,payload):
    # Reuse the existing owner transaction, revision and type checks. Nested
    # transactions are savepoints on the same connection, not separate commits.
    async with db.transaction():
        await _project_lock(db,owner)
        await _require_conversation(db,user=owner,conversation_id=cid)
        receipts=[]
        for item in payload.datasets:
            key=await _workspace_value_key(db,owner,cid,item.request_id,item.path,item.digest)
            patch=WorkspaceValuesPatch.model_validate(item.model_dump(exclude={"request_id","path","digest"}))
            receipt=await _write_workspace_values(db,owner,cid,item.request_id,item.path,item.digest,patch)
            checked=await _read_workspace_values(db,key)
            if receipt!=checked or checked["values"]!=patch.values:
                raise HTTPException(409,"Workspace batch readback not confirmed")
            receipts.append({"request_id":str(item.request_id),"path":item.path,"digest":item.digest,**checked})
        return {"datasets":receipts}
