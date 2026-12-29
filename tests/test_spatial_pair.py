# -*- coding: utf-8 -*-
"""验证成对入队时的修订一致性、背压、可靠事件、唤醒与最新动态快照。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace
from tests._worker import in_worker
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import dispose, passive

import numpy as np
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import (
    CloudBlock, FrameMeta, Pose, SceneDelta, SpatialEvent, SpatialFrame, SpatialInbox, SpatialScene,
)


def main():
    app = QApplication.instance() or QApplication([])
    meta = FrameMeta(source="room", session="first", sequence=1)
    block = CloudBlock.from_xyz("moving", [[1., 0., 1.]])
    first = SpatialFrame(meta, 100, 1, pose=Pose(), scans=(block,))
    change = SceneDelta(0, 1, 100, meta)
    order = SpatialEvent("room", "first", 0, 1, "alarm")
    box = SpatialInbox(first.scope, capacity=1)
    for invalid in (replace(change, epoch=2), replace(change, clock_id="past"), replace(change, revision=2),
                    replace(change, base_revision=1), replace(change, stamp_ns=101)):
        assert not box.publish(first, delta=invalid)
    with np.testing.assert_raises(TypeError):
        box.publish(order, delta=change)
    with np.testing.assert_raises(TypeError):
        box.publish(first, delta=order)
    assert box.drain() == (None, (), (), ())
    calls = []
    box._bind(lambda: calls.append(box.status()))
    assert box.publish(first, delta=change)
    assert len(calls) == 1 and calls[0]["deltas"] == calls[0]["frames"] == 1
    assert box.publish(order) and not box.publish(first, delta=change)
    follow = replace(first, revision=2, stamp_ns=110, meta=replace(meta, sequence=2))
    second = SceneDelta(1, 2, 110, follow.meta)
    assert not box.publish(follow, delta=second)
    assert box.drain() == (first, (change,), (order,), ("map",))
    assert len(calls) == 1 and box.status()["superseded"] == 0
    box.close()
    assert not box.publish(follow, delta=second)

    # 用同一通知模拟收件箱刚唤醒就立即取走全部内容。不会先看到孤立地图。
    box = SpatialInbox(first.scope)
    drained = []
    box._bind(lambda: drained.append(box.drain()))
    assert box.publish(first, delta=change)
    assert drained == [(first, (change,), (), ())]
    assert not box.publish(replace(follow, revision=3), delta=replace(second, base_revision=2, revision=3))
    assert drained[-1] == (None, (), (), ("map",))

    view = SpatialView()
    view.set_scene(SpatialScene(meta))
    passive(view)
    view.show()
    wait_for_scene(lambda: view._active, "空间视图激活")
    inbox = view.open_inbox()
    revisions = []
    view.scene_changed.connect(revisions.append)
    results = []
    latest = replace(follow, stamp_ns=111, meta=replace(meta, sequence=3))

    def worker():
        results.append(inbox.publish(first, delta=change))
        results.append(inbox.publish(follow, delta=second))
        results.append(inbox.publish(latest))

    in_worker(worker)
    assert results == [True, True, True] and inbox.status()["superseded"] == 2
    wait_for_scene(lambda: view.frame is not None, "成对入队后展示首帧")
    app.processEvents()
    assert revisions == [1, 2] and view.frame is latest and view.scene.revision == 2
    assert view.pose is latest.pose and view.source_states()["scan"].current
    dispose(view)
    assert inbox.status()["closed"]
    print("[通过] 成对入队、错位拒收、背压、可靠事件、合并通知与同修订首帧")


if __name__ == "__main__":
    with checked_callbacks():
        main()
