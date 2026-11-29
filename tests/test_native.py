from __future__ import annotations

from vnipaste.native import NativeService, find_control_window


def test_native_service_window_lifecycle(qapp):
    service = NativeService({"video": "Ctrl+Alt+Shift+F12"})
    try:
        started = service.start()
        assert started
        assert service.hotkey_ok["video"]
        assert find_control_window()
    finally:
        service.stop()
    assert not find_control_window()
