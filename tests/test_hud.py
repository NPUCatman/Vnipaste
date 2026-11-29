from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest

from vnipaste.hud import RecordingHUD
from vnipaste.screen import ScreenRect


def test_hud_stop_button_emits(qapp):
    hud = RecordingHUD()
    hud.show_for(ScreenRect(100, 100, 640, 360))
    clicked = []
    hud.stop_requested.connect(lambda: clicked.append(True))
    QTest.mouseClick(hud, Qt.LeftButton, Qt.NoModifier, pos=hud._stop_rect.center())
    qapp.processEvents()
    assert clicked == [True]
    hud.hide_hud()
    assert not hud.isVisible()
