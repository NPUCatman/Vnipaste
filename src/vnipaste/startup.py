from __future__ import annotations

import base64
import logging
import os
import subprocess
import sys
from pathlib import Path

from . import APP_NAME
from .paths import app_root, resource_path

log = logging.getLogger(__name__)

CREATE_NO_WINDOW = 0x08000000


def startup_dir() -> Path:
    override = os.environ.get("VNIPASTE_STARTUP_DIR")
    if override:
        return Path(os.path.expandvars(os.path.expanduser(override)))
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    return base / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def shortcut_path() -> Path:
    return startup_dir() / f"{APP_NAME}.lnk"


def is_autostart_enabled() -> bool:
    return shortcut_path().is_file()


def _launch_command() -> tuple[str, str, str]:
    """(target, arguments, working_directory) for the current build."""
    if getattr(sys, "frozen", False):
        exe = str(Path(sys.executable).resolve())
        return exe, "", str(Path(exe).parent)
    root = app_root()
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.is_file():
        pythonw = Path(sys.executable)
    launcher = root / "Vnipaste.pyw"
    return str(pythonw), f'"{launcher}"', str(root)


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _run_powershell(script: str) -> tuple[bool, str]:
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            capture_output=True,
            text=True,
            creationflags=CREATE_NO_WINDOW,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout).strip()[:400]
    return True, ""


def set_autostart(enabled: bool) -> tuple[bool, str]:
    path = shortcut_path()
    if not enabled:
        if not path.exists():
            return True, ""
        script = f"Remove-Item -LiteralPath {_ps_quote(str(path))} -Force -ErrorAction Stop"
        return _run_powershell(script)
    target, arguments, workdir = _launch_command()
    icon = resource_path("assets", "vnipaste.ico")
    if not icon.is_file():
        icon = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    script = "\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            "$ws = New-Object -ComObject WScript.Shell",
            f"$lnk = $ws.CreateShortcut({_ps_quote(str(path))})",
            f"$lnk.TargetPath = {_ps_quote(target)}",
            f"$lnk.Arguments = {_ps_quote(arguments)}",
            f"$lnk.WorkingDirectory = {_ps_quote(workdir)}",
            f"$lnk.IconLocation = {_ps_quote(str(icon) + ',0')}",
            f"$lnk.Description = {_ps_quote('Vnipaste - F2 框选录屏')}",
            "$lnk.Save()",
        ]
    )
    ok, error = _run_powershell(script)
    if not ok:
        log.error("Could not create startup shortcut: %s", error)
    return ok, error


def open_path(path: Path) -> bool:
    try:
        if path.is_dir():
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["explorer", "/select,", str(path)], close_fds=True)
        return True
    except OSError:
        log.exception("Could not open %s", path)
        return False
