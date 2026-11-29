from __future__ import annotations

from PyQt5.QtGui import QColor, QFont

FONT_FAMILY = "Microsoft YaHei UI"
ACCENT = QColor("#FF4D4F")
ACCENT_DARK = QColor("#D9363E")
GREEN = QColor("#34D399")
TEXT = QColor("#F5F7FA")
MUTED = QColor("#A7B0C0")
PANEL = QColor(20, 23, 31, 242)
PANEL_BORDER = QColor(255, 255, 255, 34)


def ui_font(px: float, weight: int = QFont.Normal) -> QFont:
    font = QFont(FONT_FAMILY)
    font.setPixelSize(max(9, round(px)))
    font.setWeight(int(weight))
    font.setStyleStrategy(QFont.PreferAntialias)
    return font


def format_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"
