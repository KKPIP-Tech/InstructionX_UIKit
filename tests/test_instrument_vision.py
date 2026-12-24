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


def check_r22():
    page = _create("R22")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    import numpy as np
    events = []
    view.point_selected.connect(lambda x, z: events.append((x, z)))
    assert view._scan and abs(view._box().width()/view._box().height()-40/12) < .0001
    QTest.mouseMove(view, pos=view._xy(60, 10).toPoint())
    assert view.selected_point() == (15, 2) and events[-1] == (15, 2)
    QTest.keyClick(view, Qt.Key_Return)
    assert view._text("sonar_slant") in view._info() and not view._details
    count = len(events)
    QTest.mouseClick(view, Qt.LeftButton, pos=view._xy(5, 48).toPoint())
    assert len(events) == count and view._info() == view._text("sonar_unswept")
    lab.choices.setCurrentIndex(1)
    QTest.mouseClick(view, Qt.LeftButton, pos=view._xy(60, 10).toPoint())
    assert not view.selected_point()
    lab.choices.setCurrentIndex(2)
    assert view._scan and view.quality("pitch") == "missing"
    lab.choices.setCurrentIndex(3)
    assert view._scan is None and view._info() == view._text("missing")
    frame = dict(sensor="RX", ahead=[1, 2, 10, 30], depth=[1, 4, 6],
                 bins=np.array([[0, 2, 3, 4]]*3, dtype=np.int16), pitch=-1,
                 covered=np.ones((3, 4), dtype=bool))
    view.set_echo_frame(frame)
    view._pick(view._box().topLeft())
    assert view.selected_point() is None
    QTest.mouseClick(view, Qt.LeftButton, pos=view._xy(1, 1).toPoint())
    assert view.selected_point() == (2, 4)
    QTest.keyClick(view, Qt.Key_Right)
    assert view.selected_point() == (10, 4)
    QTest.keyClick(view, Qt.Key_Down)
    assert view.selected_point() == (10, 6) and not grab(view).isNull()
    view.set_echo_frame(dict(frame, covered=[[True]]))
    assert view._scan is None and view._info() == view._text("invalid")
    view.set_echo_frame(dict(frame, ahead=[0, 3, 2, 4]))
    assert view._scan is None
    delete(page)
    print("[通过] R22 前视声呐")


def check_r23():
    page = _create("R23")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from datetime import timedelta
    events = []
    view.sample_selected.connect(lambda *values: events.append(values))
    snapshot = view.echo_frame()
    assert set(view._scan.sides) == {"port", "starboard"}
    assert view._xy("port", 35, 80).x() < view._xy("port", 35, 0).x()
    assert view._xy("starboard", 35, 80).x() > view._xy("starboard", 35, 0).x()
    assert view._xy("port", 35, 80).y() == view._xy("starboard", 35, 80).y()
    QTest.mouseClick(view, Qt.LeftButton, pos=view._xy("port", 35, 79).toPoint())
    assert events[-1] == ("port", 79, 19.875) and view.selected_sample() == ("port", 35, 79, 19.875)
    QTest.keyClick(view, Qt.Key_Right)
    assert view.selected_sample() is None and len(events) == 1
    QTest.keyClick(view, Qt.Key_End)
    assert view.selected_sample() == ("starboard", 95, 79, 19.875)
    QTest.keyClick(view, Qt.Key_Space)
    assert view.is_frozen()
    scan = view._scan
    view.set_echo_frame(dict(snapshot, times=[t+timedelta(seconds=1) for t in snapshot["times"]]))
    assert view.is_frozen() and view._scan is scan
    QTest.keyClick(view, Qt.Key_Left)
    assert view.selected_sample() == ("port", 95, 79, 19.875)
    QTest.keyClick(view, Qt.Key_Space)
    assert not view.is_frozen() and view._scan.times[0] == snapshot["times"][1]
    assert view._scan.sides["port"][35, 79] == 4 and view._scan.sides["starboard"][35, 79] == -1
    lab.choices.setCurrentIndex(1)
    assert set(view._scan.sides) == {"starboard"} and not grab(view).isNull()
    lab.choices.setCurrentIndex(2)
    assert set(view._scan.sides) == {"port"}
    lab.choices.setCurrentIndex(3)
    assert not view._scan.rows(-58)[1]
    view.set_config(time_axis="up", palette="echo")
    assert view._xy("port", 0, 7).y() > view._xy("port", 1, 7).y()
    lab.choices.setCurrentIndex(4)
    QTest.keyClick(view, Qt.Key_Right)
    assert not view.selected_sample()
    view.set_echo_frame(dict(snapshot, valid=[[True]]*96))
    assert view._scan is None
    delete(page)
    print("[通过] R23 侧扫声呐")


def main():
    check_r23()
    check_r22()
    check_r12()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
