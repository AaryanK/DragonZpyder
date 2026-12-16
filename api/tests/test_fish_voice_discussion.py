import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform.fish_voice_discussion import (
    DiscussionSpeech, SpokenPhrases, discussion_request, generate, enabled,
)
from agent_platform.inference_telemetry import origin_context, modality_context


@pytest.fixture
def admission(monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","test")
    monkeypatch.setenv("DRAGONZPYDER_FISH_DISCUSSION_EVALUATION","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_USE_GATEWAY","1")


def test_discussion_routing_is_explicit():
    assert discussion_request("While you're working, explain Fourier transforms.")=="Fourier transforms."
    assert discussion_request("Send the email") is None
    assert discussion_request("Explain without tools") is None


def test_multilingual_phrase_boundaries():
    p=SpokenPhrases()
    assert list(p.push("The value is 3."))==[]
    assert list(p.push("14. Next"))==["The value is 3.14."]
    assert p.finish()==" Next"
    assert list(p.push("नमस्ते।你好。"))==["नमस्ते।","你好。"]


def test_discussion_streams_before_completion_while_other_task_runs(admission):
    async def run():
        canonical_release=asyncio.Event()
        model_release=asyncio.Event()
        model_closed=asyncio.Event()
        speech=DiscussionSpeech();text=[];checks=[]
        eid=uuid4()
        class Model:
            async def astream(self,messages,**kw):
                assert kw=={"max_tokens":384}
                assert origin_context.get()==("owner",eid,None)
                assert modality_context.get()=="voice"
                try:
                    yield SimpleNamespace(content="Fourier transforms decompose signals. ")
                    await model_release.wait()
                    yield SimpleNamespace(content="They reveal frequency content.")
                finally:model_closed.set()
        async def authorize():checks.append(True)
        async def on_text(delta):text.append(delta)
        canonical=asyncio.create_task(canonical_release.wait())
        generated=asyncio.create_task(generate(owner="owner",event_id=eid,question="Fourier transforms",
            history=[],progress={"state":"in_progress"},speech=speech,authorize=authorize,
            on_text=on_text,model_factory=Model))
        try:
            stream=speech.input()
            first=await asyncio.wait_for(anext(stream),1)
            assert first=="Fourier transforms decompose signals."
            assert not canonical.done() and not generated.done()
            model_release.set()
            remaining=[x async for x in stream]
            assert remaining==[" They reveal frequency content."]
            assert await generated=="".join(text)
            assert model_closed.is_set() and len(checks)>=3 and not canonical.done()
        finally:
            canonical_release.set();model_release.set()
            await asyncio.gather(canonical,generated,return_exceptions=True)
    asyncio.run(run())


def test_discussion_audio_failure_preserves_text(admission):
    async def run():
        speech=DiscussionSpeech();speech.disable_audio()
        class Model:
            async def astream(self,messages,**kw):
                yield SimpleNamespace(content="A response without audio.")
        async def authorize():pass
        async def on_text(delta):pass
        result=await generate(owner="owner",event_id=uuid4(),question="A topic",
            history=[],progress=None,speech=speech,authorize=authorize,on_text=on_text,model_factory=Model)
        assert result=="A response without audio."
        assert [p async for p in speech.input()]==[]
    asyncio.run(run())


def test_discussion_disallows_tool_chunks(admission):
    async def run():
        speech=DiscussionSpeech()
        class Model:
            async def astream(self,messages,**kw):
                yield SimpleNamespace(content="",tool_calls=[{"name":"send_email"}])
        async def authorize():pass
        async def on_text(delta):pytest.fail("Unexpected text")
        with pytest.raises(ValueError,match="Unexpected tool call"):
            await generate(owner="owner",event_id=uuid4(),question="A topic",history=[],
                progress=None,speech=speech,authorize=authorize,on_text=on_text,model_factory=Model)
        assert speech.invalid and speech.ended
    asyncio.run(run())


def test_production_gate_remains_closed(admission,monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    assert not enabled()
