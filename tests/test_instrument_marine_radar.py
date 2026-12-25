# -*- coding: utf-8 -*-
"""R02 同一观测的北向、艏向和量程变化。"""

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
    from InstructionX_UIKit._instruments.drawing import bearing_distance
    page = _create("R02")
    page.resize(850, 700)
    page.show()
    panel = page.findChild(Playback)
    view = panel.view
    changes = []
    view.view_changed.connect(lambda a, d: changes.append((a, d)))
    for i, angle in enumerate((42, 318, 42, 42)):
        panel.seek(i)
        assert view.geographic_available() == (i != 2)
        axis = view._axis()
        pt = view.project(42, 3.6)
        a, d = bearing_distance(axis.center, pt)
        assert abs(a-angle) < 1e-6 and abs(d/axis.radius-.6) < 1e-6
        assert abs(view.unproject(pt)[0] - 42) < 1e-6
        assert abs(view.unproject(pt)[1] - 3.6) < 1e-6
        assert not grab(view).isNull()
    assert not changes
    view.set_cursor(42, 3.6)
    QTest.keyClick(view, Qt.Key_H)
    assert changes == [("heading", 6)]
    assert "318.0°" in view._cursor_text() and "3.60" in view._cursor_text()
    assert view._cursor_point() == view.project(42, 3.6)
    axis = view._axis()
    pt = axis.project(84-12, 3.3)
    assert color(grab(view), pt.x(), pt.y()) == ink("instrument.echo.2")
    QTest.keyClick(view, Qt.Key_Plus)
    assert abs(view.view_state()["range_nm"] - 4.8) < 1e-6
    assert view.cursor_position() == (42, 3.6)
    QTest.keyClick(view, Qt.Key_Home)
    assert view.view_state() == {"range_nm": 6, "orientation": "north"}
    panel.seek(4)
    assert view.scan_state() == "stale" and view._grid is None
    assert not view.geographic_available()
    assert view._cursor_point() is None and view.project(42, 3.6) is None
    view.reset_stream()
    frame = dict(panel.replay.steps[0].packet)
    view.set_echo_frame(frame | {"reference": "M"})
    assert view.project(42, 3.6) is None and not view.geographic_available()
    assert view._grid is not None
    with TestCase().assertRaises(ValueError):
        view.set_view_state({"orientation": "heading", "range_nm": -1})
    assert view.view_state()["orientation"] == "north"
    delete(page)
    print("[通过] R02 042° 转 318°、3.60 海里、距离缩放、失去位置和到期撤图")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
