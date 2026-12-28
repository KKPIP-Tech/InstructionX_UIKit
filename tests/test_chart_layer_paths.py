# -*- coding: utf-8 -*-
"""Canvas 内置路径转换对照逐命令路径。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor,QPainterPath
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Conversion(unittest.TestCase):
    def test_path(self):
        from InstructionX_UIKit.theme import T
        from InstructionX_UIKit.charts.primitives import Geometry
        from InstructionX_UIKit.charts.canvas_paths import path_from_qpainter
        geom = Geometry(QRectF(0,0,100,100))
        p = QPainterPath()
        p.moveTo(.25,.875)
        p.cubicTo(5.5,9.,11.5,2.,46.9,11.8)
        p.lineTo(30.,7.)
        p.closeSubpath()
        p.addEllipse(QRectF(22.,41.,21.,11.))
        p.moveTo(80.,90.)
        p.lineTo(77.25,90.)
        color = QColor(T("color.primary"))
        geom.shape(p,color,color)
        a = path_from_qpainter(p)
        _,fill,stroke = geom.canvas().commands
        for b in (stroke[1],fill[1]):
            self.assertEqual(a.commandsSize(),b.commandsSize())
            self.assertEqual(a.commandsDataSize(),b.commandsDataSize())
            for i in range(a.commandsSize()):
                self.assertEqual(a.positionAt(i),b.positionAt(i))


if __name__ == "__main__":
    unittest.main(verbosity=2)
