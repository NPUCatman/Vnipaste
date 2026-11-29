from __future__ import annotations

import argparse
import ctypes
import logging
import logging.handlers
import os
import sys
import threading
from pathlib import Path

os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "0")
os.environ.setdefault("QT_SCALE_FACTOR", "1")

from PyQt5.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from . import APP_NAME, APP_ID, __version__
from .bar import MiniBar
from .clipboard import copy_file_to_clipboard
from .config import Config
from .editor import EditorWindow, PinWindow
from .gif import convert_to_gif
from .hud import RecordingBorder, RecordingHUD
from .native import (
    NativeService,
    WM_ACTIVATE,
    WM_QUIT_APP,
    WM_START_RECORDING,
    WM_STOP_RECORDING,
    find_control_window,
    send_control_message,
)
from .overlay import SelectionOverlay
from .paths import APP_DATA_DIR, CONFIG_PATH, LOG_DIR, LOG_PATH, ensure_dirs
from .recorder import (
    Recorder,
    RecorderError,
    RecordingResult,
    find_ffmpeg,
    pick_encoder,
    probe_ffmpeg,
    unique_output_path,
)
from .screen import ScreenRect, bring_to_front, make_even, set_dpi_awareness
from .startup import is_autostart_enabled, open_path, set_autostart
from .toast import Toast
from .tray import TrayIcon, app_icon
from .ui_utils import format_duration, format_size

log = logging.getLogger(__name__)


def setup_logging(level: str = "INFO") -> None:
    try:
        ensure_dirs()
        log_file = LOG_PATH
    except OSError:
        import tempfile

        log_file = Path(tempfile.gettempdir()) / APP_NAME / "logs" / "vnipaste.log"
        log_file.parent.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        logging.handlers.RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    ]
    if not getattr(sys, "frozen", False):
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )
    logging.getLogger("PIL").setLevel(logging.WARNING)


class Controller(QObject):
    recording_done = pyqtSignal(object)
    recording_failed = pyqtSignal(str)

    IDLE = "idle"
    SELECTING = "selecting"
    ARMING = "arming"
    RECORDING = "recording"
    FINALIZING = "finalizing"

    def __init__(self, app: QApplication, config: Config, first_run: bool = False) -> None:
        super().__init__()
        self.app = app
        self.cfg = config
        self._first_run = first_run
        self._shutting_down = False
        self._restarting_native = False
        self.state = self.IDLE
        self._recorder: Recorder | None = None
        self._pending_region: ScreenRect | None = None
        self._quit_when_finished = False
        self._last_path: Path | None = None
        self._pending_mode = "video"
        self._recording_mode = "video"
        self._editors: list[EditorWindow] = []
        self._pins: list[PinWindow] = []
        self._ffmpeg = find_ffmpeg(self.cfg.ffmpeg_path)
        self._encoder: str | None = None
        self._readiness_error = ""
        self._prepare_ffmpeg()

        self.overlay = SelectionOverlay()
        self.overlay.selected.connect(self._on_region_selected)
        self.overlay.cancelled.connect(self._on_selection_cancelled)
        self.hud = RecordingHUD()
        self.hud.stop_requested.connect(self.stop_recording)
        self.border = RecordingBorder()
        self.toast = Toast()
        self.bar = MiniBar() if self.cfg.show_floating_bar else None
        self.tray = TrayIcon(self)
        self.tray.screenshot_requested.connect(lambda: self.start_selection("screenshot"))
        self.tray.video_requested.connect(lambda: self.start_selection("video"))
        self.tray.gif_requested.connect(lambda: self.start_selection("gif"))
        self.tray.open_folder_requested.connect(self.open_save_folder)
        self.tray.reload_requested.connect(self.reload_config)
        self.tray.autostart_toggled.connect(self._on_autostart_toggled)
        self.tray.edit_config_requested.connect(self.edit_config)
        self.tray.about_requested.connect(self.show_about)
        self.tray.quit_requested.connect(self.quit)
        if self.bar is not None:
            self.bar.screenshot_requested.connect(lambda: self._on_hotkey("screenshot"))
            self.bar.video_requested.connect(lambda: self._on_hotkey("video"))
            self.bar.gif_requested.connect(lambda: self._on_hotkey("gif"))
            self.bar.open_folder_requested.connect(self.open_save_folder)
            self.bar.edit_config_requested.connect(self.edit_config)
            self.bar.hotkey_status_requested.connect(self.show_hotkey_status)
            self.bar.quit_requested.connect(self.quit)

        self.native = NativeService(
            {
                "screenshot": self.cfg.screenshot_hotkey,
                "video": self.cfg.hotkey,
                "gif": self.cfg.gif_hotkey,
            },
            self,
        )
        self._connect_native()
        if not self.native.start():
            log.error("Native service failed to start")
        self._refresh_hotkey_ui()
        if not self._first_run:
            QTimer.singleShot(1600, self._show_conflicts_if_any)

        self._max_timer = QTimer(self)
        self._max_timer.setSingleShot(True)
        self._max_timer.timeout.connect(self._on_max_duration)
        self.recording_done.connect(self._on_recording_done)
        self.recording_failed.connect(self._on_recording_failed)
        self._hotkey_timer = QTimer(self)
        self._hotkey_timer.setInterval(3000)
        self._hotkey_timer.timeout.connect(self._check_hotkey_health)
        self._hotkey_timer.start()

        self.tray.show()
        log.info(
            "Tray: available=%s visible=%s iconNull=%s",
            QSystemTrayIcon.isSystemTrayAvailable(),
            self.tray.isVisible(),
            self.tray.icon().isNull(),
        )
        QTimer.singleShot(900, lambda: log.info("Tray after 900ms: visible=%s", self.tray.isVisible()))
        self.tray.set_autostart_checked(is_autostart_enabled())
        if self.bar is not None:
            self.bar.show_bar()
        QTimer.singleShot(500, self._show_ready_toast)

    def _connect_native(self) -> None:
        self.native.hotkey_pressed.connect(self._on_hotkey)
        self.native.hotkey_restored.connect(self._on_hotkey_restored)
        self.native.start_requested.connect(self._on_control_start)
        self.native.stop_requested.connect(self._on_control_stop)
        self.native.activate_requested.connect(self._on_control_activate)
        self.native.quit_requested.connect(self.quit)
        self.native.failed.connect(self._on_native_failed)

    # ------------------------------------------------------------------ setup
    def _prepare_ffmpeg(self) -> None:
        if self._ffmpeg is None:
            self._readiness_error = "未找到 ffmpeg，请先安装 ffmpeg 或把 ffmpeg.exe 放到程序的 bin 目录。"
            log.error(self._readiness_error)
            return
        try:
            version = probe_ffmpeg(self._ffmpeg)
            self._encoder = pick_encoder(self._ffmpeg)
            log.info("Using %s (encoder=%s)", version, self._encoder)
        except RecorderError as exc:
            self._readiness_error = str(exc)
            log.error("ffmpeg check failed: %s", exc)

    @property
    def ready(self) -> bool:
        return bool(self._ffmpeg and self._encoder and not self._readiness_error)

    def _show_ready_toast(self) -> None:
        if self.state != self.IDLE:
            return
        failed = self._failed_hotkey_modes()
        if failed:
            self.tray.set_status(f"{APP_NAME} · 部分快捷键被占用")
            self.toast.show_message(
                f"{APP_NAME} 已就绪（部分快捷键被占用）",
                "点击右下角悬浮条仍可使用；被占用的键会每 3 秒自动重试",
                kind="warning",
                duration_ms=7000,
            )
            return
        if not self.ready:
            self.tray.set_status(f"{APP_NAME} · 截图可用，录制需要 ffmpeg")
            self.toast.show_message(
                "截图可用，录制暂不可用",
                self._readiness_error or "未找到 ffmpeg；F1 截图不受影响",
                kind="warning",
                duration_ms=9000,
            )
            return
        self.toast.show_message(
            f"{APP_NAME} 已就绪",
            f"{self.cfg.screenshot_hotkey} 截图 · {self.cfg.hotkey} 视频 · {self.cfg.gif_hotkey} GIF",
            duration_ms=3600,
        )

    def _hotkey_entries(self) -> list[tuple[str, str, str]]:
        return [
            ("screenshot", "截图", self.cfg.screenshot_hotkey),
            ("video", "视频", self.cfg.hotkey),
            ("gif", "GIF", self.cfg.gif_hotkey),
        ]

    def _failed_hotkey_modes(self) -> list[str]:
        return [mode for mode, _label, _key in self._hotkey_entries() if not self.native.hotkey_ok.get(mode, False)]

    def _refresh_hotkey_ui(self) -> None:
        failed_labels = [
            f"{label} {key}"
            for mode, label, key in self._hotkey_entries()
            if not self.native.hotkey_ok.get(mode, False)
        ]
        if self.bar is not None:
            self.bar.set_hotkey_warning(failed_labels)

    def _check_hotkey_health(self) -> None:
        if self._shutting_down:
            return
        if not self.native.alive:
            log.warning("Native hotkey thread is not alive; restarting")
            self._restart_native()
            return
        if self._failed_hotkey_modes():
            self.native.retry_failed()
            self._refresh_hotkey_ui()

    def _restart_native(self) -> None:
        if self._restarting_native or self._shutting_down:
            return
        self._restarting_native = True
        try:
            self.native.stop()
            self.native.deleteLater()
            self.native = NativeService(
                {
                    "screenshot": self.cfg.screenshot_hotkey,
                    "video": self.cfg.hotkey,
                    "gif": self.cfg.gif_hotkey,
                },
                self,
            )
            self._connect_native()
            if self.native.start():
                self.toast.show_message("后台热键已恢复", "F1/F2/F3 已重新注册", duration_ms=2600)
            self._refresh_hotkey_ui()
        finally:
            self._restarting_native = False

    def _on_hotkey_restored(self, mode: str) -> None:
        label = {"screenshot": "截图", "video": "视频", "gif": "GIF"}.get(mode, mode)
        key = {
            "screenshot": self.cfg.screenshot_hotkey,
            "video": self.cfg.hotkey,
            "gif": self.cfg.gif_hotkey,
        }.get(mode, "")
        log.info("Hotkey restored: %s %s", label, key)
        self._refresh_hotkey_ui()
        self.toast.show_message("快捷键已恢复", f"{label} {key} 现在可以用了", duration_ms=2600)

    def _show_conflicts_if_any(self) -> None:
        if self._failed_hotkey_modes():
            self.show_hotkey_status()

    def show_hotkey_status(self) -> None:
        if getattr(self, "_hotkey_dialog_open", False):
            return
        self._hotkey_dialog_open = True
        box = QMessageBox()
        box.setWindowFlags(box.windowFlags() | Qt.WindowStaysOnTopHint)
        box.setWindowModality(Qt.ApplicationModal)
        box.setWindowTitle("快捷键状态")
        box.setWindowIcon(app_icon())
        box.setIconPixmap(app_icon().pixmap(64, 64))
        box.setTextFormat(Qt.RichText)
        lines = []
        any_failed = False
        for mode, label, key in self._hotkey_entries():
            if self.native.hotkey_ok.get(mode, False):
                lines.append(f"✓ <b>{key}</b> · {label}")
            else:
                any_failed = True
                lines.append(f"⚠ <b>{key}</b> · {label} —— 被其他程序占用")
        lines.append("")
        if any_failed:
            lines.append("被占用的键每 3 秒自动重试；退出占用它的程序后会自动恢复。")
            lines.append("右下角悬浮条始终可以直接截图/录制。")
            box.setText("<b>有快捷键暂不可用</b>")
        else:
            lines.append("三个全局快捷键都在后台线程中注册，正常常驻。")
            box.setText("<b>快捷键正常</b>")
        box.setInformativeText("<br>".join(lines))
        config_button = box.addButton("打开配置", QMessageBox.AcceptRole)
        box.addButton("关闭", QMessageBox.RejectRole)
        QTimer.singleShot(0, lambda: (bring_to_front(int(box.winId())), box.raise_(), box.activateWindow()))
        box.exec_()
        self._hotkey_dialog_open = False
        if box.clickedButton() is config_button:
            self.edit_config()

    # ------------------------------------------------------------------ actions
    def _on_hotkey(self, mode: str) -> None:
        if self.state == self.IDLE:
            self.start_selection(mode)
        elif self.state in (self.SELECTING, self.ARMING):
            self._cancel_selection()
        elif self.state == self.RECORDING:
            self.stop_recording()
        elif self.state == self.FINALIZING:
            self.toast.show_message("正在保存", "请稍候，文件正在封装", duration_ms=1600)

    def _cancel_selection(self) -> None:
        self._pending_mode = "video"
        if self.state == self.ARMING:
            self._cancel_arming()
        if self.state == self.SELECTING:
            self.overlay.cancel()

    def toggle(self) -> None:
        if self.state == self.IDLE:
            self.start_selection("video")
        elif self.state in (self.SELECTING, self.ARMING):
            self._cancel_selection()
        elif self.state == self.RECORDING:
            self.stop_recording()
        elif self.state == self.FINALIZING:
            self.toast.show_message("正在保存视频", "请稍候，编码器正在封装 MP4", kind="success", duration_ms=1800)

    def start_selection(self, mode: str = "video") -> None:
        if self.state != self.IDLE:
            return
        if mode != "screenshot" and not self.ready:
            self.toast.show_message(
                "无法开始录制",
                self._readiness_error or "ffmpeg 尚未就绪",
                kind="error",
                duration_ms=8000,
            )
            return
        self._pending_mode = mode
        self.toast.hide()
        self._set_bar_visible(False)
        labels = {"screenshot": "拖动框选截图区域", "video": "拖动框选录制区域", "gif": "拖动框选 GIF 区域"}
        self.tray.set_status(f"{APP_NAME} · {labels.get(mode, '拖动框选')}")
        self.state = self.SELECTING
        if not self.overlay.start(mode):
            self.state = self.IDLE
            self.tray.set_recording(False)
            self._set_bar_visible(True)
            self.toast.show_message("无法读取屏幕", "请检查屏幕访问权限后重试", kind="error")

    def _set_bar_visible(self, visible: bool) -> None:
        if self.bar is None:
            return
        if visible:
            self.bar.show_bar()
        else:
            self.bar.hide()

    def _on_region_selected(self, region: ScreenRect) -> None:
        if self.state != self.SELECTING:
            return
        mode = self._pending_mode
        image = self.overlay.image_for(region) if mode == "screenshot" else None
        self.overlay.finish()
        if mode == "screenshot":
            self.state = self.IDLE
            self._pending_region = None
            self.tray.set_recording(False)
            if image is None or image.width() != region.width or image.height() != region.height:
                try:
                    from .screen import grab_bgra

                    data, width, height = grab_bgra(region)
                    image = QImage(data, width, height, width * 4, QImage.Format_RGB32).copy()
                except Exception as exc:
                    self.toast.show_message("截图失败", str(exc), kind="error", duration_ms=7000)
                    log.exception("Could not capture screenshot")
                    return
            self._open_editor(image)
            self._set_bar_visible(True)
            return
        self.state = self.ARMING
        self._pending_region = region
        self.tray.set_status(f"{APP_NAME} · 即将开始录制")
        # Let the overlay disappear from the compositor before the first frame.
        QTimer.singleShot(140, self._begin_recording)

    def _open_editor(self, image: QImage) -> None:
        editor = EditorWindow(image, self.cfg.save_path)
        editor.pin_requested.connect(self._create_pin)
        editor.closed.connect(lambda ed=editor: self._remove_editor(ed))
        self._editors.append(editor)
        editor.show()
        editor.raise_()
        editor.activateWindow()
        self.tray.set_status(f"{APP_NAME} · 截图标注")
        log.info("Screenshot editor opened (%sx%s)", image.width(), image.height())

    def _remove_editor(self, editor: EditorWindow) -> None:
        if editor in self._editors:
            self._editors.remove(editor)

    def _create_pin(self, image: QImage) -> None:
        pin = PinWindow(image)
        self._pins.append(pin)
        pin.closed.connect(lambda p=pin: self._remove_pin(p))
        pin.show()
        pin.raise_()
        self.toast.show_message("已贴图", "拖动移动 · 滚轮缩放 · 双击或 Esc 关闭", duration_ms=2300)

    def _remove_pin(self, pin: PinWindow) -> None:
        if pin in self._pins:
            self._pins.remove(pin)

    def _cancel_arming(self) -> None:
        if self.state != self.ARMING:
            return
        self.state = self.IDLE
        self._pending_region = None
        self.tray.set_recording(False)
        self._set_bar_visible(True)
        log.info("Recording start cancelled during arming")

    def _begin_recording(self) -> None:
        if self.state != self.ARMING or self._pending_region is None:
            return
        mode = self._pending_mode
        region = make_even(self._pending_region)
        self._pending_region = None
        if region.width < 16 or region.height < 16:
            self.state = self.IDLE
            self.tray.set_recording(False)
            self.toast.show_message("选区太小", "请拖出至少 16 × 16 像素的区域", kind="error")
            return
        try:
            self.cfg.save_path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.state = self.IDLE
            self.tray.set_recording(False)
            self.toast.show_message(
                "保存目录不可用",
                f"{self.cfg.save_dir} · {exc}",
                kind="error",
                duration_ms=7000,
            )
            return
        prefix = "Vnipaste_GIF" if mode == "gif" else "Vnipaste"
        output = unique_output_path(self.cfg.save_path, prefix=prefix)
        assert self._ffmpeg is not None and self._encoder is not None
        recorder = Recorder(
            region,
            output,
            self._ffmpeg,
            fps=self.cfg.fps,
            crf=self.cfg.crf,
            preset=self.cfg.preset,
            encoder=self._encoder,
        )
        try:
            recorder.start()
        except (RecorderError, OSError) as exc:
            self.state = self.IDLE
            self.tray.set_recording(False)
            self.toast.show_message("录制启动失败", str(exc), kind="error", duration_ms=8000)
            log.exception("Could not start recorder")
            return
        self._recorder = recorder
        self._recording_mode = mode
        self.state = self.RECORDING
        self.hud.show_for(region, mode, self.cfg.gif_hotkey if mode == "gif" else self.cfg.hotkey)
        self.border.show_for(region)
        self.tray.set_recording(True, mode)
        kind = "GIF" if mode == "gif" else "视频"
        self.tray.set_status(f"{APP_NAME} · 正在录制{kind} {region.width}×{region.height}")
        self._max_timer.start(self.cfg.max_duration_seconds * 1000)
        log.info("Recording started: %s %s (%s)", output, region, mode)

    def stop_recording(self) -> None:
        if self.state != self.RECORDING or self._recorder is None:
            return
        mode = self._recording_mode
        self.state = self.FINALIZING
        recorder = self._recorder
        self._recorder = None
        self._max_timer.stop()
        self.hud.set_saving("正在转 GIF…" if mode == "gif" else "正在封装…")
        self.border.hide_border()
        self.tray.set_busy()
        log.info("Stopping recording (%s frames, %.1fs)", recorder.frames, recorder.elapsed)
        threading.Thread(
            target=self._stop_worker, args=(recorder, mode), name="VnipasteFinalize", daemon=True
        ).start()

    def _stop_worker(self, recorder: Recorder, mode: str) -> None:
        try:
            result = recorder.stop()
        except BaseException as exc:
            log.exception("Recording finalize failed")
            self.recording_failed.emit(str(exc))
            return
        if mode != "gif":
            result.mode = "video"
            self.recording_done.emit(result)
            return
        try:
            if self._ffmpeg is None:
                raise RecorderError("ffmpeg 不可用")
            gif_path = result.path.with_suffix(".gif")
            gif = convert_to_gif(
                self._ffmpeg,
                result.path,
                gif_path,
                result.width,
                result.height,
                max_width=self.cfg.gif_max_width,
                fps=self.cfg.gif_fps,
                colors=self.cfg.gif_colors,
                max_bytes=self.cfg.gif_max_mb * 1024 * 1024,
            )
        except BaseException as exc:
            log.exception("GIF conversion failed")
            self.recording_failed.emit(f"GIF 转换失败：{exc}；MP4 已保留：{result.path.name}")
            return
        try:
            result.path.unlink(missing_ok=True)
        except OSError:
            log.warning("Could not remove temporary MP4 %s", result.path)
        note = "GIF 超过目标大小" if gif.over_limit else ""
        self.recording_done.emit(
            RecordingResult(
                path=gif.path,
                width=gif.width,
                height=gif.height,
                fps=gif.fps,
                duration=result.duration,
                frames=0,
                size_bytes=gif.size_bytes,
                mode="gif",
                note=note,
            )
        )

    def _on_recording_done(self, result: RecordingResult) -> None:
        self.state = self.IDLE
        self.hud.hide_hud()
        self.border.hide_border()
        self.tray.reset_busy()
        self._max_timer.stop()
        self._last_path = result.path
        self._recording_mode = "video"
        self._set_bar_visible(True)
        copied = False
        if self.cfg.copy_to_clipboard:
            copied = copy_file_to_clipboard(result.path)
        summary = (
            f"{result.path.name} · {result.width}×{result.height} · "
            f"{format_duration(result.duration)} · {format_size(result.size_bytes)}"
        )
        if result.note:
            summary += f" · {result.note}"
        base_title = "GIF 表情包已生成" if result.mode == "gif" else "录制完成"
        if copied:
            title = f"{base_title} · 已复制到剪贴板"
            kind = "success"
        elif self.cfg.copy_to_clipboard:
            title = f"{base_title}，但复制失败"
            summary += " · 文件已保存，可手动复制"
            kind = "warning"
        else:
            title = base_title
            kind = "success"
        self.toast.show_message(title, summary, path=result.path, kind=kind, duration_ms=5000)
        self.tray.set_status(f"{APP_NAME} · 上次保存：{result.path.name}")
        log.info(
            "Recording saved: %s (%.2fs, %d frames, %d bytes, mode=%s)",
            result.path,
            result.duration,
            result.frames,
            result.size_bytes,
            result.mode,
        )
        if self.cfg.open_folder_after_save:
            open_path(result.path.parent)
        if self._quit_when_finished:
            QTimer.singleShot(100, self._shutdown)

    def _on_recording_failed(self, message: str) -> None:
        mode = self._recording_mode
        self.state = self.IDLE
        self.hud.hide_hud()
        self.border.hide_border()
        self.tray.reset_busy()
        self._max_timer.stop()
        self._recording_mode = "video"
        self._set_bar_visible(True)
        title = "GIF 生成失败" if mode == "gif" else "录制失败"
        self.toast.show_message(title, message, kind="error", duration_ms=8000)
        self.tray.show_toast(f"{APP_NAME} {title}", message)
        log.error("%s: %s", title, message)
        if self._quit_when_finished:
            QTimer.singleShot(100, self._shutdown)

    def _on_selection_cancelled(self) -> None:
        if self.state != self.SELECTING:
            return
        self.state = self.IDLE
        self._pending_mode = "video"
        self.tray.set_recording(False)
        self._set_bar_visible(True)
        log.info("Selection cancelled")

    def _on_max_duration(self) -> None:
        if self.state == self.RECORDING:
            log.info("Maximum duration reached; stopping recording")
            self.stop_recording()

    # ------------------------------------------------------------------ menu
    def open_save_folder(self) -> None:
        try:
            self.cfg.save_path.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        if self._last_path is not None and self._last_path.exists():
            open_path(self._last_path)
        else:
            open_path(self.cfg.save_path)

    def _on_autostart_toggled(self, enabled: bool) -> None:
        ok, error = set_autostart(enabled)
        actual = is_autostart_enabled()
        self.tray.set_autostart_checked(actual)
        if not ok or actual != enabled:
            self.toast.show_message(
                "开机自启设置失败",
                error or "无法写入启动快捷方式",
                kind="error",
                duration_ms=7000,
            )
        else:
            self.toast.show_message(
                "已开启开机自启" if enabled else "已关闭开机自启",
                "下次登录 Windows 时会自动运行" if enabled else "Vnipaste 不会随系统启动",
                duration_ms=2600,
            )

    def edit_config(self) -> None:
        try:
            if not CONFIG_PATH.exists():
                self.cfg.save()
            open_path(CONFIG_PATH)
            self.toast.show_message("配置文件已打开", "修改后请从托盘菜单选择“重新加载配置”", duration_ms=3500)
        except OSError as exc:
            self.toast.show_message("无法打开配置", str(exc), kind="error")

    def reload_config(self) -> None:
        if self.state not in (self.IDLE,):
            self.toast.show_message("暂时无法重载", "请先结束当前录制或取消选区", kind="warning")
            return
        old = self.cfg
        new = Config.load()
        if (
            new.hotkey != old.hotkey
            or new.screenshot_hotkey != old.screenshot_hotkey
            or new.gif_hotkey != old.gif_hotkey
        ):
            self.native.stop()
            self.native.deleteLater()
            self.native = NativeService(
                {
                    "screenshot": new.screenshot_hotkey,
                    "video": new.hotkey,
                    "gif": new.gif_hotkey,
                },
                self,
            )
            self._connect_native()
            if not self.native.start():
                self.toast.show_message(
                    "快捷键注册失败",
                    "部分快捷键不可用，可在配置中修改后重新加载",
                    kind="error",
                    duration_ms=6000,
                )
                return
        self.cfg = new
        self._ffmpeg = find_ffmpeg(self.cfg.ffmpeg_path)
        self._readiness_error = ""
        self._encoder = None
        self._prepare_ffmpeg()
        self.tray.set_autostart_checked(is_autostart_enabled())
        self.toast.show_message("配置已重新加载", f"快捷键 {self.cfg.hotkey} · {self.cfg.fps} fps", duration_ms=3000)

    def show_about(self) -> None:
        box = QMessageBox()
        box.setWindowTitle(f"关于 {APP_NAME}")
        box.setWindowIcon(app_icon())
        box.setIconPixmap(app_icon().pixmap(64, 64))
        box.setTextFormat(Qt.RichText)
        box.setText(f"<b>{APP_NAME}</b> {__version__}<br>F1 截图标注 / 贴图 · F2 录制 MP4 · F3 录制 GIF")
        box.setInformativeText(
            "<br>".join(
                [
                    f"截图：{self.cfg.screenshot_hotkey}",
                    f"MP4：{self.cfg.hotkey}",
                    f"GIF：{self.cfg.gif_hotkey}",
                    f"保存目录：{self.cfg.save_dir}",
                    f"MP4：H.264 · {self.cfg.fps} fps · CRF {self.cfg.crf}",
                    f"GIF：{self.cfg.gif_fps} fps · 最大宽 {self.cfg.gif_max_width}px · 目标 {self.cfg.gif_max_mb} MB",
                    "",
                    "开源地址：https://github.com/NPUCatman/Vnipaste",
                    "MIT License",
                ]
            )
        )
        box.setStandardButtons(QMessageBox.Ok)
        box.exec_()

    def _on_native_failed(self, message: str) -> None:
        log.error("Native service error: %s", message)
        self._refresh_hotkey_ui()
        self.tray.set_status(f"{APP_NAME} · 快捷键不可用")
        self.toast.show_message(
            "快捷键注册失败",
            f"{message}。点击右下角悬浮条仍可使用。",
            kind="error",
            duration_ms=9000,
        )

    def _on_control_start(self) -> None:
        if self.state == self.IDLE:
            self.start_selection()
        elif self.state == self.RECORDING:
            self.toast.show_message("正在录制", f"按 {self.cfg.hotkey} 停止并保存", duration_ms=2000)
        else:
            log.debug("Ignoring start request in state %s", self.state)

    def _on_control_stop(self) -> None:
        if self.state == self.RECORDING:
            self.stop_recording()
        elif self.state in (self.SELECTING, self.ARMING):
            self._cancel_arming()
            self.overlay.cancel()

    def _on_control_activate(self) -> None:
        self.native.retry_failed()
        self._set_bar_visible(True)
        self._refresh_hotkey_ui()
        self.toast.show_message(
            f"{APP_NAME} 已在运行",
            f"F1 截图 · F2 视频 · F3 GIF；可从悬浮条或系统托盘打开菜单",
            duration_ms=2800,
        )

    def show_welcome(self) -> None:
        box = QMessageBox()
        box.setWindowFlags(box.windowFlags() | Qt.WindowStaysOnTopHint)
        box.setWindowModality(Qt.ApplicationModal)
        box.setWindowTitle(f"{APP_NAME} 已启动")
        box.setWindowIcon(app_icon())
        box.setIconPixmap(app_icon().pixmap(64, 64))
        box.setTextFormat(Qt.RichText)
        box.setText(f"<b>{APP_NAME} 已在系统托盘运行</b>")
        lines = [
            f"<b>{self.cfg.screenshot_hotkey}</b>：截图、标注、贴图",
            f"<b>{self.cfg.hotkey}</b>：录制 MP4",
            f"<b>{self.cfg.gif_hotkey}</b>：录制 GIF",
            "",
            "拖拽框选；单击直接截/录鼠标下整个窗口。",
            "右下角有悬浮控制条；如果托盘图标被 Windows 收进 ^ 里，用它即可。",
        ]
        failed = [
            f"{label} {key}"
            for mode, label, key in self._hotkey_entries()
            if not self.native.hotkey_ok.get(mode, False)
        ]
        if failed:
            lines.extend(
                [
                    "",
                    f"⚠ 这些快捷键被其他程序占用：{'、'.join(failed)}",
                    "仍可点击右下角悬浮条；占用解除后会自动恢复。",
                ]
            )
        box.setInformativeText("<br>".join(lines))
        start_button = box.addButton("开始截图", QMessageBox.AcceptRole)
        box.addButton("稍后", QMessageBox.RejectRole)
        QTimer.singleShot(0, lambda: (bring_to_front(int(box.winId())), box.raise_(), box.activateWindow()))
        box.exec_()
        if box.clickedButton() is start_button:
            self.start_selection("screenshot")

    # ------------------------------------------------------------------ shutdown
    def quit(self) -> None:
        log.info("Quit requested (state=%s)", self.state)
        if self.state == self.RECORDING:
            self._quit_when_finished = True
            self.stop_recording()
            return
        if self.state == self.FINALIZING:
            self._quit_when_finished = True
            return
        if self.state == self.SELECTING:
            self.overlay.finish()
        self._shutdown()

    def _shutdown(self) -> None:
        log.info("Shutting down")
        self._shutting_down = True
        self._hotkey_timer.stop()
        self.state = self.IDLE
        self._max_timer.stop()
        try:
            self.native.stop()
        except Exception:
            log.exception("Could not stop the native message thread")
        self.hud.hide_hud()
        self.border.hide_border()
        self.overlay.finish()
        for editor in list(self._editors):
            editor.close()
        for pin in list(self._pins):
            pin.close()
        self.toast.hide()
        self.tray.hide()
        if self.bar is not None:
            self.bar.close()
        self.app.quit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=APP_NAME, description="Snipaste-style region video recorder")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--start", action="store_true", help="立即开始框选；若已有实例则触发它")
    group.add_argument("--stop", action="store_true", help="停止已有实例正在进行的录制")
    group.add_argument("--quit", action="store_true", help="退出正在运行的实例")
    args = parser.parse_args(argv)

    set_dpi_awareness()
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"NPUCatman.{APP_ID}")
    except Exception:
        pass

    first_run = not CONFIG_PATH.exists()
    cfg = Config.load()
    setup_logging(cfg.log_level)
    log.info("%s %s starting (python=%s, frozen=%s)", APP_NAME, __version__, sys.version.split()[0], getattr(sys, "frozen", False))
    log.info("Config: %s | data: %s | log: %s", CONFIG_PATH, APP_DATA_DIR, LOG_DIR)

    if hasattr(Qt, "AA_DisableHighDpiScaling"):
        QApplication.setAttribute(Qt.AA_DisableHighDpiScaling, True)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("NPUCatman")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app_icon())

    if not QSystemTrayIcon.isSystemTrayAvailable():
        QMessageBox.critical(None, APP_NAME, "系统托盘不可用，无法启动 Vnipaste。")
        return 1

    if find_control_window():
        if args.stop:
            send_control_message(WM_STOP_RECORDING)
        elif args.start:
            send_control_message(WM_START_RECORDING)
        elif args.quit:
            send_control_message(WM_QUIT_APP)
        else:
            send_control_message(WM_ACTIVATE)
        log.info("Another instance is running; forwarded the request")
        return 0
    if args.stop or args.quit:
        log.info("--stop/--quit requested but Vnipaste is not running")
        return 0

    controller = Controller(app, cfg, first_run=first_run)
    app.aboutToQuit.connect(lambda: log.info("Event loop finished"))
    if first_run and not args.start:
        QTimer.singleShot(900, controller.show_welcome)
    if args.start:
        QTimer.singleShot(700, controller.start_selection)

    def excepthook(exc_type, exc_value, exc_traceback):  # type: ignore[no-untyped-def]
        log.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_traceback))
        sys.__excepthook__(exc_type, exc_value, exc_traceback)

    sys.excepthook = excepthook
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
