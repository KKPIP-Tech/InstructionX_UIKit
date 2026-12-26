# -*- coding: utf-8 -*-
"""同步回放宿主对时、步进、故障缺口、模拟定位和旧回执隔离。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import numpy as np

from InstructionX_UIKit.components import SpatialView

from tempfile import TemporaryDirectory

from demo.pages.spatial_robot import FILE
from demo.pages.spatial_view import SpatialWorkbench
from test_spatial_data import fixtures
from test_spatial_demo import ready
from test_spatial_gallery_demo import until
from test_spatial_robot import fixture


def marks():
    from InstructionX_UIKit.components import ReplayTimeline
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QImage, QPainter, QRegion
    from tests.perf.native_screen import read_window_client

    class Probe(ReplayTimeline):
        last = None

        def paintEvent(self, event):
            self.last = event.region()
            super().paintEvent(event)

    view = Probe()
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.resize(915, 249)
    payload = dict(duration=120, rate=1., paused=False, tracks=("A", "B"), markers=(4., 32., 55.))
    view.set_data(dict(payload, cursor=1.))
    view.show()
    QTest.qWait(75)
    before = None
    for t in (1.13, 1.26, 1.55, 1.64, 2.4, 30.99, 31.21, 31.39):
        view.set_data(dict(payload, cursor=t))
        QTest.qWait(30)
        if t in (1.55, 1.64):
            assert view.last.boundingRect().width() < 44, view.last.boundingRect()
        if "--desktop" in sys.argv:
            actual = read_window_client(view)
            view.update()
            QTest.qWait(35)
            fresh = read_window_client(view)
            assert actual == fresh, ("游标局部刷新有残影", t)
        else:
            size = view.size()
            clip = view.last
            current = QImage(size, QImage.Format_ARGB32_Premultiplied)
            current.fill(Qt.transparent)
            with QPainter(current) as p:
                view.render(p, p.viewport().topLeft(), QRegion(view.rect()))
            if before is not None:
                with QPainter(before) as p:
                    p.setClipRegion(clip)
                    p.drawImage(0, 0, current)
                assert before == current
            before = current
    view.set_data(dict(payload, cursor=31.40, gaps=(dict(track="A", start=1., end=30.),)))
    QTest.qWait(30)
    assert view.last.boundingRect().contains(QRect(0, 0, view.width(), 120))
    view.close()
    view.deleteLater()
    QTest.qWait(25)


def main():
    app = QApplication.instance() or QApplication([])
    marks()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixtures(root)
        fixture(root/FILE)
        board = SpatialWorkbench(root=root)
        board.resize(1320, 940)
        board.show()
        ready(app, board)
        board.track_toggle.click()
        app.processEvents()
        tracks = board.tracks
        assert tracks.isVisible() and len(tracks._tracks) == 2 and tracks._markers == (0., 32.)
        tracks.playback_requested.emit("pause", 0.)
        tracks.playback_requested.emit("rate", 2.)
        tracks.playback_requested.emit("seek", 16.)
        assert board.view.pose.translation[0] == 1. and board.timeline.value() == 16000
        assert not board.replay.playing and board.replay.speed == 2.
        board.faults.set_current(2)
        board.replay.seconds += .5
        board.replay._emit()
        assert tracks._breaks["插值位姿"] == [(16., 16.5)]
        board.assets.setCurrentIndex(1)
        assert tracks.isHidden()
        until(app, lambda: board.robot is not None)
        board.track_toggle.click()
        tracks.playback_requested.emit("pause", 0.)
        tracks.playback_requested.emit("rate", .5)
        tracks.playback_requested.emit("seek", 7.)
        a = board.view._parts[-1].transform.copy()
        assert board.view.select_object("wheel")
        before = board.view.frame
        board.view.setFocus()
        QTest.keyClick(board.view, Qt.Key_F)
        QTest.keyClick(board.view, Qt.Key_Left)
        assert not board._robot_playing and board.view.frame.epoch > before.epoch
        assert board.view.camera.camera == 2 and not board.view.set_frame(before)
        assert board.view.selection.object_id == "wheel"
        assert board._robot_speed == .5 and board._robot_seconds < 7.
        QTest.keyClick(board.view, Qt.Key_Right)
        assert board._robot_seconds == 7. and np.allclose(board.view._parts[-1].transform, a)
        board.target.click()
        board.view._click((100, 200), False)
        board.confirm.click()
        request = board.view.pending_intent
        assert request and board._ack_timer.isActive()
        tracks.playback_requested.emit("seek", 2.)
        assert not board._ack_timer.isActive() and not board.view.pending_intent
        assert not board.view.resolve_request(request, "accepted")
        assert board.view.frame.stamp_ns == 2_000_000_000
        board.assets.setCurrentIndex(2)
        assert tracks.isHidden() and not board.track_toggle.isVisible()
        board.close()
        board.deleteLater()
        QTest.qWait(10)
    print("[通过] 多轨定位、断流缺口、机器人帧步进、倍速、跟随和失效回执")


if __name__ == "__main__":
    main()
