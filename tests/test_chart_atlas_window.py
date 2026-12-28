# -*- coding: utf-8 -*-
"""验证图鉴检索、生命周期、双主题、交互与导出元数据"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import json
from PySide6.QtCore import Qt,QCoreApplication,QEvent
from PySide6.QtTest import QTest
from demo.chart_lab.atlas.window import AtlasWindow
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class WindowCase(unittest.TestCase):
    def setUp(self):
        self.w=AtlasWindow()
        self.w.show()
        APP.processEvents()

    def tearDown(self):
        self.w.close()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        ThemeManager.instance().set_mode("light")

    def test_search(self):
        w=self.w
        self.assertEqual(w.entry.key,"rangeArea")
        self.assertEqual(w.listing.count(),120)
        self.assertEqual(len(w.findChildren(ch.ChartWidget)),1)
        self.assertIsNone(w.editor)
        w.search.setText("没有该项")
        self.assertTrue(w.nothing.isVisible())
        w.search.setText("smith")
        QTest.keyClick(w.search,Qt.Key_Return)
        self.assertEqual(w.entry.key,"smith")
        w.search.clear()
        w.filter.setCurrentIndex(1)
        self.assertEqual(w.count.text(),"24 / 120")
        w.resize(900,620)
        APP.processEvents()
        self.assertTrue(w.menu.isVisible())
        w.menu.click()
        self.assertTrue(w.sidebar.isVisible())
        w.listing.setCurrentRow(0)
        QTest.keyClick(w.listing,Qt.Key_Return)
        self.assertEqual(w.entry.number,1)
        self.assertTrue(w.detail.isVisible())

    def test_lifecycle(self):
        w=self.w
        w.play.click()
        self.assertTrue(w.clock.isActive())
        w.tab.set_current(1,False)
        self.assertFalse(w.clock.isActive())
        self.assertIn("def rangeArea",w.editor.text())
        w.tab.set_current(2,False)
        self.assertIn("app.exec()",w.editor.text())
        w.theme.click()
        self.assertIn('set_mode("dark")',w.editor.text())
        w.tab.set_current(0,False)
        self.assertTrue(w.clock.isActive())
        w.hide()
        self.assertFalse(w.clock.isActive())
        w.show()
        self.assertTrue(w.clock.isActive())
        w.step.click()
        self.assertFalse(w.clock.isActive())
        n=w.player.sequence
        w.hide()
        w.show()
        self.assertFalse(w.clock.isActive())
        w.patch.click()
        self.assertEqual(w.player.sequence,n+1)
        w.preset.setCurrentIndex(3)
        self.assertEqual(w.player.widget.option()["chartStyle"]["preset"],"report")
        self.assertEqual(w.player.sequence,n+1)

    def test_frames(self):
        w=self.w
        for key in ("rangeArea","fieldSlice","priceVolume","surface3D","slice3D"):
            with self.subTest(key=key):
                w.select(key)
                w.rejoin.click()
                w.patch.click()
                APP.processEvents()
                image=w.snapshot()
                self.assertFalse(image.isNull())
                self.assertEqual(image.text("entry"),key)
                self.assertEqual(image.text("sourceGeneration"),"2")
                self.assertEqual(image.text("frame"),"2")
                self.assertEqual(len(json.loads(image.text("views"))),len(w.player.views))
                if w.entry.spatial:
                    v=w.player.widget
                    pose=v.camera.snapshot()
                    w.projection.click()
                    self.assertNotEqual(v.camera.pose.projection,pose["projection"])
                    w.nav.click()
                    self.assertTrue(v.navigator.isHidden())
                    w.nav.click()
                    self.assertTrue(v.navigator.isVisible())
                w.reset.click()
                self.assertEqual(w.player.sequence,0)
                QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)


if __name__ == "__main__":
    unittest.main(verbosity=2)
