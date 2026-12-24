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
from demo.instruments.catalog import _create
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


def main():
    check_r17()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
