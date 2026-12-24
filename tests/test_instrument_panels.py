# -*- coding: utf-8 -*-
"""组合面板的同帧输入、固定表位和独立断流。"""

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


def check_b01():
    page = _create("B01")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import FlightFrame
    layout = {k: v.geometry() for k, v in view._parts.items()}
    assert isinstance(view.frame(), FlightFrame)
    assert layout["attitude"].x() > layout["airspeed"].x()
    assert layout["turn"].y() > layout["airspeed"].y()
    sample = dict(view.frame())
    sample["attitude"] = Reading(quality="invalid")
    sample["airspeed"] = {"ias": 137}
    view.set_frame(sample)
    assert view.instrument("attitude").quality("roll") == "invalid"
    assert view.instrument("airspeed")._value("ias") == 137
    assert layout == {k: v.geometry() for k, v in view._parts.items()}
    changes = []
    view.focus_changed.connect(changes.append)
    before = view.frame()
    QTest.keyClick(view, Qt.Key_Right)
    QTest.keyClick(view, Qt.Key_Return)
    assert changes == ["attitude"]
    assert view.instrument("attitude").isVisible() and view.instrument("climb").isHidden()
    assert view.frame() is before
    QTest.keyClick(view, Qt.Key_Escape)
    assert layout == {k: v.geometry() for k, v in view._parts.items()}
    assert view.frame() is before
    with TestCase().assertRaises(TypeError):
        view.set_frame(dict(sample, climb={"typo": 12}))
    assert view.frame() is before
    lab.restore()
    assert view.instrument("attitude").quality("pitch") == "valid"
    delete(page)
    print("[通过] B01 经典六联表")


def main():
    check_b01()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
