# -*- coding: utf-8 -*-
"""Canvas 路径的原生与逐命令转换对照。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from InstructionX_UIKit.theme import T
import numpy as np
from PySide6.QtGui import QPainterPath,QPainterPathStroker
from InstructionX_UIKit.charts.canvas_paths import path_from_qpainter

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Compare(unittest.TestCase):
    def test_stroke(self):
        class Wrapped(QPainterPath):
            pass
        rng = np.random.default_rng(193)
        s = QPainterPathStroker()
        s.setWidth(1.2)
        s.setCapStyle(Qt.SquareCap)
        s.setDashPattern(Qt.DashLine)
        source = QPainterPath()
        for i,(x,y) in enumerate(rng.uniform(-30.,200.,(52,2))):
            if i%4==0:
                source.moveTo(x,y)
            elif i%4==1:
                source.cubicTo(x-9,y,x+60,y-5,x,y+3)
            else:
                source.lineTo(x,y)
        for p in (source,s.createStroke(source),QPainterPath()):
            for close in (False,True):
                self.assertEqual(path_from_qpainter(p,close),path_from_qpainter(Wrapped(p),close))


if __name__ == "__main__":
    unittest.main(verbosity=2)
