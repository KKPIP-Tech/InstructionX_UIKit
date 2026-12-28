# -*- coding: utf-8 -*-
"""路由受理、批量编辑与预览通知不允许携带旧手势或旧端口。"""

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
from InstructionX_UIKit.components import ChannelMatrix
from InstructionX_UIKit.media import Channel, GainRange, RoutePorts
from _media_wait import until


class MatrixEditing(unittest.TestCase):
    def setUp(self):
        self.v = v = ChannelMatrix()
        self.addCleanup(self.dispose)
        inputs = (Channel(2, "L"), Channel(4, "R"))
        outputs = (Channel(6, "X"), Channel(7, "Y"))
        self.ports = RoutePorts(1, inputs, outputs, GainRange(-48., 12., .5),
                                {(i.id, j.id): "" for i in inputs for j in outputs})
        self.actual = {(2, 6): 0., (4, 7): 0.}
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.set_ports(self.ports)
        v.set_routes(self.actual, 7)
        v.resize(780, 470)
        v.show()
        self.previews = []
        v.route_previewed.connect(lambda pairs, db: self.previews.append((pairs, db)))
        self.grid = g = v.viewport()
        self.hit = QPoint(g.left+g.dx//2, g.top+g.dy//2)
        QTest.qWait(30)

    def dispose(self):
        self.v.close()
        self.v.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_new_routes_in_focus_callback(self):
        v = self.v
        v.cell_focused.connect(lambda i, j: v.set_routes({(i, j): -1.}, 8))
        QTest.mouseClick(self.grid, Qt.LeftButton, pos=self.hit)
        self.assertFalse(v.changes())
        self.assertEqual(v.routes(), {(2, 6): -1.})

    def test_ports_removed_in_focus_callback(self):
        v = self.v
        v.cell_focused.connect(lambda i, j: v.set_ports(RoutePorts(2, (), ())))
        self.assertTrue(v.focus_cell(4, 7))
        self.assertIsNone(v._pair)
        self.assertFalse(v.viewport().accessibleDescription())
        self.assertFalse(v.changes())

    def test_inputs_changed_during_gain_drag(self):
        v = self.v
        s = v._slider
        s.setSliderDown(True)
        s.setSliderPosition(86)
        v.set_ports(replace(self.ports, version=2, inputs=(self.ports.inputs[1],), allowed_pairs={(4, 6): ""}))
        self.assertFalse(s.isSliderDown())
        self.assertEqual(v._from.currentData(), 4)
        self.assertEqual(v._to.currentData(), 6)
        self.assertEqual([c.pair for c in v.changes()], [(2, 6)])
        self.assertEqual(v.conflicts(), {(2, 6): "missing"})
        self.assertFalse(v.apply_routes())

    def test_release_after_revert(self):
        v = self.v
        QTest.mousePress(self.grid, Qt.LeftButton, pos=self.hit)
        v.revert()
        QTest.mouseRelease(self.grid, Qt.LeftButton, pos=self.hit)
        self.assertFalse(v.changes())

    def test_newer_version_between_press_and_release(self):
        v = self.v
        QTest.mousePress(self.grid, Qt.LeftButton, pos=self.hit)
        replacement = {(2, 6): -4.}
        self.assertTrue(v.set_routes(replacement, 8))
        QTest.mouseRelease(self.grid, Qt.LeftButton, pos=self.hit)
        self.assertEqual(v.routes(), replacement)
        self.assertFalse(v.changes())

    def test_edit_replaces_queued_gain(self):
        self.v._slider.setValue(86)
        self.assertTrue(self.v.edit_routes(((2, 6),), -2))
        QTest.qWait(55)
        self.assertFalse(self.previews)
        self.assertEqual(self.v.changes()[0].after, -2.)

    def test_unrelated_edit_keeps_preview(self):
        self.v._slider.setValue(86)
        self.v.edit_routes(((4, 7),), -1.)
        until(lambda: len(self.previews) == 1)
        self.assertEqual(self.previews, [(((2, 6),), -5.)])

    def test_callback_reentry(self):
        def feedback(pairs, db):
            if db == -5.:
                self.v._slider.setValue(84)
        self.v.route_previewed.connect(feedback)
        self.v._slider.setValue(86)
        until(lambda: len(self.previews) >= 1)
        QTest.qWait(75)
        self.assertEqual(self.previews, [(((2, 6),), -5.), (((2, 6),), -6.)])

    def test_batch_conflict_keeps_draft(self):
        v = self.v
        self.assertTrue(v.edit_routes(((4, 7),), -2))
        v.set_ports(replace(self.ports, version=2, offline_outputs=(7,)))
        self.assertTrue(v.select_box((2, 7), (4, 6)))
        before = v.changes()
        v._slider.setValue(82)
        self.assertEqual(v.changes(), before)
        self.assertEqual(v._pair, (2, 7))
        self.assertFalse(self.previews)
        self.assertFalse(v.apply_routes())

    def test_typed_edit_survives_same_version(self):
        v = self.v
        v._gain.setFocus()
        v._gain.selectAll()
        QTest.keyClicks(v._gain, "-5.")
        self.assertTrue(v._gain.isModified())
        v.set_routes(self.actual, 7)
        self.assertEqual(v._gain.text(), "-5.")
        QTest.keyClicks(v._gain, "5")
        v._gain.editingFinished.emit()
        self.assertEqual(v.changes()[0].after, -5.5)
        self.assertEqual(v.routes(), self.actual)

    def test_duplicate_keeps_rejection(self):
        v = self.v
        v.edit_routes(((2, 6),), -5.)
        self.assertTrue(v.apply_routes())
        op = v._session.pending.operation_id
        self.assertTrue(v.reject_routes(op, "设备拒绝", errors={(2, 6): "设备占用"}))
        self.assertTrue(v.set_routes(self.actual, 7))
        self.assertFalse(v.apply_routes())
        self.assertEqual(v.conflicts(), {(2, 6): "设备占用"})
        self.assertTrue(v.set_routes(self.actual, 8))
        self.assertTrue(v.apply_routes())

    def test_queued_preview_stops_on_new_layout(self):
        v = self.v
        v._slider.setValue(86)
        v.set_ports(replace(self.ports, version=2, inputs=self.ports.inputs[::-1]))
        QTest.qWait(50)
        self.assertFalse(self.previews)
        self.assertIsNone(v._preview)
        self.assertEqual(v._from.currentData(), 2)
        self.assertEqual(v._gain.text(), "-5 dB")

    def test_disabled_drag_on_view_switch(self):
        v = self.v
        QTest.mousePress(self.grid, Qt.LeftButton, pos=self.hit)
        v.on_ui_deactivated()
        QTest.mouseRelease(self.grid, Qt.LeftButton, pos=self.hit)
        self.assertFalse(v.changes())


if __name__ == "__main__":
    unittest.main(verbosity=2)
