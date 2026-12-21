# -*- coding: utf-8 -*-
"""更新应用级样式后按父子顺序为已初始化的控件刷新一次。"""

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid


class DeferredStyle(QObject):
    """由页面宿主显式管理，未接入的控件和独立窗口仍然同步换肤。"""

    def __init__(self, page: QWidget):
        super().__init__(page)
        self.inactive = False
        self.pending = False
        page._uik_deferred_style = self

    def suspend(self):
        """页面已经停止活动并隐藏。多次主题变化只需恢复一次。"""
        self.inactive = True

    def resume(self):
        """显示前同步刷新，避免先展示上一次主题的内容。"""
        self.inactive = False
        if self.pending:
            self.pending = False
            refresh_tree(self.parent())


def _closed_popup(widget: QWidget) -> bool:
    # 关闭的选择列表也是顶层窗口。跟随所属控件刷新，确保下次展开前
    # 已有正确的行高。可见弹层与独立窗口仍走各自的顶层刷新入口。
    return (widget.windowType() == Qt.Popup and not widget.isVisible()
            and widget.parentWidget() is not None)


def refresh_tree(root: QWidget) -> None:
    """每个窗口独立处理，包括有父控件的弹窗和浮动面板。"""
    pending = [root]
    change = QEvent(QEvent.StyleChange)
    while pending:
        widget = pending.pop()
        if not isValid(widget):
            continue
        scope = getattr(widget, "_uik_deferred_style", None)
        if scope is not None and scope.inactive and widget.isHidden():
            scope.pending = True
            continue
        # 第一次显示前尚未初始化的控件由 Qt 正常完成 polish。
        if widget.testAttribute(Qt.WA_WState_Polished):
            QWidget.style(widget).polish(widget)
            if not isValid(widget):
                continue
            change.accept()
            QApplication.sendEvent(widget, change)
            if not isValid(widget):
                continue
        for child in widget.findChildren(QWidget, options=Qt.FindDirectChildrenOnly):
            if not child.isWindow() or _closed_popup(child):
                pending.append(child)


def replace_sheet(app: QApplication, sheet: str) -> None:
    """只在同一 Fusion 基础风格上更新非空全局样式表。"""
    # Qt 6.11 默认会从每个已有样式的控件递归更新整棵子树。
    # 先结束上一轮应用样式，再用公开的 QStyle 接口逐个刷新窗口，
    # 避免嵌套层级越深，同一个叶子控件收到的 StyleChange 越多。
    style = app.style()
    style.unpolish(app)
    try:
        app.setStyleSheet(sheet)
    finally:
        if isValid(style):
            style.polish(app)
    for window in app.topLevelWidgets():
        if isValid(window) and not _closed_popup(window):
            refresh_tree(window)
