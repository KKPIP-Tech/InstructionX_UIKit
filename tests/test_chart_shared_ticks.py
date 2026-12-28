# -*- coding: utf-8 -*-
"""共轴面板使用相同排版时复用文字宽度，字体和主题变化时重测。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetricsF


class Counter(QFontMetricsF):
    count = 0

    def horizontalAdvance(self, text):
        self.count += 1
        return super().horizontalAdvance(text)

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Styled(unittest.TestCase):
    def view(self,opt):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(760,436)
        w.set_option(opt)
        w._layout_all()
        return w

    def test_distinct_fonts(self):
        w = self.view(dict(animation=False,xAxis=dict(type="category",data=list(range(2000))),
                           series=[dict(type="line", data=list(range(2000)))]))
        c = w.primary_coord()
        a, b = c.x_axis.label_font(), c.x_axis.label_font()
        first, second = Counter(a), Counter(b)
        self.assertEqual(list(c._category_ticks(first, a)), list(c._category_ticks(second, b)))
        self.assertGreater(first.count, 0)
        self.assertEqual(second.count, 0)
        b.setPixelSize(28)
        other = Counter(b)
        list(c._category_ticks(other, b))
        self.assertGreater(other.count, 0)

    def test_shared_x(self):
        labels = [f"{i} 号" for i in range(2000)]
        w = self.view(dict(animation=False, grid=[{}, {}],
                           xAxis=dict(type="category", data=labels),
                           yAxis=[dict(gridIndex=i) for i in range(2)],
                           series=[dict(type="line", data=list(range(len(labels))),
                                        gridIndex=i, yAxisIndex=i) for i in range(2)]))
        c, d = w._coords[:2]
        axis = c.x_axis
        self.assertIs(axis, d.x_axis)
        font = axis.label_font()
        fm = Counter(font)
        first = list(c._category_ticks(fm))
        count = fm.count
        self.assertGreater(count, 2)
        self.assertEqual(first, list(d._category_ticks(fm)))
        self.assertEqual(count, fm.count)
        axis.categories[0] = "更长的首个类目名称"
        self.assertEqual(list(c._category_ticks(fm))[0][1], axis.categories[0])
        self.assertGreater(fm.count, count)
        widths = axis._tick_widths[2]
        measure = d._measure_ticks(fm)
        for i in range(3500):
            measure(str(i))
        measure("宽"*300)
        self.assertLessEqual(len(widths), 1024)
        self.assertNotIn("宽"*300, widths)
        font.setPixelSize(31)
        other = Counter(font)
        list(c._category_ticks(other))
        self.assertIsNot(widths, axis._tick_widths[2])
        self.assertGreater(other.count, 0)
        w._on_theme_changed(None)
        self.assertIsNone(axis._tick_widths)


if __name__ == "__main__":
    unittest.main(verbosity=2)
