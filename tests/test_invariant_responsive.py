# -*- coding: utf-8 -*-
"""在断点两侧反复重排三类布局，按控件实际边界和内容核对顺序、间距与释放。"""

from itertools import combinations
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication, QLineEdit, QScrollArea, QWidget
from shiboken6 import isValid

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.layouts import CardGrid, DashboardGrid, Waterfall
from InstructionX_UIKit.theme import T
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import dispose, passive

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)



def settle():
    APP.sendPostedEvents(None, QEvent.LayoutRequest)
    APP.processEvents()
    APP.sendPostedEvents(None, QEvent.DeferredDelete)
    APP.processEvents()


def expected_rows(kind, width):
    if kind is DashboardGrid:
        if width < T("breakpoint.md"):
            return [1] * 9
        stats = [2, 2] if width < T("breakpoint.lg") else [4]
        return stats + [2, 2, 1]
    cols = 1 + sum(width >= T(f"breakpoint.{key}") for key in ("sm", "md", "lg"))
    if kind is Waterfall:
        cols = max(cols, 2)
    return [min(cols, 9 - i) for i in range(0, 9, cols)]


class ResponsiveContracts(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())

    def check_geometry(self, kind, view, cards, width):
        area = view.findChild(QScrollArea)
        self.assertEqual(area.horizontalScrollBar().maximum(), 0)
        self.assertTrue(all(view.isAncestorOf(c) and c.isVisible() for c in cards))
        for a, b in combinations(cards, 2):
            self.assertFalse(a.geometry().intersects(b.geometry()), (a.objectName(), b.objectName()))
        for card in cards:
            self.assertTrue(area.widget().rect().contains(card.geometry()), card.geometry())
        rows = {}
        for card in cards:
            rows.setdefault(card.y(), []).append(card)
        visual = [sorted(rows[y], key=lambda w: w.x()) for y in sorted(rows)]
        self.assertEqual([len(row) for row in visual], expected_rows(kind, width))
        self.assertEqual([card for row in visual for card in row], cards)
        if kind is DashboardGrid and width >= T("breakpoint.md"):
            self.assertGreater(cards[4].width(), cards[5].width())
            self.assertLessEqual(abs(cards[6].width() - cards[7].width()), 2)
            self.assertEqual(cards[8].width(), cards[5].geometry().right() - cards[4].x() + 1)
        else:
            sizes = [c.width() for c in cards]
            self.assertLessEqual(max(sizes) - min(sizes), 2)

    def exercise(self, kind):
        # 让被测控件作为宿主子项接收逻辑尺寸，不依赖显示器是否能容纳大窗口。
        host = QWidget()
        passive(host)
        self.addCleanup(dispose, host)
        host.resize(580, 420)
        view = kind(parent=host)
        assign = view.set_cards if kind is DashboardGrid else view.set_items
        cards = [QWidget(view) for _ in range(9)]
        for i, card in enumerate(cards):
            card.setFixedHeight(78)
            card.setObjectName(f"card_{i}")
        field = QLineEdit("保留输入内容", cards[3])
        changes = QSignalSpy(field.textChanged)
        destroyed = [QSignalSpy(card.destroyed) for card in cards]
        assign(cards)
        host.show()
        wait_for_scene(view.isVisible, "宿主展示布局")
        settle()
        field.setSelection(2, 2)
        self.assertEqual(field.selectedText(), "输入")
        widths = [T(f"breakpoint.{key}") + step for key in ("sm", "md", "lg", "xl")
                  for step in (-1, 0, 1)]
        for width in widths + widths[-2::-1]:
            with self.subTest(kind=kind.__name__, width=width):
                view.resize(width, 420)
                settle()
                self.assertEqual(view.width(), width)
                self.check_geometry(kind, view, cards, width)
                self.assertEqual((field.text(), field.selectedText()), ("保留输入内容", "输入"))
                self.assertEqual(changes.count(), 0)
                self.assertTrue(all(spy.count() == 0 for spy in destroyed))
        if kind is DashboardGrid:
            with self.assertRaises(ValueError):
                assign([*cards, QWidget(view)])
            settle()
            self.check_geometry(kind, view, cards, widths[0])
        assign([])
        settle()
        self.assertTrue(all(spy.count() == 1 for spy in destroyed))
        self.assertTrue(all(not isValid(card) for card in cards))
        fresh = QWidget(view)
        assign([fresh])
        settle()
        self.assertTrue(fresh.isVisible())
        self.assertTrue(view.isAncestorOf(fresh))

    def test_grid(self):
        self.exercise(CardGrid)

    def test_dashboard(self):
        self.exercise(DashboardGrid)

    def test_waterfall(self):
        self.exercise(Waterfall)


if __name__ == "__main__":
    unittest.main(verbosity=2)
