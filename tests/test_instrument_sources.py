# -*- coding: utf-8 -*-
"""卫星位置与来源时效。"""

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


def check_c03():
    page = _create("C03")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    base = dict(view.data())
    log = []
    view.satellite_selected.connect(log.append)
    point = view.satellite_position("23")
    assert point and view._sky()[0].x() > point.x()
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point.toPoint())
    assert log == ["23"] and "未参与" in view._selected_info()
    view.set_config(show_unused=False)
    assert view.selected_id() != "23" and view.satellite_position("23") is None
    QTest.keyClick(view, Qt.Key_Right)
    assert len(log) == 2
    assert view.data()["used"] == 8 and view.data()["satellites"] == base["satellites"]
    lab.choices.setCurrentIndex(1)
    assert view.data()["integrity"] == "suspect"
    lab.choices.setCurrentIndex(2)
    assert view.data()["fix"] == "DR" and view.selected_id() is None
    lab.choices.setCurrentIndex(3)
    assert view.data()["fix"] == "NO FIX" and view.quality("accuracy") == "missing"
    view.set_data(base | {"satellites": [{"id": "05", "used": True, "az": 0, "el": -12}]})
    assert view.satellite_position("05") is None
    view.set_config(show_sky=False)
    assert view._sky()[1] == 0 and not grab(view).isNull()
    delete(page)
    print("[通过] C03 卫星定位与完整性")


def check_c04():
    page = _create("C04")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import DataMap, FrameMeta, SourceStatus
    assert view.channel_state("HDG") == "stale"
    assert "GYRO 1" in view._summary()
    lab.choices.setCurrentIndex(1)
    assert view.channel_state("HDG") == "valid" and "GYRO 3" in view._summary()
    picked = []
    view.channel_selected.connect(picked.append)
    QTest.keyClick(view, Qt.Key_Down)
    assert picked == ["COG"] and "GNSS 1" in view._summary()
    QTest.keyClick(view, Qt.Key_Return)
    assert view._expanded
    QTest.mouseClick(view, Qt.LeftButton, pos=view._boxes()["HDG"].center().toPoint())
    assert picked[-1] == "HDG"
    now = 0
    live = SourceStatus(clock=lambda: now)
    live.set_config(advance_age=True)
    live.show()
    def packet(source, session, seq, age=0):
        return DataMap(channels=[dict(key="X", device=source, age=age, ttl=2, state="valid")],
                       meta=FrameMeta(source="bus", session=session, sequence=seq))
    live.set_data(packet("A", "old", 20))
    assert live._expiry.isActive()
    now = 1.75
    live.activate_session("bus", "new")
    live.set_data(packet("B", "new", 3))
    now = 2.5
    live.set_data(packet("A", "old", 21))
    live.set_data(packet("A", "new", 2))
    assert live.channel_state("X") == "valid" and live._times("X", now) == (.75, 2)
    assert live._row_text("X", "device") == "B"
    live.hide()
    assert not live._expiry.isActive()
    now = 3.75
    live.show()
    assert live.channel_state("X") == "stale" and not live._expiry.isActive()
    live.set_data(packet("B", "new", 4, age=-1))
    assert live.channel_state("X") == "invalid"
    live.reset_stream()
    assert live.channel_state("X") == "missing"
    delete(live)
    delete(page)
    print("[通过] C04 数据源与质量")


def main():
    check_c04()
    check_c03()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
