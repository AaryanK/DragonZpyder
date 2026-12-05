"""Bounded resource snapshots, exact watch identity and notification filtering."""
import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace,ModuleType
from unittest.mock import AsyncMock
from uuid import uuid4
import sys

import pytest
from agent_platform import mcp_resource_watches as watches
from agent_platform import mcp_host as host
from agent_platform import mcp_broker as broker


URI="catalog://manual"


def grant():
    return broker.McpGrant("example","https://example.com/mcp",frozenset({"example.com"}),
        {},frozenset(),host.MODERN,"resource",URI)


def content(text,uri=URI):
    return {"contents":[{"uri":uri,"text":text}]}


def mock_client(monkeypatch,values,notifications=(),honored=True):
    class ResourceUpdated:
        def __init__(self,uri):self.uri=uri
    module=ModuleType("mcp.client.subscriptions")
    module.ResourceUpdated=ResourceUpdated
    monkeypatch.setitem(sys.modules,"mcp.client.subscriptions",module)
    class Sub:
        def __init__(self):
            self.honored=SimpleNamespace(resource_subscriptions=[URI] if honored else [])
        async def __aiter__(self):
            for uri in notifications:yield ResourceUpdated(uri)
    class Client:
        protocol_version="2026-07-28"
        server_capabilities={"resources":{"subscribe":True}}
        read_resource=AsyncMock(side_effect=values)
        @asynccontextmanager
        async def listen(self,*,resource_subscriptions):
            assert resource_subscriptions==[URI]
            yield Sub()
    c=Client()
    @asynccontextmanager
    async def connect(g):
        assert g==grant()
        yield c
    monkeypatch.setattr(host,"open_sdk_client",connect)
    return c


def test_poll_and_notification_refetch_are_snapshot_based(monkeypatch):
    c=mock_client(monkeypatch,[content("old")])
    baseline=asyncio.run(watches.observe(grant(),"poll"))
    assert len(baseline)==64 and baseline!="old"
    c=mock_client(monkeypatch,[content("old"),content("new")],["catalog://other",URI])
    changed=asyncio.run(watches.observe(grant(),"listen",baseline))
    assert changed!=baseline
    assert c.read_resource.await_count==2
    assert all(call.args==(URI,) for call in c.read_resource.await_args_list)


def test_reconnect_refetch_does_not_need_notification(monkeypatch):
    c=mock_client(monkeypatch,[content("new")])
    assert asyncio.run(watches.observe(grant(),"listen","0"*64))!="0"*64
    assert c.read_resource.await_count==1


def test_unhonored_and_wrong_resource_fail_closed(monkeypatch):
    c=mock_client(monkeypatch,[content("old")],honored=False)
    with pytest.raises(host.McpHostUnavailable):
        asyncio.run(watches.observe(grant(),"listen"))
    c.read_resource.assert_not_awaited()
    mock_client(monkeypatch,[content("wrong","catalog://other")])
    with pytest.raises(host.McpHostUnavailable):
        asyncio.run(watches.observe(grant(),"poll"))


def test_watch_source_requires_exact_owned_id(monkeypatch):
    monkeypatch.setattr(watches,"require_ready",lambda:None)
    sid=uuid4()
    filters=[{"field":"watch_id","op":"eq","value":str(sid)}]
    db=SimpleNamespace(fetchrow=AsyncMock(return_value={"id":sid}))
    assert asyncio.run(watches.validate_watch(db,"owner",filters))==sid
    assert db.fetchrow.await_args.args[1:]==(sid,"owner")
    for bad in ([],filters*2,[{**filters[0],"op":"ne"}]):
        with pytest.raises(ValueError):
            asyncio.run(watches.validate_watch(db,"owner",bad))
    db.fetchrow.return_value=None
    with pytest.raises(ValueError):
        asyncio.run(watches.validate_watch(db,"other",filters))
