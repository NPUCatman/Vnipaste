from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes
from dataclasses import dataclass

log = logging.getLogger(__name__)
# DPI awareness contexts (Windows 10 1703+). -4 == PER_MONITOR_AWARE_V2.
_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)
WDA_NONE = 0x00000000
WDA_MONITOR = 0x00000001
WDA_EXCLUDEFROMCAPTURE = 0x00000011

_user32 = ctypes.WinDLL("user32", use_last_error=True)
try:
    _shcore = ctypes.WinDLL("shcore", use_last_error=True)
except OSError:  # pragma: no cover - only on very old Windows
    _shcore = None
try:
    _dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
except OSError:  # pragma: no cover
    _dwmapi = None


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


@dataclass(frozen=True)
class ScreenRect:
    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def contains(self, px: int, py: int) -> bool:
        return self.x <= px < self.right and self.y <= py < self.bottom

    def intersect(self, other: "ScreenRect") -> "ScreenRect | None":
        left = max(self.x, other.x)
        top = max(self.y, other.y)
        right = min(self.right, other.right)
        bottom = min(self.bottom, other.bottom)
        if right <= left or bottom <= top:
            return None
        return ScreenRect(left, top, right - left, bottom - top)

    def to_mss(self) -> dict[str, int]:
        return {"left": self.x, "top": self.y, "width": self.width, "height": self.height}


def set_dpi_awareness() -> bool:
    """Enable physical-pixel coordinates and per-monitor DPI awareness.

    Must run before QApplication is created.  Returns True if the process is
    per-monitor aware afterwards.
    """
    try:
        if _user32.SetProcessDpiAwarenessContext(_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2):
            return True
    except (AttributeError, OSError):
        pass
    try:
        # 2 == PROCESS_PER_MONITOR_DPI_AWARE
        if _shcore and _shcore.SetProcessDpiAwareness(2) == 0:
            return True
    except (AttributeError, OSError):
        pass
    try:
        _user32.SetProcessDPIAware()
        return True
    except (AttributeError, OSError):
        log.warning("Could not enable DPI awareness", exc_info=True)
        return False


def _enum_monitors() -> list[tuple[ScreenRect, ScreenRect, bool, str]]:
    monitors: list[tuple[ScreenRect, ScreenRect, bool, str]] = []
    callback_type = ctypes.WINFUNCTYPE(
        wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(RECT), wintypes.LPARAM
    )

    def callback(hmonitor, _hdc, _rect, _data):  # type: ignore[no-untyped-def]
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if _user32.GetMonitorInfoW(hmonitor, ctypes.byref(info)):
            mon = info.rcMonitor
            work = info.rcWork
            full = ScreenRect(mon.left, mon.top, mon.right - mon.left, mon.bottom - mon.top)
            usable = ScreenRect(work.left, work.top, work.right - work.left, work.bottom - work.top)
            monitors.append((full, usable, bool(info.dwFlags & 1), info.szDevice))
        return True

    _user32.EnumDisplayMonitors(0, 0, callback_type(callback), 0)
    return monitors


def virtual_rect() -> ScreenRect:
    """Physical-pixel bounding box of all monitors."""
    x = _user32.GetSystemMetrics(76)
    y = _user32.GetSystemMetrics(77)
    width = _user32.GetSystemMetrics(78)
    height = _user32.GetSystemMetrics(79)
    if width > 0 and height > 0:
        return ScreenRect(x, y, width, height)
    monitors = _enum_monitors()
    if not monitors:
        return ScreenRect(0, 0, 1920, 1080)
    left = min(m[0].x for m in monitors)
    top = min(m[0].y for m in monitors)
    right = max(m[0].right for m in monitors)
    bottom = max(m[0].bottom for m in monitors)
    return ScreenRect(left, top, right - left, bottom - top)


def monitors() -> list[ScreenRect]:
    result = [m[0] for m in _enum_monitors()]
    if result:
        return result
    rect = virtual_rect()
    return [rect]


def monitor_at(px: int, py: int) -> ScreenRect:
    for mon in monitors():
        if mon.contains(px, py):
            return mon
    v = virtual_rect()
    clamped_x = min(max(px, v.x), v.right - 1)
    clamped_y = min(max(py, v.y), v.bottom - 1)
    return next((m for m in monitors() if m.contains(clamped_x, clamped_y)), v)


def primary_rect() -> ScreenRect:
    for full, _work, primary, _name in _enum_monitors():
        if primary:
            return full
    return monitors()[0]


def work_area_at(px: int, py: int) -> ScreenRect:
    point = wintypes.POINT(px, py)
    hmon = _user32.MonitorFromPoint(point, 2)  # MONITOR_DEFAULTTONEAREST
    info = MONITORINFOEXW()
    info.cbSize = ctypes.sizeof(MONITORINFOEXW)
    if _user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
        work = info.rcWork
        return ScreenRect(work.left, work.top, work.right - work.left, work.bottom - work.top)
    return monitor_at(px, py)


def dpi_for_point(px: int, py: int) -> int:
    """Effective DPI (96 = 100%) of the monitor containing a physical point."""
    if _shcore is None:
        return 96
    try:
        point = wintypes.POINT(px, py)
        hmon = _user32.MonitorFromPoint(point, 2)
        dpi_x = wintypes.UINT()
        dpi_y = wintypes.UINT()
        if _shcore.GetDpiForMonitor(hmon, 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y)) == 0:
            return int(dpi_x.value) or 96
    except (AttributeError, OSError):
        log.debug("GetDpiForMonitor failed", exc_info=True)
    return 96


def scale_for_point(px: int, py: int) -> float:
    return max(1.0, dpi_for_point(px, py) / 96.0)


def cursor_pos() -> tuple[int, int]:
    point = wintypes.POINT()
    _user32.GetCursorPos(ctypes.byref(point))
    return point.x, point.y


_user32.WindowFromPoint.argtypes = [wintypes.POINT]
_user32.WindowFromPoint.restype = wintypes.HWND
_user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
_user32.GetAncestor.restype = wintypes.HWND
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
_user32.GetWindowRect.restype = wintypes.BOOL
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetClassNameW.restype = ctypes.c_int
if _dwmapi is not None:
    _dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD]
    _dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long

_SKIP_WINDOW_CLASSES = {
    "progman",
    "workerw",
    "shell_traywnd",
    "shell_secondarytraywnd",
    "windows.ui.core.corewindow",
}


def window_rect_at(px: int, py: int, exclude_pid: int = 0) -> ScreenRect | None:
    """Return the visible top-level window under a physical point.

    Used by the selection overlay's click fallback: hiding the overlay first,
    then asking Windows which window is under the click.
    """
    try:
        handle = _user32.WindowFromPoint(wintypes.POINT(px, py))
        if not handle:
            return None
        root = _user32.GetAncestor(handle, 2) or handle  # GA_ROOT
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(root, ctypes.byref(pid))
        if exclude_pid and pid.value == exclude_pid:
            return None
        if not _user32.IsWindowVisible(root) or _user32.IsIconic(root):
            return None
        class_name = ctypes.create_unicode_buffer(256)
        _user32.GetClassNameW(root, class_name, 256)
        if class_name.value.lower() in _SKIP_WINDOW_CLASSES:
            return None
        if _dwmapi is not None:
            cloaked = wintypes.DWORD()
            if _dwmapi.DwmGetWindowAttribute(
                root, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
            ) == 0 and cloaked.value:
                return None
        rect = RECT()
        found = False
        if _dwmapi is not None:
            found = (
                _dwmapi.DwmGetWindowAttribute(root, 9, ctypes.byref(rect), ctypes.sizeof(rect)) == 0
                and rect.right > rect.left
                and rect.bottom > rect.top
            )
        if not found:
            found = bool(_user32.GetWindowRect(root, ctypes.byref(rect)))
        if not found:
            return None
        candidate = ScreenRect(rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
        virtual = virtual_rect()
        clamped = candidate.intersect(virtual)
        if clamped is None or clamped.width < 16 or clamped.height < 16:
            return None
        log.debug("Window under (%s,%s): class=%s rect=%s", px, py, class_name.value, clamped)
        return clamped
    except (AttributeError, OSError):
        log.debug("WindowFromPoint lookup failed", exc_info=True)
        return None


def set_window_capture_excluded(hwnd: int) -> bool:
    """Hide a window from screen capture (Windows 10 2004+)."""
    if not hwnd:
        return False
    try:
        ok = bool(_user32.SetWindowDisplayAffinity(wintypes.HWND(hwnd), WDA_EXCLUDEFROMCAPTURE))
        if not ok:
            log.debug("SetWindowDisplayAffinity failed: %s", ctypes.get_last_error())
        return ok
    except (AttributeError, OSError):
        log.debug("SetWindowDisplayAffinity unavailable", exc_info=True)
        return False


def bring_to_front(hwnd: int) -> None:
    """Raise a top-level window above the taskbar and give it foreground focus."""
    if not hwnd:
        return
    try:
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_SHOWWINDOW = 0x0040
        HWND_TOPMOST = wintypes.HWND(-1)
        _user32.SetWindowPos(
            wintypes.HWND(hwnd), HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW
        )
        _user32.SetForegroundWindow(wintypes.HWND(hwnd))
    except (AttributeError, OSError):
        log.debug("Could not bring window to front", exc_info=True)


def make_even(rect: ScreenRect) -> ScreenRect:
    return ScreenRect(rect.x, rect.y, max(2, rect.width // 2 * 2), max(2, rect.height // 2 * 2))


def grab_bgra(rect: ScreenRect) -> tuple[bytes, int, int]:
    """Capture a physical-pixel region and return raw BGRA bytes."""
    import mss

    with mss.mss() as sct:
        shot = sct.grab(rect.to_mss())
        data = bytes(shot.bgra)
        if len(data) != shot.width * shot.height * 4:
            raise RuntimeError("截图数据长度异常")
        return data, shot.width, shot.height
