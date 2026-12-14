"""Real CPU media tests, independent of provider credentials or sandbox deployment."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from agent_platform.video_review import video_review_program

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
                                reason="requires FFmpeg and ffprobe")


@pytest.mark.parametrize("fps,video_seconds,audio_seconds,distinct", [
    (12, 2, 2, 6), (1, 2, None, 2), (12, 1, 3, 6),
])
def test_sampling_respects_video_timeline(tmp_path, fps, video_seconds, audio_seconds, distinct):
    pytest.importorskip("PIL")
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
               f"color=black:s=160x120:r={fps}:d={video_seconds}"]
    if audio_seconds:
        command += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                    "-c:a", "aac", "-t", str(audio_seconds)]
    command += ["-c:v", "mpeg4", str(tmp_path/"input.mp4")]
    subprocess.run(command, check=True, timeout=20)
    output = subprocess.check_output([sys.executable, "-c",
        video_review_program("input.mp4", "preview.jpg")], cwd=tmp_path,
        text=True, timeout=55)
    report = json.loads(output)
    assert report["decode"]["status"] == "passed"
    assert len(report["sample_times"]) == 6
    assert report["distinct_sample_count"] == distinct
    assert min(report["sample_times"]) == 0
    assert max(report["sample_times"]) < video_seconds
    if audio_seconds:
        assert report["has_audio"]
        assert abs(report["audio_video_duration_difference"] -
                   abs(audio_seconds-video_seconds)) < 0.1
        assert report["decode"]["silence_intervals"]
    assert (tmp_path/"preview.jpg").is_file()


def test_playlist_disguised_as_video_rejected(tmp_path):
    (tmp_path/"input.mp4").write_text("#EXTM3U\n#EXTINF:10,\nhttps://example.invalid/clip.ts\n")
    result = subprocess.run([sys.executable, "-c", video_review_program("input.mp4","preview.jpg")],
                            cwd=tmp_path, capture_output=True, timeout=20)
    assert result.returncode != 0
    assert not (tmp_path/"preview.jpg").exists()
