# -*- coding: utf-8 -*-
"""专业船舶、风浪与帆船的方位、失效和只读操作。"""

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


def check_m20():
    page = _create("M20")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._offset() == (2.4, -1.8)
    events = []
    view.frame_changed.connect(events.append)
    lab.choices.setCurrentIndex(1)
    snapshot = view.data()
    QTest.keyClick(view, Qt.Key_Right)
    x, y = view._offset()
    assert events == ["heading"] and abs(x-1.8) < 1.e-6 and abs(y-2.4) < 1.e-6
    QTest.mousePress(view, Qt.LeftButton, pos=QPoint(65, 70))
    QTest.mouseMove(view, pos=QPoint(91, 78))
    QTest.mouseRelease(view, Qt.LeftButton, pos=QPoint(91, 78))
    assert view.data() is snapshot and view._pan.x() == 26
    QTest.keyClick(view, Qt.Key_Home)
    assert view._pan.isNull()
    lab.choices.setCurrentIndex(2)
    assert view._readings()[0][1].startswith("↑")
    lab.choices.setCurrentIndex(3)
    assert view._offset() is None
    lab.choices.setCurrentIndex(4)
    assert events[-1] == "north"
    QTest.mouseClick(view, Qt.LeftButton, pos=view._tab().center().toPoint())
    assert view.display_frame() == "north"
    view.set_config(frame="north")
    view.set_data(dict(target=snapshot["target"], position=snapshot["position"], radius=4))
    assert abs(view._offset()[0]-2.4) < .01
    view.set_data(dict(snapshot, position=Reading(snapshot["position"], ttl_s=0)))
    assert view._offset() is None and not grab(view).isNull()
    delete(page)
    print("[通过] M20 动力定位偏移（DP）")


def check_m21():
    page = _create("M21")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit._instruments.channels import member
    assert member(Reading(8, unit="kN"), "kn_force", 0) == (8, "valid")
    assert member(Reading(8, unit="kn"), "kn_force", 0) == (None, "invalid")
    assert member(Reading(8, unit="kN"), "kt", 0) == (None, "invalid")
    assert member(Reading(8, unit="kn"), "kt", 0) == (8, "valid")
    assert view._excess("L3") and not view._excess("L2")
    events = []
    view.line_selected.connect(events.append)
    a, b = view._ropes()["L2"]
    QTest.mouseClick(view, Qt.LeftButton, pos=((a+b)*.5).toPoint())
    assert events == ["L2"] and "76" in view._summary()
    QTest.keyClick(view, Qt.Key_Return)
    assert view._expanded
    lab.choices.setCurrentIndex(1)
    assert view._number("L2", "load") is None and view._number("L2", "peak") == 76
    assert view.selected_id() == "L2" and not view._excess("L2")
    lab.choices.setCurrentIndex(2)
    assert view._number("L1", "load") == 0 and not grab(view).isNull()
    delete(page)
    print("[通过] M21 系泊缆张力")


def check_m24():
    page = _create("M24")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.unit_selected.connect(events.append)
    assert view._error() == 27 and view._kind() == view._text("az_thrust")
    QTest.keyClick(view, Qt.Key_Left)
    assert events == ["AZ1"] and view.data()["unit_id"] == "AZ1"
    assert view._error() == -18 and view._kind() == view._text("az_jet")
    QTest.mouseClick(view, Qt.LeftButton, pos=view._selector().center().toPoint())
    assert events == ["AZ1", "AZ2"] and view.data()["actual"] == 348
    lab.choices.setCurrentIndex(2)
    assert view._error() == 2
    snapshot = view.data()
    QTest.mousePress(view, Qt.LeftButton, pos=QPoint(190, 160))
    QTest.mouseMove(view, pos=QPoint(190, 238))
    QTest.mouseRelease(view, Qt.LeftButton, pos=QPoint(190, 238))
    assert snapshot is view.data()
    view.set_config(show_order=False)
    assert view._error() is None
    view.set_data(dict(snapshot, actual=Reading(7, reference="T")))
    assert view._angle("actual") is None and not grab(view).isNull()
    delete(page)
    print("[通过] M24 全回转推进器")


def main():
    check_m24()
    check_m21()
    check_m20()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
