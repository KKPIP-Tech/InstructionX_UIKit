# -*- coding: utf-8 -*-
"""系统综览、管理、靠泊和机舱的面板交互与来源。"""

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


def check_b09():
    page = _create("B09")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    original = view.frame()
    power = view.instrument("electric")
    assert view.active_page() == "ELEC" and view.selected_device() == "G2"
    assert "GCU" in view._summary() and "G2:" in view._faults()
    events = []
    view.device_selected.connect(events.append)
    QTest.keyClick(view, Qt.Key_Down)
    assert view.selected_device() == "AC BUS 2" and not view._faults()
    QTest.keyClick(view, Qt.Key_Left)
    assert events == ["AC BUS 2", "AC BUS 1"]
    QTest.keyClick(view, Qt.Key_Up)
    QTest.keyClick(view, Qt.Key_Return)
    assert view._inspect and events[-1] == "G1" and view.frame() is original
    view.set_frame(dict(original) | {"load": 0})
    assert view.selected_device() == "G1" and "0" in view._information()[-1]
    for key, name in view._pages.items():
        QTest.mouseClick(view, Qt.LeftButton, pos=view._tabs()[key].center().toPoint())
        assert view.active_page() == key
        visible = [k for k in view._parts if not view.instrument(k).isHidden()]
        assert visible == ([] if key == "ELEC" else [name])
        assert not grab(view).isNull()
    QTest.keyClick(view, Qt.Key_PageDown)
    assert view.active_page() == "FUEL"
    lab.choices.setCurrentIndex(1)
    assert power._at("G1", "volts")[0] is None and power._at("G2", "volts")[0] == 115
    assert power._contact(None) is False
    lab.choices.setCurrentIndex(2)
    assert view.active_page() == "HYD" and view.selected_device() == "B"
    assert view.instrument("hydraulic")._path("B") is None
    assert view.instrument("hydraulic")._path("A") is True
    view.set_frame(dict(original) | {"electric": Reading(original["electric"], ttl_s=0)})
    assert view.quality("electric") == "stale" and not view._branches()
    assert view.instrument("hydraulic").quality("pressure") == "valid"
    view.set_config(show_bus_labels=False, highlight_path=False)
    assert not grab(view).isNull()
    delete(page)
    print("[通过] B09 飞机系统综览")


def check_b05():
    page = _create("B05")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import MultiFunctionDisplay
    nav = view.instrument("navigation")
    chart = nav.instrument("map_data")
    events = []
    view.page_changed.connect(events.append)
    assert view.active_page() == "NAV" and "滑油" in view._banner()
    QTest.keyClick(view, Qt.Key_Down)
    QTest.keyClick(view, Qt.Key_F2)
    assert nav.selected_waypoint() == "CYPRESS" and nav.config()["range_nm"] == 9
    QTest.keyClick(view, Qt.Key_Right)
    assert view.active_page() == "ENG" and nav.isHidden()
    assert not chart._timeout.isActive() and chart._surface is None
    QTest.keyClick(view, Qt.Key_Right, Qt.ShiftModifier)
    assert view.instrument("engine").selected_engine() == "R"
    QTest.mouseClick(view, Qt.LeftButton, pos=view._buttons()["SYS"].center().toPoint())
    assert view.active_page() == "SYS" and events == ["ENG", "SYS"]
    QTest.keyClick(view, Qt.Key_Down)
    assert view.instrument("systems").selected_device() == "AC 2"
    QTest.keyClick(view, Qt.Key_A)
    assert not view.instrument("alerts").isHidden()
    assert not view.instrument("alerts")._ack.isVisible()
    assert not grab(view).isNull()
    QTest.keyClick(view, Qt.Key_Escape)
    assert not view.instrument("systems").isHidden()
    QTest.keyClick(view, Qt.Key_Right)
    assert nav.selected_waypoint() == "CYPRESS" and nav.config()["range_nm"] == 9
    assert not grab(view).isNull() and chart._surface is not None
    view.set_config(show_softkeys=False)
    assert not view._softkeys()
    QTest.mouseClick(view, Qt.LeftButton, pos=view._buttons()["alerts"].center().toPoint())
    assert view._alert_open
    stamp = [8.]
    isolated = MultiFunctionDisplay(clock=lambda: stamp[0])
    source = dict(view.frame())
    power = dict(source["engine"])
    engines = dict(power["engines"], n1=[55, Reading(72, ttl_s=1.5)])
    isolated.set_frame(dict(source, engine=dict(power, engines=engines)))
    assert isolated._next_deadline() == 9.5 and isolated.instrument("engine").isHidden()
    stamp[0] = 10
    isolated.refresh_data()
    part = isolated.instrument("engine").instrument("engines")
    assert part._at("R", "n1")[1] == "stale" and part._at("L", "n1")[0] == 55
    assert isolated._next_deadline() is None
    before = isolated.frame()
    with TestCase().assertRaises(TypeError):
        isolated.set_frame(dict(source, systems=dict(electric=dict(unknown=True))))
    assert isolated.frame() is before
    delete(isolated)
    delete(page)
    print("[通过] B05 多功能显示 MFD")


def check_b07():
    page = _create("B07")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.draft_submitted.connect(lambda *args: events.append(args))
    initial = view.frame()
    editor = view._editor
    editor.selectAll()
    QTest.keyClicks(editor, "FIR")
    assert view.draft() == "FIR" and initial["rows"][-1]["left"] == "LUMEN"
    QTest.keyClick(editor, Qt.Key_Escape)
    assert view.draft() is None and editor.text() == "LUMEN" and view.frame() is initial
    row = view._boxes()["L2"]
    QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(int(row.right()-10), int(row.center().y())))
    assert view.selected_field() == "right" and view.selected_id() == "L2"
    editor.selectAll()
    QTest.keyClicks(editor, "230")
    QTest.keyClick(editor, Qt.Key_Return)
    QTest.keyClick(view, Qt.Key_Return)
    assert events == [("L2", "230", 12)] and view.frame() is initial
    token = view.request_id()
    view.select_field("L3")
    assert view.selected_id() == "L2"
    assert not view.resolve_request(token, "applied", dict(initial, revision=13))
    lab.host.buttons["rejected"].click()
    assert view.edit_state() == "rejected" and view.frame() is initial
    view.edit("240")
    view.submit()
    assert not view.resolve_request(token, "rejected")
    lab.host.buttons["accepted"].click()
    assert view.edit_state() == "accepted" and view.frame() is initial and editor.isReadOnly()
    lab.host.buttons["applied"].click()
    assert view.frame()["rows"][1]["right"] == "240" and view.frame()["revision"] == 13
    assert view.frame()["rows"][1]["left"] == "NEXAL" and view.edit_state() == "applied"
    view.edit("250")
    view.submit()
    old = view.request_id()
    view.set_frame(dict(view.frame(), revision=15))
    assert view.edit_state() == "conflict" and not view.resolve_request(old, "accepted")
    view.set_config(read_only=True, row_count=2)
    view.edit("300")
    view.submit()
    assert not view.request_id() and len(view._boxes()) <= 2
    lab.choices.setCurrentIndex(2)
    assert editor.isReadOnly() and not grab(view).isNull()
    delete(page)
    print("[通过] B07 飞行管理显示与操作面板")


def check_b11():
    page = _create("B11")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.point_selected.connect(events.append)
    frame = view.frame()
    bow, stern = view._stations().values()
    assert bow.y() < stern.y() and view._quay()["bow"].x() > bow.x()
    assert "LASER" in view._summary() and "14:26:08" in view._summary()
    QTest.mouseClick(view, Qt.LeftButton, pos=stern.toPoint())
    assert events == ["stern"] and view.selected_point() == "stern"
    QTest.keyClick(view, Qt.Key_Up)
    QTest.keyClick(view, Qt.Key_Right)
    assert events[-1] == "bow" and view.instrument("thrusters").selected_id() == "ST1"
    pt = view._face.center().toPoint()
    QTest.mousePress(view, Qt.LeftButton, pos=pt)
    QTest.mouseMove(view, pos=pt+QPoint(23, 12))
    QTest.mouseRelease(view, Qt.LeftButton, pos=pt+QPoint(23, 12))
    assert view.frame() is frame and view._stations()["bow"].toPoint() == bow.toPoint()+QPoint(23, 12)
    QTest.keyClick(view, Qt.Key_Home)
    assert view._stations()["bow"] == bow
    lab.choices.setCurrentIndex(1)
    assert view._quay()["bow"].x() < view._stations()["bow"].x() and "LASER" in view._summary()
    view.set_config(bow_up=False)
    assert view._quay()["bow"].x() > view._stations()["bow"].x()
    assert view._stations()["bow"].y() > view._stations()["stern"].y()
    assert view.instrument("motion")._velocity("bow") == 9
    lab.choices.setCurrentIndex(2)
    assert not view._quay() and view.instrument("motion")._velocity("stern") is None
    lab.choices.setCurrentIndex(3)
    assert set(view._quay()) == {"bow"}
    lab.choices.setCurrentIndex(4)
    assert view._quay()["bow"] == view._stations()["bow"]
    view.set_config(show_offsets=False)
    assert not view._quay() and not grab(view).isNull()
    view.set_frame(dict(frame, beam=0))
    assert not view._stations()
    delete(page)
    print("[通过] B11 靠泊与低速操纵")


def check_b12():
    page = _create("B12")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.device_selected.connect(events.append)
    assert view.selected_device() == "ME1" and "PLC 02" in view._origin() and "14:26:08" in view._origin()
    frame = view.frame()
    QTest.keyClick(view, Qt.Key_Left)
    QTest.keyClick(view, Qt.Key_Down)
    assert events == ["P1", "P2"] and view._route("P2") == ("F2", "ME1", False, False)
    QTest.keyClick(view, Qt.Key_Left)
    assert view.selected_device() == "F2" and view.frame() is frame
    QTest.keyClick(view, Qt.Key_Right)
    QTest.keyClick(view, Qt.Key_Right)
    QTest.keyClick(view, Qt.Key_Right)
    assert view.selected_device() == "S1" and "PLC 03" in view._origin()
    view.set_config(shaft_links={})
    QTest.keyClick(view, Qt.Key_Left)
    assert view.selected_device() == "S1"
    view.set_config(shaft_links={"ME1":"S1"})
    QTest.keyClick(view, Qt.Key_Left)
    assert view.selected_device() == "ME1"
    view.select_device("fuel_path", "P1")
    lab.choices.setCurrentIndex(1)
    assert view._route("P1")[2:] == (None, None)
    assert view._text("pump_stopped") not in view._summary()
    assert view._text("unknown") in view._summary()
    view.set_config(show_topology=False)
    assert not grab(view).isNull() and not view._wide
    row = view._boxes()["fuel_path", "P2"]
    QTest.mouseClick(view, Qt.LeftButton, pos=row.center().toPoint())
    assert view.selected_device() == "P2" and view._route("P2")[2:] == (False, False)
    view.select_device("power", "G2")
    QTest.keyClick(view, Qt.Key_Right)
    assert view.selected_device() == "AC1" and "PMS" in view._origin()
    for system in view._systems:
        lab.restore()
        view.select_device(system)
        assert not grab(view).isNull()
        lab.clear()
        assert not grab(view).isNull() and view.selected_device() is None
    lab.choices.setCurrentIndex(2)
    assert not view._routes and abs(view.instrument("tanks")._numbers("F1")[3]-.72) < 1e-8
    assert view.instrument("propulsion")._feedback("S1")[0] == 720
    delete(page)
    print("[通过] B12 机舱监视")


def main():
    check_b12()
    check_b11()
    check_b07()
    check_b05()
    check_b09()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
