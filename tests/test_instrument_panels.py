# -*- coding: utf-8 -*-
"""组合面板的同帧输入、固定表位和独立断流。"""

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


def check_b01():
    page = _create("B01")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import FlightFrame
    layout = {k: v.geometry() for k, v in view._parts.items()}
    assert isinstance(view.frame(), FlightFrame)
    assert layout["attitude"].x() > layout["airspeed"].x()
    assert layout["turn"].y() > layout["airspeed"].y()
    sample = dict(view.frame())
    sample["attitude"] = Reading(quality="invalid")
    sample["airspeed"] = {"ias": 137}
    view.set_frame(sample)
    assert view.instrument("attitude").quality("roll") == "invalid"
    assert view.instrument("airspeed")._value("ias") == 137
    assert layout == {k: v.geometry() for k, v in view._parts.items()}
    changes = []
    view.focus_changed.connect(changes.append)
    before = view.frame()
    QTest.keyClick(view, Qt.Key_Right)
    QTest.keyClick(view, Qt.Key_Return)
    assert changes == ["attitude"]
    assert view.instrument("attitude").isVisible() and view.instrument("climb").isHidden()
    assert view.frame() is before
    QTest.keyClick(view, Qt.Key_Escape)
    assert layout == {k: v.geometry() for k, v in view._parts.items()}
    assert view.frame() is before
    with TestCase().assertRaises(TypeError):
        view.set_frame(dict(sample, climb={"typo": 12}))
    assert view.frame() is before
    lab.restore()
    assert view.instrument("attitude").quality("pitch") == "valid"
    delete(page)
    print("[通过] B01 经典六联表")


def check_b03():
    page = _create("B03")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import ConningDisplay
    now = 0.
    g = ConningDisplay(clock=lambda: now)
    base = dict(view.frame())
    def update(number, cog, sog, hdg=85, stw=7.2):
        fresh = lambda v, k: Reading(v, source="GNSS", channel=k, sequence=number, ttl_s=2)
        g.set_frame(base | {
            "heading": {"heading": hdg, "course_over_ground": fresh(cog, "cog"),
                        "heading_ref": "T", "course_ref": "T"},
            "speed": {"speed_through_water": stw, "speed_over_ground": fresh(sog, "sog"),
                      "sog_source": "GNSS", "stw_source": "LOG"},
        })
    heading, speed = g.instrument("heading"), g.instrument("speed")
    update(1, 97, 8.4, 84, 7.1)
    now = 1.9
    update(1, 97, 8.4)
    assert heading._value("course_over_ground") == 97
    now = 2.1
    g.refresh_data()
    assert heading.quality("course_over_ground") == speed.quality("speed_over_ground") == "stale"
    assert heading._value("heading") == 85 and speed._value("speed_through_water") == 7.2
    now = 2.5
    update(3, 98, 8.5)
    now = 2.7
    update(2, 40, 3)
    assert heading._value("course_over_ground") == 98
    assert speed._value("speed_over_ground") == 8.5
    assert g.frame()["speed"]["speed_over_ground"].received_at == 2.5
    g.set_frame(base | {"speed": {"speed_over_ground": 0},
                        "heading": {"heading": 84, "course_over_ground": Reading(40, quality="invalid")}})
    assert speed._value("speed_over_ground") == 0 and heading.angle_difference() is None
    assert g.instrument("depth")._value("depth") == 3.2
    assert g.instrument("rudder")._value("actual") == 6
    delete(g)
    view.set_config(orientation="north_up", show_order=False)
    assert not view.instrument("rudder").config()["show_order"]
    assert view.instrument("heading").config()["card_up"] == "north"
    QTest.keyClick(view, Qt.Key_Right)
    assert view.instrument("heading")._inspect == "course_over_ground"
    delete(page)
    print("[通过] B03 操船综合显示")


def check_b02():
    page = _create("B02")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import SixPack, FlightFrame
    other = SixPack()
    other.set_frame(view.frame())
    for key in view._parts:
        child, peer = view.instrument(key), other.instrument(key)
        assert child.data() == peer.data()
        assert child._channels.states == peer._channels.states
        assert all(child._format(k) == peer._format(k) for k in child._fields)
    assert view.instrument("turn")._value("slip") == other.instrument("turn")._value("slip")
    image = grab(view)
    frame = view.frame()
    view.set_frame(FlightFrame(dict(frame) | {"baro_altitude": Reading(quality="invalid")}))
    assert view.instrument("baro_altitude").quality("altitude") == "invalid"
    for key in ("attitude", "heading", "climb", "airspeed"):
        assert view.instrument(key).data() == other.instrument(key).data()
    updated = grab(view)
    assert image != updated
    assert image.copy(180, 50, 260, 210) == updated.copy(180, 50, 260, 210)
    QTest.keyClick(view, Qt.Key_Return)
    assert view._inspecting
    QTest.keyClick(view, Qt.Key_Escape)
    assert not view._inspecting
    view.set_config(show_slip=False, heading_span=70, show_pressure=False)
    assert not grab(view).isNull()
    delete(other)
    delete(page)
    print("[通过] B02 基础主飞行显示 PFD")


def check_compact():
    from demo.manual.examples import lessons
    for name in ("six_pack", "primary_flight_display", "conning_display"):
        view = lessons()[name].build()
        view.resize(360, 160)
        view.show()
        image = grab(view)
        assert view._compact() and all(c.isHidden() for c in view._parts.values())
        first = view.focused_instrument()
        frame = view.frame()
        QTest.keyClick(view, Qt.Key_Right)
        second = view.focused_instrument()
        assert second != first and grab(view) != image
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(14, 13))
        assert view.focused_instrument() == first
        QTest.keyClick(view, Qt.Key_Return)
        assert view._details
        view.resize(640, 400)
        assert not grab(view).isNull() and not view._details and not view._compact()
        assert view.focused_instrument() == first and view.frame() is frame
        delete(view)
    print("[通过] 三块面板小于紧凑尺寸时逐表浏览与恢复")


def main():
    check_compact()
    check_b02()
    check_b03()
    check_b01()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
