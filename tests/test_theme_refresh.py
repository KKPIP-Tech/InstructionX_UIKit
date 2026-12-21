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


def check_documents(app, theme):
    from demo.main_window import MainWindow
    from demo.manual.code import CodeText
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
        window.navigate("home")
        with patch.object(doc, "_render", wraps=doc._render) as render:
            for _ in range(3):
                theme.toggle()
                app.processEvents()
            assert not render.called
            window.navigate("markdown_view")
            render.assert_called_once_with()
            assert highlighter._formats["keyword"].foreground().color() == QColor(T("color.primary"))
        window.navigate("home")
        extra = MarkdownView("临时内容", parent=page)
        theme.toggle()
        delete(extra)
        window.navigate("markdown_view")
        assert not page._uik_deferred_style._updates
        print("[通过] 隐藏文档合并重排与配色，期间删除的控件不会被重新调用")
    finally:
        window.close()
        delete(window)
        theme.set_mode("light")


def check_editor(app, theme):
    from demo.main_window import MainWindow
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
        check_documents(app, theme)
        check_editor(app, theme)


if __name__ == "__main__":
    main()
