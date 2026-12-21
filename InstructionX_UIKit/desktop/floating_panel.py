# -*- coding: utf-8 -*-
"""无模态浮动面板容器。"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QScreen
from PySide6.QtWidgets import QDialog, QVBoxLayout, QWidget

from InstructionX_UIKit.theme import T
from ._window_geometry import restore_client_geometry
from .screen_adaptation import set_screen_adaptation

__all__ = ["FloatingPanel"]


class FloatingPanel(QDialog):
    """承载调用方 QWidget 的无模态浮动面板。

    面板不创建业务内容，关闭时只发出 ``closed`` 信号。几何状态使用四元组
    保存，宿主可以自行决定如何持久化。
    """

    closed = Signal()

    def __init__(self, title: str = "", content: QWidget | None = None, parent=None):
        flags = Qt.Tool | Qt.WindowTitleHint | Qt.WindowCloseButtonHint
        super().__init__(parent, flags)
        set_screen_adaptation(self)
        self.setModal(False)
        self.setWindowTitle(str(title))
        self._content: QWidget | None = None
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(
            T("space.4"), T("space.4"), T("space.4"), T("space.4")
        )
        self._layout.setSpacing(T("space.2"))
        if content is not None:
            self.set_content(content)

    def set_content(self, content: QWidget | None) -> QWidget | None:
        """替换内容并返回旧内容，旧内容会解除父级关系。"""
        if content is not None and not isinstance(content, QWidget):
            raise TypeError("浮动面板内容必须是 QWidget 或 None")
        old = self._content
        if old is not None:
            self._layout.removeWidget(old)
            old.setParent(None)
        self._content = content
        if content is not None:
            content.setParent(self)
            self._layout.addWidget(content)
        return old

    def content(self) -> QWidget | None:
        """返回当前内容 QWidget。"""
        return self._content

    def geometry_state(self) -> tuple[int, int, int, int]:
        """返回当前窗口几何四元组。"""
        rect = self.geometry()
        return rect.x(), rect.y(), rect.width(), rect.height()

    def restore_geometry(
        self,
        geometry: Sequence[int],
        *,
        screen: QScreen | None = None,
    ) -> bool:
        """恢复几何四元组并限制在目标屏幕可用区域内。"""
        if (not isinstance(geometry, Sequence)
                or isinstance(geometry, (str, bytes, bytearray)) or len(geometry) != 4):
            return False
        try:
            x, y, width, height = (int(value) for value in geometry)
        except (TypeError, ValueError, OverflowError):
            return False
        if width <= 0 or height <= 0:
            return False
        restore_client_geometry(self, (x, y, width, height), screen)
        return True

    def show_panel(self) -> None:
        """以无模态方式显示并激活面板。"""
        self.setModal(False)
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self.closed.emit()
        super().closeEvent(event)
