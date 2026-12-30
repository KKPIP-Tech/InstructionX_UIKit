# -*- coding: utf-8 -*-
"""声道端口变化、显式增益和批量确认。"""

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
from InstructionX_UIKit.components import ChannelMatrix
from InstructionX_UIKit.media import Channel, GainRange, RoutePorts, RouteMap, EditConflict


def ports():
    roles = ("L", "R", "C", "LFE", "Ls", "Rs", "Lrs", "Rrs")
    a = tuple(Channel(i, key) for i, key in enumerate(roles))
    b = tuple(Channel(i+100, key) for i, key in enumerate(roles[:6]))
    return RoutePorts(1, a, b, GainRange(-60, 12, .5), {(i.id, j.id): "" for i in a for j in b})


ACTUAL = {(n, n+100): 0. for n in range(6)}
REAR = ((6, 104), (7, 105))


class Routes(unittest.TestCase):
    def setUp(self):
        self.v = v = ChannelMatrix()
        self.addCleanup(v.close)
        v.set_ports(ports())
        v.set_routes(ACTUAL, 22)
        self.requested = []
        v.routes_requested.connect(self.requested.append)
        v.resize(810, 460)
        v.show()
        until(lambda: v.viewport().render_stats()["draws"] > 0)

    def test_downmix(self):
        v = self.v
        self.assertTrue(v.edit_routes(REAR, -3))
        self.assertEqual(v.routes(), ACTUAL)
        self.assertEqual(len(v.changes()), 2)
        self.assertTrue(v.apply_routes())
        self.assertFalse(v.apply_routes())
        edit, = self.requested
        self.assertEqual(edit.targets, REAR)
        self.assertEqual(edit.context["layout"], 1)
        routes = dict(ACTUAL) | dict.fromkeys(REAR, -3)
        self.assertTrue(v.set_routes(routes, 23, operation_id=edit.operation_id))
        self.assertEqual(len(v.routes()), 8)
        self.assertEqual(v.routes()[(3, 103)], 0)
        self.assertFalse(v.changes())

    def test_sum_bounds(self):
        v = self.v
        v.edit_routes(REAR, -3)
        info = v.output_summary(104)
        self.assertAlmostEqual(info.factor, 1.708, places=3)
        self.assertAlmostEqual(info.upper_db, 4.65, places=2)
        self.assertIn((6, -3), info.sources)

    def test_unity_restored(self):
        v = self.v
        self.assertTrue(v.toggle_cell(1, 101))
        self.assertIsNone(v.changes()[0].after)
        self.assertEqual(v.routes(), ACTUAL)
        self.assertTrue(v.toggle_cell(1, 101))
        self.assertFalse(v.changes())
        self.assertFalse(v.apply_routes())
        self.assertFalse(self.requested)

    def test_missing_port_and_reassignment(self):
        v, p = self.v, ports()
        v.edit_routes(REAR, -3)
        output = (*p.outputs[:-1], Channel(888, "Rs"))
        v.set_ports(replace(p, outputs=output, version=2, allowed_pairs=[(i.id, j.id) for i in p.inputs for j in output]))
        self.assertEqual(v.conflicts(), {(7, 105): "missing"})
        self.assertFalse(v.apply_routes())
        self.assertFalse(self.requested)
        self.assertEqual(v.routes(), ACTUAL)
        self.assertTrue(v.reassign((7, 105), (7, 888)))
        self.assertTrue(v.apply_routes())
        op, = self.requested
        self.assertTrue(v.reject_routes(op.operation_id, "过期", errors={(7, 888): "端口已改变"}))
        self.assertFalse(v.apply_routes())
        self.assertEqual(len(v.changes()), 2)
        self.assertTrue(v.set_routes(ACTUAL, 23))
        self.assertTrue(v.apply_routes())
        self.assertEqual(len(self.requested), 2)

    def test_blocked_batch(self):
        p, v = ports(), self.v
        v.set_ports(replace(p, version=2, allowed_pairs={**p.allowed_pairs, (7, 105): "保留"}))
        self.assertFalse(v.edit_routes(REAR, -4))
        self.assertFalse(v.changes())
        self.assertEqual(v._pair, (7, 105))
        self.assertIn("保留", v.describe(7, 105))
        v.set_ports(replace(p, version=3, allowed_pairs=None))
        self.assertFalse(v.toggle_cell(0, 100))
        self.assertFalse(v.changes())

    def test_mouse_and_invalid_gain(self):
        v, grid = self.v, self.v.viewport()
        pos = QPoint(grid.left+grid.dx//2, grid.top+grid.dy//2)
        QTest.mouseClick(grid, Qt.LeftButton, pos=pos)
        self.assertIsNone(v.changes()[0].after)
        QTest.mouseDClick(grid, Qt.LeftButton, pos=pos)
        self.assertFalse(v.changes())
        v._gain.selectAll()
        QTest.keyClicks(v._gain, "-300")
        v._gain.editingFinished.emit()
        self.assertTrue(v._invalid)
        self.assertEqual(v._gain.text(), "-300")
        self.assertFalse(v.apply_routes())
        v.revert()
        QTest.mousePress(grid, Qt.LeftButton, pos=pos)
        QTest.mouseRelease(grid, Qt.LeftButton, pos=pos+QPoint(grid.dx, grid.dy))
        self.assertEqual(len(v._selected), 4)
        v._connect.click()
        self.assertEqual(len(v.changes()), 2)
        self.assertEqual(v.routes(), ACTUAL)

    def test_duplicates_and_reorder(self):
        model = RouteMap()
        p = ports()
        model.set_ports(p)
        with self.assertRaises(EditConflict):
            model.replace([((0, 100), 0.), ((0, 100), 1.)])
        v = self.v
        v.focus_cell(6, 104)
        v.set_ports(replace(p, version=2, inputs=p.inputs[::-1]))
        self.assertEqual(v._from.currentData(), 6)
        self.assertIn("Lrs", v.viewport().accessibleDescription())


if __name__ == "__main__":
    unittest.main(verbosity=2)
