"""Bounded deterministic media operations on the authorized isolated computer.

No raw media crosses the model context. The local runner uses argv (no shell)
and only existing workspace paths. Validation is structural, not semantic.
"""
from __future__ import annotations

import json
from .computer_contract import workspace_path as _path


# The program is executed inside the sandbox, never in the API process.
_PROGRAM = r'''
import hashlib, json, math, re, subprocess, tempfile, time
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

def probe(path, demuxer=None):
    raw = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
               * (["-f", demuxer] if demuxer else []),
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


def validate_video():
    # Match the exact exported bytes before and after a real decode. Demuxers
    # are fixed by the requested container family, never by untrusted content.
    path=local(cfg["path"])
    def identity():
        p=Path(path)
        if not 0<p.stat().st_size<=10*1024**2:
            raise ValueError("Video outside artifact size bound")
        return hashlib.sha256(p.read_bytes()).hexdigest()
    digest=identity()
    demuxer=cfg["demuxer"]
    info=probe(path,demuxer)
    video=first(info,"video")
    if not video or not all(type(video.get(k)) is int and 0<video[k]<=8192 for k in ("width","height")):
        raise ValueError("No supported video stream")
    audio=first(info,"audio")
    decoded=subprocess.run(["ffmpeg","-nostdin","-v","info","-xerror","-threads","1",
                  "-protocol_whitelist","file,pipe","-f",demuxer,"-i",path,
                  "-map","0:v:0","-map","0:a:0?",*(["-af","volumedetect"] if audio else []),
                  "-nostats","-progress","pipe:1","-f","null","-"],
                  stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=42,check=True)
    progress=decoded.stdout
    peak=re.findall(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB",decoded.stderr)
    # A stream of silence is not evidence of narration. This measures signal,
    # not spoken words or semantic synchronization.
    audio_signal=bool(audio and peak and float(peak[-1])>-60.0)
    frames=[int(line.split("=",1)[1]) for line in progress.splitlines()
            if line.startswith("frame=") and line.split("=",1)[1].strip().isdigit()]
    if not frames or max(frames)<1 or "progress=end" not in progress.splitlines() or identity()!=digest:
        raise ValueError("Video decode or source identity unconfirmed")
    print(json.dumps({"status":"validated","path":cfg["path"],"sha256":digest,
                      "decode_checked":True,"video_frames":max(frames),
                      "duration_ms":round(info["duration"]*1000),"audio_stream":audio is not None,
                      "audio_signal":audio_signal,
                      "width":video["width"],"height":video["height"],"semantic_verified":False}))

def storyboard():
    target=local(cfg["output"],output=True)
    scenes=[]
    elapsed=0.0
    for i, scene in enumerate(cfg["scenes"]):
        image,audio=local(scene["image"]),local(scene["audio"])
        if Path(image).suffix.lower() not in (".png",".jpg",".jpeg",".webp"):
            raise ValueError("Storyboard requires a static image per narration scene")
        track=first(probe(audio),"audio")
        if not track:
            raise ValueError("Storyboard narration stream missing")
        duration=track["duration"]
        if elapsed+duration>240:
            raise ValueError("Storyboard exceeds 4-minute bound")
        scenes.append({"image":image,"audio":audio,"start":elapsed,"end":elapsed+duration,
                       "duration":duration,"index":i})
        elapsed+=duration
    deadline=time.monotonic()+48
    def bounded(args):
        remaining=deadline-time.monotonic()
        if remaining<1:
            raise TimeoutError("Storyboard render deadline")
        return run(args,remaining)
    try:
        with tempfile.TemporaryDirectory(prefix="dz-storyboard-",dir=root) as work:
            work=Path(work)
            concat=[]
            for scene in scenes:
                segment=work/("scene-%02d.mp4"%scene["index"])
                bounded(["ffmpeg","-nostdin","-v","error","-n","-loop","1","-framerate","12",
                         "-protocol_whitelist","file,pipe","-i",scene["image"],
                         "-protocol_whitelist","file,pipe","-i",scene["audio"],
                         "-map","0:v:0","-map","1:a:0",
                         "-vf","scale=960:540:force_original_aspect_ratio=decrease,pad=960:540:(ow-iw)/2:(oh-ih)/2,setsar=1",
                         "-t",str(scene["duration"]),"-c:v","libx264","-preset","ultrafast",
                         "-threads","2","-pix_fmt","yuv420p","-c:a","aac","-ar","48000","-ac","2",str(segment)])
                segment_info=probe(str(segment))
                sv,sa=first(segment_info,"video"),first(segment_info,"audio")
                if not sv or not sa or max(abs(sv["duration"]-scene["duration"]),
                                          abs(sa["duration"]-scene["duration"]))>0.15:
                    raise ValueError("Scene duration verification failed")
                concat.append("file '"+segment.name+"'")
            manifest=work/"scenes.txt"
            manifest.write_text("\n".join(concat)+"\n",encoding="utf-8")
            bounded(["ffmpeg","-nostdin","-v","error","-n","-protocol_whitelist","file,pipe",
                     "-f","concat","-safe","1","-i",str(manifest),"-c","copy","-movflags","+faststart",target])
            output=probe(target)
            ov,oa=first(output,"video"),first(output,"audio")
            tolerance=max(0.25,0.08*len(scenes))
            if not ov or not oa or max(abs(ov["duration"]-elapsed),abs(oa["duration"]-elapsed),
                                      abs(ov["duration"]-oa["duration"]))>tolerance:
                raise ValueError("Storyboard output duration mismatch")
            bounded(["ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","file,pipe",
                     "-i",target,"-map","0:v:0","-map","0:a:0","-f","null","-"])
            timeline=[{"scene":s["index"],"start":s["start"],"end":s["end"],
                       "image":cfg["scenes"][s["index"]]["image"],
                       "audio":cfg["scenes"][s["index"]]["audio"]} for s in scenes]
            print(json.dumps({"status":"validated","path":cfg["output"],**output,
                              "scene_timeline":timeline,"decode_checked":True,
                              "semantic_sync_verified":False}))
    except BaseException:
        Path(target).unlink(missing_ok=True)
        raise

if cfg["operation"] == "validate":
    validate_video()
elif cfg["operation"] == "probe":
    print(json.dumps({"path": cfg["path"], **probe(local(cfg["path"]))}))
elif cfg["operation"] == "storyboard":
    storyboard()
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
    if operation=="validate":
        if set(paths)!={"path","format"}:
            raise ValueError("Expected video path and output container")
        demuxers={"mp4":"mov","mov":"mov","m4v":"mov","webm":"matroska","mkv":"matroska","avi":"avi"}
        path=_path(paths["path"])
        if path=="." or paths["format"] not in demuxers:
            raise ValueError("Unsupported video container")
        config=json.dumps({"operation":operation,"path":path,"demuxer":demuxers[paths["format"]]})
        return "CONFIG = " + repr(config) + "\n" + _PROGRAM
    if operation=="storyboard":
        if set(paths)!={"scenes","output"} or type(paths["scenes"]) is not list or not 1<=len(paths["scenes"])<=8:
            raise ValueError("Invalid bounded storyboard")
        scenes=[]
        for scene in paths["scenes"]:
            if type(scene) is not dict or set(scene)!={"image","audio"}:
                raise ValueError("Expected image and narration paths per scene")
            scenes.append({key:_path(value) for key,value in scene.items()})
        output=_path(paths["output"])
        if output=="." or any(value in (".",output) for scene in scenes for value in scene.values()):
            raise ValueError("Invalid storyboard paths")
        config=json.dumps({"operation":operation,"scenes":scenes,"output":output})
        return "CONFIG = " + repr(config) + "\n" + _PROGRAM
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

    @tool
    async def computer_compose_storyboard(scenes:list[dict[str,str]],output:str)->dict:
        """Create a narrated slide video from ordered image/audio pairs. Each visual's duration is derived from its own narration. Up to eight scenes and four minutes. Returns scene timeline and decode evidence, not semantic approval."""
        return await execute("storyboard",scenes=scenes,output=output)

    result = [computer_probe_media, computer_mux_media,computer_compose_storyboard]
    for item in result:
        item.handle_tool_error = True
        item.handle_validation_error = "Invalid media arguments."
    return result
