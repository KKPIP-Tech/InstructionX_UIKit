# -*- coding: utf-8 -*-
"""平视、无人机与旋翼机显示的配准、对象隔离与退化。"""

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


def check_b06():
    page = _create("B06")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from datetime import timedelta
    from InstructionX_UIKit.components import FrameMeta, DataMap
    events = []
    view.density_changed.connect(events.append)
    page.ensureWidgetVisible(view)
    QApplication.processEvents()
    initial = view.frame()
    assert view.projection_ready() and view.surface_status() == "ok"
    assert view._vector() == (1, -2) and view._director() == (0, 2)
    for _ in range(3):
        QTest.keyClick(view, Qt.Key_D)
    assert events == ["minimal", "full", "normal"] and view.frame() is initial
    QTest.mouseMove(view, QPoint(95, 95))
    assert view._hover and "SIM CAM" in view.accessibleDescription()
    QTest.keyClick(view, Qt.Key_Return)
    assert view._inspect and not grab(view).isNull()
    QTest.keyClick(view, Qt.Key_Escape)
    lab.choices.setCurrentIndex(1)
    assert not view.projection_ready() and view._director() is None and view._vector() is None
    assert view._field("altitude", "altitude") == 4500
    lab.choices.setCurrentIndex(2)
    assert view.surface_status() == "time_skew" and not view.projection_ready()
    lab.choices.setCurrentIndex(3)
    assert view.projection_ready() and view._director() is None
    lab.choices.setCurrentIndex(5)
    assert view._field("airspeed", "ias") is None and view._vector()
    lab.choices.setCurrentIndex(6)
    assert view.projection_ready() and view._director() is None
    at = initial["attitude"].meta.sampled_at
    view.set_frame(dict(initial, calibrated=Reading(True, sampled_at=at+timedelta(seconds=1))))
    assert not view.projection_ready()
    view.set_frame(dict(initial, director=DataMap(initial["director"], meta=FrameMeta(sampled_at=at+timedelta(seconds=1)))))
    assert view._director() is None and view._vector()
    view.set_config(show_director=False, show_ladder=False)
    view.set_frame(initial)
    assert view._director() is None
    view.set_provider(None)
    assert view.surface_status() == "no_provider" and view.projection_ready()
    view.set_frame(dict(initial, fov=180))
    assert not view.projection_ready() and view._vector() is None
    view.set_frame(None)
    assert not grab(view).isNull()
    delete(page)
    print("[通过] B06 平视显示 HUD")


def main():
    check_b06()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
