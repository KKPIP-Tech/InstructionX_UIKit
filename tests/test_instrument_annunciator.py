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


def check_a09():
    page = _create("A09")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    base = dict(view.data())
    events = []
    view.mode_changed.connect(lambda *args: events.append(args))
    view.set_data(base | {"lat_arm": "LNAV"})
    assert events == [] and view._format("lateral") == "HDG" and view._format("lat_arm") == "LNAV"
    view.set_data(base | {"lateral": "LNAV", "lat_arm": None})
    assert events == [("lateral", "HDG", "LNAV")] and view.quality("lat_arm") == "missing"
    assert "lateral" in view._highlights and view._expiry.isActive()
    view.hide()
    assert not view._expiry.isActive()
    view.show()
    view.set_config(highlight_ms=24)
    view.set_data(base)
    QTest.qWait(80)
    assert not view._highlights
    view.set_reduced_motion(True)
    view.set_data(base | {"vertical": "VNAV"})
    QTest.qWait(56)
    assert "vertical" in view._highlights and not view._expiry.isActive()
    view.set_data(base | {"vertical": "VNAV"})
    assert len(events) == 3
    view.set_data(base | {"vertical": Reading(quality="invalid")})
    assert len(events) == 3 and not view._highlights
    view.set_texts({"mode.HDG": "横向保持"})
    assert "横向保持" in view.accessibleDescription()
    view.set_config(show_armed=False)
    assert not grab(view).isNull()
    delete(page)
    print("[通过] A09 飞行模式栏 FMA")


def main():
    check_a09()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
