# -*- coding: utf-8 -*-
"""飞行导航、指示与通道变更行为。"""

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


def check_a07():
    page = _create("A07")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import Reading
    base = dict(view.data())
    assert view.angle_difference() == 18 and view.deviation_fraction() == .2
    normal = grab(view)
    view.set_data(base | {"source": Reading("VOR1", quality="invalid")})
    assert view.deviation_fraction() is None and view.angle_difference() is None
    assert view._format("heading") == "082° M" and grab(view) != normal
    view.set_data(base | {"deviation": Reading(4, quality="stale")})
    assert view.deviation_fraction() is None and view.angle_difference() == 18
    view.set_data(base | {"course": Reading(100, reference="T")})
    assert view.angle_difference() is None and view.deviation_fraction() is None
    view.set_data(base | {"source": "ILS", "unit": "dot", "deviation": -2, "full": 1})
    assert view.deviation_fraction() == -2 and "-2 dot" in view._summary()
    view.set_data(base | {"full": 0})
    assert view.deviation_fraction() is None
    with TestCase().assertRaises(ValueError):
        view.set_config(dot_count=2.5)
    view.set_config(dot_count=4, show_course_tail=False)
    lab.restore()
    QTest.keyClick(view, Qt.Key_Return)
    assert view._details
    QTest.keyClick(view, Qt.Key_Escape)
    assert not view._details and view.data()["source"] == "VOR1"
    delete(page)
    print("[通过] A07 水平态势 HSI")


def main():
    check_a07()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
