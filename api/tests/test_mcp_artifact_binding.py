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
