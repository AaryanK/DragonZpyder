"""Bounded deterministic media operations on the authorized isolated computer.

No raw media crosses the model context. The local runner uses argv (no shell)
and only existing workspace paths. Validation is structural, not semantic.
"""
from __future__ import annotations

import json
from .computer_run import _path


# The program is executed inside the sandbox, never in the API process.
_PROGRAM = r'''
import json, math, subprocess
from pathlib import Path

cfg = json.loads(CONFIG)
root = Path.cwd().resolve()

def local(value, *, output=False):
    path = (root / value).resolve()
    if path == root or root not in path.parents:
        raise ValueError("Path outside workspace")
    if output:
        if path.exists() or not path.parent.is_dir() or path.suffix.lower() != ".mp4":
            raise ValueError("Expected new MP4 output in existing directory")
    elif not path.is_file():
        raise ValueError("Media input missing")
    return str(path)

def run(args, seconds):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, timeout=seconds, check=False)
    if result.returncode != 0:
        raise ValueError("Media operation failed: " + result.stderr[-1200:])
    return result.stdout

def probe(path):
    raw = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
               "-show_entries", "format=duration:stream=codec_type,codec_name,duration,width,height",
               "-of", "json", path], 10)
    value = json.loads(raw)
    duration = float(value["format"]["duration"])
    if not math.isfinite(duration) or not 0 < duration <= 600:
        raise ValueError("Media duration outside 10-minute bound")
    streams = []
    for stream in value.get("streams", []):
        if stream.get("codec_type") not in ("audio", "video"):
            continue
        try:
            length = float(stream["duration"])
        except (KeyError, ValueError, TypeError):
            length = duration
        if not math.isfinite(length) or not 0 < length <= 600:
            raise ValueError("Invalid stream duration")
        streams.append({k: stream[k] for k in ("codec_type", "codec_name", "width", "height")
                        if k in stream} | {"duration": length})
    if not streams or len(streams) > 8:
        raise ValueError("Invalid media streams")
    return {"duration": duration, "streams": streams}

def first(info, kind):
    return next((s for s in info["streams"] if s["codec_type"] == kind), None)

if cfg["operation"] == "probe":
    print(json.dumps({"path": cfg["path"], **probe(local(cfg["path"]))}))
else:
    video, audio = local(cfg["video"]), local(cfg["audio"])
    target = local(cfg["output"], output=True)
    v, a = first(probe(video), "video"), first(probe(audio), "audio")
    if not v or not a:
        raise ValueError("Expected video and audio streams")
    if abs(v["duration"] - a["duration"]) > 0.5:
        print(json.dumps({"status":"duration_mismatch","ok":False,"video_duration":v["duration"],
                          "audio_duration":a["duration"],"tolerance_seconds":0.5}))
    else:
        try:
            run(["ffmpeg", "-nostdin", "-v", "error", "-n",
                 "-protocol_whitelist", "file,pipe", "-i", video,
                 "-protocol_whitelist", "file,pipe", "-i", audio,
                 "-map", "0:v:0", "-map", "1:a:0",
                 "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-movflags", "+faststart", target], 25)
            output = probe(target)
            ov, oa = first(output, "video"), first(output, "audio")
            if not ov or not oa or abs(ov["duration"] - oa["duration"]) > 0.5:
                raise ValueError("Composed output streams do not align")
            if abs(oa["duration"] - a["duration"]) > 0.5 or abs(ov["duration"] - v["duration"]) > 0.5:
                raise ValueError("Composition did not preserve source durations")
            # Full decode catches corruption that a header probe cannot.
            run(["ffmpeg", "-nostdin", "-v", "error", "-xerror",
                 "-protocol_whitelist", "file,pipe", "-i", target,
                 "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"], 15)
            print(json.dumps({"status":"validated","path":cfg["output"],**output,
                              "decode_checked":True,"semantic_sync_verified":False}))
        except BaseException:
            Path(target).unlink(missing_ok=True)
            raise
'''


def media_program(operation, **paths):
    expected = {"probe": {"path"}, "mux": {"video", "audio", "output"}}
    if operation not in expected or set(paths) != expected[operation]:
        raise ValueError("Invalid media operation")
    paths = {name: _path(path) for name, path in paths.items()}
    if any(path == "." for path in paths.values()):
        raise ValueError("Media file required")
    if operation == "mux" and paths["output"] in (paths["video"], paths["audio"]):
        raise ValueError("Output must differ from inputs")
    config = json.dumps({"operation": operation, **paths})
    return "CONFIG = " + repr(config) + "\n" + _PROGRAM


def computer_media_tools(binding):
    from langchain_core.tools import tool, ToolException
    from .computer_artifacts import ComputerArtifacts, _parser_response
    if not isinstance(binding, ComputerArtifacts):
        raise ValueError("Trusted computer artifact binding required")

    async def execute(operation, **paths):
        try:
            code = media_program(operation, **paths)
            receipt = await binding.run.execute(
                "python.exec", {"code": code, "cwd": ".", "timeout_seconds": 60})
            return _parser_response(receipt)
        except Exception:
            raise ToolException("Media operation failed or unconfirmed; inspect paths and formats before retrying.") from None

    @tool
    async def computer_probe_media(path: str) -> dict:
        """Probe actual local audio/video stream types, codecs and durations; path is workspace-relative."""
        return await execute("probe", path=path)

    @tool
    async def computer_mux_media(video: str, audio: str, output: str) -> dict:
        """Mux existing video and audio into a new MP4, preserving durations; rejects mismatched timelines (>0.5s). Fully decode-checks both streams. Does not publish or prove semantic synchronization."""
        return await execute("mux", video=video, audio=audio, output=output)

    result = [computer_probe_media, computer_mux_media]
    for item in result:
        item.handle_tool_error = True
        item.handle_validation_error = "Invalid media arguments."
    return result
