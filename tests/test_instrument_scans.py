# -*- coding: utf-8 -*-
"""雷达手册的密集示例和交接样本互不污染。"""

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
    import numpy as np
    for key, shape, first in (("R01", (161, 104), "W5"), ("R02", (720, 192), "S8")):
        page = _create(key)
        page.show()
        panel = page.findChild(Playback)
        g = panel.view
        assert not panel._timer.isActive()
        assert g.scan_state() == "echo" and panel.replay.index == -1
        matrix = g.echo_frame()["intensity"]
        assert matrix.shape == shape and np.count_nonzero(matrix) > 200
        panel.forward.click()
        assert panel.replay.index == 0 and g.echo_frame()["scan_id"] == first
        panel.play.click()
        assert panel._timer.isActive()
        panel.scan.click()
        assert not panel._timer.isActive() and np.array_equal(g.echo_frame()["intensity"], matrix)
        panel.play.click()
        assert panel.replay.index == 0 and panel._timer.isActive()
        assert g.echo_frame()["scan_id"] == first
        delete(page)
    print("[通过] 两部雷达密集观测、原始场景和暂停重放")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
