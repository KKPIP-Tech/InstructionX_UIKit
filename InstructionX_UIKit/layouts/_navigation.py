# -*- coding: utf-8 -*-
"""窄布局的导航入口。展开时同步原按钮，选择时仍调用原按钮。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from ..i18n import bind_text
from ..components import DropdownButton
from ..theme import T


def compact_width(bar, *controls):
    """以收起后的可见项估算顶栏最小宽度，避免上一档尺寸阻止缩窗。"""
    layout = bar.layout()
    margins = layout.contentsMargins()
    width = margins.left() + margins.right()
    items = [control for control in controls if control is not None]
    for item in items:
        hint = item.minimumWidth() or item.minimumSizeHint().width()
        width += max(0, min(hint, item.maximumWidth()))
    return width + max(0, len(items) - 1) * layout.spacing()


class NavigationPane(QScrollArea):
    """分栏布局的可滚动导航，所有按钮保留独立焦点和选中状态。"""

    def __init__(self, names, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        items = QWidget(self)
        body = QVBoxLayout(items)
        body.setContentsMargins(*(T("space.2"),) * 4)
        body.setSpacing(T("space.1"))
        self.buttons = []
        for name in names:
            button = QToolButton(items)
            button.setText(name)
            button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.setMinimumHeight(T("layout.control.h.lg"))
            button.setCursor(Qt.PointingHandCursor)
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setChecked(not self.buttons)
            self.buttons.append(button)
            body.addWidget(button)
        body.addStretch(1)
        self.setWidget(items)
        self.setMinimumWidth(T("space.16") + T("space.10"))


class CompactMenu(DropdownButton):

    def __init__(self, buttons, parent=None):
        super().__init__(parent=parent)
        bind_text(self, "layout.menu")
        self._buttons = list(buttons)
        for button in self._buttons:
            action = self.menu().addAction(button.text())
            action.triggered.connect(button.click)
        self.menu().aboutToShow.connect(self._refresh)
        self._refresh()

    def _refresh(self):
        for action, button in zip(self.menu().actions(), self._buttons):
            action.setText(button.text())
            action.setIcon(button.icon())
            action.setEnabled(button.isEnabled())
            action.setCheckable(button.isCheckable())
            action.setChecked(button.isChecked())
