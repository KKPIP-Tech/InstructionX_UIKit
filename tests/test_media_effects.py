# -*- coding: utf-8 -*-
"""效果预览隔离、转场余量与时间轴落点。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager, set_language, set_translations

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)

from dataclasses import replace
from PySide6.QtCore import QPointF
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
from InstructionX_UIKit.components import EffectBrowser, MediaTimeline
from InstructionX_UIKit.media import (
    ClipParameter, EditConflict, MediaSequence, MediaTrack, MediaClip, EffectTarget, EffectPreset,
    EffectCapabilities, EffectInstance, plan_effect, effect_mime,
)


def project():
    return MediaSequence(60, (MediaTrack("V", story=True),), (
        MediaClip("A", "V", 0, 100, source_length=103),
        MediaClip("B", "V", 100, 140, source_in=2, source_length=154),
        MediaClip("C", "V", 240, 240, source_in=12),
    ))


CAPS = EffectCapabilities(plugins=("host",), quality="proxy")
PRESET = EffectPreset("mix", "叠化", "transition", plugin="host", media=("video",), version=2)
TARGET = EffectTarget(("B", "C"), 0, cut=240)


class Effects(unittest.TestCase):
    def setUp(self):
        self.v = v = EffectBrowser()
        self.addCleanup(v.close)
        self.seq = project()
        v.set_capabilities(CAPS)
        v.set_catalog((PRESET,))
        v.set_target(self.seq, TARGET)
        v.set_kind("transition")
        v.set_timing(24)
        v.resize(930, 460)
        v.show()
        QTest.qWait(30)

    def test_center_duration_and_receipt(self):
        v = self.v
        actions, created = [], []
        v.transition_requested.connect(actions.append)
        v.instances_created.connect(lambda op, ids: created.append(ids))
        self.assertTrue(v.apply_selected())
        self.assertFalse(v.apply_selected())
        op, = actions
        self.assertEqual(op.after.span, (228, 252))
        self.assertEqual(op.after.target.cut, 240)
        self.assertEqual(op.after.target.available(self.seq), (12, 12))
        self.assertEqual(float(24/self.seq.frame_rate), .4)
        seq = replace(self.seq, revision=1)
        t = replace(TARGET, revision=1)
        self.assertFalse(v.confirm_effect("old", seq, t, instance_ids=("x",)))
        self.assertTrue(v.confirm_effect(op.operation_id, seq, t, instance_ids=("x",)))
        self.assertEqual(created, [("x",)])
        self.assertEqual(seq.visible_end, 480)

    def test_explicit_shorten_and_rejected_replacement(self):
        v = self.v
        old = EffectInstance("old", "zoom", 4, {"mode": 3}, duration=20)
        t = replace(TARGET, handles=(3, 8), handle_version=3, existing=old)
        v.set_target(self.seq, t)
        actions = []
        v.transition_requested.connect(actions.append)
        self.assertFalse(v.apply_selected())
        self.assertEqual(v._limit, 6)
        self.assertFalse(actions)
        v._shorten.click()
        self.assertFalse(actions)
        v._apply.click()
        op, = actions
        self.assertEqual((op.after.span, op.context["handles"]), ((237, 243), 3))
        self.assertEqual(op.after.dropped, ("mode",))
        self.assertTrue(v.reject_edit(op.operation_id, "资源失效"))
        self.assertIs(v._target.existing, old)
        self.assertEqual(old.duration, 20)

    def test_odd_cut_and_retime(self):
        t = EffectTarget(("A", "B"), 0, cut=100)
        self.assertEqual(t.interval(self.seq, 5), (98, 103))
        self.assertEqual(t.interval(self.seq, 3, "start"), (100, 103))
        self.assertEqual(t.interval(self.seq, 2, "end"), (98, 100))
        a, b, c = self.seq.clips
        seq = replace(self.seq, clips=(replace(a, speed=2, source_length=206),
                                      replace(b, speed=-1, source_length=142, source_in=139), c))
        self.assertEqual(t.available(seq), (3, 2))
        with self.assertRaises(EditConflict):
            t.interval(seq, 6)

    def test_late_preview_rejected(self):
        v = self.v
        cancelled, edits = [], []
        v.preview_cancelled.connect(cancelled.append)
        v.transition_requested.connect(edits.append)
        v.set_timing(5)
        v.set_target(self.seq, EffectTarget(("A", "B"), 0, cut=100))
        first = v.request_preview()
        v.set_target(self.seq, TARGET)
        last = v.request_preview()
        self.assertEqual(cancelled, [first])
        img = QImage(160, 90, QImage.Format_RGBA8888)
        img.fill(Qt.green)
        self.assertTrue(v.set_preview(last, img, .5))
        img.fill(Qt.red)
        self.assertFalse(v.set_preview(first, img, .9))
        self.assertEqual(v._progress.value(), 500)
        self.assertEqual(v._viewer._frame.image.pixelColor(2, 2), QColor(Qt.green))
        v.hide()
        self.assertEqual(cancelled, [first, last])
        self.assertFalse(v.set_preview(last, img))
        self.assertFalse(edits)

    def test_atomic_effects_and_capabilities(self):
        p = EffectPreset("fg", "蒙版", "video", plugin="host", media=("video",),
                         parameters=(ClipParameter("mix", "混合", 0, 1, default=.75),))
        a, b, c = self.seq.clips
        t = EffectTarget(("A", "B"), 0)
        for seq, target, preset in (
            (replace(self.seq, clips=(a, replace(b, locked=True), c)), t, p),
            (self.seq, replace(t, revision=1), p), (self.seq, t, replace(p, media=())),
            (self.seq, t, replace(p, formats=("unknown",))),
        ):
            with self.assertRaises(EditConflict):
                plan_effect(seq, target, preset, CAPS)
        s = self.v
        s.set_kind("video")
        s.set_catalog([p])
        s.set_target(self.seq, t)
        out = []
        s.effect_requested.connect(out.append)
        self.assertTrue(s.apply_selected())
        op, = out
        self.assertEqual(op.after.positions, (0, 0))
        self.assertEqual(op.after.parameters["mix"], .75)
        seq = replace(self.seq, revision=1)
        nt = replace(t, revision=1)
        self.assertFalse(s.confirm_effect(op.operation_id, seq, nt, instance_ids=("1", "1")))
        self.assertTrue(s.confirm_effect(op.operation_id, seq, nt, instance_ids=("1", "2")))

    def test_drag_cut(self):
        tl = MediaTimeline()
        self.addCleanup(tl.close)
        tl.set_sequence(self.seq)
        tl.set_window(0, 8)
        tl.set_effect_filter(self.v.compatible)
        dropped = []
        tl.effect_dropped.connect(lambda p, t: dropped.append((p, t)))
        tl.resize(1050, 390)
        tl.show()
        QTest.qWait(120)
        lanes = tl._view.lanes
        rect = next(rect for rect, c in lanes.hits if c.id == "B")
        pos = tl._view.mapTo(tl, QPoint(round(lanes.x(240))-4, round(rect.center().y())))
        data = effect_mime(PRESET, 24)
        args = (Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
        for ev in (QDragEnterEvent(QPointF(pos), *args), QDragMoveEvent(QPointF(pos), *args), QDropEvent(QPointF(pos), *args)):
            APP.sendEvent(tl, ev)
            self.assertTrue(ev.isAccepted(), ev)
            if ev.type() == QEvent.DragMove:
                self.assertEqual(lanes.effect_drop[2], (228, 252))
        self.assertIsNone(lanes.effect_drop)
        self.assertEqual(dropped, [(PRESET, TARGET)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
