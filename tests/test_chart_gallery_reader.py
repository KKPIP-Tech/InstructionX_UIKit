# -*- coding: utf-8 -*-
"""页内图鉴详情、类别检索、前后导航及单实例释放。"""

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


class ReaderTest(unittest.TestCase):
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

    def test_return(self):
        g=self.g
        self.host.navigate("charts#category/finance")
        g.search.setText("蜡烛")
        QTest.keyClick(g.search, Qt.Key_Return)
        r=self.page.article.charts
        APP.processEvents()
        self.assertTrue(g.isVisible())
        self.assertEqual(self.host._location,"atlas/candlestick")
        self.assertIsNone(r.launcher.atlas)
        self.assertTrue(r.panel.isVisible())
        self.assertFalse(r.panel.isWindow())
        self.assertIn("1 / 2",r.position.text())
        self.assertFalse(r.previous.isEnabled())
        old=r.panel.player.widget
        r.next.click()
        APP.sendPostedEvents(None,QEvent.DeferredDelete)
        self.assertEqual(r.panel.entry.key,"priceVolume")
        self.assertFalse(isValid(old))
        self.assertFalse(r.next.isEnabled())
        r.panel.play.click()
        self.assertTrue(r.panel.clock.isActive())
        r.panel.tab.set_current(2,False)
        self.assertIn("app.exec",r.panel._code)
        self.assertFalse(r.panel.clock.isActive())
        r.panel.tab.set_current(0,False)
        self.assertTrue(r.panel.clock.isActive())
        self.host.back()
        self.assertEqual(r.panel.entry.key,"candlestick")
        self.assertTrue(r.parameters.isVisible())
        self.host.forward()
        self.assertEqual(r.panel.entry.key, "priceVolume")
        self.assertEqual(g.search.text(), "蜡烛")
        self.host.back()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertEqual(len(self.page.findChildren(ch.ChartWidget)), 1)

    def test_expand_and_form(self):
        r=self.page.article.charts
        self.assertEqual(self.g.route, "atlas/line")
        r.expand.click()
        self.assertTrue(r.launcher.atlas.isVisible())
        self.assertEqual(r.launcher.atlas.entry.key,"line")
        r.launcher.atlas.close()
        APP.sendPostedEvents(None,QEvent.DeferredDelete)
        r.parameters.click()
        APP.processEvents()
        self.assertFalse(r.panel.isVisible())
        self.assertEqual(self.page.article.chooser._current.name,"line")
        self.assertEqual(sum(x.isVisible() for x in self.page.findChildren(ChartDemoCard)),1)
        r.back.click()
        QTest.qWait(44)
        self.assertTrue(self.g.isVisible())

    def test_all(self):
        self.host.resize(1080,680)
        r=self.page.article.charts
        for e in ENTRIES:
            with self.subTest(key=e.key):
                self.host.navigate("charts#atlas/"+e.key)
                APP.processEvents()
                APP.sendPostedEvents(None,QEvent.DeferredDelete)
                p=r.panel
                self.assertEqual(p.entry,e)
                self.assertTrue(p.player.widget.isVisible())
                self.assertEqual(self.page.horizontalScrollBar().maximum(),0)
                p.step.click()
                p.patch.click()
                self.assertEqual(p.player.number,7)
                self.assertGreaterEqual(p.heading.width(),p.heading.sizeHint().width())
                self.assertGreaterEqual(p.guide.height(),p.guide.heightForWidth(p.guide.width()))
                viewport=self.page.viewport()
                self.assertLess(p.play.mapTo(viewport,QPoint()).y()+p.play.height(),viewport.height())
        self.host.navigate("charts#atlas/line")
        QTest.qWait(46)
        self.assertTrue(self.g.isVisible())


if __name__ == "__main__":
    unittest.main(verbosity=2)
