from __future__ import annotations

import ctypes
from ctypes import wintypes

from PyQt5.QtTest import QTest

from vnipaste.config import parse_hotkey
from vnipaste.native import NativeService, find_control_window

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.RegisterHotKey.restype = wintypes.BOOL
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.UnregisterHotKey.restype = wintypes.BOOL


def test_native_service_window_lifecycle(qapp):
    service = NativeService({"video": "Ctrl+Alt+Shift+F12"})
    try:
        started = service.start()
        assert started
        assert service.hotkey_ok["video"]
        assert find_control_window()
        assert service.alive
    finally:
        service.stop()
    assert not find_control_window()
    assert not service.alive


def test_native_service_retries_conflicted_hotkey(qapp):
    hotkey = "Ctrl+Alt+Shift+F11"
    mods, vk = parse_hotkey(hotkey)
    blocker_id = 4242
    assert _user32.RegisterHotKey(None, blocker_id, mods, vk)
    service = NativeService({"video": hotkey})
    restored = []
    try:
        assert service.start()
        assert service.hotkey_ok["video"] is False
        service.hotkey_restored.connect(restored.append)
        _user32.UnregisterHotKey(None, blocker_id)
        service.retry_failed()
        QTest.qWait(300)
        assert service.hotkey_ok["video"] is True
        assert restored == ["video"]
    finally:
        _user32.UnregisterHotKey(None, blocker_id)
        service.stop()
