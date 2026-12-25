# -*- coding: utf-8 -*-
"""目标编辑的取消、回执、超时与上下文隔离。"""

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


def check_c01():
    page = _create("C01")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import DataMap, FrameMeta
    events = []
    view.target_requested.connect(lambda *args: events.append(args))
    host = lab.host
    assert view.draft() == 105 and view.edit_state() == "editing"
    QTest.keyClick(view, Qt.Key_Left)
    assert view.draft() == 104
    QTest.keyClick(view, Qt.Key_Escape)
    assert view.draft() is None and not events
    QTest.keyClick(view, Qt.Key_Right)
    assert view.draft() == 91
    QTest.keyClick(view, Qt.Key_Return)
    QTest.keyClick(view, Qt.Key_Return)
    view.submit()
    req = view.request_id()
    assert req and events == [(91., req)]
    assert req in view.accessibleDescription() and view.data()["measured"] == 84
    view.set_data(dict(view.data()) | {"measured": 85})
    assert view.request_id() == req and view._value("measured") == 85
    host.buttons["timeout"].click()
    assert view.request_id() is None and view.edit_state() == "timeout"
    view.edit(365)
    assert view.draft() == 5
    view._confirm.click()
    req2 = view.request_id()
    assert req2 != req and events[-1] == (5., req2)
    before = view.data()
    host.buttons["late"].click()
    assert view.data() is before and req2 == view.request_id()
    for change in ({"mode": "OTHER"}, {"unit": "km"}, {"revision": 0}):
        view.set_data(dict(before) | {"request_id": req2, "state": "applied", "active": 5} | change)
        assert view.data() is before
    view.set_data(DataMap(dict(before) | {"request_id": req2, "state": "applied", "active": 5},
                          meta=FrameMeta(source="other")))
    assert view.data() is before
    host.buttons["rejected"].click()
    assert view.edit_state() == "rejected"
    assert view.data()["active"] == 90 and view.data()["measured"] == 85
    assert "模拟权限不足" in view.accessibleDescription() and len(events) == 2
    view.edit(-1)
    assert view.draft() == 359
    view.submit()
    host.buttons["accepted"].click()
    assert view.edit_state() == "accepted" and view.data()["active"] == 90 and view.request_id()
    host.buttons["applied"].click()
    assert view.edit_state() == "applied" and view.data()["active"] == 359
    assert view._value("measured") == 85 and view.draft() is None
    lab.restore()
    view.set_data(dict(lab.initial) | {"revision": 2})
    assert view.edit_state() == "conflict" and view.draft() is None
    view.set_config(read_only=True)
    view.edit(10)
    view.submit()
    assert not view.request_id() and len(events) == 3
    lab.restore()
    panel, center, radius = view._layout()
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(round(center.x()+radius), round(center.y())))
    assert view.draft() == 180 and len(events) == 3
    view._cancel.click()
    assert view.draft() is None
    lab.clear()
    assert not view._confirm.isEnabled()
    with TestCase().assertRaises(ValueError):
        view.set_config(minimum=11, maximum=10)
    delete(page)
    print("[通过] C01 目标选择器")


def check_tooltip():
    from InstructionX_UIKit.components import TargetSelector
    view = TargetSelector()
    old = view.toolTip()
    set_language("en", root=view)
    assert view.toolTip() == view._status() != old
    view.set_texts(active="NOW", missing="NONE")
    assert view.toolTip() == "NOW NONE"
    view.set_data(dict(active=2, reference="T", unit="deg", state="active"))
    view.edit(10)
    view.submit()
    request = view.request_id()
    assert request and request in view.toolTip()
    view.set_texts(target_pending="Custom")
    assert "Custom" in view.toolTip() and request in view.toolTip()
    view.set_texts()
    set_language("zh", root=view)
    assert view.toolTip() == view._status() and request == view.request_id()
    delete(view)
    print("[通过] 目标选择器在空态、等待确认和语言切换时同步提示文字")


def main():
    check_tooltip()
    check_c01()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
