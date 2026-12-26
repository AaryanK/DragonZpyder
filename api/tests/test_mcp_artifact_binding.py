"""Artifact references stay scoped and outside inference."""
import asyncio
import base64
from contextlib import asynccontextmanager
import hashlib
from uuid import uuid4

import pytest

from agent_platform import artifacts
from agent_platform.mcp_artifact_binding import (
    GMAIL_ENDPOINT, MAX_ARTIFACT_WIRE_BYTES, materialize_binding, operation_input_limit,
    prepare_binding, preview_arguments, schema_preview, validate_wire_artifacts,
)

POLICY = {"provider":"googlegmail","endpoint":GMAIL_ENDPOINT,"mode":"sdk_auto","tool":"send_message"}
ARGS = {"to":["fixture@example.com"],"subject":"testing","body":"fixture"}


def test_reference_binding_authorization_and_readback(monkeypatch):
    fid, run = uuid4(), uuid4()
    data = b"x" * 314400
    meta = {"id":str(fid),"filename":"derivatives.mp4","content_type":"video/mp4",
            "sha256":hashlib.sha256(data).hexdigest(),"size":len(data)}
    @asynccontextmanager
    async def db_factory():
        yield object()
    async def require(db, *, owner, file_id, selected_ids, run_id):
        if owner!="owner" or file_id!=fid or run_id!=run:
            raise PermissionError()
    async def describe(db, *, owner, ids):
        assert owner=="owner" and ids==[fid]
        return [meta]
    async def get(db, *, owner, file_id):
        assert owner=="owner" and file_id==fid
        return meta, data
    monkeypatch.setattr(artifacts,"require_run_artifact",require)
    monkeypatch.setattr(artifacts,"describe",describe)
    monkeypatch.setattr(artifacts,"get",get)
    async def prepare(owner="owner"):
        return await prepare_binding(POLICY,ARGS,[str(fid)],owner=owner,
            run_id=run,selected_ids=(),db_factory=db_factory)
    binding=asyncio.run(prepare())
    assert "content" not in binding["files"][0]
    assert "content" not in preview_arguments(ARGS,binding)["attachments"][0]
    assert schema_preview(ARGS,binding)["attachments"][0]["content"]=="AA=="
    result=asyncio.run(materialize_binding(POLICY,ARGS,binding,owner="owner",db_factory=db_factory))
    assert base64.b64decode(result["attachments"][0]["content"])==data
    with pytest.raises(PermissionError):
        asyncio.run(prepare("other"))
    with pytest.raises(PermissionError):
        asyncio.run(materialize_binding({**POLICY,"endpoint":"https://other.example"},ARGS,binding,
                                        owner="owner",db_factory=db_factory))
    binding["files"][0]["sha256"]="0"*64
    with pytest.raises(PermissionError):
        asyncio.run(materialize_binding(POLICY,ARGS,binding,owner="owner",db_factory=db_factory))


def test_large_transport_only_reviewed_attachment_destination():
    args={**ARGS,"attachments":[{"filename":"fixture.mp4","mimeType":"video/mp4",
                                 "content":base64.b64encode(b"x"*314400).decode()}]}
    op={"op":"invoke","artifact_bound":True,"name":"send_message","arguments":args,
        "grant":{"url":GMAIL_ENDPOINT,"sdk_mode":"sdk_auto","capabilities":["send_message"]}}
    assert operation_input_limit(op)==MAX_ARTIFACT_WIRE_BYTES
    assert operation_input_limit({"op":"invoke","arguments":args})==128000
    for patch in ({"name":"other"},{"audience":"app"},{"artifact_bound":False},{"op":"discover"},
                  {"grant":{**op["grant"],"url":"https://unreviewed.example"}}):
        with pytest.raises((ValueError,PermissionError)):
            operation_input_limit({**op,**patch})
    with pytest.raises(ValueError):
        validate_wire_artifacts(GMAIL_ENDPOINT,"send_message",{**args,"draftId":"draft"})
    with pytest.raises(ValueError):
        validate_wire_artifacts(GMAIL_ENDPOINT,"send_message",{**args,"body":"x"*17000})


def test_provider_neutral_exact_path_and_content_scope(monkeypatch):
    from agent_platform.mcp_artifact_binding import prepare_schema_binding,wire_binding
    fid, run=uuid4(),uuid4()
    data=b"large content\n"*20000
    meta={"id":str(fid),"filename":"fixture.txt","content_type":"text/plain",
          "size":len(data),"sha256":hashlib.sha256(data).hexdigest()}
    @asynccontextmanager
    async def db_factory():
        yield object()
    async def require(db,**kw):
        if kw["owner"]!="owner" or kw["run_id"]!=run or kw["file_id"]!=fid:
            raise PermissionError()
    async def describe(db,**kw):
        return [meta]
    async def get(db,**kw):
        assert kw["owner"]=="owner" and kw["file_id"]==fid
        return meta,data
    monkeypatch.setattr(artifacts,"require_run_artifact",require)
    monkeypatch.setattr(artifacts,"describe",describe)
    monkeypatch.setattr(artifacts,"get",get)
    policy={"provider":"fixture","endpoint":"https://files.example/mcp","mode":"sdk_auto","tool":"upload"}
    args={"target":"folder","files":[{"content":None}]}
    specs=[{"file_id":str(fid),"path":["files",0,"content"],"encoding":"utf8"}]
    async def prep(owner="owner",refs=specs):
        return await prepare_schema_binding(policy,args,refs,owner=owner,run_id=run,
            selected_ids=(),db_factory=db_factory)
    binding=asyncio.run(prep())
    assert args["files"][0]["content"] is None
    assert preview_arguments(args,binding)["files"][0]["content"]["sha256"]==meta["sha256"]
    result=asyncio.run(materialize_binding(policy,args,binding,owner="owner",db_factory=db_factory))
    assert result["files"][0]["content"]==data.decode()
    op={"op":"invoke","artifact_bound":wire_binding(binding),"name":"upload","arguments":result,
        "grant":{"url":policy["endpoint"],"sdk_mode":"sdk_auto","capabilities":["upload"]}}
    assert operation_input_limit(op)==MAX_ARTIFACT_WIRE_BYTES
    with pytest.raises(PermissionError):
        asyncio.run(prep(owner="other"))
    with pytest.raises(ValueError):
        asyncio.run(prep(refs=specs+specs))
    with pytest.raises(ValueError):
        operation_input_limit({**op,"arguments":{**result,"target":"x"*17000}})
    with pytest.raises(PermissionError):
        operation_input_limit({**op,"audience":"app"})


def test_google_provider_form_binding_keeps_exact_artifact_scope():
    from agent_platform.mcp_artifact_binding import adapter_for_policy, schema_binding_allowed
    from agent_platform.google_workspace_mcp import ISSUER
    policy={**POLICY,"issuer":ISSUER,"interactive_form":True,"provider_driven_form":True}
    assert adapter_for_policy(policy)=="gmail_attachment_v1"
    assert schema_binding_allowed(policy)
    alias="c"+"a"*30
    args={**ARGS,"attachments":[{"filename":"lesson.mp4","mimeType":"video/mp4",
                                  "content":base64.b64encode(b"x"*3900000).decode()}]}
    op={"op":"interactive","name":"send_message","artifact_bound":True,"answers":None,
        "grant":{"url":GMAIL_ENDPOINT,"provider_id":alias,"sdk_mode":"sdk_auto","capabilities":["send_message"]},
        "payload":{"policy":policy,"connection_id":alias,"arguments":args}}
    assert operation_input_limit(op)==MAX_ARTIFACT_WIRE_BYTES
    for changed in (
        {"policy":{**policy,"provider_driven_form":False}},
        {"policy":{**policy,"provider_read":True}},
        {"policy":{**policy,"issuer":"https://unreviewed.example"}},
        {"policy":{**policy,"app_view":{ "tool":"send_message" }}},
        {"connection_id":"c"+"b"*30},
        {"artifact_binding":{"files":[]}},
    ):
        with pytest.raises(PermissionError):
            operation_input_limit({**op,"payload":{**op["payload"],**changed}})
    for bad in ({"audience":"app"},{"name":"other"},
                {"grant":{**op["grant"],"capabilities":["send_message","other"]}}):
        with pytest.raises(PermissionError):
            operation_input_limit({**op,**bad})
    generic={**op,"artifact_bound":[{"path":["attachments",0,"content"],"encoding":"base64"}]}
    assert operation_input_limit(generic)==MAX_ARTIFACT_WIRE_BYTES


def test_sent_readback_checks_identity_recipients_and_attachment_metadata():
    from agent_platform.workspace_results import gmail_sent_metadata
    args={**ARGS,"attachments":[{"filename":"lesson.mp4","mimeType":"video/mp4","content":"AA=="}]}
    sent={"structuredContent":{"id":"message-123"}}
    message={"id":"message-123","labelIds":["SENT"],"subject":ARGS["subject"],
             "toRecipients":ARGS["to"],"attachments":[{"filename":"lesson.mp4","mimeType":"video/mp4"}]}
    assert gmail_sent_metadata(sent,{"structuredContent":message},args)
    for patch in ({"id":"other"},{"labelIds":["DRAFT"]},{"toRecipients":["other@example.com"]},
                  {"attachments":[]},{"subject":"wrong"}):
        assert not gmail_sent_metadata(sent,{"structuredContent":{**message,**patch}},args)
    assert not gmail_sent_metadata(sent,{},args)


def test_sent_readback_is_read_only_and_never_replays_send(monkeypatch):
    from types import SimpleNamespace
    from agent_platform import mcp_actions
    from agent_platform.google_workspace_mcp import ISSUER
    alias="c"+"a"*30
    payload={"policy":{**POLICY,"issuer":ISSUER},"connection_id":alias,"artifact_binding":{"files":[{}]}}
    args={**ARGS,"attachments":[{"filename":"lesson.mp4","mimeType":"video/mp4","content":"AA=="}]}
    sent={"structuredContent":{"id":"message-123"}}
    calls=[]
    async def grant(**kw):
        assert kw["capability"]=="get_message" and kw["alias"]==alias
        return SimpleNamespace(url=GMAIL_ENDPOINT,capability_ids=frozenset({"get_message"}))
    async def discover(*a,**kw):
        return [object()]
    async def invoke(**kw):
        calls.append(kw["capability_id"])
        assert kw["arguments"]=={"messageId":"message-123","messageFormat":"PLAIN_TEXT"}
        return SimpleNamespace(result={"structuredContent":{"id":"message-123","labelIds":["SENT"],
            "subject":ARGS["subject"],"toRecipients":ARGS["to"],"attachments":[{"filename":"lesson.mp4","mimeType":"video/mp4"}]}})
    async def authorize():
        return None
    monkeypatch.setattr(mcp_actions,"discover_granted_mcp_tools",discover)
    monkeypatch.setattr(mcp_actions,"invoke_granted_mcp_tool",invoke)
    monkeypatch.setattr(mcp_actions,"input_schema",lambda _: {})
    manager=SimpleNamespace(grant=grant)
    async def verify():
        return await mcp_actions._verify_sent_attachment_metadata(manager,owner="owner",payload=payload,
            sent=sent,arguments=args,authorize=authorize)
    result=asyncio.run(verify())
    assert result["status"]=="sent_metadata_verified" and result["attachment_count"]==1
    assert not result["attachment_bytes_verified"] and not result["recipient_delivery_verified"]
    assert calls==["get_message"]
    async def denied(**kw):
        raise PermissionError()
    manager.grant=denied
    result=asyncio.run(verify())
    assert result["status"]=="unconfirmed" and calls==["get_message"]


def test_plain_sent_readback_is_exact_and_no_resend(monkeypatch):
    from types import SimpleNamespace
    from agent_platform import mcp_actions
    from agent_platform.google_workspace_mcp import ISSUER
    payload={"policy":{**POLICY,"issuer":ISSUER},"connection_id":"c"+"b"*30}
    args=dict(ARGS)
    sent={"structuredContent":{"id":"ordinary-send-fixture"}}
    calls=[]
    async def grant(**kw):
        assert kw["capability"]=="get_message" and kw["alias"]==payload["connection_id"] and kw["owner"]=="fixture"
        return SimpleNamespace(url=GMAIL_ENDPOINT,capability_ids=frozenset({"get_message"}))
    async def invoke(**kw):
        calls.append(kw["capability_id"])
        assert kw["arguments"]=={"messageId":"ordinary-send-fixture","messageFormat":"PLAIN_TEXT"}
        return SimpleNamespace(result={"structuredContent":{"id":"ordinary-send-fixture","labelIds":["SENT"],"subject":ARGS["subject"],"toRecipients":ARGS["to"]}})
    async def auth():pass
    async def discover(*a,**kw):return [object()]
    monkeypatch.setattr(mcp_actions,"discover_granted_mcp_tools",discover)
    monkeypatch.setattr(mcp_actions,"invoke_granted_mcp_tool",invoke)
    monkeypatch.setattr(mcp_actions,"input_schema",lambda _: {})
    async def exercise():
        result=await mcp_actions._verify_sent_attachment_metadata(SimpleNamespace(grant=grant),owner="fixture",payload=payload,sent=sent,arguments=args,authorize=auth)
        assert result["status"]=="sent_metadata_verified" and result["attachment_count"]==0
        assert not result["recipient_delivery_verified"] and not result["attachment_bytes_verified"]
        assert calls==["get_message"]
        result=await mcp_actions._verify_sent_attachment_metadata(SimpleNamespace(grant=grant),owner="fixture",payload=payload,sent={},arguments=args,authorize=auth)
        assert result["status"]=="unconfirmed" and calls==["get_message"]
    asyncio.run(exercise())
