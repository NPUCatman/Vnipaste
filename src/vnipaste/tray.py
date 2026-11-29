from __future__ import annotations

import logging

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import QAction, QMenu, QSystemTrayIcon

from . import APP_NAME, __version__
from .paths import resource_path

log = logging.getLogger(__name__)


def app_icon() -> QIcon:
    path = resource_path("assets", "vnipaste.ico")
    if path.is_file():
        return QIcon(str(path))
    log.warning("Icon not found at %s; using a generated fallback", path)
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setBrush(QColor("#151A24"))
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(0, 0, 64, 64, 16, 16)
    painter.setBrush(QColor("#FF4D4F"))
    painter.drawEllipse(20, 20, 24, 24)
    painter.end()
    return QIcon(pixmap)


class TrayIcon(QSystemTrayIcon):
    screenshot_requested = pyqtSignal()
    video_requested = pyqtSignal()
    gif_requested = pyqtSignal()
    open_folder_requested = pyqtSignal()
    reload_requested = pyqtSignal()
    autostart_toggled = pyqtSignal(bool)
    edit_config_requested = pyqtSignal()
    about_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(app_icon(), parent)
        self.setToolTip(f"{APP_NAME} {__version__} · F1 截图 / F2 视频 / F3 GIF")
        self._menu = QMenu()
        self._actions: dict[str, QAction] = {}
        self._add_start_action("screenshot", "截图 (F1)", self.screenshot_requested)
        self._add_start_action("video", "录制 MP4 (F2)", self.video_requested)
        self._add_start_action("gif", "录制 GIF (F3)", self.gif_requested)
        self._menu.addSeparator()
        open_action = QAction("打开保存文件夹", self._menu)
        open_action.triggered.connect(lambda _checked=False: self.open_folder_requested.emit())
        self._menu.addAction(open_action)
        reload_action = QAction("重新加载配置", self._menu)
        reload_action.triggered.connect(lambda _checked=False: self.reload_requested.emit())
        self._menu.addAction(reload_action)
        edit_action = QAction("编辑配置文件", self._menu)
        edit_action.triggered.connect(lambda _checked=False: self.edit_config_requested.emit())
        self._menu.addAction(edit_action)
        self._menu.addSeparator()
        self._autostart_action = QAction("开机自动启动", self._menu)
        self._autostart_action.setCheckable(True)
        self._autostart_action.toggled.connect(self.autostart_toggled.emit)
        self._menu.addAction(self._autostart_action)
        self._menu.addSeparator()
        about_action = QAction(f"关于 {APP_NAME}", self._menu)
        about_action.triggered.connect(lambda _checked=False: self.about_requested.emit())
        self._menu.addAction(about_action)
        quit_action = QAction("退出", self._menu)
        quit_action.triggered.connect(lambda _checked=False: self.quit_requested.emit())
        self._menu.addAction(quit_action)
        self.setContextMenu(self._menu)
        self.activated.connect(self._on_activated)
        self._recording_mode: str | None = None

    def _add_start_action(self, key: str, text: str, signal) -> None:  # type: ignore[no-untyped-def]
        action = QAction(text, self._menu)
        action.triggered.connect(lambda _checked=False, s=signal: s.emit())
        self._menu.addAction(action)
        self._actions[key] = action

    def _on_activated(self, reason) -> None:  # type: ignore[no-untyped-def]
        if reason == QSystemTrayIcon.DoubleClick:
            self.video_requested.emit()

    def set_recording(self, recording: bool, mode: str = "video") -> None:
        self._recording_mode = mode if recording else None
        labels = {
            "screenshot": "截图 (F1)",
            "video": "录制 MP4 (F2)",
            "gif": "录制 GIF (F3)",
        }
        for key, action in self._actions.items():
            action.setEnabled(True)
            action.setText(labels[key])
        if recording:
            active = self._actions.get(mode)
            if active is not None:
                active.setText("停止并保存")
            for key, action in self._actions.items():
                if key != mode:
                    action.setEnabled(False)
            self.setToolTip(f"{APP_NAME} · 正在录制，按对应快捷键停止")
        else:
            self.setToolTip(f"{APP_NAME} {__version__} · F1 截图 / F2 视频 / F3 GIF")

    def set_busy(self) -> None:
        for action in self._actions.values():
            action.setEnabled(False)
        self.setToolTip(f"{APP_NAME} · 正在保存文件…")

    def reset_busy(self) -> None:
        self.set_recording(False)

    def set_status(self, text: str) -> None:
        self.setToolTip(text)

    def set_autostart_checked(self, checked: bool) -> None:
        self._autostart_action.blockSignals(True)
        self._autostart_action.setChecked(checked)
        self._autostart_action.blockSignals(False)

    def show_toast(self, title: str, message: str) -> None:
        if self.supportsMessages():
            self.showMessage(title, message, QSystemTrayIcon.Information, 3500)
