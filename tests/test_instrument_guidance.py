# -*- coding: utf-8 -*-
"""进近图层的独立性、事件与键盘焦点"""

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


def check_a18():
    from InstructionX_UIKit.components import ApproachDeviation
    page = _create("B02")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(ApproachDeviation)
    view = layer.parent()
    from InstructionX_UIKit.components import ComboBox
    assert layer.axis_fractions() == (-.25, .5)
    base = grab(view)
    assert view._flight_face().bottom() < view._slots["attitude"].bottom()-34
    frame = view.frame()
    QTest.keyClick(view, Qt.Key_PageUp)
    assert "LOC" in layer._summary() and "GS" not in layer._summary()
    QTest.keyClick(view, Qt.Key_PageDown)
    assert "GS" in layer._summary() and "LOC" not in layer._summary()
    QTest.keyClick(view, Qt.Key_Escape)
    assert layer._axis is None
    QTest.mouseClick(view, Qt.LeftButton, pos=view._slots["attitude"].center().toPoint())
    assert view.focused_instrument() == "attitude" and view.frame() is frame
    choice = next(w for w in page.findChildren(ComboBox) if w.findText("横向失效") >= 0)
    choice.setCurrentIndex(1)
    assert "GP" in layer._summary() and layer.axis_fractions() == (-.25, -.25)
    choice.setCurrentIndex(2)
    assert layer.axis_fractions() == (None, .5)
    choice.setCurrentIndex(3)
    assert layer.axis_fractions() == (-.25, None)
    choice.setCurrentIndex(4)
    assert layer.axis_fractions() == (1.5, .5)
    layer.set_config(positive="left_down")
    assert layer.axis_fractions() == (-1.5, -.5)
    layer.set_visible(False)
    assert grab(view) != base and view.frame() is frame
    QTest.keyClick(view, Qt.Key_PageDown)
    assert layer._axis is None
    layer.set_visible(True)
    layer.set_data({"full_dots": 0})
    assert layer.axis_fractions() == (None, None)
    delete(page)
    print("[通过] A18 进近双轴偏差（LOC/GS、GP）")


def check_a21():
    from InstructionX_UIKit.components import ApproachMinimums
    page = _create("B02")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(ApproachMinimums)
    view = layer.parent()
    from InstructionX_UIKit.components import ComboBox, ApproachDeviation
    assert layer.minimum_state() is False
    choice = next(w for w in page.findChildren(ComboBox) if w.findText("上游报告到达") >= 0)
    seen = []
    layer.minimum_state_changed.connect(seen.append)
    choice.setCurrentIndex(1)
    assert layer.minimum_state() is False and not seen
    choice.setCurrentIndex(2)
    assert seen == [True] and layer.minimum_state() is True
    layer.set_data(layer.data())
    assert seen == [True]
    view.set_focus_instrument("baro_altitude")
    assert "RA 1" in view.accessibleDescription()
    choice.setCurrentIndex(3)
    assert layer.minimum_state() is None and "RA 1" not in layer._summary()
    layer.set_data(dict(layer.data()) | {"reached": Reading(True, reference="RA 1")})
    assert layer.minimum_state() is None
    layer.set_data(dict(layer.data()) | {"reached": False, "current": 5500})
    assert seen == [True, False]
    base = grab(view)
    layer.set_config(edge_marker=False)
    assert grab(view) != base
    axes = view.add_layer(ApproachDeviation())
    axes.set_data({"lat_source":"LOC", "vert_source":"GS", "lat_dots":0, "vert_dots":1, "full_dots":2})
    assert view._flight_face().right() < view._slots["attitude"].right()-100
    assert not grab(view).isNull()
    layer.set_data({"kind": "DA", "minimum": Reading(100, reference="T"),
                    "current": Reading(200, reference="R"), "source":"one", "reached": True})
    assert not layer._basis() and layer.minimum_state() is None
    delete(page)
    print("[通过] A21 进近最低标准标记（DA/DH/MDA）")


def main():
    check_a21()
    check_a18()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
