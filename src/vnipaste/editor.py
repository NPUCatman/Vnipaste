from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from PyQt5.QtCore import QPoint, QRect, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QImage,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygon,
)
from PyQt5.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QShortcut,
    QVBoxLayout,
    QWidget,
)

from .screen import dpi_for_point
from .ui_utils import ACCENT, MUTED, TEXT, ui_font

TOOLS = [
    ("rect", "矩形"),
    ("ellipse", "椭圆"),
    ("arrow", "箭头"),
    ("pen", "画笔"),
    ("highlight", "高亮"),
    ("text", "文字"),
    ("mosaic", "马赛克"),
]
COLORS = [
    ("红", "#FF4D4F"),
    ("黄", "#FFD666"),
    ("绿", "#52C41A"),
    ("蓝", "#40A9FF"),
    ("白", "#FFFFFF"),
    ("黑", "#111111"),
]


@dataclass
class Annotation:
    tool: str
    start: QPoint
    end: QPoint
    color: QColor
    width: int
    points: list[QPoint] = field(default_factory=list)
    text: str = ""


class Canvas(QWidget):
    text_requested = pyqtSignal(QPoint)
    changed = pyqtSignal()

    def __init__(self, image: QImage) -> None:
        super().__init__()
        self.image = image.copy()
        self.annotations: list[Annotation] = []
        self.redo_stack: list[Annotation] = []
        self.tool = "rect"
        self.color = QColor(ACCENT)
        self.pen_width = 4
        self.scale = 1.0
        self._current: Annotation | None = None
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self._apply_size()

    def _apply_size(self) -> None:
        self.setFixedSize(
            max(1, round(self.image.width() * self.scale)),
            max(1, round(self.image.height() * self.scale)),
        )

    def set_scale(self, scale: float) -> None:
        self.scale = min(3.0, max(0.1, scale))
        self._apply_size()
        self.update()

    def set_tool(self, tool: str) -> None:
        self.tool = tool
        self.setCursor(Qt.IBeamCursor if tool == "text" else Qt.CrossCursor)

    def set_color(self, color: str) -> None:
        self.color = QColor(color)

    def set_width(self, width: int) -> None:
        self.pen_width = width

    def _image_pos(self, pos: QPoint) -> QPoint:
        return QPoint(
            min(max(round(pos.x() / self.scale), 0), max(0, self.image.width() - 1)),
            min(max(round(pos.y() / self.scale), 0), max(0, self.image.height() - 1)),
        )

    def _start_annotation(self, pos: QPoint) -> None:
        if self.tool == "text":
            self.text_requested.emit(self._image_pos(pos))
            return
        image_pos = self._image_pos(pos)
        self._current = Annotation(
            tool=self.tool,
            start=image_pos,
            end=image_pos,
            color=QColor(self.color),
            width=self.pen_width,
            points=[image_pos] if self.tool in ("pen", "highlight") else [],
        )
        self.update()

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() == Qt.LeftButton:
            self._start_annotation(event.pos())

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if self._current is None:
            return
        point = self._image_pos(event.pos())
        self._current.end = point
        if self._current.tool in ("pen", "highlight"):
            self._current.points.append(point)
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() != Qt.LeftButton or self._current is None:
            return
        self._current.end = self._image_pos(event.pos())
        annotation = self._current
        self._current = None
        rect = QRect(annotation.start, annotation.end).normalized()
        keep = True
        if annotation.tool in ("rect", "ellipse", "mosaic"):
            keep = rect.width() >= 4 and rect.height() >= 4
        elif annotation.tool == "arrow":
            keep = (annotation.end - annotation.start).manhattanLength() >= 5
        elif annotation.tool in ("pen", "highlight"):
            keep = len(annotation.points) >= 2
        if keep:
            self.annotations.append(annotation)
            self.redo_stack.clear()
            self.changed.emit()
        self.update()

    def add_text(self, pos: QPoint, text: str) -> None:
        if not text.strip():
            return
        annotation = Annotation("text", pos, pos, QColor(self.color), self.pen_width, [], text)
        self.annotations.append(annotation)
        self.redo_stack.clear()
        self.changed.emit()
        self.update()

    def undo(self) -> None:
        if not self.annotations:
            return
        self.redo_stack.append(self.annotations.pop())
        self.changed.emit()
        self.update()

    def redo(self) -> None:
        if not self.redo_stack:
            return
        self.annotations.append(self.redo_stack.pop())
        self.changed.emit()
        self.update()

    def clear_annotations(self) -> None:
        if not self.annotations:
            return
        self.redo_stack = list(reversed(self.annotations))
        self.annotations.clear()
        self.changed.emit()
        self.update()

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.scale(self.scale, self.scale)
        painter.drawImage(0, 0, self.image)
        for annotation in self.annotations:
            self._paint_annotation(painter, annotation)
        if self._current is not None:
            self._paint_annotation(painter, self._current)
        painter.end()

    def _paint_annotation(self, painter: QPainter, annotation: Annotation) -> None:
        rect = QRect(annotation.start, annotation.end).normalized()
        pen = QPen(annotation.color, max(1, annotation.width), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        if annotation.tool in ("rect", "ellipse"):
            painter.setBrush(QColor(annotation.color.red(), annotation.color.green(), annotation.color.blue(), 28))
            if annotation.tool == "rect":
                painter.drawRect(rect)
            else:
                painter.drawEllipse(rect)
            return
        if annotation.tool == "arrow":
            painter.setBrush(Qt.NoBrush)
            painter.drawLine(annotation.start, annotation.end)
            length = max(12, annotation.width * 5)
            angle = math.atan2(annotation.end.y() - annotation.start.y(), annotation.end.x() - annotation.start.x())
            points = [annotation.end]
            for offset in (-0.55, 0.55):
                points.append(
                    QPoint(
                        round(annotation.end.x() - length * math.cos(angle + offset)),
                        round(annotation.end.y() - length * math.sin(angle + offset)),
                    )
                )
            painter.setBrush(annotation.color)
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(QPolygon(points))
            return
        if annotation.tool in ("pen", "highlight"):
            if annotation.tool == "highlight":
                color = QColor(annotation.color)
                color.setAlpha(105)
                pen = QPen(color, max(4, annotation.width * 4), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
                painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            for first, second in zip(annotation.points, annotation.points[1:]):
                painter.drawLine(first, second)
            return
        if annotation.tool == "text":
            font = ui_font(max(16, 12 + annotation.width * 3), QFont.DemiBold)
            metrics = QFontMetrics(font)
            path = QPainterPath()
            path.addText(QPoint(annotation.start.x(), annotation.start.y() + metrics.ascent()), font, annotation.text)
            painter.setPen(QPen(QColor(0, 0, 0, 190), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)
            painter.setPen(Qt.NoPen)
            painter.setBrush(annotation.color)
            painter.drawPath(path)
            return
        if annotation.tool == "mosaic":
            if rect.width() < 2 or rect.height() < 2:
                return
            block = max(6, annotation.width * 4)
            small = self.image.copy(rect).scaled(
                max(1, rect.width() // block),
                max(1, rect.height() // block),
                Qt.IgnoreAspectRatio,
                Qt.SmoothTransformation,
            )
            painter.setRenderHint(QPainter.SmoothPixmapTransform, False)
            painter.drawImage(rect, small)
            return

    def render_image(self) -> QImage:
        result = self.image.copy()
        painter = QPainter(result)
        painter.setRenderHint(QPainter.Antialiasing, True)
        for annotation in self.annotations:
            self._paint_annotation(painter, annotation)
        painter.end()
        return result


class PinWindow(QWidget):
    closed = pyqtSignal()

    def __init__(self, image: QImage) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self._original = image.copy()
        screen = QGuiApplication.screenAt(self.cursor().pos()) or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        scale = min(1.0, (avail.width() * 0.8) / max(1, image.width()), (avail.height() * 0.8) / max(1, image.height()))
        self._scale = max(0.1, scale)
        self._display = QPixmap.fromImage(image).scaled(
            max(1, round(image.width() * self._scale)),
            max(1, round(image.height() * self._scale)),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )
        self.resize(self._display.size())
        self._drag_offset: QPoint | None = None
        self.setCursor(Qt.OpenHandCursor)
        self._place_near_cursor(avail)

    def _place_near_cursor(self, avail: QRect) -> None:
        pos = self.cursor().pos()
        x = min(max(pos.x() - 20, avail.left()), avail.right() - self.width())
        y = min(max(pos.y() - 20, avail.top()), avail.bottom() - self.height())
        self.move(x, y)

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._display)
        painter.setPen(QPen(QColor(255, 255, 255, 90), 1))
        painter.drawRect(0, 0, self.width() - 1, self.height() - 1)
        painter.end()

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.pos()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if self._drag_offset is not None:
            self.move(self.mapToGlobal(event.pos() - self._drag_offset))

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() == Qt.LeftButton:
            self._drag_offset = None
            self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() == Qt.LeftButton:
            self.close()

    def wheelEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        factor = 1.1 if event.angleDelta().y() > 0 else 0.9
        new_scale = min(3.0, max(0.15, self._scale * factor))
        if abs(new_scale - self._scale) < 0.01:
            return
        self._scale = new_scale
        self._display = QPixmap.fromImage(self._original).scaled(
            max(1, round(self._original.width() * new_scale)),
            max(1, round(self._original.height() * new_scale)),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )
        self.resize(self._display.size())
        self.update()

    def keyPressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.key() == Qt.Key_Escape:
            self.close()
        elif event.matches(QKeySequence.Copy):
            self.copy_image()
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        menu = QMenu(self)
        menu.addAction("复制图片", self.copy_image)
        menu.addAction("另存为…", self.save_image)
        menu.addSeparator()
        menu.addAction("关闭", self.close)
        menu.exec_(event.globalPos())

    def copy_image(self) -> None:
        QApplication.clipboard().setImage(self._original)
        self.close()

    def save_image(self) -> None:
        default = str(Path.home() / "Pictures" / f"Vnipaste_pin_{datetime.now():%Y%m%d_%H%M%S}.png")
        path, _ = QFileDialog.getSaveFileName(self, "保存贴图", default, "PNG (*.png);;JPEG (*.jpg)")
        if path:
            if not Path(path).suffix:
                path += ".png"
            self._original.save(path)

    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        self.closed.emit()
        super().closeEvent(event)


class EditorWindow(QWidget):
    pin_requested = pyqtSignal(object)
    closed = pyqtSignal()

    def __init__(self, image: QImage, save_dir: Path) -> None:
        super().__init__(None, Qt.Window)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setWindowTitle("Vnipaste 截图")
        self._image = image.copy()
        self._save_dir = save_dir
        cursor = self.cursor().pos()
        self._ui_scale = max(1.0, dpi_for_point(cursor.x(), cursor.y()) / 96.0)
        self._canvas = Canvas(image)
        self._canvas.text_requested.connect(self._ask_text)
        self._shortcuts: list[QShortcut] = []
        self._build_ui()
        self._fit_size()
        self._install_shortcuts()
        self._center_on_cursor()

    # ------------------------------------------------------------------ ui
    def _build_ui(self) -> None:
        s = self._ui_scale
        self.setStyleSheet(
            f"""
            QWidget {{ background: #12151D; color: {TEXT.name()}; }}
            QLabel {{ background: transparent; }}
            QWidget#EditorToolbar {{ background: #1B1F2A; border-bottom: 1px solid #2B3242; }}
            QWidget#EditorFooter {{ background: #1B1F2A; border-top: 1px solid #2B3242; }}
            QPushButton {{
                background: #252B38; color: #E8ECF2; border: 1px solid #343C4D;
                border-radius: {6*s:.0f}px; padding: {5*s:.0f}px {10*s:.0f}px;
                font-size: {12*s:.0f}px;
            }}
            QPushButton:hover {{ background: #303848; border-color: #4A5468; }}
            QPushButton:checked {{ background: #E5484D; border-color: #E5484D; color: white; }}
            QPushButton#Primary {{ background: #E5484D; border-color: #E5484D; color: white; }}
            QPushButton#Primary:hover {{ background: #F2555A; }}
            QComboBox {{
                background: #252B38; color: #E8ECF2; border: 1px solid #343C4D;
                border-radius: {6*s:.0f}px; padding: {4*s:.0f}px {8*s:.0f}px;
                font-size: {12*s:.0f}px;
            }}
            QComboBox QAbstractItemView {{ background: #1B1F2A; color: #E8ECF2; }}
            QScrollArea {{ border: none; background: #0C0F15; }}
            """
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        toolbar = QWidget()
        toolbar.setObjectName("EditorToolbar")
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(round(10 * s), round(7 * s), round(10 * s), round(7 * s))
        bar.setSpacing(round(6 * s))
        self._tool_group = QButtonGroup(self)
        self._tool_group.setExclusive(True)
        for index, (key, label) in enumerate(TOOLS):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, k=key: self._canvas.set_tool(k))
            self._tool_group.addButton(button)
            bar.addWidget(button)
            if index == 0:
                button.setChecked(True)
        bar.addSpacing(round(8 * s))
        for name, color in COLORS:
            swatch = QPushButton()
            swatch.setFixedSize(round(21 * s), round(21 * s))
            swatch.setToolTip(name)
            swatch.setCursor(Qt.PointingHandCursor)
            swatch.setStyleSheet(
                f"QPushButton {{ background: {color}; border: 2px solid #0B0E14; border-radius: {5*s:.0f}px; }}"
                f"QPushButton:hover {{ border-color: white; }}"
            )
            swatch.clicked.connect(lambda _checked=False, c=color: self._canvas.set_color(c))
            bar.addWidget(swatch)
        bar.addSpacing(round(8 * s))
        width_label = QLabel("粗细")
        width_label.setStyleSheet(f"color: {MUTED.name()}; font-size: {11*s:.0f}px;")
        bar.addWidget(width_label)
        width_box = QComboBox()
        width_box.addItem("细", 2)
        width_box.addItem("中", 4)
        width_box.addItem("粗", 7)
        width_box.setCurrentIndex(1)
        width_box.currentIndexChanged.connect(lambda _index: self._canvas.set_width(int(width_box.currentData())))
        bar.addWidget(width_box)
        bar.addStretch(1)
        undo = QPushButton("撤销")
        redo = QPushButton("重做")
        undo.clicked.connect(self._canvas.undo)
        redo.clicked.connect(self._canvas.redo)
        bar.addWidget(undo)
        bar.addWidget(redo)
        zoom_out = QPushButton("－")
        zoom_reset = QPushButton("100%")
        zoom_in = QPushButton("＋")
        zoom_out.setFixedWidth(round(34 * s))
        zoom_in.setFixedWidth(round(34 * s))
        zoom_out.clicked.connect(lambda: self._zoom(0.8))
        zoom_reset.clicked.connect(lambda: self._set_zoom(1.0))
        zoom_in.clicked.connect(lambda: self._zoom(1.25))
        bar.addWidget(zoom_out)
        bar.addWidget(zoom_reset)
        bar.addWidget(zoom_in)
        root.addWidget(toolbar)

        self._scroll = QScrollArea()
        self._scroll.setWidget(self._canvas)
        self._scroll.setAlignment(Qt.AlignCenter)
        self._scroll.setWidgetResizable(False)
        root.addWidget(self._scroll, 1)

        footer = QWidget()
        footer.setObjectName("EditorFooter")
        foot = QHBoxLayout(footer)
        foot.setContentsMargins(round(10 * s), round(7 * s), round(10 * s), round(7 * s))
        hint = QLabel("滚轮标注 · Ctrl+Z 撤销 · 双击贴图可关闭")
        hint.setStyleSheet(f"color: {MUTED.name()}; font-size: {11*s:.0f}px;")
        foot.addWidget(hint)
        foot.addStretch(1)
        close_button = QPushButton("关闭  Esc")
        save_button = QPushButton("保存  Ctrl+S")
        pin_button = QPushButton("贴图  Ctrl+P")
        copy_button = QPushButton("复制  Ctrl+C")
        copy_button.setObjectName("Primary")
        close_button.clicked.connect(self.close)
        save_button.clicked.connect(self.save_image)
        pin_button.clicked.connect(self.pin_image)
        copy_button.clicked.connect(self.copy_image)
        foot.addWidget(close_button)
        foot.addWidget(save_button)
        foot.addWidget(pin_button)
        foot.addWidget(copy_button)
        root.addWidget(footer)

    def _fit_size(self) -> None:
        screen = QGuiApplication.screenAt(self.cursor().pos()) or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        max_w = max(640, int(avail.width() * 0.9) - 40)
        max_h = max(480, int(avail.height() * 0.86) - 130)
        scale = min(1.0, max_w / max(1, self._image.width()), max_h / max(1, self._image.height()))
        scale = max(0.12, scale)
        self._canvas.set_scale(scale)
        min_width = min(max_w, round(1120 * self._ui_scale))
        width = max(min_width, min(max_w, self._canvas.width()) + 40)
        height = max(round(560 * self._ui_scale), min(max_h, self._canvas.height()) + round(100 * self._ui_scale))
        self.resize(width, min(max_h, height))

    def _center_on_cursor(self) -> None:
        screen = QGuiApplication.screenAt(self.cursor().pos()) or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        x = avail.left() + (avail.width() - self.width()) // 2
        y = avail.top() + (avail.height() - self.height()) // 2
        self.move(max(avail.left(), x), max(avail.top(), y))

    def _zoom(self, factor: float) -> None:
        self._canvas.set_scale(self._canvas.scale * factor)

    def _set_zoom(self, scale: float) -> None:
        self._canvas.set_scale(scale)

    def _install_shortcuts(self) -> None:
        for sequence, callback in (
            ("Ctrl+C", self.copy_image),
            ("Ctrl+S", self.save_image),
            ("Ctrl+P", self.pin_image),
            ("Ctrl+Z", self._canvas.undo),
            ("Ctrl+Shift+Z", self._canvas.redo),
            ("Ctrl+Y", self._canvas.redo),
            ("Esc", self.close),
        ):
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(callback)
            self._shortcuts.append(shortcut)

    def _ask_text(self, position: QPoint) -> None:
        text, ok = QInputDialog.getText(self, "添加文字", "文字：")
        if ok:
            self._canvas.add_text(position, text)

    # ------------------------------------------------------------------ actions
    def copy_image(self) -> None:
        QApplication.clipboard().setImage(self._canvas.render_image())
        QApplication.processEvents()
        QTimer.singleShot(140, self.close)

    def save_image(self) -> None:
        self._save_dir.mkdir(parents=True, exist_ok=True)
        default = self._save_dir / f"Vnipaste_{datetime.now():%Y%m%d_%H%M%S}.png"
        path, _selected_filter = QFileDialog.getSaveFileName(
            self, "保存截图", str(default), "PNG (*.png);;JPEG (*.jpg)"
        )
        if not path:
            return
        if not Path(path).suffix:
            path += ".png"
        self._canvas.render_image().save(path)
        self.close()

    def pin_image(self) -> None:
        self.pin_requested.emit(self._canvas.render_image())
        self.close()

    def keyPressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.key() == Qt.Key_Escape:
            self.close()
            return
        if event.modifiers() & Qt.ControlModifier:
            if event.key() == Qt.Key_C:
                self.copy_image()
                return
            if event.key() == Qt.Key_S:
                self.save_image()
                return
            if event.key() == Qt.Key_P:
                self.pin_image()
                return
            if event.key() == Qt.Key_Z:
                self._canvas.undo()
                return
            if event.key() == Qt.Key_Y:
                self._canvas.redo()
                return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        self.closed.emit()
        super().closeEvent(event)
