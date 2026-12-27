# -*- coding: utf-8 -*-
"""组合工作台底栏。行号不参与复制，文本高亮与 UIKit 编辑器使用相同的语言服务。"""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QTextBlockFormat, QTextCursor, QTextOption
from PySide6.QtWidgets import QFrame, QSizePolicy, QTextEdit

from InstructionX_UIKit.code_editor import create_engine, syntax_palette
from InstructionX_UIKit.theme import T, ThemeManager
from InstructionX_UIKit.tokens import MONO_FAMILY, TokenState


class UsageView(QTextEdit):
    def __init__(self, parent, en):
        super().__init__(parent)
        self.setObjectName("workbenchCode")
        self.setAccessibleName("Python example" if en else "Python 用法")
        self.setReadOnly(True)
        self.setAcceptRichText(False)
        self.setUndoRedoEnabled(False)
        self.setTabChangesFocus(True)
        # 浮窗停靠或跨屏缩窄时只折行显示，复制仍得到原始 Python 代码。
        self.setLineWrapMode(QTextEdit.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setFrameShape(QFrame.NoFrame)
        self.setMinimumHeight(T("space.12"))
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self._compact = None
        self._set_density()
        self.document().setDocumentMargin(T("space.05"))
        self.engine = create_engine(self.document(), "python")
        self.engine.set_palette(syntax_palette(ThemeManager.instance().effective_mode))
        ThemeManager.instance().theme_changed.connect(self.viewport().update)

    def _set_density(self):
        compact = self.width() < T("breakpoint.md")
        if compact == self._compact:
            return
        self._compact = compact
        size = T("font.md" if compact else "font.lg")
        self.setStyleSheet(
            "QTextEdit#workbenchCode { background: transparent; border: none; padding: 0px;"
            f"font-family: {MONO_FAMILY}; font-size: {size}px; }}")
        self._format_blocks()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._set_density()

    def display(self, source):
        if self.toPlainText() == source:
            return
        self.setPlainText(source)
        self._format_blocks()
        self.moveCursor(QTextCursor.Start)

    def _format_blocks(self):
        cursor = QTextCursor(self.document())
        cursor.select(QTextCursor.Document)
        fmt = QTextBlockFormat()
        fmt.setLeftMargin(T("space.6") if self._compact else T("space.8") + T("space.05"))
        height = T("space.4") + T("space.05") if self._compact else T("space.5")
        fmt.setLineHeight(max(height, self.fontMetrics().height()),
                          QTextBlockFormat.FixedHeight.value)
        cursor.mergeBlockFormat(fmt)

    def paintEvent(self, event):
        super().paintEvent(event)
        doc = self.document()
        block = doc.firstBlock()
        layout = doc.documentLayout()
        y = self.verticalScrollBar().value()
        with QPainter(self.viewport()) as painter:
            painter.setPen(QColor(T("color.text.secondary")))
            painter.setFont(TokenState.instance().font("xs", "regular"))
            while block.isValid():
                rect = layout.blockBoundingRect(block)
                # 同一段可以有多行，行号只对齐第一行。
                area = QRectF(0, rect.top() - y, T("space.4"), block.blockFormat().lineHeight())
                painter.drawText(area, Qt.AlignVCenter | Qt.AlignRight, str(block.blockNumber() + 1))
                block = block.next()
