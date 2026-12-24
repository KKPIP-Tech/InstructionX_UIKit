# -*- coding: utf-8 -*-
"""航行环境矢量的方向、来源切换与零速。"""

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


def check_m07():
    page = _create("M07")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    log = []
    view.wind_kind_changed.connect(log.append)
    lab.choices.setCurrentIndex(1)
    assert view._vector_info()[:2] == (0, "T")
    assert "对水" in view._summary() and "14.2 kn" in view._summary()
    img = grab(view)
    QTest.keyClick(view, Qt.Key_Right)
    assert log == ["apparent"] and view._vector_info()[:2] == (0, "R")
    assert "视风" in view._summary() and "对地" in view._summary() and grab(view) != img
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, view._face()[1][0].center().toPoint())
    assert log == ["apparent", "true"]
    lab.choices.setCurrentIndex(2)
    QTest.keyClick(view, Qt.Key_Right)
    assert len(log) == 2 and "未接入" in view.toolTip()
    lab.choices.setCurrentIndex(3)
    assert view._vector_info()[0] is None
    QTest.keyClick(view, Qt.Key_Left)
    assert log[-1] == "apparent"
    lab.clear()
    assert view.available_kinds() == ()
    delete(page)
    print("[通过] M07 风向风速")


def check_m08():
    page = _create("M08")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    lab.choices.setCurrentIndex(1)
    assert view._vector_info()[:2] == (90, "T") and view.data()["source"] == "ADCP"
    before = grab(view)
    lab.choices.setCurrentIndex(2)
    assert view._vector_info()[0] is None and "0.0 kn" in view._vector_info()[2][1][1]
    assert grab(view) != before
    log = []
    view.source_inspected.connect(log.append)
    QTest.keyClick(view, Qt.Key_Return)
    assert log == ["set_angle"] and view._details
    QTest.keyClick(view, Qt.Key_Escape)
    view.set_data({"drift": Reading(1, quality="stale"), "set_angle": 0, "reference": "T"})
    assert view._vector_info()[0] is None and "过期" in view._vector_info()[2][1][1]
    delete(page)
    print("[通过] M08 流向流速")


def main():
    check_m07()
    check_m08()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
