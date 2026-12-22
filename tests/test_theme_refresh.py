# -*- coding: utf-8 -*-
"""换肤只刷新一次嵌套控件，核对窗口、菜单、隐藏控件和独立样式。"""

import os
from pathlib import Path
import sys
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QFrame, QMenu, QVBoxLayout, QWidget
from shiboken6 import delete

from InstructionX_UIKit.components import Button, ComboBox, LineEdit
from InstructionX_UIKit.theme import T, ThemeManager, set_font
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene


class Seen(QWidget):
    """统计实际投递到控件的样式通知。"""

    def __init__(self, parent=None, *, window=False):
        self.changes = 0
        super().__init__(parent, Qt.Window if window else Qt.Widget)

    def changeEvent(self, event):
        if event.type() == QEvent.StyleChange:
            self.changes += 1
        super().changeEvent(event)


def panel(parent):
    root = QFrame(parent)
    # 新旧面板叠放，同一指针只能悬停在上层。两者均按静止状态逐像素对照。
    root.setAttribute(Qt.WA_TransparentForMouseEvents)
    layout = QVBoxLayout(root)
    layout.addWidget(Button("新建", variant="primary", parent=root))
    layout.addWidget(LineEdit("已输入的中文", parent=root))
    layout.addWidget(ComboBox(["第一项", "第二项"], parent=root))
    layout.addWidget(Button("不可用", parent=root))
    layout.itemAt(3).widget().setDisabled(True)
    root.resize(264, 190)
    root.setFocusPolicy(Qt.StrongFocus)
    return root


def check_refresh(app, tm):
    window = Seen()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.resize(300, 220)
    chain = [window]
    for _ in range(20):
        item = Seen(chain[-1])
        item.resize(280, 200)
        chain.append(item)
    content = panel(item)
    popup = QMenu(content)
    popup.addAction("操作")
    popup.ensurePolished()
    dialog = Seen(content, window=True)
    dialog.ensurePolished()
    hidden = Seen(content)
    hidden.ensurePolished()
    hidden.hide()
    caption = LineEdit("保留字号", parent=hidden)
    set_font(caption, "title.lg", "medium")
    caption.ensurePolished()
    window.show()
    try:
        wait_for_scene(window.windowHandle().isExposed, "嵌套控件宿主显示")
        app.processEvents()
        watched = [*chain, hidden, dialog]
        for mode in ("dark", "light", "dark", "light"):
            for widget in watched:
                widget.changes = 0
            tm.set_mode(mode)
            app.processEvents()
            for widget in watched:
                assert widget.changes == 1, (mode, widget.changes)
                assert widget.palette().color(QPalette.Window) == QColor(T("color.bg.base"))
            assert caption.font().pixelSize() == T("font.title.lg")
            assert popup.font().families() == app.font().families()
            assert popup.palette().color(QPalette.Window) == QColor(T("color.bg.elevated"))
            baseline = panel(item)
            baseline.show()
            try:
                app.processEvents()
                content.setFocus()
                baseline.setFocus()
                window.setFocus()
                assert baseline.grab().toImage() == content.grab().toImage(), mode
            finally:
                delete(baseline)
        print("[通过] 嵌套二十层、隐藏控件与独立窗口每轮各收一次样式通知，像素与新建控件一致")
    finally:
        window.close()
        delete(window)


def check_pages(app, theme):
    from demo.main_window import MainWindow
    from demo.manual.catalog import topics

    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.resize(1360, 800)
    window.show()
    window.navigate("line_edit")
    page = window._stack._current
    edit = page.findChild(LineEdit)
    edit.setText("切换前的草稿")
    combo = ComboBox(["首项", "中间", "末项"], parent=page)
    combo.ensurePolished()
    view = combo.view()
    observer = Seen(view)
    observer.ensurePolished()
    observer.hide()
    probe = Seen(page)
    probe.ensurePolished()
    floating = Seen(page, window=True)
    floating.setAttribute(Qt.WA_ShowWithoutActivating)
    floating.show()
    try:
        for key in list(topics())[3:14]:
            window.navigate(key)
            app.processEvents()
        window.navigate("button")
        app.processEvents()
        active = Seen(window._stack._current)
        active.ensurePolished()
        observer.changes = active.changes = floating.changes = probe.changes = 0
        original = page.verticalScrollBar()
        original.setValue(min(original.maximum(), 125))
        position = original.value()
        for i in range(3):
            window._theme_seg.set_current(1 - window._theme_seg.current(), animate=False)
            app.processEvents()
            assert probe.changes == observer.changes == 0
            for widget in (active, floating):
                assert widget.changes == i + 1
                assert widget.palette().color(QPalette.Window) == QColor(T("color.bg.base"))
        window.navigate("line_edit")
        # 在显示调用返回的同一时刻核对颜色，不能靠下一轮定时器再补刷新。
        assert window._stack._current is page
        assert probe.changes == observer.changes == 1
        assert view.palette().color(QPalette.Text) == QColor(T("color.text.primary"))
        assert edit.text() == "切换前的草稿"
        assert edit.palette().color(QPalette.Text) == QColor(T("color.text.primary"))
        app.processEvents()
        assert original.value() == position
        window.back()
        window.forward()
        assert probe.changes == 1
        print("[通过] 隐藏页合并换肤，活动页和独立窗口即时刷新，返回时保留草稿和阅读位置")
    finally:
        floating.close()
        window.close()
        delete(window)
        theme.set_mode("light")


def check_local_styles(app, theme):
    from demo.main_window import _Stacked
    from InstructionX_UIKit.components import (
        BudgetSliderGroup, BudgetSpec, NavMenu, Pagination, Tabs,
    )

    def controls(parent):
        tabs = Tabs(parent=parent)
        tabs.addTab(QWidget(tabs), "第一页")
        tabs.addTab(QWidget(tabs), "第二页")
        tabs.setCurrentIndex(1)
        nav = NavMenu(parent=parent)
        nav.add_item("a", "事项")
        nav.set_current("a")
        pages = Pagination(total=240, parent=parent)
        pages.set_current(4)
        pages.set_show_jumper(True)
        pages._jump_edit.setText("6")
        sliders = BudgetSliderGroup(specs=[BudgetSpec("保留数值", value=24)], parent=parent)
        return tabs, nav, pages, sliders

    stack = _Stacked()
    page = stack.addWidget(QWidget(stack))
    other = stack.addWidget(QWidget(stack))
    items = controls(page)
    layout = QVBoxLayout(page)
    for widget in items:
        layout.addWidget(widget)
    stack.setCurrentWidget(page)
    stack.setAttribute(Qt.WA_ShowWithoutActivating)
    stack.show()
    app.processEvents()
    original = [widget.styleSheet() for widget in items]
    stack.setCurrentWidget(other)
    try:
        for _ in range(3):
            theme.toggle()
            app.processEvents()
            assert [widget.styleSheet() for widget in items] == original
        stack.setCurrentWidget(page)
        for widget, fresh, before in zip(items, controls(other), original):
            assert widget.styleSheet() == fresh.styleSheet() != before, type(widget)
        tabs, nav, pages, sliders = items
        assert tabs.currentIndex() == 1 and nav.current() == "a"
        assert pages.current() == 4 and pages._jump_edit.text() == "6"
        assert sliders.values() == [24]
        theme.toggle()
        assert [widget.styleSheet() for widget in items] == original
        print("[通过] 局部样式返回时与新建实例一致，保留标签、导航、跳页草稿和预算数值")
    finally:
        stack.close()
        delete(stack)
        theme.set_mode("light")


def check_documents(app, theme):
    # 窗口测试沿用 Demo 入口的 Mermaid 本机渲染配置。
    from main import MainWindow
    from demo.manual.code import CodeText
    from demo.pages.display import _StreamExample
    from InstructionX_UIKit.components import MarkdownView

    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.show()
    try:
        window.navigate("markdown_view")
        app.processEvents()
        page = window._stack._current
        doc = page.findChild(MarkdownView)
        highlighter = page.findChild(CodeText)._color
        streams = page.findChildren(_StreamExample)
        assert len(streams) == 2
        wait_for_scene(lambda: all(view.markdown() for view in streams), "两段文档开始追加")
        window.navigate("home")
        before = [view.markdown() for view in streams]
        assert all(not view._timer.isActive() for view in streams)
        with patch.object(doc, "_render", wraps=doc._render) as render:
            for _ in range(3):
                theme.toggle()
                app.processEvents()
            assert not render.called
            assert before == [view.markdown() for view in streams]
            window.navigate("markdown_view")
            render.assert_called_once_with()
            assert highlighter._formats["keyword"].foreground().color() == QColor(T("color.primary"))
        wait_for_scene(
            lambda: all(len(v.markdown()) > len(s) for v, s in zip(streams, before)),
            "文档续播")
        assert all(v.markdown().startswith(s) for v, s in zip(streams, before))
        window.showMinimized()
        wait_for_scene(lambda: all(not v._timer.isActive() for v in streams), "最小化暂停文档")
        window.showNormal()
        wait_for_scene(lambda: all(v._timer.isActive() for v in streams), "还原继续文档")
        stream = streams[0]
        stream.replay()
        assert not stream.markdown() and stream._timer.isActive()
        for _ in range(len(stream._sample)):
            if not stream._timer.isActive():
                break
            stream._tick()
        assert stream.markdown() == stream._sample and not stream._timer.isActive()
        window.navigate("home")
        extra = MarkdownView("临时内容", parent=page)
        theme.toggle()
        delete(extra)
        window.navigate("markdown_view")
        assert not page._uik_deferred_style._updates
        assert not stream._timer.isActive() and stream.markdown() == stream._sample
        print("[通过] 文档隐藏时合并换肤，暂停流式示例，恢复后续播，播放结束不重启")
    finally:
        window.close()
        delete(window)
        theme.set_mode("light")


def check_pictures(app, theme):
    from demo.main_window import MainWindow
    from demo.manual.examples.display import image_view
    from InstructionX_UIKit import get_icon
    from InstructionX_UIKit.components import Avatar, Carousel, ImageView

    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.show()

    def visit(key):
        window.navigate(key)
        app.processEvents()
        return window._stack._current

    preview = image_view()
    try:
        preview.clicked.emit()
        avatar = next(a for a in visit("avatar").findChildren(Avatar) if not a._pixmap.isNull())
        views = visit("image_view").findChildren(ImageView)
        image = next(v for v in views if not v.is_failed())
        failed = next(v for v in views if v.is_failed())
        carousel = visit("carousel").findChild(Carousel)
        carousel.go_to(1)
        wait_for_scene(lambda: not carousel.page(0).isVisible(), "轮播第二屏")
        for mode in ("dark", "light"):
            visit("home")
            before = avatar._pixmap.cacheKey(), image.pixmap().cacheKey()
            theme.set_mode(mode)
            app.processEvents()
            assert before == (avatar._pixmap.cacheKey(), image.pixmap().cacheKey())
            primary = T("color.primary")
            heart = get_icon("heart", size=96, color=primary).pixmap(96, 96)
            assert preview.pixmap().toImage() == heart.toImage()
            visit("avatar")
            visit("image_view")
            for pixmap in (avatar._pixmap, image.pixmap()):
                assert pixmap.toImage().pixelColor(0, 0) == QColor(primary)
            assert failed.is_failed()
            visit("carousel")
            assert carousel.current_index() == 1 and carousel.page(1).isVisible()
            assert carousel.grab().toImage().pixelColor(30, 30) == QColor(T("color.success.subtle"))
        print("[通过] 仅刷新手册插图，保留失败占位、独立图片选择和轮播位置")
    finally:
        delete(preview)
        window.close()
        delete(window)
        theme.set_mode("light")


def check_editor(app, theme):
    from demo.main_window import MainWindow
    from demo.pages.code_editor import EditorDemoPage
    from InstructionX_UIKit.code_editor import CodeEditor
    from InstructionX_UIKit.code_editor.highlight import HighlightEngine
    from InstructionX_UIKit.code_editor.panels import FindReplaceBar

    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.show()
    try:
        window.navigate("json_editor")
        app.processEvents()
        page = window._stack._current
        editor = page.findChild(CodeEditor)
        editor.set_text('{"name": "保留输入"}')
        bar = editor.findChild(FindReplaceBar)
        colors = editor.findChild(HighlightEngine)
        previous = colors._palette.copy()
        sheet = bar.styleSheet()
        window.navigate("button")
        theme.toggle()
        app.processEvents()
        assert colors._palette == previous and bar.styleSheet() == sheet
        window.navigate("json_editor")
        assert colors._palette != previous
        assert bar.styleSheet() != sheet and T("color.bg.elevated") in bar.styleSheet()
        assert "保留输入" in editor.text()
        print("[通过] 编辑器高亮、查找面板合并更新，显示时恢复当前主题和编辑内容")

        window.resize(1080, 800)
        window.navigate("code_editor")
        demo = window._stack._current.findChild(EditorDemoPage)
        status = demo.status_diag
        demo.inject_diagnostics()
        for mode in ("light", "dark"):
            window.navigate("home")
            theme.set_mode(mode)
            window.navigate("code_editor")
            app.processEvents()
            for part in (demo.status_pos, demo.status_sel, status, demo.status_lang,
                         demo.status_indent, demo.status_enc):
                assert part.width() > 0 and part.text() and part.display_text() == part.text()
            assert not window._stack._current.horizontalScrollBar().maximum()
            assert status.font() == demo.status_pos.font() and "1 错误" in status.text()
            # 抗锯齿边缘允许少量混色，至少应有笔画接近当期错误色。
            ink = QColor(T("color.danger")).getRgb()[:3]
            image = status.grab().toImage()
            assert any(
                max(abs(a - b) for a, b in zip(ink, image.pixelColor(x, y).getRgb()[:3])) < 24
                for y in range(image.height()) for x in range(image.width())
            ), mode
        demo._toggle_bp_at_cursor()
        assert status.text().startswith("断点") and status._tone is None
        demo.clear_diagnostics()
        assert status.text() == "无诊断" and status.font() == demo.status_pos.font()
        print("[通过] 状态栏不截字，错误色跟随当前主题，断点和清除状态保留等宽字体")
    finally:
        window.close()
        delete(window)
        theme.set_mode("light")


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    with checked_callbacks():
        check_refresh(app, theme)
        check_pages(app, theme)
        check_local_styles(app, theme)
        check_documents(app, theme)
        check_pictures(app, theme)
        check_editor(app, theme)


if __name__ == "__main__":
    main()
