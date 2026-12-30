# -*- coding: utf-8 -*-
"""媒体指针目标继承密度，重叠时只把手势交给最近的可见控制点。"""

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
from _media_wait import until
from InstructionX_UIKit.components import VideoViewer, SpatialAudioPanner
from InstructionX_UIKit.density import DensityManager
from InstructionX_UIKit.media import MediaMask, MaskNode, SoundObject
from InstructionX_UIKit.media._targets import hit_size


class Targets(unittest.TestCase):
    def setUp(self):
        v = self.v = VideoViewer(controls=False)
        self.addCleanup(v.close)
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.resize(640, 360)
        img = QImage(v.size(), QImage.Format_RGBA8888)
        img.fill(Qt.darkBlue)
        v.set_frame(img, source_id="camera", frame_id=20)
        self.density = DensityManager(v)
        p = MediaMask((MaskNode((78, 95), id="p"), (250, 100), (112, 265)), id="one")
        q = MediaMask((MaskNode((78, 95), id="p"), (460, 290), (524, 281)), id="two")
        v.set_masks((p, q), revision=7)
        v.set_tool("mask")
        v.show()
        until(v._ready)

    def test_hit_and_draw_sizes(self):
        v = self.v
        mask = v.masks()[0]
        for key, expected in (("compact", 28), ("standard", 32), ("touch", 44), ("standard", 32)):
            self.density.apply(key)
            until(v._ready)
            self.assertEqual(hit_size(v.viewport()), expected)
            self.assertIsNotNone(v._masks._nearest(QPointF(78+expected/2, 95)))
            self.assertIsNone(v._masks._nearest(QPointF(78+expected/2+.01, 95)))
            self.assertIs(mask, v.masks()[0])
        self.density.apply("touch")
        v.select_node("two", "p")
        picked = []
        v.mask_selection_changed.connect(lambda key, node: picked.append((key, node)))
        QTest.mouseClick(v.viewport(), Qt.LeftButton, pos=QPoint(99, 95))
        self.assertEqual(picked, [("two", "p")])

    def test_hidden_cannot_edit(self):
        v = self.v
        drafts = []
        v.mask_edit_requested.connect(drafts.append)
        v.set_mask_options(visible=False)
        QTest.mouseDClick(v.viewport(), Qt.LeftButton, pos=QPoint(164, 98))
        self.assertFalse(drafts)

    def test_panner(self):
        w = SpatialAudioPanner()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(890, 580)
        w.set_objects((SoundObject("box", (.1, .2, .3)),), 1)
        w.show()
        d = DensityManager(w)
        for mode, expected in (("standard", ()), ("touch", ("box",)), ("compact", ())):
            d.apply(mode)
            APP.processEvents()
            room = w.viewport()
            center = room.to_screen((.1, .2, .3))
            self.assertEqual(room.candidates(center+QPointF(16, 13)), expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
