# -*- coding: utf-8 -*-
"""航空单表的反馈、单位与通道独立性。"""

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


def check_a01():
    page = _create("A01")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import Airspeed
    empty = Airspeed()
    assert empty.config()["speed_bands"] == ()
    empty.set_data({"ias": 95})
    with TestCase().assertRaises(TypeError):
        empty.set_data({"ias": 95, "ground_speed": 108})
    assert empty._format("ias") == "95 kt"
    delete(empty)
    assert len(view.config()["speed_bands"]) == 4
    view.setFocus()
    QTest.keyClick(view, Qt.Key_Right)
    assert view._band is not None
    lab.number.setValue(95)
    assert view._format("ias") == "95 kt"
    lab.state.setCurrentIndex(1)
    assert view.quality("ias") == "missing"
    lab.state.setCurrentIndex(0)
    lab.number.setValue(0)
    assert view._value("ias") == 0 and view.quality("ias") == "valid"
    view.set_config(speed_bands=(), face="tape")
    assert view._band is None and not grab(view).isNull()
    lab.clear()
    assert view.data() is None
    lab.restore()
    assert view._value("ias") == 112 and len(view.config()["speed_bands"]) == 4
    with TestCase().assertRaises(ValueError):
        view.set_config(max_kt=100)
    assert view.config()["max_kt"] == 200
    delete(page)
    print("[通过] A01 指示空速 IAS")


def check_a03():
    page = _create("A03")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.pressure_unit_changed.connect(events.append)
    view.set_data({"altitude": -50, "pressure_mode": "QNH", "pressure_setting": 1013})
    before = view.data()
    assert view._format("altitude") == "-50 ft"
    QTest.keyClick(view, Qt.Key_Space)
    assert events == ["inHg"] and view.data() is before
    assert view._format("pressure_setting") == "29.91 inHg"
    QTest.mouseClick(view, Qt.LeftButton, pos=view._layout()[1][-1].center().toPoint())
    assert view.data() is before and events == ["inHg", "hPa"]
    view.set_data({"altitude": -50, "pressure_mode": "QNH"})
    assert view.quality("pressure_setting") == "missing" and view._value("altitude") == -50
    assert not grab(view).isNull()
    delete(page)
    print("[通过] A03 气压高度")


def check_a06():
    page = _create("A06")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.unit_changed.connect(events.append)
    for v in (500, 0, -500, 2600, -3500):
        view.set_data({"vertical_speed": v, "selected_rate": 1000})
        assert view._value("vertical_speed") == v
        if abs(v) > 2000:
            assert ("↑" if v > 0 else "↓") in view._format("vertical_speed")
        assert not grab(view).isNull()
    before = view.data()
    QTest.keyClick(view, Qt.Key_Space)
    assert events == ["m/s"] and view._format("selected_rate") == "+5.08 m/s"
    assert view.data() is before
    QTest.mouseClick(view, Qt.LeftButton, pos=view._layout()[1][-1].center().toPoint())
    assert events[-1] == "ft/min" and view.data() is before
    with TestCase().assertRaises(ValueError):
        view.set_config(tick=5001)
    delete(page)
    print("[通过] A06 垂直速度")


def check_a04():
    page = _create("A04")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view.display_mode() == "aircraft"
    image = grab(view)
    view.set_data({"turn_indication": .6, "slip": .4, "turn_rate": 1.8})
    moved = grab(view)
    assert image != moved
    assert image.copy(50, 40, 300, 100) == moved.copy(50, 40, 300, 100)
    view.set_data({"turn_indication": .6, "slip": Reading(.4, quality="invalid")})
    assert view._value("slip") is None and view._value("turn_indication") == .6
    assert view.display_mode() == "aircraft"
    view.set_data({"turn_rate": -1.2})
    assert view.display_mode() == "rate" and view._value("turn_rate") == -1.2
    assert not grab(view).isNull()
    delete(page)
    print("[通过] A04 转弯协调仪")


def main():
    check_a04()
    check_a03()
    check_a06()
    check_a01()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
