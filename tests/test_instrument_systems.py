# -*- coding: utf-8 -*-
"""机体飞行系统的分区命中、通道质量与反馈隔离。"""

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


def check_a41():
    page = _create("A41")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._feedback("AIL L") == (5, "valid")
    events = []
    view.selection_changed.connect(events.append)
    assert len(view._lines()) == 4 and view._deflection("AIL L") > 0 > view._deflection("AIL R")
    QTest.mouseClick(view, Qt.LeftButton, pos=view._lines()["AIL R"][0].center().toPoint())
    assert events == ["AIL R"] and "-6" in view._summary()
    QTest.keyClick(view, Qt.Key_Return)
    assert view._expanded and "FCC" in view._summary() and "LVDT" in view._summary()
    view.set_frame(dict(view.frame()) | {"available": [True, False, True, True]})
    assert view._feedback("AIL L") == (5, "valid") and view._feedback("AIL R") == (None, "invalid")
    assert view._deflection("AIL R") == 0
    assert "-6" not in view._readout("AIL R", 2)[0]
    QTest.keyClick(view, Qt.Key_Down)
    assert events[-1] == "ELEV" and not grab(view).isNull()
    view.set_frame(dict(ids=["B", "A"], ordered=[2, -1], actual=[Reading(2, source="P8"), None],
                        available=[True, True]))
    view.set_config(positions={"B": (-.3, .1, -.1, .1)}, positive="trailing_up")
    view.set_selected_id("B")
    assert "P8" in view._summary() and set(view._lines()) == {"B"}
    assert view._feedback("A") == (None, "missing")
    with TestCase().assertRaises(ValueError):
        view.set_config(positions={"B": (2, 2, 2, 2)})
    view.setFixedWidth(276)
    assert not view._lines() and view._ordered() == ("A", "B") and not grab(view).isNull()
    delete(page)
    print("[通过] A41 飞行操纵面监视（F/CTL）")


def check_a42():
    page = _create("A42")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._direction() == view._text("up") and "6200 ft" in view._summary()
    base = dict(view.frame())
    view.set_frame(base | {"cabin_rate": -45, "differential": 0})
    assert view._direction() == view._text("down") and view._format("differential") == "0 psi"
    a = grab(view)
    view.set_config(show_rate_arrow=False)
    assert a != grab(view)
    view.set_frame(base | {"cabin_rate": 0, "differential": None})
    assert not view._direction() and view.quality("differential") == "missing"
    b = grab(view)
    view.set_config(show_rate_arrow=True)
    assert b == grab(view)
    view.set_frame(base | {"cabin_rate": Reading(22, unit="m/s")})
    assert not view._direction() and view.quality("cabin_rate") == "invalid"
    assert view.quality("cabin_alt") == "valid"
    with TestCase().assertRaises(ValueError):
        view.set_config(psi_scale=(0, 0))
    delete(page)
    print("[通过] A42 座舱增压表（CAB PRESS）")


def check_a43():
    page = _create("A43")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.selection_changed.connect(events.append)
    QTest.keyClick(view, Qt.Key_Down)
    assert events == ["B"] and "2960" in view._summary()
    row = view._boxes()["A"]
    QTest.mouseClick(view, Qt.LeftButton, pos=row.center().toPoint())
    assert view._expanded and "P1" in view._summary() and "V1" in view._summary()
    assert view._path("A") is True
    view.set_frame(dict(view.frame()) | {"pressure": [0, None], "valve": ["CLOSED", None]})
    assert view._path("A") is False and view._path("B") is None
    assert view._status("A", "pressure") == "0 psi"
    assert view._status("B", "pressure") == view._text("missing")
    assert view._status("A", "pump") == "ENG"
    img = grab(view)
    view.set_config(show_isolation=False)
    assert img != grab(view)
    view.set_frame(dict(view.frame()) | {"circuits": ["A", "A"]})
    assert view.selected_id() is None and not grab(view).isNull()
    delete(page)
    print("[通过] A43 液压回路监视（HYD）")


def check_a44():
    page = _create("A44")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.selection_changed.connect(events.append)
    initial = view.frame()
    a = view._boxes()["G2"]
    QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(round(a.center().x()), round(a.y()+a.height()*.77)))
    assert events == ["G2"] and view.frame() is initial and "AC2" in view._summary()
    assert view._contact("G2") is True and view._contact(None) is False
    assert "400 Hz" in view._summary()
    img = grab(view)
    view.set_frame(dict(initial) | {"tie": "CLOSED", "contacts": ["OPEN", None]})
    assert view._contact("G2") is None and view._contact("G1") is False and view._contact(None)
    assert img != grab(view)
    view.set_config(topology="mixed", current_types=["ac", "dc"], bus_ids=("AC1", "DC2"))
    assert "Hz" not in view._summary() and "DC2" in view._summary()
    QTest.keyClick(view, Qt.Key_Left)
    assert events[-1] == "G1" and "Hz" in view._summary()
    with TestCase().assertRaises(ValueError):
        view.set_config(bus_ids=["B", "B"])
    view.setFixedWidth(270)
    assert not grab(view).isNull()
    delete(page)
    print("[通过] A44 发电机与汇流条（ELEC）")


def check_a45():
    page = _create("A45")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.selection_changed.connect(events.append)
    assert view._style("WING")[1] and view._text("ice_cycle") in view._summary()
    point = view._lines()["PITOT"][0].center().toPoint()
    QTest.mouseClick(view, Qt.LeftButton, pos=point)
    assert events == ["PITOT"] and view._text("ice_heat") in view._explain()
    QTest.keyClick(view, Qt.Key_Return)
    assert view._expanded and "ICE CTRL" in view._summary()
    QTest.keyClick(view, Qt.Key_End)
    assert view._probe and "ICE 1" in view._summary() and "PITOT" not in view._summary()
    QTest.keyClick(view, Qt.Key_Return)
    assert view._probe
    QTest.keyClick(view, Qt.Key_Down)
    assert not view._probe and events[-1] == "WING"
    lab.choices.setCurrentIndex(2)
    assert "DETECTED" in view._summary() and view._at("WING", "selected")[0] is False
    lab.choices.setCurrentIndex(3)
    assert view.quality("ice") == "missing" and "DETECTED" not in view._summary()
    lab.clear()
    view.set_frame({"ice": "DETECTED"})
    assert "DETECTED" in view._summary() and not grab(view).isNull()
    view.set_config(show_detector=False)
    assert not view._detector() and "DETECTED" not in view._summary()
    delete(page)
    print("[通过] A45 防冰与除冰状态（ICE）")


def main():
    check_a45()
    check_a44()
    check_a43()
    check_a42()
    check_a41()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
