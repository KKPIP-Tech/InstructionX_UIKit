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
from PySide6.QtGui import QFontMetrics
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel
from shiboken6 import delete, isValid

from InstructionX_UIKit.theme import T, ThemeManager
from InstructionX_UIKit.tokens import TokenState
from demo.main_window import MainWindow
from demo.manual.catalog import groups, sections
from demo.manual.overview import _TopicRow
from demo.manual.primitives import Link
from demo.manual.showcase import examples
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
    routes = [row.target for row in page.findChildren(_TopicRow) if row.target.startswith("group/")]
    assert routes == [group.route for group in groups().values()]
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


def check_advanced(w):
    w.navigate("home")
    advanced = groups()["advanced"]
    link = next(b for b in w._stack._current.findChildren(Link) if b.target == advanced.route)
    link.click()
    settle()
    page = w._stack._current
    assert w._current == advanced.route and w._path.title.text() == "高级组件"
    rows = {row.target: row for row in page.findChildren(_TopicRow)}
    from demo.chart_lab.atlas.browse import TOPICS
    categories = ["charts#category/" + item.key for item in TOPICS]
    assert len(categories) == 12
    assert list(rows) == ([t.key for t in advanced.topics] + categories
                          + [entry.route for entry in examples("charts")])
    sidebar = w._sidebar
    cache = set(w._page_cache)
    for term, items in [
        ("高级组件", advanced.topics), ("advanced", advanced.topics),
        ("Advanced Components", advanced.topics),
        *((name, items) for _, name, items in sections(advanced)),
    ]:
        sidebar._search.setText(term)
        assert tuple(item.topic for item in sidebar._results) == items, term
        assert sidebar._count.text() == f"{len(items)} 个条目"
    for term, position in (
        ("高级组件", ""), ("复合输入", "composite"), ("advanced", ""),
        ("日志与任务", "activity"), ("图形与节点", "graphics"), ("代码与文档", "editors"),
    ):
        sidebar._search.setText(term)
        QTest.keyClick(sidebar._search, Qt.Key_Return)
        settle()
        assert w._current == advanced.route and w._location == position, term
        assert w._stack._current is page and not sidebar._search.text()
        if position:
            assert w._outline._anchors[w._outline._line][0] == page.locations[position]
    assert set(w._page_cache) == cache
    w.navigate(advanced.route)
    settle()
    for width in (1080, 1440):
        w.resize(width, 740)
        settle()
        assert not page.horizontalScrollBar().maximum()
        assert (rows["charts"].y() == rows["line_primitive"].y()) == (width == 1440)
        page.verticalScrollBar().setValue(135)
        for route, position in (
            ("group/charts", "examples/charts"), ("group/blueprint", "graphics"),
            ("group/code_editor", "editors"), ("group/activity", "activity"),
        ):
            w.navigate(route)
            settle()
            assert w._stack._current is page and w._location == position
            assert w._outline._anchors[w._outline._line][0] == page.locations[position]
            w.back()
            settle()
            assert not w._location and page.verticalScrollBar().value() == 135
    sidebar._search.setText("复合输入")
    QTest.keyClick(sidebar._search, Qt.Key_Down)
    QTest.keyClick(sidebar._results[0], Qt.Key_Return)
    settle()
    assert w._current == "attachment_composer"
    w.back()
    settle()
    rows["attachment_composer"].click()
    settle()
    assert w._current == "attachment_composer" and w._path.group.text() == "高级组件"
    assert sidebar._items[w._current]._active
    w._path.group.click()
    settle()
    assert w._stack._current is page
    w.back()
    assert w._current == "attachment_composer"
    w.forward()
    assert w._stack._current is page
    w.navigate("home")
    print("[通过] 高级组件的分区、分类检索、旧链接、响应式索引、面包屑与历史")


def check_labels(w):
    w.resize(1440, 900)
    w.navigate("group/advanced")
    settle()
    for link in w._outline._buttons:
        if link.isVisible():
            assert link.sizeHint().width() <= link.width() + T("space.05"), link.text()
    sidebar = w._sidebar
    if sidebar._expanded:
        sidebar._fold_all.click()
    sidebar._fold_all.click()
    settle()
    ts = TokenState.instance()
    for key, item in sidebar._items.items():
        available = item.width() - T("layout.nav.pad_x") - T("space.2")
        name = QFontMetrics(ts.font("md", "semibold"), item).horizontalAdvance(item._name)
        detail = QFontMetrics(ts.font("sm"), item).horizontalAdvance(item._subtitle)
        pair = name + detail + (T("space.2") if detail else 0)
        assert max(name, detail) <= available, key
        assert item._stacked == (pair > available), (key, pair, available)
        if item._stacked:
            assert item.height() >= T("space.12"), key
    entry = sidebar._items["attachment_composer"]
    normal = entry.height()
    sidebar._search.setText("set_tool_widget")
    settle()
    assert entry.match and entry.height() > normal
    sidebar._search.clear()
    settle()
    assert entry.height() == normal
    sidebar._fold_all.click()
    w.navigate("home")
    print("[通过] 侧栏中英文名称根据可用宽度折行，接口提示和分类大纲均有独立空间")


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
    for caption in ("数据与高级组件", "桌面与集成", "布局与动画", "常用组件", "概览"):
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
            check_advanced(window)
            check_labels(window)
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
