# -*- coding: utf-8 -*-
"""组合导航、机组告警与综合驾驶台的输入隔离和跨图选择。"""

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


def check_b04():
    page = _create("B04")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from datetime import datetime,timezone
    from InstructionX_UIKit._instruments.drawing import polar
    from InstructionX_UIKit.components import EchoFrame, FrameMeta, NavigationDisplay, PanelFrame
    chart = view.instrument("map_data")
    frame = view.frame()
    assert view._true_heading()==70 and view._available("radar")
    assert all(37.04<=y<=38.55 and -123.20<=x<=-121.55 for y,x in (*frame["map_data"]["flight_plan"],frame["map_data"]["own"]))
    seen = []
    view.waypoint_selected.connect(seen.append)
    for key,bearing in ((Qt.Key_H,70),(Qt.Key_T,82),(Qt.Key_N,0)):
        QTest.keyClick(view,key)
        image = grab(chart)
        assert chart.map_transform().bearing==bearing
        if key!=Qt.Key_N:
            point = polar(chart._face().center(),chart._radius()*37.5/48,70-bearing-65+130*11/63)
            pixel = color(image,point.x(),point.y())
            assert pixel.red()>pixel.green()+50,(pixel.name(),point)
            view.set_config(show_weather=False)
            assert color(grab(chart),point.x(),point.y())!=pixel
            view.set_config(show_weather=True)
        pt = chart.project(frame["map_data"]["flight_plan"][1])
        QTest.mouseClick(chart,Qt.LeftButton,pos=pt.toPoint())
        assert view.selected_waypoint()=="BIRCH"
    assert seen==["BIRCH"] and view.frame()["map_data"]["active_leg"]==0
    QTest.keyClick(view,Qt.Key_Right)
    assert seen[-1]=="CEDAR"
    QTest.keyClick(view,Qt.Key_Return)
    assert view._expanded and not grab(view).isNull()
    QTest.keyClick(view,Qt.Key_Escape)
    QTest.keyClick(view,Qt.Key_Plus)
    assert chart.config()["range_nm"]==9 and view.frame() is frame
    lab.choices.setCurrentIndex(1)
    assert not view._available("radar") and view._available("traffic")
    lab.choices.setCurrentIndex(2)
    QTest.keyClick(view,Qt.Key_H)
    assert view._true_heading() is None and chart.surface_status()=="map_no_direction"
    lab.choices.setCurrentIndex(3)
    assert not view._available("traffic") and view._available("radar")
    lab.choices.setCurrentIndex(4)
    assert chart.surface_status()=="no_license" and view.instrument("leg").data()["end"]=="BIRCH"
    lab.restore()
    with TestCase().assertRaises(TypeError):
        view.set_frame(dict(frame)|{"map_data":{"invalid_field":1}})
    assert view.frame()["map_data"]["surface_id"]=="SF Bay"
    clock = [5.]
    w = NavigationDisplay(clock=lambda:clock[0])
    sample = EchoFrame(dict(frame["radar"]),meta=FrameMeta(ttl_s=1.))
    w.set_frame(dict(frame)|{"radar":sample})
    assert w._available("radar")
    clock[0]+=1
    w.refresh_data()
    assert not w._available("radar") and w._available("traffic")
    w.set_frame(dict(frame)|{"radar":EchoFrame(sample,meta=FrameMeta(sampled_at=datetime.now(timezone.utc)))})
    assert not w._available("radar") and w._layer_text("radar")==w._text("time_skew")
    delete(w)
    delete(page)
    print("[通过] B04 导航显示 ND")


def check_b08():
    page = _create("B08")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    engine = view.instrument("engines")
    alerts = view.instrument("alerts")
    assert view.selected_engine()=="L" and view.selected_alert()=="W13"
    seen,ack = [],[]
    view.alert_selected.connect(seen.append)
    alerts.ack_requested.connect(ack.append)
    before = alerts.data()["events"]
    for key in (Qt.Key_Down,Qt.Key_Return):
        QTest.keyClick(view,key)
    assert seen==["A24"] and not ack and alerts.data()["events"] is before
    assert view._open_event=="A24"
    QTest.keyClick(view,Qt.Key_Escape)
    box = view._columns(view._layout()[0])["R"]
    QTest.mouseClick(view,Qt.LeftButton,pos=box.center().toPoint())
    assert view.selected_engine()=="R" and view._open_engine=="R" and not grab(view).isNull()
    lab.choices.setCurrentIndex(1)
    assert engine._at("L","egt")[0] is None and engine._at("R","egt")[0]==692
    lab.choices.setCurrentIndex(2)
    assert view.selected_engine()=="R" and engine._at("R","n1")[0]==81.7
    assert view.selected_alert()=="A24"
    lab.choices.setCurrentIndex(3)
    assert view.selected_alert() is None and engine._at("L","egt")[0]==684
    lab.choices.setCurrentIndex(4)
    assert view.selected_engine() is None and view.selected_alert()=="W13"
    with TestCase().assertRaises(ValueError):
        view.set_config(primary="EGT",secondary="EGT")
    view.set_config(primary="OIL",secondary="N1",engine_count=1)
    lab.restore()
    view.setFixedSize(view.minimumSizeHint())
    grab(view)
    for i in range(6):
        QTest.keyClick(view,Qt.Key_Down)
        rows = list(view._rows(view._layout()[1]))
        assert rows[0]=="W13" and view.selected_alert() in rows
    assert not ack
    delete(page)
    print("[通过] B08 发动机与机组告警显示")


def check_b10():
    page = _create("B10")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import FrameMeta, TargetBatch
    page.resize(1260,810)
    grab(view)
    radar = view.instrument("radar")
    chart = view.instrument("chart")
    frame = view.frame()
    assert chart.isVisible() and radar.isVisible()
    from unittest.mock import patch
    with patch.object(chart, "_update_data", wraps=chart._update_data) as redraw:
        view.set_frame(dict(frame, chart=dict(frame["chart"], heading=42)))
        assert redraw.call_count == 1
    with patch.object(chart, "_publish", side_effect=ValueError("模拟无效图面")):
        with TestCase().assertRaises(ValueError):
            view.set_frame(frame)
    assert not chart._defer_data_update and not radar._defer_data_update
    view.set_frame(frame)
    assert view.selected_target()==("AIS","T17") and view._coincident()
    assert all(37.04<=y<=38.55 and -123.20<=x<=-121.55 for y,x in
               (*frame["chart"]["route"],frame["radar"]["own"],*(r["pos"] for r in frame["tracks"]["tracks"])))
    seen = []
    view.target_selected.connect(lambda *v:seen.append(v))
    for side,name in (("chart","T09"),("radar","T21")):
        point = view.target_position(side,"AIS",name)
        assert point is not None
        QTest.mouseClick(view.instrument(side),Qt.LeftButton,pos=point.toPoint())
        assert seen[-1]==("AIS",name)
        assert all(view._marked(k,seen[-1]) for k in ("chart","radar"))
    QTest.keyClick(view,Qt.Key_Escape)
    assert view.selected_target() is None
    QTest.keyClick(view,Qt.Key_Down)
    assert view.selected_target()==("AIS","T17")
    view.set_config(link_targets=False)
    assert not view._marked("chart",view.selected_target())
    view.set_config(link_targets=True)
    lab.choices.setCurrentIndex(1)
    assert chart.surface_status()=="no_license" and view.target_position("chart","AIS","T17") is None
    assert view.target_position("radar","AIS","T17") is not None and "8.4" in view._summary()
    lab.choices.setCurrentIndex(2)
    assert view.target_position("radar","AIS","T17") is None and view.target_position("chart","AIS","T17")
    lab.choices.setCurrentIndex(3)
    assert not view._coincident()
    lab.choices.setCurrentIndex(5)
    assert not view.selected_target() and not view.instrument("tracks").rows
    lab.restore()
    assert view.selected_target()==("AIS","T17")
    shifted = TargetBatch(dict(frame["tracks"]),meta=FrameMeta(sampled_at=datetime.now(timezone.utc)))
    view.set_frame(dict(frame)|{"tracks":shifted})
    assert not view._coincident() and view.target_position("radar","AIS","T17") is None
    view.set_frame(dict(frame)|{"tracks":dict(frame["tracks"],source="TT")})
    assert view.selected_target() is None
    lab.restore()
    view.setFixedSize(view.minimumSizeHint())
    grab(view)
    assert radar.isVisible() and chart.isHidden()
    QTest.keyClick(view,Qt.Key_Right)
    grab(view)
    assert radar.isHidden() and chart.isVisible() and view._marked("chart",("AIS","T17"))
    assert view.target_position("chart","AIS","T17")
    QTest.keyClick(view,Qt.Key_Return)
    assert not grab(view).isNull()
    delete(page)
    print("[通过] B10 综合驾驶台")


def main():
    check_b10()
    check_b08()
    check_b04()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
