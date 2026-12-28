# -*- coding: utf-8 -*-
"""导出保留当前数据、视窗、透明背景和可见性，且不启动新会话。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from tempfile import TemporaryDirectory
from PySide6.QtCore import QSize,QEvent
from PySide6.QtGui import QColor,QImage
import numpy as np
import json
from demo.chart_lab.atlas.player import Player
from demo.chart_lab.atlas.catalog import ENTRIES
from test_chart_panels import config
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Printing(unittest.TestCase):
    def test_current_view(self):
        w=ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(640,406)
        w.set_option(dict(config(),animation=True))
        w.anim.set_progress(.63)
        w.set_series_visible("能耗",False)
        self.assertTrue(w.set_view_range(1,4))
        option=w.option()
        stamps=w.data_status()
        for _ in range(5):
            image=w.export_image(size=(768,432),dpr=2.,background="transparent")
            self.assertEqual(image.size(),QSize(1536,864))
            self.assertEqual(image.devicePixelRatio(),2.)
            self.assertEqual(image.pixelColor(0,0).alpha(),0)
            self.assertEqual(json.loads(image.text("ranges"))[0]["x"],[1,4])
            self.assertEqual(w.findChildren(ch.ChartWidget),[])
            self.assertEqual(w.size(),QSize(640,406))
        self.assertFalse(w.is_series_visible("能耗"))
        self.assertEqual(w.anim.t,.63)
        self.assertEqual(w.option(),option)
        self.assertEqual(w.data_status(),stamps)
        with TemporaryDirectory() as folder:
            path=Path(folder)/"plot.png"
            self.assertTrue(w.save_png(path,size=QSize(810,450),dpr=1.25,background="navy"))
            stored=QImage(str(path))
            self.assertEqual(stored.pixelColor(0,0),QColor("navy"))
            self.assertEqual(stored.size(),QSize(810,450)*1.25)
        for kwargs in (dict(size=(0,0)),dict(dpr=float("nan")),dict(background="bad-ink"),
                       dict(size=(9488,9488)),dict(dpr=-1)):
            with self.assertRaises(ValueError):
                w.export_image(**kwargs)

    def test_entries(self):
        for entry in ENTRIES:
            if entry.spatial:
                continue
            with self.subTest(entry=entry.key):
                p=Player(entry)
                try:
                    self.assertTrue(p.advance(steps=4))
                    for chart in p.views:
                        img=chart.export_image(size=(718,382),dpr=1.25)
                        self.assertEqual(img.size(),QSize(718,382)*1.25)
                        self.assertEqual(json.loads(img.text("dataRevisions")),
                                         {str(n):v for n,v in chart.data_status()["revisions"].items()})
                        rgb=img.convertToFormat(QImage.Format_RGBA8888)
                        a=np.frombuffer(rgb.constBits(),np.uint8).reshape(-1,4)[:,:3]
                        self.assertGreater(int((np.ptp(a,axis=1)>22).sum()),10)
                        self.assertEqual(chart.findChildren(ch.ChartWidget),[])
                finally:
                    p.widget.close()
                    p.widget.deleteLater()
                    APP.sendPostedEvents(None,QEvent.DeferredDelete)


if __name__ == "__main__":
    unittest.main(verbosity=2)
