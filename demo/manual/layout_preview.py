# -*- coding: utf-8 -*-
"""在同一个布局实例上切换可用宽度，保留输入、选择和滚动位置。"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from InstructionX_UIKit.components import SegmentedControl
from InstructionX_UIKit.theme import T, ThemeManager
from InstructionX_UIKit.tokens import Breakpoint

from .primitives import column, ink, label


class _Stage(QWidget):
    """预览的宽度独立于内部控件的 sizeHint，窄屏按实际可用宽度收缩。"""

    def __init__(self, parent, content, height, readout):
        super().__init__(parent)
        self.content = content
        self.content.setParent(self)
        self.readout = readout
        self.requested_width = 0
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setFixedHeight(height + 2)
        ThemeManager.instance().theme_changed.connect(self.update)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def fit(self):
        available = max(1, self.width() - 2)
        width = min(self.requested_width or available, available)
        self.content.setGeometry((self.width() - width) // 2, 1, width, self.height() - 2)
        actual = self.content.width()
        self.readout.setText(f"{actual} px   ·   {Breakpoint.from_width(actual)}")
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        area = self.content.geometry()
        painter.fillRect(self.rect(), ink("bg.subtle"))
        painter.fillRect(area, ink("bg.base"))
        painter.setPen(ink("border"))
        painter.drawRect(area.adjusted(-1, -1, 0, 0))
        painter.end()


class LayoutPreview(QWidget):
    """真实布局的操作区。分段控件使用 Qt 逻辑像素，读数始终显示当前断点。"""

    section_title = "交互示例"

    def __init__(self, content, height):
        super().__init__()
        self.content = content
        self._widths = (0, T("breakpoint.md"), 390)
        body = column(self, "space.3")
        tools = QHBoxLayout()
        tools.setSpacing(T("layout.gutter"))
        tools.addWidget(label(self, "预览宽度", "md", "medium"))
        self.control = SegmentedControl(
            ["自适应", *(f"{w} px" for w in self._widths[1:])], parent=self,
        )
        self.control.setAccessibleName("预览宽度上限")
        tools.addWidget(self.control, 0, Qt.AlignLeft)
        tools.addStretch(1)
        self.readout = label(self, "", "md", role="secondary")
        self.readout.setToolTip("布局实际宽度和当前断点，单位为逻辑像素")
        tools.addWidget(self.readout)
        body.addLayout(tools)
        self.stage = _Stage(self, content, height, self.readout)
        body.addWidget(self.stage)
        self.control.currentChanged.connect(self._switch_width)

    def _switch_width(self, index):
        self.stage.requested_width = self._widths[index]
        self.stage.fit()
