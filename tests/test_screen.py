from __future__ import annotations

from vnipaste.screen import ScreenRect, make_even, monitors, virtual_rect


def test_rect_intersection():
    a = ScreenRect(0, 0, 100, 100)
    b = ScreenRect(50, 50, 100, 100)
    assert a.intersect(b) == ScreenRect(50, 50, 50, 50)
    assert a.intersect(ScreenRect(200, 200, 10, 10)) is None


def test_make_even():
    assert make_even(ScreenRect(10, 20, 101, 99)) == ScreenRect(10, 20, 100, 98)
    assert make_even(ScreenRect(0, 0, 1, 1)) == ScreenRect(0, 0, 2, 2)


def test_virtual_screen_is_sane():
    v = virtual_rect()
    assert v.width >= 640
    assert v.height >= 480
    assert monitors()
    assert all(m.width > 0 and m.height > 0 for m in monitors())
