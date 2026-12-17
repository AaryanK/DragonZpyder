"""Regression checks for the audio/video/attachment execution boundary."""
import asyncio
import json
import shutil
import subprocess
import sys
from uuid import uuid4

import pytest

from agent_platform import artifacts
from agent_platform.media_composition import media_program


def test_run_artifact_scope(monkeypatch):
    owner, other_owner = "owner", "other"
    run_id, other_run = uuid4(), uuid4()
    selected, generated, unrelated, upload, foreign = [uuid4() for _ in range(5)]
    rows = {
        generated: (owner, run_id, "generated", "ready"),
        unrelated: (owner, other_run, "generated", "ready"),
        upload: (owner, run_id, "upload", "ready"),
        foreign: (other_owner, run_id, "generated", "ready"),
    }

    class DB:
        async def fetchval(self, sql, actual_owner, fid, actual_run):
            assert "direction='generated'" in sql and "storage_state='ready'" in sql
            return rows.get(fid) == (actual_owner, actual_run, "generated", "ready")

    reads = []
    async def fake_get(db, *, owner, file_id):
        reads.append((owner, file_id))
        return {"id": str(file_id)}, b"data"

    monkeypatch.setattr(artifacts, "get", fake_get)
    async def resolve(fid):
        return await artifacts.get_for_run(DB(), owner=owner, file_id=fid,
                                          selected_ids={selected}, run_id=run_id)

    for fid in (selected, generated):
        assert asyncio.run(resolve(fid))[1] == b"data"
    for fid in (unrelated, upload, foreign, uuid4()):
        with pytest.raises(PermissionError):
            asyncio.run(resolve(fid))
    assert reads == [(owner, selected), (owner, generated)]


@pytest.mark.parametrize("path", ["../escape.mp4", "/tmp/escape.mp4", "."])
def test_media_paths_are_scoped(path):
    with pytest.raises(Exception):
        media_program("probe", path=path)


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg required")
def test_real_media_timeline_and_decode(tmp_path):
    def ffmpeg(*args):
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args],
                       cwd=tmp_path, check=True, capture_output=True, timeout=20)

    def execute(operation, **paths):
        completed = subprocess.run([sys.executable, "-c", media_program(operation, **paths)],
                                   cwd=tmp_path, text=True, capture_output=True, timeout=60, check=True)
        return json.loads(completed.stdout)

    ffmpeg("-f", "lavfi", "-i", "color=c=blue:s=160x120:r=12:d=1",
           "-c:v", "libx264", "video.mp4")
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=2", "long.wav")
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=1", "audio.wav")
    assert execute("probe", path="video.mp4")["streams"][0]["codec_type"] == "video"
    mismatch = execute("mux", video="video.mp4", audio="long.wav", output="bad.mp4")
    assert mismatch["status"] == "duration_mismatch"
    assert not (tmp_path / "bad.mp4").exists()
    output = execute("mux", video="video.mp4", audio="audio.wav", output="good.mp4")
    assert output["status"] == "validated" and output["decode_checked"]
    assert {s["codec_type"] for s in output["streams"]} == {"video", "audio"}
    assert output["semantic_sync_verified"] is False


def test_rejected_inference_repair_is_bounded(monkeypatch):
    from agent_platform import execution_contract
    from agent_platform.harness import bounded_inference_recovery
    monkeypatch.setattr(execution_contract, "inference_failure_code",
                        lambda exc: "INFERENCE_OUTPUT_LIMIT_REACHED")
    class Request:
        messages = []
        def override(self, **kwargs):
            result = Request()
            result.messages = kwargs["messages"]
            return result

    middleware = bounded_inference_recovery()
    calls = []
    async def handler(request):
        calls.append(request)
        if len(calls) < 3:
            raise ValueError("output limit")
        return "recovered"
    assert asyncio.run(middleware.awrap_model_call(Request(), handler)) == "recovered"
    assert len(calls) == 3
    async def fails(request):
        calls.append(request)
        raise ValueError("output limit")
    with pytest.raises(ValueError):
        asyncio.run(middleware.awrap_model_call(Request(), fails))
    assert len(calls) == 5  # Only the remaining graph-wide repair.



def test_active_context_receipts_are_pageable_and_checkpoint_unchanged():
    from langchain_core.messages import HumanMessage,ToolMessage
    from agent_platform.progress_guard import compact_active_receipts,execution_receipt_tool
    old=ToolMessage(content="old evidence "*10000, name="computer_read_file",tool_call_id="old")
    failed=ToolMessage(content="failure "*10000,name="computer_read_file",tool_call_id="failed",status="error")
    recent=ToolMessage(content="recent "*10000,name="computer_read_file",tool_call_id="recent")
    messages=[HumanMessage(content="work"),old,failed,recent]
    cache={}
    compacted=compact_active_receipts(messages,cache,trigger_chars=1000,keep_recent=1)
    assert compacted[1].tool_call_id=="old" and len(compacted[1].content)<len(old.content)
    assert compacted[2] is failed and compacted[3] is recent
    assert messages[1].content==old.content and cache["old"]==old.content
    receipt=execution_receipt_tool(cache).invoke({"tool_call_id":"old","offset":12,"limit":20})
    assert receipt["content"]==old.content[12:32] and receipt["next_offset"]==32


def test_adaptive_output_budget_never_exceeds_configured_model_cap(monkeypatch):
    from types import SimpleNamespace
    from agent_platform.harness import adaptive_output_schedule
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_INITIAL_OUTPUT_TOKENS","4096")
    request=SimpleNamespace(model=SimpleNamespace(max_tokens=16384),model_settings={})
    assert adaptive_output_schedule(request)==(4096,16384,{})
    request.model_settings={"max_tokens":8192}
    assert adaptive_output_schedule(request)==(4096,8192,{"max_tokens":8192})
    request.model_settings={"max_tokens":2048}
    assert adaptive_output_schedule(request) is None
    # A real observed tool-free turn uses the cheaper synthesis budget; an
    # explicit low request cap is never enlarged or overridden.
    request.model_settings={}
    request.tools=[]
    request.messages=[SimpleNamespace(type="human",content="Say hello")]
    assert adaptive_output_schedule(request)==(3072,16384,{})
    request.messages=[SimpleNamespace(type="human",content="Write a detailed report")]
    assert adaptive_output_schedule(request)==(8192,16384,{})
    request.model=SimpleNamespace(max_tokens=1024)
    request.model_settings={"max_tokens":2048}
    assert adaptive_output_schedule(request)[0]==1024



def test_artifact_delivery_roles_are_run_scoped(monkeypatch):
    from uuid import uuid4
    from agent_platform import artifacts
    run,fid=uuid4(),uuid4()
    updates=[]
    filename="report.docx"
    class DB:
        async def fetchrow(self,sql,owner,actual_run,actual_fid):
            return {"id":fid} if owner=="owner" and actual_run==run and actual_fid==fid else None
        async def fetchval(self,sql,owner,actual_run,actual_fid,role):
            assert "direction='generated'" in sql and role in ("final","intermediate")
            assert owner=="owner" and actual_run==run and actual_fid==fid
            updates.append(role)
            return actual_fid
    async def get(db,*,owner,file_id):
        assert owner=="owner" and file_id==fid
        # Match the real get() metadata contract, including filename.
        return {"id":str(file_id),"filename":filename},b"bytes"
    monkeypatch.setattr(artifacts,"get",get)
    def mark(role,*,owner="owner",actual_run=run):
        return asyncio.run(artifacts.mark_delivery_role(
            DB(),owner=owner,run_id=actual_run,file_id=fid,role=role))
    assert mark("final")["delivery_role"]=="final"
    assert updates==["final"]
    with pytest.raises(PermissionError):
        mark("intermediate",owner="other")
    with pytest.raises(PermissionError):
        mark("final",actual_run=uuid4())
    # The integrated authoring restriction must never be bypassed by the
    # objective-recovery delivery designation path.
    filename="_dz_review_candidate_report.docx"
    with pytest.raises(PermissionError,match="review candidate"):
        mark("final")
    assert updates==["final"]
    assert mark("intermediate")["delivery_role"]=="intermediate"
    assert updates==["final","intermediate"]


def test_continuation_requires_observed_incomplete_result(monkeypatch):
    from uuid import uuid4
    from fastapi import HTTPException
    from agent_platform import artifacts,first_party_chat
    owner="owner"
    cid,rid=uuid4(),uuid4()
    monkeypatch.setattr(artifacts,"enabled",lambda:False)
    class DB:
        def __init__(self,status,response):
            self.status,self.response=status,response
        async def fetchrow(self,sql,user,conversation,request):
            assert user==owner and conversation==cid and request==rid
            return {"status":self.status,"response":self.response,"cancel_requested":False}
    async def recover(db):
        return await first_party_chat._continuation_context(db,owner=owner,
            conversation_id=cid,previous_id=rid,selected=[])
    ids,info=asyncio.run(recover(DB("completed",{"status":"incomplete","termination_reason":"output_limit"})))
    assert ids==[] and info["previous_request_id"]==str(rid)
    for db in (DB("uncertain",None),DB("completed",{"status":"completed"})):
        with pytest.raises(HTTPException):
            asyncio.run(recover(db))



@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg required")
def test_storyboard_uses_each_narration_duration(tmp_path):
    from PIL import Image
    for i,color in enumerate(("red","blue")):
        Image.new("RGB",(160,120),color).save(tmp_path/f"scene{i}.png")
        subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-f","lavfi","-i",
                        f"sine=frequency=440:duration={i+1}",f"scene{i}.wav"],
                       cwd=tmp_path,check=True,capture_output=True,timeout=10)
    scenes=[{"image":f"scene{i}.png","audio":f"scene{i}.wav"} for i in range(2)]
    result=subprocess.run([sys.executable,"-c",media_program("storyboard",scenes=scenes,output="final.mp4")],
                          cwd=tmp_path,check=True,capture_output=True,text=True,timeout=60)
    info=json.loads(result.stdout)
    assert info["decode_checked"] and info["semantic_sync_verified"] is False
    assert info["scene_timeline"][0]["end"]==pytest.approx(1,abs=0.05)
    assert info["scene_timeline"][1]["end"]==pytest.approx(3,abs=0.05)
    assert info["duration"]==pytest.approx(3,abs=0.25)


def test_continuation_recovers_final_outputs_and_original_objective_across_turns(monkeypatch):
    from uuid import uuid4
    from agent_platform import artifacts, first_party_chat
    owner="owner"
    cid,root,previous,video,pdf,draft= [uuid4() for _ in range(6)]
    original="Create a narrated video and send the video and PDF to the specified recipient."
    monkeypatch.setattr(artifacts,"enabled",lambda:True)
    monkeypatch.setattr(artifacts,"metadata",lambda row:{"id":str(row["id"]),"filename":row["filename"]})
    class DB:
        async def fetchrow(self,sql,user,conversation,request):
            assert user==owner and conversation==cid
            responses={
                previous:{"status":"incomplete","resume_of":str(root)},
                root:{"status":"incomplete","incomplete_resume":{"root_request_id":str(root),"message":original}},
            }
            if request not in responses:
                return None
            return {"status":"completed","response":responses[request],"cancel_requested":False}
        async def fetch(self,sql,user,runs):
            assert user==owner and runs==[previous,root]
            assert "<>'intermediate'" in sql
            return [{"id":video,"filename":"final.mp4","delivery_role":"final"},
                    {"id":draft,"filename":"variant.mp4","delivery_role":"unclassified"},
                    {"id":pdf,"filename":"guide.pdf","delivery_role":"unclassified"}]
    ids,info=asyncio.run(first_party_chat._continuation_context(DB(),owner=owner,
        conversation_id=cid,previous_id=previous,selected=[]))
    assert ids==[video,pdf,draft]
    assert info["ancestor_count"]==2
    assert info["original_objective"]=={"root_request_id":str(root),"message":original}


def test_failed_external_action_cannot_be_completed_by_successful_discovery():
    from agent_platform.runtime import summarize_agent_result
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
    report=summarize_agent_result({"messages":[
        HumanMessage(content="Send the existing video."),
        ToolMessage(content="{}",tool_call_id="discovery",name="describe_mcp_action",status="success"),
        ToolMessage(content='{"status":"failed","executed":false}',tool_call_id="send",name="prepare_mcp_action"),
        AIMessage(content="Successfully completed!")]})
    assert report["status"]=="incomplete"
    assert report["termination_reason"]=="external_action_failed"
    assert "Successfully completed!" not in report["answer"]


def test_video_objective_is_not_satisfied_by_html_or_audio():
    from agent_platform.execution_contract import explicit_artifact_requirements,artifact_delivery_evidence
    req=explicit_artifact_requirements("Make a interactive animative video explaining math.")
    assert req==[{"format":"video"}]
    files=[{"filename":"lesson.html","content_type":"text/html"},
           {"filename":"speech.mp3","content_type":"audio/mpeg"},
           {"filename":"fake.mp4","content_type":"text/html"}]
    assert artifact_delivery_evidence(req,files)["missing"]==req
    files.append({"filename":"lesson.mp4","content_type":"video/mp4"})
    assert artifact_delivery_evidence(req,files)["missing"]==[]


def test_local_action_denial_diagnostics_are_bounded():
    from agent_platform.workspace_results import failure
    from agent_platform.mcp_connections import ConnectionDenied
    from agent_platform.run_telemetry import safe_tool_error_code
    from langchain_core.messages import ToolMessage
    info=failure(ConnectionDenied("private exception data"),read=True)
    assert info["error_code"]=="action_policy_denied"
    assert "private exception data" not in json.dumps(info)
    assert safe_tool_error_code(ToolMessage(content=json.dumps(info),tool_call_id="a",name="prepare_mcp_action"))=="action_policy_denied"
    assert safe_tool_error_code(ToolMessage(content='{"error_code":"private-value"}',tool_call_id="b",name="prepare_mcp_action")) is None
    assert safe_tool_error_code(ToolMessage(content=json.dumps(info),tool_call_id="c",name="read_file")) is None
    assert safe_tool_error_code(ToolMessage(content=json.dumps(info),tool_call_id="d",name="read_file",status="error"))=="action_policy_denied"


def test_exact_predispatch_recovery_does_not_clear_unrelated_action():
    from agent_platform.runtime import unresolved_action_failures
    from langchain_core.messages import AIMessage, ToolMessage
    args={"provider_id":"account","tool_name":"send_message","arguments":{"to":["one@example.com"]}}
    def call(id,arguments):
        return AIMessage(content="",tool_calls=[{"name":"prepare_mcp_action","args":arguments,"id":id}])
    failed=ToolMessage(content='{"status":"failed","executed":false}',tool_call_id="a",name="prepare_mcp_action")
    success=ToolMessage(content='{"state":"completed","executed":true,"provider_response_observed":true}',tool_call_id="b",name="prepare_mcp_action")
    history=[call("a",args),failed]
    assert not unresolved_action_failures([*history,call("b",args),success])
    changed={**args,"arguments":{"to":["two@example.com"]}}
    assert unresolved_action_failures([*history,call("b",changed),success])
    claimed=ToolMessage(content='{"status":"failed","executed":false,"action_id":"reserved"}',tool_call_id="a",name="prepare_mcp_action")
    assert unresolved_action_failures([call("a",args),claimed,call("b",args),success])
    from agent_platform.execution_contract import execution_receipt_report
    receipt=execution_receipt_report({"status":"incomplete","termination_reason":"external_action_failed",
        "objective_checks":[{"kind":"artifact","label":"video","status":"verified"}]})
    assert receipt["objective_status"]=="requirements_unconfirmed"


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg required")
def test_actual_video_decode_digest_and_audio_signal(tmp_path):
    import hashlib
    def make(name,audio):
        argv=["ffmpeg","-nostdin","-v","error","-y","-f","lavfi","-i","color=blue:s=160x120:r=12:d=1"]
        if audio:
            argv+=["-f","lavfi","-i",audio,"-shortest","-c:a","aac"]
        subprocess.run([*argv,"-c:v","libx264","-threads","1",name],
                       cwd=tmp_path,check=True,capture_output=True,timeout=15)
    def verify(name,check=True):
        return subprocess.run([sys.executable,"-c",media_program("validate",path=name,format="mp4")],
            cwd=tmp_path,capture_output=True,text=True,timeout=60,check=check)
    make("audible.mp4","sine=frequency=440:duration=1")
    data=json.loads(verify("audible.mp4").stdout)
    assert data["sha256"]==hashlib.sha256((tmp_path/"audible.mp4").read_bytes()).hexdigest()
    assert data["decode_checked"] and data["video_frames"]>=1 and data["audio_stream"] and data["audio_signal"]
    make("silent.mp4","anullsrc=r=44100:cl=mono")
    data=json.loads(verify("silent.mp4").stdout)
    assert data["audio_stream"] and not data["audio_signal"]
    make("visual.mp4",None)
    data=json.loads(verify("visual.mp4").stdout)
    assert not data["audio_stream"] and not data["audio_signal"]
    (tmp_path/"fake.mp4").write_text("<html>not a video</html>")
    assert verify("fake.mp4",check=False).returncode!=0


def test_video_objective_requires_one_matching_duration_and_sound_receipt_and_companion():
    from agent_platform.execution_contract import explicit_artifact_requirements,native_structure_evidence
    prompt="Make a interactive animative video explaining math, with spoken audio, 3-4 mins long. Also send some PDF containing further information."
    req=explicit_artifact_requirements(prompt)
    assert req==[{"format":"video"},{"format":"pdf"}]
    first={"id":"first","filename":"lesson.mp4","content_type":"video/mp4","sha256":"a"*64}
    second={"id":"second","filename":"other.mp4","content_type":"video/mp4","sha256":"b"*64}
    q={"structural_readback":True,"decode_checked":True,"sha256":first["sha256"],
       "duration_ms":195000,"audio_stream":True,"audio_signal":True}
    assert native_structure_evidence(prompt,req,[first],{"first":q})["missing"]==[]
    for patch in ({"duration_ms":120000},{"duration_ms":250000},{"audio_signal":False},
                  {"audio_stream":False},{"sha256":"c"*64},{"decode_checked":False}):
        assert native_structure_evidence(prompt,req,[first],{"first":{**q,**patch}})["missing"]
    assert native_structure_evidence(prompt,req,[first,second],
        {"first":{**q,"audio_signal":False},"second":{**q,"sha256":second["sha256"],"duration_ms":1000}})["missing"]
