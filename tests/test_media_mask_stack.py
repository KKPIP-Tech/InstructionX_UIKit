# -*- coding: utf-8 -*-
"""同帧异步跟踪、图层锁、手工草稿和宿主回执。"""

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
from _media_wait import until
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaMask


class MaskStack(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, "zh")
        self.v = v = VideoViewer()
        self.addCleanup(v.close)
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.resize(1080, 606)
        self.image = QImage(640, 360, QImage.Format_RGBA8888)
        self.image.fill(Qt.darkBlue)
        self.a = MediaMask.shape("ellipse", (124, 52), (448, 264), label="A")
        self.b = MediaMask.shape("rectangle", (20, 20), (250, 231), label="B", locked=True)
        v.set_frame(self.image, frame_id=752)
        v.set_masks((self.a, self.b), revision=7)
        v.set_tool("mask")
        v.show()
        until(v._ready)
        self.panel = v._mask_panel
        self.events = []
        v.mask_edit_requested.connect(self.events.append)

        self.stack, self.cancels = [], []
        v.mask_stack_requested.connect(self.stack.append)
        v.cancelled.connect(self.cancels.append)
        self.result = replace(self.a, opacity=.74), self.b

    def test_same_frame_decision(self):
        v, p = self.v, self.panel
        request = v.begin_mask_tracking()
        self.assertEqual(request.context["frame"], v.displayed_frame.identity)
        p.feather.setValue(19)
        self.assertTrue(v.offer_mask_result(request, self.result))
        self.assertFalse(v.offer_mask_result(request, self.result))
        self.assertEqual(v.mask_draft().feather_px, 19)
        self.assertEqual(v.mask_proposal(), self.result)
        self.assertTrue(p.proposal.isVisible())
        self.assertFalse(p.apply.isEnabled())
        self.assertFalse(v.commit_mask())
        p.keep.click()
        self.assertIsNone(v.mask_proposal())
        self.assertEqual(v.mask_draft().feather_px, 19)
        self.assertTrue(p.apply.isEnabled())
        p.apply.click()
        self.assertEqual(len(self.events), 1)
        self.assertFalse(self.stack)
        self.assertFalse(v.begin_mask_tracking())
        e = self.events[0]
        self.assertTrue(v.set_masks((e.after, self.b), revision=8, operation_id=e.operation_id))

    def test_accept_and_reject(self):
        v, p = self.v, self.panel
        p.feather.setValue(21)
        self.assertTrue(v.offer_mask_result(v.begin_mask_tracking(), self.result))
        p.accept.click()
        self.assertFalse(self.events)
        self.assertEqual(len(self.cancels), 1)
        self.assertEqual(len(self.stack), 1)
        e = self.stack[0]
        self.assertEqual(e.context["action"], "tracking")
        self.assertEqual(e.after, self.result)
        self.assertEqual(v.masks(), (self.a, self.b))
        self.assertIsNone(v.mask_proposal())
        self.assertEqual(v._masks.current(), self.result)
        self.assertTrue(v.reject_edit(e.operation_id, "busy"))
        self.assertEqual(v._masks.current(), v.masks())
        self.assertFalse(p.recover.isVisible())
        self.assertIn("busy", p.info.text())
        self.assertTrue(v.offer_mask_result(v.begin_mask_tracking(), self.result))
        self.assertTrue(v.resolve_mask_result(True))
        self.assertTrue(v.set_masks(self.result, revision=8, operation_id=self.stack[-1].operation_id))
        self.assertEqual(v.masks(), self.result)

    def test_stale(self):
        v = self.v
        old = v.begin_mask_tracking()
        new = v.begin_mask_tracking()
        self.assertFalse(v.offer_mask_result(old, self.result))
        self.assertFalse(v.offer_mask_result(new, (self.a,)))
        self.assertFalse(v.offer_mask_result(new, (self.a, replace(self.b, opacity=.4))))
        self.assertFalse(v.offer_mask_result(new, (self.b, self.a)))
        self.assertTrue(v.offer_mask_result(new, self.result))
        v.set_masks((self.a, self.b), revision=8)
        self.assertFalse(v.resolve_mask_result(True))
        self.assertFalse(self.stack)
        handle = v.begin_mask_tracking()
        self.assertTrue(v.request_mask(replace(self.a, feather_px=62)))
        operation = self.events[-1]
        v.set_frame(self.image, frame_id=753)
        self.assertFalse(v.set_masks(self.result, revision=9, operation_id=operation.operation_id))
        self.assertEqual(self.cancels, [operation])
        until(lambda: v.displayed_frame.frame_id == 753)
        self.assertFalse(v.offer_mask_result(handle, self.result))
        self.assertEqual(v.masks(), (self.a, self.b))

    def test_draft_and_refresh(self):
        v, p = self.v, self.panel
        req = v.begin_mask_tracking()
        p.feather.setValue(27)
        path = v.mask_draft()
        self.assertTrue(v.set_masks(v.masks(), revision=7))
        self.assertFalse(v.set_masks(self.result, revision=7))
        self.assertIs(v.mask_draft(), path)
        self.assertTrue(v.offer_mask_result(req, self.result))
        self.assertTrue(v.set_masks((self.a, self.b), revision=7))
        self.assertIs(v.mask_draft(), path)
        self.assertFalse(v.move_mask(self.a.id, 1))
        self.assertFalse(v.commit_mask())
        p.keep.click()
        p.apply.click()
        self.assertEqual(len(self.events), 1)
        v.clear()
        self.assertEqual(self.cancels, self.events)
        self.assertIsNone(v.mask_proposal())
        self.assertFalse(v.set_masks(self.result, revision=8, operation_id=self.events[0].operation_id))
        self.assertEqual(v.masks(), ())

    def test_only_order_command_changes_order(self):
        v = self.v
        b = replace(self.b, locked=False)
        self.assertTrue(v.set_masks((self.a, b), revision=8))
        token = v.begin_mask_tracking()
        self.assertFalse(v.offer_mask_result(token, (b, self.a)))
        self.assertIsNone(v.mask_proposal())
        self.assertTrue(v.offer_mask_result(token, (self.result[0], b)))
        v.set_state("seeking")
        self.assertIsNone(v.mask_proposal())
        self.assertFalse(v.resolve_mask_result(True))
        self.assertEqual(v.masks(), (self.a, b))
        self.assertFalse(self.events)
        self.assertFalse(self.stack)

    def test_layer_order(self):
        v, p = self.v, self.panel
        self.assertFalse(v.move_mask(self.a.id, 1))
        self.assertFalse(p.down.isEnabled())
        b = replace(self.b, locked=False)
        v.set_masks((self.a, b), revision=8)
        self.assertTrue(p.down.isEnabled())
        p.down.click()
        e = self.stack[-1]
        self.assertEqual(e.after, (b, self.a))
        self.assertEqual(e.context["action"], "reorder")
        self.assertEqual(v._masks.current(), e.after)
        self.assertEqual(v.masks(), e.before)
        self.assertTrue(v.set_masks(e.after, revision=9, operation_id=e.operation_id))
        self.assertTrue(p.up.isEnabled())
        self.assertFalse(v.move_mask(b.id, -1))
        self.assertFalse(v.move_mask(b.id, 0))
        self.assertFalse(v.move_mask(b.id, 2))
        v.set_mask_options(read_only=True)
        self.assertFalse(v.move_mask(b.id, 1))
        self.assertFalse(v.begin_mask_tracking())


if __name__ == "__main__":
    unittest.main(verbosity=2)
