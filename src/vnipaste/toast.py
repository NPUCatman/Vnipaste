from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

from PyQt5.QtCore import QEasingCurve, QPropertyAnimation, QRect, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt5.QtWidgets import QWidget

from .screen import dpi_for_point, primary_rect, work_area_at
from .ui_utils import ACCENT, GREEN, MUTED, PANEL, PANEL_BORDER, TEXT, ui_font

log = logging.getLogger(__name__)


class Toast(QWidget):
    """Borderless notification card; click opens the saved file's folder."""

    def __init__(self) -> None:
        flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        super().__init__(None, flags)
        self.setObjectName("VnipasteToast")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.setCursor(Qt.PointingHandCursor)
        self._scale = 1.0
        self._width = 400.0
        self._height = 96.0
        self._title = ""
        self._body = ""
        self._hint = ""
        self._kind = "success"
        self._path: Path | None = None
        self._animation = QPropertyAnimation(self, b"windowOpacity", self)
        self._animation.setDuration(180)
        self._animation.setEasingCurve(QEasingCurve.OutCubic)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._fade_out)

    def show_message(
        self,
        title: str,
        body: str,
        *,
        path: Path | None = None,
        kind: str = "success",
        duration_ms: int = 4200,
    ) -> None:
        self._title = title
        self._body = body
        self._kind = kind
        self._path = path
        self._hint = "点击打开所在文件夹" if path is not None else ""
        primary = primary_rect()
        self._scale = max(1.0, dpi_for_point(primary.x + 10, primary.y + 10) / 96.0)
        self._width = 400 * self._scale
        self._height = 96 * self._scale
        self.setFixedSize(round(self._width), round(self._height))
        area = work_area_at(primary.x + primary.width // 2, primary.y + 10)
        margin = 16 * self._scale
        x = area.right - self._width - margin
        y = area.y + margin
        self.move(round(x), round(y))
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self._animation.stop()
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.start()
        self._hide_timer.start(max(800, duration_ms))
        self.update()

    def _fade_out(self) -> None:
        self._animation.stop()
        self._animation.setStartValue(self.windowOpacity())
        self._animation.setEndValue(0.0)
        try:
            self._animation.finished.disconnect(self._hide_after_fade)
        except TypeError:
            pass
        self._animation.finished.connect(self._hide_after_fade)
        self._animation.start()

    def _hide_after_fade(self) -> None:
        try:
            self._animation.finished.disconnect(self._hide_after_fade)
        except TypeError:
            pass
        if self.windowOpacity() <= 0.05:
            self.hide()

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]
        s = self._scale
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        card = QRect(0, 0, self.width(), self.height())
        painter.setPen(QPen(PANEL_BORDER, max(1, round(s))))
        painter.setBrush(PANEL)
        painter.drawRoundedRect(card.adjusted(0, 0, -1, -1), 12 * s, 12 * s)

        color = GREEN if self._kind == "success" else ACCENT
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRect(0, round(14 * s), round(4 * s), round(self.height() - 28 * s)), 2 * s, 2 * s)

        # Status glyph.
        cx, cy, radius = 26 * s, 27 * s, 10 * s
        painter.setBrush(QColor(color.red(), color.green(), color.blue(), 36))
        painter.drawEllipse(QRect(round(cx - radius), round(cy - radius), round(radius * 2), round(radius * 2)))
        painter.setPen(QPen(color, max(2, round(2 * s))))
        if self._kind == "success":
            painter.drawLine(round(cx - 4 * s), round(cy), round(cx - 1 * s), round(cy + 3 * s))
            painter.drawLine(round(cx - 1 * s), round(cy + 3 * s), round(cx + 5 * s), round(cy - 4 * s))
        else:
            painter.drawLine(round(cx), round(cy - 4 * s), round(cx), round(cy + 1 * s))
            painter.drawPoint(round(cx), round(cy + 5 * s))

        left = 46 * s
        right = self.width() - 18 * s
        title_font = ui_font(13.5 * s, QFont.DemiBold)
        painter.setFont(title_font)
        painter.setPen(TEXT)
        metrics = QFontMetrics(title_font)
        painter.drawText(
            QRect(round(left), round(13 * s), round(right - left), metrics.height()),
            Qt.AlignLeft | Qt.AlignVCenter,
            metrics.elidedText(self._title, Qt.ElideRight, round(right - left)),
        )
        body_font = ui_font(10.5 * s, QFont.Normal)
        painter.setFont(body_font)
        painter.setPen(MUTED)
        body_metrics = QFontMetrics(body_font)
        painter.drawText(
            QRect(round(left), round(38 * s), round(right - left), body_metrics.height()),
            Qt.AlignLeft | Qt.AlignVCenter,
            body_metrics.elidedText(self._body, Qt.ElideMiddle, round(right - left)),
        )
        if self._hint:
            hint_font = ui_font(9.5 * s, QFont.Normal)
            painter.setFont(hint_font)
            painter.setPen(QColor(126, 136, 152))
            painter.drawText(
                QRect(round(left), round(64 * s), round(right - left), QFontMetrics(hint_font).height()),
                Qt.AlignLeft | Qt.AlignVCenter,
                self._hint,
            )
        painter.end()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() == Qt.LeftButton and self._path is not None:
            try:
                subprocess.Popen(["explorer", "/select,", str(self._path)], close_fds=True)
            except OSError:
                try:
                    os.startfile(str(self._path.parent))  # type: ignore[attr-defined]
                except OSError:
                    log.exception("Could not open folder for %s", self._path)
            self.hide()
