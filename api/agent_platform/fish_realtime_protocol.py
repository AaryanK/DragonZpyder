"""Pure Fish WebSocket protocol primitives, no sockets or provider calls.

Transport, authority, accounting and canonical execution are caller-owned.
Draft/eager text is never an executable instruction.
"""
from __future__ import annotations

ASR_MODEL = "transcribe-stream-2"
TTS_MODEL = "s3-pro-free"
ASR_URL = "wss://api.fish.audio/v1/asr/realtime"
TTS_URL = "wss://api.fish.audio/v1/tts/live"
MAX_TEXT = 12000


def asr_config(*,terms=(),history=()):
    config={"type": "config", "protocol_version": 1,
            "audio": {"format": "pcm_s16le", "sample_rate": 16000, "channels": 1},
            "language_hints": [],
            "turn_detection": {"mode": "auto", "eager": True},
            "results": {"drafts": True, "ignore_timestamps": False,
                        "diarize": False, "tag_audio_events": False,
                        "primary_speaker": True, "text_format": "written"}}
    if terms or history:config["context"]={"terms":list(terms),"history":list(history)}
    return config


def asr_audio(pcm: bytes):
    # 20-40 ms at mono 16 kHz. The transport sends these as MessagePack bin.
    if not isinstance(pcm, bytes) or not 640 <= len(pcm) <= 1280 or len(pcm) % 2:
        raise ValueError("Invalid bounded ASR audio frame")
    return {"type": "audio", "data": pcm}


class AsrTurns:
    """One instance per socket; no cross-session replay or hidden dispatch."""
    def __init__(self):
        self.ready = False
        self.closed = False
        self.seq = None
        self.committed = -1
        self.eager = None
        self.open_turn = None
        self.user_turn = None
        self.received_ms = 0
        self.processed_ms = 0

    def accept(self, event: dict):
        if self.closed:
            return None
        seq = event.get("seq")
        if type(seq) is not int or seq < 0 or (self.seq is not None and seq <= self.seq):
            self.closed = True
            raise ValueError("Invalid ASR event sequence")
        self.seq = seq
        kind = event.get("type")
        # Watermarks are diagnostic, not authorization. Reject inconsistent
        # metadata without ever using provisional text to submit an instruction.
        received=event.get("audio_received_ms")
        processed=event.get("audio_processed_ms")
        if type(received) is int and type(processed) is int and 0<=processed<=received:
            self.received_ms=max(self.received_ms,received)
            self.processed_ms=max(self.processed_ms,processed)
        if kind=="error" and event.get("recoverable") is True and event.get("error_type")=="engine_error":
            self.eager=None
            return {"kind":"recoverable_error"}
        if kind in ("error", "session_done"):
            self.closed = True
            self.eager = None
            return {"kind": "closed"}
        if kind == "session_started":
            if self.ready or (event.get("config") or {}).get("model") != ASR_MODEL:
                self.closed = True
                raise ValueError("Unapproved ASR model")
            self.ready = True
            return {"kind": "ready"}
        if not self.ready:
            self.closed = True
            raise ValueError("ASR session not ready")
        if kind not in ("speech_start", "draft", "eager_end_of_turn", "turn_resumed",
                         "user_turn_taken", "user_backchannel", "committed"):
            return None
        turn = event.get("turn_index")
        if type(turn) is not int or turn < 0:
            raise ValueError("Invalid ASR turn")
        if turn <= self.committed:
            return None
        if kind == "speech_start":
            self.open_turn=turn
            return {"kind":"speech_start","turn":turn}
        if kind == "turn_resumed":
            if self.eager == turn:
                self.eager = None
            return {"kind": "resume", "turn": turn}
        if kind == "user_turn_taken":
            if self.user_turn==turn:return None
            self.user_turn=turn
            return {"kind": "user_turn", "turn": turn}
        if kind == "user_backchannel":
            return {"kind": "backchannel", "turn": turn}
        text = event.get("text")
        if not isinstance(text, str) or len(text) > MAX_TEXT:
            raise ValueError("Invalid ASR text")
        if kind == "draft":
            return {"kind": "draft", "turn": turn, "text": text}
        if kind == "eager_end_of_turn":
            self.eager = turn
            return {"kind": "preview", "turn": turn, "text": text}
        self.committed = turn
        self.eager = None
        if self.open_turn==turn:self.open_turn=None
        # Explicit classification is required by this stricter local policy.
        # Empty, degraded, ambiguous and non-user turns cannot dispatch.
        if event.get("user_turn") is not True or event.get("degraded") is not False or not text.strip():
            return {"kind": "ignored", "turn": turn}
        result={"kind": "final", "turn": turn, "text": text.strip()}
        language=event.get("language_code")
        if isinstance(language,str) and 1<=len(language)<=35 and all(c.isascii() and (c.isalnum() or c in "-_") for c in language):
            result["language_code"]=language
        return result


class TtsInput:
    """One bounded text stream; caller must supply approved speakable text."""
    def __init__(self, reference_id):
        if not isinstance(reference_id, str) or not reference_id or len(reference_id) > 128:
            raise ValueError("Invalid voice reference")
        self.reference_id = reference_id
        self.state = "new"
        self.bytes = 0

    def start(self):
        if self.state != "new":
            raise ValueError("TTS already started")
        self.state = "open"
        return {"event": "start", "request": {"text": "", "reference_id": self.reference_id,
                "format": "pcm", "sample_rate": 24000, "latency": "normal"}}

    def text(self, value):
        if self.state != "open" or not isinstance(value, str) or not value:
            raise ValueError("Invalid TTS text state")
        count = len(value.encode("utf-8"))
        if self.bytes + count > 12000:
            raise ValueError("TTS text budget exceeded")
        self.bytes += count
        return {"event": "text", "text": value}

    def flush(self):
        if self.state != "open":
            raise ValueError("TTS not open")
        return {"event": "flush"}

    def stop(self):
        if self.state != "open":
            raise ValueError("TTS not open")
        self.state = "stopped"
        return {"event": "stop"}
