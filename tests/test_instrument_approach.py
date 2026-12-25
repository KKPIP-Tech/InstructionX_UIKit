# -*- coding: utf-8 -*-
"""迎角、进近与空中数据各通道的状态和单位"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest import TestCase

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, accessibility_state, set_language
from InstructionX_UIKit._instruments.drawing import ink
from InstructionX_UIKit.components import Reading
from tests.instrument_page import paused_page as _create
from demo.instruments.page import Playback
from tests.perf.qt_window_check import checked_callbacks


def grab(widget):
    QApplication.processEvents()
    return widget.grab().toImage()


def color(img, x, y):
    dpr = img.devicePixelRatio()
    return img.pixelColor(round(x*dpr), round(y*dpr))


def check_a11():
    page = _create("A11")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert len(view._bands()) == 3 and "13–16°" in view._summary()
    QTest.mouseMove(view, view._layout()[0].center().toPoint())
    assert view._hover["name"] == "区段一"
    lab.choices.setCurrentIndex(1)
    assert not view._bands() and "7.5°" in view._summary()
    lab.choices.setCurrentIndex(2)
    assert view._value("angle") == 18 and len(view._bands()) == 3
    lab.choices.setCurrentIndex(3)
    assert view._value("angle") == 0
    lab.choices.setCurrentIndex(4)
    assert view.quality("angle") == "invalid"
    lab.restore()
    view.set_config(scale="ratio")
    assert not view._bands() and view._field() == "ratio"
    view.set_config(bands=[dict(low=0, high=1)])
    view.set_data({"ratio": .45, "config_id": "FLAP 10", "probe": "X"})
    assert "0.45" in view._summary() and "°" not in view._summary()
    with TestCase().assertRaises(ValueError):
        view.set_config(bands=[dict(low=2, high=1)])
    assert view._bands()[0]["low"] == 0
    delete(page)
    print("[通过] A11 迎角指示器（AoA）")


def check_a12():
    page = _create("A12")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._height() == (380, "valid")
    assert "RA 1" in view._summary() and "2500 ft" in view._summary()
    lab.choices.setCurrentIndex(1)
    assert view._height() == (0, "valid")
    zero = grab(view)
    lab.choices.setCurrentIndex(2)
    assert view._height() == (None, "out_of_range") and grab(view) != zero
    lab.choices.setCurrentIndex(3)
    assert view._height() == (None, "invalid")
    lab.restore()
    view.set_config(range_ft=300)
    assert view._height() == (None, "out_of_range")
    view.set_config(range_ft=380)
    assert view._height()[0] == 380
    visible = grab(view)
    view.set_config(show_ground=False)
    assert grab(view) != visible
    view.set_data(dict(view.data()) | {"height": Reading(380, unit="m")})
    assert view._height() == (None, "invalid")
    with TestCase().assertRaises(TypeError):
        view.set_data({"altitude": 380})
    delete(page)
    print("[通过] A12 无线电高度表（RAD ALT）")


def check_a14():
    page = _create("A14")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._angles() == (0, 82, 35) and "035° T" in view._summary()
    assert view._value("tas") == 152 and view._value("gs") == 141
    lab.choices.setCurrentIndex(1)
    assert view._angles()[-1] is None and view._value("wind_speed") == 0
    lab.choices.setCurrentIndex(2)
    view.set_config(orientation="heading_up")
    assert view._angles() == (82, 0, 8)
    lab.choices.setCurrentIndex(3)
    assert view._angles() == (None, None, None)
    lab.choices.setCurrentIndex(4)
    assert view._angles() == (None, None, None)
    lab.restore()
    view.set_frame(dict(view.frame()) | {"wind_from": Reading(35, reference="M")})
    assert view._angles() == (0, 82, None)
    before = grab(view)
    view.set_config(draw_aircraft=False)
    assert before != grab(view)
    delete(page)
    print("[通过] A14 真空速、地速与风矢量（TAS/GS）")


def check_a17():
    page = _create("A17")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view.deviation_fraction() == .2 and "2°" in view._dot_text()
    lab.choices.setCurrentIndex(1)
    assert view.deviation_fraction() == -.25 and "0.2 NM" in view._dot_text()
    view.set_config(dots_each_side=4)
    assert "0.25 NM" in view._dot_text()
    lab.choices.setCurrentIndex(2)
    center, half, x = view._geometry()
    assert view.deviation_fraction() == 1.4 and x == center.x()+half
    QTest.mouseMove(view, QPoint(round(x), round(center.y())))
    assert view._hover
    lab.choices.setCurrentIndex(4)
    assert view.deviation_fraction() is None
    lab.restore()
    for change in ({"source": None}, {"full": 0}, {"full": Reading(10, unit="NM")},
                   {"course": Reading(0, quality="stale")}):
        view.set_data(dict(lab.initial) | change)
        assert view.deviation_fraction() is None
    with TestCase().assertRaises(ValueError):
        view.set_config(dots_each_side=2.5)
    delete(page)
    print("[通过] A17 航道偏差指示器（CDI）")


def check_a20():
    page = _create("A20")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._link() and view._format("slant") == "12.4 NM"
    assert view._value("hold") and "DME1" in view._summary()
    lab.choices.setCurrentIndex(1)
    assert not view._value("hold") and "DME2" in view._summary() and "JEN" not in view._summary()
    lab.choices.setCurrentIndex(2)
    assert view._format("closing") == "-34 kt"
    lab.choices.setCurrentIndex(3)
    assert not view._link() and "JEN" not in view._summary()
    lab.restore()
    before = grab(view)
    view.set_config(distance_digits=2, show_closing=False)
    assert grab(view) != before and view._format("slant") == "12.40 NM"
    view.set_data(dict(view.data()) | {"slant": -1})
    assert not view._link()
    view.set_data(dict(view.data()) | {"slant": 0})
    assert view._link()
    delete(page)
    print("[通过] A20 测距仪（DME）")


def check_a29():
    page = _create("A29")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert abs(view._progress()-.65) < 1.e-6
    assert "+1" in view._arrival(False) and "UTC" in view._arrival(False)
    seen = []
    view.details_changed.connect(seen.append)
    QTest.mouseClick(view, Qt.LeftButton, pos=view._endpoint().center().toPoint())
    assert "2026-12-25" in view._format("eta") and seen == [True]
    QTest.keyClick(view, Qt.Key_Escape)
    assert seen == [True, False]
    view.set_config(time_zone="UTC+08:00")
    assert "08:08" in view._arrival(False) and "+1 " not in view._arrival(False)
    view.set_config(time_zone="UTC-08:00")
    assert "2026-12-24" in view._arrival(True)
    lab.choices.setCurrentIndex(1)
    assert view._progress() == 0 and view._value("end") == "DELTA" and view.quality("eta") == "missing"
    lab.choices.setCurrentIndex(2)
    assert view._progress() == 1 and view._value("end") == "BIRCH"
    view.set_data(dict(lab.initial) | {"total": 0})
    assert view._progress() is None
    with TestCase().assertRaises(ValueError):
        view.set_config(time_zone="UTC+25:00")
    delete(page)
    print("[通过] A29 活动航段与航路进度（FPL）")


def main():
    check_a29()
    check_a20()
    check_a17()
    check_a14()
    check_a12()
    check_a11()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
