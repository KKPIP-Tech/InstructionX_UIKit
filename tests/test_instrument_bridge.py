# -*- coding: utf-8 -*-
"""航段与桥楼监测的坐标、时序和操作独立性"""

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


def check_m12():
    page = _create("M12")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view.selected_id() == "WP04" and view._value("revision") == "R07"
    events = []
    view.leg_selected.connect(events.append)
    QTest.keyClick(view, Qt.Key_Down)
    assert events == ["WP05"] and view._value("active") == "WP04"
    QTest.keyClick(view, Qt.Key_Return)
    assert view._expanded and "R08" in view._summary() and "R07" in view._summary()
    assert "122°20.5" in view._summary()
    lab.choices.setCurrentIndex(1)
    assert view._value("active") == "WP05" and view._value("revision") == "R08"
    assert view._value("draft") is None and len(events) == 1
    view.set_data({"active": "X", "legs": [{"id":"X", "end": (-1.99999, -179.99999),
                                            "course": 359.9, "length": 2}]})
    assert view._point("X") == ("02°00.0′S", "180°00.0′W")
    assert view._course("X") == "000° T"
    view.set_config(coord_format="decimal", course_ref="M")
    assert view._point("X")[0] == "1.99999°S" and view._course("X") == "000° M"
    view.set_data({"active":"X","legs":[{"id":"X","end":(91, 0)}]})
    assert view._point("X")[0] == view._text("invalid")
    delete(page)
    print("[通过] M12 航路点与航段表")


def check_m13():
    page = _create("M13")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._format("remaining") == "00:24" and view._format("to_line") == "0.08 NM"
    events = []
    view.turn_inspected.connect(events.append)
    QTest.keyClick(view, Qt.Key_Return)
    assert view._details and events == ["WP04"]
    QTest.keyClick(view, Qt.Key_Escape)
    assert view._value("passed") is False
    view.set_config(unit="m")
    assert view._format("to_line") == "148.16 m"
    lab.choices.setCurrentIndex(1)
    assert view._format("remaining") == view._text("wol_passed")
    assert view._format("to_line") == "-18.52 m"
    lab.choices.setCurrentIndex(2)
    before = grab(view)
    view.set_config(show_tangent=False)
    assert view._value("turn") == -45 and before != grab(view)
    lab.choices.setCurrentIndex(3)
    assert view._format("remaining") == view._text("blank")
    view.set_data(dict(lab.initial) | {"remaining": -1})
    assert view._format("remaining") == view._text("invalid")
    QTest.mouseClick(view, Qt.LeftButton, pos=view.rect().center())
    assert events == ["WP04", "WP04"]
    delete(page)
    print("[通过] M13 转舵线预告（WOL）")


def main():
    check_m13()
    check_m12()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
