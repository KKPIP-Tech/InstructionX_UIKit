# -*- coding: utf-8 -*-
"""剖面、外部视口、基准和态势图层。"""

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


def check_r09():
    page = _create("R09")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.station_selected.connect(events.append)
    box = view._plot()
    img = grab(view)
    assert color(img,box.left()+box.width()*.48,box.bottom()-15) == ink("bg.base")
    assert color(img,box.left()+box.width()*.42,box.bottom()-15) != ink("bg.base")
    QTest.keyClick(view, Qt.Key_Right)
    assert events==[2.]
    QTest.mousePress(view, Qt.LeftButton, pos=box.center().toPoint())
    assert events[-1]==20 and view._text("missing") in view._summary()
    QTest.mouseMove(view,box.topRight().toPoint())
    QTest.mouseRelease(view,Qt.LeftButton,pos=box.topRight().toPoint())
    assert events[-1]==40
    lab.choices.setCurrentIndex(1)
    assert view.selected_distance()==0 and not view._limits_at and view._basis == ("track","MSL")
    lab.choices.setCurrentIndex(2)
    assert all(a is None and b is not None for i,a,b in view._stations.values())
    view.set_data(dict(lab.initial) | {"distance":[0,1,None,4,2,6], "terrain":[100,None,500,350]})
    assert tuple(view._stations)==(0,1,4,6) and view._stations[4][1]==350
    view.set_data(dict(lab.initial) | {"basis":None})
    assert view.selected_distance() is None and not view._stations
    delete(page)
    print("[通过] R09 垂直剖面 VSD")


def check_r07():
    from InstructionX_UIKit.components import ResolutionAdvisoryLayer
    page = _create("A06")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(ResolutionAdvisoryLayer)
    view = layer.parent()
    from datetime import datetime, timezone, timedelta
    from InstructionX_UIKit.components import PrimaryFlightDisplay, VerticalSpeed
    initial = layer.data()
    assert layer.is_active() and "TEST" in layer._summary()
    QTest.keyClick(view, Qt.Key_F2)
    assert layer._inspecting and view._value("vertical_speed")==500
    QTest.keyClick(view, Qt.Key_Escape)
    assert not layer._inspecting
    normal = grab(view)
    for override in ({"state":"TA"}, {"restricted":[(0,1200)]}, {"indicated":[(4,1)]},
                     {"state":Reading("RA",quality="stale")}, {"expires":None}):
        layer.set_data(dict(initial) | override)
        assert not layer.is_active() and not layer._summary()
        assert grab(view) != normal
        assert view._value("vertical_speed")==500
    layer.set_data(initial)
    view.remove_layer(layer)
    panel = PrimaryFlightDisplay()
    panel.resize(760,460)
    panel.add_layer(layer)
    panel.show()
    before = grab(panel)
    layer.set_visible(False)
    assert before != grab(panel)
    panel.remove_layer(layer)
    delete(panel)
    standalone = VerticalSpeed()
    standalone.show()
    real = standalone.add_layer(ResolutionAdvisoryLayer())
    real.set_data(dict(initial) | {"expires":datetime.now(timezone.utc)+timedelta(milliseconds=130)})
    assert real.is_active() and standalone._expiry.isActive()
    QTest.qWait(220)
    assert not real.is_active() and not standalone._expiry.isActive()
    assert not real._last_seconds and not real._summary()
    delete(standalone)
    delete(layer)
    delete(page)
    print("[通过] R07 避撞决断咨询 RA")


def main():
    check_r07()
    check_r09()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
