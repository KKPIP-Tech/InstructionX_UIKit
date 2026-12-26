# -*- coding: utf-8 -*-
"""试图用错会话、重复、迟到和错误快照提交目标，保证权威观测不受草稿影响。"""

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

from dataclasses import replace
from time import monotonic_ns
from PySide6.QtCore import QEvent, QPoint
from PySide6.QtGui import QFocusEvent

from InstructionX_UIKit.spatial import FrameMeta, Pose, RuntimePolicy, SpatialFrame, SpatialScene, SpatialEvent


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    view.resize(620, 400)
    view.show()
    app.processEvents()
    meta = FrameMeta(source="bridge", session="alpha")
    origin = Pose()
    next_pose = Pose((1., 2., 0.))
    snap = SpatialFrame(meta, 1, 1, pose=origin)
    view.set_scene(SpatialScene(meta, revision=1))
    view.set_runtime_policy(RuntimePolicy(mode="simulation"))
    assert view.set_frame(snap)

    def grant(timeout=3_000_000_000, live=False):
        return view.authorize_intents("local", "unit", valid_until_ns=monotonic_ns()+30_000_000_000,
                                      timeout_ns=timeout, allow_live=live,
                                      footprint=((-1., -.4), (1., -.4), (1., .4), (-1., .4)))

    sent = []
    view.pose_requested.connect(sent.append)
    assert not grant() and not view.set_tool("target")
    assert not view.preview_pose(next_pose) and not view.submit_intent()
    view.set_config(read_only=False)
    assert grant() and view.set_tool("target")
    original_camera = view.camera
    QTest.mousePress(view, Qt.LeftButton, pos=QPoint(280, 150))
    QTest.mouseRelease(view, Qt.LeftButton, pos=QPoint(400, 210))
    dragged = view.draft
    assert view.camera == original_camera and dragged.translation == view.camera.ground(280., 150.)
    QTest.mousePress(view, Qt.LeftButton, pos=QPoint(280, 150))
    QTest.mouseRelease(view, Qt.LeftButton, pos=QPoint(350, 200))
    assert np.allclose(view.draft.translation, view.camera.ground(350, 200))
    assert view.undo_draft() and view.draft == dragged and view.undo_draft() and not view.draft
    QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(350, 190))
    draft = view.draft
    QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(230, 180))
    assert view.draft.translation == draft.translation and view.draft != draft
    QTest.keyClick(view, Qt.Key_Z, Qt.ControlModifier)
    assert view.draft == draft
    QTest.keyClick(view, Qt.Key_Escape)
    assert not view.draft and not sent
    assert view.preview_pose(next_pose)
    assert not view.grab().isNull()
    QTest.keyClick(view, Qt.Key_Return)
    req, = sent
    assert req.scope == snap.scope and req.target == next_pose and req.issued_ns < req.deadline_ns
    assert not view.submit_intent() and not view.undo_draft()
    assert not view.resolve_request(replace(req, epoch=1), "accepted")
    assert not view.resolve_request(replace(req, object_id="bad"), "accepted")
    assert view.resolve_request(req, "accepted") and not view.resolve_request(req, "accepted")
    assert view.resolve_request(req, "executed") and view.pose == origin
    observed = replace(snap, stamp_ns=2, pose=Pose((1., 1.9, 0.)),
                       observed_object=req.object_id, observed_request=req.request_id)
    for invalid in (None, snap, replace(observed, stamp_ns=1), replace(observed, revision=2),
                    replace(observed, epoch=1), replace(observed, observed_object="other"),
                    replace(observed, observed_request="old"), replace(observed, meta=replace(meta, quality="stale"))):
        assert not view.resolve_request(req, "applied", snapshot=invalid)
        assert view.pose == origin and view.pending_intent == req
    assert view.resolve_request(req, "applied", snapshot=observed)
    assert view.pose == observed.pose and not view.draft
    assert not view.resolve_request(req, "rejected")
    assert view.preview_pose(next_pose)
    req = view.submit_intent()
    assert view.resolve_request(req, "rejected", reason="拒绝")
    assert view.intent_state.reason == "拒绝" and view.pose == observed.pose
    assert view.preview_pose(next_pose)
    req = view.submit_intent()
    app.sendEvent(view, QFocusEvent(QEvent.FocusOut))
    assert not view.pending_intent and view.draft is None
    assert not view.resolve_request(req, "accepted") and not view.submit_intent()
    assert grant(timeout=10_000_000) and view.preview_pose(next_pose)
    req = view.submit_intent()
    QTest.qWait(35)
    assert not view.resolve_request(req, "accepted") and view.intent_state.phase == "timeout"
    assert grant() and view.preview_pose(origin)
    first = view.submit_intent(continuous=True)
    assert view.preview_pose(next_pose)
    second = view.submit_intent(continuous=True)
    assert first != second and not view.resolve_request(first, "accepted")
    assert view.resolve_request(second, "conflict") and not view.pending_intent
    assert grant()
    actions = []
    view.action_requested.connect(actions.append)
    one = view.submit_intent("local-marker")
    assert one == actions[0] and not view.submit_intent("local-marker")
    view.set_scene(replace(view.scene, revision=2))
    assert not view.resolve_request(one, "accepted") and view.intent_state.phase == "conflict"
    snap = replace(snap, revision=2)
    view.set_runtime_policy(RuntimePolicy(mode="playback"))
    assert view.set_frame(snap) and not grant(live=True)
    view.set_runtime_policy(RuntimePolicy(mode="live"))
    assert view.set_frame(snap) and not grant(live=True)
    # 从主机时钟切至外部仿真时钟，必须开启新的时间域。
    view.activate_session("bridge", "alpha", epoch=1)
    view.set_scene(SpatialScene(meta, revision=2, epoch=1))
    snap = replace(snap, epoch=1)
    view.set_runtime_policy(RuntimePolicy(mode="live", synchronized=True, pose_age_ns=10))
    assert view.set_frame(replace(snap, stamp_ns=2), now_ns=2)
    assert not grant() and grant(live=True)
    one = view.submit_intent("local-marker")
    view.refresh_sources(15)
    assert not view.pending_intent and not view.resolve_request(one, "accepted")
    assert view.set_frame(replace(snap, stamp_ns=16), now_ns=16)
    assert grant(live=True)
    inbox = view.open_inbox(capacity=1)
    assert inbox.publish(SpatialEvent("bridge", "alpha", 1, 1, "alarm"))
    assert not inbox.publish(SpatialEvent("bridge", "alpha", 1, 2, "mode"))
    view.drain_inbox()
    assert view.diagnostics()["resync"] and not view.diagnostics()["authorized"]
    view.activate_session("bridge", "beta")
    assert not view.resolve_request(one, "executed") and not view.submit_intent()
    assert len(actions) == 2 and len(sent) == 6
    view.close()
    view.deleteLater()
    QTest.qWait(5)
    print("[通过] 只读、草稿、足迹、旧回执、实测确认、超时、撤权及断流不重发")


if __name__ == "__main__":
    main()
