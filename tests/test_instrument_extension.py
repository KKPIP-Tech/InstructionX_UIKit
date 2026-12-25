# -*- coding: utf-8 -*-
"""飞行扩展读数、接收机和意图状态。"""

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


def check_a13():
    from InstructionX_UIKit.components import MachReadout
    page = _create("A01")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(MachReadout)
    view = layer.parent()
    from InstructionX_UIKit.components import Airspeed
    assert isinstance(view, Airspeed)
    page.ensureWidgetVisible(view)
    QApplication.processEvents()
    assert not view.visibleRegion().isEmpty()
    assert "0.764" in view.accessibleDescription() and "0.820" in view.accessibleDescription()
    assert "ADC 1" in view.accessibleDescription() and "kt" not in view.accessibleDescription()
    a = grab(view)
    view.set_config(unit="km/h")
    assert view._format("ias") == "↑ 466.7 km/h" and a == grab(view)
    pos = QPoint(round(layer._position("limit")), round(layer._bar().center().y()))
    QTest.mouseMove(view, pos)
    assert layer._hover and grab(view) != a
    QTest.mouseMove(view, QPoint(5, 5))
    assert not layer._hover
    for _ in range(12):
        view.set_variant(None)
        assert "466.7 km/h" in view._summary() and view._variant() is None
        assert view.set_variant("mach_readout") is layer
    assert len(view.layers()) == len(view.findChildren(MachReadout)) == 1
    with TestCase().assertRaises(ValueError):
        view.set_variant("unknown")
    with TestCase().assertRaises(ValueError):
        view.add_layer(MachReadout())
    with TestCase().assertRaises(ValueError):
        layer.set_config(digits=1.5)
    layer.set_config(digits=2)
    layer.set_data(dict(mach=.764, limit=Reading(.8, quality="stale")))
    assert ".76" in layer._summary() and layer._position("limit") is None
    layer.set_visible(False)
    assert "km/h" in view.accessibleDescription() and a != grab(view)
    view.remove_layer(layer)
    assert not view.layers() and layer.parent() is None
    delete(page)
    print("[通过] A13 马赫数与限制标记（M）")


def check_a15():
    page = _create("A15")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._format("min_g") == "-0.4 g" and view._format("normal_g") == "+1.3 g"
    assert len(view._peak_lines()) == 2
    a, b = view._peak_lines()["min_g"]
    QTest.mouseMove(view, ((a+b)*.5).toPoint())
    assert view._hover == "min_g" and "60 s" in view._summary()
    image = grab(view)
    lab.choices.setCurrentIndex(2)
    assert "10 s" in view._summary() and "-0.4" not in view._summary() and image != grab(view)
    lab.choices.setCurrentIndex(3)
    assert not view._peak_lines()
    lab.restore()
    view.set_config(show_peaks=False)
    assert not view._peak_lines() and "60 s" not in view._summary()
    with TestCase().assertRaises(ValueError):
        view.set_config(scale=(6, -3))
    delete(page)
    print("[通过] A15 法向过载表（G）")


def check_a16():
    page = _create("A16")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.selection_changed.connect(events.append)
    QTest.keyClick(view, Qt.Key_Down)
    assert events == ["sat"] and "ADC1" in view._summary()
    a = grab(view)
    QTest.keyClick(view, Qt.Key_Space)
    assert view._format("sat") == "-4 °F" and view._format("tat") == "+21.2 °F"
    assert view.data()["sat"] == -20 and grab(view) != a
    lab.choices.setCurrentIndex(1)
    assert view.quality("sat") == "missing" and view._format("tat") == "+21.2 °F"
    QTest.mouseClick(view, Qt.LeftButton, pos=view._rows()["tat"].center().toPoint())
    assert events[-1] == "tat" and "T2" in view._summary()
    view.set_data(dict(oat=Reading(35, unit="°F"), sat=-20, tat=0, probes=["P0", None, "P2"]))
    assert view.quality("oat") == "invalid" and view._format("tat") == "+32 °F"
    assert view._probe("sat") == view._text("missing") and view._probe("tat") == "P2"
    view.set_config(unit="C")
    assert view._format("tat") == "+0 °C"
    delete(page)
    print("[通过] A16 大气温度表（OAT/SAT/TAT）")


def check_a19():
    page = _create("A19")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.selection_changed.connect(events.append)
    assert view.relative_bearing("ADF1") == -36 and view.relative_bearing("VOR2") == 50
    base = dict(view.data())
    QTest.keyClick(view, Qt.Key_Down)
    assert events == ["VOR2"] and "JEN" in view._summary() and "132° M" in view._summary()
    QTest.mouseClick(view, Qt.LeftButton, pos=view._boxes()["ADF1"].center().toPoint())
    assert events[-1] == "ADF1" and "KQ" in view._summary()
    view.set_data(base | {"bearings": [Reading(46, reference="T"), 132]})
    assert view.relative_bearing("ADF1") is None and view.relative_bearing("VOR2") == 50
    lab.choices.setCurrentIndex(1)
    assert view.relative_bearing("ADF1") is None and view.relative_bearing("VOR2") == 50
    lab.choices.setCurrentIndex(2)
    assert view.relative_bearing("VOR2") is None and "132° M" == view._angle_text("VOR2")
    lab.choices.setCurrentIndex(3)
    assert view.relative_bearing("ADF1") == 3 and view.relative_bearing("VOR2") == -8
    view.set_config(needle_styles=("double", "single"))
    assert not grab(view).isNull()
    with TestCase().assertRaises(ValueError):
        view.set_config(needle_styles=("double", "double"))
    delete(page)
    print("[通过] A19 双针无线电磁指示器（RMI）")


def check_a22():
    page = _create("A22")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view.comparison() == (.08, .3)
    a = grab(view)
    QTest.mouseMove(view, view._heading().center().toPoint())
    assert view._hover and a != grab(view) and "AZURE" in view._summary()
    lab.choices.setCurrentIndex(1)
    assert view.comparison() is None and ".08" not in view._summary() and "WAIT" in view._summary()
    lab.choices.setCurrentIndex(2)
    assert view.comparison() == (.41, .3)
    sample = dict(leg="N", anp=Reading(.1, sequence=5, source="X"), rnp=.2)
    view.set_data(sample)
    assert view.comparison() == (.1, .2)
    view.set_data(sample | {"leg": "W", "anp": Reading(.4, sequence=4, source="X")})
    assert view.comparison() is None and ".10" not in view._summary()
    assert view._text("valid") not in view._describe("anp")
    view.set_data(sample | {"leg": "W", "anp": Reading(0, sequence=6, source="X")})
    assert view.comparison() == (0, .2)
    view.set_data({"leg": "N", "anp": -1, "rnp": .18})
    assert view.comparison() is None
    view.set_config(digits=3)
    assert view._format("rnp") == "0.180 NM"
    delete(page)
    print("[通过] A22 导航性能对照（RNP/ANP）")


def check_a25():
    page = _create("A25")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    signals = []
    view.monitor_requested.connect(lambda key, enabled: signals.append((key, enabled)))
    assert view._flag("COM1", "monitors") and view._flag("NAV1", "receiving")
    QTest.keyClick(view, Qt.Key_Right)
    QTest.keyClick(view, Qt.Key_Space)
    assert view.draft() == ("COM2", True) and not view._flag("COM2", "monitors")
    QTest.keyClick(view, Qt.Key_Return)
    QTest.keyClick(view, Qt.Key_Return)
    assert signals == [("COM2", True)] and view.request_id()
    req = view.request_id()
    lab.host.buttons["accepted"].click()
    assert not view._flag("COM2", "monitors")
    lab.host.buttons["applied"].click()
    assert view._flag("COM2", "monitors") and view._flag("COM1", "mic")
    assert not view.resolve_request(req, "timeout")
    QTest.keyClick(view, Qt.Key_Space)
    QTest.keyClick(view, Qt.Key_Escape)
    assert not view.draft() and view._flag("COM2", "monitors")
    QTest.keyClick(view, Qt.Key_Space)
    QTest.keyClick(view, Qt.Key_Return)
    lab.host.buttons["rejected"].click()
    assert view._flag("COM2", "monitors") and view.edit_state() == "rejected"
    lab.choices.setCurrentIndex(1)
    assert view.frame()["volume"] == 0 and view._flag("NAV1", "receiving")
    view.set_config(read_only=True)
    QTest.keyClick(view, Qt.Key_Space)
    assert not view.draft()
    view.set_config(read_only=False)
    view.set_frame(dict(view.frame()) | {"monitors": [Reading("COM1", quality="stale")]})
    assert view.edit_state() == "locked" and view._flag("COM1", "monitors") is None
    delete(page)
    print("[通过] A25 音频选择与内话（ACP）")


def check_a28():
    page = _create("A28")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.selection_changed.connect(events.append)
    QTest.keyClick(view, Qt.Key_Right)
    assert events == ["R"] and view._item("R", "targets")[0] == 85
    for i in (1, 2):
        lab.choices.setCurrentIndex(i)
        assert "85" not in view._summary() and "82.8" in view._summary()
        assert view._item("R", "targets")[0] is None
    lab.choices.setCurrentIndex(3)
    assert view._scale() == 320 and "172 kt" in view._summary()
    assert view._text("speed_target") in view._summary()
    view.set_data(dict(view.data()) | {"actual": [170, Reading(80, unit="%")]})
    assert view._item("R", "actual")[0] is None and view._item("L", "actual")[0] == 170
    view.set_config(show_actual=False, speed_max=None)
    assert view._scale() is None and not grab(view).isNull()
    lab.restore()
    view.set_selected_id("R")
    view.set_data(dict(view.data()) | {"ids": ["R", "L"]})
    assert view.selected_id() == "R" and "83.2" in view._summary()
    delete(page)
    print("[通过] A28 自动油门与推力模式（A/T）")


def check_a33():
    page = _create("A33")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.unit_changed.connect(events.append)
    assert view._values() == (1680, 80.) and "80.0 %" in view._summary()
    img = grab(view)
    QTest.keyClick(view, Qt.Key_Space)
    assert events == ["%"] and view.displayed_unit() == "%" and grab(view) != img
    QTest.mouseClick(view, Qt.LeftButton, pos=view._layout()[0].center().toPoint())
    assert events[-1] == "N*m"
    lab.choices.setCurrentIndex(1)
    assert view._values() == (1638., 78)
    lab.choices.setCurrentIndex(2)
    QTest.keyClick(view, Qt.Key_Space)
    assert events == ["%", "N*m"] and view._values() == (1680, None)
    assert view._text("torque_basis") in view._summary()
    view.set_data(dict(shaft="P1", torque_pct=80, rated_nm=0))
    assert view.displayed_unit() == "%" and view._values() == (None, 80)
    view.set_data(dict(torque_nm=Reading(5, unit="NM"), rated_nm=Reading(200, unit="N*m")))
    assert view.quality("torque_nm") == "invalid" and view._basis() == 200
    lab.choices.setCurrentIndex(3)
    assert view._values() == (0, 0)
    delete(page)
    print("[通过] A33 轴扭矩表（TRQ）")


def check_a34():
    page = _create("A34")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.selection_changed.connect(events.append)
    assert view._format("map_inhg") == "24.6 inHg"
    QTest.keyClick(view, Qt.Key_Right)
    assert events == ["speed"] and "1800" in view._ranges()
    QTest.mouseClick(view, Qt.LeftButton, pos=view._boxes()["map_inhg"].center().toPoint())
    assert events[-1] == "map_inhg" and "23" in view._ranges()
    lab.choices.setCurrentIndex(1)
    assert view.quality("speed") == "missing" and view._format("map_inhg") == "24.6 inHg"
    QTest.keyClick(view, Qt.Key_Escape)
    assert view.selected_channel() == "" and events[-1] == ""
    view.set_frame({"speed": 0, "map_inhg": Reading(11, unit="psi")})
    assert view.quality("map_inhg") == "invalid" and view._value("speed") == 0
    with TestCase().assertRaises(ValueError):
        view.set_config(bands={"map_inhg": [{"low": 13, "high": 41}]})
    view.setFixedSize(266, 400)
    boxes = view._boxes()
    assert boxes["speed"].bottom() < boxes["map_inhg"].top() and not grab(view).isNull()
    delete(page)
    print("[通过] A34 活塞机转速与进气压力（RPM/MAP）")


def check_a35():
    page = _create("A35")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.selection_changed.connect(events.append)
    QTest.mouseClick(view, Qt.LeftButton, pos=view._boxes()[2].center().toPoint())
    assert events == [2] and "742" in view._summary() and "761" in view._summary()
    view.set_data(dict(cyl=[4, 2, 1, 3], egt=[720, Reading(780, source="EG2", quality="invalid"), 660, 750],
                       cht=[185, 180, 170, 165], peaks=[182, 186, 190, 184]))
    assert tuple(view._boxes()) == (1, 2, 3, 4) and view.selected_id() == 2
    assert view._at(2, "cht") == (180, "valid") and "EG2" in view._summary() and "780" not in view._summary()
    a = grab(view)
    view.set_config(peak_channel="CHT")
    assert a != grab(view) and "CHT" in view._summary()
    lab.choices.setCurrentIndex(2)
    view.setFixedSize(267, 262)
    view.set_selected_id(8)
    assert len(view._boxes()) < 8 and 8 in view._boxes()
    QTest.keyClick(view, Qt.Key_Right)
    assert view.selected_id() == 1 and 1 in view._boxes() and not grab(view).isNull()
    view.set_data(dict(cyl=[1, 1, 4], cht=[29, 30, 33]))
    assert view.selected_id() == 4 and view._at(4, "cht") == (33, "valid")
    delete(page)
    print("[通过] A35 逐缸温度柱图（CHT/EGT）")


def main():
    check_a35()
    check_a34()
    check_a33()
    check_a28()
    check_a25()
    check_a22()
    check_a19()
    check_a16()
    check_a15()
    check_a13()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
