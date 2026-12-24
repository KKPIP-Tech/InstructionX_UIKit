# -*- coding: utf-8 -*-
"""卫星位置与来源时效。"""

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


def check_c03():
    page = _create("C03")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    base = dict(view.data())
    log = []
    view.satellite_selected.connect(log.append)
    point = view.satellite_position("23")
    assert point and view._sky()[0].x() > point.x()
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point.toPoint())
    assert log == ["23"] and "未参与" in view._selected_info()
    view.set_config(show_unused=False)
    assert view.selected_id() != "23" and view.satellite_position("23") is None
    QTest.keyClick(view, Qt.Key_Right)
    assert len(log) == 2
    assert view.data()["used"] == 8 and view.data()["satellites"] == base["satellites"]
    lab.choices.setCurrentIndex(1)
    assert view.data()["integrity"] == "suspect"
    lab.choices.setCurrentIndex(2)
    assert view.data()["fix"] == "DR" and view.selected_id() is None
    lab.choices.setCurrentIndex(3)
    assert view.data()["fix"] == "NO FIX" and view.quality("accuracy") == "missing"
    view.set_data(base | {"satellites": [{"id": "05", "used": True, "az": 0, "el": -12}]})
    assert view.satellite_position("05") is None
    view.set_config(show_sky=False)
    assert view._sky()[1] == 0 and not grab(view).isNull()
    delete(page)
    print("[通过] C03 卫星定位与完整性")


def main():
    check_c03()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
