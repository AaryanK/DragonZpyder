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
    ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(source)],
    timeout=8))
v = next(s for s in probe["streams"] if s["codec_type"] == "video")
duration = float(probe["format"]["duration"])
if not math.isfinite(duration) or not 0 < duration <= 3600:
    raise ValueError("Unsupported video duration")
if not 0 < int(v["width"]) <= 4096 or not 0 < int(v["height"]) <= 4096:
    raise ValueError("Unsupported frame dimensions")
# Sample six labelled positions, preserving aspect ratio. No full-video quality claim.
positions = [duration * p for p in (0.02, 0.20, 0.40, 0.60, 0.80, 0.95)]
frame_stats = []
sheet = Image.new("RGB", (1200, 780), (25, 25, 25))
draw = ImageDraw.Draw(sheet)
for i, ts in enumerate(positions):
    data = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-threads", "1",
        "-ss", str(ts), "-i", str(source), "-frames:v", "1",
        "-vf", "scale=590:230:force_original_aspect_ratio=decrease",
        "-f", "image2pipe", "-vcodec", "png", "-threads", "1", "-"
    ], timeout=6)
    with Image.open(io.BytesIO(data)) as decoded:
        frame = decoded.convert("RGB")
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
               "-filter_threads", "1", "-i", str(source),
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
                  "sample_times": positions, "frame_stats": frame_stats,
                  "decode": decode, "video_stream_duration": video_duration,
                  "audio_stream_duration": audio_duration,
                  "audio_video_duration_difference": abs(audio_duration-video_duration)
                     if audio_duration is not None and video_duration is not None else None}))
'''
