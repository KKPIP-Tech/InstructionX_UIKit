# -*- coding: utf-8 -*-
"""媒体控件的读屏公告。"""

from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent
from PySide6.QtWidgets import QWidget


def _announce(widget: QWidget, text: str) -> None:
    """只有可见组件的离散状态变化才向已开启的读屏服务主动播报。"""
    if text and widget.isVisible() and QAccessible.isActive():
        QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(widget, text))
