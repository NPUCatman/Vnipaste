from __future__ import annotations

import json

import pytest

from vnipaste.config import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    Config,
    hotkey_display,
    parse_hotkey,
)


def test_parse_single_key():
    assert parse_hotkey("F2") == (0, 0x71)
    assert parse_hotkey("f2") == (0, 0x71)
    assert parse_hotkey("R") == (0, ord("R"))


def test_parse_modifiers():
    mods, vk = parse_hotkey("Ctrl+Shift+R")
    assert mods == MOD_CONTROL | MOD_SHIFT
    assert vk == ord("R")
    mods, vk = parse_hotkey("alt + f12")
    assert mods == MOD_ALT
    assert vk == 0x7B


def test_parse_rejects_unknown_keys():
    with pytest.raises(ValueError):
        parse_hotkey("Ctrl+Banana")
    with pytest.raises(ValueError):
        parse_hotkey("Ctrl+Ctrl+F2")
    with pytest.raises(ValueError):
        parse_hotkey("")


def test_hotkey_display():
    assert hotkey_display("ctrl + shift + r") == "Ctrl+Shift+R"
    assert hotkey_display("F2") == "F2"
    assert hotkey_display("alt+f12") == "Alt+F12"


def test_config_normalisation():
    cfg = Config(hotkey="nonsense", fps=999, crf=-4, preset="turbo", max_duration_seconds=1)
    assert cfg.hotkey == "F2"
    assert cfg.screenshot_hotkey == "F1"
    assert cfg.gif_hotkey == "F3"
    assert cfg.fps == 60
    assert cfg.crf == 0
    assert cfg.preset == "veryfast"
    assert cfg.max_duration_seconds == 10
    assert cfg.gif_fps == 12
    assert cfg.gif_max_width == 480
    assert cfg.gif_max_mb == 6
    assert cfg.show_floating_bar is True


def test_duplicate_hotkeys_are_resolved():
    cfg = Config(screenshot_hotkey="F2", hotkey="F2", gif_hotkey="F2")
    assert len({cfg.screenshot_hotkey, cfg.hotkey, cfg.gif_hotkey}) == 3


def test_config_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    cfg = Config(hotkey="Ctrl+Alt+R", fps=24, save_dir=str(tmp_path / "videos"))
    cfg.save(path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["hotkey"] == "Ctrl+Alt+R"
    loaded = Config.load(path)
    assert loaded.hotkey == "Ctrl+Alt+R"
    assert loaded.fps == 24
    assert loaded.save_path == tmp_path / "videos"


def test_config_corrupt_file_falls_back(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    cfg = Config.load(path)
    assert cfg.hotkey == "F2"
