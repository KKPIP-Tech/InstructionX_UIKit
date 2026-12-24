# -*- coding: utf-8 -*-
"""合成视景配准、前视与侧扫声呐的方向、时间和遮罩。"""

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


def check_r12():
    page = _create("R12")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from PySide6.QtCore import QObject, Signal
    from PySide6.QtGui import QImage
    from datetime import timedelta
    class Source(QObject):
        ready = Signal(int, object, object)
        def request(self, state, revision):
            self.args = state, revision
        def cancel(self, revision):
            self.cancelled = revision
        def reply(self, **changes):
            state, rev = self.args
            image = QImage(*(round(n*state["dpr"]) for n in state["size"]), QImage.Format_ARGB32)
            image.setDevicePixelRatio(state["dpr"])
            image.fill(ink("instrument.scope"))
            self.ready.emit(rev, image, dict(state, **changes))
    page.ensureWidgetVisible(view)
    QApplication.processEvents()
    initial = view.view_state()
    assert view.is_registered() and view._surface is not None
    events = []
    view.registration_changed.connect(events.append)
    view.setFocus()
    QApplication.processEvents()
    QTest.keyClick(view, Qt.Key_Tab)
    assert view._read_registration and not grab(view).isNull()
    QTest.keyClick(view, Qt.Key_Escape)
    QTest.keyClick(view, Qt.Key_Space)
    assert view.view_state() is initial and not view.scene_visible() and view._surface is None
    QTest.keyClick(view, Qt.Key_Space)
    assert view.is_registered() and events == [False, True]
    lab.choices.setCurrentIndex(1)
    assert events == [False, True] and view._pose() == (-2, 19)
    lab.choices.setCurrentIndex(2)
    assert view.surface_status() == "time_skew" and view._pose() == (3, 0) and events[-1] is False
    lab.choices.setCurrentIndex(3)
    assert view.surface_status() == "view_mismatch" and view._surface is None
    lab.choices.setCurrentIndex(4)
    assert not view.is_registered() and view._pose() == (3, 0)
    lab.choices.setCurrentIndex(5)
    assert view._pose() is None and view._value("pitch") == 3
    lab.choices.setCurrentIndex(0)
    provider = Source(view)
    view.set_provider(provider)
    assert not view.is_registered()
    provider.reply(pose_at=initial["pose_at"]+timedelta(milliseconds=101))
    assert view.surface_status() == "time_skew"
    view.refresh_surface()
    provider.reply(pose_at=initial["pose_at"]+timedelta(milliseconds=100))
    assert view.is_registered()
    view.set_config(request_timeout_ms=15)
    QTest.qWait(65)
    provider.reply()
    assert provider.cancelled == provider.args[1] and not view.is_registered()
    assert view.surface_status() == "provider_timeout" and view._pose() == (3, 0)
    view.refresh_surface()
    view.hide()
    provider.reply()
    assert not view.is_registered() and view._surface is None
    delete(page)
    print("[通过] R12 合成视景 SVS")


def main():
    check_r12()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
