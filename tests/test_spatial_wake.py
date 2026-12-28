# -*- coding: utf-8 -*-
"""收件箱按需唤醒，休眠期间保留首个接收时间，过期观测不能复活。"""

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
from tests.perf.qt_window_check import wait_for_scene

from dataclasses import replace
from threading import Thread
from time import monotonic_ns
from InstructionX_UIKit.spatial import CloudBlock, FrameMeta, Pose, RuntimePolicy, SpatialFrame, SpatialScene


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    view.resize(540, 330)
    view.show()
    view.set_scene(SpatialScene())
    QTest.qWait(20)
    inbox = view.open_inbox()
    assert not view._timer.isActive()
    signal = []
    view._wakeup.ready.connect(lambda: signal.append(1), Qt.QueuedConnection)
    accepted = []
    frame = SpatialFrame(FrameMeta(), 0, 0, pose=Pose())

    def burst():
        for i in range(1, 257):
            accepted.append(inbox.publish(replace(frame, stamp_ns=i)))

    t = Thread(target=burst)
    t.start()
    t.join()
    assert all(accepted) and view.frame is None
    QTest.qWait(35)
    assert view.frame.stamp_ns == 256 and signal == [1]
    assert inbox.status()["superseded"] == 255 and not view._timer.isActive()
    view.hide()
    scan = CloudBlock.from_xyz("s", [[0., 0., 0.]])
    stale = replace(frame, stamp_ns=257, scans=(scan,), scan_stamp_ns=257,
                    meta=FrameMeta(ttl_s=.03))
    assert inbox.publish(stale)
    QTest.qWait(75)
    for i in range(258, 268):
        assert inbox.publish(replace(stale, stamp_ns=i))
    QTest.qWait(15)
    assert len(signal) == 2 and view.frame.stamp_ns == 256 and not view._timer.isActive()
    view.show()
    # 隐藏期间扫描早已过期，最后一个位姿仍有自己的 TTL。分别核验两个通道。
    wait_for_scene(lambda: view.frame.stamp_ns == 267, "恢复后收到最新帧")
    assert view.frame.stamp_ns == 267
    assert view.source_states()["scan"].quality == "stale"
    assert view.source_states()["scan"].received_age_ns >= 70_000_000
    assert not view._draw_clouds()
    wait_for_scene(lambda: not view._timer.isActive(), "最后一项接收期限到达后停止调度")
    assert not view._timer.isActive() and not view._draw_clouds()
    view.set_runtime_policy(RuntimePolicy(synchronized=True, pose_age_ns=70_000_000, show_status=False))
    stamp = monotonic_ns()
    assert inbox.publish(replace(frame, stamp_ns=stamp))
    view.drain_inbox()
    assert view._timer.isSingleShot() and view._timer.isActive()
    wait_for_scene(lambda: view.source_states()["pose"].reason == "age", "同步位姿超龄")
    assert view.source_states()["pose"].reason == "age" and not view._timer.isActive()
    assert inbox.publish(replace(frame, stamp_ns=monotonic_ns()))
    view.activate_session("next", "next")
    assert inbox.status()["closed"] and not inbox.publish(frame)
    view.set_scene(SpatialScene(FrameMeta(source="next", session="next")))
    next_inbox = view.open_inbox()
    QTest.qWait(35)
    assert not view.frame and not view._timer.isActive()
    view.close()
    view.deleteLater()
    QTest.qWait(15)
    assert next_inbox.status()["closed"]
    print("[通过] 合并通知、隐藏与停用、分通道接收期限、无轮询及切换会话")


if __name__ == "__main__":
    main()
