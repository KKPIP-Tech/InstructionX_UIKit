# -*- coding: utf-8 -*-
"""无线电、应答机和自动飞行的模拟请求与确认边界"""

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


def check_a23():
    page = _create("A23")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import DataMap, FrameMeta
    events = []
    view.swap_requested.connect(lambda a, b: events.append((a, b)))
    assert view._format("active") == "123.450" and view._format("standby") == "118.000"
    QTest.keyClick(view, Qt.Key_Right)
    assert view.draft() == "118.025"
    QTest.keyClick(view, Qt.Key_Escape)
    assert not events and view.draft() is None
    button = view._boxes()[2].center().toPoint()
    QTest.mouseClick(view, Qt.LeftButton, pos=button)
    pending = view.request_id()
    assert pending and events == [("COM1", "118.000")]
    QTest.keyClick(view, Qt.Key_Right)
    QTest.keyClick(view, Qt.Key_Return)
    assert len(events) == 1
    lab.host.buttons["accepted"].click()
    assert view._value("active") == "123.450" and view.request_id() == pending
    assert not view.resolve_request("wrong", "rejected")
    assert not view.resolve_request(pending, "applied", dict(view.data()) | {"radio":"COM2"})
    lab.host.buttons["applied"].click()
    assert view._value("active") == "118.000" and view._value("standby") == "123.450"
    assert not view.resolve_request(pending, "accepted")
    QTest.keyClick(view, Qt.Key_Enter)
    lab.choices.setCurrentIndex(2)
    assert view.edit_state() == "conflict" and view._value("radio") == "COM2"
    lab.restore()
    view.set_config(read_only=True)
    QTest.keyClick(view, Qt.Key_Enter)
    assert view.edit_state() == "locked" and not view.request_id()
    lab.restore()
    def packet(seq):
        first, second = "118.000", "123.450"
        return DataMap(dict(lab.initial) | {"active": first, "standby": second},
                       meta=FrameMeta(source="r", sequence=seq))
    view.set_data(DataMap(lab.initial, meta=FrameMeta(source="r", sequence=6)))
    QTest.keyClick(view, Qt.Key_Return)
    request = view.request_id()
    assert not view.resolve_request(request, "applied", packet(5))
    assert view.request_id() == request
    assert view.resolve_request(request, "applied", packet(7))
    assert view._value("active") == "118.000"
    with TestCase().assertRaises(ValueError):
        view.set_config(channel_plan=["x", "x"])
    delete(page)
    print("[通过] A23 通信电台调谐（COM）")


def check_a24():
    page = _create("A24")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view.station_ident() == "JEN"
    events = []
    view.tune_requested.connect(lambda r, v: events.append((r, v)))
    for _ in range(10):
        QTest.keyClick(view, Qt.Key_Up)
    assert view.draft() == 110.8
    QTest.keyClick(view, Qt.Key_Return)
    assert events == [("NAV1", 110.8)]
    lab.host.buttons["rejected"].click()
    assert view.edit_state() == "rejected" and view.draft() is None
    assert view.station_ident() == "JEN" and view._value("active") == 113.7
    QTest.keyClick(view, Qt.Key_Up)
    view.submit()
    lab.host.buttons["accepted"].click()
    assert view._value("active") == 113.7
    lab.host.buttons["applied"].click()
    assert view._value("active") == 110.35 and view.station_ident() is None
    lab.restore()
    view.set_data(dict(view.data()) | {"active": 115.3})
    assert view.station_ident() is None and "JEN" not in view._summary()
    view.set_data(dict(view.data()) | {"ident":"NEW"})
    assert view.station_ident() == "NEW"
    lab.choices.setCurrentIndex(1)
    assert view.station_ident() is None
    lab.choices.setCurrentIndex(2)
    assert view.station_ident() == "SFO"
    view.set_config(step_khz=25, decimals=3)
    QTest.keyClick(view, Qt.Key_Up)
    assert view.draft() == 113.725
    with TestCase().assertRaises(ValueError):
        view.set_config(decimals=2)
    delete(page)
    print("[通过] A24 导航电台调谐（NAV）")


def check_a26():
    page = _create("A26")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._code() == "0423"
    events = []
    view.code_requested.connect(events.append)
    QTest.keyClicks(view, "89")
    assert view.draft() is None
    QTest.keyClicks(view, "0071")
    assert view.draft() == "0071" and view._code() == "0423"
    QTest.keyClick(view, Qt.Key_Escape)
    assert view.draft() is None
    QTest.mouseClick(view, Qt.LeftButton, pos=view._cells()[2].center().toPoint())
    QTest.mouseClick(view, Qt.LeftButton, pos=view._keys()[7].center().toPoint())
    assert view.draft() == "0473"
    QTest.keyClick(view, Qt.Key_Enter)
    QTest.keyClick(view, Qt.Key_Enter)
    assert events == ["0473"] and not view._value("ident")
    lab.host.buttons["accepted"].click()
    assert view._code() == "0423"
    lab.host.buttons["applied"].click()
    assert view._code() == "0473" and view.draft() is None
    lab.choices.setCurrentIndex(1)
    assert view._value("ident")
    QTest.keyClick(view, Qt.Key_Left)
    QTest.keyClick(view, Qt.Key_Down)
    assert view.draft() and view._value("ident")
    lab.choices.setCurrentIndex(3)
    assert view.draft() is None and view.edit_state() == "conflict"
    for bad in (1234, "", "047", "8888", "1239", "12345"):
        view.set_frame(dict(lab.initial) | {"code": bad})
        assert view._code() is None and view.edit_state() == "locked"
    lab.restore()
    view.set_config(allow_preview=False)
    QTest.keyClicks(view, "0123")
    assert not view.draft() and events == ["0473"]
    delete(page)
    print("[通过] A26 应答机与识别状态（XPDR）")


def check_a27():
    page = _create("A27")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    seen = []
    view.target_requested.connect(lambda name, value: seen.append((name, value)))
    assert view.selected_axis() == "sel_ias"
    QTest.keyClick(view, Qt.Key_Up)
    assert view.draft() == 121
    lab.choices.setCurrentIndex(1)
    assert view.draft() is None and view.selected_axis() == "sel_mach"
    QTest.keyClick(view, Qt.Key_Up)
    assert view.draft() == .73
    QTest.keyClick(view, Qt.Key_Return)
    assert seen == [("sel_mach", .73)]
    lab.host.buttons["rejected"].click()
    assert view._value("sel_mach") == .72 and view.draft() is None
    lab.choices.setCurrentIndex(2)
    QTest.keyClick(view, Qt.Key_Right)
    QTest.keyClick(view, Qt.Key_Up)
    assert view.draft() == 0
    QTest.keyClick(view, Qt.Key_Enter)
    lab.host.buttons["applied"].click()
    assert view._value("sel_hdg") == 0 and view._value("heading") == 82
    box = view._boxes()[2]
    QTest.mouseClick(view, Qt.LeftButton, pos=box.center().toPoint()+QPoint(10, 0))
    assert view.selected_axis() == "sel_alt" and view.draft() == 5100
    view.submit()
    request = view.request_id()
    view.set_frame(dict(view.frame()) | {"alt": 3790})
    assert view._value("alt") == 3790 and view.request_id() == request
    view.set_frame(dict(view.frame()) | {"sel_alt": 4700})
    assert view.edit_state() == "conflict" and not view.resolve_request(request, "accepted")
    QTest.keyClick(view, Qt.Key_Right)
    QTest.keyClick(view, Qt.Key_Down)
    assert view.selected_axis() == "sel_vs" and view.draft() == 900
    QTest.keyClick(view, Qt.Key_Escape)
    assert view.draft() is None and len(seen) == 3
    delete(page)
    print("[通过] A27 自动飞行目标选择器（MCP/FCU）")


def main():
    check_a27()
    check_a26()
    check_a24()
    check_a23()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
