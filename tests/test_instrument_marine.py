# -*- coding: utf-8 -*-
"""航行基础仪表的单位、基准、独立数据源与只读交互。"""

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


def check_m02():
    page = _create("M02")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import MarineSpeed
    history = []
    view.source_inspected.connect(history.append)
    QTest.keyClick(view, Qt.Key_Down)
    QTest.keyClick(view, Qt.Key_Up)
    assert history == ["speed_through_water", "speed_over_ground"]
    now = 0.
    g = MarineSpeed(clock=lambda:now)
    sample = Reading(7.2, "kn", ttl_s=1)
    g.set_data({"speed_over_ground": 8.4, "speed_through_water": sample})
    now = 1.
    g.refresh_data()
    assert g.quality("speed_through_water") == "stale" and g._value("speed_over_ground") == 8.4
    g.set_data({"speed_over_ground": 0})
    assert g._format("speed_over_ground") == "0.0 kn"
    assert g.quality("speed_through_water") == "missing"
    delete(g)
    delete(page)
    print("[通过] M02 双航速 SOG / STW")


def check_m03():
    page = _create("M03")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    seen = []
    view.source_inspected.connect(seen.append)
    for v in (-4, 0, 4):
        view.set_data({"rate_of_turn": v, "derived": False})
        assert abs(view._angle() - 74*v/30) < .0001
        assert view._format("rate_of_turn").endswith("°/min")
        assert not grab(view).isNull()
    view.set_data({"rate_of_turn": Reading(.2, "deg_s"), "derived": True})
    assert view._value("rate_of_turn") == 12 and view.data()["rate_of_turn"].value == .2
    QTest.keyClick(view, Qt.Key_Return)
    assert view._details and seen == ["rate_of_turn"]
    QTest.keyClick(view, Qt.Key_Escape)
    assert not view._details
    delete(page)
    print("[通过] M03 转向率 ROT")


def check_m05():
    page = _create("M05")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    history = []
    view.unit_changed.connect(history.append)
    view.set_data({"depth": Reading(3.2, "m", reference="keel", reason="已修正"), "reference": "keel",
                   "transducer_id": "1"})
    before = view.data()
    assert view._format("depth") == "3.2 m" and view._format("reference") == "龙骨下"
    QTest.keyClick(view, Qt.Key_Right)
    assert view._format("depth") == "10.5 ft"
    QTest.keyClick(view, Qt.Key_Left)
    assert history == ["ft", "m"] and view.data() is before
    assert view._format("depth") == "3.2 m"
    delete(page)
    print("[通过] M05 水深仪")


def check_m06():
    page = _create("M06")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    history = []
    view.feedback_inspected.connect(history.append)
    view.set_data({"mode": "manual"})
    assert view._format("mode") == "手动操舵"
    view.set_data({"mode": "new-mode"})
    before = view.data()
    assert view._format("mode") == "未知"
    QTest.mouseClick(view, Qt.LeftButton)
    assert view._details and history == ["new-mode"]
    QTest.keyClick(view, Qt.Key_Escape)
    QTest.keyClick(view, Qt.Key_Right)
    assert view.data() is before
    lab.restore()
    assert view._format("feedback_at") == "14:32:08 UTC"
    with TestCase().assertRaises(ValueError):
        view.set_config(time_zone="Invalid/UnknownZone")
    delete(page)
    print("[通过] M06 操舵模式")


def check_r05():
    page = _create("R05")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import DataMap, FrameMeta
    assert view._format("tcpa") == "12 min"
    QTest.keyClick(view, Qt.Key_Right)
    assert view.data()["source"] == "TT" and view.quality("tcpa") == "missing"
    QTest.keyClick(view, Qt.Key_Escape)
    assert view.data()["source"] == "AIS" and view._value("cpa") == .8
    view.set_data({"track_id": "V18", "source": "AIS", "age": 0})
    assert view._format("tcpa") == "无预测" and view._value("cpa") is None
    view.set_data({"track_id": "V18", "source": "AIS", "cpa": 0, "tcpa": 0})
    assert view._format("tcpa") == "0 min" and view._format("cpa") == "0.00 NM"
    view.set_data({"track_id": "V18", "source": "AIS", "tcpa": -4})
    assert view._format("tcpa") == "已过最近点"
    view.set_data(DataMap(track_id="V18", source="AIS", distance=3.6, meta=FrameMeta(ttl_s=0)))
    assert view.quality("track_id") == "stale" and view._value("distance") is None
    delete(page)
    print("[通过] R05 船舶目标详情")


def main():
    check_r05()
    check_m05()
    check_m06()
    check_m02()
    check_m03()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
