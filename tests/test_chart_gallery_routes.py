# -*- coding: utf-8 -*-
"""从高级组件、全局检索和独立窗口打开同一用途分类。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt, QEvent, QPoint
from PySide6.QtTest import QTest
from shiboken6 import delete, isValid
from demo.main_window import MainWindow
from demo.chart_lab.atlas.browse import TOPICS, ORDER
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.pages.charts import ChartDemoCard
from demo.chart_lab.window import Launchers
from demo.manual.overview import _TopicRow
from demo.manual.search import find_symbols, normalized
from demo.chart_lab.atlas.window import AtlasWindow
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Categories(unittest.TestCase):
    def setUp(self):
        self.host=w=MainWindow()
        w.resize(1320,810)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.show()
        w.navigate("charts")
        QTest.qWait(66)
        self.page=w._stack._current
        self.g=self.page.gallery.directory
        self.addCleanup(self.shutdown)

    def shutdown(self):
        self.host.close()
        delete(self.host)
        APP.sendPostedEvents(None,QEvent.DeferredDelete)
        ThemeManager.instance().set_mode("light")

    def test_overview(self):
        w=self.host
        w.navigate("group/advanced#examples/charts")
        QTest.qWait(60)
        self.assertTrue(w._outline._anchors[w._outline._line][0].endswith("（120）"))
        rows={x.target:x for x in w._stack._current.findChildren(_TopicRow)
              if x.target.startswith("charts#category/")}
        self.assertEqual(len(rows),12)
        for topic in TOPICS:
            rows["charts#category/"+topic.key].click()
            APP.processEvents()
            self.assertEqual(self.g.matches,topic.entries)
            self.assertTrue(self.g.isVisible())
            self.assertTrue(self.page.article.charts.isVisible())
            self.assertEqual(self.page.article.charts.panel.entry, topic.entries[0])
            hit = find_symbols(normalized("图鉴"+topic.title))["charts"]
            self.assertEqual(hit.location,"category/"+topic.key)
            w.back()
            APP.processEvents()
        self.assertFalse(self.page.article.locate("category/unknown"))

    def test_search(self):
        atlas=AtlasWindow(parent=self.page)
        atlas.setAttribute(Qt.WA_ShowWithoutActivating)
        atlas.show()
        APP.processEvents()
        for i,topic in enumerate(TOPICS,3):
            atlas.filter.setCurrentIndex(i)
            self.assertEqual(atlas.filter.currentText(),topic.title)
            self.assertEqual(atlas.count.text(),f"{len(topic.numbers)} / 120")
            self.assertCountEqual([k+1 for k in range(atlas.listing.count())
                                   if not atlas.listing.item(k).isHidden()],topic.numbers)
        atlas.filter.setCurrentIndex(0)
        atlas.search.setText("蜡烛")
        QTest.keyClick(atlas.search,Qt.Key_Return)
        self.assertEqual(atlas.entry.key,"candlestick")
        atlas.search.setText("line")
        QTest.keyClick(atlas.search,Qt.Key_Return)
        self.assertEqual(atlas.entry.key,"line")
        atlas.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
