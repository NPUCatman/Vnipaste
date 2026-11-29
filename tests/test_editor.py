from __future__ import annotations

from PyQt5.QtCore import QPoint
from PyQt5.QtGui import QColor, QImage

from vnipaste.editor import Annotation, Canvas, EditorWindow, PinWindow


def _white_image(width=400, height=300):
    image = QImage(width, height, QImage.Format_RGB32)
    image.fill(QColor("white"))
    return image


def test_canvas_renders_annotations(qapp):
    canvas = Canvas(_white_image())
    canvas.annotations.append(
        Annotation("rect", QPoint(20, 20), QPoint(180, 140), QColor("#FF0000"), 6)
    )
    rendered = canvas.render_image()
    assert rendered.width() == 400
    assert rendered.height() == 300
    color = rendered.pixelColor(20, 80)
    assert color.red() > 180
    assert color.green() < 120
    # Image outside the annotation is untouched.
    assert rendered.pixelColor(350, 250).name() == "#ffffff"


def test_canvas_undo_redo(qapp):
    canvas = Canvas(_white_image(200, 200))
    annotation = Annotation("ellipse", QPoint(10, 10), QPoint(80, 80), QColor("#00FF00"), 4)
    canvas.annotations.append(annotation)
    canvas.undo()
    assert not canvas.annotations
    canvas.redo()
    assert canvas.annotations == [annotation]


def test_canvas_scale_and_text(qapp):
    canvas = Canvas(_white_image(300, 200))
    canvas.set_scale(0.5)
    assert canvas.width() == 150
    canvas.add_text(QPoint(20, 30), "Hi")
    assert canvas.annotations[0].text == "Hi"
    assert not canvas.render_image().isNull()


def test_editor_and_pin_construct(qapp, tmp_path):
    image = _white_image(600, 400)
    editor = EditorWindow(image, tmp_path)
    assert editor.windowTitle() == "Vnipaste 截图"
    pin = PinWindow(image)
    assert pin.width() > 0 and pin.height() > 0
    pin.close()
    editor.close()


def test_editor_pin_signal(qapp, tmp_path):
    editor = EditorWindow(_white_image(300, 200), tmp_path)
    images = []
    editor.pin_requested.connect(images.append)
    editor.pin_image()
    assert len(images) == 1
    assert images[0].width() == 300

