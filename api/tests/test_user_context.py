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
