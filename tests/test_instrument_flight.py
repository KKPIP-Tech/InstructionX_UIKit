# -*- coding: utf-8 -*-
"""航空单表的反馈、单位与通道独立性。"""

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


def check_a01():
    page = _create("A01")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import Airspeed
    empty = Airspeed()
    assert empty.config()["speed_bands"] == ()
    empty.set_data({"ias": 95})
    with TestCase().assertRaises(TypeError):
        empty.set_data({"ias": 95, "ground_speed": 108})
    assert empty._format("ias") == "95 kt"
    delete(empty)
    assert len(view.config()["speed_bands"]) == 4
    view.setFocus()
    QTest.keyClick(view, Qt.Key_Right)
    assert view._band is not None
    lab.number.setValue(95)
    assert view._format("ias") == "95 kt"
    lab.state.setCurrentIndex(1)
    assert view.quality("ias") == "missing"
    lab.state.setCurrentIndex(0)
    lab.number.setValue(0)
    assert view._value("ias") == 0 and view.quality("ias") == "valid"
    view.set_config(speed_bands=(), face="tape")
    assert view._band is None and not grab(view).isNull()
    lab.clear()
    assert view.data() is None
    lab.restore()
    assert view._value("ias") == 112 and len(view.config()["speed_bands"]) == 4
    with TestCase().assertRaises(ValueError):
        view.set_config(max_kt=100)
    assert view.config()["max_kt"] == 200
    delete(page)
    print("[通过] A01 指示空速 IAS")


def main():
    check_a01()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
