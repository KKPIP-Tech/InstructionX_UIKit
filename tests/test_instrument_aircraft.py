# -*- coding: utf-8 -*-
"""旋翼机、无人机和滑翔仪表的方向、补偿、来源与基准。"""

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


def check_a46():
    page = _create("A46")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.selection_changed.connect(events.append)
    assert view._percent("nr") == 94.5 and view._percent("ne") == 92
    assert view._spread().startswith("+2.5")
    lab.choices.setCurrentIndex(1)
    assert view._percent("nr") == view._percent("ne") and view._spread().startswith("+0.0")
    QTest.keyClick(view, Qt.Key_Right)
    assert events == ["ne"] and "4000" in view._summary()
    QTest.mouseClick(view, Qt.LeftButton, pos=view._rows()["nr"].center().toPoint())
    assert view.selected_axis() == "nr"
    lab.choices.setCurrentIndex(2)
    assert view._percent("nr") is None and view._percent("ne") == 92
    lab.choices.setCurrentIndex(4)
    assert view._percent("ne") == 0 and view._percent_text("ne").startswith("↓")
    view.set_data(dict(view.data(), nr=Reading(400, unit="%"), ref_ne=0))
    assert view._percent("nr") is None and view._percent("ne") is None
    with TestCase().assertRaises(ValueError):
        view.set_config(percent_scale=(22, 22))
    assert not grab(view).isNull()
    delete(page)
    print("[通过] A46 旋翼与发动机双针转速（Nr/Ne）")


def check_a47():
    page = _create("A47")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    frame = view.frame()
    center = view._cyclic(True)
    assert view._cyclic().x() > center.x() and view._cyclic().y() < center.y()
    events = []
    view.selection_changed.connect(events.append)
    QTest.keyClick(view, Qt.Key_Right)
    assert events == ["forward"]
    view.set_config(neutral=(3, 7, -4), positive="left_aft")
    assert view._position("lateral") == -18 and view._position("forward") == -24
    assert view._position("pedals") == 12 and view._neutral("pedals") == 4
    assert view._cyclic().x() < center.x() and view._cyclic().y() > center.y()
    QTest.mousePress(view, Qt.LeftButton, pos=view._cyclic().toPoint())
    QTest.mouseMove(view, pos=QPoint(11, 11))
    QTest.mouseRelease(view, Qt.LeftButton, pos=QPoint(11, 11))
    assert view.frame() is frame and view._position("collective") == 62
    with TestCase().assertRaises(ValueError):
        view.set_config(neutral=(0, 0, 101))
    lab.choices.setCurrentIndex(3)
    assert view._cyclic() is None and view._position("lateral") == -18
    view.set_frame(dict(frame, collective=-1))
    assert view._position("collective") is None and not grab(view).isNull()
    delete(page)
    print("[通过] A47 总距、周期变距与脚蹬位置")


def check_a48():
    page = _create("A48")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.selection_changed.connect(events.append)
    initial = dict(view.data())
    QTest.mouseClick(view, Qt.LeftButton, pos=view._arrows()["DOWN"].center().toPoint())
    assert events == ["DOWN"] and "-74 dBm" in view._summary()
    view.set_data(dict(initial, directions=["DOWN","UP"], age=[130, 85], rssi=[-74,-61], loss=[1.5,.2]))
    assert view.selected_id() == "DOWN" and "-74 dBm" in view._summary()
    lab.choices.setCurrentIndex(1)
    assert not view._connected("UP") and view._connected("DOWN")
    lab.choices.setCurrentIndex(2)
    assert not view._connected("DOWN") and view._connected("UP")
    lab.choices.setCurrentIndex(3)
    assert view._strength("UP")[0] is None and "dBm" not in view._summary()
    view.set_data(dict(initial, rssi=[Reading(37, unit="raw"), -80], loss=[0, 0]))
    assert view._strength("UP")[0] is None and view._strength("DOWN")[0] == -80
    view.set_config(show_age=False)
    assert not grab(view).isNull()
    QTest.keyClick(view, Qt.Key_Up)
    assert events[-1] == "UP"
    delete(page)
    print("[通过] A48 遥测与控制链路（C2）")


def check_a49():
    page = _create("A49")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.details_changed.connect(events.append)
    view.set_expanded(False)
    QTest.mouseClick(view, Qt.LeftButton, pos=view._symbol().toPoint())
    assert view.is_expanded() and events[-1]
    assert "H1" in view._caption() and view._reading("relative_alt").startswith("+82")
    lab.choices.setCurrentIndex(1)
    assert view._symbol() is None and not view.is_expanded() and view._bearing() is None
    QTest.keyClick(view, Qt.Key_Return)
    assert not view.is_expanded()
    lab.choices.setCurrentIndex(2)
    assert view._reading("relative_alt").startswith("-12") and "H1" not in view._summary()
    assert view._symbol().x() < view._layout()[0].x()
    lab.choices.setCurrentIndex(3)
    assert view._symbol() is None and view._bearing() is None
    view.set_config(orientation="reference_up")
    assert view._bearing() == 46
    lab.choices.setCurrentIndex(4)
    assert view._reading("relative_alt") == view._text("ref_mismatch")
    view.set_data(dict(view.data(), distance=0, bearing=None))
    assert view._symbol() == view._layout()[0] and not grab(view).isNull()
    delete(page)
    print("[通过] A49 返航点相对位置（HOME）")


def check_a50():
    page = _create("A50")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from datetime import datetime, timezone, timedelta
    from InstructionX_UIKit.components import DataMap, FrameMeta, EnergyVariometer
    base = datetime(2026, 5, 22, tzinfo=timezone.utc)
    v = EnergyVariometer()
    def sample(sec, mode="TE", source="V1", rate=1, average=.7, window=20):
        v.set_data(DataMap(mode=mode, rate=rate, average=average, window=window,
                           meta=FrameMeta(source=source, sampled_at=base+timedelta(seconds=sec))))
    sample(0)
    assert v._sample("average") == .7
    sample(3, "NETTO")
    assert v._sample("average") is None and v._sample("rate") == 1
    sample(22, "NETTO")
    assert v._sample("average") is None
    sample(23, "NETTO")
    assert v._sample("average") == .7
    sample(26, "NETTO", source="V2")
    assert v._sample("average") is None
    sample(50, "NETTO", source="V2", average=Reading(3, sampled_at=base))
    assert v._sample("average") is None
    sample(52, "NETTO", source="V2", rate=None)
    sample(72, "NETTO", source="V2")
    assert v._sample("average") is None
    v.reset_stream()
    sample(0, rate=0, average=0)
    assert v._sample("average") == 0 and v._display("rate").startswith("+0")
    sample(1, rate=Reading(4, reference="VS"))
    assert v._sample("rate") is None
    sample(6, mode=None)
    assert v._sample("rate") is None and v._sample("average") is None
    delete(v)
    lab.choices.setCurrentIndex(1)
    assert view._sample("average") is None
    QTest.keyClick(view, Qt.Key_Escape)
    QTest.mouseClick(view, Qt.LeftButton, pos=view._rows()["average"].center().toPoint())
    assert view._inspect and not grab(view).isNull()
    with TestCase().assertRaises(ValueError):
        view.set_config(span=70, tick=.001)
    delete(page)
    print("[通过] A50 总能量补偿升降表（TE Vario）")


def main():
    check_a50()
    check_a49()
    check_a48()
    check_a47()
    check_a46()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
