from __future__ import annotations

import os
import sys
from pathlib import Path

from . import APP_NAME


def _expand_path(value: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(value)))


def _env_path(name: str, fallback: Path) -> Path:
    raw = os.environ.get(name)
    return _expand_path(raw) if raw else fallback


APP_DATA_DIR = _env_path("VNIPASTE_APP_DIR", _env_path("APPDATA", Path.home() / "AppData" / "Roaming") / APP_NAME)
LOCAL_DATA_DIR = _env_path(
    "VNIPASTE_LOCAL_DIR", _env_path("LOCALAPPDATA", Path.home() / "AppData" / "Local") / APP_NAME
)
CONFIG_PATH = APP_DATA_DIR / "config.json"
LOG_DIR = LOCAL_DATA_DIR / "logs"
LOG_PATH = LOG_DIR / "vnipaste.log"
ASSETS_DIR = Path(__file__).resolve().parent / "assets"


def default_save_dir() -> Path:
    override = os.environ.get("VNIPASTE_SAVE_DIR")
    if override:
        return _expand_path(override)
    return Path.home() / "Videos" / APP_NAME


def resource_path(*parts: str) -> Path:
    """Return a path to a bundled resource, compatible with PyInstaller."""
    base = Path(getattr(sys, "_MEIPASS", "")) if getattr(sys, "frozen", False) else None
    if base is None:
        base = Path(__file__).resolve().parent.parent.parent
    return base.joinpath(*parts)


def app_root() -> Path:
    """Directory of the executable (frozen) or repository root (source)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def ensure_dirs(save_dir: Path | None = None) -> None:
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)
