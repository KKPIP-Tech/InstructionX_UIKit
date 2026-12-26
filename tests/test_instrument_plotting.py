# -*- coding: utf-8 -*-
"""外部图面、量测、时间窗和草稿版本约束。"""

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


def check_r11():
    from InstructionX_UIKit.components import LightningLayer
    page = _create("R24")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(LightningLayer)
    view = layer.parent()
    page.ensureWidgetVisible(view)
    for _ in range(5):
        QApplication.processEvents()
    events = []
    layer.window_changed.connect(events.append)
    assert len(layer._points()) == 5
    original = layer.data()
    old = layer._points()["L1"]
    QTest.mouseClick(view, Qt.LeftButton, pos=layer._points()["L3"].toPoint())
    assert layer._selected == "L3" and "DF" in layer._info() and layer._text("flash_bearing") in layer._info()
    assert "NM" not in layer._info()
    QTest.keyClick(view, Qt.Key_Right)
    assert layer._selected == "L4"
    QTest.keyClick(view, Qt.Key_Minus)
    assert events == [540] and layer._selected is None and len(layer._records()) == 4
    QTest.mouseClick(view, Qt.LeftButton, pos=layer._buttons()[1].center().toPoint())
    assert events[-1] == 600 and layer.data() is original and len(layer._records()) == 5
    view.set_config(orientation="north")
    assert layer._points()["L1"] != old
    QTest.keyClick(view, Qt.Key_L)
    assert layer._selected == "L1" and "37 s" in layer._info()
    QTest.keyClick(view, Qt.Key_Escape)
    assert layer._selected is None
    QTest.keyClick(view, Qt.Key_Plus, Qt.ControlModifier)
    assert view.config()["range_nm"] < 18 and len(events) == 2
    layer.set_data({"events":[dict(id="Z", bearing=Reading(17, reference="M"), age=30, range=0)]})
    assert not layer._records()
    with TestCase().assertRaises(ValueError):
        layer.set_config(window_s=1.1)
    delete(page)
    print("[通过] R11 闪电活动")


def check_r13():
    page = _create("R13")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    page.ensureWidgetVisible(view)
    for _ in range(5):
        QApplication.processEvents()
    events = []
    view.feature_selected.connect(events.append)
    assert view.map_transform() and len(view._features()) == 17
    assert view.view_state()["airport"] == "KSFO" and view._own() == view.center_position()
    before = view.view_state()
    for obj in view.map_transform().features:
        assert all(37.6 <= a <= 37.64 and -122.40 <= b <= -122.35 for a, b in obj["path"])
    def hit():
        start, end = view._features()["10L–28R"][0]
        return (.75*start+.25*end).toPoint()
    QTest.mouseClick(view, Qt.LeftButton, pos=hit())
    assert events == ["10L–28R"] and "3618" in view._footer()
    old = hit()
    QTest.keyClick(view, Qt.Key_Right)
    assert hit() != old and view.center_position() != view._own()
    QTest.keyClick(view, Qt.Key_Home)
    assert hit() == old
    QTest.keyClick(view, Qt.Key_Plus)
    view.set_config(orientation="heading")
    assert hit() != old and view.view_state() is before
    QTest.keyClick(view, Qt.Key_Escape)
    QTest.mouseClick(view, Qt.LeftButton, pos=hit())
    assert view.selected_feature() == "10L–28R"
    lab.choices.setCurrentIndex(1)
    assert view._own() is None and view.map_transform() and view.center_position() == before["center"]
    lab.choices.setCurrentIndex(2)
    QTest.keyClick(view, Qt.Key_Escape)
    assert view._own() is None and view._text("map_no_position") in view._footer()
    lab.choices.setCurrentIndex(3)
    assert view.map_transform() is None and view.surface_status() == "cycle_mismatch"
    lab.choices.setCurrentIndex(4)
    assert view.map_transform() is None and view.selected_feature() is None and view._center is None
    lab.restore()
    QTest.keyClick(view, Qt.Key_F)
    assert view.selected_feature() == "10L–28R"
    view.set_provider(None)
    assert view.selected_feature() is None and not view._features()
    delete(page)
    print("[通过] R13 机场场面图")


def check_r16():
    from InstructionX_UIKit.components import DepthContourLayer
    page = _create("R14")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(DepthContourLayer)
    view = layer.parent()
    page.ensureWidgetVisible(view)
    for _ in range(5):
        QApplication.processEvents()
    events = []
    layer.contour_selected.connect(events.append)
    original = layer.data()
    assert layer._ready() and len(list(layer._segments())) == 30
    assert all(37.83 < a < 37.88 and -122.43 < b < -122.34 for row in original["contours"] for a,b in row["path"])
    QTest.keyClick(view, Qt.Key_Tab)
    assert events == [6.] and "禁止导航" in layer._summary()
    assert "Mapzen" not in layer._summary()
    QTest.keyClick(view, Qt.Key_Tab)
    assert events[-1] == 10.
    QTest.keyClick(view, Qt.Key_Escape)
    assert layer._selected is None
    def pick():
        _, a, b = [seg for seg in layer._segments() if seg[0] == 10][5]
        QTest.mouseClick(view, Qt.LeftButton, pos=((a+b)*.5).toPoint())
        assert events[-1] == 10 and layer._selected == 10
    pick()
    layer.set_requested(11)
    assert not layer._ready() and not tuple(layer._segments())
    layer.set_data(original)
    assert not layer._ready() and layer._text("contour_pending") in layer._summary()
    layer.set_data(dict(original) | {"requested": 11, "effective": 15})
    assert layer._ready() and layer._value("effective") == 15
    fresh = layer.data()
    layer.set_data(dict(fresh) | {"revision": 7})
    assert layer.data() is fresh and layer._ready()
    QTest.keyClick(view, Qt.Key_Plus)
    assert view.viewport_revision() == 9 and layer._ready()
    view.set_config(orientation="heading")
    pick()
    a = grab(view)
    layer.set_config(show_soundings=False)
    assert grab(view) != a
    layer.set_data(None)
    layer.set_data(dict(original))
    assert not layer._ready()
    layer.set_data(dict(original) | {"revision": 9, "datum": None})
    assert not tuple(layer._segments())
    delete(page)
    print("[通过] R16 安全等深线与水深标注")


def check_r18():
    from InstructionX_UIKit.components import ParallelIndexLayer
    page = _create("R02")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(ParallelIndexLayer)
    view = layer.parent()
    page.ensureWidgetVisible(view)
    for _ in range(5):
        QApplication.processEvents()
    events = []
    layer.line_edited.connect(lambda *args: events.append(args))
    start = layer.data()
    point, a, b = layer._geometry("PI-2")
    QTest.mouseClick(view, Qt.LeftButton, pos=point.toPoint())
    assert layer._current == "PI-2"
    QTest.keyClick(view, Qt.Key_Right)
    QTest.keyClick(view, Qt.Key_Up)
    assert events[-1] == ("PI-2", 38, 2.95) and layer.line_values("PI-1") == (37, 1.76, "starboard")
    assert layer.data() is start and layer._before
    QTest.keyClick(view, Qt.Key_Escape)
    assert events[-1] == ("PI-2", 37, 2.85) and not layer._before
    QTest.keyClick(view, Qt.Key_H)
    moved = layer._geometry("PI-2")[0]
    bearing, distance = view.unproject(moved)
    assert point != moved and abs(bearing-307)<.001 and abs(distance-2.85)<.001
    QTest.keyClick(view, Qt.Key_Down)
    QTest.keyClick(view, Qt.Key_Return)
    assert not view._details and layer.line_values("PI-2")[0] == 36
    QTest.keyClick(view, Qt.Key_Escape)
    QTest.keyClick(view, Qt.Key_P)
    assert layer._current == "PI-1"
    count = len(events)
    view.set_echo_frame(dict(view.echo_frame()) | {"heading": None})
    QTest.keyClick(view, Qt.Key_Up)
    assert len(events) == count and not layer._geometry("PI-1")
    layer.set_data(dict(start) | {"reference": "R"})
    assert layer._axis() is None
    delete(page)
    print("[通过] R18 平行标绘线 PI")


def check_r19():
    from InstructionX_UIKit.components import RadarZoneLayer
    page = _create("R02")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(RadarZoneLayer)
    view = layer.parent()
    page.ensureWidgetVisible(view)
    for _ in range(5):
        QApplication.processEvents()
    from InstructionX_UIKit.components import Button
    events = []
    layer.zone_requested.connect(lambda *args: events.append(args))
    buttons = {b.text(): b for b in page.findChildren(Button)}
    assert not buttons["模拟采用"].isEnabled()
    initial = layer.data()
    point = layer._points("Z1")[0].toPoint()
    QTest.mousePress(view, Qt.LeftButton, pos=point)
    QTest.mouseMove(view, point+QPoint(16, 2))
    QTest.mouseRelease(view, Qt.LeftButton, pos=point+QPoint(16, 2))
    assert layer.draft_vertices() and not events and layer.data() is initial
    assert layer.draft_vertices()[0] != initial["zones"][0]["vertices"][0]
    QTest.keyClick(view, Qt.Key_Escape)
    assert layer.draft_vertices() is None
    QTest.keyClick(view, Qt.Key_Z)
    assert layer.selected_zone() == "Z2"
    QTest.keyClick(view, Qt.Key_BracketRight)
    QTest.keyClick(view, Qt.Key_Right)
    draft = layer.draft_vertices()
    assert draft[1] != initial["zones"][1]["vertices"][1] and draft[0] == initial["zones"][1]["vertices"][0]
    QTest.keyClick(view, Qt.Key_H)
    assert layer.draft_vertices() == draft
    QTest.keyClick(view, Qt.Key_Return)
    QTest.keyClick(view, Qt.Key_Return)
    assert len(events) == 1 and events[0][0] == "Z2" and tuple(events[0][1]) == draft and events[0][2] == 17
    assert layer.is_pending() and layer.data() is initial and buttons["模拟采用"].isEnabled()
    layer.set_visible(False)
    layer.set_visible(True)
    assert layer.is_pending() and len(events) == 1
    layer.reject_request("Z1", 17)
    assert layer.is_pending()
    buttons["模拟拒绝"].click()
    assert not layer.is_pending() and layer.draft_vertices() == draft
    QTest.keyClick(view, Qt.Key_Return)
    buttons["模拟采用"].click()
    assert not layer.is_pending() and not layer.draft_vertices()
    assert layer.data()["version"] == 18 and layer.data()["zones"][1]["vertices"] == draft
    layer.set_data(initial)
    assert layer.data()["version"] == 18
    layer.set_data(dict(layer.data()) | {"editable": False})
    QTest.keyClick(view, Qt.Key_Up)
    assert not layer.draft_vertices()
    layer.set_data(dict(initial) | {"version": 19, "zones": [dict(id="x", vertices=[(37.7,-122.22)]*3, enabled=True)]})
    assert not layer.selected_zone() and not grab(view).isNull()
    delete(page)
    print("[通过] R19 警戒区与捕获区")


def main():
    from demo.instruments.map_provider import provider_source
    from demo.instruments.scene_provider import scene_source
    from demo.instruments.terrain import bay_heights
    from inspect import getsource
    for script in (provider_source(), scene_source(), getsource(bay_heights)):
        assert "导航" in script
        assert not any(word in script for word in ("Census", "Mapzen", "CC0", "attribution.md"))
        compile(script, "<离线地形示意>", "exec")
    notices = (Path(__file__).resolve().parents[1]/"THIRD-PARTY.md").read_text(encoding="utf-8")
    assert all(word in notices for word in ("uscensusbureau", "CC0 1.0", "Mapzen", "attribution.md"))
    check_r19()
    check_r18()
    check_r16()
    check_r13()
    check_r11()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
