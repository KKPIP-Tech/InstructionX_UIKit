# -*- coding: utf-8 -*-
"""两种独立草稿的页面行为、模拟提交和响应式排列。"""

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
from InstructionX_UIKit.components import AttachmentComposer, Button, CheckBox, ComboBox, SegmentedControl


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.resize(1080, 720)
    window.show()
    window.navigate("attachment_composer")
    page = window._page_cache["attachment_composer"]
    chips, cards = page.findChildren(AttachmentComposer)
    wait_for_scene(lambda: chips.isVisible() and cards.isVisible(), "两种布局")
    QTest.qWait(80)
    assert chips.presentation() == "chips" and cards.presentation() == "cards"
    assert chips.mapTo(page, chips.rect().center()).y() < cards.mapTo(page, cards.rect().topLeft()).y()
    assert page.horizontalScrollBar().maximum() == 0
    assert len(chips.attachments()) == len(cards.attachments()) == 4
    custom = next(x for x in page.findChildren(CheckBox) if x.text() == "替换工具栏控件")
    custom.click()
    assert isinstance(chips.tool_widget("add"), Button)
    assert isinstance(chips.tool_widget("mode"), ComboBox)
    assert isinstance(chips.tool_widget("model"), SegmentedControl)
    chips.tool_widget("add").click()
    chips.tool_widget("mode").setCurrentIndex(1)
    chips.tool_widget("model").set_current(2)
    saved = chips.draft(), cards.draft()
    assert chips.mode() == "编辑" and chips.model() == "长文分析"
    for _ in range(4):
        custom.click()
        app.processEvents()
        assert (chips.draft(), cards.draft()) == saved
    print("[通过] 切换工具栏时保留独立草稿及模式与模型选择")
    assert len(chips.attachments()) == 5
    assert len(cards.attachments()) == 4
    cards.files_received.emit(("样本/测试.txt", "样本/测试.txt"))
    assert len(cards.attachments()) == 5
    assert cards.attachments()[-1].name == "测试.txt"
    cards.set_text("核对")
    chips.set_text("独立草稿")
    assert cards.submit()
    assert cards.text() == "" and chips.text() == "独立草稿"
    assert len(cards.attachments()) == 5
    label = next(w for w in page.findChildren(QLabel) if w.accessibleName() == "附件操作结果")
    assert "模拟提交 2 字" in label.text()
    # 同一窗口折叠或展开手册侧栏，预览应依据可用空间重新排列且不重建编辑器。
    window.resize(1600, 840)
    QTest.qWait(130)
    for wide in (False, True, False):
        if wide != window._sidebar.isHidden():
            window._nav_toggle.click()
        QTest.qWait(100)
        beside = cards.mapTo(page, cards.rect().topLeft()).x() > chips.mapTo(page, chips.rect().topRight()).x()
        assert beside == wide and chips.text() == "独立草稿" and not page.horizontalScrollBar().maximum()
        if wide:
            assert all(c.width() >= c.sizeHint().width() for c in (chips, cards))
    window.resize(1820, 840)
    QTest.qWait(160)
    assert cards.mapTo(page, cards.rect().topLeft()).x() > chips.mapTo(page, chips.rect().topRight()).x()
    assert chips.text() == "独立草稿" and not page.horizontalScrollBar().maximum()
    next(b for b in page.findChildren(QPushButton) if b.text() == "恢复示例").click()
    assert not custom.isChecked() and chips.tool_widget("add") is chips._add
    assert len(chips.attachments()) == len(cards.attachments()) == 4
    assert not chips.text() and not cards.text()
    changes = []
    cards.attachments_changed.connect(lambda: changes.append(len(cards.attachments())))
    paths = tuple(f"样本/附件{i}.txt" for i in range(64))
    cards.files_received.emit(paths + paths)
    cards.files_received.emit(paths)
    assert changes == [68] and len(chips.attachments()) == 4
    window.navigate("tokens")
    assert not cards._frame_timer.isActive() and not chips._row._frame_timer.isActive()
    print("[通过] 两种附件布局、路径去重、草稿隔离、提交和示例恢复")
    delete(window)
    theme.toggle()
    app.processEvents()


if __name__ == "__main__":
    with checked_callbacks():
        main()
