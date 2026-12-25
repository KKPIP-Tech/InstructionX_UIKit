# -*- coding: utf-8 -*-
"""M04 实舵与舵令两路输入及宿主舵号切换。"""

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
    from InstructionX_UIKit.components import RudderAngle
    page = _create("M04")
    page.resize(840, 600)
    panel = page.findChild(Playback)
    view = panel.view
    page.show()
    history = []
    view.rudder_changed.connect(history.append)
    for step, (actual, ordered) in enumerate(((9, 15), (9, None), (9, -6), (0, -6), (-4, None))):
        panel.seek(step)
        assert view._value("actual") == actual and view._value("ordered") == ordered
        if ordered is None:
            assert "ordered" not in view.data()
        if actual == 0:
            assert view.quality("actual") == "valid" and view._format("actual") == "0°"
        assert not grab(view).isNull()
    assert not history
    QTest.keyClick(view, Qt.Key_Left)
    assert view.data()["rudder_id"] == "R1" and panel.replay.index == 0
    assert view.data()["actual"].source != view.data()["ordered"].source
    QTest.mouseClick(view, Qt.LeftButton, pos=view._tab().center().toPoint())
    assert history == ["R1", "R2"] and panel.replay.index == 4
    previous = view.data()
    QTest.mousePress(view, Qt.LeftButton, pos=QPoint(140, 160))
    QTest.mouseMove(view, QPoint(440, 144))
    QTest.mouseRelease(view, Qt.LeftButton, pos=QPoint(440, 144))
    assert view.data() is previous and history == ["R1", "R2"]
    delete(page)
    view = RudderAngle()
    view.set_data({"actual": -44, "ordered": 20, "rudder_id": "R1"})
    view.set_config(port_limit=30, starboard_limit=45, rudder_ids=("R1", "R2"))
    assert "44" in view._format("actual") and "↑" in view._format("actual")
    with TestCase().assertRaises(ValueError):
        view.set_config(port_limit=0, starboard_limit=20)
    assert view.config()["starboard_limit"] == 45
    view.resize(view.minimumSizeHint())
    view.show()
    assert not grab(view).isNull()
    QTest.keyClick(view, Qt.Key_Right)
    assert view.data()["rudder_id"] == "R1"
    delete(view)
    print("[通过] M04 零位、相反方向、可选指令清除、只读和通道请求")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
