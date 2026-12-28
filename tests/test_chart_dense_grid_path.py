# -*- coding: utf-8 -*-
"""密集竖线在显式预设中合为一条多段路径，并与逐线绘制核对像素。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.styles import grid_color
from unittest.mock import patch
from PySide6.QtGui import QFontMetricsF
from InstructionX_UIKit.charts.canvas_static import _grid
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

    def test_grid(self):
        w = self.view(dict(chartStyle=dict(preset="monitor"), animation=False,
                           xAxis=dict(type="category", data=[str(i) for i in range(2800)]),
                           series=[dict(type="line", showSymbol=False, data=list(range(2800)))]))
        c = w.primary_coord()
        commands = []
        _grid(commands, c)
        paths = [cmd[1] for cmd in commands if cmd[0] == "stroke" and cmd[1].commandsSize() > 2]
        self.assertEqual(len(paths), 1)
        ticks = list(c._category_ticks(QFontMetricsF(c.x_axis.label_font())))
        self.assertEqual(paths[0].commandsSize(), 2 * len(ticks))
        self.assertTrue({t[1] for t in ticks}.issubset({cmd[1] for cmd in commands if cmd[0] == "text"}))
        if APP.platformName() not in ("offscreen", "minimal"):
            w.show()
            QTest.qWait(180)
            image = w.grab().toImage()
            self.assertFalse(image.isNull())
            v = w._viewport
            if v.active_backend() != "canvas-widget":
                self.skipTest("需真实 Canvas 视口")
            def long_paths():
                return [cmd for cmd in v._static_scene.commands
                        if cmd[0] == "stroke" and cmd[1].commandsSize() > 2]
            self.assertEqual(len(long_paths()), 1)
            color = grid_color(c.option)
            with (patch("InstructionX_UIKit.charts.styles.preset", return_value=None),
                  patch("InstructionX_UIKit.charts.styles.grid_color", return_value=color)):
                v._static_scene = None
                v.update()
                QTest.qWait(180)
                reference = w.grab().toImage()
                self.assertEqual(long_paths(), [])
            self.assertEqual(image, reference)
        c.option.pop("chartStyle", None)
        plain = []
        _grid(plain, c)
        self.assertFalse(any(cmd[0] == "stroke" and cmd[1].commandsSize() > 2 for cmd in plain))


if __name__ == "__main__":
    unittest.main(verbosity=2)
