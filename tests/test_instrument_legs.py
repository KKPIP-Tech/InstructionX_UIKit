# -*- coding: utf-8 -*-
"""航段预览、剩余距离与航线偏距。"""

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


def check_m09():
    page = _create("M09")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    original = view.data()
    assert view._format("planned") == "080° T" and view._format("bearing") == "084° T"
    assert "15:02" in view._format("eta")
    changes = []
    view.leg_inspected.connect(changes.append)
    QTest.keyClick(view, Qt.Key_Return)
    assert changes == ["L03"] and view.data() is original
    QTest.keyClick(view, Qt.Key_Escape)
    lab.choices.setCurrentIndex(1)
    assert view.data()["leg_id"] == "L04" and view._format("remaining") == "6.3 NM"
    assert view._value("eta") is None and view._value("fraction") is None
    assert "15:02" not in view._summary()
    before = view.config()
    with TestCase().assertRaises(ValueError):
        view.set_config(time_zone="invalid/zone")
    assert view.config() == before
    delete(page)
    print("[通过] M09 航段进度")


def check_m10():
    page = _create("M10")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    log = []
    view.span_changed.connect(log.append)
    assert view._fraction() == .36
    lab.choices.setCurrentIndex(1)
    assert view._fraction() == -.36
    lab.choices.setCurrentIndex(2)
    assert view._fraction() > 1 and view._format("distance") == "0.9 NM"
    QTest.keyClick(view, Qt.Key_Plus)
    assert log == [1] and view._fraction() == .9
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, view._buttons()[0].center().toPoint())
    assert log == [1, .5] and view._fraction() > 1
    view.set_config(unit="m")
    assert view._format("distance") == "1666.8 m"
    lab.choices.setCurrentIndex(3)
    assert view.data()["leg_id"] == "L04"
    assert view._fraction() is None and view._value("distance") is None
    view.set_data({"distance": 0, "leg_id": "L04"})
    assert view._fraction() == 0
    delete(page)
    print("[通过] M10 横向偏距 XTE")


def main():
    check_m09()
    check_m10()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
