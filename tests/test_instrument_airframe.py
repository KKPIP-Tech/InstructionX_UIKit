# -*- coding: utf-8 -*-
"""动力与机体通道的量纲、设备绑定与只读选择"""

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


def check_a30():
    page = _create("A30")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    initial = view.data()
    seen = []
    view.selection_changed.connect(seen.append)
    view.set_config(axis_order=("pitch", "yaw", "roll"))
    QTest.keyClick(view, Qt.Key_Down)
    assert seen == ["yaw"] and view.selected_axis() == "yaw" and view._neutral("yaw") == 0
    QTest.mouseMove(view, view._rows()["pitch"].center().toPoint())
    assert view.selected_axis() == "pitch" and view._neutral("pitch") == 10
    assert view.data() is initial
    view.set_texts(pitch_low="NEG", pitch_high="POS")
    assert "NEG / POS" in view._info()
    lab.choices.setCurrentIndex(1)
    assert view._neutral("roll") == -3 and view._neutral("yaw") == 6
    lab.choices.setCurrentIndex(2)
    assert view._value("roll") is None and view._value("pitch") == 24
    view.set_data(dict(initial) | {"neutral": [10, None, -4]})
    assert view._neutral("roll") is None and view._neutral("yaw") == -4
    with TestCase().assertRaises(ValueError):
        view.set_config(axis_order=("pitch", "pitch", "roll"))
    delete(page)
    print("[通过] A30 三轴配平指示（TRIM）")


def check_a31():
    page = _create("A31")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    seen = []
    view.details_changed.connect(lambda key, opened: seen.append((key, opened)))
    view.set_selected_id("N2")
    assert view.selected_id() == "N2" and "15000 rpm" in view._summary()
    QTest.keyClick(view, Qt.Key_Enter)
    assert seen[-1] == ("N2", False)
    QTest.mouseMove(view, view._boxes()["N1"].center().toPoint())
    assert view.selected_id() == "N1" and view._expanded
    lab.choices.setCurrentIndex(1)
    assert view._at("N2","speeds") == (114, "valid")
    lab.choices.setCurrentIndex(2)
    assert view._at("N1","speeds")[0] is None and view._at("N2","speeds")[0] == 88.1
    view.set_selected_id("N2")
    lab.choices.setCurrentIndex(3)
    assert view.selected_id() == "Ng" and "14000 rpm" in view._summary()
    assert not view._expanded
    lab.restore()
    view.resize(256, 220)
    assert len(view._boxes()) == 2 and view._boxes()["N1"].bottom() < view._boxes()["N2"].top()
    view.set_data(dict(view.data()) | {"rotors": ["N1", "N1"]})
    assert view.selected_id() is None
    delete(page)
    print("[通过] A31 涡轮转子转速（N1/N2/Ng）")


def check_a32():
    page = _create("A32")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._range() == (1000, 100) and view._limit() == 860
    first = grab(view)
    lab.choices.setCurrentIndex(1)
    assert view._range() == (900, 100) and view._limit() == 785 and first != grab(view)
    lab.choices.setCurrentIndex(2)
    assert view._limit() is None and "860" not in view._summary()
    lab.choices.setCurrentIndex(3)
    assert view._value("engine") == "R" and view._value("temperature") == 773
    view.set_data(dict(view.data()) | {"phase": Reading("CLB", quality="stale")})
    assert view._limit() is None
    view.set_config(max_c=1050)
    assert not grab(view).isNull()
    with TestCase().assertRaises(ValueError):
        view.set_config(probe_ranges={"EGT": (1000, .01)})
    delete(page)
    print("[通过] A32 涡轮温度（EGT/ITT/TGT）")


def check_a36():
    page = _create("A36")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    initial = view.frame()
    seen = []
    view.pressure_unit_changed.connect(seen.append)
    QTest.keyClick(view, Qt.Key_Space)
    assert "399.9 kPa" in view._format("pressure") and "262.0–565.4 kPa" in view._working()
    assert view._format("temperature") == "87 °C" and view.frame() is initial
    QTest.mouseClick(view, Qt.LeftButton, pos=view._unit_box().center().toPoint())
    assert seen == ["kPa", "psi"] and view.frame() is initial
    QTest.keyClick(view, Qt.Key_Down)
    assert "56–112" in view._working()
    lab.choices.setCurrentIndex(1)
    assert view._text("below") in view._format("pressure") and view._text("above") in view._format("temperature")
    lab.choices.setCurrentIndex(2)
    assert view.quality("pressure") == "invalid" and view.quality("temperature") == "valid"
    lab.choices.setCurrentIndex(3)
    assert view.quality("temperature") == "missing" and view.quality("pressure") == "valid"
    with TestCase().assertRaises(ValueError):
        view.set_config(oil_bands={"pressure": (80, 110)})
    delete(page)
    print("[通过] A36 滑油压力与温度（OIL）")


def check_a37():
    page = _create("A37")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._sum("flow") == "1655 kg/h" and view._sum("used") == "1245 kg"
    seen = []
    view.selection_changed.connect(seen.append)
    QTest.keyClick(view, Qt.Key_Down)
    QTest.keyClick(view, Qt.Key_Down)
    assert "615 kg" in view._totals() and view.selected_id() == "R"
    QTest.keyClick(view, Qt.Key_Escape)
    assert seen == ["L", "R", ""] and view._sum("used") == "1245 kg"
    view.set_config(display_unit="L")
    assert view._reading("L", "flow") == (None, "density_required")
    view.set_config(display_unit="kg")
    lab.choices.setCurrentIndex(1)
    assert view._sum("flow") == "1655 kg/h" and view._sum("used") == "1245 kg"
    lab.choices.setCurrentIndex(2)
    assert view._sum("used") == view._text("incomplete") and "1655" in view._sum("flow")
    lab.choices.setCurrentIndex(3)
    assert view._sum("flow") == "0 kg/h" and "1245" in view._sum("used")
    view.set_data(dict(lab.initial) | {"flow": [Reading(80, unit="L/h"), 99]})
    assert view._reading("L", "flow")[1] == "invalid" and view._reading("R", "flow")[0] == 99
    delete(page)
    print("[通过] A37 耗油率与累计耗油（FF）")


def check_a38():
    page = _create("A38")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._twin() and view._total() == "2300 kg"
    seen = []
    view.selection_changed.connect(seen.append)
    QTest.mouseClick(view, Qt.LeftButton, pos=view._boxes()["R"].center().toPoint())
    assert seen == ["R"] and view._level("R") == .7
    active = grab(view)
    lab.choices.setCurrentIndex(1)
    assert view._value("crossfeed") == "OPEN" and view._measured("R", "pumps")
    assert not view._measured("R", "flow")
    x = view._boxes()["R"].center().x()
    y = view.height()-78
    assert color(active, x, y) != color(grab(view), x, y)
    lab.choices.setCurrentIndex(2)
    assert view._total() == view._text("incomplete") and view._level("R") is None
    view.set_config(tank_capacity={"L": 1400, "R": 1600}, layout="list")
    assert view._level("L") == 1180/1400 and not view._twin()
    view.set_frame(dict(lab.initial) | {"ids": ["R", "L"]})
    assert view.selected_id() == "R" and view._level("R") == 1180/1600
    QTest.keyClick(view, Qt.Key_Left)
    assert view.selected_id() == "L"
    with TestCase().assertRaises(ValueError):
        view.set_config(tank_capacity=(0, 1600))
    delete(page)
    print("[通过] A38 燃油分布与供油路径（FUEL）")


def check_a39():
    page = _create("A39")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._surface("flaps.left")[1] == "9°" and view._surface("flaps.right")[1] == "8°"
    assert view._surface("slats.right")[2] == view._text("stationary")
    seen = []
    view.selection_changed.connect(seen.append)
    initial = view.data()
    QTest.mouseMove(view, view._rows()["flaps.right"].center().toPoint())
    assert seen[-1] == "flaps.right" and view.data() is initial
    QTest.keyClick(view, Qt.Key_Left)
    assert view.selected_axis() == "flaps.left"
    lab.choices.setCurrentIndex(1)
    assert view._surface("flaps.left")[2] == view._text("stationary")
    assert view._surface("flaps.right")[2] == view._text("moving")
    lab.choices.setCurrentIndex(2)
    assert view._item("slats", 0)[0] is None and view._item("slats", 1)[0] == 12
    lab.choices.setCurrentIndex(3)
    assert view._format("handle") == "20" and view._item("flaps", 0)[0] == 9
    view.set_config(unit="pct")
    assert view.data() is None
    view.set_data({"flaps": [Reading(75, unit="%"), Reading(8, unit="deg")]})
    assert view._surface("flaps.left")[1] == "75%" and view._item("flaps", 1) == (None,"invalid")
    delete(page)
    print("[通过] A39 襟翼与前缘缝翼（FLAP/SLAT）")


def check_a40():
    page = _create("A40")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    initial = view.data()
    seen = []
    view.selection_changed.connect(seen.append)
    QTest.mouseClick(view, Qt.LeftButton, pos=view._nodes()["R"].center().toPoint())
    assert seen == ["R"] and view._text("gear_transition") in view._summary()
    assert view._text("door_open") in view._summary()
    lab.choices.setCurrentIndex(1)
    assert view._state("N", "locks") == view._text("gear_up")
    lab.choices.setCurrentIndex(2)
    assert view._state("L", "locks") == view._text("gear_conflict")
    assert view._state("R", "locks") == view._text("missing")
    assert view._state("R", "doors") == view._text("door_shut")
    lab.choices.setCurrentIndex(3)
    assert view._value("handle") == "UP" and view._state("L", "locks") == view._text("gear_down")
    view.set_data(dict(initial) | {"gear": ["L", "N", "R"], "locks": ["UP", "STRANGE", "DOWN"]})
    assert view._nodes()["N"].top() < view._nodes()["L"].top()
    assert "STRANGE" in view._state("N", "locks")
    view.set_config(layout="list", show_doors=False)
    assert not view._nodes()
    QTest.keyClick(view, Qt.Key_Left)
    assert view.selected_id() == "N"
    delete(page)
    print("[通过] A40 起落架与舱门（GEAR）")


def main():
    check_a40()
    check_a39()
    check_a38()
    check_a37()
    check_a36()
    check_a32()
    check_a31()
    check_a30()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
