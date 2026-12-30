# -*- coding: utf-8 -*-
"""核对旧参数示例、对照区和联动工作台的图下选项。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt, QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.window import AtlasWindow
from demo.chart_lab.window import LabWindow, SCENES, script
from demo.main_window import MainWindow
from demo.pages.charts import ChartDemoCard
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive


APP = QApplication.instance() or QApplication([])


def settle():
    APP.processEvents()
    APP.sendPostedEvents(None, QEvent.DeferredDelete)
    APP.processEvents()


def snap(chart):
    if hasattr(chart, "camera"):
        return chart.export_image()
    return chart.grab().toImage()


class MoreExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ThemeManager.instance().apply(APP)

    def host(self, window):
        self.enterContext(checked_callbacks())
        passive(window)
        self.addCleanup(dispose, window)
        window.resize(1080, 743)
        window.show()
        QTest.qWait(250)
        return window

    def test_jump(self):
        w = self.host(MainWindow())
        w.navigate("charts")
        settle()
        reader = w._stack._current.article.charts
        reader.panel.tab.set_current(1, False)
        self.assertEqual(len(reader.entries), 27)
        for sample in reader.entries.values():
            with self.subTest(key=sample.name):
                w.navigate(sample.route)
                settle()
                card = reader.form.card
                self.assertTrue(card.explore.isVisible())
                self.assertFalse(reader.form_page.horizontalScrollBar().maximum())
                if sample.name == "line":
                    card.controls["symbol"].setChecked(False)
                    card.controls["endpoints"].setChecked(True)
                    card.controls["stroke"].setCurrentIndex(1)
                    card.controls["width"].setValue(3.)
                    card.finish_animation()
                    settle()
                    line = card.chart.option()["series"][1]
                    self.assertEqual([item["coord"][0] for item in line["markPoint"]["data"]], [0, 11])
                    self.assertFalse(line["showSymbol"])
                    self.assertEqual(line["lineStyle"], {"type": "dashed", "width": 3.})
                    self.assertEqual(sample.source(card), reader.form.source.code.text.toPlainText())
                card.explore.click()
                settle()
                panel = reader.panel
                self.assertTrue(panel.features.isVisible())
                self.assertEqual(panel.entry.key, "calendar" if sample.name == "calendarHeatmap" else sample.name)
                self.assertEqual(reader.parameters.target, "example/"+sample.name)
        w.navigate("charts#example/all")
        settle()
        cards = reader.compare.findChildren(ChartDemoCard)
        self.assertEqual(len(cards), 27)
        self.assertFalse(reader.compare.horizontalScrollBar().maximum())
        for card in cards:
            self.assertTrue(card.explore.isVisible())
            self.assertGreaterEqual(card.explore.width(), card.explore.sizeHint().width())
        line = next(c for c in cards if c.explore.target == "atlas/line")
        line.explore.click()
        settle()
        reader.parameters.click()
        settle()
        self.assertTrue(reader.form.card.opts["endpoints"])

    def test_candles(self):
        a = self.host(AtlasWindow("candlestick"))
        images = []
        for i, hollow in enumerate(("up", False, "both", "down")):
            a.variant.setCurrentIndex(i)
            settle()
            chart = a.player.widget
            layer = chart.option()["series"][0]
            self.assertEqual(layer["hollow"], hollow)
            self.assertTrue(any(o < c for o, c, lo, hi in layer["data"]))
            self.assertTrue(any(o > c for o, c, lo, hi in layer["data"]))
            image = snap(chart)
            self.assertNotIn(image, images)
            images.append(image)

    def test_labs(self):
        lab = self.host(LabWindow())
        total = 0
        for key in SCENES:
            lab.select(key)
            s = lab.current
            s.set_paused(True)
            settle()
            QTest.qWait(230)
            self.assertEqual(s.charts.keys(), s.choices.keys())
            for name, control in s.choices.items():
                with self.subTest(key=key, chart=name):
                    total += 1
                    chart, options = s._styles[control]
                    self.assertTrue(control.isVisible())
                    self.assertEqual(control.count(), len(options))
                    self.assertGreater(control.y(), s.charts[name].geometry().bottom())
                    revision = chart.data_status()["revisions"].copy()
                    images = [snap(chart)]
                    for i in range(1, control.count()):
                        control.setCurrentIndex(i)
                        settle()
                        self.assertEqual(chart.data_status()["revisions"], revision)
                        image = snap(chart)
                        self.assertNotIn(image, images)
                        images.append(image)
                    control.setCurrentIndex(0)
                    settle()
                    self.assertEqual(snap(chart), images[0])
                    control.setCurrentIndex(1)
            s.advance()
            settle()
            self.assertFalse(s.clock.isActive())
            settings = s.settings()
            code = script(key, s.clock.rate, settings=settings)
            self.assertNotIn("from demo", code)
            self.assertIn(f"view.restore_settings({settings!r})", code)
            ns = {"__name__": "sample"}
            exec(code, ns)
            twin = ns[key.title()]()
            try:
                twin.restore_settings(settings)
                twin.advance()
                self.assertEqual(twin.settings(), settings)
            finally:
                dispose(twin)
        self.assertEqual(total, 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
