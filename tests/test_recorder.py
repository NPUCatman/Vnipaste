from __future__ import annotations

import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from vnipaste.recorder import (
    Recorder,
    build_command,
    find_ffmpeg,
    pick_encoder,
    unique_output_path,
)
from vnipaste.screen import ScreenRect


def test_build_command_contains_key_arguments(tmp_path):
    cmd = build_command(Path("ffmpeg.exe"), tmp_path / "out.mp4", 640, 360, 30, 20, "veryfast")
    joined = " ".join(cmd)
    assert "-f rawvideo" in joined
    assert "-pix_fmt bgra" in joined
    assert "640x360" in joined
    assert "-framerate 30" in joined
    assert "-c:v libx264" in joined
    assert "-movflags +faststart" in joined
    assert str(tmp_path / "out.mp4") in joined


def test_unique_output_path(tmp_path):
    when = datetime(2026, 1, 2, 3, 4, 5)
    first = unique_output_path(tmp_path, when)
    assert first.name == "Vnipaste_20260102_030405.mp4"
    first.write_bytes(b"x")
    second = unique_output_path(tmp_path, when)
    assert second.name == "Vnipaste_20260102_030405_1.mp4"


def test_recorder_produces_valid_mp4(tmp_path):
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        pytest.skip("ffmpeg not installed")
    try:
        encoder = pick_encoder(ffmpeg)
    except Exception as exc:
        pytest.skip(str(exc))
    output = tmp_path / "clip.mp4"
    recorder = Recorder(ScreenRect(120, 120, 320, 200), output, ffmpeg, fps=30, crf=24)
    recorder.start()
    import time

    time.sleep(1.4)
    result = recorder.stop()
    assert result.path.exists()
    assert result.size_bytes > 1024
    assert result.frames >= 20
    assert 0.8 <= result.duration <= 2.5
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        probe = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=codec_name,width,height",
                "-of",
                "default=nw=1",
                str(output),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert probe.returncode == 0
        assert "codec_name=h264" in probe.stdout
        assert "width=320" in probe.stdout
        assert "height=200" in probe.stdout
