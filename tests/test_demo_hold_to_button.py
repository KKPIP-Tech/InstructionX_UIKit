# -*- coding: utf-8 -*-
"""长按确认示例的两种形态、设置联动和切页保护。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget, QLabel, QPushButton
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from demo.main_window import MainWindow
from InstructionX_UIKit.components import CheckBox, ColorPicker, HoldToButton, LineEdit, SegmentedControl


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.resize(1080, 720)
    window.show()
    window.navigate("hold_to_button")
    page = window._page_cache["hold_to_button"]
    publish, card, compact = page.findChildren(HoldToButton)
    wait_for_scene(lambda: card.isVisible() and compact.isVisible(), "两种形态")
    assert page.horizontalScrollBar().maximum() == 0
    next(w for w in page.findChildren(SegmentedControl)
         if w.accessibleName() == "长按时长").set_current(0)
    assert publish.color() != card.color()
    picker = page.findChild(ColorPicker)
    picker.set_color(Qt.yellow)
    assert compact.color() == picker.color() and card.color() != compact.color()
    for edit in page.findChildren(LineEdit):
        edit.setText(edit.accessibleName())
    assert compact.text() == "待机文案" and compact.holding_text() == "长按中文案"
    assert compact.done_text() == "完成文案"
    page.findChild(CheckBox).click()
    assert all(w.duration() == 800 and w.reduced_motion() for w in (publish, card, compact))
    label = next(w for w in page.findChildren(QLabel) if w.accessibleName() == "模拟操作结果")
    QTest.keyPress(card.button(), Qt.Key_Space)
    wait_for_scene(lambda: "海岸设计组" in label.text(), "模拟删除")
    QTest.keyRelease(card.button(), Qt.Key_Space)
    next(w for w in page.findChildren(QPushButton) if "重新体验" in w.text()).click()
    assert "尚未" in label.text()
    QTest.keyPress(compact.button(), Qt.Key_Return)
    wait_for_scene(lambda: compact.progress() > 0, "紧凑按钮计时")
    window.navigate("tokens")
    assert compact.phase() == "idle" and "已取消" in label.text()
    window.navigate("hold_to_button")
    assert compact.duration() == 800 and compact.progress() == 0
    print("[通过] 长按确认示例的独立反馈与切页保护")
    delete(window)
    theme.toggle()
    app.processEvents()


if __name__ == "__main__":
    with checked_callbacks():
        main()
