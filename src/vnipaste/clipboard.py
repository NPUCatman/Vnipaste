from __future__ import annotations

import ctypes
import logging
import time
from ctypes import wintypes
from pathlib import Path

from PyQt5.QtCore import QMimeData, QUrl

log = logging.getLogger(__name__)

CF_HDROP = 15
GMEM_MOVEABLE = 0x0002

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_shell32 = ctypes.WinDLL("shell32", use_last_error=True)

_user32.OpenClipboard.argtypes = [wintypes.HWND]
_user32.OpenClipboard.restype = wintypes.BOOL
_user32.EmptyClipboard.restype = wintypes.BOOL
_user32.CloseClipboard.restype = wintypes.BOOL
_user32.GetClipboardData.argtypes = [wintypes.UINT]
_user32.GetClipboardData.restype = ctypes.c_void_p
_user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
_user32.SetClipboardData.restype = ctypes.c_void_p
_kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
_kernel32.GlobalAlloc.restype = ctypes.c_void_p
_kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
_kernel32.GlobalLock.restype = ctypes.c_void_p
_kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
_kernel32.GlobalUnlock.restype = wintypes.BOOL
_kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
_kernel32.GlobalFree.restype = ctypes.c_void_p
_shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
_shell32.DragQueryFileW.restype = wintypes.UINT


class DROPFILES(ctypes.Structure):
    _fields_ = [
        ("pFiles", wintypes.DWORD),
        ("pt", wintypes.POINT),
        ("fNC", wintypes.BOOL),
        ("fWide", wintypes.BOOL),
    ]


def copy_file_to_clipboard(path: Path) -> bool:
    """Put a file on the Windows clipboard so apps paste it as an attachment."""
    path = path.resolve()
    if not path.is_file():
        log.error("Clipboard source does not exist: %s", path)
        return False
    try:
        from PyQt5.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(str(path))])
            clipboard = app.clipboard()
            clipboard.clear()
            clipboard.setMimeData(mime)
            app.processEvents()
            data = clipboard.mimeData()
            if data is not None and data.hasUrls():
                log.info("Copied file to clipboard via Qt: %s", path)
                return True
    except Exception:
        log.exception("Qt clipboard copy failed; trying the Win32 fallback")
    return _copy_file_win32(path)


def _copy_file_win32(path: Path) -> bool:
    text = (str(path) + "\0\0").encode("utf-16-le")
    header = DROPFILES()
    header.pFiles = ctypes.sizeof(DROPFILES)
    header.fNC = False
    header.fWide = True
    total = ctypes.sizeof(DROPFILES) + len(text)
    handle = _kernel32.GlobalAlloc(GMEM_MOVEABLE, total)
    if not handle:
        log.error("GlobalAlloc failed for clipboard data")
        return False
    pointer = _kernel32.GlobalLock(handle)
    if not pointer:
        _kernel32.GlobalFree(handle)
        return False
    try:
        ctypes.memmove(pointer, ctypes.byref(header), ctypes.sizeof(DROPFILES))
        ctypes.memmove(pointer + ctypes.sizeof(DROPFILES), text, len(text))
    finally:
        _kernel32.GlobalUnlock(handle)

    opened = False
    for _ in range(6):
        if _user32.OpenClipboard(None):
            opened = True
            break
        time.sleep(0.05)
    if not opened:
        log.error("OpenClipboard failed")
        _kernel32.GlobalFree(handle)
        return False
    try:
        _user32.EmptyClipboard()
        if not _user32.SetClipboardData(CF_HDROP, handle):
            log.error("SetClipboardData(CF_HDROP) failed: %s", ctypes.get_last_error())
            _kernel32.GlobalFree(handle)
            return False
        log.info("Copied file to clipboard via Win32: %s", path)
        return True
    finally:
        _user32.CloseClipboard()


def clipboard_files() -> list[Path]:
    """Read CF_HDROP from the clipboard (used by tests and diagnostics)."""
    if not _user32.OpenClipboard(None):
        return []
    try:
        handle = _user32.GetClipboardData(CF_HDROP)
        if not handle:
            return []
        count = _shell32.DragQueryFileW(handle, 0xFFFFFFFF, None, 0)
        paths: list[Path] = []
        for index in range(count):
            length = _shell32.DragQueryFileW(handle, index, None, 0)
            buffer = ctypes.create_unicode_buffer(length + 1)
            _shell32.DragQueryFileW(handle, index, buffer, length + 1)
            paths.append(Path(buffer.value))
        return paths
    finally:
        _user32.CloseClipboard()
