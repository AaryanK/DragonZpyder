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
from PIL import Image, ImageDraw, ImageOps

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
    x, y = (i%2)*600, (i//2)*260
    sheet.paste(frame, (x+(600-frame.width)//2, y+(230-frame.height)//2))
    draw.text((x+8, y+234), f"{ts:.2f}s", fill="white")
if digest(source) != before:
    raise ValueError("Video changed during review")
# Exclusive creation avoids overwriting user files.
with target.open("xb") as f:
    sheet.save(f, format="JPEG", quality=85)
print(json.dumps({"path": OUTPUT, "source_sha256": before,
                  "image_sha256": digest(target), "duration_seconds": duration,
                  "width": int(v["width"]), "height": int(v["height"]),
                  "has_audio": any(s["codec_type"] == "audio" for s in probe["streams"]),
                  "sample_times": positions}))
'''
