# -*- coding: utf-8 -*-
"""飞行导航、指示与通道变更行为。"""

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
from tests.instrument_page import paused_page as _create
from demo.instruments.page import Playback
from tests.perf.qt_window_check import checked_callbacks


def grab(widget):
    QApplication.processEvents()
    return widget.grab().toImage()


def color(img, x, y):
    dpr = img.devicePixelRatio()
    return img.pixelColor(round(x*dpr), round(y*dpr))


def check_a10():
    page = _create("A10")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    import numpy as np
    from InstructionX_UIKit.components import EngineCluster
    sample = dict(view.frame())
    assert view._at("R", "n1") == (82.8, "valid")
    keys = []
    view.selection_changed.connect(keys.append)
    QTest.keyClick(view, Qt.Key_Right)
    assert view.selected_id() == "R" and keys == ["R"]
    QTest.keyClick(view, Qt.Key_Return)
    assert view._expanded
    view.set_frame(sample | {"n1": [85, Reading(82.8, quality="invalid")]})
    assert view._at("R", "n1") == (None, "invalid")
    assert view._at("L", "n1") == (85, "valid")
    assert view._at("R", "egt") == (639, "valid")
    assert "无效" in view._summary()
    assert not grab(view).isNull()
    view.set_frame(sample | {"ids": ["R", "L"], "n1": np.array([np.nan, 0]), "oil": [60]})
    assert view.selected_id() == "R" and keys == ["R"]
    assert view._at("R", "n1") == (None, "invalid") and view._at("L", "n1") == (0, "valid")
    assert view._at("L", "oil") == (None, "missing")
    view.set_frame(sample | {"ids": ["L", "L"]})
    assert view.selected_id() is None
    now = 1
    other = EngineCluster(clock=lambda: now)
    other.set_frame(sample | {"n1": [Reading(82.8, ttl_s=2), 0]})
    assert other._channels.deadline == 3
    now = 3
    other.refresh_data()
    assert other._at("L", "n1") == (None, "stale")
    assert other._at("R", "n1") == (0, "valid")
    assert other._channels.deadline is None
    delete(other)
    lab.restore()
    view.set_config(columns=1)
    view.set_selected_id("R")
    assert tuple(view._boxes()) == ("R",)
    with TestCase().assertRaises(ValueError):
        view.set_config(limits={"oil": (100, 0)})
    delete(page)
    print("[通过] A10 发动机表组")


def main():
    check_a10()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
