# -*- coding: utf-8 -*-
"""外部图面、量测、时间窗和草稿版本约束。"""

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


def check_r11():
    from InstructionX_UIKit.components import LightningLayer
    page = _create("R24")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(LightningLayer)
    view = layer.parent()
    page.ensureWidgetVisible(view)
    for _ in range(5):
        QApplication.processEvents()
    events = []
    layer.window_changed.connect(events.append)
    assert len(layer._points()) == 5
    original = layer.data()
    old = layer._points()["L1"]
    QTest.mouseClick(view, Qt.LeftButton, pos=layer._points()["L3"].toPoint())
    assert layer._selected == "L3" and "DF" in layer._info() and layer._text("flash_bearing") in layer._info()
    assert "NM" not in layer._info()
    QTest.keyClick(view, Qt.Key_Right)
    assert layer._selected == "L4"
    QTest.keyClick(view, Qt.Key_Minus)
    assert events == [540] and layer._selected is None and len(layer._records()) == 4
    QTest.mouseClick(view, Qt.LeftButton, pos=layer._buttons()[1].center().toPoint())
    assert events[-1] == 600 and layer.data() is original and len(layer._records()) == 5
    view.set_config(orientation="north")
    assert layer._points()["L1"] != old
    QTest.keyClick(view, Qt.Key_L)
    assert layer._selected == "L1" and "37 s" in layer._info()
    QTest.keyClick(view, Qt.Key_Escape)
    assert layer._selected is None
    QTest.keyClick(view, Qt.Key_Plus, Qt.ControlModifier)
    assert view.config()["range_nm"] < 18 and len(events) == 2
    layer.set_data({"events":[dict(id="Z", bearing=Reading(17, reference="M"), age=30, range=0)]})
    assert not layer._records()
    with TestCase().assertRaises(ValueError):
        layer.set_config(window_s=1.1)
    delete(page)
    print("[通过] R11 闪电活动")


def main():
    check_r11()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
