# -*- coding: utf-8 -*-
"""逐项验证图表页显示开关、当前配置和联动视口，避免示例与复制代码不符。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, Qt, QRect, QPoint
from PySide6.QtWidgets import QApplication
from shiboken6 import delete
from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.sources import source
from demo.main_window import MainWindow


APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def flush():
    for _ in range(3):
        APP.processEvents()
    APP.sendPostedEvents(None, QEvent.DeferredDelete)


class DisplayTest(unittest.TestCase):
    def setUp(self):
        self.window = MainWindow()
        self.window.setAttribute(Qt.WA_ShowWithoutActivating)
        self.window.resize(1080, 680)
        self.window.show()
        self.window.navigate("charts")
        flush()
        self.panel = self.window._stack._current.gallery.reader.panel
        self.panel.adjust.click()

    def tearDown(self):
        self.window.close()
        delete(self.window)
        flush()

    def check_layout(self):
        a = self.panel
        target = a.player.widget
        rects = [part.geometry() for part in a.player.views]
        if len(rects) > 1:
            self.assertTrue(all(target.rect().contains(rect) for rect in rects))
            self.assertFalse(rects[0].intersects(rects[1]))
        self.assertTrue(a.surface.rect().contains(target.geometry()))
        self.assertTrue(a.preview.rect().contains(a.surface.geometry()))
        for control in (a.display, a.adjust, a.tab, a.heading, a.result):
            self.assertTrue(control.isVisible())
            self.assertTrue(a.rect().contains(QRect(control.mapTo(a, QPoint()), control.size())))
        for box in a.display.fields:
            self.assertGreaterEqual(box.width(), box.sizeHint().width())
        for group in a._tool_sizes:
            for button in group:
                self.assertTrue(a.preview.rect().contains(button.geometry()))
                self.assertGreaterEqual(button.width(), button.minimumSizeHint().width())
                self.assertGreater(button.y(), a.surface.geometry().bottom())

    def check_export(self, e, patch):
        snippet = source(e, display=patch)
        namespace = {}
        exec(compile(snippet, e.key, "exec"), namespace)
        chart = namespace["chart"]
        try:
            if e.mode == "linked":
                views = (chart.top, chart.bottom)
            elif e.mode == "section":
                views = (chart.field_chart, chart.profile_chart)
            else:
                views = (chart,)
            for view in (*views, *self.panel.player.views):
                option = view.option()
                for section, fields in patch.items():
                    for field, value in fields.items():
                        self.assertEqual(option[section][field], value)
        finally:
            chart.close()
            chart.deleteLater()

    def test_display(self):
        a = self.panel
        for e in ENTRIES:
            with self.subTest(key=e.key):
                self.window.navigate("charts#atlas/"+e.key)
                flush()
                self.check_layout()
                view = a.player.widget
                self.assertEqual(a.display.patch(), {})
                self.assertTrue(a.player.advance())
                for box in reversed(list(a.display.fields)):
                    self.assertTrue(box.isEnabled())
                    box.click()
                self.assertIs(view, a.player.widget)
                self.assertTrue(a.player.advance(local=True))
                self.assertTrue(a.player.reconnect())
                patch = a.display.patch()
                self.assertIs(patch["tooltip"]["show"], False)
                self.check_export(e, patch)
                for box in a.display.fields:
                    self.assertTrue(box.isEnabled())
                    box.click()
                self.assertEqual(a.display.patch(), {})
                self.assertTrue(a.player.advance())

    def test_selection_to_code(self):
        a = self.panel
        for key in ("line", "pie", "bode", "fieldSlice", "surface3D"):
            with self.subTest(key=key):
                self.window.navigate("charts#atlas/"+key)
                a.display.boxes[0].click()
                for i in (1, 2):
                    a.tab.set_current(i, False)
                    self.assertIn("update_option({'tooltip': {'show': False}})", a._code)
                    self.assertEqual("app.exec()" in a._code, i == 2)
                    self.assertFalse(a.adjust.isVisible())
                a.tab.set_current(0, False)
                a.reset.click()
                self.assertEqual(a.display.patch(), {})
                self.assertTrue(a.display.boxes[0].isChecked())


if __name__ == "__main__":
    unittest.main(verbosity=2)
