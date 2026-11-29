from __future__ import annotations

import logging
import time

from PyQt5.QtCore import QPoint, QRect, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt5.QtWidgets import QWidget

from .screen import (
    ScreenRect,
    dpi_for_point,
    monitor_at,
    set_window_capture_excluded,
    work_area_at,
)
from .ui_utils import ACCENT, MUTED, PANEL, PANEL_BORDER, TEXT, format_duration, ui_font

log = logging.getLogger(__name__)


class RecordingHUD(QWidget):
    """Small always-on-top control bar shown while recording."""

    stop_requested = pyqtSignal()

    def __init__(self) -> None:
        flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        super().__init__(None, flags)
        self.setObjectName("VnipasteRecordingHUD")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.setMouseTracking(True)
        self.setCursor(Qt.ArrowCursor)
        self._scale = 1.0
        self._width = 380.0
        self._height = 54.0
        self._stop_rect = QRect()
        self._region: ScreenRect | None = None
        self._mode = "video"
        self._stop_key = "F2"
        self._saving_text = "正在封装…"
        self._started_at = 0.0
        self._elapsed = 0.0
        self._saving = False
        self._pressed = False
        self._pulse_on = True
        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._tick)
        self._pulse = QTimer(self)
        self._pulse.setInterval(550)
        self._pulse.timeout.connect(self._toggle_pulse)

    def show_for(self, region: ScreenRect, mode: str = "video", stop_key: str = "F2") -> None:
        self._region = region
        self._mode = mode
        self._stop_key = stop_key
        self._saving_text = "正在转 GIF…" if mode == "gif" else "正在封装…"
        self._saving = False
        self._pressed = False
        self._started_at = time.monotonic()
        self._elapsed = 0.0
        self._pulse_on = True
        dpi = dpi_for_point(region.x + region.width // 2, region.y + region.height // 2)
        self._scale = max(1.0, dpi / 96.0)
        self._width = 380 * self._scale
        self._height = 54 * self._scale
        self.setFixedSize(round(self._width), round(self._height))
        self._layout_stop_button()
        self._place(region)
        self.show()
        self.raise_()
        self.repaint()
        QTimer.singleShot(50, self.repaint)
        if not set_window_capture_excluded(int(self.winId())):
            log.warning("Recording HUD could not be excluded from capture")
        self._timer.start()
        self._pulse.start()

    def hide_hud(self) -> None:
        self._timer.stop()
        self._pulse.stop()
        self.hide()

    def set_saving(self, text: str | None = None) -> None:
        self._saving = True
        if text:
            self._saving_text = text
        self._timer.stop()
        self._pulse.stop()
        self.repaint()

    def _layout_stop_button(self) -> None:
        s = self._scale
        stop_w = 112 * s
        stop_h = 34 * s
        margin = 10 * s
        self._stop_rect = QRect(
            round(self._width - stop_w - margin),
            round((self._height - stop_h) / 2),
            round(stop_w),
            round(stop_h),
        )

    def _place(self, region: ScreenRect) -> None:
        s = self._scale
        mon = monitor_at(region.x + region.width // 2, region.y + region.height // 2)
        area = work_area_at(region.x + region.width // 2, region.y + region.height // 2)
        margin = 10 * s
        x = region.x + (region.width - self._width) / 2
        x = min(max(x, area.x + margin), area.right - self._width - margin)
        y = region.bottom + 12 * s
        if y + self._height > area.bottom - margin:
            y = region.y - self._height - 12 * s
        if y < area.y + margin:
            # No room outside the region: keep it visible, it is excluded from capture.
            y = min(region.bottom - self._height - 12 * s, area.bottom - self._height - margin)
        self.move(round(x), round(y))

    def _tick(self) -> None:
        self._elapsed = max(0.0, time.monotonic() - self._started_at)
        self.repaint()

    def _toggle_pulse(self) -> None:
        self._pulse_on = not self._pulse_on
        self.repaint()

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]
        s = self._scale
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        panel = QRect(0, 0, self.width(), self.height())
        painter.setPen(QPen(PANEL_BORDER, max(1, round(s))))
        painter.setBrush(PANEL)
        painter.drawRoundedRect(panel.adjusted(0, 0, -1, -1), 12 * s, 12 * s)

        # Recording pulse dot and label.
        dot_alpha = 255 if self._pulse_on else 90
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 77, 79, dot_alpha))
        dot = 8 * s
        painter.drawEllipse(QRect(round(16 * s), round(self.height() / 2 - dot / 2), round(dot), round(dot)))
        label_font = ui_font(10 * s, QFont.Bold)
        painter.setFont(label_font)
        painter.setPen(QColor(255, 120, 122, dot_alpha))
        metrics = QFontMetrics(label_font)
        rec_left = 30 * s
        mode_label = "GIF" if self._mode == "gif" else "REC"
        painter.drawText(
            QRect(round(rec_left), 0, round(38 * s), self.height()),
            Qt.AlignLeft | Qt.AlignVCenter,
            mode_label,
        )

        timer_left = rec_left + metrics.horizontalAdvance("REC") + 12 * s
        timer_font = ui_font(19 * s, QFont.DemiBold)
        painter.setFont(timer_font)
        painter.setPen(TEXT)
        timer_text = "保存中…" if self._saving else format_duration(self._elapsed)
        timer_width = 82 * s if not self._saving else 96 * s
        painter.drawText(
            QRect(round(timer_left), 0, round(timer_width), self.height()),
            Qt.AlignLeft | Qt.AlignVCenter,
            timer_text,
        )

        if self._region is not None:
            info_font = ui_font(10 * s, QFont.Normal)
            painter.setFont(info_font)
            painter.setPen(MUTED)
            info_left = timer_left + timer_width + 4 * s
            info_right = self._stop_rect.left() - 8 * s
            info = f"{self._region.width} × {self._region.height}"
            info_metrics = QFontMetrics(info_font)
            info = info_metrics.elidedText(info, Qt.ElideRight, max(0, round(info_right - info_left)))
            painter.drawText(
                QRect(round(info_left), 0, max(0, round(info_right - info_left)), self.height()),
                Qt.AlignLeft | Qt.AlignVCenter,
                info,
            )

        if not self._saving:
            hovered = self._stop_rect.contains(self.mapFromGlobal(self.cursor().pos()))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#F2555A") if hovered else QColor("#E5484D"))
            painter.drawRoundedRect(self._stop_rect, 8 * s, 8 * s)
            painter.setPen(QColor("#FFFFFF"))
            stop_font = ui_font(11.5 * s, QFont.DemiBold)
            painter.setFont(stop_font)
            painter.drawText(self._stop_rect, Qt.AlignCenter, f"■ 停止  {self._stop_key}")
        else:
            painter.setPen(QColor(160, 220, 190))
            saving_font = ui_font(11 * s, QFont.DemiBold)
            painter.setFont(saving_font)
            painter.drawText(self._stop_rect, Qt.AlignCenter, self._saving_text)
        painter.end()

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() == Qt.LeftButton and self._stop_rect.contains(event.pos()) and not self._saving:
            self._pressed = True
            self.repaint()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() == Qt.LeftButton and self._pressed:
            self._pressed = False
            if self._stop_rect.contains(event.pos()) and not self._saving:
                self.stop_requested.emit()
            self.repaint()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if not self._saving and self._stop_rect.contains(event.pos()):
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)
        self.repaint()


class RecordingBorder(QWidget):
    """A thin click-through frame around the recorded region."""

    def __init__(self) -> None:
        flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput
        super().__init__(None, flags)
        self.setObjectName("VnipasteRecordingBorder")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self._scale = 1.0
        self._thickness = 2

    def show_for(self, region: ScreenRect) -> None:
        self._scale = max(1.0, dpi_for_point(region.x + region.width // 2, region.y + region.height // 2) / 96.0)
        self._thickness = max(2, round(2 * self._scale))
        t = self._thickness
        self.setGeometry(region.x - t, region.y - t, region.width + t * 2, region.height + t * 2)
        outer = QRect(0, 0, self.width(), self.height())
        inner = QRect(t, t, region.width, region.height)
        self.setMask(self._ring_region(outer, inner))
        self.show()
        self.raise_()

    @staticmethod
    def _ring_region(outer: QRect, inner: QRect):  # type: ignore[no-untyped-def]
        from PyQt5.QtGui import QRegion

        return QRegion(outer).subtracted(QRegion(inner))

    def hide_border(self) -> None:
        self.hide()

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(ACCENT)
        painter.drawRect(self.rect())
        painter.end()
