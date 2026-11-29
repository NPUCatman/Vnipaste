from __future__ import annotations

import os

import pytest
from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QWidget

from vnipaste.overlay import SelectionOverlay
from vnipaste.screen import ScreenRect, window_rect_at


@pytest.mark.skipif(os.name != "nt", reason="Win32 hit testing only")
def test_window_rect_at_finds_topmost_window(qapp):
    win = QWidget(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
    win.setAttribute(Qt.WA_ShowWithoutActivating, True)
    win.setGeometry(240, 220, 420, 300)
    win.show()
    win.raise_()
    qapp.processEvents()
    QTest.qWait(200)
    try:
        found = window_rect_at(300, 300)
        assert found is not None
        assert found.contains(300, 300)
        assert 380 <= found.width <= 500
        assert 260 <= found.height <= 380
        assert window_rect_at(300, 300, exclude_pid=os.getpid()) is None
    finally:
        win.close()
        win.deleteLater()


def _release_at(overlay: SelectionOverlay, x: int, y: int) -> None:
    overlay._origin = QPoint(0, 0)
    overlay._start = QPoint(max(0, x - 5), max(0, y - 5))
    overlay._current = QPoint(x - 5, y - 5)
    overlay._dragging = True
    overlay.resize(800, 600)
    event = QMouseEvent(
        QEvent.MouseButtonRelease,
        QPointF(x, y),
        Qt.LeftButton,
        Qt.NoButton,
        Qt.NoModifier,
    )
    overlay.mouseReleaseEvent(event)


def test_click_falls_back_to_window(qapp, monkeypatch):
    expected = ScreenRect(120, 80, 900, 640)
    monkeypatch.setattr("vnipaste.overlay.window_rect_at", lambda x, y, pid: expected)
    overlay = SelectionOverlay()
    selected = []
    overlay.selected.connect(selected.append)
    _release_at(overlay, 20, 20)
    assert selected == [expected]
    assert not overlay.isVisible()


def test_click_falls_back_to_monitor(qapp, monkeypatch):
    expected = ScreenRect(0, 0, 2560, 1440)
    monkeypatch.setattr("vnipaste.overlay.window_rect_at", lambda x, y, pid: None)
    monkeypatch.setattr("vnipaste.overlay.monitor_at", lambda x, y: expected)
    overlay = SelectionOverlay()
    selected = []
    overlay.selected.connect(selected.append)
    _release_at(overlay, 20, 20)
    assert selected == [expected]
