# -*- coding: utf-8 -*-
"""验证图鉴数据页来源、表格作用域和播放暂停。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.window import AtlasWindow
from PySide6.QtCore import QCoreApplication,QEvent
from PySide6.QtTest import QTest
from shiboken6 import isValid
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class AtlasData(unittest.TestCase):
    def test_all_entries(self):
        w = AtlasWindow()
        w.resize(850,660)
        w.show()
        self.addCleanup(w.close)
        QTest.qWait(80)
        for entry in ENTRIES:
            with self.subTest(key=entry.key):
                w.select(entry)
                w._step()
                w._play()
                self.assertTrue(w.clock.isActive())
                w.tab.set_current(3,False)
                self.assertFalse(w.clock.isActive())
                r = w.records
                self.assertEqual(r.part.isVisible(),len(w.player.views)>1)
                self.assertEqual(r.scope.isVisible(),not entry.spatial)
                for i,v in enumerate(w.player.views):
                    r.part.set_current(i,False)
                    for s in range(1 if entry.spatial else 3):
                        r.scope.set_current(s,False)
                        self.assertIn(v.accessibleName(),r.table.accessibleName())
                        self.assertIs(r.table._chart(),v)
                        m = r.table.model()
                        self.assertGreater(m.rowCount(),0)
                        self.assertEqual(m.snapshot[0],v.data_status()["generation"])
                w.tab.set_current(0,False)
                self.assertTrue(w.clock.isActive())
                w._play()
                self.assertIsNone(r.table)
                QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_switch_while_browsing(self):
        w = AtlasWindow("volume3D",embedded=True)
        w.resize(652,612)
        w.show()
        self.addCleanup(w.close)
        w.tab.set_current(3,False)
        QTest.qWait(80)
        tab = w.records.table
        self.assertGreater(tab.model().rowCount(),100000)
        self.assertFalse(w.editor)
        w.select("bode")
        w.records.part.set_current(1,False)
        self.assertGreater(w.player.widget.width(),400)
        self.assertIs(w.records.table._chart(),w.player.widget.bottom)
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.assertFalse(isValid(tab))
        w.tab.set_current(1,False)
        self.assertIsNone(w.records.table)
        self.assertIn("keyboardNavigation",w._code)


if __name__ == "__main__":
    unittest.main(verbosity=2)
