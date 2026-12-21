# -*- coding: utf-8 -*-
"""独立预设窗口的断点行为、交互和子控件所有权。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea, QWidget
from shiboken6 import delete

from InstructionX_UIKit import layouts
from InstructionX_UIKit.components import LineEdit
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def settle():
    for _ in range(5):
        QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def resize(view, width, height=510):
    view.resize(width, height)
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.show()
    settle()
    assert view.width() == width, (view, view.size(), view.minimumSizeHint())
    for area in view.findChildren(QScrollArea):
        if area.isVisible():
            assert area.horizontalScrollBar().maximum() == 0, (view, area, width)


def check_top_nav():
    view = layouts.create_top_nav_bar(
        brand="工作区", menu_items=["所有", "最近", "收藏"],
        search_placeholder="搜索", user_text="林",
        cards=[(f"文档 {i}", "一行说明") for i in range(6)],
    )
    resize(view, 1050)
    assert isinstance(view.search_field, LineEdit)
    mark = QLabel("图标")
    assert view.set_brand_widget(mark) is None
    assert view.set_brand_widget(mark) is None and mark.isVisible()
    view.search_field.setText("文字")
    events = []
    button = view.menu_buttons[2]
    button.setCheckable(True)
    button.clicked.connect(lambda checked: events.append(checked))
    view.menu_buttons[1].setEnabled(False)
    button.setText("我的收藏")
    resize(view, 390)
    assert view._menu_more.isVisible() and not view.search_field.isVisible()
    assert view.findChild(QScrollArea).verticalScrollBar().maximum() > 0
    menu = view._menu_more.menu()
    menu.aboutToShow.emit()
    actions = menu.actions()
    assert actions[2].text() == "我的收藏"
    assert not actions[1].isEnabled()
    actions[2].trigger()
    assert events == [True] and button.isChecked()
    menu.aboutToShow.emit()
    assert actions[2].isChecked()
    resize(view, 640)
    assert button.isVisible() and not view.search_field.isVisible()
    resize(view, 768)
    assert view.search_field.isVisible() and view.search_field.text() == "文字"
    assert view.set_brand_widget(None) is mark and mark.isHidden() and not mark.parent()
    delete(mark)
    delete(view)
    view = layouts.TopNavBar(menu_items=["一条非常长的导航项"] * 15)
    resize(view, 1024)
    assert view._menu_more.isVisible() and not view.user_button and not view.search_field
    delete(view)


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    cases = [
        check_top_nav,
    ]
    with checked_callbacks():
        for check in cases:
            check()
            settle()
            print(f"[通过] {check.__name__}")


if __name__ == "__main__":
    main()
