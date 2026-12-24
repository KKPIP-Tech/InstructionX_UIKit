# -*- coding: utf-8 -*-
"""系统综览、管理、靠泊和机舱的面板交互与来源。"""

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


def check_b09():
    page = _create("B09")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    original = view.frame()
    power = view.instrument("electric")
    assert view.active_page() == "ELEC" and view.selected_device() == "G2"
    assert "GCU" in view._summary() and "G2:" in view._faults()
    events = []
    view.device_selected.connect(events.append)
    QTest.keyClick(view, Qt.Key_Down)
    assert view.selected_device() == "AC BUS 2" and not view._faults()
    QTest.keyClick(view, Qt.Key_Left)
    assert events == ["AC BUS 2", "AC BUS 1"]
    QTest.keyClick(view, Qt.Key_Up)
    QTest.keyClick(view, Qt.Key_Return)
    assert view._inspect and events[-1] == "G1" and view.frame() is original
    view.set_frame(dict(original) | {"load": 0})
    assert view.selected_device() == "G1" and "0" in view._information()[-1]
    for key, name in view._pages.items():
        QTest.mouseClick(view, Qt.LeftButton, pos=view._tabs()[key].center().toPoint())
        assert view.active_page() == key
        visible = [k for k in view._parts if not view.instrument(k).isHidden()]
        assert visible == ([] if key == "ELEC" else [name])
        assert not grab(view).isNull()
    QTest.keyClick(view, Qt.Key_PageDown)
    assert view.active_page() == "FUEL"
    lab.choices.setCurrentIndex(1)
    assert power._at("G1", "volts")[0] is None and power._at("G2", "volts")[0] == 115
    assert power._contact(None) is False
    lab.choices.setCurrentIndex(2)
    assert view.active_page() == "HYD" and view.selected_device() == "B"
    assert view.instrument("hydraulic")._path("B") is None
    assert view.instrument("hydraulic")._path("A") is True
    view.set_frame(dict(original) | {"electric": Reading(original["electric"], ttl_s=0)})
    assert view.quality("electric") == "stale" and not view._branches()
    assert view.instrument("hydraulic").quality("pressure") == "valid"
    view.set_config(show_bus_labels=False, highlight_path=False)
    assert not grab(view).isNull()
    delete(page)
    print("[通过] B09 飞机系统综览")


def main():
    check_b09()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
