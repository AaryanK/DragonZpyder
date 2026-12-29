"""Unit contract coverage; no real DB, credentials or inference."""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
import sys
from unittest.mock import AsyncMock
import json
import pytest
from pydantic import ValidationError
from fastapi import HTTPException
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform.product_appearance import AppearanceInput, AppearancePatch, DEFAULTS, get_appearance, update_appearance, appearance_tools

@pytest.mark.parametrize("patch",[{},{"owner_id":"other"},{"accent":"url(x)"},{"glow":151},{"fontScale":"100"},{"theme":None},{"navLabels":1}])
def test_rejects_invalid_or_authority_fields(patch):
    with pytest.raises(ValidationError):
        AppearancePatch.model_validate(patch)

class DB:
    def __init__(self):
        self.rows={}
    @asynccontextmanager
    async def transaction(self):
        yield
    async def execute(self,sql,*args):
        assert "pg_advisory_xact_lock" in sql
    async def fetchrow(self,sql,*args):
        owner=args[0]
        if "INSERT" in sql:
            self.rows[owner]={"revision":args[1],"preferences":json.loads(args[2])}
        return self.rows.get(owner)

def test_isolation_revision_and_no_op():
    async def run():
        db=DB()
        first=await update_appearance(db,owner="a",payload=AppearanceInput(expected_revision=0,patch=AppearancePatch(accent="#EAB308",navPosition="top")))
        assert first["revision"]==1 and first["preferences"]["accent"]=="#eab308"
        assert await get_appearance(db,owner="b")=={"revision":0,"preferences":DEFAULTS}
        with pytest.raises(HTTPException) as exc:
            await update_appearance(db,owner="a",payload=AppearanceInput(expected_revision=0,patch=AppearancePatch(theme="dark")))
        assert exc.value.status_code==409
        same=await update_appearance(db,owner="a",payload=AppearanceInput(expected_revision=1,patch=AppearancePatch(accent="#eab308")))
        assert same==first
    asyncio.run(run())

def test_appearance_emits_only_actual_changes(monkeypatch):
    from agent_platform import hatchet_library_events
    publish=AsyncMock()
    monkeypatch.setattr(hatchet_library_events,"record_appearance_change",publish)
    async def run():
        db=DB()
        await update_appearance(db,owner="a",payload=AppearanceInput(expected_revision=0,patch=AppearancePatch(theme="dark")))
        publish.assert_awaited_once_with(db,owner="a",revision=1)
        await update_appearance(db,owner="a",payload=AppearanceInput(expected_revision=1,patch=AppearancePatch(theme="dark")))
        with pytest.raises(HTTPException):
            await update_appearance(db,owner="a",payload=AppearanceInput(expected_revision=0,patch=AppearancePatch(theme="light")))
        assert publish.await_count==1
    asyncio.run(run())


def test_tool_rechecks_authority_before_opening_database():
    async def run():
        authorize=AsyncMock(side_effect=PermissionError("revoked"))
        db_factory=AsyncMock()
        tool=appearance_tools(owner="a",db_factory=db_factory,authorize=authorize)[0]
        with pytest.raises(PermissionError):
            await tool.ainvoke({})
        authorize.assert_awaited_once()
        db_factory.assert_not_called()
    asyncio.run(run())

def test_project_inputs_and_owner_guard():
    from agent_platform.workspace_state import ProjectCreate, ProjectRename, _require_project, _project_name
    from uuid import uuid4
    with pytest.raises(ValidationError):
        ProjectCreate(id=uuid4(),name="test",owner_id="other")
    with pytest.raises(ValidationError):
        ProjectRename(name="x"*81)
    with pytest.raises(HTTPException):
        _project_name("  ")
    async def run():
        db=AsyncMock()
        db.fetchval.return_value=None
        pid=uuid4()
        with pytest.raises(HTTPException) as exc:
            await _require_project(db,"owner-a",pid)
        assert exc.value.status_code==404
        assert db.fetchval.await_args.args[1:]==("owner-a",pid)
    asyncio.run(run())


@pytest.mark.parametrize("font",["times_new_roman","arial","georgia","verdana","courier_new"])
def test_named_font_preference(font):
    assert AppearancePatch(font=font).changes()=={"font":font}



@pytest.mark.parametrize('font',["google_inter","google_manrope","google_dmsans","google_outfit","google_roboto","google_opensans","google_ibmplexsans","google_lato","google_lora","google_ebgaramond","google_cinzel","google_jost","google_urbanist","google_plusjakartasans","google_jetbrainsmono","google_firacode","google_sourcecodepro","google_notosans","google_notosansdevanagari"])
def test_curated_bundled_font_preferences(font):
    assert AppearancePatch(font=font).changes()=={'font':font}

@pytest.mark.parametrize('font',['url(https://example.test/font)','google_not_supported','Inter','<script>'])
def test_unregistered_font_rejected(font):
    with pytest.raises(ValidationError):
        AppearancePatch(font=font)


def test_desk_layout_validation_revision_and_owner_scope():
    from agent_platform.workspace_state import DeskLayoutPatch, _write_desk, _read_desk
    from uuid import uuid4
    cid=uuid4()
    layout={"panels":[{"id":"chat","size":2},{"id":"work","size":3},{"id":"sources","size":1}]}
    assert DeskLayoutPatch(conversation_id=cid,expected_revision=0,layout={"panels":[{"id":"chat","size":2},{"id":"files","size":2},{"id":"activity","size":1},{"id":"apps","size":1}]}).layout is not None
    for invalid in [
        {"panels":[{"id":"chat","size":2}]*3},
        {"panels":[{"id":"work","size":2},{"id":"sources","size":1}]},
        {"panels":[{"id":"chat","size":2},{"id":"unregistered","size":1}]},
        {"panels":[{"id":"chat","size":9},{"id":"work","size":3},{"id":"sources","size":1}]},
        {**layout,"css":"bad"},
    ]:
        with pytest.raises(ValidationError):
            DeskLayoutPatch(conversation_id=cid,expected_revision=0,layout=invalid)
    with pytest.raises(ValidationError):
        DeskLayoutPatch(conversation_id=cid,expected_revision=0,layout=layout,owner_id="other")
    class DeskDB:
        def __init__(self):
            self.projects=set()
            self.rows={}
        @asynccontextmanager
        async def transaction(self):
            yield
        async def fetchval(self,sql,owner,project,*args):
            if args:
                return 1 if (owner,project,args[0]) in self.memberships else None
            return 1 if (owner,project) in self.projects else None
        async def fetchrow(self,sql,owner,project):
            return self.rows.get((owner,project))
        async def execute(self,sql,*args):
            if "pg_advisory_xact_lock" in sql:
                return
            owner,project,revision,current,previous=args
            self.rows[(owner,project)]={"revision":revision,"layout":current,"previous_layout":previous}
    async def run():
        db=DeskDB()
        p,q=uuid4(),uuid4()
        db.projects={("a",p),("a",q),("b",p)}
        db.memberships={("a",p,cid)}
        first=await _write_desk(db,"a",p,DeskLayoutPatch(conversation_id=cid,expected_revision=0,layout=layout))
        assert first=={"revision":1,"layout":layout,"previous_layout":None}
        assert (await _read_desk(db,"a",q))["revision"]==0
        assert (await _read_desk(db,"b",p))["revision"]==0
        with pytest.raises(HTTPException) as exc:
            await _write_desk(db,"a",p,DeskLayoutPatch(conversation_id=cid,expected_revision=0,layout=None))
        assert exc.value.status_code==409
        with pytest.raises(HTTPException) as exc:
            await _write_desk(db,"a",q,DeskLayoutPatch(conversation_id=cid,expected_revision=0,layout=layout))
        assert exc.value.status_code==409
        restored=await _write_desk(db,"a",p,DeskLayoutPatch(conversation_id=cid,expected_revision=1,layout=first["previous_layout"]))
        assert restored=={"revision":2,"layout":None,"previous_layout":layout}
        with pytest.raises(HTTPException) as exc:
            await _read_desk(db,"c",p)
        assert exc.value.status_code==404
    asyncio.run(run())


def test_workspace_preset_is_a_revision_checked_account_preference():
    async def run():
        db=DB()
        initial=await get_appearance(db,owner="first")
        assert initial["preferences"]["workspacePreset"]=="auto"
        changed=await update_appearance(db,owner="first",payload=AppearanceInput(expected_revision=0,patch=AppearancePatch(workspacePreset="research")))
        assert changed["preferences"]["workspacePreset"]=="research"
        assert changed["revision"]==1
        assert (await get_appearance(db,owner="second"))["preferences"]["workspacePreset"]=="auto"
        with pytest.raises(HTTPException):
            await update_appearance(db,owner="first",payload=AppearanceInput(expected_revision=0,patch=AppearancePatch(workspacePreset="chat")))
        with pytest.raises(ValidationError):
            AppearancePatch(workspacePreset="custom-js")
    asyncio.run(run())


@pytest.mark.parametrize("message", [
    "For this conversation only, put the spreadsheet on the left.",
    "Transform this conversation into a document-writing workspace.",
    "Research companies and arrange my workspace.",
    "Do not change my account-wide workspace layout.",
    "Set my default workspace without changing my account preferences.",
])
def test_task_layout_cannot_write_account_default(message):
    async def run():
        db_factory=AsyncMock()
        tool=appearance_tools(owner="a",db_factory=db_factory,authorize=AsyncMock(),foreground_message=message)[1]
        result=await tool.ainvoke({"expected_revision":0,"patch":{"workspacePreset":"research"}})
        assert result["error"]=="workspace_scope_mismatch"
        db_factory.assert_not_called()
    asyncio.run(run())


def test_explicit_account_default_request_is_distinct():
    from agent_platform.product_appearance import explicit_account_workspace_request
    assert explicit_account_workspace_request("Set my default workspace to research")
    assert explicit_account_workspace_request("Change the layout for all conversations")
    assert not explicit_account_workspace_request("What is my default workspace?")


def test_conversation_layout_revision_and_owner_isolation():
    from agent_platform.workspace_state import ConversationLayoutPatch, _read_conversation_desk, _write_conversation_desk
    from uuid import uuid4
    class LayoutDB:
        def __init__(self):
            self.owners={}
            self.rows={}
        @asynccontextmanager
        async def transaction(self):
            yield
        async def fetchrow(self,sql,*args):
            if "dz_first_party_conversations" in sql:
                cid,owner=args
                return {"id":cid} if self.owners.get(cid)==owner else None
            return self.rows.get(args)
        async def execute(self,sql,*args):
            if "pg_advisory_xact_lock" in sql:
                return
            owner,cid,revision,layout,previous=args
            self.rows[(owner,cid)]={"revision":revision,"layout":layout,"previous_layout":previous}
    async def run():
        db=LayoutDB()
        cid,other=uuid4(),uuid4()
        db.owners={cid:"a",other:"a"}
        layout={"panels":[{"id":"work","size":3},{"id":"chat","size":2}]}
        first=await _write_conversation_desk(db,"a",cid,ConversationLayoutPatch(expected_revision=0,layout=layout))
        assert first=={"revision":1,"layout":layout,"previous_layout":None}
        assert (await _read_conversation_desk(db,"a",other))["layout"] is None
        with pytest.raises(HTTPException) as denied:
            await _read_conversation_desk(db,"b",cid)
        assert denied.value.status_code==404
        with pytest.raises(HTTPException) as stale:
            await _write_conversation_desk(db,"a",cid,ConversationLayoutPatch(expected_revision=0,layout=None))
        assert stale.value.status_code==409
        restored=await _write_conversation_desk(db,"a",cid,ConversationLayoutPatch(expected_revision=1,layout=None))
        assert restored=={"revision":2,"layout":None,"previous_layout":layout}
    asyncio.run(run())


def test_stacked_workspace_layout_contract():
    from agent_platform.workspace_state import DeskLayout
    panels=[{"id":"chat","size":2},{"id":"work","size":3},{"id":"sources","size":1}]
    assert DeskLayout(panels=panels,columns=[["work","sources"],["chat"]]).model_dump(exclude_none=True)=={"panels":panels,"columns":[["work","sources"],["chat"]]}
    for columns in [[["work"],["chat"]],[["chat","work","work"],["sources"]],[[],["chat","work","sources"]]]:
        with pytest.raises(ValidationError):
            DeskLayout(panels=panels,columns=columns)


def test_saved_workspace_numeric_values_are_bounded():
    from agent_platform.workspace_state import WorkspaceValuesPatch
    assert WorkspaceValuesPatch(expected_revision=0,values=["1.5","-2e3"]).values==["1.5","-2e3"]
    assert WorkspaceValuesPatch(expected_revision=0,values=["2"]).values==["2"]
    for bad in ["NaN","Infinity","=SUM(A1:A2)","1e999","1000000000001","abc"," "]:
        with pytest.raises(ValidationError):
            WorkspaceValuesPatch(expected_revision=0,values=["1",bad])


def test_recursive_workspace_tree_contract():
    from agent_platform.workspace_state import DeskLayout
    panels=[{"id":"chat","size":2},{"id":"work","size":3},{"id":"sources","size":1}]
    tree={"type":"split","axis":"horizontal","children":[{"type":"tabs","children":[{"type":"panel","id":"work"},{"type":"panel","id":"sources"}]},{"type":"panel","id":"chat"}]}
    assert DeskLayout(panels=panels,tree=tree).model_dump(exclude_none=True)=={"panels":panels,"tree":tree}
    for invalid in [{"type":"panel","id":"chat"},{"type":"split","axis":"horizontal","children":[{"type":"panel","id":"work"},{"type":"panel","id":"chat"},{"type":"panel","id":"chat"}]},{**tree,"css":"bad"}]:
        with pytest.raises(ValidationError):
            DeskLayout(panels=panels,tree=invalid)


def test_application_layout_requires_conversation_binding():
    from agent_platform.workspace_state import DeskLayout, DeskLayoutPatch
    from uuid import uuid4
    panels=[{"id":"chat","size":2},{"id":"c_grid","size":3}]
    with pytest.raises(ValidationError):
        DeskLayout(panels=panels)
    binding={"request_id":str(uuid4()),"widget_index":0}
    layout={"panels":panels,"application":binding}
    assert DeskLayout(**layout).model_dump(mode="json",exclude_none=True)==layout
    with pytest.raises(ValidationError):
        DeskLayoutPatch(conversation_id=uuid4(),expected_revision=0,layout=layout)
    with pytest.raises(ValidationError):
        DeskLayout(panels=panels,application={**binding,"widget_index":64})


def test_typed_workspace_values():
    from agent_platform.workspace_state import WorkspaceValuesPatch
    assert WorkspaceValuesPatch(expected_revision=0,value_kind="text",values=["alpha",""]).values==["alpha",""]
    assert WorkspaceValuesPatch(expected_revision=0,value_kind="toggle",values=["0","1"]).values==["0","1"]
    for kind,values in [("text",["x"*501,""]),("toggle",["0","2"]),("tasks",["3","0"])]:
        with pytest.raises(ValidationError):
            WorkspaceValuesPatch(expected_revision=0,value_kind=kind,values=values)


def test_nested_tab_group_layout_roundtrip():
    from agent_platform.workspace_state import DeskLayout
    panels=[{"id":"chat","size":2},{"id":"work","size":2},{"id":"sources","size":1}]
    tree={"type":"tabs","children":[{"type":"split","axis":"vertical","children":[{"type":"panel","id":"chat"},{"type":"panel","id":"work"}]},{"type":"panel","id":"sources"}]}
    assert DeskLayout(panels=panels,tree=tree).model_dump(exclude_none=True)=={"panels":panels,"tree":tree}
    duplicate={"type":"tabs","children":[tree,{"type":"panel","id":"sources"}]}
    with pytest.raises(ValidationError):
        DeskLayout(panels=panels,tree=duplicate)

def test_saved_workspace_object_schema_and_identity():
    import hashlib
    import json
    from uuid import uuid4
    from fastapi import HTTPException
    from agent_platform.workspace_state import _workspace_object_schema, _workspace_object_id
    data={"version":7,"type":"workspace_sheet","title":"Values","items":[{"label":"A","value":1},{"label":"B","value":2}]}
    raw=json.dumps(data,separators=(",",":"))
    digest=hashlib.sha256(raw.encode()).hexdigest()
    assert _workspace_object_schema(raw,digest,"numeric",2)==data
    key=("owner",uuid4(),uuid4(),"0.1",digest)
    assert _workspace_object_id(key)==_workspace_object_id(key)
    assert _workspace_object_id(("other",*key[1:]))!=_workspace_object_id(key)
    with pytest.raises(HTTPException):
        _workspace_object_schema(raw,"0"*64,"numeric",2)
    with pytest.raises(HTTPException):
        _workspace_object_schema(raw,digest,"numeric",3)
    bad=json.dumps({**data,"items":[{"label":"A","value":1},{"label":"A","value":2}]})
    with pytest.raises(HTTPException):
        _workspace_object_schema(bad,hashlib.sha256(bad.encode()).hexdigest(),"numeric",2)

def test_mixed_source_workspace_binding_contract():
    from agent_platform.workspace_state import DeskLayout, DeskLayoutPatch
    from uuid import uuid4
    first,second=uuid4(),uuid4()
    panels=[{"id":"chat","size":2},{"id":"c_a","size":3},{"id":"c_b","size":2}]
    bindings=[{"id":"c_a","request_id":str(first),"widget_index":0,"component_id":"c_widget"},
              {"id":"c_b","request_id":str(second),"widget_index":1,"component_id":"c_grid"}]
    value={"panels":panels,"bindings":bindings}
    assert DeskLayout.model_validate(value).model_dump(mode="json",exclude_none=True)==value
    for invalid in ([bindings[0]],[bindings[0],{**bindings[0],"id":"c_b"}],[bindings[0],{**bindings[1],"id":"c_missing"}]):
        with pytest.raises(ValidationError):
            DeskLayout(panels=panels,bindings=invalid)
    with pytest.raises(ValidationError):
        DeskLayout(panels=panels,bindings=bindings,application={"request_id":first,"widget_index":0})
    with pytest.raises(ValidationError):
        DeskLayoutPatch(conversation_id=uuid4(),expected_revision=0,layout=value)


def test_named_workspace_identity_revision_and_owner_boundary():
    from agent_platform.workspace_state import NamedWorkspaceCreate, NamedWorkspacePatch, _named_workspace_create, _named_workspace_patch, _named_workspace_get
    from uuid import uuid4
    class DB:
        def __init__(self):
            self.owners={}
            self.requests=set()
            self.rows={}
        @asynccontextmanager
        async def transaction(self):
            yield
        async def fetchrow(self,sql,*args):
            if "FROM dz_personal_named_workspaces" in sql:
                return self.rows.get(args)
            cid,owner=args
            return {"id":cid} if self.owners.get(cid)==owner else None
        async def fetchval(self,sql,*args):
            if "dz_first_party_chat_requests" in sql:
                return 1 if args in self.requests else None
            if "count(*)" in sql:
                return sum(k[0]==args[0] for k in self.rows)
            return 1 if args in self.rows else None
        async def execute(self,sql,*args):
            if "pg_advisory_xact_lock" in sql:
                return
            if "INSERT INTO dz_personal_named_workspaces" in sql:
                owner,wid,cid,name,layout=args
                self.rows[(owner,wid)]={"id":wid,"conversation_id":cid,"name":name,"revision":1,"layout":layout}
            elif "UPDATE dz_personal_named_workspaces" in sql:
                owner,wid,name,layout=args
                row=self.rows[(owner,wid)]
                row.update(name=name,layout=layout,revision=row["revision"]+1)
            else:
                raise AssertionError(sql)
    async def run():
        db=DB()
        cid,rid,wid=uuid4(),uuid4(),uuid4()
        db.owners[cid]="owner"
        layout={"panels":[{"id":"chat","size":2},{"id":"c_grid","size":3}],
                "application":{"request_id":str(rid),"widget_index":0}}
        payload=NamedWorkspaceCreate(id=wid,conversation_id=cid,name="Research",layout=layout)
        with pytest.raises(HTTPException) as missing:
            await _named_workspace_create(db,"owner",payload)
        assert missing.value.status_code==404
        db.requests.add(("owner",cid,rid))
        first=await _named_workspace_create(db,"owner",payload)
        assert first["revision"]==1 and first["layout"]==layout
        assert await _named_workspace_create(db,"owner",payload)==first
        with pytest.raises(HTTPException) as denied:
            await _named_workspace_get(db,"other",wid)
        assert denied.value.status_code==404
        with pytest.raises(HTTPException) as denied:
            await _named_workspace_create(db,"other",payload)
        assert denied.value.status_code==404
        updated=await _named_workspace_patch(db,"owner",wid,NamedWorkspacePatch(expected_revision=1,name="Renamed"))
        assert updated["revision"]==2 and updated["name"]=="Renamed"
        assert updated["layout"]==layout
        with pytest.raises(HTTPException) as stale:
            await _named_workspace_patch(db,"owner",wid,NamedWorkspacePatch(expected_revision=1,name="Stale"))
        assert stale.value.status_code==409
        with pytest.raises(HTTPException) as bad_ref:
            await _named_workspace_patch(db,"owner",wid,NamedWorkspacePatch(expected_revision=2,name="Renamed",layout={**layout,"application":{"request_id":str(uuid4()),"widget_index":0}}))
        assert bad_ref.value.status_code==404
        assert await _named_workspace_get(db,"owner",wid)==updated
    asyncio.run(run())


def test_durable_layout_respects_persistent_panel_locks():
    from agent_platform.workspace_state import DeskLayout, _layout_respects_locks
    layout={"panels":[{"id":"chat","size":2},{"id":"work","size":3,"locked":True},{"id":"sources","size":1}]}
    assert DeskLayout.model_validate(layout).model_dump(mode="json",exclude_none=True)==layout
    assert _layout_respects_locks(layout,layout)
    assert not _layout_respects_locks(layout,None)
    assert not _layout_respects_locks(layout,{**layout,"panels":[layout["panels"][0],{"id":"work","size":4,"locked":True},layout["panels"][2]]})
    assert not _layout_respects_locks(layout,{**layout,"panels":[layout["panels"][0],{"id":"work","size":3},layout["panels"][2]]})
    assert _layout_respects_locks(layout,{**layout,"panels":[layout["panels"][0],layout["panels"][1],{"id":"sources","size":2}]})


def test_independent_shared_application_data_roles_and_revision():
    from uuid import uuid4
    from agent_platform.workspace_state import SharedTable, SharedApplicationCreate, SharedApplicationPatch, SharedJoin, _shared_app_create, _shared_app_read, _shared_app_update, _shared_app_invite, _shared_app_join
    from pydantic import ValidationError
    data={"columns":[{"label":"Item","kind":"text"},{"label":"Amount","kind":"number"}],"rows":[["A","12"]]}
    with pytest.raises(ValidationError):
        SharedTable.model_validate({**data,"rows":[["A","NaN"]]})
    with pytest.raises(ValidationError):
        SharedTable.model_validate({**data,"rows":[["A"]]})
    with pytest.raises(ValidationError):
        SharedTable.model_validate({**data,"owner_id":"someone"})
    class SharedDB:
        def __init__(self):
            self.apps={}
            self.members={}
            self.invites={}
        @asynccontextmanager
        async def transaction(self):
            yield
        async def fetchrow(self,sql,*args):
            if "FROM dz_shared_applications a" in sql:
                actor,aid=args
                a=self.apps.get(aid)
                if not a:
                    return None
                role="owner" if a["owner_id"]==actor else self.members.get((aid,actor),{}).get("role")
                return {**a,"role":role} if role else None
            if "SELECT role FROM dz_shared_application_invites" in sql:
                i=self.invites.get(args[0])
                return i if i and i["app_id"]==args[1] else None
            raise AssertionError(sql)
        async def fetchval(self,sql,*args):
            if "SELECT count(*) FROM dz_shared_applications" in sql:
                return sum(a["owner_id"]==args[0] for a in self.apps.values())
            if "SELECT count(*) FROM dz_shared_application_members" in sql:
                return sum(aid==args[0] for aid,_ in self.members)
            if "SELECT count(*) FROM dz_shared_application_invites" in sql:
                return sum(i["app_id"]==args[0] for i in self.invites.values())
            if "SELECT app_id FROM dz_shared_application_invites" in sql:
                return self.invites.get(args[0],{}).get("app_id")
            if "SELECT 1 FROM dz_shared_applications" in sql:
                a=self.apps.get(args[0])
                return 1 if a and (len(args)==1 or a["owner_id"]==args[1]) else None
            raise AssertionError(sql)
        async def execute(self,sql,*args):
            if "pg_advisory_xact_lock" in sql or "expires_at<=now()" in sql:
                return
            if "INSERT INTO dz_shared_applications" in sql:
                aid,owner,title,raw=args
                self.apps[aid]={"id":aid,"owner_id":owner,"title":title,"revision":1,"data":raw}
            elif "UPDATE dz_shared_applications" in sql:
                aid,raw=args
                self.apps[aid].update(data=raw,revision=self.apps[aid]["revision"]+1)
            elif "INSERT INTO dz_shared_application_invites" in sql:
                digest,aid,role=args
                self.invites[digest]={"app_id":aid,"role":role}
            elif "INSERT INTO dz_shared_application_members" in sql:
                aid,actor,role,label=args
                self.members.setdefault((aid,actor),{"role":role,"label":label})
            elif "DELETE FROM dz_shared_application_invites WHERE token_hash" in sql:
                del self.invites[args[0]]
            else:
                raise AssertionError(sql)
    async def run():
        db=SharedDB()
        aid=uuid4()
        first=await _shared_app_create(db,"alice",SharedApplicationCreate(id=aid,title="Research",data=data))
        assert first["role"]=="owner" and first["revision"]==1
        with pytest.raises(HTTPException) as hidden:
            await _shared_app_read(db,"bob",aid)
        assert hidden.value.status_code==404
        invite=await _shared_app_invite(db,"alice",aid,"viewer")
        assert invite["token"] not in db.invites
        joined=await _shared_app_join(db,"bob",SharedJoin(token=invite["token"],label="Bob"))
        assert joined["role"]=="viewer" and joined["data"]==data
        with pytest.raises(HTTPException) as replay:
            await _shared_app_join(db,"eve",SharedJoin(token=invite["token"],label="Eve"))
        assert replay.value.status_code==404
        updated={**data,"rows":[["A","20"]]}
        patch=SharedApplicationPatch(expected_revision=1,data=updated)
        with pytest.raises(HTTPException) as read_only:
            await _shared_app_update(db,"bob",aid,patch)
        assert read_only.value.status_code==403
        with pytest.raises(HTTPException) as no_invite:
            await _shared_app_invite(db,"bob",aid,"editor")
        assert no_invite.value.status_code==403
        editor=await _shared_app_invite(db,"alice",aid,"editor")
        await _shared_app_join(db,"carol",SharedJoin(token=editor["token"],label="Carol"))
        assert (await _shared_app_update(db,"carol",aid,patch))["revision"]==2
        assert (await _shared_app_read(db,"alice",aid))["data"]==updated
        with pytest.raises(HTTPException) as stale:
            await _shared_app_update(db,"alice",aid,patch)
        assert stale.value.status_code==409
        del db.members[(aid,"carol")]
        with pytest.raises(HTTPException) as revoked:
            await _shared_app_update(db,"carol",aid,SharedApplicationPatch(expected_revision=2,data=data))
        assert revoked.value.status_code==404
    asyncio.run(run())


def test_extension_manifest_integrity_and_revocation():
    import hashlib
    from pydantic import ValidationError
    from agent_platform.workspace_state import ExtensionManifest, ExtensionInstall, _extension_install, _extension_get, _require_extension_capability
    html="<p>Hello</p>"
    manifest={"sdk_version":1,"identifier":"example.table","version":"1.0.0",
              "title":"Example","description":"Test","capabilities":["shared_table_read"],"html":html}
    with pytest.raises(ValidationError):
        ExtensionManifest.model_validate({**manifest,"capabilities":["gmail_send"]})
    with pytest.raises(ValidationError):
        ExtensionManifest.model_validate({**manifest,"identifier":"../escape"})
    with pytest.raises(ValidationError):
        ExtensionManifest.model_validate({**manifest,"capabilities":["shared_table_read"]*2})
    class DB:
        def __init__(self):
            self.rows={}
        @asynccontextmanager
        async def transaction(self):
            yield
        async def fetchrow(self,sql,*args):
            return self.rows.get(args)
        async def fetchval(self,sql,*args):
            return sum(k[0]==args[0] for k in self.rows)
        async def execute(self,sql,*args):
            if "pg_advisory_xact_lock" in sql:
                return
            owner,identifier,raw,digest=args
            old=self.rows.get((owner,identifier))
            self.rows[(owner,identifier)]={"manifest":raw,"sha256":digest,
                "revision":old["revision"]+1 if old else 1,"enabled":False}
    async def run():
        db=DB()
        digest=hashlib.sha256(html.encode()).hexdigest()
        payload=ExtensionInstall(manifest=manifest,expected_revision=0,expected_sha256=digest)
        installed=await _extension_install(db,"alice",payload)
        assert not installed["enabled"] and "html" not in installed["manifest"]
        with pytest.raises(HTTPException) as hidden:
            await _extension_get(db,"bob","example.table")
        assert hidden.value.status_code==404
        with pytest.raises(HTTPException) as disabled:
            await _require_extension_capability(db,"alice","example.table",1,"shared_table_read")
        assert disabled.value.status_code==409
        row=db.rows[("alice","example.table")]
        row.update(enabled=True,revision=2)
        await _require_extension_capability(db,"alice","example.table",2,"shared_table_read")
        with pytest.raises(HTTPException) as denied:
            await _require_extension_capability(db,"alice","example.table",2,"shared_table_stage")
        assert denied.value.status_code==403
        update=ExtensionInstall(manifest={**manifest,"version":"1.1.0"},
                                expected_revision=2,expected_sha256=digest)
        result=await _extension_install(db,"alice",update)
        assert not result["enabled"] and result["revision"]==3
        with pytest.raises(HTTPException) as stale:
            await _require_extension_capability(db,"alice","example.table",2,"shared_table_read")
        assert stale.value.status_code==409
        with pytest.raises(HTTPException) as mismatch:
            await _extension_install(db,"alice",ExtensionInstall(
                manifest=manifest,expected_revision=3,expected_sha256="0"*64))
        assert mismatch.value.status_code==422
    asyncio.run(run())


def test_locale_and_adaptive_preferences():
    from agent_platform.product_appearance import AppearancePatch, snapshot
    from pydantic import ValidationError
    assert snapshot(None)["preferences"]["locale"]=="en"
    assert AppearancePatch(locale="ar",adaptiveSuggestions=False).changes()=={"locale":"ar","adaptiveSuggestions":False}
    assert AppearancePatch(locale="ru").changes()=={"locale":"ru"}
    with pytest.raises(ValidationError):
        AppearancePatch(locale="javascript:")
    with pytest.raises(ValidationError):
        AppearancePatch(adaptiveSuggestions="false")


def test_opt_in_layout_learning_is_bounded_and_erased_on_disable():
    from agent_platform.product_appearance import LayoutFeedback,record_layout_feedback
    async def run():
        db=DB()
        event=LayoutFeedback(preset="research",choice="dismissed")
        with pytest.raises(HTTPException):
            await record_layout_feedback(db,owner="a",payload=event)
        await update_appearance(db,owner="a",payload=AppearanceInput(expected_revision=0,patch=AppearancePatch(adaptiveLearning=True)))
        for _ in range(32):
            latest=await record_layout_feedback(db,owner="a",payload=event)
        assert 1<=latest["adaptive_feedback"]["research"]["dismissed"]<=20
        assert "adaptive_feedback" not in await get_appearance(db,owner="b")
        latest=await update_appearance(db,owner="a",payload=AppearanceInput(expected_revision=latest["revision"],patch=AppearancePatch(theme="dark")))
        assert latest["adaptive_feedback"]["research"]["dismissed"]>0
        latest=await record_layout_feedback(db,owner="a")
        assert latest["adaptive_feedback"]=={}
        latest=await record_layout_feedback(db,owner="a",payload=event)
        latest=await update_appearance(db,owner="a",payload=AppearanceInput(expected_revision=latest["revision"],patch=AppearancePatch(adaptiveLearning=False)))
        assert "adaptive_feedback" not in latest and "_adaptiveFeedback" not in db.rows["a"]["preferences"]
    asyncio.run(run())


def test_explicit_per_task_templates_preserve_owner_scope_and_reject_response_bindings():
    from uuid import uuid4
    profile={"panels":[{"id":"chat","size":1},{"id":"work","size":4}]}
    spatial={"panels":[{"id":"chat","size":1},{"id":"files","size":4}]}
    for bad in [
        {"unknown":profile},
        {"analysis":{"panels":[{"id":"chat","size":1},{"id":"c_view","size":3}],"application":{"request_id":str(uuid4()),"widget_index":0}}},
        {"analysis":{**profile,"owner_id":"other"}},
        {"analysis":{"panels":[{"id":"chat","size":1},{"id":"chat","size":2}]}},
        {"analysis":{"panels":[{"id":"chat","size":1},{"id":"work","size":2,"locked":None}]}},
    ]:
        with pytest.raises(ValidationError):
            AppearancePatch(taskWorkspaceProfiles=bad)
    async def run():
        db=DB()
        first=await update_appearance(db,owner="a",payload=AppearanceInput(expected_revision=0,patch=AppearancePatch(taskWorkspaceProfiles={"analysis":profile,"spatial":spatial},adaptiveTaskDiscovery=True)))
        assert first["revision"]==1
        assert first["preferences"]["taskWorkspaceProfiles"]=={"analysis":profile,"spatial":spatial}
        assert (await get_appearance(db,owner="b"))["preferences"]["taskWorkspaceProfiles"]=={}
        with pytest.raises(HTTPException) as error:
            await update_appearance(db,owner="a",payload=AppearanceInput(expected_revision=0,patch=AppearancePatch(taskWorkspaceProfiles={})))
        assert error.value.status_code==409
        same=await update_appearance(db,owner="a",payload=AppearanceInput(expected_revision=1,patch=AppearancePatch(taskWorkspaceProfiles={"spatial":spatial,"analysis":profile})))
        assert same["revision"]==1
        next_state=await update_appearance(db,owner="a",payload=AppearanceInput(expected_revision=1,patch=AppearancePatch(taskWorkspaceProfiles={"analysis":profile})))
        assert next_state["revision"]==2
        assert next_state["preferences"]["taskWorkspaceProfiles"]=={"analysis":profile}
    asyncio.run(run())


@pytest.mark.parametrize(("prepare","tables","denial"),[
    ("prepare_projects",("dz_personal_projects","dz_personal_project_chats","dz_personal_project_layouts"),"Project storage permissions missing"),
    ("prepare_conversation_layouts",("dz_personal_conversation_layouts",),"Conversation layout storage permissions missing"),
    ("prepare_personal_extensions",("dz_personal_extensions",),"Extension storage permissions missing"),
    ("prepare_shared_applications",("dz_shared_applications","dz_shared_application_members","dz_shared_application_invites"),"Shared application storage permissions missing"),
    ("prepare_named_workspaces",("dz_personal_named_workspaces",),"Named workspace storage permissions missing"),
    ("prepare_workspace_values",("dz_personal_workspace_values",),"Workspace value storage permissions missing"),
])
def test_workspace_schema_permission_checks_preserve_order_and_fail_closed(prepare,tables,denial):
    from agent_platform import workspace_state
    expected=[(table, privilege) for table in tables for privilege in ("SELECT","INSERT","UPDATE","DELETE")]

    class DB:
        def __init__(self, deny=None):
            self.deny=deny
            self.checks=[]
        @asynccontextmanager
        async def transaction(self):
            yield
        async def execute(self, sql):
            assert "pg_advisory_xact_lock" in sql
        async def fetchval(self, sql, *args):
            if sql.startswith("SELECT has_table_privilege"):
                assert sql=="SELECT has_table_privilege(current_user,$1,$2)"
                self.checks.append(args)
                return args!=self.deny
            return True

    authorized=DB()
    asyncio.run(getattr(workspace_state,prepare)(authorized))
    assert authorized.checks==expected
    missing=DB(deny=expected[-2])
    with pytest.raises(RuntimeError,match=denial):
        asyncio.run(getattr(workspace_state,prepare)(missing))
    assert missing.checks==expected[:-1]


def test_workspace_workflow_contracts_do_not_import_chat_or_register_http_routes():
    import os
    import subprocess
    root=Path(__file__).resolve().parents[1]
    code="""
import sys
from agent_platform.workflow_providers import workspace_value_contracts, workspace_layout_contracts, shared_application_contracts
assert set(workspace_value_contracts(None)) == {'workspace_values_get', 'workspace_values_update'}
assert set(workspace_layout_contracts(None)) == {'workspace_layout_get', 'workspace_layout_update'}
assert set(shared_application_contracts(None)) == {'shared_application_get', 'shared_application_update'}
assert 'agent_platform.workspace_state' in sys.modules
assert 'agent_platform.workspace_http' not in sys.modules
assert 'agent_platform.first_party_chat' not in sys.modules
assert 'agent_platform.harness' not in sys.modules
"""
    result=subprocess.run([sys.executable,"-c",code],cwd=root,
                          env={"PATH":os.environ.get("PATH",""),"PYTHONPATH":str(root)},
                          capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stderr
