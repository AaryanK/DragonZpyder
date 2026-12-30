"""No model or external database; verify context projection and scope boundaries."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import sys
from unittest.mock import AsyncMock
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform.user_context import UserContext, user_context_tools

def test_lazy_profile_and_revocation():
    async def run():
        auth=AsyncMock()
        db=AsyncMock()
        db.fetchrow.return_value={"display_name":"Test","email":"secret@example.com"}
        @asynccontextmanager
        async def factory():
            yield db
        ctx=UserContext(owner="a",authorize=auth,identity_db=factory,conversation_db=factory)
        assert db.fetchrow.await_count==0
        assert await ctx.get("profile")=={"display_name":"Test","source":"account_profile"}
        assert db.fetchrow.await_args.args[1]=="a"
        auth.side_effect=PermissionError("revoked")
        with pytest.raises(PermissionError):
            await ctx.get("profile")
        assert db.fetchrow.await_count==1
    asyncio.run(run())

def test_apps_projection_and_unavailable():
    async def run():
        app=AsyncMock()
        app.list_connections.return_value=[{"provider_id":"test","status":"active","connection_id":"a","label":"secret","access_token":"secret"},
                                           {"provider_id":"other","status":"revoked","connection_id":"b"}]
        ctx=UserContext(owner="owner",authorize=AsyncMock(),identity_db=None,conversation_db=None,
                        connections=app,selected_connections=("a","b"))
        result=await ctx.get("apps")
        assert result["apps"]==[{"provider":"test","connected":True,"selected_for_run":True},
                                {"provider":"other","connected":False,"selected_for_run":False}]
        app.list_connections.assert_awaited_once_with("owner")
        app.list_connections.side_effect=RuntimeError("private")
        assert await ctx.get("apps")=={"status":"unavailable","apps":[]}
    asyncio.run(run())

def test_native_title_search_uses_owner_and_bounds():
    async def run():
        db=AsyncMock()
        db.fetch.return_value=[{"id":"c","title":"Lab report","updated_at":datetime.now(timezone.utc)}]
        @asynccontextmanager
        async def factory():
            yield db
        ctx=UserContext(owner="owner",authorize=AsyncMock(),identity_db=None,conversation_db=factory)
        result=await ctx.search_chats("Lab",2)
        assert result["matches"][0]["title"]=="Lab report"
        sql,owner,query,limit=db.fetch.await_args.args
        assert "owner_id=$1" in sql and (owner,query,limit)==("owner","Lab",2)
        with pytest.raises(ValueError):
            await ctx.search_chats("",2)
        with pytest.raises(ValueError):
            await ctx.search_chats("Lab",21)
        assert db.fetch.await_count==1
    asyncio.run(run())

def test_tool_schema_has_no_principal_or_credentials():
    ctx=UserContext(owner="hidden",authorize=AsyncMock(),identity_db=None,conversation_db=None)
    tools=user_context_tools(ctx)
    assert {t.name for t in tools}=={"user_context_get","user_chats_search"}
    for t in tools:
        assert not ({"owner","user_id","token","session"} & set(t.args))


def test_current_conversation_rename_is_owner_bound_and_rechecks_authority():
    from uuid import uuid4
    from fastapi import HTTPException
    from agent_platform.user_context import rename_conversation
    async def run():
        cid=uuid4()
        auth=AsyncMock()
        db=AsyncMock()
        db.fetchrow.return_value={"id":cid,"title":"Paycheck Totals"}
        @asynccontextmanager
        async def factory():
            yield db
        ctx=UserContext(owner="owner-a",authorize=auth,identity_db=None,conversation_db=factory,conversation_id=str(cid))
        rename=next(t for t in user_context_tools(ctx) if t.name=="user_chat_rename")
        assert set(rename.args)=={"title"}
        assert await rename.ainvoke({"title":" Paycheck Totals "})=={"id":str(cid),"title":"Paycheck Totals"}
        sql,*args=db.fetchrow.await_args.args
        assert "WHERE id=$1 AND owner_id=$2" in sql and args==[cid,"owner-a","Paycheck Totals"]
        with pytest.raises(HTTPException):
            await rename.ainvoke({"title":"bad\nname"})
        assert db.fetchrow.await_count==1
        db.fetchrow.return_value=None
        with pytest.raises(HTTPException) as exc:
            await rename_conversation(db,owner="other",conversation_id=cid,title="No access")
        assert exc.value.status_code==404
        auth.side_effect=PermissionError("revoked")
        with pytest.raises(PermissionError):
            await rename.ainvoke({"title":"Not authorized"})
        assert db.fetchrow.await_count==2
    asyncio.run(run())

def test_navigation_links_are_web_only_owner_scoped_and_revocation_checked():
    from uuid import uuid4
    async def run():
        cid, mid = uuid4(), uuid4()
        auth=AsyncMock()
        db=AsyncMock()
        db.fetch.return_value=[{"id":cid,"title":"Exact conversation","updated_at":datetime.now(timezone.utc)}]
        @asynccontextmanager
        async def factory():
            yield db
        context=UserContext(owner="owner",authorize=auth,identity_db=None,conversation_db=factory,surface_name="web")
        result=await context.search_chats("Exact",3)
        assert result["matches"][0]["web_link"]==f"/app?conversation={cid}"
        assert context._web_history_link(cid,mid)=={"web_link":f"/app?conversation={cid}&message={mid}"}
        assert context._web_history_link("javascript:alert(1)")=={}
        assert auth.await_count==2
        from dataclasses import replace
        context=replace(context,surface_name="android")
        assert "web_link" not in (await context.search_chats("Exact",3))["matches"][0]
        auth.side_effect=[None, PermissionError("revoked")]
        with pytest.raises(PermissionError):
            await context.search_chats("Exact",3)
    asyncio.run(run())


def test_native_context_causal_validation_and_availability_are_redacted(monkeypatch):
    from agent_platform.run_telemetry import RunTelemetry
    from agent_platform.inference_telemetry import operation_context
    from agent_platform.request_trace import NativeArgumentError
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    async def run():
        telemetry=RunTelemetry()
        ctx=UserContext(owner="private-owner",authorize=AsyncMock(),identity_db=None,conversation_db=None,telemetry=telemetry)
        token=operation_context.set("a"*32)
        secret="PRIVATE QUERY CONTENT never retained"
        try:
            with pytest.raises(NativeArgumentError):
                await ctx.search_history(secret*30,3)
            with pytest.raises(NativeArgumentError):
                await ctx.search_history(secret,6)
            assert await ctx.search_history(secret,3)=={"status":"unavailable","matches":[]}
            with pytest.raises(NativeArgumentError):
                await ctx.search_chats(secret,21)
            assert await ctx.get("appearance")=={"status":"unavailable"}
            with pytest.raises(NativeArgumentError):
                await ctx.get("private-section")
        finally:
            operation_context.reset(token)
        rows=telemetry.trace.rows()
        errors=[r for r in rows if r["stage"]=="native_input_validation"]
        assert [(r["reason_code"],r["metadata"]["validation_field"],r["metadata"]["validation_rule"]) for r in errors]==[
            ("native_history_query_invalid","query","too_long"),
            ("native_history_limit_invalid","limit","out_of_range"),
            ("native_chat_limit_invalid","limit","out_of_range"),
            ("native_context_section_invalid","section","unsupported")]
        assert all(r["operation_id"]=="a"*32 and r["effect_certainty"]=="not_dispatched" for r in errors)
        assert any(r["stage"]=="history_retrieval" and r["reason_code"]=="native_history_not_ready" for r in rows)
        assert any(r["stage"]=="native_context_read" and r["metadata"].get("context_section")=="appearance" for r in rows)
        boundaries=telemetry.snapshot(status="incomplete")["boundary_events"]
        assert boundaries[0]["validation_rule"]=="too_long"
        assert secret not in str(rows)+str(boundaries) and "private-owner" not in str(rows)+str(boundaries) and "private-section" not in str(rows)+str(boundaries)
    asyncio.run(run())


def test_pydantic_native_schema_error_has_reviewed_field_not_input(monkeypatch):
    from pydantic import BaseModel, ConfigDict, ValidationError
    from agent_platform.run_telemetry import RunTelemetry
    from agent_platform.inference_telemetry import operation_context
    from uuid import uuid4
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    class Search(BaseModel):
        model_config=ConfigDict(extra="forbid",strict=True)
        query:str
        limit:int
    telemetry=RunTelemetry()
    token=operation_context.set("b"*32)
    try:
        rid=uuid4()
        telemetry.on_tool_start({"name":"user_history_search"},"PRIVATE INPUT",run_id=rid)
        with pytest.raises(ValidationError) as error:
            Search.model_validate({"query":"PRIVATE INPUT","limit":"PRIVATE LIMIT"})
        telemetry.on_tool_error(error.value,run_id=rid)
        rid=uuid4()
        telemetry.on_tool_start({"name":"user_history_search"},"PRIVATE INPUT",run_id=rid)
        with pytest.raises(ValidationError) as error:
            Search.model_validate({"query":"PRIVATE INPUT","limit":2,"SECRET DYNAMIC FIELD":"PRIVATE VALUE"})
        telemetry.on_tool_error(error.value,run_id=rid)
    finally:
        operation_context.reset(token)
    rows=[r for r in telemetry.trace.rows() if r["stage"]=="native_input_validation"]
    assert [(r["metadata"]["validation_field"],r["metadata"]["validation_rule"]) for r in rows]==[("limit","wrong_type"),("unknown","extra_field")]
    assert all(r["reason_code"]=="native_tool_schema_invalid" and r["effect_certainty"]=="not_dispatched" for r in rows)
    assert "PRIVATE" not in str(telemetry.trace.rows()) and "SECRET DYNAMIC FIELD" not in str(telemetry.trace.rows())


def test_selected_context_and_shared_tools_construct_only_visible_schemas(monkeypatch):
    from uuid import uuid4
    from langchain_core import tools as lc_tools
    from agent_platform.workspace_state import shared_application_tools

    ctx=UserContext(owner="owner",authorize=AsyncMock(),identity_db=None,conversation_db=None,
                    conversation_id=str(uuid4()),history_reader=AsyncMock(),memory_recall_ready=True)
    full=user_context_tools(ctx)
    shared=shared_application_tools(owner="owner",db_factory=None,authorize=ctx.authorize)
    constructed=[]
    original=lc_tools.tool
    def tracked(*args,**kwargs):
        constructed.append(args[0] if isinstance(args[0],str) else args[0].__name__)
        return original(*args,**kwargs)
    monkeypatch.setattr(lc_tools,"tool",tracked)

    def signature(t):
        return (t.name,t.description,t.args_schema.model_json_schema(),t.metadata,
                t.handle_tool_error,t.handle_validation_error)
    names={"user_chats_search","user_history_search"}
    selected=user_context_tools(ctx,names=names)
    assert constructed==["user_chats_search","user_history_search"]
    assert list(map(signature,selected))==[signature(t) for t in full if t.name in names]
    constructed.clear()
    assert user_context_tools(ctx,names=set())==[] and constructed==[]
    from dataclasses import replace
    assert user_context_tools(replace(ctx,memory_recall_ready=False),names={"user_history_search"})==[] and constructed==[]
    for durable in (False,True):
        constructed.clear()
        selected=shared_application_tools(owner="owner",db_factory=None,authorize=ctx.authorize,durable=durable,read_only=True)
        expected=[t for t in shared if t.name!="shared_application_update" and (not durable or t.name!="shared_applications_list")]
        assert list(map(signature,selected))==list(map(signature,expected))
        assert sorted(constructed)==sorted(t.name for t in expected)
    ctx.authorize.assert_not_awaited()
