# -*- coding: utf-8 -*-
"""旋翼机、无人机和滑翔仪表的方向、补偿、来源与基准。"""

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


def check_a46():
    page = _create("A46")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.selection_changed.connect(events.append)
    assert view._percent("nr") == 94.5 and view._percent("ne") == 92
    assert view._spread().startswith("+2.5")
    lab.choices.setCurrentIndex(1)
    assert view._percent("nr") == view._percent("ne") and view._spread().startswith("+0.0")
    QTest.keyClick(view, Qt.Key_Right)
    assert events == ["ne"] and "4000" in view._summary()
    QTest.mouseClick(view, Qt.LeftButton, pos=view._rows()["nr"].center().toPoint())
    assert view.selected_axis() == "nr"
    lab.choices.setCurrentIndex(2)
    assert view._percent("nr") is None and view._percent("ne") == 92
    lab.choices.setCurrentIndex(4)
    assert view._percent("ne") == 0 and view._percent_text("ne").startswith("↓")
    view.set_data(dict(view.data(), nr=Reading(400, unit="%"), ref_ne=0))
    assert view._percent("nr") is None and view._percent("ne") is None
    with TestCase().assertRaises(ValueError):
        view.set_config(percent_scale=(22, 22))
    assert not grab(view).isNull()
    delete(page)
    print("[通过] A46 旋翼与发动机双针转速（Nr/Ne）")


def main():
    check_a46()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
