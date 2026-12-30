# -*- coding: utf-8 -*-
"""性能示例调参不重建活跃的采集会话或 16 个视口。"""

from pathlib import Path
import sys
import time
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.theme import ThemeManager
from demo.pages.charts import MassiveDataDemo, MultiChartWallDemo
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import passive, dispose


APP = QApplication.instance() or QApplication([])


def pump():
    APP.processEvents()
    APP.sendPostedEvents(None, QEvent.DeferredDelete)
    time.sleep(.01)


def until(predicate):
    deadline = time.monotonic()+6
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError("等待图表更新超时")
        pump()


class PerformanceExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ThemeManager.instance().apply(APP)

    def setUp(self):
        self.enterContext(checked_callbacks())

    def show(self, view):
        passive(view)
        self.addCleanup(dispose, view)
        view.resize(830, 760)
        view.show()
        pump()

    def test_signal_controls(self):
        demo = MassiveDataDemo()
        demo._n = 50_000
        self.show(demo)
        self.addCleanup(demo.stop)
        until(lambda: demo._ys is not None and demo._plot.currentWidget() is demo.chart)
        data = demo._ys
        features = demo.panel.features

        def control(key):
            features.focus_option(key)
            pump()
            return features.cells[key].control

        def bounds(first, last):
            pump()
            axis = demo.chart.primary_coord().x_axis
            self.assertEqual((axis.vmin, axis.vmax), (first, last))
            self.assertIs(demo._ys, data)
            layer = demo.chart._option["series"][0]
            self.assertTrue(np.shares_memory(data, layer["data"].raw))

        control("@span").setCurrentIndex(1)
        bounds(23_976, 26_023)
        control("@center").setValue(100)
        bounds(47_952, 49_999)
        control("samplingSafety").setCurrentIndex(3)
        control("lineStyle.type").setCurrentIndex(1)
        bounds(47_952, 49_999)
        control("@span").setCurrentIndex(3)
        control("@center").setValue(0)
        bounds(0, 127)
        self.assertEqual(demo.chart._option["series"][0]["samplingSafety"], 4)
        local = features.values.copy()
        demo.panel.live.click()
        session = demo._sess
        until(lambda: session.ring.total_written > 0)
        self.assertNotIn("@span", features.fields)
        self.assertFalse(features.values)
        control("smooth").click()
        control("@fill").setValue(.5)
        control("lineStyle.width").setValue(3.)
        control("showSymbol").setCurrentIndex(1)
        self.assertIs(session, demo._sess)
        previous = session.ring.total_written
        until(lambda: session.ring.total_written > previous)
        layer = demo.chart._option["series"][0]
        self.assertEqual(layer["areaStyle"]["opacity"], .5)
        self.assertEqual(layer["showSymbol"], "auto")
        self.assertTrue(layer["smooth"])
        demo.panel.live.click()
        until(lambda: demo._plot.currentWidget() is demo.chart and not demo._sess)
        self.assertEqual(features.values, local)
        self.assertEqual(demo.chart._option["series"][0]["lineStyle"]["type"], "dashed")
        self.assertEqual(demo.chart.primary_coord().x_axis.vmax, 127)

    def test_wall(self):
        wall = MultiChartWallDemo()
        self.show(wall)
        if not wall.charts:
            wall.load_button.click()
        charts = wall.charts.copy()
        self.assertEqual(len(charts), 16)
        initial = charts[0].option()["series"][0]["data"]
        wall.load_button.click()
        self.assertNotEqual(initial, charts[0].option()["series"][0]["data"])
        for box in (wall.endpoint, wall.fill, wall.smooth, wall.shared):
            box.setChecked(True)
        wall.play_button.click()
        until(lambda: wall._phase > 1.)
        wall.rate.setCurrentIndex(1)
        self.assertEqual(wall.clock.rate, 30)
        previous = wall._phase
        until(lambda: wall._phase > previous)
        wall.hide()
        previous = wall._phase
        for _ in range(5):
            pump()
        self.assertFalse(wall.clock.isActive())
        self.assertEqual(wall._phase, previous)
        self.assertEqual(charts, wall.charts)
        for chart in charts:
            config = chart.option()
            line, point = config["series"]
            self.assertEqual(point["data"][0][1], line["data"][-1])
            self.assertTrue(line["smooth"])
            self.assertIn("areaStyle", line)
            self.assertEqual(config["yAxis"]["max"], 88)
        wall.show()
        until(lambda: wall._phase > previous)
        wall.clear_button.click()
        pump()
        self.assertFalse(wall.charts)
        self.assertFalse(wall.clock.isActive())
        self.assertFalse(wall.play_button.isEnabled())


if __name__ == "__main__":
    unittest.main(verbosity=2)
