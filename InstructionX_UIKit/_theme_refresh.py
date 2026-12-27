# -*- coding: utf-8 -*-
"""更新应用级样式后按父子顺序为已初始化的控件刷新一次。"""

from weakref import WeakKeyDictionary

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid


class DeferredStyle(QObject):
    """由页面宿主显式管理，未接入的控件和独立窗口仍然同步换肤。"""

    def __init__(self, page: QWidget):
        super().__init__(page)
        self.inactive = False
        self.pending = False
        self._updates = WeakKeyDictionary()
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
        updates, self._updates = self._updates, WeakKeyDictionary()
        for target, (method, args) in updates.items():
            if isValid(target):
                method(target, *args)


def defer_update(slot, *args) -> bool:
    """只合并显式挂起子树中的主题回调，每个接收者至多保存一次。

    调用方传入 QObject 的绑定方法及主题参数。只弱引用接收者，页面
    隐藏期间删除或替换的编辑器、文档等不会因待办刷新而延长生命周期。
    """
    target = slot.__self__
    current = target
    while current is not None:
        scope = getattr(current, "_uik_deferred_style", None)
        if scope is not None:
            if scope.inactive and current.isHidden():
                scope._updates[target] = (slot.__func__, args)
                return True
            return False
        if isinstance(current, QWidget) and current.isWindow() and not _closed_popup(current):
            break
        current = QObject.parent(current)
    return False


def _closed_popup(widget: QWidget) -> bool:
    # 关闭的选择列表也是顶层窗口。跟随所属控件刷新，确保下次展开前
    # 已有正确的行高。可见弹层与独立窗口仍走各自的顶层刷新入口。
    return (widget.windowType() in (Qt.Popup, Qt.ToolTip) and not widget.isVisible()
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
