# -*- coding: utf-8 -*-
"""静止指针、临时缺测、拖拽、隐藏、更新及键盘固定的事件顺序。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtTest import QTest

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def move(w, pos):
    APP.sendEvent(w, QMouseEvent(QEvent.MouseMove, pos, pos, Qt.NoButton, Qt.NoButton, Qt.NoModifier))


class Hover(unittest.TestCase):
    def view(self, **option):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(884, 508)
        option["animation"] = False
        w.set_option(option)
        w._layout_all()
        return w


    def series(self, **more):
        return self.view(xAxis=dict(type="value", min=0, max=10), yAxis=dict(min=0,max=10),
                         series=[dict(name="载荷",type="line",data=[[2,3],[5,3],[8,3]])], **more)

    def test_recover_without_mouse(self):
        w = self.series()
        p = w.primary_coord().map_point(5,3)
        move(w, p)
        self.assertTrue(w.tooltip.active)
        for h, visible in ((8, False), (None,False), (3,True)):
            w.set_series_data(0, [[2,3],[5,h],[8,3]])
            w._layout_all()
            self.assertEqual(w.tooltip.active,visible)
        APP.sendEvent(w,QEvent(QEvent.Leave))
        w._layout_all(force=True)
        self.assertFalse(w.tooltip.active)
        w.set_series_data(0, [[2,1],[5,7],[8,2]])
        move(w,w.primary_coord().map_point(5,7))
        self.assertEqual(w.tooltip._lines[0][-1],"7")
        w.on_ui_deactivated()
        w.on_ui_activated()
        w._layout_all(force=True)
        self.assertFalse(w.tooltip.active)

    def test_disabling(self):
        w = self.series(tooltip=dict(show=False))
        p = w.primary_coord().map_point(5,3)
        move(w,p)
        self.assertIsNotNone(w.item_at(p))
        self.assertFalse(w.tooltip.active)
        w.update_option(dict(tooltip=dict(show=True)))
        w._layout_all()
        self.assertTrue(w.tooltip.active)
        w.update_option(dict(tooltip=dict(show=False)))
        w._layout_all()
        self.assertFalse(w.tooltip.active)

    def test_drag(self):
        for extra in (dict(brush=dict(toolbox=[])),dict(dataZoom=[dict(type="inside")])):
            w = self.series(**extra)
            p = w.primary_coord().map_point(5,3)
            move(w,p)
            self.assertTrue(w.tooltip.active)
            QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p.toPoint())
            self.assertFalse(w.tooltip.active)
            move(w,p+QPointF(5,0))
            w._layout_all(force=True)
            self.assertFalse(w.tooltip.active)
            QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p.toPoint())

    def test_pinned(self):
        w = self.series(keyboardNavigation=True)
        p = w.primary_coord().map_point(5,3)
        move(w,p)
        QTest.keyClick(w,Qt.Key_Home)
        QTest.keyClick(w,Qt.Key_Return)
        self.assertTrue(w.focused_item()["pinned"])
        before = w.tooltip._pos
        move(w,p)
        APP.sendEvent(w,QEvent(QEvent.Leave))
        self.assertTrue(w.tooltip.active)
        self.assertEqual(w.tooltip._pos, before)
        QTest.keyClick(w,Qt.Key_Escape)
        w._layout_all(force=True)
        self.assertFalse(w.tooltip.active)


if __name__ == "__main__":
    unittest.main(verbosity=2)
