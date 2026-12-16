import sys
from pathlib import Path

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform.fish_realtime_protocol import AsrTurns, TtsInput, asr_config, asr_audio


def test_streaming_asr_only_final_user_turn_is_dispatch_candidate():
    state=AsrTurns()
    def send(seq,kind,**kw):
        return state.accept({"seq":seq,"type":kind,**kw})
    assert send(0,"session_started",config={"model":"transcribe-stream-2"})=={"kind":"ready"}
    assert send(1,"draft",turn_index=0,text="send")["kind"]=="draft"
    assert send(2,"eager_end_of_turn",turn_index=0,text="send it")["kind"]=="preview"
    assert send(3,"turn_resumed",turn_index=0)["kind"]=="resume"
    assert send(4,"draft",turn_index=0,text="don't send it")["text"]=="don't send it"
    assert send(5,"committed",turn_index=0,text="don't send it",user_turn=True,degraded=False)=={"kind":"final","turn":0,"text":"don't send it"}
    assert send(6,"committed",turn_index=0,text="don't send it",user_turn=True,degraded=False) is None
    assert send(7,"user_backchannel",turn_index=1)["kind"]=="backchannel"
    assert send(8,"committed",turn_index=1,text="yeah",user_turn=False,degraded=False)["kind"]=="ignored"
    assert send(9,"committed",turn_index=2,text="unclear",user_turn=True,degraded=True)["kind"]=="ignored"
    assert send(10,"session_done")=={"kind":"closed"}
    assert send(11,"committed",turn_index=3,text="late",user_turn=True,degraded=False) is None


def test_streaming_asr_rejects_default_model_and_bounds_audio():
    assert asr_config()["language_hints"]==[]
    assert asr_audio(bytes(640))["data"]==bytes(640)
    with pytest.raises(ValueError):asr_audio(bytes(1282))
    with pytest.raises(ValueError):asr_audio(bytes(641))
    state=AsrTurns()
    with pytest.raises(ValueError):
        state.accept({"type":"session_started","seq":0,"config":{"model":"transcribe-stream-1"}})
    assert state.closed


def test_tts_incremental_frames_and_utf8_budget():
    stream=TtsInput("test-voice")
    assert stream.start()["request"]["text"]==""
    assert stream.text("नमस्ते ")=={"event":"text","text":"नमस्ते "}
    assert stream.text("hello.")["text"]=="hello."
    assert stream.flush()=={"event":"flush"}
    with pytest.raises(ValueError):stream.text("न"*4000)
    assert stream.stop()=={"event":"stop"}
    with pytest.raises(ValueError):stream.text("late")
