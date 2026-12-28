# -*- coding: utf-8 -*-
"""验证聚类结构、距离顺序、阈值拖动与分组信号。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QTest
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Cases(unittest.TestCase):
    def chart(self, kind, data, *, options=None, **style):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.resize(840, 460)
        v.set_option(dict(animation=False, series=[dict(type=kind, data=data, **style)], **(options or {})))
        v._layout_all()
        self.assertFalse(v.grab().isNull())
        return v

    data = [[0,1,.8],[2,3,2],[4,5,4]]

    def test_threshold(self):
        v = self.chart("dendrogram", self.data, leafOrder=[3,2,0,1], threshold=1.5)
        v.show()
        APP.processEvents()
        r, = v.series_renderers
        self.assertEqual(list(r.groups.values()), [[3],[2],[0,1]])
        events = []
        v.threshold_changed.connect(events.append)
        p = r._plot
        start = QPointF(r._cut_x, p.center().y()).toPoint()
        end = QPointF(p.left()+10, p.center().y()).toPoint()
        QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, start)
        QTest.mouseMove(v, end)
        QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, end)
        self.assertEqual(events[-1]["groups"], [[3,2],[0,1]])
        self.assertIsNone(v._layer_drag)
        self.assertAlmostEqual(events[-1]["threshold"], r.threshold)
        v.set_series_data(0, [*self.data[:2],[4,5,3]])
        v._layout_all()
        self.assertEqual(list(r.groups.values()), [[3,2,0,1]])

    def test_errors(self):
        for malformed in ([[0,1,2],[1,2,3]], [[0,1,2],[2,3,1]], [[0,2,1]]):
            with self.assertRaises(ValueError):
                self.chart("dendrogram", malformed)
        with self.assertRaises(ValueError):
            self.chart("dendrogram", self.data, leafOrder=[1,3,2,0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
