# -*- coding: utf-8 -*-
"""目标尾迹、雷达状态栏和船用回波显示。"""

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


def check_r17():
    from InstructionX_UIKit.components import TargetTrailLayer
    page = _create("R02")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(TargetTrailLayer)
    view = layer.parent()
    base = dict(layer.data())
    assert all(37.04<=y<=38.55 and -123.2<=x<=-121.55 for y,x in (*base["points"],base["origin"]))
    seen = []
    layer.history_selected.connect(lambda *v: seen.append(v))
    before = layer._locations()
    assert len(before)==7 and before[0]==view.project_position(base["points"][0])
    QTest.mouseClick(view,Qt.LeftButton,pos=before[120].toPoint())
    assert seen==[("V17",120)]
    QTest.keyClick(view,Qt.Key_Left)
    assert seen[-1]==("V17",180) and layer.selected_age()==180
    QTest.keyClick(view,Qt.Key_H)
    assert layer._locations()[180]!=before[180] and layer.selected_age()==180
    QTest.keyClick(view,Qt.Key_Space)
    assert layer.is_frozen()
    layer.set_data(base|{"points":[base["points"][3]],"age":[0]})
    assert len(layer._locations())==7
    QTest.keyClick(view,Qt.Key_Space)
    assert not layer.is_frozen() and len(layer._locations())==1 and layer.selected_age() is None
    layer.set_data(base)
    layer.set_frozen(True)
    layer.set_data(base|{"mode":"relative","path_type":"echo","origin":(37.798,-122.393)})
    assert not layer.is_frozen() and layer._text("trail_echo") in layer._summary()
    layer.set_frozen(True)
    layer.set_data(base|{"mode":"relative","path_type":"echo","origin":(37.84,-122.4)})
    assert not layer.is_frozen()
    layer.set_config(window_s=200,interval_s=90)
    layer.set_data(base)
    assert set(layer._samples())=={0,120}
    layer.set_data(base|{"age":[0,60,60,120,180,None,240]})
    assert set(layer._samples())=={0,120}
    layer.set_data(base|{"age":[60]})
    assert not layer._samples()
    layer.set_data(base)
    view.set_echo_frame(dict(view.echo_frame())|{"own":None})
    assert not layer._locations() and layer._problem()=="no_position"
    delete(page)
    print("[通过] R17 尾迹与历史位置")


def check_r20():
    page = _create("R20")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    view.setFocus()
    seen = []
    view.setting_requested.connect(lambda *v:seen.append(v))
    for key in (Qt.Key_Right,Qt.Key_Return):
        QTest.keyClick(view,key)
    assert not seen and view.edit_state()=="locked"
    lab.host.allow.click()
    QTest.keyClick(view,Qt.Key_Right)
    assert view.draft()==12 and view.data()["range"]==6
    QTest.keyClick(view,Qt.Key_Escape)
    assert view.draft() is None
    for key in (Qt.Key_Right,Qt.Key_Return,Qt.Key_Return):
        QTest.keyClick(view,key)
    assert seen==[("range",12,9)] and view.edit_state()=="pending"
    token = view.request_id()
    lab.host.buttons["accepted"].click()
    assert view.data()["range"]==6 and view.edit_state()=="accepted"
    for update in ({"revision":9},{"revision":10,"device":"other"},{"revision":10,"mode":"OFF"}):
        assert not view.resolve_request(token,"applied",dict(view.data())|{"range":12}|update)
        assert view.data()["range"]==6 and view.request_id()==token
    lab.host.buttons["applied"].click()
    assert view.data()["range"]==12 and view.data()["revision"]==10 and not view.request_id()
    assert not view.resolve_request(token,"rejected")
    QTest.keyClick(view,Qt.Key_Tab)
    assert view.selected_parameter()=="gain"
    QTest.keyClick(view,Qt.Key_Left)
    QTest.keyClick(view,Qt.Key_Return)
    assert seen[-1]==("gain","MAN",10)
    lab.host.buttons["rejected"].click()
    assert view.data()["gain"]=="AUTO"
    box = next(b for k,_,b in view._items() if k=="sea")
    QTest.mouseClick(view,Qt.LeftButton,pos=box.center().toPoint())
    assert abs(view.draft()-50)<=1
    QTest.keyClick(view,Qt.Key_Return)
    lab.host.buttons["timeout"].click()
    assert view.edit_state()=="timeout" and view.data()["sea"]==28
    lab.host.profile.setCurrentIndex(1)
    assert view._parameters()==("range","gain","tilt")
    for key in (Qt.Key_Tab,Qt.Key_Tab,Qt.Key_Down,Qt.Key_Return):
        QTest.keyClick(view,key)
    assert seen[-1]==("tilt",1.,12)
    view.set_data(dict(view.data())|{"device":"WX-7"})
    assert view.edit_state()=="conflict" and not view.request_id()
    with TestCase().assertRaises(ValueError):
        view.set_config(ranges_nm=(5,1))
    lab.restore()
    assert view.edit_state()=="locked" and not lab.host.allow.isChecked()
    delete(page)
    print("[通过] R20 雷达状态与参数栏")


def check_r21():
    page = _create("R21")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import EchoSounder,EchoFrame,FrameMeta
    from datetime import timedelta
    frame = view.echo_frame()
    seen = []
    view.column_selected.connect(lambda *v:seen.append(v))
    a,b = view._xy(90,30),view._xy(130,40)
    assert a.x()<b.x() and a.y()<b.y()
    QTest.mouseClick(view,Qt.LeftButton,pos=a.toPoint())
    assert not seen and view.selected_sample() is None and view._text("uncovered") in view._info()
    QTest.mouseClick(view,Qt.LeftButton,pos=b.toPoint())
    assert seen==[(130,5.)],seen
    QTest.keyClick(view,Qt.Key_Left)
    QTest.keyClick(view,Qt.Key_Down)
    assert seen[-1]==(129,5.125)
    QTest.keyClick(view,Qt.Key_Space)
    scan = view._scan
    lab.choices.setCurrentIndex(1)
    assert view.is_frozen() and view._scan is scan and view.echo_frame() is not frame
    QTest.keyClick(view,Qt.Key_Space)
    assert not view.is_frozen() and view._scan is not scan and view._scan.valid.all()
    lab.choices.setCurrentIndex(2)
    assert view._scan.levels is None and not grab(view).isNull()
    QTest.keyClick(view,Qt.Key_Left)
    assert seen[-1]==(239,view.echo_frame()["depth"][239])
    lab.choices.setCurrentIndex(3)
    assert not view._scan.valid.any()
    lab.choices.setCurrentIndex(4)
    assert not view._scan
    sample = dict(sensor="TX",datum="D",at=[frame["at"][0]+timedelta(seconds=i) for i in (0,1,2,18,19)],
                  depth=[0,2,8],strength=[[1]*5,[0]*5,[3]*5],valid=[True]*5)
    view.set_echo_frame(sample)
    assert not view._scan.columns(-8)[1] and view._scan.columns(-17)[1]
    view.set_config(auto_range=False,range_m=4)
    assert view._scan.maximum==4
    view.set_frozen(True)
    view.set_echo_frame(sample|{"sensor":"TX2"})
    assert not view.is_frozen()
    for changes in ({"at":list(reversed(sample["at"]))},{"depth":[0,2,1]},
                    {"strength":[[1],[2]]},{"valid":[False]}, {"strength":Reading(sample["strength"],quality="stale")}):
        view.set_echo_frame(sample|changes)
        assert not view._scan
    clock = [4.]
    w = EchoSounder(clock=lambda:clock[0])
    w.set_echo_frame(EchoFrame(sample,meta=FrameMeta(ttl_s=1)))
    w.set_frozen(True)
    assert w.is_frozen()
    clock[0] += 1
    w.refresh_data()
    assert not w._scan and not w.is_frozen()
    delete(w)
    delete(page)
    print("[通过] R21 时深回波图")


def main():
    check_r21()
    check_r20()
    check_r17()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
