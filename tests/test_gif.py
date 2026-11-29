from __future__ import annotations

import time

import pytest

from vnipaste.gif import convert_to_gif
from vnipaste.recorder import Recorder, find_ffmpeg, pick_encoder
from vnipaste.screen import ScreenRect


def test_mp4_to_gif(tmp_path):
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        pytest.skip("ffmpeg not installed")
    try:
        encoder = pick_encoder(ffmpeg)
    except Exception as exc:
        pytest.skip(str(exc))
    source = tmp_path / "source.mp4"
    recorder = Recorder(ScreenRect(80, 80, 320, 200), source, ffmpeg, fps=20, crf=26, encoder=encoder)
    recorder.start()
    time.sleep(1.2)
    result = recorder.stop()
    assert source.exists() and result.size_bytes > 0

    output = tmp_path / "out.gif"
    gif = convert_to_gif(
        ffmpeg,
        source,
        output,
        result.width,
        result.height,
        max_width=240,
        fps=8,
        colors=64,
        max_bytes=5 * 1024 * 1024,
    )
    assert output.exists()
    assert gif.width == 240
    assert gif.height == 150
    assert output.stat().st_size == gif.size_bytes
    assert output.stat().st_size > 128
    header = output.read_bytes()[:6]
    assert header in (b"GIF87a", b"GIF89a")
    assert not gif.over_limit
