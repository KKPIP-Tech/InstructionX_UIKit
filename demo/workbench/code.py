# -*- coding: utf-8 -*-
"""组合工作台底栏。行号不参与复制，文本高亮与 UIKit 编辑器使用相同的语言服务。"""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QTextBlockFormat, QTextCursor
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
        self.setLineWrapMode(QTextEdit.NoWrap)
        self.setFrameShape(QFrame.NoFrame)
        self.setMinimumHeight(T("space.12"))
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.setStyleSheet(
            "QTextEdit#workbenchCode { background: transparent; border: none; padding: 0px;"
            f"font-family: {MONO_FAMILY}; font-size: {T('font.lg')}px; }}")
        self.document().setDocumentMargin(T("space.05"))
        self.engine = create_engine(self.document(), "python")
        self.engine.set_palette(syntax_palette(ThemeManager.instance().effective_mode))
        ThemeManager.instance().theme_changed.connect(self.viewport().update)

    def display(self, source):
        if self.toPlainText() == source:
            return
        self.setPlainText(source)
        cursor = self.textCursor()
        cursor.select(QTextCursor.Document)
        fmt = QTextBlockFormat()
        fmt.setLeftMargin(T("space.8") + T("space.05"))
        fmt.setLineHeight(max(T("space.5"), self.fontMetrics().height()),
                          QTextBlockFormat.FixedHeight.value)
        cursor.mergeBlockFormat(fmt)
        cursor.movePosition(QTextCursor.Start)
        self.setTextCursor(cursor)

    def paintEvent(self, event):
        super().paintEvent(event)
        doc = self.document()
        block = doc.firstBlock()
        layout = doc.documentLayout()
        x = -self.horizontalScrollBar().value()
        y = self.verticalScrollBar().value()
        with QPainter(self.viewport()) as painter:
            painter.setPen(QColor(T("color.text.secondary")))
            painter.setFont(TokenState.instance().font("xs", "regular"))
            while block.isValid():
                rect = layout.blockBoundingRect(block)
                area = QRectF(x, rect.top() - y, T("space.4"), rect.height())
                painter.drawText(area, Qt.AlignVCenter | Qt.AlignRight, str(block.blockNumber() + 1))
                block = block.next()
