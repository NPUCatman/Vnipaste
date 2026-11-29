from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .paths import CONFIG_PATH, default_save_dir

log = logging.getLogger(__name__)

MOD_CONTROL = 0x0002
MOD_ALT = 0x0001
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_MODIFIERS = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "windows": MOD_WIN,
    "meta": MOD_WIN,
}

_SPECIAL_KEYS = {
    "BACKSPACE": 0x08,
    "TAB": 0x09,
    "ENTER": 0x0D,
    "RETURN": 0x0D,
    "PAUSE": 0x13,
    "CAPSLOCK": 0x14,
    "ESC": 0x1B,
    "ESCAPE": 0x1B,
    "SPACE": 0x20,
    "PAGEUP": 0x21,
    "PAGEDOWN": 0x22,
    "END": 0x23,
    "HOME": 0x24,
    "LEFT": 0x25,
    "UP": 0x26,
    "RIGHT": 0x27,
    "DOWN": 0x28,
    "PRINTSCREEN": 0x2C,
    "PRTSC": 0x2C,
    "INSERT": 0x2D,
    "DELETE": 0x2E,
    "SCROLLLOCK": 0x91,
    "NUMLOCK": 0x90,
}

_PRESETS = {"ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow"}


def _key_to_vk(key: str) -> int:
    key = key.strip().upper()
    if key in _SPECIAL_KEYS:
        return _SPECIAL_KEYS[key]
    match = re.fullmatch(r"F([1-9]|1[0-9]|2[0-4])", key)
    if match:
        return 0x6F + int(match.group(1))
    if len(key) == 1 and (key.isalpha() or key.isdigit()):
        return ord(key)
    raise ValueError(f"不支持的按键: {key}")


def parse_hotkey(text: str) -> tuple[int, int]:
    """Parse 'Ctrl+Alt+R' / 'F2' into (modifiers, virtual-key code)."""
    if not text or not text.strip():
        raise ValueError("快捷键不能为空")
    parts = [part.strip() for part in re.split(r"\s*\+\s*", text.strip()) if part.strip()]
    if not parts:
        raise ValueError("快捷键不能为空")
    mods = 0
    seen: set[str] = set()
    for part in parts[:-1]:
        mod = _MODIFIERS.get(part.lower())
        if mod is None:
            raise ValueError(f"不支持的修饰键: {part}")
        canonical = {"control": "ctrl", "windows": "win", "meta": "win"}.get(part.lower(), part.lower())
        if canonical in seen:
            raise ValueError(f"重复的修饰键: {part}")
        seen.add(canonical)
        mods |= mod
    vk = _key_to_vk(parts[-1])
    return mods, vk


def hotkey_display(text: str) -> str:
    """Normalise a hotkey for display, e.g. 'ctrl + alt + r' -> 'Ctrl+Alt+R'."""
    try:
        parts = [p.strip() for p in re.split(r"\s*\+\s*", text.strip()) if p.strip()]
        names = []
        for part in parts[:-1]:
            lowered = part.lower()
            names.append({"control": "Ctrl", "windows": "Win", "meta": "Win"}.get(lowered, part.title()))
        key = parts[-1].upper() if parts else ""
        if re.fullmatch(r"F([1-9]|1[0-9]|2[0-4])", key):
            key = key
        elif key in _SPECIAL_KEYS:
            key = key.title()
        names.append(key)
        return "+".join(names)
    except Exception:
        return text


@dataclass
class Config:
    hotkey: str = "F2"
    screenshot_hotkey: str = "F1"
    gif_hotkey: str = "F3"
    fps: int = 30
    crf: int = 20
    preset: str = "veryfast"
    save_dir: str = field(default_factory=lambda: str(default_save_dir()))
    copy_to_clipboard: bool = True
    open_folder_after_save: bool = False
    show_floating_bar: bool = True
    max_duration_seconds: int = 600
    gif_fps: int = 12
    gif_max_width: int = 480
    gif_max_mb: int = 6
    gif_colors: int = 128
    ffmpeg_path: str = ""
    log_level: str = "INFO"

    def __post_init__(self) -> None:
        self.normalise()

    def _hotkey_or_default(self, value: str, fallback: str) -> str:
        try:
            parse_hotkey(str(value))
            return str(value)
        except ValueError:
            log.warning("Invalid hotkey %r, falling back to %s", value, fallback)
            return fallback

    def normalise(self) -> None:
        self.hotkey = hotkey_display(self._hotkey_or_default(self.hotkey, "F2"))
        self.screenshot_hotkey = hotkey_display(self._hotkey_or_default(self.screenshot_hotkey, "F1"))
        self.gif_hotkey = hotkey_display(self._hotkey_or_default(self.gif_hotkey, "F3"))
        used: set[str] = set()
        defaults = {"screenshot_hotkey": "F1", "hotkey": "F2", "gif_hotkey": "F3"}
        for attr in ("screenshot_hotkey", "hotkey", "gif_hotkey"):
            value = getattr(self, attr)
            if value.lower() in used:
                replacement = next(
                    (candidate for candidate in ("F1", "F2", "F3", "F4") if candidate.lower() not in used),
                    value,
                )
                log.warning("Duplicate hotkey %s, falling back to %s", value, replacement)
                setattr(self, attr, replacement)
                value = replacement
            used.add(value.lower())
        self.save_dir = os.path.expandvars(os.path.expanduser(str(self.save_dir or default_save_dir())))
        try:
            self.fps = min(60, max(10, int(self.fps)))
        except (TypeError, ValueError):
            self.fps = 30
        try:
            self.crf = min(51, max(0, int(self.crf)))
        except (TypeError, ValueError):
            self.crf = 20
        if self.preset not in _PRESETS:
            self.preset = "veryfast"
        try:
            self.max_duration_seconds = min(7200, max(10, int(self.max_duration_seconds)))
        except (TypeError, ValueError):
            self.max_duration_seconds = 600
        try:
            self.gif_fps = min(30, max(5, int(self.gif_fps)))
        except (TypeError, ValueError):
            self.gif_fps = 12
        try:
            self.gif_max_width = min(1280, max(120, int(self.gif_max_width)))
        except (TypeError, ValueError):
            self.gif_max_width = 480
        try:
            self.gif_max_mb = min(50, max(1, int(self.gif_max_mb)))
        except (TypeError, ValueError):
            self.gif_max_mb = 6
        try:
            self.gif_colors = min(256, max(16, int(self.gif_colors)))
        except (TypeError, ValueError):
            self.gif_colors = 128
        self.copy_to_clipboard = bool(self.copy_to_clipboard)
        self.open_folder_after_save = bool(self.open_folder_after_save)
        self.show_floating_bar = bool(self.show_floating_bar)
        self.ffmpeg_path = str(self.ffmpeg_path or "").strip()
        self.log_level = str(self.log_level or "INFO").upper()

    @property
    def save_path(self) -> Path:
        return Path(self.save_dir)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Config":
        known = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in data.items() if k in known})

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "Config":
        if not path.exists():
            cfg = cls()
            try:
                cfg.save(path)
            except OSError:
                log.exception("Could not create config file %s", path)
            return cfg
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("config root is not an object")
            return cls.from_dict(raw)
        except (OSError, ValueError, TypeError):
            log.exception("Could not read config %s; using defaults", path)
            return cls()

    def save(self, path: Path = CONFIG_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
