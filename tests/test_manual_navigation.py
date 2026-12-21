# -*- coding: utf-8 -*-
"""手册的首页、结构、页内链接、阅读历史、代码复制与预览生命周期。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest.mock import patch

from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel
from shiboken6 import delete, isValid

from InstructionX_UIKit.theme import ThemeManager
from demo.main_window import MainWindow
from demo.manual.catalog import groups
from demo.manual.code import CodeSample
from tests.perf.qt_window_check import checked_callbacks


def settle():
    QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()


def check_home(w):
    assert w._current == "home" and set(w._page_cache) == {"home"}
    page = w._page_cache["home"]
    for width in (1080, 1440, 1240):
        w.resize(width, 800)
        settle()
        assert not page.horizontalScrollBar().maximum()
        for line in page.findChildren(QLabel):
            assert line.height() >= line.heightForWidth(line.width()), line.text()
    old = page.preview.wave.grab().toImage()
    page.preview.slider.setValue(54)
    assert old != page.preview.wave.grab().toImage()
    assert list(w._page_cache) == ["home"]
    scroll = page.verticalScrollBar()
    scroll.setValue(170)
    retained = scroll.value()
    assert retained > 0
    sidebar = w._sidebar
    for key, section in groups().items():
        header = sidebar._headers[key]
        QTest.keyClick(header.link, Qt.Key_Return)
        settle()
        assert w._current == section.route
        assert header.link.isChecked()
        assert all(not sidebar._items[item.key].isHidden() for item in section.topics)
        assert not w._page_cache[section.route].horizontalScrollBar().maximum()
    assert len(w._page_cache) == len(groups()) + 1
    for _ in groups():
        w.back()
    settle()
    assert w._current == "home" and scroll.value() == retained
    assert not w._back.isEnabled() and w._forward.isEnabled()
    w.forward()
    assert w._current == next(iter(groups().values())).route
    w._path.home.click()
    assert not w._forward.isEnabled()
    print("[通过] 首页、波形、全部分类、键盘选中、历史回退和滚动位置保留")


def check_code(w):
    w.navigate("start")
    settle()
    sample = next(s for s in w._stack._current.findChildren(CodeSample) if s._lesson)
    assert sample.toggle.isChecked()
    with patch.object(QApplication, "clipboard") as clipboard:
        sample.copy.click()
        clipboard.return_value.setText.assert_called_once_with(sample._lesson.source(runnable=True).rstrip())
        assert sample.copy.text() == "已复制"
        sample.toggle.click()
        assert sample.text.toPlainText() == sample._lesson.source()
        assert sample.copy.text() == "复制"
    sample.run.click()
    first = w._example_runner.preview
    settle()
    assert first.isVisible()
    sample.run.click()
    settle()
    assert not isValid(first)
    second = w._example_runner.preview
    second.close()
    settle()
    assert not isValid(second)
    print("[通过] 复制完整脚本、切换核心代码和重复打开时释放旧窗口")


def check_selections(w):
    sidebar = w._sidebar
    sidebar._search.setText("button")
    edit = sidebar._search
    QTest.keyClick(edit, Qt.Key_Down)
    entry = sidebar._results[0]
    QTest.keyClick(entry, Qt.Key_Down)
    second = sidebar._results[1]
    QTest.keyClick(second, Qt.Key_Return)
    assert w._current == second._page_key
    QTest.keyClick(edit, Qt.Key_Escape)
    settle()
    assert not edit.text()
    w.navigate("command_palette")
    settle()
    active = sidebar._items[w._current]
    assert active._active and active.visibleRegion().boundingRect().height() >= active.height() - 2
    w._path.group.click()
    assert w._current == "group/workspaces"
    w._nav_toggle.click()
    assert sidebar.isHidden()
    w._search()
    assert not sidebar.isHidden()
    for _ in range(70):
        w.navigate("start")
        w.navigate("home")
    assert len(w._history) <= 128
    print("[通过] 过滤、键盘选择、取消搜索、自动滚动定位、面包屑与历史容量")


def check_outline(w):
    w.resize(1440, 800)
    w.navigate("button")
    settle()
    outline = w._outline
    assert outline.isVisible() and not w._contents.isVisible()
    assert len(outline._connections) == 3
    page = w._stack._current
    for index, (caption, _) in enumerate(outline._anchors):
        link = outline._buttons[index]
        assert link.text() == caption
        QTest.keyClick(link, Qt.Key_Return)
        settle()
        assert link.isChecked() and outline._line == index, caption
    w.resize(1080, 720)
    settle()
    assert not outline.isVisible() and w._contents.isVisible()
    outline._actions[0].trigger()
    settle()
    assert outline._line == 0
    assert not page.horizontalScrollBar().maximum()
    w.resize(1440, 800)
    w.navigate("home")
    settle()
    assert len(outline._connections) == 2
    for caption in ("动画与图形", "编辑器与桌面集成", "动画与图形", "概览"):
        outline.jump(caption)
        settle()
        assert outline._anchors[outline._line][0] == caption
    assert outline._page.verticalScrollBar().value() == 0
    w.navigate("charts")
    settle()
    assert not outline.isVisible() and w._contents.isVisible()
    w.navigate("start")
    settle()
    assert outline.isVisible() and outline._page is w._stack._current
    page.verticalScrollBar().setValue(page.verticalScrollBar().maximum())
    settle()
    assert outline._line == 0
    print("[通过] 固定目录、窄屏菜单、画布宽度及切页解绑")


def check_page_geometry(w):
    theme = ThemeManager.instance()
    w.resize(1280, 800)
    w.navigate("tokens")
    settle()
    page = w._stack._current
    try:
        for mode in ("light", "dark"):
            w.navigate("showcase_workbench")
            settle()
            workbench = w._stack._current
            w.navigate("home")
            settle()
            theme.set_mode(mode)
            w.navigate("tokens")
            settle()
            before = page.geometry()
            assert page is w._stack._current and before == w._stack.rect()
            assert not w.grab().isNull()
            assert page.geometry() == before, (mode, page.geometry(), before)
            assert workbench.isHidden() and w._stack.layout().count() == 1
            w.back()
            w.back()
            settle()
            assert w._stack._current is workbench and workbench.isVisible()
        print("[通过] 亮暗两色抓取、回访时隐藏工作台不占当前页空间，返回仍使用原实例")
    finally:
        theme.set_mode("light")


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        window = MainWindow()
        window.setAttribute(Qt.WA_ShowWithoutActivating)
        try:
            window.show()
            settle()
            check_home(window)
            check_code(window)
            check_selections(window)
            check_outline(window)
            check_page_geometry(window)
        finally:
            window.close()
            delete(window)
            settle()


if __name__ == "__main__":
    main()
