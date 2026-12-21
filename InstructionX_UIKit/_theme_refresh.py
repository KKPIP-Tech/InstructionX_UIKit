# -*- coding: utf-8 -*-
"""更新应用级样式后按父子顺序为已初始化的控件刷新一次。"""

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid


def refresh_tree(root: QWidget) -> None:
    """每个窗口独立处理，包括有父控件的弹窗和浮动面板。"""
    pending = [root]
    change = QEvent(QEvent.StyleChange)
    while pending:
        widget = pending.pop()
        if not isValid(widget):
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
            if not child.isWindow():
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
        refresh_tree(window)
