# -*- coding: utf-8 -*-
"""靠泊、机舱和值班设备的失效与操作边界。"""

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


def check_m14():
    page = _create("M14")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.sample_selected.connect(events.append)
    assert view.minimum_index() == 5 and view.selected_index() == 0
    assert (7, 9) not in tuple(view._segments()) and (7, 8) not in tuple(view._segments())
    pt = QPoint(round(view._x(3.2)), round(view._plot().center().y()))
    QTest.mouseMove(view, pt)
    assert events[-1] == 8 and view._text("no_prediction") in view._sample_text()
    QTest.keyClick(view, Qt.Key_Home)
    QTest.keyClick(view, Qt.Key_Right)
    assert events[-2:] == [0, 1]
    view.set_config(time_zone="UTC-07:00")
    assert "07:25" in view._sample_text()
    lab.choices.setCurrentIndex(1)
    assert view.minimum_index() is None
    lab.choices.setCurrentIndex(2)
    assert "-0.2" in view._note()
    a = grab(view)
    view.set_config(show_minimum=False)
    assert grab(view) != a
    view.set_data({"profile": [dict(along=0, clearance=0), {}, dict(along=3, clearance=1)]})
    assert view.minimum_index() == 0 and not tuple(view._segments())
    with TestCase().assertRaises(ValueError):
        view.set_config(time_zone="UTC-28:00")
    delete(page)
    print("[通过] M14 沿航线龙骨下净空（UKC）")


def main():
    check_m14()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
