"""Bounded, read-only progress projection from canonical public stream events.

The progress lane must not dispatch tools, mutate task state, or report success
from a provisional tool event. It is presentation, not a second agent runtime.
"""
import re
import time
import unicodedata


def status_question(text):
    normalized=" ".join(re.sub(r"[^\w\s]", " ",unicodedata.normalize("NFKC",text).casefold()).split())
    return normalized in {
        "status","progress","what is the status","what s the status",
        "how is it going","how s it going","what are you doing",
        "are you still working","are you done","is it done",
        "what is happening","what s happening","how far along are you",
    }


class VoiceProgress:
    def __init__(self,preview=None):
        self.preview=preview
        self.started=time.monotonic()
        self.phase="working"
        self.calls={}
        self.plan=None

    def emit(self,event):
        if self.preview is not None:self.preview.emit(event)
        kind=event.get("type")
        if kind=="phase":
            self.phase="tools" if event.get("message")=="Using authorized tools" else "working"
        elif kind=="tool_status":
            key=event.get("id")
            if not isinstance(key,str) or len(key)>128 or (key not in self.calls and len(self.calls)>=200):return
            status=event.get("status")
            if status=="dispatched":self.calls[key]="running"
            elif key in self.calls:self.calls[key]="returned"
        elif kind=="plan_status":
            items=event.get("items")
            if isinstance(items,list) and len(items)<=40 and all(isinstance(x,dict) and x.get("status") in ("pending","in_progress","completed") for x in items):
                self.plan=(sum(x["status"]=="completed" for x in items),len(items))

    def projection(self,queued=False):
        elapsed=max(0,round(time.monotonic()-self.started))
        active=sum(v=="running" for v in self.calls.values())
        returned=sum(v=="returned" for v in self.calls.values())
        text="I'm still working."
        if active:text+=" I'm waiting for "+("a tool to return." if active==1 else "tools to return.")
        elif returned:text+=" Tool calls have returned, and I'm checking the results."
        if queued:text+=" Your follow-up is waiting."
        return {"text":text,"elapsed_seconds":elapsed,"active_tools":active,
                "returned_tools":returned,"plan":list(self.plan) if self.plan else None,
                "queued":bool(queued),"state":"in_progress"}


class StatusSpeech:
    """A single server-generated read-only progress response."""
    def __init__(self,text):
        import asyncio
        self.phrases=asyncio.Queue(maxsize=1)
        self.phrases.put_nowait(text)
        self.invalid=False
        self.ended=True
        self.cancelled=asyncio.Event()

    def cancel(self):
        self.invalid=True
        self.cancelled.set()

    async def input(self):
        if not self.invalid:
            yield self.phrases.get_nowait()
