# -*- coding: utf-8 -*-
"""样本精度边界、单一原声归属、J/L 剪和受控重链。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace
from fractions import Fraction
from InstructionX_UIKit.media import (
    SourceAudio, AudioChange, MediaClip, MediaSequence, MediaTrack, EditConflict,
    EditPolicy, plan_edit,
)


def audio_source(rate=60, locked=False):
    a = SourceAudio("a2", "s", ("L", "R"), 48000, 0, 360,
                    source_sample=48000*120/Fraction(rate), sample_count=800000, locked=locked)
    return MediaSequence(rate, (MediaTrack("v", story=True), MediaTrack("a", dynamic=True, kind="audio")),
                         (MediaClip("C1", "v", 0, 240),
                          MediaClip("C2", "v", 240, 360, source_in=120, source_id="v2", audio=(a,)),
                          MediaClip("C3", "v", 600, 180)))


def change(seq, key, action, value=None, **options):
    return plan_edit(seq, "audio", key, value=AudioChange(action, "a2", value, **options)).after


class AudioTests(unittest.TestCase):
    def test_split_and_reorder(self):
        s = audio_source()
        cut = plan_edit(s, "split", "C2", frame=420, new_id="C5").after
        spans = cut.audio_spans()
        self.assertEqual(len(spans), 2)
        left, right = spans.values()
        self.assertEqual(left, ("C2", (240, 420), (96000, 240000)))
        self.assertEqual(right, ("C5", (420, 600), (240000, 384000)))
        moved = plan_edit(cut, "nudge", "C5", delta=1, policy=EditPolicy(magnetic=True)).after
        self.assertEqual(list(moved.audio_spans().values())[1], ("C5", (600, 780), right[-1]))

    def test_fractional_phase(self):
        rate = Fraction(30000, 1001)
        s = audio_source(rate)
        initial = s.audio_spans()["a2"][2]
        parent = "C2"
        for frame in (241, 267, 315, 333, 430, 598):
            right = "part"+str(frame)
            s = plan_edit(s, "split", parent, frame=frame, new_id=right).after
            parent = right
        samples = sorted(v[2] for v in s.audio_spans().values())
        self.assertEqual((samples[0][0], samples[-1][1]), initial)
        self.assertTrue(all(a[1] == b[0] for a, b in zip(samples, samples[1:])))
        self.assertEqual(sum(b-a for a, b in samples), initial[1]-initial[0])

    def test_offset_and_trim(self):
        s = change(audio_source(), "C2", "range", (-8, 380))
        self.assertEqual(s.audio_spans()["a2"][1], (232, 620))
        s = change(s, "C2", "offset", 1)
        self.assertEqual(s.audio_spans()["a2"][1][0], 232+Fraction(1, 800))
        with self.assertRaises(EditConflict):
            plan_edit(s, "split", "C2", frame=420)
        s = change(s, "C2", "resync")
        self.assertEqual(s.audio_spans()["a2"][1], (232, 620))
        with self.assertRaises(EditConflict):
            change(s, "C2", "range", (-130, 380))
        with self.assertRaises(EditConflict):
            change(s, "C2", "range", (1, 1000))

    def test_detach_relink_and_undo(self):
        s = audio_source()
        move = EditPolicy(magnetic=True)
        detached = change(s, "C2", "detach", track_id="a", new_id="ind")
        self.assertEqual(len(detached.audio_spans()), 1)
        self.assertEqual(detached.clip_map["C2"].audio, ())
        e = plan_edit(detached, "nudge", "C2", delta=1, policy=move)
        self.assertEqual(e.after.audio_spans()["a2"][1], (420, 780))
        self.assertEqual(e.before.audio_spans(), detached.audio_spans())
        unlinked = change(detached, "ind", "link", False)
        fixed = plan_edit(unlinked, "nudge", "C2", delta=1, policy=move).after
        linked = change(fixed, "ind", "link", True)
        self.assertEqual(linked.audio_spans()["a2"][1], (240, 600))
        synced = change(linked, "ind", "resync")
        self.assertEqual(synced.audio_spans()["a2"][1], (420, 780))
        final = change(synced, "ind", "collect")
        self.assertEqual(len(final.audio_spans()), 1)
        self.assertEqual(final.audio_spans()["a2"][0], "C2")
        self.assertNotIn("ind", final.clip_map)

    def test_linked_split_and_lock(self):
        with self.assertRaises(EditConflict):
            change(audio_source(locked=True), "C2", "detach", track_id="a")
        d = change(audio_source(), "C2", "detach", track_id="a", new_id="ind")
        s = plan_edit(d, "split", "C2", frame=420, new_id="C5").after
        parts = sorted(v[2] for v in s.audio_spans().values())
        self.assertEqual(parts, [(96000, 240000), (240000, 384000)])
        moved = plan_edit(s, "nudge", "C5", delta=1, policy=EditPolicy(magnetic=True)).after
        self.assertEqual(sorted(v[1] for v in moved.audio_spans().values()), [(240, 420), (600, 780)])
        with self.assertRaises(EditConflict):
            replace(s, clips=s.clips+(replace(s.clip_map["ind"], id="duplicate"),))


if __name__ == "__main__":
    unittest.main(verbosity=2)
