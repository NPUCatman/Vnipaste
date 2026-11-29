from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .recorder import CREATE_NO_WINDOW, RecorderError

log = logging.getLogger(__name__)


@dataclass
class GifResult:
    path: Path
    width: int
    height: int
    size_bytes: int
    fps: int
    over_limit: bool = False


def convert_to_gif(
    ffmpeg: Path,
    source: Path,
    output: Path,
    source_width: int,
    source_height: int,
    *,
    max_width: int = 480,
    fps: int = 12,
    colors: int = 128,
    max_bytes: int = 6 * 1024 * 1024,
) -> GifResult:
    """Convert an MP4 to a looped GIF, shrinking until it fits the size budget."""
    if source_width <= 0 or source_height <= 0:
        raise RecorderError("源视频尺寸无效")
    attempts: list[tuple[int, int, int]] = []
    for factor, rate_delta, color_cap in ((1.0, 0, colors), (0.8, -2, 96), (0.62, -4, 64), (0.46, -6, 48)):
        width = max(120, int(max_width * factor))
        rate = max(6, fps + rate_delta)
        color_count = max(16, min(colors, color_cap))
        if (width, rate, color_count) not in attempts:
            attempts.append((width, rate, color_count))

    last: GifResult | None = None
    for width, rate, color_count in attempts:
        target_width = min(width, source_width)
        target_height = max(2, round(source_height * target_width / source_width))
        target_width = max(2, target_width)
        filters = (
            f"fps={rate},scale={target_width}:{target_height}:flags=lanczos,"
            f"split[s0][s1];[s0]palettegen=max_colors={color_count}:stats_mode=diff[p];"
            f"[s1][p]paletteuse=dither=bayer:bayer_scale=3"
        )
        command = [
            str(ffmpeg),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-an",
            "-vf",
            filters,
            "-loop",
            "0",
            str(output),
        ]
        log.info("GIF encode %sx%s @%sfps colors=%s", target_width, target_height, rate, color_count)
        try:
            proc = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=180,
                creationflags=CREATE_NO_WINDOW,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RecorderError(f"GIF 编码失败：{exc}") from exc
        if proc.returncode != 0:
            if output.exists():
                output.unlink(missing_ok=True)
            raise RecorderError(f"GIF 编码失败：{(proc.stderr or '').strip()[-600:]}")
        if not output.exists() or output.stat().st_size < 128:
            raise RecorderError("没有生成有效的 GIF 文件")
        size = output.stat().st_size
        last = GifResult(
            path=output,
            width=target_width,
            height=target_height,
            size_bytes=size,
            fps=rate,
            over_limit=size > max_bytes,
        )
        log.info("GIF candidate %s bytes (limit %s)", size, max_bytes)
        if size <= max_bytes:
            return last
    if last is None:
        raise RecorderError("GIF 编码失败")
    return last
