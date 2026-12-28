# -*- coding: utf-8 -*-
"""复杂图表窗口的变化范围、屏幕密度和像素覆盖。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import QRect
from tests.perf.chart_windows import CASES, operation, placement, check_frames

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class WindowChecks(unittest.TestCase):
    def test_fixed_sides(self):
        home = QRect(0,0,2560,1440)
        other = QRect(-1440,0,1152,2048)
        for case in CASES:
            self.assertEqual(operation("A03_"+case.replace("-","_")),case)
            a,_ = placement(case,0,home,other)
            b,maxed = placement(case,2,home,other)
            if case=="maximize":
                self.assertTrue(placement(case,.5,home,other)[1])
                self.assertFalse(maxed)
            elif case=="cross":
                self.assertTrue(home.contains(a))
                self.assertTrue(other.contains(b))
            elif case=="move":
                self.assertEqual(a.size(),b.size())
                self.assertNotEqual(a,b)
            else:
                self.assertEqual(a,home)
                for side in ("left","right","top","bottom"):
                    self.assertEqual(getattr(a,side)()!=getattr(b,side)(),side in case)
        with self.assertRaises(ValueError):
            operation("move")

    def test_screen_changes(self):
        a = dict(visible=True,pixels=(120,90),expected=(120,90),screen="a",dpr=1.5,
                 rect=(0,0,300,250),maximized=False)
        b = dict(a,screen="b",dpr=1.25,rect=(-800,0,300,250))
        check = lambda other:check_frames([a,other],"cross",["a","b"])
        self.assertFalse(check(b))
        for wrong in (dict(visible=False),dict(screen="a"),dict(dpr=1.5),dict(pixels=(120,86))):
            self.assertTrue(check(dict(b,**wrong)))
        self.assertTrue(check_frames([a,b],"maximize",["a"]))
        self.assertFalse(check_frames([a,dict(b,maximized=True)],"maximize",["a"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
