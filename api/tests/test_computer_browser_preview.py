import asyncio
import base64
import hashlib
import struct
import zlib
from contextlib import asynccontextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from agent_platform import computer_browser_preview as preview


def png_fixture():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind+data))
    width,height=preview.WIDTH,preview.HEIGHT
    pixels=(b"\0"+b"\xff\0\0"*width)*height
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(pixels))+chunk(b"IEND",b"")


def test_fixed_preview_program_and_receipt():
    source=b'<script>host_attack()</script><iframe src="file:///secret"></iframe>'
    code=preview.preview_program(source)
    assert "host_attack" not in code and "file:///secret" not in code
    for token in ("java_script_enabled=False", "offline=True", 'service_workers="block"', "route.abort()", "default-src 'none'", "full_page=False"):
        assert token in code
    compile(code,"fixture","exec")
    png=png_fixture()
    receipt={"ok":True,"exit_code":0,"stdout":base64.b64encode(png).decode()}
    assert preview.verified_preview(receipt)==(png,hashlib.sha256(png).hexdigest())
    for invalid in ({**receipt,"exit_code":1},{**receipt,"stdout_truncated":True},{**receipt,"timed_out":True},{**receipt,"stdout":base64.b64encode(png[:-1]).decode()}):
        with pytest.raises(ValueError):
            preview.verified_preview(invalid)


@pytest.mark.parametrize("case",["success","wrong_owner","stale","unconfirmed_cleanup","bad_png","input_invalid"])
def test_owner_preview_path(monkeypatch,case):
    from agent_platform import computer_http, artifacts, computer, computer_admission, computer_run
    owner="test-owner"
    source=b"<h1>Fixture</h1>"
    fid=uuid4()
    digest=hashlib.sha256(source).hexdigest()
    png=png_fixture()
    calls=[]
    written={}
    @asynccontextmanager
    async def db():
        yield object()
    async def auth(request,*,changing):
        assert changing is True
        return owner
    async def status():
        return {"computer_enabled":True}
    async def get(db,*,owner,file_id):
        assert owner=="test-owner"
        if file_id==fid:
            if case=="wrong_owner":raise HTTPException(404,"Artifact not found")
            return {"id":str(fid),"sha256":digest,"filename":"fixture.html","content_type":"text/plain" if case=="input_invalid" else "text/html"},source
        return written[file_id]
    async def put(db,*,owner,name,mime,data,direction,run_id,artifact_id):
        assert owner=="test-owner" and direction=="generated" and mime=="image/png" and data==png
        calls.append("publish")
        written[artifact_id]=({"id":str(artifact_id),"filename":name,"sha256":hashlib.sha256(data).hexdigest(),"content_type":mime,"size":len(data)},data)
    class Admission:
        def __init__(self,db,*,scope,run_id,policy):
            assert scope.principal_id==owner and scope.client_session_id==str(run_id)
    class Run:
        def __init__(self,transport,grant,*,admission,authorize,direct_process):
            assert grant.max_calls==1 and grant.deadline_seconds==120 and direct_process
            self.authorize=authorize
        async def execute(self,tool,args):
            await self.authorize()
            assert tool=="python.exec" and args["timeout_seconds"]==30
            calls.append("execute")
            return {"ok":True,"exit_code":0,"stdout":base64.b64encode(b"bad" if case=="bad_png" else png).decode()}
        async def close(self):
            calls.append("cleanup")
            return case!="unconfirmed_cleanup"
    monkeypatch.setattr(computer_http,"_owner",auth)
    monkeypatch.setattr(computer_http,"_conversation_db",db)
    monkeypatch.setattr(computer_http,"status",status)
    monkeypatch.setattr(artifacts,"get",get)
    monkeypatch.setattr(artifacts,"put",put)
    monkeypatch.setattr(computer.ScopedComputerTransport,"from_environment",classmethod(lambda cls:SimpleNamespace(personal_files=True,backend="namespace:"+"a"*32)))
    monkeypatch.setattr(computer_admission.ComputerAdmissionPolicy,"from_environment",classmethod(lambda cls:object()))
    monkeypatch.setattr(computer_admission,"ComputerAdmission",Admission)
    monkeypatch.setattr(computer_run,"ComputerRun",Run)
    payload=computer_http.ComputerBrowserPreviewInput(command_id=uuid4(),artifact_id=fid,expected_sha256="a"*64 if case=="stale" else digest)
    if case in {"wrong_owner","stale","input_invalid"}:
        with pytest.raises(HTTPException) as exc:
            asyncio.run(computer_http.computer_browser_preview(payload,SimpleNamespace()))
        assert exc.value.status_code=={"wrong_owner":404,"stale":409,"input_invalid":422}[case]
        assert not calls
        return
    result=asyncio.run(computer_http.computer_browser_preview(payload,SimpleNamespace()))
    if case=="success":
        assert calls==["execute","cleanup","publish"]
        assert result["outcome"]=="rendered" and result["render_mode"]=="static_offline" and result["javascript_enabled"] is False
    else:
        assert calls==["execute","cleanup"] and "artifact" not in result
        assert result["outcome"]==("render_failed" if case=="bad_png" else "execution_unconfirmed")


@pytest.mark.parametrize(("outcome","expected","cleanup"),[
    ("returned",None,True),
    ("admission","duplicate_or_capacity_rejected",True),
    ("execution","execution_unconfirmed",True),
    ("cleanup",None,False),
])
def test_explicit_computer_dispatch_settles_once(outcome,expected,cleanup):
    from agent_platform.computer_http import _execute_explicit_run
    from agent_platform.computer_run import ComputerAdmissionDenied
    calls=[]
    class Run:
        async def execute(self, operation, args):
            calls.append((operation,args))
            if outcome=="admission":
                raise ComputerAdmissionDenied("owner_concurrency_exhausted")
            if outcome=="execution":
                raise RuntimeError("not a verified result")
            return {"ok":True}
        async def close(self):
            calls.append("cleanup")
            if outcome=="cleanup":
                raise RuntimeError("unknown cleanup")
            return True
    result,failure,settled=asyncio.run(_execute_explicit_run(Run(),"terminal.exec",{"command":"fixture"}))
    assert failure==expected and settled is cleanup
    assert result==({"ok":True} if outcome in {"returned","cleanup"} else None)
    assert calls==[("terminal.exec",{"command":"fixture"}),"cleanup"]


def test_explicit_computer_dispatch_cancellation_still_closes():
    from agent_platform.computer_http import _execute_explicit_run
    calls=[]
    class Run:
        async def execute(self, operation, args):
            calls.append("execute")
            raise asyncio.CancelledError
        async def close(self):
            calls.append("cleanup")
            return True
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(_execute_explicit_run(Run(),"terminal.exec",{}))
    assert calls==["execute","cleanup"]
