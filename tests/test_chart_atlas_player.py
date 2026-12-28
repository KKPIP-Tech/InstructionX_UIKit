# -*- coding: utf-8 -*-
"""图鉴全量修订与重连后视窗、像素与数据版本核对"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt, QCoreApplication, QEvent
from PySide6.QtTest import QTest
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.player import Player
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class PlayerCase(unittest.TestCase):
    def test_every_entry(self):
        for e in ENTRIES:
            with self.subTest(key=e.key):
                self.exercise(e)

    def exercise(self,entry):
        p=Player(entry)
        v=p.widget
        try:
            v.resize(640,390)
            v.setAttribute(Qt.WA_ShowWithoutActivating)
            v.show()
            APP.processEvents()
            for _ in range(100):
                if not any(w._resize_preview.active for w in p.views if isinstance(w,ch.ChartWidget)):
                    break
                QTest.qWait(10)
            if entry.spatial:
                pose=v.camera.snapshot()
            before=v.grab().toImage()
            self.assertTrue(p.advance(local=True,steps=6))
            APP.processEvents()
            after=v.grab().toImage()
            self.assertFalse(before.isNull() or after.isNull())
            self.assertNotEqual(before,after,"修订没有改变当前画面")
            self.assertTrue(p.advance())
            self.assertTrue(p.advance(local=True,steps=6))
            self.assertEqual(p.sequence,3)
            generation=p.views[0].data_status()["generation"]
            self.assertTrue(p.reconnect())
            self.assertGreater(p.views[0].data_status()["generation"],generation)
            self.assertEqual((p.generation,p.sequence),(2,1))
            self.assertTrue(p.advance(local=True,steps=5))
            self.assertEqual(set(p.views[0].data_status()["revisions"].values()),{2})
            if entry.spatial:
                self.assertEqual(pose,v.camera.snapshot())
        finally:
            v.close()
            v.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_timeline(self):
        p=Player("timeline")
        self.addCleanup(p.widget.close)
        self.assertTrue(p.advance())
        timeline=next(c for c in p.widget.components if c.option_key=="timeline")
        timeline.goto(2)
        self.assertTrue(p.advance(local=True))
        self.assertTrue(p.advance())
        self.assertEqual(p.widget.option()["series"][0]["data"],p.source(3)["options"][2]["series"][0]["data"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
