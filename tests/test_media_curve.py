# -*- coding: utf-8 -*-
"""关键点精确计算、时域和曲线手势。"""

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
from InstructionX_UIKit.components import KeyframeEditor
from InstructionX_UIKit.media import ClipParameter, KeyCurve, Keyframe, EditConflict

PARAM = ClipParameter("clip.opacity", "不透明度", 0, 100, 1, "%", animatable=True)


def make_curve():
    return KeyCurve("v1", PARAM, (Keyframe("a", 0, 20), Keyframe("b", 60, 80)))


class Curves(unittest.TestCase):
    def test_step_and_linear(self):
        curve = make_curve()
        self.assertEqual(curve.sample(30), 50)
        held = curve.update("a", interpolation="hold")
        self.assertEqual(held.sample(30), 20)
        self.assertEqual(held.sample(60), 80)
        self.assertIs(held.insert(60)[0], held)
        self.assertEqual(held.remove(("a", "b")).sample(8), 20)

    def test_inverse_and_split(self):
        c = KeyCurve("v1", PARAM, (Keyframe("a", 0, 0, "bezier", outgoing=(0, 1)),
                                  Keyframe("b", 8, 1, incoming=(-8, 0))))
        self.assertAlmostEqual(c.sample(1), .875)
        after, key = c.insert(1)
        self.assertEqual(key, after.keys[1].id)
        for i in range(257):
            self.assertAlmostEqual(after.sample(i/32), c.sample(i/32), places=10)
        with self.assertRaises(EditConflict):
            c.tangent("a", "outgoing", 9, 0)
        linked = after.tangent(key, "outgoing", 1, .5)
        a, b = linked.keys[1].incoming
        self.assertAlmostEqual(b, .5*a)

    def test_atomic_move(self):
        c = KeyCurve("v1", PARAM, tuple(Keyframe(str(i), i, i) for i in (20, 40, 60)))
        for dx, dv in ((20, 0), (44, 0), (0, 61)):
            with self.assertRaises(EditConflict):
                c.move(("20", "40"), dx, dv)
        self.assertEqual([k.frame for k in c.keys], [20, 40, 60])
        self.assertEqual([k.frame for k in c.move(("20", "40"), 10, 2).keys], [30, 50, 60])
        with self.assertRaises(EditConflict):
            replace(c, parameter=replace(PARAM, read_only=True)).insert(30)

    def test_domain(self):
        c = replace(make_curve(), time_domain="clip", origin=240)
        self.assertEqual(c.project_at(45), 285)
        c = replace(c, origin=420)
        self.assertEqual(c.project_at(45), 465)
        self.assertEqual(c.sample(c.local_at(465)), 65)
        c = replace(c, time_domain="source", source_in=90, speed=-2)
        self.assertEqual(c.project_at(30), 450)
        self.assertEqual(c.local_at(450), 30)

    def test_mouse_and_receipt(self):
        w = KeyframeEditor()
        self.addCleanup(w.close)
        w.resize(912, 470)
        w.set_curves([make_curve()], revision=5)
        w.set_window(-10, 80)
        w.set_domain(0, 100)
        w.set_position(30)
        self.assertIn("50%", w._status.text())
        w.show()
        QTest.qWait(80)
        v = w.viewport()
        w.grab()
        APP.processEvents()
        events, selected = [], []
        w.keys_requested.connect(events.append)
        w.active_key_changed.connect(lambda ids, *args: selected.append(ids))
        start = v.xy(0, 20).toPoint()
        end = v.xy(15, 30).toPoint()
        QTest.mouseClick(v, Qt.LeftButton, pos=start)
        self.assertEqual(selected, [("a",)])
        self.assertFalse(events)
        QTest.mousePress(v, Qt.LeftButton, pos=start)
        QTest.mouseMove(v, end)
        QTest.mouseRelease(v, Qt.LeftButton, pos=end)
        self.assertEqual(len(events), 1)
        e = events[0]
        self.assertEqual(e.after.keys[0].frame, 15)
        self.assertFalse(w.set_curves([e.after], revision=6, operation_id="other"))
        self.assertEqual(w.curve(), make_curve())
        self.assertTrue(w.set_curves([e.after], revision=6, operation_id=e.operation_id))
        self.assertTrue(w.insert_key(24))
        self.assertTrue(w.reject_edit(events[-1].operation_id, "取消"))
        self.assertEqual(w.curve(), e.after)
        w.set_window(20, 90)
        self.assertEqual(w.curve().sample(45), e.after.sample(45))
        w.set_curves([], revision=7)
        self.assertIsNone(w.curve())



if __name__ == "__main__":
    unittest.main(verbosity=2)
