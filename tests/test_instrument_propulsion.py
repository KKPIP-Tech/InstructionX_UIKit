# -*- coding: utf-8 -*-
"""推进器按标识选中，车令与反馈独立。"""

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


def check_m11():
    page = _create("M11")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    log = []
    view.shaft_selected.connect(log.append)
    QTest.keyClick(view, Qt.Key_Right)
    assert view.selected_id() == "S1" and log == ["S1"]
    assert view._feedback("P1")[0] == 94
    lab.choices.setCurrentIndex(1)
    assert view._feedback("P1") == (0, "0 rpm")
    assert view._feedback("S1") == (None, "未接入")
    assert all(row["order"] == "前进半速" for row in view.frame()["shafts"])
    lab.choices.setCurrentIndex(2)
    assert view._feedback("S1") == (None, "无效")
    lab.choices.setCurrentIndex(3)
    assert view.selected_id() == "S1" and view._feedback("S1")[0] == 96
    original = view.frame()
    QTest.keyClick(view, Qt.Key_Return)
    assert view._expanded and view.frame() is original
    QTest.keyClick(view, Qt.Key_Escape)
    assert not view._expanded
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, view._boxes()["P1"].center().toPoint())
    assert log == ["S1", "P1"] and view.frame() is original
    lab.clear()
    assert view.selected_id() is None
    delete(page)
    print("[通过] M11 推进状态总览")


def main():
    check_m11()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
