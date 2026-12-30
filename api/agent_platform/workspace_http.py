"""Thin Personal workspace HTTP adapters.

Each endpoint authenticates the existing Personal principal, checks feature
readiness, and delegates state operations to workspace_state. Mounted under the
unchanged Personal prefix by the API's composition router.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from . import workspace_state as state
from .personal_dependencies import _owner, _conversation_db, _require_conversation
from .project_planning import ProjectPlanUpdate, read_project_plan, update_project_plan, read_project_attention

router = APIRouter(prefix="/v2/personal", tags=["first-party-personal"])


@router.get("/projects")
async def list_projects(request: Request):
    owner=await _owner(request,changing=False)
    state._projects_ready(request)
    from .personal_projects import list_owned_projects
    async with _conversation_db() as db:
        projects=await list_owned_projects(db,owner)
    return {"projects":projects, "conversation_layouts_enabled":bool(getattr(request.app.state,"personal_conversation_layouts_ready",False)), "project_plans_enabled":bool(getattr(request.app.state,"personal_project_plans_ready",False)), "project_deletion_preview_enabled":True}


@router.get("/projects/attention")
async def get_project_attention(request:Request):
    owner=await _owner(request,changing=False)
    state._project_plans_ready(request)
    async with _conversation_db() as db:
        result=await read_project_attention(db,owner=owner,today=datetime.now(timezone.utc).date(),
            workflows_ready=os.getenv("DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED")=="1")
    if await _owner(request,changing=False)!=owner:
        raise HTTPException(403,"Project authority revoked")
    return result


@router.get("/projects/{project_id}/planning")
async def get_project_planning(project_id:UUID,request:Request):
    owner=await _owner(request,changing=False)
    state._project_plans_ready(request)
    async with _conversation_db() as db:
        return await read_project_plan(db,owner=owner,project_id=project_id)


@router.put("/projects/{project_id}/planning")
async def put_project_planning(project_id:UUID,payload:ProjectPlanUpdate,request:Request):
    owner=await _owner(request,changing=True)
    state._project_plans_ready(request)
    try:
        async with _conversation_db() as db:
            return await update_project_plan(db,owner=owner,project_id=project_id,payload=payload)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None


@router.post("/projects")
async def create_project(payload:state.ProjectCreate,request:Request):
    owner=await _owner(request,changing=True)
    state._projects_ready(request)
    from .personal_projects import create_owned_project
    async with _conversation_db() as db:
        result=await create_owned_project(db,owner,payload.id,payload.name)
    return {key:result[key] for key in ("id","name")}


@router.patch("/projects/{project_id}")
async def rename_project(project_id:UUID,payload:state.ProjectRename,request:Request):
    owner=await _owner(request,changing=True)
    state._projects_ready(request)
    name=state._project_name(payload.name)
    async with _conversation_db() as db:
        async with db.transaction():
            await state._project_lock(db,owner)
            await state._require_project(db,owner,project_id)
            await db.execute("UPDATE dz_personal_projects SET name=$3 WHERE owner_id=$1 AND id=$2",owner,project_id,name)
    return {"id":str(project_id),"name":name}


@router.get("/projects/{project_id}/deletion-preview")
async def preview_project_deletion(project_id:UUID,request:Request):
    owner=await _owner(request,changing=False)
    state._projects_ready(request)
    from .personal_projects import preview_owned_project_deletion
    async with _conversation_db() as db:
        result=await preview_owned_project_deletion(db,owner,project_id)
    if await _owner(request,changing=False)!=owner:
        raise HTTPException(403,"Project authority revoked")
    return result


@router.delete("/projects/{project_id}")
async def delete_project(project_id:UUID,payload:state.ProjectDeleteConfirmation,request:Request):
    owner=await _owner(request,changing=True)
    state._projects_ready(request)
    from .personal_projects import delete_owned_project
    async def authorize():
        if await _owner(request,changing=True)!=owner:
            raise HTTPException(403,"Project authority revoked")
    async with _conversation_db() as db:
        return await delete_owned_project(db,owner,project_id,payload.expected_digest,authorize=authorize)


@router.put("/projects/{project_id}/conversations/{conversation_id}")
async def assign_project(project_id:UUID,conversation_id:UUID,request:Request):
    owner=await _owner(request,changing=True)
    state._projects_ready(request)
    async with _conversation_db() as db:
        async with db.transaction():
            await state._project_lock(db,owner)
            await state._require_project(db,owner,project_id)
            await _require_conversation(db,user=owner,conversation_id=conversation_id)
            if not await db.fetchval("SELECT 1 FROM dz_personal_project_chats WHERE owner_id=$1 AND conversation_id=$2",owner,conversation_id):
                if await db.fetchval("SELECT count(*) FROM dz_personal_project_chats WHERE owner_id=$1",owner)>=1000:
                    raise HTTPException(409,"Project conversation limit reached")
            await db.execute("""INSERT INTO dz_personal_project_chats(owner_id,conversation_id,project_id)
                VALUES($1,$2,$3) ON CONFLICT(owner_id,conversation_id) DO UPDATE SET project_id=excluded.project_id""",owner,conversation_id,project_id)
    return {"id":str(project_id),"conversation_id":str(conversation_id)}


@router.delete("/projects/{project_id}/conversations/{conversation_id}")
async def unassign_project(project_id:UUID,conversation_id:UUID,request:Request):
    owner=await _owner(request,changing=True)
    state._projects_ready(request)
    async with _conversation_db() as db:
        async with db.transaction():
            await state._project_lock(db,owner)
            await state._require_project(db,owner,project_id)
            await db.execute("DELETE FROM dz_personal_project_chats WHERE owner_id=$1 AND project_id=$2 AND conversation_id=$3",owner,project_id,conversation_id)
    return {"removed":True,"conversation_id":str(conversation_id)}


@router.get("/conversations/{conversation_id}/layout")
async def read_conversation_layout(conversation_id:UUID,request:Request):
    owner=await _owner(request,changing=False)
    state._conversation_layouts_ready(request)
    async with _conversation_db() as db:
        return await state._read_conversation_desk(db,owner,conversation_id)


@router.patch("/conversations/{conversation_id}/layout")
async def write_conversation_layout(conversation_id:UUID,payload:state.ConversationLayoutPatch,request:Request):
    owner=await _owner(request,changing=True)
    state._conversation_layouts_ready(request)
    async with _conversation_db() as db:
        return await state._write_conversation_desk(db,owner,conversation_id,payload)


@router.get("/applications")
async def list_shared_applications(request:Request):
    principal=await _owner(request,changing=False)
    state._shared_ready(request)
    async with _conversation_db() as db:
        return await state._shared_app_list(db,principal)


@router.post("/applications")
async def create_shared_application(payload:state.SharedApplicationCreate,request:Request):
    principal=await _owner(request,changing=True)
    state._shared_ready(request)
    async with _conversation_db() as db:
        return await state._shared_app_create(db,principal,payload)


@router.post("/applications/join")
async def join_shared_application(payload:state.SharedJoin,request:Request):
    principal=await _owner(request,changing=True)
    state._shared_ready(request)
    async with _conversation_db() as db:
        return await state._shared_app_join(db,principal,payload)


@router.get("/applications/{app_id}")
async def read_shared_application(app_id:UUID,request:Request):
    principal=await _owner(request,changing=False)
    state._shared_ready(request)
    async with _conversation_db() as db:
        return await state._shared_app_read(db,principal,app_id)


@router.patch("/applications/{app_id}")
async def update_shared_application(app_id:UUID,payload:state.SharedApplicationPatch,request:Request):
    principal=await _owner(request,changing=True)
    state._shared_ready(request)
    async with _conversation_db() as db:
        return await state._shared_app_update(db,principal,app_id,payload)


@router.post("/applications/{app_id}/invites")
async def invite_shared_application(app_id:UUID,payload:state.SharedInvite,request:Request):
    principal=await _owner(request,changing=True)
    state._shared_ready(request)
    async with _conversation_db() as db:
        return await state._shared_app_invite(db,principal,app_id,payload.role)


@router.get("/applications/{app_id}/members")
async def shared_application_members(app_id:UUID,request:Request):
    principal=await _owner(request,changing=False)
    state._shared_ready(request)
    async with _conversation_db() as db:
        async with db.transaction():
            await state._shared_app_lock(db,app_id)
            if (await state._shared_app_read(db,principal,app_id))["role"]!="owner":
                raise HTTPException(403,"Only the application owner can view membership")
            rows=await db.fetch("SELECT principal_id,label,role FROM dz_shared_application_members WHERE app_id=$1 ORDER BY label,principal_id LIMIT 50",app_id)
            return {"members":[dict(row) for row in rows]}


@router.delete("/applications/{app_id}/members/{member_id}")
async def revoke_shared_member(app_id:UUID,member_id:str,request:Request):
    principal=await _owner(request,changing=True)
    state._shared_ready(request)
    async with _conversation_db() as db:
        async with db.transaction():
            await state._shared_app_lock(db,app_id)
            if (await state._shared_app_read(db,principal,app_id))["role"]!="owner":
                raise HTTPException(403,"Only the application owner can revoke membership")
            await db.execute("DELETE FROM dz_shared_application_members WHERE app_id=$1 AND principal_id=$2",app_id,member_id)
    return {"removed":True}


@router.delete("/applications/{app_id}/invites")
async def revoke_shared_invites(app_id:UUID,request:Request):
    principal=await _owner(request,changing=True)
    state._shared_ready(request)
    async with _conversation_db() as db:
        async with db.transaction():
            await state._shared_app_lock(db,app_id)
            if (await state._shared_app_read(db,principal,app_id))["role"]!="owner":
                raise HTTPException(403,"Only the application owner can revoke invitations")
            await db.execute("DELETE FROM dz_shared_application_invites WHERE app_id=$1",app_id)
    return {"removed":True}


@router.delete("/applications/{app_id}")
async def delete_shared_application(app_id:UUID,expected_revision:int,request:Request):
    principal=await _owner(request,changing=True)
    state._shared_ready(request)
    async with _conversation_db() as db:
        async with db.transaction():
            await state._shared_app_lock(db,app_id)
            old=await state._shared_app_read(db,principal,app_id)
            if old["role"]!="owner":
                raise HTTPException(403,"Only the application owner can delete")
            if old["revision"]!=expected_revision:
                raise HTTPException(409,"Application changed; refresh before deleting")
            await db.execute("DELETE FROM dz_shared_applications WHERE id=$1",app_id)
    return {"removed":True,"id":str(app_id)}


@router.get("/extensions")
async def list_extensions(request:Request):
    owner=await _owner(request,changing=False)
    state._extensions_ready(request)
    async with _conversation_db() as db:
        rows=await db.fetch("SELECT manifest,sha256,revision,enabled FROM dz_personal_extensions WHERE owner_id=$1 ORDER BY identifier LIMIT 30",owner)
    return {"extensions":[state._extension_receipt(r) for r in rows]}


@router.post("/extensions")
async def install_extension(payload:state.ExtensionInstall,request:Request):
    owner=await _owner(request,changing=True)
    state._extensions_ready(request)
    async with _conversation_db() as db:
        return await state._extension_install(db,owner,payload)


@router.get("/extensions/{identifier}")
async def open_extension(identifier:str,request:Request):
    owner=await _owner(request,changing=False)
    state._extensions_ready(request)
    async with _conversation_db() as db:
        result=await state._extension_get(db,owner,identifier,include_html=True)
    if not result["enabled"]:
        raise HTTPException(409,"Extension is disabled")
    return result


@router.patch("/extensions/{identifier}")
async def toggle_extension(identifier:str,payload:state.ExtensionToggle,request:Request):
    owner=await _owner(request,changing=True)
    state._extensions_ready(request)
    async with _conversation_db() as db:
        async with db.transaction():
            await state._extension_lock(db,owner,identifier)
            old=await state._extension_get(db,owner,identifier)
            if old["revision"]!=payload.expected_revision:
                raise HTTPException(409,"Extension changed")
            if old["enabled"]!=payload.enabled:
                await db.execute("""UPDATE dz_personal_extensions SET enabled=$3,revision=revision+1,updated_at=now()
                    WHERE owner_id=$1 AND identifier=$2""",owner,identifier,payload.enabled)
            return await state._extension_get(db,owner,identifier)


@router.delete("/extensions/{identifier}")
async def delete_extension(identifier:str,expected_revision:int,request:Request):
    owner=await _owner(request,changing=True)
    state._extensions_ready(request)
    async with _conversation_db() as db:
        async with db.transaction():
            await state._extension_lock(db,owner,identifier)
            old=await state._extension_get(db,owner,identifier)
            if old["revision"]!=expected_revision:
                raise HTTPException(409,"Extension changed")
            await db.execute("DELETE FROM dz_personal_extensions WHERE owner_id=$1 AND identifier=$2",owner,identifier)
    return {"removed":True,"identifier":identifier}


@router.post("/extensions/{identifier}/read")
async def extension_read(identifier:str,payload:state.ExtensionRead,request:Request):
    owner=await _owner(request,changing=True)
    state._extensions_ready(request)
    state._shared_ready(request)
    async with _conversation_db() as db:
        async with db.transaction():
            await state._extension_lock(db,owner,identifier)
            await state._require_extension_capability(db,owner,identifier,payload.extension_revision,"shared_table_read")
            return await state._shared_app_read(db,owner,payload.app_id)


@router.post("/extensions/{identifier}/apply")
async def extension_apply(identifier:str,payload:state.ExtensionApply,request:Request):
    # Trusted host confirmation invokes this route, never the sandbox.
    owner=await _owner(request,changing=True)
    state._extensions_ready(request)
    state._shared_ready(request)
    async with _conversation_db() as db:
        async with db.transaction():
            await state._extension_lock(db,owner,identifier)
            await state._require_extension_capability(db,owner,identifier,payload.extension_revision,"shared_table_stage")
            return await state._shared_app_update(db,owner,payload.app_id,state.SharedApplicationPatch(expected_revision=payload.expected_revision,data=payload.data))


@router.get("/workspaces")
async def list_named_workspaces(request:Request):
    owner=await _owner(request,changing=False)
    state._named_workspace_ready(request)
    async with _conversation_db() as db:
        rows=await db.fetch("""SELECT w.id,w.conversation_id,w.name,w.revision,w.layout
            FROM dz_personal_named_workspaces w JOIN dz_first_party_conversations c
            ON c.id=w.conversation_id AND c.owner_id=w.owner_id
            WHERE w.owner_id=$1 ORDER BY w.updated_at DESC,w.id LIMIT 100""",owner)
    return {"workspaces":[state._named_workspace_receipt(row) for row in rows]}


@router.post("/workspaces")
async def create_named_workspace(payload:state.NamedWorkspaceCreate,request:Request):
    owner=await _owner(request,changing=True)
    state._named_workspace_ready(request)
    async with _conversation_db() as db:
        return await state._named_workspace_create(db,owner,payload)


@router.patch("/workspaces/{workspace_id}")
async def patch_named_workspace(workspace_id:UUID,payload:state.NamedWorkspacePatch,request:Request):
    owner=await _owner(request,changing=True)
    state._named_workspace_ready(request)
    async with _conversation_db() as db:
        return await state._named_workspace_patch(db,owner,workspace_id,payload)


@router.delete("/workspaces/{workspace_id}")
async def remove_named_workspace(workspace_id:UUID,expected_revision:int,request:Request):
    owner=await _owner(request,changing=True)
    state._named_workspace_ready(request)
    async with _conversation_db() as db:
        async with db.transaction():
            await state._project_lock(db,owner)
            prior=await state._named_workspace_get(db,owner,workspace_id)
            if prior["revision"]!=expected_revision:
                raise HTTPException(409,"Named workspace changed; refresh before removing")
            await db.execute("DELETE FROM dz_personal_named_workspaces WHERE owner_id=$1 AND id=$2",owner,workspace_id)
    return {"removed":True,"id":str(workspace_id)}


@router.get("/conversations/{conversation_id}/widgets/{request_id}/{path}/{digest}")
async def read_workspace_values(conversation_id:UUID,request_id:UUID,path:str,digest:str,request:Request):
    owner=await _owner(request,changing=False)
    if not getattr(request.app.state,"personal_workspace_values_ready",False):
        raise HTTPException(503,"Workspace value storage unavailable")
    async with _conversation_db() as db:
        key=await state._workspace_value_key(db,owner,conversation_id,request_id,path,digest)
        return await state._read_workspace_values(db,key)


@router.patch("/conversations/{conversation_id}/widgets/{request_id}/{path}/{digest}")
async def write_workspace_values(conversation_id:UUID,request_id:UUID,path:str,digest:str,payload:state.WorkspaceValuesPatch,request:Request):
    owner=await _owner(request,changing=True)
    if not getattr(request.app.state,"personal_workspace_values_ready",False):
        raise HTTPException(503,"Workspace value storage unavailable")
    async with _conversation_db() as db:
        return await state._write_workspace_values(db,owner,conversation_id,request_id,path,digest,payload)


@router.patch("/conversations/{conversation_id}/workspace-values/batch")
async def write_workspace_batch(conversation_id:UUID,payload:state.WorkspaceBatchPatch,request:Request):
    owner=await _owner(request,changing=True)
    if not getattr(request.app.state,"personal_workspace_values_ready",False):
        raise HTTPException(503,"Workspace value storage unavailable")
    async with _conversation_db() as db:
        return await state._write_workspace_batch(db,owner,conversation_id,payload)


@router.get("/conversations/{conversation_id}/objects/{object_id}")
async def read_workspace_object(conversation_id:UUID,object_id:UUID,request:Request):
    owner=await _owner(request,changing=False)
    if not getattr(request.app.state,"personal_workspace_values_ready",False):
        raise HTTPException(503,"Workspace value storage unavailable")
    async with _conversation_db() as db:
        return await state._read_workspace_object(db,owner,conversation_id,object_id)


@router.get("/projects/{project_id}/layout")
async def read_project_layout(project_id: UUID, request: Request):
    owner = await _owner(request, changing=False)
    state._projects_ready(request)
    async with _conversation_db() as db:
        return await state._read_desk(db, owner, project_id)


@router.patch("/projects/{project_id}/layout")
async def write_project_layout(project_id: UUID, payload: state.DeskLayoutPatch, request: Request):
    owner = await _owner(request, changing=True)
    state._projects_ready(request)
    async with _conversation_db() as db:
        return await state._write_desk(db, owner, project_id, payload)
