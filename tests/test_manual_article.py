# -*- coding: utf-8 -*-
"""交互示例、关联导航及接口面板的滚动定位与剪裁检查。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager
from demo.main_window import MainWindow
from demo.manual.primitives import Link
from demo.manual.examples import lessons
from tests.perf.qt_window_check import checked_callbacks


def settle():
    for _ in range(4):
        QApplication.processEvents()


def check_article(key, page):
    article = page.article
    assert article.topic.key == key
    assert article.key == key and article.sample._lesson is lessons()[key]
    assert article.jump("使用方法")
    settle()
    line = article.sample.mapTo(page.viewport(), QPoint()).y()
    assert -2 < line < page.height(), (key, line)
    assert not page.horizontalScrollBar().maximum(), (key, page.widget().minimumSizeHint())
    assert article.api is not None
    assert article.jump("接口参考")
    panel = article.api
    if len(panel.entries) > panel._BATCH:
        panel.more.click()
        settle()
        assert len(panel._drawn) == len(panel.entries)
    target = panel.entries[-1]
    assert panel.reveal(target.anchor)
    settle()
    assert panel._selected.member == target
    assert panel._detail.isVisible()
    rect = panel._selected
    y = rect.mapTo(page.viewport(), QPoint()).y()
    assert 0 <= y < page.height() - rect.height(), (key, y)
    assert not page.horizontalScrollBar().maximum()
    panel.search.clear()
    # 跳到辅助类型后，仅清空关键字仍保留类型筛选。先核对该类型，再看整页的信号。
    assert panel._drawn and all(row.member.owner == target.owner for row in panel._drawn)
    panel.owner.setCurrentIndex(0)
    panel.kind.setCurrentText("信号")
    settle()
    if panel.kind.currentText() == "信号":
        assert panel._drawn and all(row.member.kind == "信号" for row in panel._drawn)
    panel.search.setText("不存在的操作")
    settle()
    assert panel.empty.isVisible() and not panel._drawn
    panel.search.clear()
    panel.kind.setCurrentIndex(0)
    article.jump("概览")
    settle()
    for line in article._head.findChildren(QLabel):
        if line.wordWrap():
            assert line.height() >= line.heightForWidth(line.width()), (key, line.size())
    print(f"[通过] {key} 交互、方法、接口声明、筛选与锚点")


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    with checked_callbacks():
        w = MainWindow()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        try:
            w.resize(1080, 720)
            w.show()
            for key in ("button", "trace_waterfall", "attachment_composer", "dot_flow",
                        "table", "json_editor", "data_inspector", "command_palette",
                        "top_nav_bar", "chat_conversation", "desktop_contributions",
                        "showcase_workbench"):
                w.navigate(key)
                settle()
                check_article(key, w._page_cache[key])
            w.navigate("button")
            theme.toggle()
            article = w._page_cache["button"].article
            links = [b for b in article.root.findChildren(Link) if b.target == "hold_to_button"]
            assert links
            QTest.keyClick(links[0], Qt.Key_Return)
            assert w._current == "hold_to_button"
            w.back()
            assert w._current == "button" and article.root.isVisible()
        finally:
            w.close()
            delete(w)
            settle()


if __name__ == "__main__":
    main()
