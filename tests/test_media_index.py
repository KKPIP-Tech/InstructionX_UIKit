# -*- coding: utf-8 -*-
"""重排、撤销与可见区索引的增量结果应和完整快照相同。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace
from random import Random
from unittest.mock import patch

from InstructionX_UIKit.media import (
    EditConflict, EditPolicy, MediaClip, MediaMarker, MediaTrack, MediaSequence, SequenceIndex, plan_edit,
)


class Incremental(unittest.TestCase):
    def setUp(self):
        self.policy = EditPolicy(magnetic=True, follow=True)
        self.row = MediaTrack("a", story=True)
        self.other = MediaTrack("b", dynamic=True)
        self.data = MediaSequence(60, (self.row, self.other),
                                  tuple(MediaClip(str(i), "a", 30*i, 30) for i in range(1030))
                                  + (MediaClip("x", "b", 40, 50), MediaClip("y", "b", 50, 100)),
                                  (MediaMarker("p", 40), MediaMarker("m", 0, owner="1")))

    def test_independent_snapshots(self):
        s = self.data
        e = plan_edit(s, "move", "255", delta=67, policy=self.policy)
        self.assertEqual(e.targets, ("255", "256", "257"))
        self.assertEqual(e.context["shifts"], (("255", 60), ("256", -30), ("257", -30)))
        self.assertEqual(e.after.clip_map["255"].start, s.clips[257].start)
        self.assertIs(e.after._pages.pages[2], s._pages.pages[2])
        self.assertIsNone(e.after._clips)
        newest = e.after.restored(4)
        self.assertIsNone(newest._clips)
        self.assertIsInstance(newest.clips, tuple)
        self.assertIsNone(e.after._clips)
        self.assertEqual(tuple(newest.clip_map.values()), newest.clips)
        self.assertEqual(newest.clip_map.copy(), dict(newest.clip_map))
        self.assertEqual(newest, replace(e.after, revision=4))
        self.assertIs(e.after.clips[909], s.clips[909])
        self.assertEqual(s.clips[255].start, 30*255)
        self.assertIs(s.restored(5).clips, s.clips)
        with self.assertRaises(TypeError):
            newest.clip_map["255"] = None
        with self.assertRaises(AttributeError):
            newest.clips = ()
        for invalid in (True, -1, 1.1):
            with self.assertRaises(EditConflict):
                s.restored(invalid)

    def test_index_reuse_and_fallback(self):
        start = self.data
        a = SequenceIndex(start)
        b = plan_edit(start, "nudge", "300", policy=self.policy, delta=1).after
        previous = a
        for s in (b, start.restored(2), b.restored(3)):
            idx = SequenceIndex(s, previous=previous)
            self.assertIs(idx.row_for, a.row_for)
            self.assertIs(idx.rows["b", 1], a.rows["b", 1])
            self.assertIs(idx._marks, a._marks)
            self.assertEqual(idx.visible(("a", 0), 9000, 9030), (s.ordered["a"][300],))
            self.assertEqual(idx.markers(30, 50), a.markers(30, 50))
            previous = idx
        marked = plan_edit(s, "nudge", "1", policy=self.policy, delta=1)
        self.assertIn("m", marked.targets)
        idx = SequenceIndex(marked.after, previous=previous)
        self.assertNotEqual(idx.markers(30, 50), a.markers(30, 50))
        self.assertIsNot(idx._marks, previous._marks)
        self.assertEqual(idx.markers(60, 61), (start.markers[1],))
        self.assertEqual(a.visible(("a", 0), 9000, 9030)[0].id, "300")

    def test_over_center(self):
        clips = (MediaClip("B", "a", 25, 8), MediaClip("A", "a", 1, 20), MediaClip("C", "a", 35, 30))
        seq = MediaSequence(60, (self.row,), clips)
        self.assertIsNone(plan_edit(seq, "move", "A", policy=self.policy, delta=18))
        e = plan_edit(seq, "move", "A", policy=self.policy, delta=19)
        self.assertEqual(e.targets, ("B", "A"))
        self.assertEqual(tuple(c.start for c in e.after.ordered["a"]), (1, 13, 35))
        seq = MediaSequence(60, (self.row,), (replace(clips[0], locked=True), *clips[1:]))
        with self.assertRaises(EditConflict) as err:
            plan_edit(seq, "move", "C", policy=self.policy, delta=-50)
        self.assertEqual((err.exception.code, err.exception.target), ("locked", "B"))

    def test_fuzz_full_recalculation(self):
        rand = Random(1932)
        clips, pos = [], 6
        for i in range(48):
            clips.append(MediaClip(str(i), self.row.id, pos, rand.randrange(2, 25), locked=i == 19))
            pos += clips[-1].duration+rand.randrange(0, 12)
        rand.shuffle(clips)
        seq = MediaSequence(60, (self.row,), clips)
        for _ in range(200):
            kwargs = dict(policy=rand.choice([self.policy, EditPolicy()]), delta=rand.randrange(-39, 41),
                          operation_id="手势")
            args = (seq, rand.choice(["nudge", "move"]), str(rand.randrange(len(clips))))

            def attempt():
                try:
                    return plan_edit(*args, **kwargs)
                except EditConflict as exc:
                    return (exc.code, exc.target)

            with patch("InstructionX_UIKit.media.planning._local_move", return_value=NotImplemented):
                expected = attempt()
            result = attempt()
            self.assertEqual(result, expected)
            if result and not isinstance(result, tuple):
                self.assertEqual(result.after.ordered, expected.after.ordered)
                self.assertEqual(result.after.visible_end, expected.after.visible_end)
                self.assertEqual(result.after.clip_map, expected.after.clip_map)
                seq = result.after


if __name__ == "__main__":
    unittest.main(verbosity=2)
