from __future__ import annotations

import logging
import os

from PyQt5.QtCore import QPoint, QRect, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPen, QPixmap, QRegion
from PyQt5.QtWidgets import QWidget

from .screen import (
    ScreenRect,
    cursor_pos,
    dpi_for_point,
    grab_bgra,
    monitor_at,
    window_rect_at,
)
from .ui_utils import ACCENT, TEXT, ui_font

log = logging.getLogger(__name__)

MIN_SELECTION = 16


def build_dimmed(shot: QPixmap) -> QPixmap:
    """Return an opaque, slightly darkened copy of a frozen screenshot."""
    dimmed = QPixmap(shot.size())
    dimmed.fill(QColor(6, 9, 15))
    painter = QPainter(dimmed)
    painter.drawPixmap(0, 0, shot)
    painter.fillRect(dimmed.rect(), QColor(6, 9, 15, 120))
    painter.end()
    return dimmed


class SnapshotBackdrop(QWidget):
    """Static frozen-screen layer; never repainted while the user drags."""

    def __init__(self) -> None:
        flags = (
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
        )
        super().__init__(None, flags)
        self.setObjectName("VnipasteSnapshotBackdrop")
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self._pixmap: QPixmap | None = None

    def show_for(self, monitor: ScreenRect, shot: QPixmap) -> None:
        self._pixmap = build_dimmed(shot)
        self.setGeometry(monitor.x, monitor.y, monitor.width, monitor.height)
        self.show()
        self.raise_()
        self.repaint()

    def hide_backdrop(self) -> None:
        self.hide()

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]
        if self._pixmap is None:
            return
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._pixmap)
        painter.end()


class SelectionOverlay(QWidget):
    """Frozen-screen overlay for drag-selecting the recording region."""

    selected = pyqtSignal(object)  # ScreenRect
    cancelled = pyqtSignal()

    def __init__(self) -> None:
        flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        super().__init__(None, flags)
        self.setObjectName("VnipasteSelectionOverlay")
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.CrossCursor)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self._backdrop = SnapshotBackdrop()
        self._active = False
        self._shot: QPixmap | None = None
        self._origin = QPoint(0, 0)
        self._monitor = ScreenRect(0, 0, 1, 1)
        self._ui_scale = 1.0
        self._dragging = False
        self._start = QPoint()
        self._current = QPoint()
        self._painted = False
        self._mode = "video"

    # ------------------------------------------------------------------ public
    def start(self, mode: str = "video") -> bool:
        if self._active:
            return False
        self._mode = mode
        cursor_x, cursor_y = cursor_pos()
        monitor = monitor_at(cursor_x, cursor_y)
        try:
            data, width, height = grab_bgra(monitor)
        except Exception:
            log.exception("Could not grab the screen for selection")
            self.cancelled.emit()
            return False
        image = QImage(data, width, height, width * 4, QImage.Format_RGB32).copy()
        if image.isNull():
            log.error("Screen grab produced an empty image")
            self.cancelled.emit()
            return False
        self._shot = QPixmap.fromImage(image)
        self._monitor = monitor
        self._origin = QPoint(monitor.x, monitor.y)
        self._ui_scale = max(1.0, dpi_for_point(cursor_x, cursor_y) / 96.0)
        self._dragging = False
        self._start = QPoint()
        self._current = QPoint()
        self._painted = False
        self._active = True
        self._backdrop.show_for(monitor, self._shot)
        self.setGeometry(monitor.x, monitor.y, monitor.width, monitor.height)
        # A per-pixel translucent window is mouse-transparent in fully transparent
        # areas on Windows. A full-window mask keeps the entire screen draggable.
        self.setMask(QRegion(0, 0, monitor.width, monitor.height))
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.OtherFocusReason)
        from .screen import bring_to_front

        bring_to_front(int(self.winId()))
        log.info(
            "Selection overlay shown on %s (geometry=%s dpr=%.2f scale=%.2f)",
            monitor,
            self.geometry(),
            self.devicePixelRatioF(),
            self._ui_scale,
        )
        self.repaint()
        QTimer.singleShot(80, self.repaint)
        return True

    def cancel(self) -> None:
        if not self._active:
            return
        self._active = False
        self.hide()
        self._backdrop.hide_backdrop()
        self.cancelled.emit()

    def finish(self) -> None:
        self._active = False
        self.hide()
        self._backdrop.hide_backdrop()

    @property
    def active(self) -> bool:
        return self._active

    def image_for(self, region: ScreenRect) -> QImage | None:
        if self._shot is None:
            return None
        local = QRect(
            region.x - self._origin.x(),
            region.y - self._origin.y(),
            region.width,
            region.height,
        ).intersected(self._shot.rect())
        if local.width() < 1 or local.height() < 1:
            return None
        return self._shot.copy(local).toImage()

    # ------------------------------------------------------------------ paint
    def _selection_rect(self) -> QRect:
        if not self._dragging and self._start.isNull() and self._current.isNull():
            return QRect()
        return QRect(self._start, self._current).normalized().intersected(self.rect())

    def _scale(self) -> float:
        return self._ui_scale

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]
        if self._shot is None:
            return
        if not self._painted:
            self._painted = True
            log.info("Overlay first paint: %s visible=%s", self.rect(), self.isVisible())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        # Fully transparent pixels are mouse-transparent on a layered window.
        # Keep a barely visible alpha floor so the whole monitor receives drags.
        painter.fillRect(self.rect(), QColor(0, 0, 0, 1))
        selection = self._selection_rect()
        if not selection.isNull() and selection.width() > 0 and selection.height() > 0:
            painter.drawPixmap(selection, self._shot, selection)
            scale = self._scale()
            thickness = max(2, round(2 * scale))
            painter.setPen(QPen(ACCENT, thickness))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(selection.adjusted(0, 0, -1, -1))
            self._draw_corners(painter, selection, scale)
            self._draw_size_badge(painter, selection, scale)
            if self._dragging and selection.width() >= MIN_SELECTION and selection.height() >= MIN_SELECTION:
                self._draw_release_hint(painter, selection, scale)
        if not self._dragging:
            self._draw_instruction(painter)
        painter.end()

    def _draw_corners(self, painter: QPainter, rect: QRect, scale: float) -> None:
        size = max(5, round(7 * scale))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 235))
        for point in (rect.topLeft(), rect.topRight(), rect.bottomLeft(), rect.bottomRight()):
            painter.drawRect(QRect(point.x() - size // 2, point.y() - size // 2, size, size))

    def _draw_size_badge(self, painter: QPainter, rect: QRect, scale: float) -> None:
        text = f"{rect.width()} × {rect.height()}"
        font = ui_font(13 * scale, QFont.DemiBold)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        pad_x = 9 * scale
        pad_y = 5 * scale
        badge_w = metrics.horizontalAdvance(text) + 2 * pad_x
        badge_h = metrics.height() + 2 * pad_y
        margin = 10 * scale
        x = rect.right() - badge_w - margin
        y = rect.bottom() + margin
        if y + badge_h > self.height() - margin:
            y = rect.bottom() - badge_h - margin
        if y < rect.top() + margin:
            y = rect.top() + margin
        if x < rect.left() + margin:
            x = rect.left() + margin
        badge = QRect(round(x), round(y), round(badge_w), round(badge_h))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(12, 15, 22, 225))
        painter.drawRoundedRect(badge, 7 * scale, 7 * scale)
        painter.setPen(QColor(255, 255, 255, 240))
        painter.drawText(badge, Qt.AlignCenter, text)

    def _draw_release_hint(self, painter: QPainter, rect: QRect, scale: float) -> None:
        text = "松开开始录制"
        font = ui_font(12 * scale, QFont.Medium)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        width = metrics.horizontalAdvance(text) + 22 * scale
        height = metrics.height() + 12 * scale
        x = rect.center().x() - width / 2
        y = rect.top() - height - 9 * scale
        if y < 8:
            y = rect.bottom() + 9 * scale
            if y + height > self.height() - 8:
                y = rect.bottom() - height - 9 * scale
        box = QRect(round(x), round(y), round(width), round(height))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(12, 15, 22, 215))
        painter.drawRoundedRect(box, height / 2, height / 2)
        painter.setPen(QColor(235, 239, 246))
        painter.drawText(box, Qt.AlignCenter, text)

    def _draw_instruction(self, painter: QPainter) -> None:
        scale = self._ui_scale
        title_font = ui_font(18 * scale, QFont.DemiBold)
        subtitle_font = ui_font(12 * scale, QFont.Normal)
        if self._mode == "screenshot":
            title = "拖动框选截图区域"
            subtitle = "单击 = 截整个窗口  ·  Esc / 右键取消"
        elif self._mode == "gif":
            title = "拖动框选 GIF 区域"
            subtitle = "单击 = 录整个窗口  ·  Esc / 右键取消"
        else:
            title = "拖动框选录制区域"
            subtitle = "单击 = 录整个窗口  ·  Esc / 右键取消"
        painter.setFont(title_font)
        title_metrics = QFontMetrics(title_font)
        painter.setFont(subtitle_font)
        sub_metrics = QFontMetrics(subtitle_font)
        pad_x = 26 * scale
        pad_y = 18 * scale
        gap = 6 * scale
        width = max(title_metrics.horizontalAdvance(title), sub_metrics.horizontalAdvance(subtitle)) + 2 * pad_x
        height = title_metrics.height() + sub_metrics.height() + gap + 2 * pad_y
        left = (self.width() - width) / 2
        top = 66 * scale
        box = QRect(round(left), round(top), round(width), round(height))
        painter.setPen(QPen(QColor(255, 255, 255, 30), 1))
        painter.setBrush(QColor(10, 13, 20, 208))
        painter.drawRoundedRect(box, 14 * scale, 14 * scale)
        # Accent dot before the title.
        dot = 5 * scale
        dot_x = box.left() + pad_x
        dot_y = box.top() + pad_y + title_metrics.height() / 2
        painter.setPen(Qt.NoPen)
        painter.setBrush(ACCENT)
        painter.drawEllipse(QRect(round(dot_x), round(dot_y - dot), round(dot * 2), round(dot * 2)))
        painter.setPen(TEXT)
        painter.setFont(title_font)
        painter.drawText(
            QRect(round(box.left() + pad_x + dot * 3), box.top() + round(pad_y), round(box.width() - pad_x * 2 - dot * 3), title_metrics.height()),
            Qt.AlignLeft | Qt.AlignVCenter,
            title,
        )
        painter.setPen(QColor(167, 176, 192))
        painter.setFont(subtitle_font)
        painter.drawText(
            QRect(round(box.left() + pad_x), box.top() + round(pad_y + title_metrics.height() + gap), round(box.width() - pad_x * 2), sub_metrics.height()),
            Qt.AlignLeft | Qt.AlignVCenter,
            subtitle,
        )

    # ------------------------------------------------------------------ events
    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() == Qt.RightButton:
            self.cancel()
            return
        if event.button() != Qt.LeftButton:
            return
        self._dragging = True
        self._start = self._clamp(event.pos())
        self._current = self._start
        log.debug("Selection press at %s", self._start)
        self.repaint()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if self._dragging:
            self._current = self._clamp(event.pos())
            log.debug("Selection move at %s", self._current)
        self.repaint()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() != Qt.LeftButton or not self._dragging:
            return
        self._dragging = False
        self._current = self._clamp(event.pos())
        selection = self._selection_rect()
        if selection.width() < MIN_SELECTION or selection.height() < MIN_SELECTION:
            # Click fallback: record the window under the click, or the whole monitor.
            click_x = self._origin.x() + self._current.x()
            click_y = self._origin.y() + self._current.y()
            self._active = False
            self._backdrop.hide_backdrop()
            self.hide()
            window = window_rect_at(click_x, click_y, os.getpid())
            if window is not None:
                log.info("Click fallback: window %s", window)
                self.selected.emit(window)
            else:
                monitor = monitor_at(click_x, click_y)
                log.info("Click fallback: monitor %s", monitor)
                self.selected.emit(monitor)
            return
        global_rect = ScreenRect(
            self._origin.x() + selection.x(),
            self._origin.y() + selection.y(),
            selection.width(),
            selection.height(),
        )
        self._active = False
        self._backdrop.hide_backdrop()
        self.hide()
        log.info("Region selected: %s", global_rect)
        self.selected.emit(global_rect)

    def keyPressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.key() == Qt.Key_Escape:
            self.cancel()
            return
        super().keyPressEvent(event)

    def _clamp(self, point: QPoint) -> QPoint:
        return QPoint(
            min(max(point.x(), 0), max(0, self.width() - 1)),
            min(max(point.y(), 0), max(0, self.height() - 1)),
        )
