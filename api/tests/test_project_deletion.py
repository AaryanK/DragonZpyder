"""Synthetic contract and disposable PostgreSQL qualification; no live deletion."""
import asyncio
import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
import pytest
from agent_platform import workspace_http, workspace_state
from agent_platform import personal_projects as projects


def test_confirmation_endpoint_rejects_missing_and_unscoped_intent(monkeypatch):
    app=FastAPI()
    app.add_api_route("/projects/{project_id}",workspace_http.delete_project,methods=["DELETE"])
    app.add_api_route("/projects/{project_id}/deletion-preview",workspace_http.preview_project_deletion,methods=["GET"])
    project_id=uuid4();digest="a"*64;calls=[]
    async def owner(request,changing):
        if request.headers.get("x-fixture-owner")!="a":
            raise HTTPException(401)
        if changing and request.headers.get("x-fixture-csrf")!="yes":
            raise HTTPException(403)
        return "owner-a"
    @asynccontextmanager
    async def db():yield object()
    async def preview(conn,owner,pid):
        assert owner=="owner-a" and pid==project_id
        return {"id":str(pid),"preview_digest":digest,"can_delete":True}
    async def delete(conn,owner,pid,expected_digest,*,authorize):
        calls.append(expected_digest)
        await authorize()
        if expected_digest!=digest:raise HTTPException(409)
        return {"id":str(pid),"deleted":True,"conversations_preserved":True}
    monkeypatch.setattr(workspace_http,"_owner",owner);monkeypatch.setattr(workspace_state,"_projects_ready",lambda r:None)
    monkeypatch.setattr(workspace_http,"_conversation_db",db)
    monkeypatch.setattr(projects,"preview_owned_project_deletion",preview)
    monkeypatch.setattr(projects,"delete_owned_project",delete)
    client=TestClient(app);url="/projects/"+str(project_id);auth={"x-fixture-owner":"a","x-fixture-csrf":"yes"}
    assert client.delete(url,headers=auth).status_code==422
    assert client.request("DELETE",url,json={"confirm":False,"expected_digest":digest},headers=auth).status_code==422
    assert client.request("DELETE",url,json={"confirm":True,"expected_digest":digest,"unknown":"x"},headers=auth).status_code==422
    assert not calls
    assert client.get(url+"/deletion-preview",headers=auth).json()["preview_digest"]==digest
    assert client.request("DELETE",url,json={"confirm":True,"expected_digest":digest},headers={"x-fixture-owner":"a"}).status_code==403
    assert not calls
    assert client.request("DELETE",url,json={"confirm":True,"expected_digest":"b"*64},headers=auth).status_code==409
    assert client.request("DELETE",url,json={"confirm":True,"expected_digest":digest},headers=auth).json()["conversations_preserved"] is True


@pytest.mark.skipif(not os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN"),reason="disposable PostgreSQL required")
def test_pg_preview_conflicts_dependencies_and_exact_preservation():
    import asyncpg
    from agent_platform.project_planning import prepare_project_plans
    dsn=os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    if urlsplit(dsn).path!="/budget_test":
        raise RuntimeError("Refusing project deletion fixture outside disposable budget_test DB")
    schema="project_deletion_"+uuid4().hex
    pid,dependent,foreign=uuid4(),uuid4(),uuid4()
    chat_a,chat_b,chat_replacement=uuid4(),uuid4(),uuid4()
    async def run():
        db=await asyncpg.connect(dsn)
        try:
            await db.execute("CREATE SCHEMA "+schema)
            await db.execute("SET search_path TO "+schema)
            await db.execute("CREATE TABLE dz_first_party_conversations(owner_id text,id uuid,title text,PRIMARY KEY(owner_id,id))")
            await workspace_state.prepare_projects(db);await prepare_project_plans(db)
            await projects.create_owned_project(db,"a",pid,"Research")
            await projects.create_owned_project(db,"b",pid,"Research")
            await projects.create_owned_project(db,"b",foreign,"Other owner's project")
            await projects.create_owned_project(db,"a",dependent,"Dependent")
            await db.execute("INSERT INTO dz_first_party_conversations VALUES('a',$1,'Chat A'),('b',$2,'Chat B'),('a',$3,'Chat replacement')",chat_a,chat_b,chat_replacement)
            await db.execute("INSERT INTO dz_personal_project_chats VALUES('a',$1,$2),('b',$3,$2)",chat_a,pid,chat_b)
            await db.execute("INSERT INTO dz_personal_project_layouts(owner_id,project_id,revision,layout) VALUES('a',$1,1,'{}'),('b',$1,1,'{}')",pid)
            await db.execute("""INSERT INTO dz_personal_project_plans VALUES('a',$1,1,'{}'),('a',$2,1,jsonb_build_object('dependencies',jsonb_build_array($3::text))),('b',$1,1,'{}')""",pid,dependent,str(pid))
            with pytest.raises(HTTPException) as unauth:
                await projects.preview_owned_project_deletion(db,"a",foreign)
            assert unauth.value.status_code==404
            blocked=await projects.preview_owned_project_deletion(db,"a",pid)
            assert blocked["can_delete"] is False and blocked["dependent_projects"]==[{"id":str(dependent),"name":"Dependent"}]
            assert blocked["removed_plan"] and blocked["removed_layout"] and blocked["preserved_conversation_count"]==1
            with pytest.raises(HTTPException) as dep:
                await projects.delete_owned_project(db,"a",pid,blocked["preview_digest"])
            assert dep.value.status_code==409
            await db.execute("UPDATE dz_personal_project_plans SET revision=2,plan='{}' WHERE owner_id='a' AND project_id=$1",dependent)
            # An unknown cascading relation must never be deleted implicitly.
            await db.execute("""CREATE TABLE unknown_child(owner_id text,project_id uuid,
                FOREIGN KEY(owner_id,project_id) REFERENCES dz_personal_projects(owner_id,id) ON DELETE CASCADE)""")
            with pytest.raises(HTTPException) as unknown:
                await projects.preview_owned_project_deletion(db,"a",pid)
            assert unknown.value.status_code==503
            await db.execute("DROP TABLE unknown_child")
            before=await projects.preview_owned_project_deletion(db,"a",pid)
            assert before["can_delete"] and before["detached_membership_count"]==1
            other=await projects.preview_owned_project_deletion(db,"b",pid)
            assert before["preview_digest"]!=other["preview_digest"]
            # Equal membership count, different identity: stale confirmation denied.
            await db.execute("UPDATE dz_personal_project_chats SET conversation_id=$1 WHERE owner_id='a' AND project_id=$2",chat_replacement,pid)
            with pytest.raises(HTTPException) as stale:
                await projects.delete_owned_project(db,"a",pid,before["preview_digest"])
            assert stale.value.status_code==409
            current=await projects.preview_owned_project_deletion(db,"a",pid)
            with pytest.raises(HTTPException) as wrong_owner:
                await projects.delete_owned_project(db,"a",pid,other["preview_digest"])
            assert wrong_owner.value.status_code==409
            receipt=await projects.delete_owned_project(db,"a",pid,current["preview_digest"])
            assert receipt["deleted"] and receipt["conversations_preserved"] and receipt["preserved_conversation_count"]==1
            assert await db.fetchval("SELECT count(*) FROM dz_personal_projects WHERE owner_id='a' AND id=$1",pid)==0
            assert await db.fetchval("SELECT count(*) FROM dz_personal_projects WHERE owner_id='b' AND id=$1",pid)==1
            assert await db.fetchval("SELECT count(*) FROM dz_first_party_conversations")==3
            for table in ("dz_personal_project_layouts","dz_personal_project_plans","dz_personal_project_chats"):
                assert await db.fetchval(f"SELECT count(*) FROM {table} WHERE owner_id='b' AND project_id=$1",pid)==1
                assert await db.fetchval(f"SELECT count(*) FROM {table} WHERE owner_id='a' AND project_id=$1",pid)==0
        finally:
            await db.execute("SET search_path TO public")
            await db.execute("DROP SCHEMA "+schema+" CASCADE");await db.close()
    asyncio.run(run())
