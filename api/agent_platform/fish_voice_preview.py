"""Conservative early speech for simple social greetings.

This is a presentation optimization, not a separate reasoning path.
Never emit provisional facts, promises, or tool results. Later reset invalidates
the preview; audio already heard cannot be retracted.
"""
import asyncio
import unicodedata
from .voice_presentation import PhraseBuffer
from .fish_voice_discussion import SpokenPhrases, canonical_readonly_request

_SAFE_INPUT={"hi","hello","hey","good morning","good evening","namaste","नमस्ते","नमस्कार"}
_SAFE_PHRASES={"hi","hello","hey","hi there","hello there","hey there",
    "good morning","good evening","namaste","नमस्ते","नमस्कार",
    "how can i help","how can i help you","how can i help you today",
    "what can i help you with","what would you like to talk about",
    "how are you","how are you doing","nice to hear from you"}


def normalized(value):
    return " ".join("".join(c if c.isspace() or unicodedata.category(c)[0] in "LMN" else " " for c in unicodedata.normalize("NFC",value).casefold()).split())


def eligible(transcript,choices):
    return not choices and normalized(transcript) in {normalized(s) for s in _SAFE_INPUT}


class Preview:
    def __init__(self,general=False):
        self.general=general
        self.limit=1200 if general else 240
        self.phrases=asyncio.Queue(maxsize=16 if general else 4)
        self.buffer=SpokenPhrases() if general else PhraseBuffer()
        self.text=""
        self.invalid=False
        self.ended=False
        self.reset_seen=False
        self.cancelled=asyncio.Event()

    def cancel(self):
        self.invalid=True
        self.cancelled.set()

    def permits(self,transcript,choices):
        return not choices and (canonical_readonly_request(transcript) if self.general else eligible(transcript,choices))

    def safe_phrase(self,phrase):
        # General preview is only used with a tool-free graph; suppress markup,
        # URLs, code and obvious execution claims even in that graph.
        if not self.general:return normalized(phrase) in {normalized(s) for s in _SAFE_PHRASES}
        import re
        return bool(phrase.strip()) and not re.search(r'https?://|sandbox:|[\x60|<>]|\b(?:I (?:have |just )?(?:sent|deleted|uploaded|deployed|scheduled|booked|verified|checked|executed|completed)|payment completed|successfully (?:sent|deployed|deleted))\b',phrase,re.I)

    def emit(self,event):
        if self.invalid or self.ended:return
        kind=event.get("type")
        if kind=="reset":
            if self.reset_seen or self.text or self.buffer.pending:self.cancel()
            else:self.reset_seen=True
            return
        if kind=="tool_status" or kind=="phase" and event.get("message") in ("Using authorized tools","Execution stopped; recovering checkpoint"):
            self.cancel();return
        if kind!="delta":return
        delta=event.get("text")
        if not isinstance(delta,str) or len(self.text)+len(self.buffer.pending)+len(delta)>self.limit:
            self.cancel();return
        for phrase in self.buffer.push(delta):
            if not self.safe_phrase(phrase) or self.phrases.full():
                self.cancel();return
            self.text+=phrase
            self.phrases.put_nowait(phrase)

    def finish(self):
        self.ended=True
        remaining=self.buffer.finish()
        if remaining.strip():
            if not self.safe_phrase(remaining) or self.phrases.full():
                self.cancel()
            else:
                self.text+=remaining
                self.phrases.put_nowait(remaining)

    async def input(self):
        while not self.invalid:
            if self.ended and self.phrases.empty():return
            try:
                phrase=await asyncio.wait_for(self.phrases.get(),.1)
            except asyncio.TimeoutError:
                continue
            if self.invalid:return
            yield phrase

    def matches(self,answer):
        # Exact whitespace-normalized match, preserving case and punctuation.
        return not self.invalid and bool(self.text.strip()) and " ".join(self.text.split())==" ".join(answer.split())
