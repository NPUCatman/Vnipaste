from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("VNIPASTE_APP_DIR", str(ROOT / ".pytest-data" / "app"))
os.environ.setdefault("VNIPASTE_LOCAL_DIR", str(ROOT / ".pytest-data" / "local"))
os.environ.setdefault("VNIPASTE_SAVE_DIR", str(ROOT / ".pytest-data" / "save"))

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication

    from vnipaste.screen import set_dpi_awareness

    set_dpi_awareness()
    QApplication.setAttribute(Qt.AA_DisableHighDpiScaling, True)
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    yield app
