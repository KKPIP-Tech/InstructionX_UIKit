# -*- coding: utf-8 -*-
"""蒙版数字检查器与画布共用操作标识。验证多字段草稿、切线、回执恢复和只读。"""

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


class Panel(unittest.TestCase):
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

    def type(self, f, value):
        f.setFocus()
        f.selectAll()
        QTest.keyClicks(f, value)
        QTest.keyClick(f, Qt.Key_Return)
        APP.processEvents()

    def test_numeric_changes_single_commit(self):
        p, v = self.panel, self.v
        self.assertTrue(p.isVisible())
        self.assertTrue(v._probe.isHidden())
        self.assertEqual(p.paths.currentText(), "A")
        p.feather.setValue(26)
        self.type(p.values["expand_px"], "-4.2")
        self.type(p.values["opacity"], "58.5")
        p.invert.click()
        p.combine.set_current(1, animate=False)
        self.assertFalse(self.events)
        self.assertEqual(v.masks(), (self.a, self.b))
        self.assertEqual(v.mask_draft(), replace(self.a, feather_px=26, expand_px=-4.2, opacity=.585,
                                                inverted=True, combine="subtract"))
        before = v._masks.session.draft
        self.assertTrue(p.apply.isEnabled())
        p.apply.click()
        self.assertEqual(len(self.events), 1)
        self.assertFalse(p.apply.isEnabled())
        self.assertEqual(before.operation_id, self.events[0].operation_id)
        self.assertTrue(v.reject_edit(before.operation_id, "locked"))
        self.assertTrue(p.recover.isVisible())
        self.assertIn("locked", p.info.text())
        self.assertIsNone(v.mask_draft())
        p.recover.click()
        self.assertEqual(v.mask_draft(), before.after)
        p.apply.click()
        self.assertEqual(len(self.events), 2)
        cmd = self.events[-1]
        self.assertNotEqual(cmd.operation_id, before.operation_id)
        self.assertTrue(v.set_masks((cmd.after, self.b), revision=8, operation_id=cmd.operation_id))
        self.assertFalse(v.set_masks((self.a,), revision=9, operation_id=before.operation_id))
        self.assertFalse(p.apply.isEnabled())
        self.assertEqual(p.feather.value(), 26)

    def test_nodes_and_units(self):
        v, p = self.v, self.panel
        p.tabs.set_current(1, animate=False)
        p.nodes.activated.emit(2)
        self.assertEqual(v._masks.node, self.a.nodes[2].id)
        self.type(p.coords[0], "640")
        self.type(p.coords[1], "360")
        self.assertEqual(v.mask_draft().nodes[2].point, (640, 360))
        self.type(p.coords[2], "21")
        self.assertEqual(v.mask_draft().nodes[2].outgoing[0], -21)
        p.link.click()
        self.type(p.coords[4], "19")
        self.assertEqual(v.mask_draft().nodes[2].incoming[0], 21)
        p.corner.click()
        self.assertEqual(v.mask_draft().nodes[2].outgoing, (0, 0))
        p.insert.click()
        self.assertEqual(len(v.mask_draft().nodes), 5)
        self.assertEqual(p.nodes.currentIndex(), 3)
        self.assertEqual(p.nodes.count(), 5)
        v.set_view(zoom=1.1)
        until(v._ready)
        self.assertEqual(len(v.mask_draft().nodes), 5)
        set_language("en")
        self.assertIn("Node", p.nodes.currentText())
        self.assertTrue(all(f.accessibleName() for f in p.coords))
        p.apply.click()
        self.assertEqual(len(self.events), 1)
        self.assertEqual(self.events[0].context["node_id"], self.events[0].after.nodes[3].id)

    def test_invalid_and_protected(self):
        v, p = self.v, self.panel
        p.tabs.set_current(1, animate=False)
        self.type(p.coords[0], "-1")
        self.assertFalse(p.apply.isEnabled())
        self.assertTrue(p.info.text())
        self.type(p.coords[0], "5")
        self.assertTrue(p.apply.isEnabled())
        p.cancel.click()
        self.assertFalse(v.mask_draft())
        p.paths.activated.emit(1)
        self.assertFalse(p.apply.isEnabled())
        self.assertFalse(p.corner.isEnabled())
        self.assertFalse(p.coords[0].isEnabled())
        v.set_mask_options(read_only=True)
        p.paths.activated.emit(0)
        self.assertFalse(p.feather.isEnabled())
        self.assertTrue(p.nodes.isEnabled())
        v.set_mask_options(visible=False)
        self.assertFalse(p.isVisible())
        self.assertFalse(self.events)

    def test_clear_and_wait(self):
        v, p = self.v, self.panel
        p.feather.setValue(12)
        v.set_state("seeking")
        self.assertIsNone(v.mask_draft())
        self.assertFalse(p.feather.isEnabled())
        self.assertFalse(p.apply.isEnabled())
        v.set_state("ready")
        until(lambda: p.feather.isEnabled())
        v.clear()
        self.assertFalse(p.feather.isEnabled())
        self.assertFalse(p.nodes.isEnabled())
        self.assertEqual(p.paths.count(), 0)
        self.assertFalse(self.events)

    def test_switch_and_capture(self):
        v, p = self.v, self.panel
        path = MediaMask.shape("rectangle", (111.237582, 40.123456), (401, 205), label="P")
        v.set_masks((path,), revision=9)
        p.tabs.set_current(1, animate=False)
        self.type(p.coords[1], "57.55")
        self.assertEqual(v.mask_draft().nodes[0].point, (111.237582, 57.55))
        set_language("en")
        self.assertEqual(p.tabs.current(), 1)
        self.assertTrue(p.apply.isEnabled())
        p.cancel.click()
        self.assertFalse(v.mask_draft())
        self.assertEqual(float(p.coords[1].text()), 40.123456)
        APP.processEvents()
        p.v.layout().activate()
        until(v._ready)
        pos = QPoint(*map(round, v._shown.project(*path.nodes[0].point)))
        QTest.mousePress(v.viewport(), Qt.LeftButton, pos=pos)
        v._masks.move(pos + QPoint(29, 34))
        until(lambda: p.apply.isEnabled())
        APP.sendEvent(v.viewport(), QEvent(QEvent.UngrabMouse))
        QTest.mouseRelease(v.viewport(), Qt.LeftButton, pos=pos)
        self.assertFalse(v.mask_draft())
        self.assertFalse(p.apply.isEnabled())
        self.assertEqual(float(p.coords[1].text()), 40.123456)
        self.assertFalse(self.events)

    def test_cancel_on_frame_and_revision(self):
        v, p = self.v, self.panel
        p.feather.setValue(20)
        self.assertTrue(v.mask_draft())
        v.set_frame(self.image, frame_id=753)
        until(lambda: v.displayed_frame.frame_id == 753)
        self.assertFalse(v.mask_draft())
        self.assertEqual(p.feather.value(), 0)
        p.feather.setValue(19)
        v.set_masks((self.a, self.b), revision=8)
        self.assertFalse(p.apply.isEnabled())
        self.assertFalse(v.mask_draft())
        self.assertFalse(self.events)
        v.set_controls(True, inspector=False)
        self.assertFalse(p.isVisible())
        v.set_tool("pick")
        v.set_controls()
        self.assertTrue(v._probe.isVisible())


if __name__ == "__main__":
    unittest.main(verbosity=2)
