# -*- coding: utf-8 -*-
"""仪表图层的绑定、输入次序、独立失效和所有权。"""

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
    from PySide6.QtCore import QEvent
    from InstructionX_UIKit._instruments.layers import DataLayer
    from InstructionX_UIKit.components import MarineRadar
    from shiboken6 import isValid
    actions = []
    class Probe(DataLayer):
        _hosts = ("R02",)
        _fields = {"x": "deg"}
        def _input(self, event):
            if event.type() == QEvent.KeyPress and event.key() == Qt.Key_K:
                actions.append(self)
                return True
            return False
    now = 0
    view = MarineRadar(clock=lambda: now)
    view.show()
    a, b = view.add_layer(Probe()), view.add_layer(Probe())
    other = MarineRadar()
    with TestCase().assertRaises(ValueError):
        other.add_layer(b)
    with TestCase().assertRaises(TypeError):
        view.add_layer(DataLayer())
    view.add_layer(a)
    assert view.layers() == (a, b)
    a.set_data({"x": Reading(1, ttl_s=1)})
    assert view._expiry.isActive()
    now = 1.
    view.refresh_data()
    assert a.quality("x") == "stale"
    QTest.keyClick(view, Qt.Key_K)
    b.set_visible(False)
    QTest.keyClick(view, Qt.Key_K)
    assert actions == [b, a]
    view.remove_layer(b)
    assert b.parent() is None
    delete(view)
    assert not isValid(a) and isValid(b)
    other.add_layer(b)
    delete(b)
    assert not other.layers()
    delete(other)
    print("[通过] 图层兼容性、输入优先级、隐藏、解绑与销毁")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
