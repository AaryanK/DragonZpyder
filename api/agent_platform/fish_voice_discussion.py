"""Opt-in read-only voice discussion using the existing metered model client.

A discussion never enters the canonical mutation graph, never uses tool
bindings, and never modifies the checkpoint. Its bounded context is local to
the connected voice session. Ordinary instructions continue through the
canonical turn ledger.
"""
import asyncio
import os
import re
import unicodedata
from contextlib import aclosing

MAX_REPLY=1200
MAX_INPUT=2000
MAX_HISTORY=4
MAX_SECONDS=25

_PREFIX=re.compile(r"^(?:just talk about|just explain|explain without tools|while you(?:'|’)re working,? explain|while you are working,? explain)\s+(.+)$",re.I|re.S)

def discussion_request(transcript):
    if not isinstance(transcript,str) or len(transcript)>MAX_INPUT:return None
    match=_PREFIX.fullmatch(transcript.strip())
    return match.group(1).strip() if match and match.group(1).strip() else None

def enabled():
    return (os.getenv("RAILWAY_ENVIRONMENT_NAME") in ("development","test")
        and os.getenv("DRAGONZPYDER_FISH_DISCUSSION_EVALUATION")=="1"
        and os.getenv("DRAGONZPYDER_AGENT_USE_GATEWAY")=="1")


class SpokenPhrases:
    """Language-aware bounded phrase buffering; never split a decimal or word."""
    def __init__(self):
        self.pending=""
    def push(self,delta):
        self.pending+=delta
        while self.pending:
            match=re.search(r"[。！？।॥]|[.!?](?=\s)",self.pending)
            if match:
                end=match.end()
            elif len(self.pending)>180:
                end=self.pending.rfind(" ",0,181)+1
                # CJK has no required inter-word spaces.
                if not end and all(unicodedata.east_asian_width(c) in ("W","F") or c.isspace() for c in self.pending[:180]):
                    end=180
                if not end:break
            else:break
            part=self.pending[:end];self.pending=self.pending[end:]
            if part.strip():yield part
    def finish(self):
        part=self.pending;self.pending=""
        return part


class DiscussionSpeech:
    def __init__(self):
        self.phrases=asyncio.Queue(maxsize=8)
        self.invalid=False;self.ended=False
        self.cancelled=asyncio.Event()
        self.text=""
        self.audio_available=True
    def disable_audio(self):
        self.audio_available=False
        while not self.phrases.empty():self.phrases.get_nowait()
    def cancel(self):
        self.invalid=True;self.cancelled.set()
    async def put(self,part):
        if self.invalid or not self.audio_available:return
        # A failed speech provider must not discard an otherwise valid text reply.
        try:await asyncio.wait_for(self.phrases.put(part),3)
        except asyncio.TimeoutError:self.disable_audio()
    async def input(self):
        while not self.invalid and self.audio_available:
            if self.ended and self.phrases.empty():return
            try:part=await asyncio.wait_for(self.phrases.get(),.1)
            except asyncio.TimeoutError:continue
            if not self.invalid:yield part


def public_delta(chunk):
    if getattr(chunk,"tool_calls",None) or getattr(chunk,"tool_call_chunks",None) or getattr(chunk,"invalid_tool_calls",None):
        raise ValueError("Unexpected tool call in read-only discussion")
    content=chunk.content
    if isinstance(content,str):return content
    if isinstance(content,list):
        return "".join(x["text"] for x in content if isinstance(x,dict) and x.get("type")=="text" and isinstance(x.get("text"),str))
    return ""


async def generate(*,owner,event_id,question,history,progress,speech,authorize,on_text,model_factory=None):
    """Stream one bounded tool-free response with the normal gateway identity."""
    if model_factory is None:
        from .runtime import model_client
        model_factory=model_client
    from .inference_telemetry import origin_context,modality_context
    from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
    if not enabled():raise PermissionError("Discussion unavailable")
    await authorize()
    origin=origin_context.set((owner,event_id,None));modality=modality_context.set("voice")
    buffer=SpokenPhrases()
    try:
        model=model_factory()
        # No bind_tools, no agent graph or provider-specific credentials.
        messages=[SystemMessage(content="You are DragonZpyder's read-only conversational companion. Answer the topic directly, in the language of the user's question, in short speakable sentences, without markdown. You have no tools, no access to external data and cannot change or verify the running task. Never claim to have performed, checked, scheduled, or completed an external action. If asked to act, explain that this lane is discussion only. Do not invent task status or results.")]
        for prior in history[-MAX_HISTORY:]:
            messages.extend((HumanMessage(content=prior[0][:MAX_INPUT]),AIMessage(content=prior[1][:MAX_REPLY])))
        if progress:
            messages.append(SystemMessage(content="Verified task-state projection: "+str(progress["state"])+". Do not infer task outcome from this."))
        messages.append(HumanMessage(content=question[:MAX_INPUT]))
        async with asyncio.timeout(MAX_SECONDS):
            async with aclosing(model.astream(messages,max_tokens=384)) as stream:
                async for chunk in stream:
                    if speech.invalid:return None
                    await authorize()
                    delta=public_delta(chunk)
                    if not delta:continue
                    if len(speech.text)+len(delta)>MAX_REPLY:
                        speech.cancel();return None
                    speech.text+=delta
                    await on_text(delta)
                    for phrase in buffer.push(delta):await speech.put(phrase)
            tail=buffer.finish()
            if tail.strip():await speech.put(tail)
        if speech.invalid or not speech.text.strip():return None
        return speech.text
    except BaseException:
        speech.cancel()
        raise
    finally:
        speech.ended=True
        modality_context.reset(modality);origin_context.reset(origin)
