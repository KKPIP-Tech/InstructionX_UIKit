# -*- coding: utf-8 -*-
"""预览与代码复用同一组逐图选项。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from demo.chart_lab.atlas.window import AtlasWindow
from demo.chart_lab.atlas.variants import VARIANTS,variant
from demo.chart_lab.atlas.sources import source
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Variants(unittest.TestCase):
    def test_choices(self):
        self.assertEqual(len(VARIANTS),21)
        w = AtlasWindow("line")
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.addCleanup(w.close)
        w.resize(806,687)
        w.show()
        for key,choices in VARIANTS.items():
            w.select(key)
            APP.processEvents()
            view = w.player.widget
            self.assertTrue(w.variant.isVisible())
            self.assertEqual(w.variant.count(),len(choices))
            for i in range(1,len(choices)):
                with self.subTest(key=key,choice=i):
                    before = view.data_status()["revisions"].copy()
                    w.variant.setCurrentIndex(i)
                    APP.processEvents()
                    self.assertEqual(view.data_status()["revisions"],before)
                    self.assertIs(view,w.player.widget)
                    self.assertFalse(view.export_image().isNull())
                    self.assertTrue(w.player.play(1/60))
                    self.assertTrue(w.player.advance(local=True,steps=6))
                    target,patch = variant(key,i)
                    actual = view.option()["series"][target]
                    ns = dict(__name__="preview")
                    code = source(w.entry,choice=i)
                    self.assertNotIn("demo.",code)
                    exec(code,ns)
                    copy = ns["chart"]
                    try:
                        for k in patch:
                            self.assertEqual(actual[k],copy.option()["series"][target][k])
                    finally:
                        copy.close()
                        copy.deleteLater()
            w._reset()
            self.assertEqual(w.variant.currentIndex(),0)
        w.select("surface3D")
        self.assertTrue(w.variant.isHidden())
        self.assertTrue(w.plane.isVisible())
        w.select("bode")
        self.assertTrue(w.variant.isHidden())
        self.assertTrue(w.plane.isHidden())

    def test_code_page(self):
        w = AtlasWindow("graph")
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.addCleanup(w.close)
        w.show()
        w.variant.setCurrentIndex(1)
        w.tab.set_current(2,animate=False)
        self.assertIn("'layout': 'force'",w._code)
        with self.assertRaises(ValueError):
            source("surface3D",choice=1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
