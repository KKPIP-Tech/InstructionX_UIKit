# -*- coding: utf-8 -*-
"""靠泊、机舱和值班设备的失效与操作边界。"""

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


def check_m14():
    page = _create("M14")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.sample_selected.connect(events.append)
    assert view.minimum_index() == 5 and view.selected_index() == 0
    assert (7, 9) not in tuple(view._segments()) and (7, 8) not in tuple(view._segments())
    pt = QPoint(round(view._x(3.2)), round(view._plot().center().y()))
    QTest.mouseMove(view, pt)
    assert events[-1] == 8 and view._text("no_prediction") in view._sample_text()
    QTest.keyClick(view, Qt.Key_Home)
    QTest.keyClick(view, Qt.Key_Right)
    assert events[-2:] == [0, 1]
    view.set_config(time_zone="UTC-07:00")
    assert "07:25" in view._sample_text()
    lab.choices.setCurrentIndex(1)
    assert view.minimum_index() is None
    lab.choices.setCurrentIndex(2)
    assert "-0.2" in view._note()
    a = grab(view)
    view.set_config(show_minimum=False)
    assert grab(view) != a
    view.set_data({"profile": [dict(along=0, clearance=0), {}, dict(along=3, clearance=1)]})
    assert view.minimum_index() == 0 and not tuple(view._segments())
    with TestCase().assertRaises(ValueError):
        view.set_config(time_zone="UTC-28:00")
    delete(page)
    print("[通过] M14 沿航线龙骨下净空（UKC）")


def check_m16():
    from InstructionX_UIKit.components import ManOverboardMarker
    page = _create("R14")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(ManOverboardMarker)
    view = layer.parent()
    page.ensureWidgetVisible(view)
    for _ in range(5):
        QApplication.processEvents()
    events = []
    layer.event_selected.connect(events.append)
    assert set(layer._points()) == {"initial", "latest"}
    data = dict(layer.data())
    assert all(37.04 <= data[k][0] <= 38.55 and -123.20 <= data[k][1] <= -121.55 for k in ("initial", "latest"))
    original = view.view_state()
    QTest.mouseClick(view, Qt.LeftButton, pos=layer._points()["initial"].toPoint())
    assert events == ["M07"] and layer._selected == "initial" and view._inspected is None
    QTest.keyClick(view, Qt.Key_Right)
    assert layer._selected == "latest" and events[-1] == "M07"
    QTest.keyClick(view, Qt.Key_Return)
    assert layer._expanded and not view._details and "14:56:08" in layer._summary()
    assert not grab(view).isNull()
    QTest.keyClick(view, Qt.Key_Escape)
    assert layer._selected is None
    before = layer._points()["initial"]
    view.set_config(orientation="heading")
    assert before != layer._points()["initial"]
    QTest.mouseClick(view, Qt.LeftButton, pos=layer._points()["latest"].toPoint())
    assert layer._selected == "latest" and view.view_state() is original
    layer.set_data(data | {"updated_at": data["at"].replace(hour=13)})
    assert set(layer._points()) == {"initial"} and layer._selected is None
    layer.set_data(data | {"latest": Reading(data["latest"], reference="LOCAL")})
    assert set(layer._points()) == {"initial"}
    layer.set_data(data | {"latest": (37.08, -122.63)})
    assert set(layer._points()) == {"initial"}
    QTest.keyClick(view, Qt.Key_M)
    assert layer._selected == "initial"
    view.set_provider(None)
    assert not layer._points()
    QTest.keyClick(view, Qt.Key_Escape)
    assert layer._selected is None and not layer._expanded
    layer.set_visible(False)
    assert layer._selected is None
    delete(page)
    print("[通过] M16 人员落水标记（MOB）")


def check_m18():
    page = _create("M18")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.station_selected.connect(events.append)
    original = dict(view.data())
    assert view._sign() == 1 and view._rate("bow") == 6 and view._rate("stern") == -2
    face = view._rows()["bow"].united(view._rows()["stern"]).adjusted(0, 0, -214, 0)
    x, pts = view._dock(face)
    assert x > pts["bow"].x() > pts["stern"].x()
    QTest.mouseClick(view, Qt.LeftButton, pos=pts["stern"].toPoint())
    assert events == ["stern"] and view.selected_axis() == "stern"
    QTest.keyClick(view, Qt.Key_Up)
    assert events[-1] == "bow"
    view.set_data(original | {"side": "port"})
    x2, pts2 = view._dock(face)
    assert x2 < pts2["bow"].x() < pts2["stern"].x()
    assert abs(pts2["bow"].x()-x2-x+pts["bow"].x()) < .01
    assert view._rate("bow") == 6
    view.set_config(positive="opening")
    assert view._rate("bow") == -6 and view._rate("stern") == 2
    view.set_data(original | {"bow_gap": -2, "bow_rate": None})
    assert set(view._dock(face)[1]) == {"stern"} and view._rate("bow") is None
    view.set_data(original | {"side": "?"})
    assert view._dock(face) == (None,{}) and view._rate("bow") is None
    with TestCase().assertRaises(ValueError):
        view.set_config(digits=1.4)
    delete(page)
    print("[通过] M18 艏艉距岸与靠近速率")


def check_m23():
    page = _create("M23")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.shaft_selected.connect(events.append)
    assert round(view._angle("actual"),2) == 33.12
    QTest.keyClick(view, Qt.Key_Right)
    assert events == ["S2"] and view.data()["shaft_id"] == "S2"
    assert view.config()["limits"] == (-20, 30) and view._format("actual").endswith("°")
    assert abs(view._angle("ordered")+7/22*72) < 1e-6
    assert view._text("astern") in view._caption("actual")
    view.set_config(positive="astern")
    assert view._text("ahead") in view._caption("actual")
    QTest.mouseClick(view, Qt.LeftButton, pos=view._selector().center().toPoint())
    assert events[-1] == "P1" and view.config()["limits"] == (-100, 100)
    lab.choices.setCurrentIndex(2)
    assert view._angle("actual") == 0
    view.set_data(dict(view.data()) | {"zero": 100})
    assert view._angle("actual") is None and view._angle("ordered") is None
    lab.restore()
    view.set_data(dict(view.data()) | {"actual": -101})
    assert view._angle("actual") is None and view._angle("ordered") is not None
    standalone = type(view)()
    standalone.set_data(view.data())
    standalone.set_config(shaft_ids=("P1", "S2"))
    standalone.shaft_selected.connect(events.append)
    QTest.keyClick(standalone, Qt.Key_Left)
    assert events[-1] == "S2" and standalone.data()["shaft_id"] == "P1"
    with TestCase().assertRaises(ValueError):
        standalone.set_config(shaft_ids=("P1","P1"))
    delete(standalone)
    delete(page)
    print("[通过] M23 可调螺距桨（CPP）")


def check_m25():
    page = _create("M25")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.channel_selected.connect(events.append)
    assert "14:20" in view._stamp("speed") and "RPM" in view._stamp("speed")
    QTest.keyClick(view, Qt.Key_Right)
    assert events == ["torque"] and "TQ" in view._summary()
    assert view._format("torque") == "+42.5 kN·m"
    lab.choices.setCurrentIndex(1)
    view.set_config(show_sign=False, torque_digits=2)
    assert view._format("torque") == "-19.75 kN·m" and view._format("speed") == "120 rpm"
    QTest.mouseClick(view, Qt.LeftButton, pos=view._rows()["power"].center().toPoint())
    assert events[-1] == "power"
    lab.choices.setCurrentIndex(2)
    assert view._value("power") is None and view.quality("torque") == "valid"
    view.set_data(dict(view.data()) | {"torque": Reading(99, unit="kW")})
    assert view.quality("torque") == "invalid" and view._value("speed") == 120
    delete(page)
    print("[通过] M25 轴系扭矩与功率")


def check_m27():
    page = _create("M27")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.estimate_inspected.connect(events.append)
    assert view._ratio() == .6
    QTest.mouseClick(view, Qt.LeftButton, pos=view._predictions().center().toPoint())
    assert events == ["SOG"] and view._details
    QTest.keyClick(view, Qt.Key_Escape)
    lab.choices.setCurrentIndex(1)
    assert view._format("hours") == view._text("missing") and view._value("flow") == 0
    assert "inf" not in view._summary()
    lab.choices.setCurrentIndex(2)
    QTest.keyClick(view, Qt.Key_Return)
    assert events[-1] == "STW"
    QTest.keyClick(view, Qt.Key_Escape)
    lab.choices.setCurrentIndex(3)
    assert view.quality("hours") == "stale" and view._format("range_nm") == view._text("stale")
    assert view._value("available") == 3600 and view.quality("flow") == "valid"
    view.set_data(dict(lab.initial) | {"speed_ref": "?", "capacity": 0})
    assert view._ratio() is None and view._format("range_nm") == view._text("no_prediction")
    QTest.keyClick(view, Qt.Key_Return)
    assert len(events) == 2
    delete(page)
    print("[通过] M27 燃油消耗与续航")


def check_m28():
    page = _create("M28")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.node_selected.connect(events.append)
    assert view._ordered() == ("G1", "A", "G2", "B") and view._split()
    assert view._contact("G2") is True and view._contact() is False
    before = view.frame()
    QTest.keyClick(view, Qt.Key_Right)
    assert events == ["A"] and "440 V" in view._summary() and "60.0 Hz" in view._summary()
    QTest.mouseClick(view, Qt.LeftButton, pos=view._boxes()["G2"].center().toPoint())
    assert events[-1] == "G2" and view.frame() is before
    assert "235 kW" in view._summary() and view._bus_id("G2") == "B"
    lab.choices.setCurrentIndex(1)
    assert view._contact() is True and view._bus_id("G2") == "B"
    a = grab(view)
    lab.choices.setCurrentIndex(2)
    assert view._contact("G2") is None and view._contact("G1") is True and a != grab(view)
    lab.choices.setCurrentIndex(3)
    assert view._topology()["A"] == ["G1", "G3"] and view._contact("G3") is False
    view.set_config(show_frequency=False)
    assert "Hz" not in view._metrics("A")
    view.set_frame(dict(before) | {"generators": [dict(id="GEN", bus="missing", breaker="?", power=0)]})
    assert not view._split() and view._contact("GEN") is None
    assert view._bus_id("GEN") is None and not grab(view).isNull()
    view.set_frame(dict(before) | {"generators": [dict(id="A", bus="B", breaker="closed", power=0)]})
    with TestCase().assertRaises(KeyError):
        view.set_selected_id("A")
    delete(page)
    print("[通过] M28 发电机与母线负载")


def check_m31():
    page = _create("M31")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.space_selected.connect(events.append)
    assert view._fraction() == .7 and view._format("high") == view._text("bilge_trip")
    assert view._format("pump") == view._text("pump_running")
    QTest.keyClick(view, Qt.Key_Right)
    assert events == ["ER2"] and view._fraction() is None
    assert view._value("high") is True and view._value("pump") == "stopped"
    snapshot = grab(view)
    view.set_config(show_section=False)
    assert grab(view) != snapshot
    QTest.mouseClick(view, Qt.LeftButton, pos=view._selector().center().toPoint())
    assert events[-1] == "ER1" and view._fraction() == .7
    lab.choices.setCurrentIndex(2)
    assert view._value("pump_fault") and view._value("high")
    lab.choices.setCurrentIndex(3)
    assert view._value("high") is None and view._value("pump_fault") is False
    with TestCase().assertRaises(ValueError):
        view.set_config(scale_cm=0)
    delete(page)
    print("[通过] M31 舱底水监测")


def check_m33():
    page = _create("M33")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.station_selected.connect(events.append)
    assert view._direction() == view._text("trim_aft")
    QTest.keyClick(view, Qt.Key_Right)
    assert events[-1] == "midship"
    view.set_config(show_midship=False)
    assert view.selected_axis() == "aft" and "midship" not in view._rows()
    QTest.mouseClick(view, Qt.LeftButton, pos=view._rows()["forward"].center().toPoint())
    assert events[-1] == "forward" and view._value("positive") == "aft"
    lab.choices.setCurrentIndex(1)
    assert view._direction() == view._text("trim_aft") and view._format("trim").startswith("-")
    lab.choices.setCurrentIndex(2)
    assert view._value("trim") is None and view._direction() == view._text("unknown")
    assert view._value("forward") == 5.8 and not grab(view).isNull()
    lab.choices.setCurrentIndex(3)
    assert view._direction() == view._text("trim_forward")
    view.set_data(dict(view.data()) | {"positive": "?"})
    assert view._direction() == view._text("unknown")
    delete(page)
    print("[通过] M33 艏艉吃水与纵倾")


def check_m34():
    page = _create("M34")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.sample_selected.connect(events.append)
    assert view.selected_index() == 6 and view._text("measured") in view._sample_text()
    assert "11:00" in view._note() and "17:00" in view._note()
    QTest.keyClick(view, Qt.Key_Right)
    assert events == [7] and view._text("forecast") in view._sample_text()
    QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(round(view._x(view._points[3][0])), round(view._plot().center().y())))
    assert events[-1] == 3
    lab.choices.setCurrentIndex(1)
    assert view._text("unknown") in view._heading() and view.selected_index() == 6
    QTest.keyClick(view, Qt.Key_End)
    lab.choices.setCurrentIndex(2)
    assert view.selected_index() == 6 and "T04" in view._heading() and "MSL" in view._heading()
    view.set_config(time_zone="UTC-07:00")
    assert "07:00" in view._sample_text() and "10:00" in view._note()
    img = grab(view)
    view.set_config(show_extrema=False)
    assert not view._note() and img != grab(view)
    rows = list(view.data()["samples"])
    rows[3] = dict(rows[3], height=None)
    rows[5] = dict(rows[5], forecast=None)
    view.set_data(dict(view.data()) | {"samples": rows})
    assert (2,3) not in tuple(view._segments()) and (4,5) not in tuple(view._segments())
    view.set_data({"station": "T08", "samples": []})
    assert view.selected_index() is None and not view._points
    delete(page)
    print("[通过] M34 潮位与高低潮时刻")


def check_m41():
    page = _create("M41")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.phase_inspected.connect(events.append)
    initial = view.data()
    assert view._format("remaining") == "03:04"
    QTest.mouseClick(view, Qt.LeftButton, pos=view._band().center().toPoint())
    assert events == ["dormant"] and view._details
    QTest.keyClick(view, Qt.Key_Escape)
    view.refresh_data()
    assert view.data() is initial and view._format("remaining") == "03:04"
    lab.choices.setCurrentIndex(2)
    assert "14:30" in view._report() and view._format("remaining") == view._text("blank")
    assert view._value("remaining") == 184
    lab.choices.setCurrentIndex(3)
    view.set_config(format="seconds", show_stages=False)
    assert view._format("remaining") == "10 s"
    QTest.keyClick(view, Qt.Key_Return)
    assert events[-1] == "stage2"
    QTest.keyClick(view, Qt.Key_Return)
    assert view._value("phase") == "stage2"
    with TestCase().assertRaises(ValueError):
        view.set_config(stages=("x", "x"))
    delete(page)
    print("[通过] M41 驾驶台值班报警状态（BNWAS）")


def check_m42():
    page = _create("M42")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.channel_selected.connect(events.append)
    QTest.keyClick(view, Qt.Key_Down)
    assert events[-1] == "雷达画面"
    assert view.missing_intervals(events[-1]) == ((-60, -40),)
    assert "14:31:08" in view._summary() and "14:31:28" in view._summary()
    lab.choices.setCurrentIndex(1)
    assert "14:32:08" in view._summary() and view._text("vdr_replay") in view._heading()
    view.set_config(interval_s=1, time_zone="UTC-07:00")
    assert "07:32:08" in view._stamp() and view.missing_intervals("雷达画面") == ((-12, -8),)
    lab.choices.setCurrentIndex(3)
    assert view._text("device_lost") in view._heading()
    before = view.data()
    QTest.mouseClick(view, Qt.LeftButton, pos=view._boxes()["船位"].center().toPoint())
    assert view.data() is before and not view.missing_intervals("船位")
    view.set_data({"channels": [dict(id="Q", samples=["?", "ok", "ok", "missing", None])]})
    assert view.missing_intervals("Q") == ((-5, -4), (-2, 0))
    assert "-5 s" in view._summary()
    QTest.keyClick(view, Qt.Key_Right)
    assert view._interval_index == 1 and view.selected_id() == "Q"
    with TestCase().assertRaises(ValueError):
        view.set_config(interval_s=0)
    delete(page)
    print("[通过] M42 航行数据记录仪状态（VDR）")


def check_m43():
    page = _create("M43")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.message_opened.connect(events.append)
    before = view.frame()
    assert len(view._index) == 3 and view.selected_index() == 0 and view._body.isReadOnly()
    assert view._body.toPlainText() == before["messages"][0]["body"]
    QTest.keyClick(view, Qt.Key_Return)
    assert events == [0] and view.frame()["messages"][0]["read"] is True
    assert before["messages"][0]["read"] is False and before["messages"][0]["body"] == view._body.toPlainText()
    assert view._index[view._ordered()[0]] == 1 and view.selected_index() == 0
    QTest.keyClick(view, Qt.Key_Escape)
    QTest.keyClick(view, Qt.Key_Down)
    assert view.selected_index() == 2 and "11:30" in view._summary()
    QTest.mouseClick(view, Qt.LeftButton, pos=view._boxes()[view._ordered()[0]].center().toPoint())
    assert events[-1] == 1 and view._text("navtex_partial") in view._summary()
    view.setFixedWidth(286)
    QApplication.processEvents()
    assert view._body.isVisible() and not view._boxes()
    QTest.keyClick(view._body, Qt.Key_Escape)
    assert not view._expanded and view._body.isHidden() and view._boxes()
    standalone = type(view)()
    standalone.resize(286, 248)
    text = "<b>TEST</b>\n"*150
    row = dict(before["messages"][0], body=text)
    standalone.set_frame({"messages": [row, row]})
    standalone.show()
    QTest.keyClick(standalone, Qt.Key_Return)
    QApplication.processEvents()
    assert len(standalone._index) == 2 and not standalone.frame()["messages"][0]["read"]
    assert standalone._body.toPlainText() == text
    QTest.keyClick(standalone, Qt.Key_PageDown)
    assert standalone._body.verticalScrollBar().value() > 0
    standalone.set_frame(None)
    assert standalone.selected_index() is None and not standalone._body.toPlainText()
    delete(standalone)
    delete(page)
    print("[通过] M43 航行安全信息收件箱（NAVTEX）")


def check_m45():
    page = _create("M45")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.lamp_selected.connect(events.append)
    before = view.data()
    points = view._lights()
    assert points["P1"].x() < points["S1"].x() and view._actual("N2") is None
    QTest.mouseClick(view, Qt.LeftButton, pos=points["P1"].toPoint())
    assert events == ["P1"] and view.data() is before
    QTest.keyClick(view, Qt.Key_Down)
    assert events[-1] == "S1"
    view.set_config(bow_up=False)
    assert view._lights()["P1"].x() > view._lights()["S1"].x()
    QTest.mouseClick(view, Qt.LeftButton, pos=view._lights()["P1"].toPoint())
    lab.choices.setCurrentIndex(1)
    assert "线路异常" in view._summary() and view._actual("P1") is False
    lab.choices.setCurrentIndex(2)
    assert all(view._actual(k) is None and view._order_text(k) == view._text("on") for k in view._index)
    assert view._indication("S1") == view._text("lamp_pending")
    view.set_data({"lamps": [dict(id="X", location="port", actual=Reading(True, quality="suspect")),
                             dict(id="Y", location="port", actual=True)]})
    assert not view._lights() and view._actual("X") is None and view._actual("Y")
    view.setFixedSize(258, 226)
    QApplication.processEvents()
    view.set_selected_id("X")
    QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(200, 203))
    assert view.selected_id() == "Y" and not grab(view).isNull()
    delete(page)
    print("[通过] M45 航行灯与信号灯监视")


def main():
    check_m45()
    check_m43()
    check_m42()
    check_m41()
    check_m34()
    check_m33()
    check_m31()
    check_m28()
    check_m27()
    check_m25()
    check_m23()
    check_m18()
    check_m16()
    check_m14()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
