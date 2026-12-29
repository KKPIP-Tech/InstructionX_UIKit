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

    def test_category_and_steps(self):
        g = self.g
        reader = self.page.article.charts
        self.host.resize(1080, 680)
        APP.processEvents()
        self.assertEqual(g.route, "atlas/line")
        reader.next.click()
        self.host.back()
        self.assertEqual(g.route, "atlas/line")
        self.host.forward()
        self.assertEqual(g.route, "atlas/bar")
        g.search.setText("pie")
        self.assertFalse(reader.next.isVisible())
        self.assertFalse(reader.next.target)
        QTest.keyClick(g.search, Qt.Key_Return)
        self.assertEqual(g.route, "atlas/pie")
        self.assertEqual(reader.position.text(), "1 / 1")
        g.search.clear()
        self.assertTrue(reader.next.isEnabled())
        self.assertEqual(reader.next.target, "atlas/"+g.matches[1].key)
        self.assertEqual(reader.position.text(), f"1 / {len(g.matches)}")
        self.assertEqual(len(g.menu.actions()), 12)
        g.search.setText("无此示例")
        self.assertTrue(g.empty.isVisible())
        for topic, action in zip(TOPICS, g.menu.actions()):
            action.trigger()
            APP.processEvents()
            self.assertFalse(g.search.text())
            self.assertEqual(g.matches, topic.entries)
            self.assertEqual(reader.panel.entry, topic.entries[0])
            self.assertTrue(g.tree.visualItemRect(g.items[g.route]).intersects(g.tree.viewport().rect()))
            self.assertTrue(g.tree.visualItemRect(g.groups[topic.key]).intersects(g.tree.viewport().rect()))
            self.assertFalse(reader.previous.isEnabled())
            self.assertEqual(reader.next.isEnabled(), len(g.matches) > 1)

    def test_demo_shortcuts(self):
        from demo.manual.search import find_symbols, normalized
        for word, route in (("巨量数据", "performance/massive"), ("500 万点", "performance/massive"),
                            ("16 图同屏", "performance/wall"), ("多图同屏", "performance/wall"),
                            ("实时监控", "scene/monitor"), ("工程工作台", "scene/engineering")):
            self.assertEqual(find_symbols(normalized(word))["charts"].location, route)
        self.assertIsNone(self.page.article.charts.massive)
        self.assertIsNone(self.page.article.charts.wall)

    def test_parameter_split(self):
        reader = self.page.article.charts
        self.host.resize(1080, 680)
        reader.parameters.click()
        APP.processEvents()
        form = reader.form
        self.assertTrue(form.tab.isVisible())
        self.assertTrue(form.card.isVisible())
        self.assertFalse(form.source.isVisible())
        form.tab.set_current(1, False)
        APP.processEvents()
        self.assertTrue(form.source.isVisible())
        self.assertFalse(form.card.isVisible())
        self.host.resize(1366, 768)
        APP.processEvents()
        self.assertFalse(form.tab.isVisible())
        self.assertTrue(form.card.isVisible())
        self.assertTrue(form.source.isVisible())
        self.assertFalse(form.card.geometry().intersects(form.source.geometry()))
        self.assertEqual(reader.form_page.horizontalScrollBar().maximum(), 0)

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
