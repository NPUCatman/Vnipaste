from __future__ import annotations

import logging
import os
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

from .paths import LOG_DIR, app_root
from .screen import ScreenRect

log = logging.getLogger(__name__)

CREATE_NO_WINDOW = 0x08000000


class RecorderError(RuntimeError):
    pass


@dataclass
class RecordingResult:
    path: Path
    width: int
    height: int
    fps: int
    duration: float
    frames: int
    size_bytes: int
    mode: str = "video"
    note: str = ""


def find_ffmpeg(configured: str = "") -> Path | None:
    candidates: list[Path] = []
    if configured:
        candidates.append(Path(os.path.expandvars(os.path.expanduser(configured))))
    root = app_root()
    candidates.extend(
        [
            root / "bin" / "ffmpeg.exe",
            root / "tools" / "ffmpeg.exe",
            root / "ffmpeg.exe",
        ]
    )
    found = shutil.which("ffmpeg")
    if found:
        candidates.append(Path(found))
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate.resolve()
        except OSError:
            continue
    return None


def probe_ffmpeg(ffmpeg: Path) -> str:
    """Return the first line of `ffmpeg -version`, raising on failure."""
    try:
        proc = subprocess.run(
            [str(ffmpeg), "-hide_banner", "-version"],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RecorderError(f"无法运行 ffmpeg：{exc}") from exc
    if proc.returncode != 0:
        raise RecorderError(f"ffmpeg 启动失败：{proc.stderr.strip()[:300]}")
    return (proc.stdout or proc.stderr).splitlines()[0] if (proc.stdout or proc.stderr) else "ffmpeg"


def pick_encoder(ffmpeg: Path) -> str:
    """Prefer libx264, fall back to Media Foundation's H.264 encoder."""
    try:
        proc = subprocess.run(
            [str(ffmpeg), "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=CREATE_NO_WINDOW,
        )
        output = proc.stdout + proc.stderr
    except (OSError, subprocess.TimeoutExpired):
        return "libx264"
    if "libx264" in output:
        return "libx264"
    if "h264_mf" in output:
        return "h264_mf"
    raise RecorderError("当前 ffmpeg 没有 H.264 编码器（需要 libx264 或 h264_mf）")


def build_command(
    ffmpeg: Path,
    output: Path,
    width: int,
    height: int,
    fps: int,
    crf: int,
    preset: str,
    encoder: str = "libx264",
) -> list[str]:
    command = [
        str(ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostats",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgra",
        "-video_size",
        f"{width}x{height}",
        "-framerate",
        str(fps),
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        encoder,
        "-pix_fmt",
        "yuv420p",
        "-preset",
        preset,
        "-crf",
        str(crf),
        "-movflags",
        "+faststart",
        "-y",
        str(output),
    ]
    return command


def unique_output_path(
    directory: Path, when: datetime | None = None, prefix: str = "Vnipaste", suffix: str = ".mp4"
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    when = when or datetime.now()
    base = f"{prefix}_{when:%Y%m%d_%H%M%S}"
    candidate = directory / f"{base}{suffix}"
    index = 1
    while candidate.exists():
        candidate = directory / f"{base}_{index}{suffix}"
        index += 1
    return candidate


class Recorder:
    """Records a physical-pixel region into an H.264 MP4 via ffmpeg stdin."""

    def __init__(
        self,
        region: ScreenRect,
        output: Path,
        ffmpeg: Path,
        fps: int = 30,
        crf: int = 20,
        preset: str = "veryfast",
        encoder: str = "libx264",
    ) -> None:
        self.region = ScreenRect(region.x, region.y, max(2, region.width // 2 * 2), max(2, region.height // 2 * 2))
        self.output = output
        self.ffmpeg = ffmpeg
        self.fps = fps
        self.crf = crf
        self.preset = preset
        self.encoder = encoder
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._process: subprocess.Popen[bytes] | None = None
        self._stderr: BinaryIO | None = None
        self._stderr_path = LOG_DIR / f"ffmpeg_{datetime.now():%Y%m%d_%H%M%S}.log"
        self._frames = 0
        self._error: BaseException | None = None
        self._last_frame: bytes | None = None
        self._started_at = 0.0
        self._stopped_at = 0.0
        self._log_tail = ""

    @property
    def frames(self) -> int:
        return self._frames

    @property
    def elapsed(self) -> float:
        if not self._started_at:
            return 0.0
        end = self._stopped_at or time.perf_counter()
        return max(0.0, end - self._started_at)

    def start(self) -> None:
        if self._thread is not None:
            raise RecorderError("录制已经开始")
        self.output.parent.mkdir(parents=True, exist_ok=True)
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        self._stderr = open(self._stderr_path, "wb")
        command = build_command(
            self.ffmpeg,
            self.output,
            self.region.width,
            self.region.height,
            self.fps,
            self.crf,
            self.preset,
            self.encoder,
        )
        log.info("Starting ffmpeg: %s", subprocess.list2cmdline(command))
        try:
            self._process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=self._stderr,
                creationflags=CREATE_NO_WINDOW,
            )
        except OSError as exc:
            self._close_stderr()
            raise RecorderError(f"无法启动 ffmpeg：{exc}") from exc
        self._started_at = time.perf_counter()
        self._thread = threading.Thread(target=self._run, name="VnipasteRecorder", daemon=True)
        self._thread.start()

    def _write(self, data: bytes) -> None:
        process = self._process
        if process is None or process.stdin is None:
            raise RecorderError("ffmpeg 管道不可用")
        if process.poll() is not None:
            raise RecorderError("ffmpeg 意外退出")
        try:
            process.stdin.write(data)
        except (BrokenPipeError, OSError) as exc:
            raise RecorderError("写入 ffmpeg 失败，编码器可能已退出") from exc

    def _run(self) -> None:
        import mss

        try:
            with mss.mss() as sct:
                monitor = self.region.to_mss()
                started = self._started_at
                sent = 0
                while not self._stop.is_set():
                    target = int((time.perf_counter() - started) * self.fps)
                    if target <= sent:
                        time.sleep(min(0.005, max(0.0, (sent + 1) / self.fps - (time.perf_counter() - started))))
                        continue
                    shot = sct.grab(monitor)
                    frame = bytes(shot.bgra)
                    if len(frame) != self.region.width * self.region.height * 4:
                        raise RecorderError("截屏尺寸异常")
                    self._last_frame = frame
                    self._write(frame)
                    sent += 1
                    self._frames = sent
                    # Keep the clip close to wall-clock time when a frame takes too long.
                    missing = min(max(0, int((time.perf_counter() - started) * self.fps) - sent), 4)
                    for _ in range(missing):
                        self._write(frame)
                        sent += 1
                        self._frames = sent
                self._frames = sent
                # Pad a short tail so the file's duration matches the visible timer.
                if self._last_frame is not None:
                    elapsed = time.perf_counter() - started
                    wanted = min(int(elapsed * self.fps), sent + self.fps * 2)
                    for _ in range(max(0, wanted - sent)):
                        self._write(self._last_frame)
                        sent += 1
                self._frames = sent
        except BaseException as exc:  # keep the error for stop()
            self._error = exc
            log.exception("Capture loop failed")
            self._stop.set()
        finally:
            try:
                if self._process is not None and self._process.stdin is not None:
                    self._process.stdin.close()
            except OSError:
                pass

    def stop(self) -> RecordingResult:
        if self._process is None or self._thread is None:
            raise RecorderError("录制尚未开始")
        self._stopped_at = time.perf_counter()
        self._stop.set()
        self._thread.join(timeout=8)
        if self._thread.is_alive():
            log.warning("Recorder thread did not stop in time; terminating ffmpeg")
            self._process.kill()
        try:
            if self._process.stdin is not None and not self._process.stdin.closed:
                self._process.stdin.close()
        except OSError:
            pass
        try:
            returncode = self._process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self._process.kill()
            returncode = self._process.wait(timeout=5)
        self._close_stderr()
        if self._error is not None:
            raise RecorderError(f"录制失败：{self._error}")
        if returncode != 0:
            raise RecorderError(f"ffmpeg 编码失败（退出码 {returncode}）{self._stderr_tail()}")
        if not self.output.exists() or self.output.stat().st_size < 1024:
            raise RecorderError("没有生成有效的视频文件" + self._stderr_tail())
        duration = self.elapsed
        return RecordingResult(
            path=self.output,
            width=self.region.width,
            height=self.region.height,
            fps=self.fps,
            duration=duration,
            frames=self._frames,
            size_bytes=self.output.stat().st_size,
        )

    def abort(self) -> None:
        self._stop.set()
        process = self._process
        if process is not None and process.poll() is None:
            try:
                process.kill()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=3)
        self._close_stderr()
        try:
            if self.output.exists() and self.output.stat().st_size == 0:
                self.output.unlink()
        except OSError:
            pass

    def _close_stderr(self) -> None:
        if self._stderr is not None:
            try:
                self._stderr.close()
            except OSError:
                pass
            self._stderr = None
        try:
            if self._stderr_path.exists():
                self._log_tail = self._stderr_path.read_text(encoding="utf-8", errors="replace")[-1200:]
        except OSError:
            self._log_tail = ""

    def _stderr_tail(self) -> str:
        return f"：{self._log_tail.strip()}" if self._log_tail.strip() else ""
