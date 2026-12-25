# -*- coding: utf-8 -*-
"""弹窗、引导、图标与标签页的翻译边界。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QToolButton, QWidget
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, set_language, set_translations, translate
from tests.perf.qt_window_check import checked_callbacks


from InstructionX_UIKit.components import (
    Alert, Carousel, Dialog, Drawer, PageHeader, Popconfirm, Rating, ResultView, Tabs, Tour,
)


def check_anchors():
    host = QWidget()
    anchor = QWidget(host)
    set_translations({"popconfirm.ok": "Proceed", "popconfirm.cancel": "Back"}, root=host)
    popup = Popconfirm(anchor, "允许操作")
    assert popup.ok_button().text() == "Proceed" and popup.cancel_button().text() == "Back"
    assert popup.parent() is None
    child = Popconfirm(popup.ok_button(), "二次确认")
    set_translations({"popconfirm.ok": "Go!"}, root=popup)
    assert child.ok_button().text() == "Go!"
    set_translations({"popconfirm.cancel": "Nope"}, root=host)
    assert child.cancel_button().text() == popup.cancel_button().text() == "Nope"
    other = QWidget()
    set_translations({"popconfirm.cancel": "Other"}, root=other)
    independent = Popconfirm(anchor, "单独指定父级", parent=host)
    anchor.setParent(other)
    assert child.cancel_button().text() == popup.cancel_button().text() == "Other"
    assert independent.cancel_button().text() == "Nope"
    delete(anchor)
    set_language("en")
    assert popup.ok_button().text() == "Go!" and child.cancel_button().text() == "Cancel"
    for widget in [other, host, popup, child]:
        delete(widget)
    set_language(None)
    print("[通过] 嵌套弹窗、跨窗口更换锚点、显式父级和锚点销毁")


def main():
    check_anchors()
    host = QWidget()
    dlg = Dialog(parent=host)
    fixed = Dialog(parent=host, title="对话框", ok_text="确定", cancel_text="")
    popup = Popconfirm(host, "操作", parent=host)
    drawer = Drawer(parent=host)
    alert = Alert(parent=host)
    header = PageHeader(parent=host)
    rating = Rating(parent=host)
    carousel = Carousel(parent=host)
    tabs = Tabs(parent=host)
    tabs.setTabsClosable(True)
    tabs.addTab(QWidget(tabs), "原文")
    _, close = tabs.tabBar()._close_button(0)
    tour = Tour(host)
    tour.add_step(header, "标题", "内容")
    tour.add_step(rating, "评分", "内容")
    tour.start()
    events = []
    tour.currentChanged.connect(events.append)
    set_language("en", root=host)
    assert dlg.windowTitle() == "Dialog" and dlg.close_button().accessibleName() == "Close"
    assert dlg.ok_button().text() == "OK" and dlg.cancel_button().text() == "Cancel"
    assert fixed.windowTitle() == "对话框" and fixed.ok_button().text() == "确定"
    assert fixed.cancel_button().text() == ""
    assert popup.ok_button().text() == "Confirm" and popup.cancel_button().text() == "Cancel"
    assert drawer._close_btn.accessibleName() == alert._close.accessibleName() == "Close"
    assert header._back.toolTip() == header._back.accessibleName() == "Back"
    assert rating._input.accessibleName() == "Rating"
    names = {btn.accessibleName() for btn in carousel.findChildren(QWidget)}
    assert {"Previous page", "Next page"} <= names
    assert close.toolTip() == close.accessibleName() == "Close tab 原文"
    assert tour._bubble._next.text() == "Next" and not events
    tour.next()
    assert tour._bubble._next.text() == "Finish" and events == [1]
    set_translations({"tour.finish": "End", "tour.counter": "{step} of {total}"}, root=tour)
    assert tour._bubble.counter().text() == "2 of 2" and tour._bubble._next.text() == "End"
    assert events == [1] and tour._bubble.title().text() == "评分"
    dlg.ok_button().setText("运行")
    dlg.set_title("指定标题")
    rating.setAccessibleName("质量")
    set_language(None, root=host)
    assert dlg.ok_button().text() == "运行" and dlg.windowTitle() == "指定标题"
    assert rating._input.accessibleName() == "质量" and close.toolTip() == "关闭标签 原文"
    scroll_left = tabs.tabBar().findChild(QToolButton, "ScrollLeftButton")
    scroll_right = tabs.tabBar().findChild(QToolButton, "ScrollRightButton")
    assert scroll_left.accessibleName() == "向左滚动"
    set_translations({"tab.scroll_left": "Earlier", "tab.scroll_right": "Later"}, root=tabs)
    assert scroll_left.accessibleName() == "Earlier" and scroll_right.accessibleName() == "Later"

    result = ResultView("404", parent=host)

    def frames():
        return (result.icon().grab().toImage(), popup._icon.pixmap().toImage(),
                alert._icon.pixmap().toImage())

    before = frames()
    set_translations({"result.status_code": "403", "feedback.info_symbol": "",
                      "feedback.warning_symbol": "?"}, root=host)
    assert all(x != y for x, y in zip(before, frames()))
    set_translations(None, root=host)
    assert before == frames()
    delete(host)
    print("[通过] 默认与显式按钮、图标语义、引导进度、调用方文案与局部模板")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
