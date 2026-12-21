# -*- coding: utf-8 -*-
"""换肤只刷新一次嵌套控件，核对窗口、菜单、隐藏控件和独立样式。"""

import os
from pathlib import Path
import sys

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


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    with checked_callbacks():
        check_refresh(app, theme)


if __name__ == "__main__":
    main()
