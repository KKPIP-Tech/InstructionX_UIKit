# -*- coding: utf-8 -*-
"""航段与桥楼监测的坐标、时序和操作独立性"""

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


def check_m12():
    page = _create("M12")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view.selected_id() == "WP04" and view._value("revision") == "R07"
    events = []
    view.leg_selected.connect(events.append)
    QTest.keyClick(view, Qt.Key_Down)
    assert events == ["WP05"] and view._value("active") == "WP04"
    QTest.keyClick(view, Qt.Key_Return)
    assert view._expanded and "R08" in view._summary() and "R07" in view._summary()
    assert "122°23.8′W" in view._summary() and "37°47.7′N" in view._summary()
    lab.choices.setCurrentIndex(1)
    assert view._value("active") == "WP05" and view._value("revision") == "R08"
    assert view._value("draft") is None and len(events) == 1
    view.set_data({"active": "X", "legs": [{"id":"X", "end": (-1.99999, -179.99999),
                                            "course": 359.9, "length": 2}]})
    assert view._point("X") == ("02°00.0′S", "180°00.0′W")
    assert view._course("X") == "000° T"
    view.set_config(coord_format="decimal", course_ref="M")
    assert view._point("X")[0] == "1.99999°S" and view._course("X") == "000° M"
    view.set_data({"active":"X","legs":[{"id":"X","end":(91, 0)}]})
    assert view._point("X")[0] == view._text("invalid")
    delete(page)
    print("[通过] M12 航路点与航段表")


def check_m13():
    page = _create("M13")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._format("remaining") == "00:24" and view._format("to_line") == "0.08 NM"
    events = []
    view.turn_inspected.connect(events.append)
    QTest.keyClick(view, Qt.Key_Return)
    assert view._details and events == ["WP04"]
    QTest.keyClick(view, Qt.Key_Escape)
    assert view._value("passed") is False
    view.set_config(unit="m")
    assert view._format("to_line") == "148.16 m"
    lab.choices.setCurrentIndex(1)
    assert view._format("remaining") == view._text("wol_passed")
    assert view._format("to_line") == "-18.52 m"
    lab.choices.setCurrentIndex(2)
    before = grab(view)
    view.set_config(show_tangent=False)
    assert view._value("turn") == -45 and before != grab(view)
    lab.choices.setCurrentIndex(3)
    assert view._format("remaining") == view._text("blank")
    view.set_data(dict(lab.initial) | {"remaining": -1})
    assert view._format("remaining") == view._text("invalid")
    QTest.mouseClick(view, Qt.LeftButton, pos=view.rect().center())
    assert events == ["WP04", "WP04"]
    delete(page)
    print("[通过] M13 转舵线预告（WOL）")


def check_m15():
    page = _create("M15")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit._instruments.geo import east_north
    assert view.selected_index() == 24 and len(view._samples) == 25
    events = []
    view.sample_selected.connect(events.append)
    point = view._project(view._samples[2][-1]).toPoint()
    QTest.mouseClick(view, Qt.LeftButton, pos=point)
    assert events[-1] == 2
    QTest.keyClick(view, Qt.Key_Right)
    assert events[-1] == 3
    QTest.keyClick(view, Qt.Key_Escape)
    assert events[-1] == 24
    origin = view._value("anchor")
    QTest.keyClick(view, Qt.Key_Plus)
    assert view._value("anchor") == origin and view._project(view._samples[2][-1]).toPoint() != point
    view.set_config(trail_minutes=5)
    assert len(view._samples) == 6 and view._samples[0][0] == 19
    distance = view._distance()
    lab.choices.setCurrentIndex(1)
    assert view._status() == view._text("anchor_last") and view._distance() == distance
    assert view._value("anchor") == origin and view.selected_index() is None
    lab.choices.setCurrentIndex(2)
    assert view._status() == view._text("anchor_outside")
    lab.choices.setCurrentIndex(3)
    assert view._current() is None and view._status() == view._text("no_position")
    lab.restore()
    view.set_data(dict(lab.initial) | {"radius": 1, "outside": False})
    assert view._status() == view._text("anchor_inside")
    view.set_config(north_up=False, up_deg=90)
    assert view._project((1, 0)).y() < view._project((0, 0)).y()
    assert 220 < east_north((0,179.999), (0,-179.999))[0] < 224
    view.set_data(None)
    assert view._last is None
    delete(page)
    print("[通过] M15 锚泊监视与走锚警戒")


def check_m17():
    page = _create("M17")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._velocity("bow") == 9 and view._velocity("stern") == -5
    events = []
    view.station_selected.connect(events.append)
    QTest.keyClick(view, Qt.Key_Down)
    assert events == ["bow"]
    QTest.mouseClick(view, Qt.LeftButton, pos=view._rows()["stern"].center().toPoint())
    assert events[-1] == "stern"
    view.set_config(positive="astern_port")
    assert view._direction("surge") == view._text("astern") and view._velocity("bow") == -9
    assert view._direction("stern") == view._text("starboard_side")
    lab.restore()
    lab.choices.setCurrentIndex(1)
    assert view._direction("surge") == view._text("still")
    lab.choices.setCurrentIndex(2)
    assert view._velocity("bow") == 9 and view._velocity("stern") is None
    view.set_data(dict(lab.initial) | {"bow":Reading(1, reference="water")})
    assert view._velocity("bow") is None and view._velocity("surge") == 18
    delete(page)
    print("[通过] M17 船体纵移与艏艉横移速度")


def check_m19():
    page = _create("M19")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.unit_selected.connect(events.append)
    row = view._boxes()["S1"]
    initial = view.data()
    QTest.mousePress(view, Qt.LeftButton, pos=row.center().toPoint())
    QTest.mouseMove(view, row.center().toPoint()+QPoint(84, 0))
    QTest.mouseRelease(view, Qt.LeftButton, pos=row.center().toPoint()+QPoint(84, 0))
    assert events == ["S1"] and view.data() is initial
    QTest.keyClick(view, Qt.Key_Up)
    assert view.selected_id() == "B1"
    lab.choices.setCurrentIndex(1)
    assert view._signed("B1","actual") == -18 and view._signed("B1","ordered") == 55
    view.set_config(positive="port", show_order=False)
    assert view._signed("B1","actual") == 18 and "55" not in view._summary()
    lab.choices.setCurrentIndex(2)
    assert view._state("B1") == view._text("thruster_stopped") and view._signed("B1","actual") == 0
    assert view._state("S1") == view._text("thruster_fault") and view._signed("S1","actual") is None
    assert view._number("S1","actual") == view._text("missing")
    delete(page)
    print("[通过] M19 侧推器指令与反馈")


def check_m22():
    page = _create("M22")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    seen = []
    view.entry_inspected.connect(seen.append)
    snapshot = view.data()
    QTest.keyClick(view, Qt.Key_Right)
    assert seen == ["reply"] and view.data() is snapshot
    QTest.mouseClick(view, Qt.LeftButton, pos=view._rows()["order"].center().toPoint())
    assert seen[-1] == "order" and view.data() is snapshot
    assert view._result() == view._text("order_waiting")
    lab.choices.setCurrentIndex(1)
    assert view._value("replied_at") == snapshot["replied_at"] and view._value("order") == "FULL"
    lab.choices.setCurrentIndex(2)
    assert view._result() == view._text("order_match")
    view.set_config(time_zone="UTC+08:00")
    assert view._format("replied_at").startswith("22:32:15")
    lab.choices.setCurrentIndex(3)
    assert view._result() == view._text("order_waiting") and view._value("replied_at") is None
    with TestCase().assertRaises(ValueError):
        view.set_config(steps=("STOP", "STOP"))
    delete(page)
    print("[通过] M22 主机车钟应答")


def check_m26():
    page = _create("M26")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert "P1" in view._summary() and view._reading("滑油压力") == (380,"380 kPa",(250,500))
    events = []
    view.channel_selected.connect(events.append)
    QTest.keyClick(view,Qt.Key_Down)
    assert events == ["滑油温度"]
    lab.choices.setCurrentIndex(1)
    assert view._text("above") in view._reading("冷却液温度")[1]
    lab.choices.setCurrentIndex(2)
    assert view._reading("滑油压力")[0] is None and view._reading("滑油温度")[0] == 73
    QTest.keyClick(view,Qt.Key_Return)
    assert view._expanded
    lab.choices.setCurrentIndex(3)
    assert view._value("engine_id")=="ME2" and not view._expanded
    assert view._reading("滑油温度") == (62,"62 °C",(50,82)) and "滑油压力" not in view._index
    view.set_config(show_units=False, show_bounds=False)
    assert view._reading("滑油温度")[1] == "62" and "50" not in view._summary()
    delete(page)
    print("[通过] M26 主机温压监视")


def check_m29():
    page = _create("M29")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.tank_selected.connect(events.append)
    assert view._total("FW1") == 31 and view._total("F01") == 32
    QTest.mouseClick(view, Qt.LeftButton, pos=view._boxes()["F01"].center().toPoint())
    assert events == ["F01"] and "LT01" in view._summary()
    lab.choices.setCurrentIndex(1)
    assert view._numbers("F01") == (1.8,None,30,None) and view._total("F02") is None
    assert view._total("FW1") == 31
    lab.choices.setCurrentIndex(2)
    assert view._numbers("FW2")[3] is None and view._total("FW1") is None
    lab.choices.setCurrentIndex(3)
    assert view.selected_id() == "F01" and view._total("F01") == 32
    view.set_config(group_by="source", show_level=False)
    assert not view._level("F01") and view._ordered()[0] == "F01"
    QTest.keyClick(view, Qt.Key_Right)
    assert events[-1] == "F02" and view._total("F02") == 32
    view.set_data({"tanks":[*lab.initial["tanks"], lab.initial["tanks"][0]]})
    assert "F01" not in view._index and view._total("F02") is None
    delete(page)
    print("[通过] M29 舱柜液位与容量")


def check_m32():
    page = _create("M32")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit._instruments.drawing import polar
    seen = []
    view.peak_selected.connect(seen.append)
    frame = view.data()
    assert view._heel() == 8 and view._text("starboard_side") in view._caption()
    _, _, _, center, radius = view._layout()
    peaks = dict(view._peaks())
    assert peaks["port"] < 0 < peaks["starboard"]
    QTest.mouseClick(view, Qt.LeftButton, pos=polar(center,radius+7,peaks["starboard"]).toPoint())
    assert seen == ["starboard"] and "14°" in view._summary()
    QTest.keyClick(view,Qt.Key_Left)
    view.clearFocus()
    assert seen[-1] == "port" and view.data() is frame and dict(view._peaks()) == peaks
    view.set_config(positive="port")
    assert view._heel() == -8 and view._text("port_side") in view._caption()
    lab.restore()
    lab.choices.setCurrentIndex(2)
    assert view._value("period") is None and view._heel()==8
    lab.choices.setCurrentIndex(3)
    assert view._format("heel").endswith("↑") and dict(view._peaks())["starboard"] == 74
    lab.choices.setCurrentIndex(4)
    assert view._heel() is None and view._value("period")==9.6
    delete(page)
    print("[通过] M32 电子倾斜仪与横摇周期")


def check_m36():
    page = _create("M36")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    seen = []
    view.vmg_mode_changed.connect(seen.append)
    base = view.data()
    assert view._values() == ("+6.4 kt","WP4","SOG")
    QTest.keyClick(view, Qt.Key_Right)
    assert seen == ["wind"] and view._values() == ("-4 kt","TWD","STW")
    assert view.data() is base
    QTest.mouseClick(view, Qt.LeftButton, pos=view._tabs()["waypoint"].center().toPoint())
    assert seen[-1]=="waypoint" and view._values()[1]=="WP4"
    lab.choices.setCurrentIndex(1)
    QTest.keyClick(view, Qt.Key_Right)
    assert seen == ["wind","waypoint"] and view._mode("wind") is None
    lab.choices.setCurrentIndex(2)
    assert view._values()[0] == "-4 kt"
    lab.choices.setCurrentIndex(3)
    before = view.grab().toImage()
    view.set_config(show_projection=False)
    assert view.grab().toImage() != before and view._values()[0]=="+20 kt"
    view.set_data({"modes":[dict(base["modes"][0],target=""),base["modes"][1]]})
    assert view._mode("waypoint") is None
    delete(page)
    print("[通过] M36 有效航速（VMG）")


def check_m46():
    page = _create("M46")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    seen = []
    view.source_inspected.connect(seen.append)
    assert view._compare("GYRO2") == (2, "+2°")
    assert view._compare("GNSS") == (-1, "-1°")
    assert view._compare("MAG") == (None, view._text("ref_mismatch"))
    QTest.keyClick(view, Qt.Key_Down)
    assert view._value("primary") == "GYRO1" and seen == ["GYRO2"] and ".350" in view._summary()
    view.set_config(max_skew_ms=350)
    assert view._compare("GYRO2")[0] == 2
    view.set_config(max_skew_ms=349)
    assert view._compare("GYRO2") == (None,view._text("time_skew"))
    lab.restore()
    lab.choices.setCurrentIndex(1)
    assert view._value("primary") == "GYRO1" and all(view._compare(k)[0] is None for k in view._index)
    lab.choices.setCurrentIndex(2)
    assert view._compare("GNSS")[1] == view._text("time_skew")
    lab.choices.setCurrentIndex(3)
    assert view._compare("GYRO1")[0] == -2 and view._compare("GYRO2")[0] == 0
    values = lab.initial["sources"]
    view.set_data(dict(primary="GYRO1", sources=[values[0],dict(values[1],heading=Reading(1,reference="M"))]))
    assert view._compare("GYRO2")[0] is None
    delete(page)
    print("[通过] M46 多罗经航向比对")


def main():
    check_m46()
    check_m36()
    check_m32()
    check_m29()
    check_m26()
    check_m22()
    check_m19()
    check_m17()
    check_m15()
    check_m13()
    check_m12()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
