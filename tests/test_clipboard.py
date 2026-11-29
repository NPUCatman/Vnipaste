from __future__ import annotations

import os
import subprocess

import pytest

from vnipaste.clipboard import clipboard_files, copy_file_to_clipboard


@pytest.mark.skipif(os.name != "nt", reason="Windows clipboard only")
def test_copy_file_to_clipboard(qapp, tmp_path):
    sample = tmp_path / "Vnipaste_test.mp4"
    sample.write_bytes(b"not a real video, just clipboard payload")
    assert copy_file_to_clipboard(sample)
    qapp.processEvents()
    paths = clipboard_files()
    assert any(str(path).lower() == str(sample).lower() for path in paths)
    qapp.clipboard().clear()


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell only")
def test_autostart_shortcut_roundtrip(tmp_path, monkeypatch):
    import importlib

    import vnipaste.startup as startup

    monkeypatch.setenv("VNIPASTE_STARTUP_DIR", str(tmp_path / "Startup"))
    importlib.reload(startup)
    assert not startup.is_autostart_enabled()
    ok, error = startup.set_autostart(True)
    assert ok, error
    assert startup.is_autostart_enabled()
    shortcut = startup.shortcut_path()
    assert shortcut.exists()
    probe = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            f"(New-Object -ComObject WScript.Shell).CreateShortcut('{shortcut}').TargetPath",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert probe.returncode == 0
    assert probe.stdout.strip()
    ok, error = startup.set_autostart(False)
    assert ok, error
    assert not startup.is_autostart_enabled()
