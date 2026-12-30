# -*- coding: utf-8 -*-
"""图表手册的分组目录、按需创建、切页状态和双主题布局。"""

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
        self.g=self.page.gallery.directory
        self.addCleanup(self.shutdown)

    def shutdown(self):
        self.host.close()
        delete(self.host)
        APP.sendPostedEvents(None,QEvent.DeferredDelete)
        ThemeManager.instance().set_mode("light")

    def test_categories(self):
        g = self.g
        r = self.page.article.charts
        self.assertEqual(list(g.groups), [t.key for t in TOPICS])
        self.assertEqual(g.count.text(), "120 项")
        self.assertEqual(len(self.page.findChildren(ch.ChartWidget)), 1)
        self.assertFalse(self.page.findChildren(ChartDemoCard))
        self.assertIsNone(r.massive)
        self.assertIsNone(r.lab)
        self.assertIsNone(r.wall)
        self.assertEqual(r.panel.entry.key, "line")
        self.assertTrue(g.groups["trend"].isExpanded())
        self.assertTrue(g.tree.viewport().rect().contains(g.tree.visualItemRect(g.groups["trend"])))
        g.fold.click()
        self.assertTrue(all(not node.isExpanded() for node in g.groups.values()))
        paths = []
        for topic in TOPICS:
            group = g.groups[topic.key]
            self.assertEqual(group.childCount(), len(topic.entries))
            g.tree.scrollToItem(group)
            APP.processEvents()
            QTest.mouseClick(g.tree.viewport(), Qt.LeftButton, pos=g.tree.visualItemRect(group).center())
            self.assertTrue(group.isExpanded())
            for i, entry in enumerate(topic.entries):
                leaf = group.child(i)
                self.assertEqual(leaf.text(0), entry.title)
                self.assertEqual(leaf.data(0, Qt.UserRole), "atlas/"+entry.key)
                paths.append(entry)
            g.tree.setCurrentItem(group.child(0))
            QTest.keyClick(g.tree, Qt.Key_Return)
            self.assertEqual(r.panel.entry, topic.entries[0])
            self.assertEqual(g.matches, topic.entries)
            self.assertTrue(r.panel.isVisible() and g.isVisible())
            APP.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertCountEqual(paths, ENTRIES)
        g.search.setText("完全无效的编号")
        self.assertTrue(g.empty.isVisible())
        self.assertFalse(g.tree.isVisible())
        self.assertTrue(g.massive.isVisible() and g.wall.isVisible())
        g.reset.click()
        self.assertTrue(g.tree.isVisible())
        for word, key in (("置信区间","rangeArea"), ("图 072","pie"), ("K线","candlestick"),
                          ("sUrFace_3D","surface3D"), ("饼图","pie")):
            g.search.setText(word)
            QTest.keyClick(g.search, Qt.Key_Return)
            APP.sendPostedEvents(None, QEvent.DeferredDelete)
            self.assertEqual(r.panel.entry.key, key)
            self.assertEqual(g.tree.currentItem().data(0, Qt.UserRole), "atlas/"+key)
        self.assertEqual(len(self.page.findChildren(ch.ChartWidget)), 1)

    def test_adapt(self):
        g = self.g
        r = self.page.article.charts
        for mode, width in (("light",1080), ("dark",1360), ("light",1920), ("dark",1140)):
            ThemeManager.instance().set_mode(mode)
            self.host.resize(width, 738)
            QTest.qWait(60)
            self.assertEqual(self.page.horizontalScrollBar().maximum(), 0)
            self.assertEqual(g.tree.horizontalScrollBar().maximum(), 0)
            self.assertGreater(r.panel.player.widget.width(), g.width()*2)
            for control in (g.tabs, g.search, g.tree, g.massive, g.wall):
                self.assertTrue(control.isVisible())
                self.assertTrue(self.page.viewport().rect().contains(
                    control.mapTo(self.page.viewport(), control.rect().bottomRight())))
            self.assertFalse(g.grab().isNull())
        g.tabs.set_current(2)
        self.assertEqual(len(g.items), 5)
        self.assertTrue(r.lab.isVisible())
        g.tabs.set_current(1)
        self.assertEqual(len(g.items), 27)
        self.assertTrue(r.form.isVisible())
        self.assertFalse(r.lab.current.clock.isActive())
        g.tabs.set_current(0)
        self.assertEqual(len(g.items), 120)
        self.assertTrue(r.panel.isVisible())


if __name__ == "__main__":
    unittest.main(verbosity=2)
