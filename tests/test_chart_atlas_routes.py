# -*- coding: utf-8 -*-
"""图表手册旧卡和图鉴入口独立可达"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt,QEvent
from demo.main_window import MainWindow
from demo.manual.search import normalized,find_symbols
from demo.manual.showcase import examples
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.window import Launchers
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Routes(unittest.TestCase):
    def test_legacy_and_atlas(self):
        for entry in examples("charts"):
            hit=find_symbols(normalized("charts."+entry.name))["charts"]
            self.assertEqual(hit.location,"example/"+entry.name)
        for e in ENTRIES:
            for name in (e.key, e.title, f"{e.number:03d}"):
                hit=find_symbols(normalized("图鉴"+name))["charts"]
                self.assertEqual(hit.location,"atlas/"+e.key)

    def test_open(self):
        w=MainWindow()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(1160,740)
        w.show()
        w.navigate("charts")
        APP.processEvents()
        page=w._stack._current
        launcher=page.findChild(Launchers)
        self.assertIsNotNone(launcher)
        self.assertIsNone(launcher.atlas)
        self.assertEqual(len(page.findChildren(ch.ChartWidget)), 1)
        reader = page.article.charts
        self.assertTrue(reader.panel.isVisible())
        reader.expand.click()
        atlas = launcher.atlas
        self.assertEqual(atlas.entry.key, "line")
        self.assertTrue(page.article.locate("atlas/surface3D"))
        self.assertIs(atlas, launcher.atlas)
        self.assertEqual(reader.panel.entry.key, "surface3D")
        self.assertEqual(atlas.entry.key, "line")
        reader.expand.click()
        self.assertEqual(atlas.entry.key, "surface3D")
        self.assertFalse(page.article.locate("atlas/不存在"))
        atlas.close()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertIsNone(launcher.atlas)
        self.assertTrue(reader.panel.isVisible())
        self.assertEqual(len(page.findChildren(ch.ChartWidget)), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
