# -*- coding: utf-8 -*-
"""验证新旧饼图、图例、转化和层级节点上按实际颜色与原始数据读取。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts.anchors import point

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def move(w, pos):
    APP.sendEvent(w, QMouseEvent(QEvent.MouseMove, pos, pos, Qt.NoButton, Qt.NoButton, Qt.NoModifier))


class Hover(unittest.TestCase):
    def view(self, **option):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(884, 508)
        option["animation"] = False
        w.set_option(option)
        w._layout_all()
        return w

    def test_workshops(self):
        from demo.chart_lab.atlas import classic
        option = classic.pie(0)
        w = self.view(**option)
        r = w.series_renderers[0]
        source = option["series"][0]["data"]
        self.assertEqual(len(r._legend), len(source))
        for i, row in enumerate(source):
            for pos in (point(r, i)["pos"], r._legend[i][0].center()):
                move(w, pos)
                color, title, text = w.tooltip._lines[0]
                self.assertEqual(title, row["name"])
                self.assertEqual(color, w.palette()[i])
                self.assertIn(str(row["value"]), text)
                self.assertIn("%", text)
                self.assertEqual(w.item_at(pos)["sourceIndex"], i)
        move(w, r._hits[0][0].boundingRect().topLeft() - QPointF(950, 950))
        self.assertFalse(w.tooltip.active)

    def test_single_ring(self):
        data = [None, -3, dict(name="甲", value=18)]
        w = self.view(series=[dict(name="总计", type="pie", data=data,
                                  startAngle=207, radius=["30%", "90%"])])
        r = w.series_renderers[0]
        for angle in (0., 87., 191., 279.):
            pos = r._pt(angle, .5*(r._r_in+r._r_out))
            move(w, pos)
            self.assertEqual(w.item_at(pos)["dataIndex"], 2)
            self.assertEqual(w.tooltip._lines[0][1], "甲")
            self.assertIn("100", w.tooltip._lines[0][2])
        move(w, r._center)
        self.assertFalse(w.tooltip.active)

    def test_sorted_and_filtered(self):
        rows = [dict(name="甲",value=20),None,dict(name="乙",value=80)]
        for kind in ("pie", "funnel"):
            w = self.view(series=[dict(name="合计", type=kind, data=rows)])
            r = w.series_renderers[0]
            for i, original in enumerate((0,2) if kind=="pie" else (2,0)):
                anchor = point(r, i)
                pos = anchor["pos"]
                move(w, pos)
                self.assertEqual(w.item_at(pos)["rawValue"], rows[original])
                self.assertEqual(anchor["dataIndex"], original)
                color, name, value = w.tooltip._lines[0]
                self.assertEqual(color, anchor["color"])
                self.assertEqual(name, rows[original]["name"])
                self.assertIn(str(rows[original]["value"]), value)

    def test_branch(self):
        for kind in ("tree", "treemap", "sunburst"):
            data = [dict(name="组", children=[dict(name="子项", value=40)])]
            w = self.view(series=[dict(type=kind, name="合计", data=data)])
            r = w.series_renderers[0]
            pos = point(r, 1)["pos"]
            move(w, pos)
            self.assertEqual(w.tooltip._lines[0][1], "子项")
            self.assertEqual(w.tooltip._lines[0][0], QColor(w.palette()[0]).lighter(115))


if __name__ == "__main__":
    unittest.main(verbosity=2)
