# -*- coding: utf-8 -*-
"""本地交换原文的行号、着色与字节选区。控件不运行富文本或文档脚本。"""

from bisect import bisect_left, bisect_right
import re

from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtGui import QPainter, QSyntaxHighlighter, QTextCursor, QTextFormat, QFontDatabase
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget

from ..theme import T, set_font
from ..tokens import MONO_FAMILY
from ._positions import Positions
from ._render.view import ink


class _Numbers(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.editor = owner

    def paintEvent(self, event):
        w = self.editor
        block = w.firstVisibleBlock()
        current = w.textCursor().blockNumber()
        with QPainter(self) as p:
            p.fillRect(event.rect(),ink("medical.scope" if w.dark else "primary.subtle"))
            while block.isValid():
                y = round(w.blockBoundingGeometry(block).translated(w.contentOffset()).top())
                if y>event.rect().bottom():
                    break
                if block.isVisible():
                    p.setPen(ink(("medical.mint" if w.dark else "primary") if current==block.blockNumber()
                                 else ("medical.caption" if w.dark else "medical.muted")))
                    p.drawText(0,y,self.width()-T("space.2"),w.fontMetrics().height(),
                               Qt.AlignRight | Qt.AlignVCenter,str(block.blockNumber()+1))
                block = block.next()


class _Syntax(QSyntaxHighlighter):
    token = re.compile(r'"(?:[^"\\]|\\.)*"|</?[\w:-]+|\b(?:false|true|null)\b')

    def __init__(self, owner):
        super().__init__(owner.document())
        self.owner = owner

    def highlightBlock(self, text):
        if self.owner.dark:
            if text[:3].isascii():
                self.setFormat(0,min(3,len(text)),ink("medical.mint"))
        elif len(text)<4096 and text.isascii():
            for hit in self.token.finditer(text):
                name = hit[0].startswith("<") or text[hit.end():].lstrip().startswith(":")
                self.setFormat(hit.start(),len(hit[0]),ink("primary" if name else "medical.teal"))


class MessageText(QPlainTextEdit):
    marked = Signal(int,int)

    def __init__(self, parent, *, dark=False):
        super().__init__(parent)
        self.dark = dark
        self._pos = None
        self._wraps = []
        self._added = []
        self._locked = False
        self.setObjectName("medicalMessageText")
        self.setReadOnly(True)
        self.setUndoRedoEnabled(False)
        self.setAcceptDrops(False)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setMinimumSize(96,54)
        self._gutter = _Numbers(self)
        self._syntax = _Syntax(self)
        self.updateRequest.connect(self._refresh)
        self.cursorPositionChanged.connect(self._cursor)
        self.selectionChanged.connect(self._cursor)
        self._prev = None
        self.restyle()

    def restyle(self):
        set_font(self,"md")
        installed = set(QFontDatabase.families())
        candidates = [s.strip().strip('"') for s in MONO_FAMILY.split(",")]
        family = next((f for f in candidates if f in installed),
                      QFontDatabase.systemFont(QFontDatabase.FixedFont).family())
        fg,bg = ("medical.bright","medical.scope") if self.dark else ("text.primary","bg.base")
        css = (f"#medicalMessageText {{ {self.styleSheet()} color: {T('color.'+fg)}; font-family: '{family}';"
               f" selection-background-color: {T('color.medical.cyan')};"
               f" selection-color: {T('color.medical.scope')}; background-color: {T('color.'+bg)}; padding: 0px; }}")
        self.setStyleSheet(css)
        set_font(self._gutter,"sm")
        self._syntax.rehighlight()
        self._decorate()
        self._margins()

    def set_source(self, raw, encoding="utf8"):
        self._locked = True
        try:
            self._pos = Positions(raw,encoding)
            self._prev = None
            self._wraps, self._added = [], []
            # 极长单行切片供 Qt 排版。断点只存在于显示层，原始范围始终不变。
            text = self._pos.text
            if len(text)>2048:
                chunks = []
                start = last = 0
                for match in re.finditer(r"\n|\Z",text):
                    left, right = last, match.start()
                    while right-left>2048:
                        left += 2048
                        unit = self._pos.unit_at(self._pos.byte_at(left))
                        self._wraps.append(unit)
                        self._added.append(unit+len(self._wraps)-1)
                        chunks.append(text[start:left])
                        start = left
                    last = match.end()
                if chunks:
                    chunks.append(text[start:])
                    text = "\n".join(chunks)
            self.setPlainText(text)
            self._margins()
            self._decorate()
        finally:
            self._locked = False

    def _margins(self):
        digits = max(2,len(str(self.blockCount())))
        w = self.fontMetrics().horizontalAdvance("0")*digits+T("space.5")
        self.setViewportMargins(w,0,0,0)
        self._gutter.setGeometry(self.viewport().x()-w,self.viewport().y(),w,self.viewport().height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._margins()

    def _refresh(self, rect, dy):
        if dy:
            self._gutter.scroll(0,dy)
        else:
            self._gutter.update(0,rect.y(),self._gutter.width(),rect.height())

    def createMimeDataFromSelection(self):
        data = QMimeData()
        if self._pos:
            c = self.textCursor()
            a = self._pos.char_at(self._byte(c.selectionStart()))
            b = self._pos.char_at(self._byte(c.selectionEnd()))
            data.setText(self._pos.text[a:b])
        return data

    def _byte(self, position):
        return self._pos.byte_from_unit(position-bisect_left(self._added,position))

    def _unit(self, byte):
        unit = self._pos.unit_at(byte)
        return unit+bisect_right(self._wraps,unit)

    def reveal(self, start, end):
        if not self._pos or not 0<=start<=end<=self._pos.length:
            return False
        self._locked = True
        try:
            c = self.textCursor()
            c.setPosition(self._unit(end))
            c.setPosition(self._unit(start),QTextCursor.KeepAnchor)
            self.setTextCursor(c)
            self.ensureCursorVisible()
            self._prev = (start,end)
            self._decorate()
            return True
        finally:
            self._locked = False

    def _decorate(self):
        c = self.textCursor()
        row = QTextEdit.ExtraSelection()
        row.cursor = QTextCursor(c)
        row.cursor.clearSelection()
        row.format.setProperty(QTextFormat.FullWidthSelection,True)
        row.format.setBackground(ink("medical.selected" if self.dark else "primary.subtle"))
        selections = [row]
        if c.hasSelection():
            active = QTextEdit.ExtraSelection()
            active.cursor = c
            active.format.setBackground(ink("medical.cyan" if self.dark else "primary",.4))
            selections.append(active)
        self.setExtraSelections(selections)
        self._gutter.update()

    def _cursor(self):
        if self._locked or not self._pos:
            return
        c = self.textCursor()
        pair = self._byte(c.selectionStart()),self._byte(c.selectionEnd())
        if self._prev != pair:
            self._prev = pair
            self._decorate()
            self.marked.emit(*pair)
