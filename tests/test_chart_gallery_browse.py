# -*- coding: utf-8 -*-
"""图表手册首屏可直接浏览全部条目，不新增驻留绘图窗口。"""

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
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Browser(unittest.TestCase):
    def setUp(self):
        self.host=w=MainWindow()
        w.resize(1320,810)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.show()
        w.navigate("charts")
        QTest.qWait(66)
        self.page=w._stack._current
        self.g=self.page.gallery
        self.addCleanup(self.shutdown)

    def shutdown(self):
        self.host.close()
        delete(self.host)
        APP.sendPostedEvents(None,QEvent.DeferredDelete)
        ThemeManager.instance().set_mode("light")

    def test_categories_pages(self):
        g=self.g
        self.assertEqual(g.matches,ORDER)
        self.assertIn("120",g.count.text())
        self.assertIn("参数演示",self.page.article.chooser.choices.itemText(0))
        self.assertEqual(len(self.page.findChildren(ch.ChartWidget)),28)
        self.assertEqual(len(self.page.findChildren(ChartDemoCard)),27)
        self.assertTrue(g.tiles[0].isVisible())
        paths=[]
        for topic in TOPICS:
            g.buttons[topic.key].click()
            self.assertTrue(g.buttons[topic.key].isChecked())
            self.assertEqual(g.matches,topic.entries)
            self.assertEqual(g.pages.current(),1)
            for i in range(g.pages.page_count()):
                if i:
                    g.next.click()
                APP.processEvents()
                paths += [tile.entry for tile in g.tiles if tile.isVisible()]
        self.assertCountEqual(paths,ENTRIES)
        g.clear()
        for i in range(1,11):
            g.pages.set_current(i)
            self.assertEqual(g.tiles[0].entry,ORDER[(i-1)*12])
        g.previous.click()
        self.assertEqual(g.pages.current(),9)
        g.search.setText("完全无效的编号")
        self.assertTrue(g.empty.isVisible())
        self.assertFalse(g.wall.isVisible())
        g.reset.click()
        self.assertTrue(g.wall.isVisible())
        g.search.setText("置信区间")
        self.assertEqual(g.tiles[0].entry.key,"rangeArea")
        self.assertEqual(len(self.page.findChildren(ch.ChartWidget)),28)

    def test_adapt(self):
        g=self.g
        for mode,width in (("light",1080),("dark",1360),("light",1920),("dark",1140)):
            ThemeManager.instance().set_mode(mode)
            self.host.resize(width,738)
            QTest.qWait(60)
            self.assertEqual(self.page.horizontalScrollBar().maximum(),0)
            self.assertTrue(all(t.rect().width()>=200 for t in g.tiles))
            self.assertTrue(all(g.wall.rect().contains(t.geometry()) for t in g.tiles))
            for button in g.buttons.values():
                self.assertTrue(button.isVisible())
                self.assertTrue(button.parent().rect().contains(button.geometry()))
            self.assertFalse(g.grab().isNull())
        g.scenes.click()
        self.assertGreaterEqual(self.page.findChild(Launchers).mapTo(self.page.viewport(),QPoint()).y(),0)
        g.parameters.click()
        y=self.page.article.chooser.mapTo(self.page.viewport(),QPoint()).y()
        self.assertTrue(0<=y<50,y)


if __name__ == "__main__":
    unittest.main(verbosity=2)
