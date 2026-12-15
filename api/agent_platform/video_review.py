"""Build a bounded contact-sheet inspection program for the existing offline guest."""
import json


def video_review_program(path: str, output: str) -> str:
    # Inputs are JSON-quoted data, not executable source or shell arguments.
    return "SOURCE = " + json.dumps(path) + "\nOUTPUT = " + json.dumps(output) + "\n" + _PROGRAM


_PROGRAM = r'''
import hashlib
import io
import json
import math
from pathlib import Path
import subprocess
import time
import re
from PIL import Image, ImageDraw, ImageOps, ImageStat

started = time.monotonic()

root = Path.cwd().resolve()
source = (root / SOURCE).resolve()
target = (root / OUTPUT).resolve()
if not source.is_relative_to(root) or not target.is_relative_to(root):
    raise ValueError("Path outside workspace")
if not source.is_file() or source.stat().st_size > 32 * 1024**2:
    raise ValueError("Video missing or exceeds review bound")
def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()
before = digest(source)
probe = json.loads(subprocess.check_output(
    ["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
     "-format_whitelist", "mov,matroska,webm", "-show_streams", "-show_format", "-of", "json", str(source)],
    timeout=8))
v = next(s for s in probe["streams"] if s["codec_type"] == "video")
duration = float(probe["format"]["duration"])
if not math.isfinite(duration) or not 0 < duration <= 3600:
    raise ValueError("Unsupported video duration")
if not 0 < int(v["width"]) <= 4096 or not 0 < int(v["height"]) <= 4096:
    raise ValueError("Unsupported frame dimensions")
# Sample six labelled positions, preserving aspect ratio. No full-video quality claim.
# Sample the video stream, not the potentially longer audio/container timeline.
# The last nominal frame is before the duration endpoint.
try:
    from fractions import Fraction
    fps = float(Fraction(v.get("avg_frame_rate", "0/1")))
except (ValueError, ZeroDivisionError):
    fps = 0
try:
    picture_duration = float(v.get("duration", duration))
except (TypeError, ValueError):
    picture_duration = duration
if not math.isfinite(picture_duration) or picture_duration <= 0:
    picture_duration = duration
last = max(0, min(duration, picture_duration) - (1/fps if fps > 0 else 0.1))
targets = [last * p for p in (0.0, 0.20, 0.40, 0.60, 0.80, 1.0)]
positions = []
frame_stats = []
sheet = Image.new("RGB", (1200, 780), (25, 25, 25))
draw = ImageDraw.Draw(sheet)
for i, requested in enumerate(targets):
    # Sparse or variable frame-rate streams can have no frame after a seek.
    # Retry earlier and report the decoded frame PTS, not the requested offset.
    for seek in dict.fromkeys((requested, max(0, requested-2/max(fps, 1)), 0.0)):
        remaining = 40 - (time.monotonic()-started)
        if remaining <= 0:
            raise TimeoutError("Video frame sampling budget exhausted")
        result = subprocess.run([
            "ffmpeg", "-nostdin", "-v", "info", "-nostats", "-threads", "1",
            "-ss", str(seek), "-copyts", "-protocol_whitelist", "file,pipe",
            "-format_whitelist", "mov,matroska,webm", "-i", str(source), "-map", "0:v:0",
            "-frames:v", "1", "-vf", "showinfo,scale=590:230:force_original_aspect_ratio=decrease",
            "-f", "image2pipe", "-vcodec", "png", "-threads", "1", "-"
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=min(6, remaining), check=True)
        stamp = re.search(r"pts_time:([-+0-9.eE]+)", result.stderr.decode("utf-8", "replace"))
        if result.stdout and stamp:
            ts = float(stamp.group(1))
            if not math.isfinite(ts):
                raise ValueError("Invalid decoded frame timestamp")
            with Image.open(io.BytesIO(result.stdout)) as decoded:
                frame = decoded.convert("RGB")
            break
    else:
        raise ValueError("No decodable video frame at sample position")
    positions.append(ts)
    frame = ImageOps.contain(frame, (590, 230))
    gray = frame.convert('L')
    stats = ImageStat.Stat(gray)
    frame_stats.append({'time_seconds': ts, 'mean_luma': round(stats.mean[0], 2),
                        'luma_stddev': round(stats.stddev[0], 2),
                        'near_uniform': stats.stddev[0] < 2.0})
    x, y = (i%2)*600, (i//2)*260
    sheet.paste(frame, (x+(600-frame.width)//2, y+(230-frame.height)//2))
    draw.text((x+8, y+234), f"{ts:.2f}s", fill="white")
# Bounded full-stream decode and signal diagnostics. A timeout is reported,
# never treated as success. Silence/black intervals can be intentional.
audio = next((s for s in probe["streams"] if s["codec_type"] == "audio"), None)
decode = {"status": "not_checked", "black_intervals": [], "silence_intervals": []}
budget = min(18, 44 - (time.monotonic() - started))
if budget >= 2:
    command = ["ffmpeg", "-nostdin", "-v", "info", "-xerror", "-threads", "1",
               "-filter_threads", "1", "-protocol_whitelist", "file,pipe",
               "-format_whitelist", "mov,matroska,webm", "-i", str(source),
               "-map", "0:v:0", "-vf", "blackdetect=d=0.3:pix_th=0.10"]
    if audio:
        command += ["-map", "0:a:0", "-af", "silencedetect=n=-45dB:d=0.5"]
    command += ["-f", "null", "-"]
    try:
        result = subprocess.run(command, stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, timeout=budget, check=False)
        log = result.stderr.decode("utf-8", "replace")
        decode["status"] = "passed" if result.returncode == 0 else "failed"
        decode["black_intervals"] = [
            {"start": float(a), "end": float(b)}
            for a,b in re.findall(r"black_start:([0-9.]+) black_end:([0-9.]+)", log)[:30]]
        decode["silence_intervals"] = [
            {"start": float(a), "end": float(b)}
            for a,b in list(zip(re.findall(r"silence_start: ([0-9.]+)", log),
                           re.findall(r"silence_end: ([0-9.]+)", log)))[:30]]
    except subprocess.TimeoutExpired:
        decode["status"] = "timeout"
def stream_duration(stream):
    try:
        value = float(stream.get("duration"))
        return value if math.isfinite(value) else None
    except (ValueError, TypeError):
        return None
video_duration = stream_duration(v)
audio_duration = stream_duration(audio) if audio else None
if digest(source) != before:
    raise ValueError("Video changed during review")
# Exclusive creation avoids overwriting user files.
with target.open("xb") as f:
    sheet.save(f, format="JPEG", quality=85)
print(json.dumps({"path": OUTPUT, "source_sha256": before,
                  "image_sha256": digest(target), "duration_seconds": duration,
                  "width": int(v["width"]), "height": int(v["height"]),
                  "has_audio": any(s["codec_type"] == "audio" for s in probe["streams"]),
                  "sample_times": positions, "sample_target_offsets": targets,
                  "distinct_sample_count": len(set(positions)), "frame_stats": frame_stats,
                  "decode": decode, "video_stream_duration": video_duration,
                  "audio_stream_duration": audio_duration,
                  "audio_video_duration_difference": abs(audio_duration-video_duration)
                     if audio_duration is not None and video_duration is not None else None}))
'''
