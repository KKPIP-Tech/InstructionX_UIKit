# -*- coding: utf-8 -*-
"""多轨原子快照、连接投影、区间索引与标记归属。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace
from fractions import Fraction
from InstructionX_UIKit.media import (
    EditConflict, EditPolicy, MediaClip, MediaMarker, MediaSequence, MediaTrack,
    SequenceIndex, plan_edit,
)


def example():
    tracks = (MediaTrack("video", story=True), MediaTrack("cc", dynamic=True),
              MediaTrack("empty"), MediaTrack("fx", dynamic=True))
    clips = (MediaClip("B", "video", 240, 360, source_in=120, source_length=660),
             MediaClip("C", "video", 600, 180, source_in=90, source_length=450),
             MediaClip("sub", "cc", 330, 180, owner="B", pin=365),
             MediaClip("sound", "fx", 649, 70, owner="C", pin=660))
    marks = (MediaMarker("left", 239, owner="B"), MediaMarker("cut", 240, owner="B"),
             MediaMarker("fixed", 120))
    return MediaSequence(60, tracks, clips, marks)


class SequenceTests(unittest.TestCase):
    def setUp(self):
        self.base = example()
        self.p = EditPolicy(magnetic=True, follow=True, anchor="nearest")

    def test_order_undo_and_center(self):
        b, p = self.base, self.p
        self.assertIsNone(plan_edit(b, "move", "B", delta=270, policy=p))
        edit = plan_edit(b, "move", "B", delta=271, policy=p)
        s = edit.after
        self.assertEqual([s.clip_map[k].start for k in ("B", "C", "sub", "sound")], [420, 240, 510, 289])
        self.assertEqual(s.marker_at("cut"), (540, True))
        self.assertEqual(s.marker_at("fixed"), (120, True))
        self.assertEqual(edit.before, b)
        undo, redo = edit.before.restored(2), edit.after.restored(3)
        self.assertEqual(undo.marker_at("cut"), (360, True))
        self.assertEqual(redo.connection("sub"), b.connection("sub"))
        self.assertEqual(undo.clips, b.clips)
        self.assertEqual(redo.clips, s.clips)

    def test_split(self):
        s = plan_edit(self.base, "split", "B", frame=360, new_id="R").after
        self.assertEqual(s.clip_map["sub"].owner, "R")
        self.assertEqual(s.clip_map["sub"].start, 330)
        self.assertEqual(s.marker_map["cut"].owner, "R")
        self.assertEqual(s.marker_map["left"].owner, "B")
        self.assertEqual(s.clip_map["R"].source_in, 240)
        self.assertEqual(s.marker_at("cut"), (360, True))
        self.assertEqual(len(s.markers), 3)
        with self.assertRaises(EditConflict):
            plan_edit(s, "split", "B", frame=360)
        s = plan_edit(s, "slip", "R", delta=1, policy=self.p).after
        self.assertFalse(s.marker_at("cut")[1])
        self.assertEqual(s.marker_map["cut"].position, 240)

    def test_locks_both_follow_policies(self):
        t = replace(self.base.track_map["fx"], locked=True)
        s = plan_edit(self.base, "track", "fx", value=t).after
        for follow in (True, False):
            with self.assertRaises(EditConflict) as problem:
                plan_edit(s, "nudge", "B", delta=1, policy=replace(self.p, follow=follow))
            self.assertEqual(problem.exception.args, ("locked", "sound"))
            self.assertEqual(s.clips, self.base.clips)
        s2 = plan_edit(self.base, "nudge", "B", delta=1, policy=replace(self.p, follow=False))
        self.assertEqual(set(s2.context["fixed"]), {"sound", "sub"})
        self.assertIsNone(s2.after.connection("sound"))
        self.assertEqual(s2.after.clip_map["sound"].start, 649)

    def test_invalid_and_cycle(self):
        with self.assertRaises(EditConflict):
            plan_edit(self.base, "connect", "B", owner="sub", pin=365)
        with self.assertRaises(EditConflict):
            plan_edit(self.base, "move", "B", delta=40)
        with self.assertRaises(EditConflict):
            plan_edit(self.base, "trim_out", "B", delta=-270, policy=replace(self.p, anchor="nearest"))
        with self.assertRaises(EditConflict):
            plan_edit(self.base, "slip", "B", delta=181)
        self.assertEqual(SequenceIndex(MediaSequence(30)).lanes, ())
        self.assertEqual(SequenceIndex(self.base).visible(("empty", 0), -20, 10), ())

    def test_rows_marker_and_interval(self):
        t = MediaTrack("t", dynamic=True)
        s = MediaSequence(30, (t,), tuple(MediaClip(str(i), "t", start, 60)
                         for i, start in enumerate((0, 30, 60))))
        idx = SequenceIndex(s)
        self.assertEqual(len(idx.lanes), 2)
        self.assertEqual([c.id for c in idx.visible(("t", 0), 60, 70)], ["2"])
        marks = tuple(MediaMarker(str(i), 90, done=i < 30) for i in range(100))
        idx = SequenceIndex(replace(s, markers=marks))
        self.assertEqual(len(idx.markers(90, 91)), 100)
        self.assertEqual(sum(not m.done for m in idx.markers(90, 91)), 70)
        self.assertEqual(len(idx.markers(0, 90)), 0)

    def test_reverse_hold_and_span(self):
        s = MediaSequence(60, (MediaTrack("t"),), (
            MediaClip("r", "t", 0, 80, source_in=80, speed=Fraction(-1, 2)),
            MediaClip("f", "t", 80, 30, source_in=100, speed=0)))
        s = replace(s, markers=(s.marker_for("x", 42, owner="r", duration=8),
                                s.marker_for("h", 90, owner="f")))
        self.assertEqual(s.marker_map["x"].position, 59)
        self.assertEqual(s.marker_at("h"), (90, True))
        with self.assertRaises(EditConflict):
            plan_edit(s, "split", "r", frame=45)
        s = plan_edit(s, "split", "r", frame=45, value="split").after
        self.assertEqual(sorted(m.duration for m in s.markers if m.duration), [3, 5])
        s = plan_edit(s, "split", "f", frame=85).after
        self.assertEqual(s.marker_at("h"), (90, True))

    def test_snap_gaps_and_policy(self):
        s = self.base
        self.assertFalse(EditPolicy().magnetic or EditPolicy().follow or EditPolicy().snap)
        p = EditPolicy(snap=True, tolerance=6, follow=True)
        moved = plan_edit(s, "move", "B", delta=544, policy=p)
        self.assertEqual(moved.after.clip_map["B"].start, 780)
        self.assertEqual(moved.context["snapped"], 780)
        self.assertEqual(moved.after.clip_map["sub"].start, 870)
        self.assertEqual(plan_edit(s, "move", "B", delta=544).after.clip_map["B"].start, 784)
        with self.assertRaises(EditConflict):
            plan_edit(s, "marker", value=MediaMarker("fixed", 137))


if __name__ == "__main__":
    unittest.main(verbosity=2)
