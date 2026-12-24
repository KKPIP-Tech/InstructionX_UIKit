# -*- coding: utf-8 -*-
"""计时、能源、事件与读数标注的业务隔离。"""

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


def check_c05():
    page = _create("C05")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.timer_requested.connect(events.append)
    assert view._zone_label().endswith("(-1)") and view._format("elapsed") == "01:32:08"
    assert lab.host.timer.isActive()
    lab.host.anchor -= 3
    lab.host._tick()
    assert view._value("elapsed") == 5531 and view._value("remaining") == 629
    QTest.keyClick(view, Qt.Key_Space)
    assert events == ["pause"] and not lab.host.timer.isActive()
    paused = view.data()
    lab.host.anchor -= 60
    lab.host._tick()
    assert paused is view.data()
    QTest.keyClick(view, Qt.Key_Space)
    assert events[-1] == "resume" and lab.host.timer.isActive()
    lab.host._tick()
    assert view._value("elapsed") == 5531
    QTest.mouseClick(view, Qt.LeftButton, pos=view._rows()["remaining"].center().toPoint())
    assert view._focus_timer == "remaining"
    view.hide()
    assert not lab.host.timer.isActive()
    view.show()
    QApplication.processEvents()
    assert lab.host.timer.isActive()
    lab.choices.setCurrentIndex(2)
    assert view._zone_label().endswith("(+1)")
    lab.choices.setCurrentIndex(3)
    view.set_config(show_seconds=False, use_24h=False)
    assert view._format("utc").count(":") == 1
    lab.host.anchor -= 2
    lab.host._tick()
    assert view._value("elapsed") == 5528
    alone = type(view)()
    alone.set_data(dict(view.data()) | {"zone":"invalid//zone","elapsed":90000})
    before = alone.data()
    alone.timer_requested.connect(events.append)
    QTest.keyClick(alone, Qt.Key_Space)
    assert alone.data() is before and events[-1] == "resume"
    assert alone._stamp(True) is None and alone._format("elapsed").startswith("25:")
    delete(alone)
    delete(page)
    print("[通过] C05 世界时与航程计时")


def main():
    check_c05()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
