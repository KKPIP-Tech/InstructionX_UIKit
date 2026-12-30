# -*- coding: utf-8 -*-
"""裁切手势、非方像素与项目仿射坐标。"""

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
from InstructionX_UIKit.media import CropConstraints, EditConflict, MediaFrame, MediaMapping, MediaTransform
from InstructionX_UIKit.components import VideoViewer

SIZE = (3840, 2160)
START = MediaTransform((500, 196, 3072, 1728))


def picture():
    image = QImage(960, 540, QImage.Format_RGBA8888)
    image.fill(Qt.darkGreen)
    return MediaFrame(image, "clip", source_size=SIZE)


class Crop(unittest.TestCase):
    def test_bounds(self):
        self.assertEqual(START.pivot, (2036, 1060))
        self.assertEqual((SIZE[0]-500-3072, SIZE[1]-196-1728), (268, 236))
        self.assertEqual(START.reposition(400, 400, SIZE).bounds, (768, 432, 3072, 1728))
        policy = CropConstraints(minimum=(100, 100), ratio=(16, 9))
        with self.assertRaises(EditConflict) as e:
            policy.resolve((0, 0, 80, 80), SIZE)
        self.assertEqual(e.exception.target, (True, True))

    def test_locked_corner(self):
        base = MediaTransform((60, 120, 1600, 900))
        policy = CropConstraints(ratio=(16, 9), minimum=(100, 100), size_step=(2, 2), start_step=(6, 4))
        for i in range(-200, 2300, 31):
            x, y, w, h = base.resize("nw", (i, i/2), SIZE, policy).bounds
            self.assertEqual((x+w, y+h), (1660, 1020))
            self.assertEqual(9*w, 16*h)
            self.assertTrue(policy.check((x, y, w, h), SIZE))

    def test_transform_roundtrip(self):
        after = START.around(rotate=90)
        self.assertEqual(after.project(after.pivot), START.pivot)
        self.assertTrue(after.around(rotate=-90).equivalent(START))
        self.assertEqual(after.around(rotate=-90).rotation_deg, 0)
        moved = replace(after, pivot_uv=(.25, .75))
        self.assertEqual(after.project((28, 192)), moved.project((28, 192)))
        self.assertEqual(moved.project(moved.pivot), moved.around(scale=(2, 2)).project(moved.pivot))
        with self.assertRaises(EditConflict):
            moved.around(scale=(0, 1))
        matrix = ((1, 0, 20), (0, 1, 70), (0, 0, 1))
        self.assertEqual(replace(after, matrix=matrix).project((1, 2)), (21, 72))
        frame = replace(picture(), rotation=270, mirror_y=True)
        m = MediaMapping(frame, (820, 600), composition=after.around(flip_x=True))
        self.assertEqual(m.hit(*m.project(2016, 1080)).pixel, (2016, 1080))
        self.assertIsNone(m.hit(*m.project(20, 100)))

    def test_draft_and_submit(self):
        w = VideoViewer()
        self.addCleanup(w.close)
        w.set_frame(picture())
        w.set_tool("crop")
        w.set_constraints(CropConstraints(minimum=(100, 100)))
        self.assertTrue(w.set_transform(START, revision=5))
        events = []
        w.transform_requested.connect(events.append)
        w.resize(976, 616)
        w.show()
        for _ in range(200):
            QTest.qWait(12)
            if w._ready():
                break
        v = w.viewport()
        a = QPoint(*map(round, w.map_from_source((1100, 690))))
        b = QPoint(*map(round, w.map_from_source((1500, 1090))))
        QTest.mousePress(v, Qt.LeftButton, pos=a)
        QTest.mouseMove(v, b)
        QTest.mouseRelease(v, Qt.LeftButton, pos=b)
        self.assertFalse(events)
        self.assertEqual(w.transform_draft().bounds, (768, 432, 3072, 1728))
        self.assertTrue(w.apply_transform())
        self.assertEqual(len(events), 1)
        self.assertTrue(w.reject_edit(events[0].operation_id, "取消"))
        self.assertEqual(w.transform_draft(), START)
        self.assertFalse(w.set_transform((0, 0, 0, 0, 0, 0)))
        self.assertFalse(w._crop.apply.isEnabled())
        self.assertTrue(w.reset_transform())
        w.cancel_edit()
        for name in ("cropWidth", "cropHeight"):
            field = w._crop.fields[name]
            field.selectAll()
            QTest.keyClicks(field, "80")
        self.assertFalse(w.apply_transform())
        self.assertFalse(w._crop.apply.isEnabled())
        w.cancel_edit()
        self.assertTrue(w.preview_transform(START.around(rotate=90).around(rotate=-90)))
        self.assertFalse(w.apply_transform())
        self.assertEqual(len(events), 1)
        w.preview_transform(START.around(rotate=20, flip_y=True))
        w.apply_transform()
        e = events[-1]
        self.assertTrue(w.set_transform(e.after, revision=6, operation_id=e.operation_id))
        w.set_tool("pick")
        for _ in range(200):
            QTest.qWait(12)
            if w._ready():
                break
        self.assertEqual(w.map_to_source(w.map_from_source(START.pivot)).pixel, START.pivot)
        self.assertIsNone(w.map_to_source(w.map_from_source((48, 84))))
        if w.render_stats()["backend"] == "rhi":
            self.assertEqual(w.render_stats()["uploads"], 1)



if __name__ == "__main__":
    unittest.main(verbosity=2)
