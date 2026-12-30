# -*- coding: utf-8 -*-
"""多轨吸附的实际逻辑容差、边线方向、候选优先级与关联项合法性。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)

from dataclasses import replace
from fractions import Fraction
from InstructionX_UIKit.media import (EditConflict, EditPolicy, MediaClip, MediaMarker, MediaSequence,
                                      MediaTrack, plan_edit)
from InstructionX_UIKit.components import MediaTimeline


def example(mark=60):
    return MediaSequence(60, (MediaTrack("v"), MediaTrack("audio")),
                         (MediaClip("item", "v", 10, 10), MediaClip("next", "v", 111, 9)),
                         (MediaMarker("m", mark),), end=120)


class Snapping(unittest.TestCase):
    def test_screen_tolerance_is_a_limit(self):
        t = MediaTimeline(overview=False, controls=False)
        self.addCleanup(t.deleteLater)
        self.addCleanup(t.close)
        t.resize(1030, 540)
        t.set_sequence(example())
        t.show()
        QTest.qWait(32)
        v = t.viewport()
        step = Fraction(v.span(), 120)
        for radius, expected in ((0, 59), (step/3, 59), (step-Fraction(1, 100), 59), (step, 60), (step+1, 60)):
            t.set_snap_policy(True, pixels=radius, targets=("marker",))
            edit = t.request_edit("move", "item", delta=49)
            self.assertEqual(edit.after.clip_map["item"].start, expected)
            self.assertTrue(t.reject_edit(edit.operation_id, "测试下一容差"))

    def test_tail_guide(self):
        seq = example()
        rule = EditPolicy(snap=True, tolerance=3, snap_targets=("marker",))
        move = plan_edit(seq, "move", "item", delta=42, policy=rule)
        self.assertEqual(move.after.clip_map["item"].end, 60)
        self.assertEqual(move.context["snapped"], 50)
        self.assertEqual(move.context["snap_edge"], 60)
        exact = plan_edit(seq, "move", "item", delta=40, policy=rule)
        self.assertEqual(exact.context["snap_edge"], 60)
        self.assertEqual(plan_edit(seq, "move", "item", delta=43).after.clip_map["item"].end, 63)

    def test_best_legal_position(self):
        # 子片段的连接点在起点偏移一帧之处。标记 60 超出父段，58 仍在有效区。
        a = MediaClip("host", "v", 0, 60)
        b = MediaClip("child", "t", 21, 9, owner="host", pin=22)
        seq = MediaSequence(60, (MediaTrack("v"), MediaTrack("t")), (a, b),
                            (MediaMarker("a", 60), MediaMarker("b", 58)), end=83)
        rule = EditPolicy(snap=True, tolerance=3, snap_targets=("marker",))
        moved = plan_edit(seq, "move", "child", delta=39, policy=rule)
        self.assertEqual((moved.after.clip_map["child"].start, moved.after.clip_map["child"].pin), (58, 59))
        self.assertEqual(moved.context["snap_edge"], 58)
        unlinked = plan_edit(seq, "move", "child", delta=39, policy=replace(rule, anchor="fix"))
        self.assertIsNone(unlinked.after.clip_map["child"].owner)
        with self.assertRaises(EditConflict):
            plan_edit(seq, "move", "child", delta=39, policy=replace(rule, snap=False))

    def test_followed_child_affects_legality(self):
        # 子项在项目起点。最近的吸附位会把子项推到负帧，须再尝试第二个位置。
        a = MediaClip("main", "t", 20, 15)
        b = MediaClip("child", "p", 0, 32, owner="main", pin=24)
        s = MediaSequence(60, (MediaTrack("t"), MediaTrack("p")), (a, b),
                          (MediaMarker("bad", 18), MediaMarker("good", 22)), end=50)
        rule = EditPolicy(snap=True, follow=True, tolerance=4, snap_targets=("marker",))
        edit = plan_edit(s, "move", "main", delta=-2, policy=rule)
        self.assertEqual(edit.after.clip_map["main"].start, 22)
        self.assertEqual(edit.after.clip_map["child"].start, 2)
        locked = replace(s, clips=(a, replace(b, locked=True)))
        with self.assertRaises(EditConflict) as caught:
            plan_edit(locked, "move", "main", delta=2, policy=rule)
        self.assertEqual(caught.exception.code, "locked")

    def test_priority_equal_distance(self):
        s = example()
        p = EditPolicy(snap=True, tolerance=2, snap_targets=("head", "marker"))
        m = plan_edit(s, "move", "item", delta=49, playhead=58, policy=p)
        self.assertEqual(m.context["snap_edge"], 58)
        q = replace(p, snap_targets=("marker", "head"))
        m = plan_edit(s, "move", "item", delta=49, playhead=58, policy=q)
        self.assertEqual(m.context["snap_edge"], 60)
        # 同类目标按 ID 决定，不依赖输入顺序。
        for marks in ((MediaMarker("z", 58), MediaMarker("a", 60)),
                      (MediaMarker("a", 60), MediaMarker("z", 58))):
            m = plan_edit(replace(s, markers=marks), "move", "item", delta=49, policy=q)
            self.assertEqual(m.context["snap_edge"], 60)

    def test_free_move_without_conflict(self):
        seq = example(75)
        p = EditPolicy(snap=True, tolerance=1, snap_targets=("head",))
        m = plan_edit(seq, "move", "item", delta=89, playhead=103, policy=replace(p, tolerance=4))
        self.assertEqual(m.after.clip_map["item"].start, 99)
        self.assertNotIn("snap_edge", m.context)
        self.assertIsNone(plan_edit(seq, "move", "item", delta=0, policy=p))


if __name__ == "__main__":
    unittest.main(verbosity=2)
