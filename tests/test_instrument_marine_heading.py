# -*- coding: utf-8 -*-
"""M01 两路北向参考、来源检查与单独断流。"""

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


def main():
    page = _create("M01")
    panel = page.findChild(Playback)
    view = panel.view
    page.resize(840, 640)
    page.show()
    history = []
    view.source_inspected.connect(history.append)
    for i, gap in enumerate((5, 3, 5, 9, None, None, 13)):
        panel.seek(i)
        assert view.angle_difference() == gap
        assert not grab(view).isNull()
        if gap is None:
            assert view._other_angle() is None
            assert view._format("heading").startswith("082°")
        if i == 4:
            assert view.quality("course_over_ground") == "invalid"
        if i == 5:
            assert view._format("heading") == "082° M"
            assert view._format("course_over_ground") == "091° T"
            assert "基准不同" in view._gap_text()
    assert not history
    before = view.data()
    QTest.keyClick(view, Qt.Key_Left)
    assert view._extra()[1] == "HDG 1"
    QTest.keyClick(view, Qt.Key_Right)
    assert view._extra()[1] == "GNSS 2"
    QTest.mouseClick(view, Qt.LeftButton, pos=view._layout()[1][0].center().toPoint())
    assert history == ["heading", "course_over_ground", "heading"]
    assert view.data() is before
    QTest.keyClick(view, Qt.Key_Escape)
    view.set_config(card_up="north", show_gap=False)
    assert view._other_angle() == 97 and not view._extra()[1]
    view.reset_stream()
    view.set_data({"heading": 0, "heading_ref": "T", "course_over_ground": 0})
    assert view.angle_difference() is None
    view.set_data({"heading": 0, "heading_ref": "T", "course_over_ground": 0, "course_ref": "T"})
    assert view.angle_difference() == 0
    delete(page)
    print("[通过] M01 同基准、单路失效、异基准、零航向与来源交互")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
