from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import wintypes

from PyQt5.QtCore import QObject, pyqtSignal

from .config import MOD_NOREPEAT, parse_hotkey

log = logging.getLogger(__name__)

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WM_HOTKEY = 0x0312
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
HWND_MESSAGE = wintypes.HWND(-3)
HOTKEY_ID = 0x564E
ERROR_CLASS_ALREADY_EXISTS = 1410
ERROR_HOTKEY_ALREADY_REGISTERED = 1409

WM_START_RECORDING = _user32.RegisterWindowMessageW("Vnipaste.StartRecording")
WM_STOP_RECORDING = _user32.RegisterWindowMessageW("Vnipaste.StopRecording")
WM_ACTIVATE = _user32.RegisterWindowMessageW("Vnipaste.Activate")
WM_QUIT_APP = _user32.RegisterWindowMessageW("Vnipaste.Quit")
WM_RETRY_HOTKEYS = 0x8000 + 0x2A
CONTROL_WINDOW_TITLE = "VnipasteControlWindow"

LABELS = {"screenshot": "截图", "video": "录制", "gif": "GIF"}

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


_user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
_user32.RegisterClassExW.restype = wintypes.ATOM
_user32.CreateWindowExW.argtypes = [
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    wintypes.HMENU,
    wintypes.HINSTANCE,
    wintypes.LPVOID,
]
_user32.CreateWindowExW.restype = wintypes.HWND
_user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.DefWindowProcW.restype = LRESULT
_user32.DestroyWindow.argtypes = [wintypes.HWND]
_user32.DestroyWindow.restype = wintypes.BOOL
_user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.PostMessageW.restype = wintypes.BOOL
_user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
_user32.FindWindowExW.restype = wintypes.HWND
_user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
_user32.GetMessageW.restype = wintypes.BOOL
_user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
_user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
_user32.DispatchMessageW.restype = LRESULT
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.RegisterHotKey.restype = wintypes.BOOL
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.UnregisterHotKey.restype = wintypes.BOOL
_user32.IsWindow.argtypes = [wintypes.HWND]
_user32.IsWindow.restype = wintypes.BOOL
_kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
_kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE


class NativeService(QObject):
    """Dedicated Win32 message thread: global hotkeys + single-instance control messages."""

    hotkey_pressed = pyqtSignal(str)
    hotkey_restored = pyqtSignal(str)
    start_requested = pyqtSignal()
    stop_requested = pyqtSignal()
    activate_requested = pyqtSignal()
    quit_requested = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, hotkeys: dict[str, str], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._hotkeys = dict(hotkeys)
        self._specs: dict[str, tuple[int, int]] = {}
        self._ids = {mode: HOTKEY_ID + index for index, mode in enumerate(("screenshot", "video", "gif"))}
        self._errors: list[str] = []
        for mode, text in self._hotkeys.items():
            try:
                self._specs[mode] = parse_hotkey(text)
            except ValueError as exc:
                self._errors.append(f"{LABELS.get(mode, mode)}快捷键 {text}：{exc}")
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._hwnd = 0
        self._thread_id = 0
        self.hotkey_ok: dict[str, bool] = {mode: False for mode in self._hotkeys}
        self._wndproc = WNDPROC(self._on_message)
        self._class_name = f"VnipasteNativeWindow_{id(self)}"

    def start(self) -> bool:
        if self._thread is not None:
            return bool(self._hwnd)
        self._thread = threading.Thread(target=self._run, name="VnipasteNative", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)
        for error in self._errors:
            self.failed.emit(error)
        if not self._hwnd:
            self.failed.emit("无法创建本地消息窗口")
            return False
        return True

    def stop(self) -> None:
        if self._hwnd:
            _user32.PostMessageW(wintypes.HWND(self._hwnd), WM_CLOSE, 0, 0)
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        self._hwnd = 0

    @property
    def alive(self) -> bool:
        return bool(
            self._thread is not None
            and self._thread.is_alive()
            and self._hwnd
            and _user32.IsWindow(wintypes.HWND(self._hwnd))
        )

    def retry_failed(self) -> None:
        if self._hwnd:
            _user32.PostMessageW(wintypes.HWND(self._hwnd), WM_RETRY_HOTKEYS, 0, 0)

    def _register_mode(self, mode: str, report_failure: bool) -> bool:
        if mode not in self._specs or self.hotkey_ok.get(mode):
            return bool(self.hotkey_ok.get(mode))
        mods, vk = self._specs[mode]
        ok = _user32.RegisterHotKey(
            wintypes.HWND(self._hwnd), self._ids[mode], mods | MOD_NOREPEAT, vk
        )
        self.hotkey_ok[mode] = bool(ok)
        text = self._hotkeys.get(mode, "")
        if ok:
            log.info("Registered %s hotkey %s", LABELS.get(mode, mode), text)
            return True
        error = ctypes.get_last_error()
        if report_failure:
            if error == ERROR_HOTKEY_ALREADY_REGISTERED:
                self.failed.emit(f"{LABELS.get(mode, mode)}快捷键 {text} 已被其他程序占用")
            else:
                self.failed.emit(f"注册{LABELS.get(mode, mode)}快捷键 {text} 失败（错误码 {error}）")
            log.warning("RegisterHotKey(%s, %s) failed: %s", mode, text, error)
        else:
            log.debug("Hotkey retry for %s failed: %s", mode, error)
        return False

    def _run(self) -> None:
        self._thread_id = _kernel32.GetCurrentThreadId()
        instance = _kernel32.GetModuleHandleW(None)
        window_class = WNDCLASSEXW()
        window_class.cbSize = ctypes.sizeof(WNDCLASSEXW)
        window_class.lpfnWndProc = self._wndproc
        window_class.hInstance = instance
        window_class.lpszClassName = self._class_name
        atom = _user32.RegisterClassExW(ctypes.byref(window_class))
        if not atom:
            error = ctypes.get_last_error()
            if error != ERROR_CLASS_ALREADY_EXISTS:
                log.error("RegisterClassExW failed: %s", error)
                self._ready.set()
                return
        handle = _user32.CreateWindowExW(
            0,
            self._class_name,
            CONTROL_WINDOW_TITLE,
            0,
            0,
            0,
            0,
            0,
            HWND_MESSAGE,
            None,
            instance,
            None,
        )
        if not handle:
            log.error("CreateWindowExW failed: %s", ctypes.get_last_error())
            self._ready.set()
            return
        self._hwnd = int(handle)
        for mode in self._specs:
            self._register_mode(mode, report_failure=True)
        self._ready.set()
        msg = wintypes.MSG()
        try:
            while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                _user32.TranslateMessage(ctypes.byref(msg))
                _user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            for mode, hotkey_id in self._ids.items():
                if self.hotkey_ok.get(mode):
                    _user32.UnregisterHotKey(wintypes.HWND(self._hwnd), hotkey_id)
                self.hotkey_ok[mode] = False
            log.debug("Native message thread ended")

    def _on_message(self, hwnd, message, wparam, lparam):  # type: ignore[no-untyped-def]
        try:
            if message == WM_HOTKEY:
                for mode, hotkey_id in self._ids.items():
                    if wparam == hotkey_id:
                        self.hotkey_pressed.emit(mode)
                        return 0
                return 0
            if message == WM_RETRY_HOTKEYS:
                for mode in self._specs:
                    if not self.hotkey_ok.get(mode) and self._register_mode(mode, report_failure=False):
                        self.hotkey_restored.emit(mode)
                return 0
            if message == WM_START_RECORDING:
                self.start_requested.emit()
                return 0
            if message == WM_STOP_RECORDING:
                self.stop_requested.emit()
                return 0
            if message == WM_ACTIVATE:
                self.activate_requested.emit()
                return 0
            if message == WM_QUIT_APP:
                self.quit_requested.emit()
                return 0
            if message == WM_CLOSE:
                _user32.DestroyWindow(hwnd)
                return 0
            if message == WM_DESTROY:
                _user32.PostQuitMessage(0)
                return 0
        except Exception:
            log.exception("Native message handler failed")
        return _user32.DefWindowProcW(hwnd, message, wparam, lparam)


def find_control_window() -> int:
    handle = _user32.FindWindowExW(HWND_MESSAGE, None, None, CONTROL_WINDOW_TITLE)
    return int(handle) if handle else 0


def send_control_message(message: int) -> bool:
    handle = find_control_window()
    if not handle:
        return False
    ok = bool(_user32.PostMessageW(wintypes.HWND(handle), message, 0, 0))
    if not ok:
        log.warning("PostMessageW(%s) failed: %s", message, ctypes.get_last_error())
    return ok


def request_start() -> bool:
    return send_control_message(WM_START_RECORDING)


def request_stop() -> bool:
    return send_control_message(WM_STOP_RECORDING)


def request_activate() -> bool:
    return send_control_message(WM_ACTIVATE)


def request_quit() -> bool:
    return send_control_message(WM_QUIT_APP)
