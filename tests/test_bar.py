from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest

from vnipaste.bar import MiniBar


def test_minibar_signals(qapp):
    bar = MiniBar()
    try:
        clicks = {"screenshot": 0, "video": 0, "gif": 0}
        bar.screenshot_requested.connect(lambda: clicks.__setitem__("screenshot", clicks["screenshot"] + 1))
        bar.video_requested.connect(lambda: clicks.__setitem__("video", clicks["video"] + 1))
        bar.gif_requested.connect(lambda: clicks.__setitem__("gif", clicks["gif"] + 1))
        QTest.mouseClick(bar._screenshot, Qt.LeftButton)
        QTest.mouseClick(bar._video, Qt.LeftButton)
        QTest.mouseClick(bar._gif, Qt.LeftButton)
        qapp.processEvents()
        assert clicks == {"screenshot": 1, "video": 1, "gif": 1}
        bar.show_bar()
        qapp.processEvents()
        assert bar.isVisible()
        assert not bar.grab().isNull()
    finally:
        bar.close()
