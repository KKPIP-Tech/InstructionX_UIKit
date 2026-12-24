# -*- coding: utf-8 -*-
"""面板回放、暂停切换、隐藏恢复与断流跳转。"""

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


def main():
    for code in ("B01", "B02", "B03"):
        page = _create(code)
        page.resize(860, 750)
        page.show()
        QApplication.processEvents()
        lab = page.instrument_lab
        playback = lab.playback
        assert not playback._timer.isActive()
        view = playback.view
        playback.track.setValue(4)
        final = view.frame()
        playback.track.setValue(0)
        assert view.frame() != final
        playback.forward.click()
        assert playback.replay.index == 1
        if code != "B03":
            view.set_focus_instrument("heading")
            before = view.frame()
            playback.swap.click()
            peer = playback.stack.currentWidget()
            assert view is not peer and peer.focused_instrument() == "heading"
            assert peer.frame() == before
            assert playback.replay.clock() == 1
            playback.forward.click()
            assert all(v.instrument("baro_altitude").quality("altitude") == "invalid"
                       for v in playback.views)
            assert peer.instrument("turn")._value("slip") == -.3
            playback.swap.click()
            assert playback.stack.currentWidget() is view
            playback.back.click()
            assert view.frame() == before
        else:
            assert playback.replay.clock() == 1.9
            playback.forward.click()
            speed = view.instrument("speed")
            assert speed.quality("speed_over_ground") == "stale"
            assert speed._value("speed_through_water") == 7.2
            playback.back.click()
            assert speed.quality("speed_over_ground") == "valid"
        while playback.forward.isEnabled():
            playback.forward.click()
        assert view.frame() == final and playback.replay.index == 4
        playback.play.click()
        assert playback._timer.isActive() and playback.replay.index == 0
        for _ in range(20):
            page.hide()
            assert not playback._timer.isActive()
            page.show()
            QApplication.processEvents()
            assert playback._timer.isActive()
        playback.play.click()
        assert not playback._timer.isActive()
        lab.state.setCurrentIndex(4)
        assert all(v.quality(lab._keys[0]) == "invalid" for v in playback.views)
        lab.clear()
        assert all(v.frame() is None for v in playback.views)
        lab.restore()
        assert view.frame() == lab.initial
        delete(page)
        print("[通过]", code, "逐帧、重建、暂停、清空和 20 次显隐")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
