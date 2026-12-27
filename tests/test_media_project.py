# -*- coding: utf-8 -*-
"""组合工程跨面板选区、快照和撤销。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace
from demo.media_project import _Project
from InstructionX_UIKit.media import (
    AudioChange, CaptionTrack, EditConflict, EditPolicy, MediaDrop, MediaEdit, SourceRange, plan_edit,
)


class Project(unittest.TestCase):
    def test_split_and_follow(self):
        p = _Project()
        old = p.state
        policy = EditPolicy(magnetic=True, follow=True, anchor="nearest")
        cut = plan_edit(old.sequence, "split", "C2", frame=480, policy=policy, new_id="C5")
        p.accept("timeline", cut)
        self.assertEqual(p.state.selection, "C5")
        self.assertEqual(p.state.shots["C2"], p.state.shots["C5"])
        self.assertEqual(p.state.active.audio[0].source_sample, 360*800)
        path, = p.state.shots["C5"].masks
        edited = replace(path, inverted=True)
        p.accept("mask", MediaEdit("mask", 1, (path.id,), path, edited, context={"frame": ("C2", 0, "C5", 480)}))
        self.assertFalse(p.state.shots["C2"].masks[0].inverted)
        self.assertTrue(p.state.shots["C5"].masks[0].inverted)
        reorder = plan_edit(p.state.sequence, "nudge", "C5", delta=1, policy=policy)
        p.accept("timeline", reorder)
        self.assertEqual(p.state.frame, 660)
        self.assertEqual(p.state.picture(660).id, "C5")
        for _ in range(3):
            self.assertTrue(p.restore())
        self.assertEqual(p.state.sequence.clips, old.sequence.clips)
        self.assertEqual(p.state.frame, 480)
        self.assertEqual(p.state.sequence.revision, 6)
        self.assertRaises(EditConflict, p.accept, "timeline", cut)
        self.assertEqual(len(p.future), 3)
        self.assertTrue(p.restore(redo=True))
        self.assertTrue(p.restore(redo=True))
        self.assertTrue(p.state.shots["C5"].masks[0].inverted)

    def test_captions_and_snapshot(self):
        p = _Project()
        export = p.state.output()
        cues = p.state.captions()
        edit = CaptionTrack(cues, 60).change("text", (replace(cues[1], text="海风"),))
        p.accept("captions", edit)
        self.assertEqual(p.state.active.title, "海风")
        self.assertEqual(p.state.active.pin, cues[1].pin)
        p.accept("inspector", MediaEdit("parameter", 1, ("1",), ("海风",), ("灯塔",), context={"path": "title"}))
        self.assertEqual(p.state.captions()[1].text, "灯塔")
        self.assertEqual(p.state.output().revision, 2)
        self.assertEqual(export.revision, 0)
        self.assertEqual(export.selection, (240, 600))
        self.assertEqual(p.state.output().selection, (300, 542))
        p.restore()
        self.assertEqual(p.state.captions()[1].text, "海风")

    def test_ranges_and_audio(self):
        p = _Project()
        r = SourceRange("C2", 0, 60, 120)
        drop = MediaDrop(r, 574, "v", 0)
        new = p.insertion(drop, True)
        self.assertEqual(new.start, 600)
        p.accept("timeline", plan_edit(p.state.sequence, "insert", value=new,
                                       policy=EditPolicy(magnetic=True, follow=True)))
        self.assertEqual(p.state.active.id, new.id)
        self.assertEqual(p.state.active.audio[0].samples(60), (48000, 96000))
        self.assertFalse(p.can_insert(drop))
        detach = AudioChange("detach", new.audio[0].id, track_id="sync")
        p.accept("timeline", plan_edit(p.state.sequence, "audio", new.id, value=detach))
        self.assertEqual(p.state.active.track_id, "sync")
        collect = AudioChange("collect", new.audio[0].id)
        p.accept("timeline", plan_edit(p.state.sequence, "audio", p.state.selection, value=collect))
        self.assertEqual(p.state.active.audio[0].id, new.audio[0].id)
        for i in range(78):
            rev = p.state.sequence.revision
            p.accept("inspector", MediaEdit("parameter", rev, (new.id,), (i,), (i+1,), context={"path": "gain_db"}))
        self.assertEqual(len(p.past), 64)
        self.assertEqual(p.state.active.audio[0].gain_db, 78)


if __name__ == "__main__":
    unittest.main(verbosity=2)
