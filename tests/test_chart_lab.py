# -*- coding: utf-8 -*-
"""按需构建工作台、复制脚本及切换销毁。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtCore import QEvent
from shiboken6 import isValid
from demo.chart_lab.window import Launchers, LabWindow, SCENES, script
from demo.chart_lab.sessions import Session
from demo.pages.charts import _applications_section
from demo.manual.showcase import examples
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Workbench(unittest.TestCase):
    def create(self, cls):
        w = cls()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.addCleanup(w.close)
        w.resize(1160, 660)
        w.show()
        APP.processEvents()
        return w

    def test_entries(self):
        self.assertEqual(tuple(SCENES), ("monitor", "engineering", "business", "finance", "science"))
        self.assertEqual(len(examples("charts")), 27)
        host = self.create(LabWindow)
        for key in SCENES:
            old = host.current
            host.select(key)
            QTest.qWait(40)
            self.assertEqual(host.key, key)
            self.assertTrue(host.current.clock.isActive())
            if old is not host.current and isValid(old):
                self.assertFalse(old.clock.isActive())
            host.current.set_paused(True)
            APP.sendPostedEvents(None, QEvent.DeferredDelete)
            self.assertEqual(len(host.findChildren(Session)), 1)
            self.assertFalse(host.grab().isNull())
            source = script(key)
            self.assertNotIn("from .", source)
            self.assertNotIn("from demo", source)
            ns = {"__name__": "example"}
            exec(compile(source, key, "exec"), ns)
            v = ns[key.title()]()
            v.advance()
            self.assertEqual(v.sequence, 2)
            v.close()
            v.deleteLater()
        host.close()

    def test_launcher(self):
        section = _applications_section()
        self.addCleanup(section.close)
        self.assertFalse(section.findChildren(ch.ChartWidget))
        launcher = section.findChild(Launchers)
        self.assertIsNone(launcher.lab)
        launcher.select.setCurrentIndex(2)
        launcher.launch()
        self.assertEqual(launcher.lab.key, "business")
        launcher.lab.close()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertIsNone(launcher.lab)


if __name__ == "__main__":
    unittest.main(verbosity=2)
