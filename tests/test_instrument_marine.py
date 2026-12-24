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
from demo.instruments.catalog import _create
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


def main():
    check_m02()
    check_m03()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
