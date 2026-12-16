"""Server-only Fish transports. No browser credentials or arbitrary endpoints."""
import asyncio
from contextlib import asynccontextmanager
import os
import re

import msgpack
from websockets.asyncio.client import connect

from .fish_realtime_protocol import ASR_URL, ASR_MODEL, TTS_URL, TTS_MODEL, AsrTurns, TtsInput, asr_config, asr_audio

MAX_PACKET=256*1024
MAX_SECONDS=60
MAX_ASR_SECONDS=300


def asr_limits():
    """Operator-configurable evaluation envelope; malformed values fail closed.

    Existing voice grants expire after five minutes. Never extend authority here.
    """
    try:
        duration=int(os.getenv("DRAGONZPYDER_FISH_ASR_MAX_SECONDS","60"))
        idle=int(os.getenv("DRAGONZPYDER_FISH_ASR_IDLE_SECONDS","25"))
    except ValueError:
        return None
    if not 30<=duration<=MAX_ASR_SECONDS or not 10<=idle<=min(120,duration):
        return None
    return duration,idle


def grant_seconds():
    """Logical voice grant duration, independent of metered media connections."""
    if not asr_key():
        return 300
    try:
        value=int(os.getenv("DRAGONZPYDER_FISH_VOICE_GRANT_SECONDS","300"))
    except ValueError:
        return 300
    return value if 300<=value<=3600 else 300


def asr_key():
    key=os.getenv("DRAGONZPYDER_FISH_STREAM_ASR_API_KEY","")
    return key if (os.getenv("RAILWAY_ENVIRONMENT_NAME") in ("development","test")
        and os.getenv("DRAGONZPYDER_FISH_STREAM_ASR_EVALUATION")=="1"
        and len(key)>=20 and asr_limits() is not None) else ""


def tts_config():
    key=os.getenv("DRAGONZPYDER_FISH_FREE_TTS_API_KEY","")
    reference=os.getenv("DRAGONZPYDER_FISH_FREE_TTS_REFERENCE_ID","")
    if (os.getenv("RAILWAY_ENVIRONMENT_NAME") in ("development","test")
        and os.getenv("DRAGONZPYDER_FISH_FREE_TTS_EVALUATION")=="1"
        and len(key)>=20 and re.fullmatch(r"[A-Za-z0-9_-]{1,128}",reference)):
        return key,reference
    return None


def decode(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_PACKET:
        raise ValueError("Invalid Fish packet")
    value=msgpack.unpackb(raw,raw=False,strict_map_key=True,max_str_len=MAX_PACKET,
        max_bin_len=MAX_PACKET,max_array_len=4096,max_map_len=256)
    if not isinstance(value,dict):
        raise ValueError("Invalid Fish event")
    return value


async def send(socket,value):
    await socket.send(msgpack.packb(value,use_bin_type=True))


@asynccontextmanager
async def asr_socket(key, *, connector=connect, terms=(), history=()):
    if not key:
        raise ValueError("ASR unavailable")
    async with connector(ASR_URL,additional_headers={"Authorization":"Bearer "+key,"model":ASR_MODEL},
            open_timeout=8,close_timeout=2,max_size=MAX_PACKET,max_queue=8,compression=None,proxy=None) as socket:
        state=AsrTurns()
        await send(socket,asr_config(terms=terms,history=history))
        if state.accept(decode(await asyncio.wait_for(socket.recv(),8)))!={"kind":"ready"}:
            raise ValueError("ASR not ready")
        yield socket,state


async def stream_tts(phrases, *, connector=connect, configuration=None):
    """Yield raw PCM as input phrases arrive. Caller owns admission/accounting."""
    config=configuration or tts_config()
    if config is None:
        raise ValueError("TTS unavailable")
    key,reference=config
    async with asyncio.timeout(MAX_SECONDS):
        async with connector(TTS_URL,additional_headers={"Authorization":"Bearer "+key,"model":TTS_MODEL},
                open_timeout=8,close_timeout=2,max_size=MAX_PACKET,max_queue=8,compression=None,proxy=None) as socket:
            protocol=TtsInput(reference)
            await send(socket,protocol.start())
            async def write():
                async for phrase in phrases:
                    await send(socket,protocol.text(phrase))
                    # The admitted caller has already formed a complete phrase.
                    # Flush at this boundary rather than waiting for more tokens.
                    await send(socket,protocol.flush())
                await send(socket,protocol.stop())
            task=asyncio.create_task(write())
            receiver=None
            total=0
            try:
                while True:
                    if task.done():
                        task.result()
                    receiver=asyncio.create_task(socket.recv())
                    done,_=await asyncio.wait((receiver,task),return_when=asyncio.FIRST_COMPLETED)
                    if task in done:task.result()
                    packet=decode(await receiver)
                    receiver=None
                    if packet.get("event")=="audio":
                        audio=packet.get("audio")
                        if not isinstance(audio,bytes) or not audio or len(audio)%2:
                            raise ValueError("Invalid TTS audio")
                        total+=len(audio)
                        if total>5*1024*1024:raise ValueError("TTS audio bound exceeded")
                        yield audio
                    elif packet.get("event")=="finish":
                        if packet.get("reason")!="stop" or total<16:
                            raise ValueError("TTS completion unconfirmed")
                        await task
                        return
                    else:
                        raise ValueError("Unapproved TTS response")
            finally:
                task.cancel()
                if receiver:receiver.cancel()
                await asyncio.gather(task,*([receiver] if receiver else []),return_exceptions=True)
