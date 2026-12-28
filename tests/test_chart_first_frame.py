# -*- coding: utf-8 -*-
"""首个可交互画面要求正确读数、真实显示和原生尖峰像素。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class FirstFrame(unittest.TestCase):
    def test_consumed(self):
        from tests.perf.run_chart_cold import first_content
        def tick(t,valid=True):
            return {"targets":{"line":{"valid":valid, "submitted":t}}}
        rows = [{"targets":{}},tick(25,False),tick(40),tick(45),tick(66)]
        events = [(15,0),(30,1),(35,2),(51,3),(70,4)]
        self.assertEqual(first_content(events,rows,10,71),(51,3))
        self.assertEqual(first_content(events,rows,55,68),(None,None))
        self.assertEqual(first_content(events,rows,55,72),(70,4))
        self.assertEqual(first_content([],rows,0,100),(None,None))

    def test_pixels(self):
        from PySide6.QtGui import QColor,QImage
        from InstructionX_UIKit.theme import T
        from tests.perf.run_chart_cold import peak_ink
        shot = QImage(200,200,QImage.Format_RGBA8888)
        color = QColor(T("color.primary"))
        shot.fill(QColor(T("color.bg.base")))
        for dpr in (1,1.5,2):
            p = 40,42
            rgb = color.getRgb()[:3]
            self.assertFalse(peak_ink(shot,p,dpr,rgb))
            shot.setPixelColor(int(p[0]*dpr),int(p[1]*dpr),color)
            self.assertEqual(peak_ink(shot,p,dpr,rgb),1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
