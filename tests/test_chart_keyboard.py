# -*- coding: utf-8 -*-
"""验证键盘导航、单一焦点、辅助技术描述和滚动窗口中的固定读数。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget, QHBoxLayout, QPushButton
from shiboken6 import delete, isValid
from InstructionX_UIKit.charts.canvas_components import build_tooltip_scene
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class ChartKeyboard(unittest.TestCase):
    def setUp(self):
        self.w = ch.ChartWidget()
        self.w.resize(680,432)
        self.w.setAccessibleName("旧名称")
        self.w.setAccessibleDescription("旧说明")
        self.initial = self.w.focusPolicy(), self.w._viewport.focusPolicy()
        self.option = dict(xAxis={"type":"value"}, accessibleName="曲线",
                           accessibleDescription="方向键查看读数", keyboardNavigation=True,
                           series=[dict(type="line", name="甲", data=[[4,5],[6,7],[8,9]]),
                                   dict(type="scatter", name="乙", data=[[4,10],[6,None],[8,90]])])
        self.w.set_option(self.option)

    def tearDown(self):
        if isValid(self.w):
            delete(self.w)

    def press(self,*keys):
        for key in keys:
            QTest.keyClick(self.w,key)
        return self.w.focused_item()

    def test_tab_and_mouse(self):
        top = QWidget()
        layout = QHBoxLayout(top)
        p, q = QPushButton(top), QPushButton(top)
        w = self.w
        for item in (p,w,q):
            layout.addWidget(item)
        QWidget.setTabOrder(p,w)
        QWidget.setTabOrder(w,q)
        top.resize(940,456)
        top.show()
        top.activateWindow()
        QTest.qWait(70)
        p.setFocus()
        QTest.keyClick(p,Qt.Key_Tab)
        self.assertIs(APP.focusWidget(),w)
        iface = QAccessible.queryAccessibleInterface(w)
        self.assertEqual(iface.text(QAccessible.Name),"曲线")
        self.press(Qt.Key_Right)
        self.assertIn("甲",iface.text(QAccessible.Description))
        self.assertIn("5",iface.text(QAccessible.Description))
        self.press(Qt.Key_Tab)
        self.assertIs(APP.focusWidget(),q)
        self.assertIsNone(w.focused_item())
        self.assertEqual(iface.text(QAccessible.Description),"方向键查看读数")
        QTest.mouseClick(w._viewport, Qt.LeftButton)
        self.assertIs(APP.focusWidget(),w)
        self.press(Qt.Key_Return,Qt.Key_Tab)
        self.assertTrue(w.focused_item()["pinned"])
        delete(top)

    def test_opt_in_and_modifiers(self):
        w = self.w
        QTest.keyClick(w,Qt.Key_Right,Qt.ControlModifier)
        self.assertIsNone(w.focused_item())
        self.press(Qt.Key_End)
        w.update_option(dict(keyboardNavigation=False))
        self.assertEqual((w.focusPolicy(),w._viewport.focusPolicy()),self.initial)
        self.assertEqual((w.accessibleName(),w.accessibleDescription()),("旧名称","旧说明"))
        self.assertIsNone(self.press(Qt.Key_Right))
        self.assertFalse(w.tooltip.active)

    def test_navigate_and_skip_missing(self):
        self.assertEqual(self.press(Qt.Key_Home,Qt.Key_Down)["series"],"乙")
        self.assertEqual(self.press(Qt.Key_Right)["value"],90)
        self.assertEqual(self.press(Qt.Key_Left)["value"],10)
        self.assertEqual(self.press(Qt.Key_Up,Qt.Key_End)["rawValue"],[8,9])
        self.assertEqual(self.press(Qt.Key_Home)["dataIndex"],0)
        self.assertIsNone(self.press(Qt.Key_Escape))
        self.assertIsNone(self.w._links.cursor)

    def test_pin_follows_retained_point(self):
        w = self.w
        item = self.press(Qt.Key_Home,Qt.Key_Right,Qt.Key_Return)
        self.assertTrue(item["pinned"])
        item["rawValue"][0] = 77
        self.assertTrue(w.append_series_data("甲",[[10,11]],sequence=1,capacity=3))
        current = w.focused_item()
        self.assertEqual((current["dataIndex"],current["sourceIndex"],current["rawValue"]),(0,1,[6,7]))
        self.assertTrue(w.append_series_data("甲",[[12,13]],sequence=2,capacity=3))
        self.assertIsNone(w.focused_item())
        self.assertFalse(w.tooltip.active)
        self.press(Qt.Key_Home,Qt.Key_Enter)
        w.reset_data_source()
        self.assertIsNone(w.focused_item())

    def test_stale_and_updated(self):
        w = self.w
        self.press(Qt.Key_Home,Qt.Key_Enter)
        w.set_series_data(0,[[4,10],[8,11]])
        self.assertEqual(w.focused_item()["value"],10)
        w.set_series_data(0,[[5,9],[7,10]])
        self.assertIsNone(w.focused_item())

    def test_filtered_indices(self):
        w = self.w
        w.set_option(dict(keyboardNavigation=True, series=[dict(type="funnel", data=[
            {"name":"甲","value":1}, {"name":"乙","value":9}])]))
        self.assertEqual(self.press(Qt.Key_Home)["dataIndex"],1)
        w.set_option(dict(keyboardNavigation=True, series=[dict(type="heatmap", data=[[],[0,0,3]])]))
        self.assertEqual(self.press(Qt.Key_Home)["dataIndex"],1)

    def test_focus_ring_no_tooltip(self):
        self.w.update_option(dict(tooltip=dict(show=False)))
        self.press(Qt.Key_Return)
        self.assertFalse(self.w.tooltip.active)
        self.assertIsNotNone(build_tooltip_scene(self.w))
        self.assertFalse(self.w.grab().isNull())

    def test_demo_2d(self):
        from demo.chart_lab.atlas.catalog import ENTRIES
        from demo.chart_lab.atlas.player import Player
        for entry in ENTRIES[24:]:
            with self.subTest(key=entry.key):
                player = Player(entry)
                try:
                    for c in player.views:
                        c.resize(780,489)
                        c.update_option(dict(keyboardNavigation=True))
                        for key in (Qt.Key_Home,Qt.Key_Right,Qt.Key_Down,Qt.Key_End,
                                    Qt.Key_Left,Qt.Key_Up,Qt.Key_Return):
                            QTest.keyClick(c,key)
                            self.assertIsNotNone(c.focused_item()["pos"])
                            self.assertTrue(c.accessibleDescription())
                            self.assertIsNotNone(build_tooltip_scene(c))
                        self.assertTrue(c.focused_item()["pinned"])
                finally:
                    delete(player.widget)


if __name__ == "__main__":
    unittest.main(verbosity=2)
