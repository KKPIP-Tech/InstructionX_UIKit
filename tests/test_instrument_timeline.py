# -*- coding: utf-8 -*-
"""多通道回放的预览、定位、倍速、暂停与离屏行为"""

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


def check_c09():
    page = _create("C09")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import ReplayTimeline
    events = []
    view.playback_requested.connect(lambda a, t: events.append((a, t)))
    rect = view._track_rect()
    def at(seconds):
        return QPoint(round(rect.left()+seconds/120*rect.width()), round(rect.center().y()))
    QTest.mousePress(view, Qt.LeftButton, pos=at(30))
    QTest.mouseMove(view, at(20.2))
    assert not events and view.preview_position() == 20 and view.data()["cursor"] == 72
    QTest.mouseRelease(view, Qt.LeftButton, pos=at(20.2))
    assert events == [("seek", 20)] and view.preview_position() is None and view._position() == 20
    QTest.mousePress(view, Qt.LeftButton, pos=at(45))
    QTest.keyClick(view, Qt.Key_Escape)
    QTest.mouseRelease(view, Qt.LeftButton, pos=at(22))
    assert len(events) == 1
    QTest.keyClick(view, Qt.Key_Right)
    assert abs(view.data()["cursor"] - (20+1/30)) < 1e-6
    view._buttons[0].click()
    assert view.data()["cursor"] == 20
    view._buttons[3].click()
    assert view.data()["rate"] == 2
    QTest.keyClick(view, Qt.Key_Space)
    assert lab.host.timer.isActive()
    lab.host.stamp -= .25
    lab.host._tick()
    assert view._position() >= 20.5
    page.hide()
    pos = view._position()
    assert not lab.host.timer.isActive()
    page.show()
    assert lab.host.timer.isActive() and view._position() == pos
    QTest.keyClick(view, Qt.Key_Space)
    assert not lab.host.timer.isActive()
    QTest.keyClick(view, Qt.Key_End)
    assert view._position() == 120
    lab.clear()
    assert not lab.host.timer.isActive()
    lab.restore()
    assert view._position() == 72
    # 无宿主确认时播放和定位均不得修改传入快照。
    plain = ReplayTimeline()
    plain.set_data(view.data())
    plain.show()
    plain._buttons[1].click()
    QTest.keyClick(plain, Qt.Key_End)
    assert plain.data()["paused"] and plain.data()["cursor"] == 72
    before = grab(plain)
    plain.set_config(show_gaps=False, snap_to_events=False)
    assert before != grab(plain)
    plain.set_data(dict(view.data()) | {"tracks": ["HDG", "HDG"]})
    assert not plain._tracks
    plain.set_data(dict(view.data()) | {"duration": -1})
    assert not plain._buttons[0].isEnabled()
    with TestCase().assertRaises(ValueError):
        plain.set_config(rates=[0., 2.])
    delete(plain)
    delete(page)
    print("[通过] C09 多通道回放条")


def viewport_timing():
    from unittest.mock import patch
    from PySide6.QtWidgets import QScrollArea

    for code in ("C05", "C09"):
        with patch("demo.instruments.timeline.monotonic", return_value=10.) as now:
            page = _create(code)
            page.resize(490, 132)
            page.show()
            QApplication.processEvents()
            host = page.instrument_lab.host
            view = page.instrument_lab.view
            area = view.parentWidget()
            while not isinstance(area, QScrollArea):
                area = area.parentWidget()
            scroll = area.verticalScrollBar()
            scroll.setValue(0)
            if code == "C09":
                QTest.keyClick(view, Qt.Key_Space)
            assert not host.timer.isActive()
            packet = view.data()
            now.return_value += 50
            host._tick()
            assert view.data() is packet
            scroll.setValue(scroll.maximum()//2)
            assert host.timer.isActive()
            host._tick()
            assert view.data() == packet
            now.return_value += 1.5
            scroll.setValue(scroll.maximum()//2+1)
            host._tick()
            if code == "C09":
                assert view._position() == packet["cursor"]+1.5*packet["rate"]
            else:
                assert view._value("elapsed") == packet["elapsed"]+1
            QTest.keyClick(view, Qt.Key_Space)
            scroll.setValue(0)
            scroll.setValue(scroll.maximum()//2)
            assert not host.timer.isActive()
            delete(page)
    print("[通过] C05、C09 离开视口不推进，不补播，不覆盖手动暂停")


def main():
    check_c09()
    viewport_timing()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
