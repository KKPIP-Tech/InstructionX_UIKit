# -*- coding: utf-8 -*-
"""字幕轨、校对列表和父镜头的共同约束。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace
from InstructionX_UIKit.media import (
    CaptionCue, CaptionPolicy, CaptionTrack, EditConflict, MediaClip,
    MediaSequence, MediaTrack, grapheme_boundaries,
)


def cue(key, a, b, text="下一句", **args):
    return CaptionCue(key, "zh", a, b, text, **args)


class Captions(unittest.TestCase):
    def test_adjacent_and_overlap(self):
        track = CaptionTrack((cue("a", 240, 600), cue("b", 600, 780)), 60)
        self.assertEqual([c.id for c in track.active(599)], ["a"])
        self.assertEqual([c.id for c in track.active(600)], ["b"])
        self.assertFalse(track.active(780))
        with self.assertRaises(EditConflict) as error:
            track.trim("a", 240, 612)
        overlap = error.exception.target
        self.assertEqual((overlap.start, overlap.end, overlap.actual), (600, 612, 12))
        self.assertEqual(overlap.actual/60, .2)
        self.assertFalse(track.trim("a", 240, 600).context["problems"])
        trial = track.trim("a", 240, 612, preview=True)
        self.assertEqual(trial.context["problems"][0], overlap)
        other = CaptionTrack(trial.after, 60, policy=CaptionPolicy(allow_overlap=True))
        self.assertEqual([c.id for c in other.active(604)], ["a", "b"])

    def test_split_boundary(self):
        track = CaptionTrack((cue("a", 240, 360),), 60, policy=CaptionPolicy(min_frames=30))
        with self.assertRaises(EditConflict):
            track.split("a", 269, 1)
        left, right = track.split("a", 270, 1).after
        self.assertEqual((left.id, left.duration, left.end, right.start, right.duration),
                         ("a", 30, 270, 270, 90))
        self.assertNotEqual(left.id, right.id)
        self.assertEqual(CaptionTrack([left, right], 60).merge("a", separator="").after[0].text, "下一句")

    def test_anchor(self):
        video = MediaClip("v", "story", 240, 360)
        before = MediaSequence(60, (MediaTrack("story"),), (video,))
        after = replace(before, clips=(replace(video, start=420),), revision=1)
        fixed = cue("m", 11, 15)
        self.assertIs(fixed.follow(before, after), fixed)
        moved = cue("a", 297, 539, owner="v", pin=300).follow(before, after)
        self.assertEqual((moved.start, moved.end, moved.pin, moved.duration), (477, 719, 480, 242))

    def test_align_hidden_and_paired(self):
        a = cue("a", 600, 792, pair="ab")
        b = cue("b", 780, 811)
        english = replace(a, id="en", language="en")
        t = CaptionTrack([a, english, b], 60)
        self.assertEqual(t.issues["a"], t.issues["b"])
        e = t.align_next("a")
        self.assertEqual(e.after[0].duration, 180)
        self.assertEqual(e.after[2], b)
        self.assertEqual(e.after[1], english)
        self.assertFalse(CaptionTrack(e.after, 60).problems)
        self.assertEqual(t.trim("a", 600, 780, linked=True).after[1].end, 780)

    def test_graphemes(self):
        text = "e\u0301字"
        self.assertEqual(grapheme_boundaries(text), (0, 2, 3))
        self.assertEqual(grapheme_boundaries("\U0001d400e\u0301字"), (0, 1, 3, 4))
        t = CaptionTrack([cue("a", 20, 90, text)], 60)
        self.assertEqual(t.cues[0].count, 2)
        with self.assertRaises(EditConflict):
            t.split("a", 40, 1)
        self.assertEqual(t.split("a", 40, 2).after[0].text, text[:-1])
        self.assertEqual(t.substitute("e", "x", "zh").after, t.cues)

    def test_replace_all_or_nothing(self):
        t = CaptionTrack([cue(str(i), i*20, i*20+20, "海浪，海风", locked=i == 3)
                          for i in range(12)], 60, revision=9)
        with self.assertRaises(EditConflict):
            t.substitute("海", "江", "zh")
        e = t.substitute("海", "江", "zh", skip_locked=True)
        self.assertEqual(e.base_revision, 9)
        self.assertEqual(e.before, t.cues)
        self.assertEqual(len(e.targets), 11)
        self.assertEqual(sum(c.text.count("江") for c in e.after), 22)
        self.assertEqual(e.after[3], t.cues[3])
        self.assertEqual(sum(c.text.count("江") for c in e.before), 0)
        with self.assertRaises(EditConflict):
            t.change("edit", (replace(t.cues[0], version=5),))


if __name__ == "__main__":
    unittest.main(verbosity=2)
