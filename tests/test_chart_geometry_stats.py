# -*- coding: utf-8 -*-
"""核对源行、可见窗口、路径、纹理和实例，插件保持未知。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import QEvent,Qt
from PySide6.QtTest import QTest
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Costs(unittest.TestCase):
    def make(self,options):
        w=ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(760,460)
        w.set_option(options)
        w._layout_all(force=True)
        return w

    def test_window(self):
        source = np.arange(50000,dtype=float)
        opt = dict(animation=False, xAxis=dict(type="value",min=10,max=30),
                   yAxis=dict(type="value",min=0,max=50000),
                   series=[dict(type="line",data=source)])
        w = self.make(opt)
        data = w._perf_snapshot()["series_geometry"][0]
        self.assertEqual(data["raw_rows"],50000)
        self.assertEqual(data["visible_rows"],21)
        self.assertGreaterEqual(data["vertices"],21)
        self.assertEqual(data["paths"],1)
        self.assertEqual(data["texture_pixels"],0)
        w.set_option(dict(series=[dict(type="line",data=[0,1,None,4,5,None,8,9])]))
        w._layout_all(force=True)
        info = w._perf_snapshot()["series_geometry"][0]
        self.assertEqual((info["vertices"],info["paths"]),(6,3))

    def test_matrix(self):
        opts = dict(animation=False, xAxis=dict(type="value",min=10,max=16),
                    yAxis=dict(type="value",min=5,max=10),
                    series=[dict(type="scalarField",name="s",
                                 data=dict(x=np.arange(32),y=np.arange(16),values=np.arange(512).reshape(16,32))),
                            dict(type="contour",levels=[200.,300.],fieldRef="s")])
        w = self.make(opts)
        snap = w._perf_snapshot()
        self.assertEqual(snap["raw_points"],1024)
        data,curves = snap["series_geometry"]
        for item in (data,curves):
            self.assertEqual(item["raw_rows"],512)
            self.assertEqual(item["visible_rows"],42)
        self.assertGreater(data["texture_pixels"],0)
        self.assertGreater(curves["vertices"],0)

    def test_plugin(self):
        class Old(ch.SeriesRenderer):
            def __init__(self,chart,opt):
                super().__init__(chart,opt)
                self._geometry = {}
                self._points = [1,2]
        ch.register_series("_unknown_cost",Old)
        self.addCleanup(ch.SERIES_REGISTRY.pop,"_unknown_cost")
        w = self.make(dict(series=[dict(type="_unknown_cost",data=[1,2,3])]))
        item = w._perf_snapshot()["series_geometry"][0]
        self.assertFalse(item["known"])
        for k in ("primitives","visible_rows","vertices","paths","texture_pixels"):
            self.assertIsNone(item[k])

    def test_gallery(self):
        from demo.chart_lab.atlas.catalog import ENTRIES
        from demo.chart_lab.atlas.player import Player
        types = set()
        for entry in ENTRIES:
            if entry.number<=24:
                continue
            p = Player(entry.key)
            try:
                for w in p.views:
                    w.resize(768,442)
                    w._layout_all(force=True)
                    data = w._perf_snapshot()["series_geometry"]
                    for r,info in zip(w.series_renderers,data,strict=True):
                        with self.subTest(id=entry.key,kind=info["type"]):
                            types.add(info["type"])
                            self.assertTrue(info["known"])
                            for k in ("raw_rows","visible_rows","primitives","vertices","paths","texture_pixels"):
                                self.assertIsInstance(info[k],int)
                                self.assertGreaterEqual(info[k],0)
                            self.assertLessEqual(info["visible_rows"],info["raw_rows"])
                            self.assertGreater(info["raw_rows"],0)
                    self.assertFalse(w.overload_limited())
            finally:
                p.widget.close()
                p.widget.deleteLater()
            APP.sendPostedEvents(None,QEvent.DeferredDelete)
        self.assertEqual(len(types),53)

    @unittest.skipIf(APP.platformName() in ("offscreen","minimal"),"需要实窗")
    def test_planes(self):
        from tests.perf.qt_window_check import wait_for_scene
        from demo.chart_lab.atlas.player import Player
        for key in ("vectorField","scalarField","spectrogram","particleTrace"):
            p = Player(key)
            w = p.widget
            self.addCleanup(w.close)
            w.resize(960,520)
            w.setAttribute(Qt.WA_ShowWithoutActivating)
            w.show()
            wait_for_scene(lambda:w.capabilities()["canvasActive"],key)
            QTest.qWait(140)
            info = w._perf_snapshot()["series_geometry"][0]
            self.assertGreater(info["texture_pixels"],0,key)
            if key=="vectorField":
                planes = [a for a in w.series_renderers[0]._geometry.items if hasattr(a,"arrows")]
                self.assertEqual(len(planes),1)
                n = len(planes[0].instances())
                self.assertGreater(n,30)
                self.assertGreaterEqual(info["primitives"],n)
                self.assertGreaterEqual(info["vertices"],n*6)
            w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
