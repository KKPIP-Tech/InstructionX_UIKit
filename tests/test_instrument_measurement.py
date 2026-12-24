# -*- coding: utf-8 -*-
"""R04 键盘与指针共享量测值，两组状态相互隔离。"""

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
    from demo.instruments.overlay_examples import bearing_range_tool
    host = bearing_range_tool()
    tool = host.layers()[0]
    changes, origins = [], []
    tool.marker_changed.connect(lambda *args: changes.append(args))
    tool.origin_changed.connect(lambda *args: origins.append(args))
    host.show()
    grab(host)
    second = tool.markers()["02"]
    assert tool.active_marker() == "01"
    QTest.keyClick(host, Qt.Key_Right)
    QTest.keyClick(host, Qt.Key_Up)
    assert changes == [("01", 43, 3.6), ("01", 43, 3.7)]
    origin, handle, *_ = tool._geometry("01")
    def drag(a, b):
        QTest.mousePress(host, Qt.LeftButton, pos=a.toPoint())
        QTest.mouseMove(host, b.toPoint())
        QTest.mouseRelease(host, Qt.LeftButton, pos=b.toPoint())
    drag(handle, host.project(90, 2.5))
    value = tool.markers()["01"]
    assert abs(value["bearing"]-90)<2 and abs(value["radius"]-2.5)<.05
    drag(origin, host.project(220, 1))
    assert tool.markers()["01"]["origin"] != (37.806, -122.377) and origins
    QTest.keyClick(host, Qt.Key_Home)
    assert tool.markers()["01"]["origin"] == (37.806, -122.377)
    assert tool.markers()["02"] == second
    values = tool.markers()
    QTest.keyClick(host, Qt.Key_H)
    assert tool.markers() == values
    QTest.keyClick(host, Qt.Key_Tab)
    assert tool.active_marker() == "02"
    tool.set_marker_visible("02", False)
    assert tool.active_marker() == "01"
    assert not grab(host).isNull()
    tool.set_marker_visible("01", False)
    assert tool.active_marker() is None and tool.markers() == values
    delete(host)
    print("[通过] R04 手柄、活动原点、复位、独立显隐和键盘交接")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
