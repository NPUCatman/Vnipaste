from __future__ import annotations

import logging

from PyQt5.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QMenu, QPushButton, QToolButton, QWidget

from . import APP_NAME
from .screen import (
    dpi_for_point,
    primary_rect,
    set_window_capture_excluded,
    work_area_at,
)
from .ui_utils import ACCENT, MUTED, PANEL, PANEL_BORDER, TEXT

log = logging.getLogger(__name__)


class MiniBar(QWidget):
    """A small always-on-top launcher, independent of the system tray."""

    screenshot_requested = pyqtSignal()
    video_requested = pyqtSignal()
    gif_requested = pyqtSignal()
    open_folder_requested = pyqtSignal()
    edit_config_requested = pyqtSignal()
    hotkey_status_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self) -> None:
        flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        super().__init__(None, flags)
        self.setObjectName("VnipasteMiniBar")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.setCursor(Qt.ArrowCursor)
        self._drag_offset: QPoint | None = None
        primary = primary_rect()
        self._scale = max(1.0, dpi_for_point(primary.x + 10, primary.y + 10) / 96.0)
        s = self._scale
        self.setFixedSize(round(382 * s), round(48 * s))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(round(13 * s), round(7 * s), round(9 * s), round(7 * s))
        layout.setSpacing(round(6 * s))
        dot = QLabel("●")
        dot.setStyleSheet(f"color: {ACCENT.name()}; font-size: {round(11*s)}px; background: transparent;")
        layout.addWidget(dot)
        self._title = QLabel(APP_NAME)
        self._title.setStyleSheet(
            f"color: {TEXT.name()}; font-size: {round(12*s)}px; font-weight: 600; background: transparent;"
        )
        layout.addWidget(self._title)
        layout.addSpacing(round(4 * s))
        self._screenshot = self._button("截图 F1", self.screenshot_requested)
        self._video = self._button("视频 F2", self.video_requested)
        self._gif = self._button("GIF F3", self.gif_requested)
        layout.addWidget(self._screenshot)
        layout.addWidget(self._video)
        layout.addWidget(self._gif)
        layout.addStretch(1)
        menu = QToolButton()
        menu.setText("⋯")
        menu.setCursor(Qt.PointingHandCursor)
        menu.setPopupMode(QToolButton.InstantPopup)
        menu.setStyleSheet(
            f"QToolButton {{ color: {MUTED.name()}; background: transparent; border: none;"
            f" padding: 0 {round(4*s)}px; font-size: {round(16*s)}px; }}"
            f"QToolButton:hover {{ color: white; }}"
        )
        menu.setMenu(self._build_menu())
        layout.addWidget(menu)
        self._place()

    def _button(self, text: str, signal) -> QPushButton:  # type: ignore[no-untyped-def]
        s = self._scale
        button = QPushButton(text)
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedHeight(round(30 * s))
        button.setStyleSheet(
            f"QPushButton {{ background: rgba(255,255,255,0.08); color: {TEXT.name()};"
            f" border: 1px solid rgba(255,255,255,0.10); border-radius: {round(7*s)}px;"
            f" padding: 0 {round(9*s)}px; font-size: {round(11*s)}px; }}"
            f"QPushButton:hover {{ background: rgba(255,77,79,0.85); border-color: {ACCENT.name()}; }}"
            f"QPushButton:pressed {{ background: {ACCENT.name()}; }}"
        )
        button.clicked.connect(lambda _checked=False, s=signal: s.emit())
        return button

    def _build_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.addAction("快捷键状态…", lambda: self.hotkey_status_requested.emit())
        menu.addSeparator()
        menu.addAction("打开保存文件夹", lambda: self.open_folder_requested.emit())
        menu.addAction("编辑配置文件", lambda: self.edit_config_requested.emit())
        menu.addSeparator()
        menu.addAction("退出 Vnipaste", lambda: self.quit_requested.emit())
        return menu

    def set_hotkey_warning(self, labels: list[str]) -> None:
        if labels:
            self._title.setText(f"{APP_NAME} ⚠")
            self.setToolTip("快捷键被占用：" + "、".join(labels) + "。点击按钮仍可使用；将每 3 秒自动重试。")
        else:
            self._title.setText(APP_NAME)
            self.setToolTip(f"{APP_NAME} · F1 截图 / F2 视频 / F3 GIF")

    def _place(self) -> None:
        primary = primary_rect()
        area = work_area_at(primary.x + primary.width // 2, primary.y + 10)
        margin = round(14 * self._scale)
        self.move(area.right - self.width() - margin, area.bottom - self.height() - margin)

    @property
    def scale(self) -> float:
        return self._scale

    def show_bar(self) -> None:
        self.show()
        self.raise_()
        if not set_window_capture_excluded(int(self.winId())):
            log.debug("Mini bar could not be excluded from capture")
        log.info("Mini bar shown at %s", self.geometry())

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]
        s = self._scale
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        panel = QRect(0, 0, self.width(), self.height())
        painter.setPen(QPen(PANEL_BORDER, max(1, round(s))))
        painter.setBrush(PANEL)
        painter.drawRoundedRect(panel.adjusted(0, 0, -1, -1), round(12 * s), round(12 * s))
        painter.end()

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            self.raise_()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self._drag_offset)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() == Qt.LeftButton:
            self._drag_offset = None
