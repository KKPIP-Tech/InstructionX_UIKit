# -*- coding: utf-8 -*-
"""A05 跨北、基准、过期与重连的逐步回放。"""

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


def continuous_heading():
    from unittest.mock import patch
    from InstructionX_UIKit.components import Heading, MarineHeading

    for cls, refs in ((Heading, {"reference": "T"}), (MarineHeading, {"heading_ref": "T", "course_ref": "T"})):
        view = cls()
        view.show()
        QApplication.processEvents()

        def publish(angle):
            view.set_data(dict(refs, heading=angle))

        with patch("InstructionX_UIKit._instruments.compass.monotonic") as now:
            now.return_value = 10.
            publish(359)
            publish(1)
            assert view._turn.endValue()-view._turn.startValue() == 2
            for value in range(2, 80):
                now.return_value += .012
                publish(value)
                assert view._display == value and view._turn.state() == view._turn.State.Stopped
            now.return_value += view._turn.duration()/1000 + .1
            publish(75)
            assert view._turn.state() == view._turn.State.Running
            assert view._turn.endValue()-view._turn.startValue() == -4
            view._turn.setCurrentTime(view._turn.duration()//2)
            publish(74)
            assert view._display == 74
            view.hide()
            view.show()
            publish(75)
            assert view._turn.state() == view._turn.State.Running
            view.set_data(None)
            assert view._display is None and view._turn.state() == view._turn.State.Stopped
        delete(view)
    print("[通过] A05 和 M01 连续输入逐值跟随，停流与切页后恢复短弧")


def main():
    continuous_heading()
    from InstructionX_UIKit.components import Heading
    view = Heading()
    view.resize(560, 320)
    view.show()
    assert view.angle_difference() is None
    def publish(angle, target=10, ref="M"):
        view.set_data({"heading": angle, "selected_heading": target, "reference": ref})
    publish(359)
    assert view.angle_difference() == 11
    publish(1)
    assert view._turn.endValue() - view._turn.startValue() == 2
    assert view._format("heading") == "001° M"
    view._turn.setCurrentTime(view._turn.duration())
    publish(359)
    assert view._turn.endValue() - view._turn.startValue() == -2
    view.set_reduced_motion(True)
    publish(359, 350)
    assert view.angle_difference() == -9 and view._display == 359
    view.set_reduced_motion(False)
    publish(90, 100, "T")
    assert view._display == 90 and view.angle_difference() == 10
    publish(Reading(90, reference="M"), 100, "T")
    assert view.angle_difference() is None
    publish(20, 0)
    view.clearFocus()
    assert view._extra() == ("", "")
    view.activateWindow()
    view.setFocus()
    QApplication.processEvents()
    assert view._gap_text() == "左 20°"
    with TestCase().assertRaises(ValueError):
        view.set_config(pad_digits=1, tick_deg=7)
    assert view.config()["pad_digits"] == 3
    view.set_config(face="arc")
    view.resize(160, 160)
    assert not grab(view).isNull()
    delete(view)
    page = _create("A05")
    panel = page.findChild(Playback)
    page.show()
    for i, current in enumerate((359, 1, 359, 359, None, 82, 82, 82, None)):
        panel.seek(i)
        assert panel.view._display == current, i
        if current is None:
            assert panel.view.quality("heading") == "stale" and panel.view.angle_difference() is None
        assert not grab(panel.view).isNull()
    assert panel.view.data().meta.received_at == 4
    delete(page)
    print("[通过] A05 有向短弧、目标差角、基准切换、九个时序检查点")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
