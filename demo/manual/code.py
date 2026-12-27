# -*- coding: utf-8 -*-
"""手册的 Python 阅读区和示例窗口。只调用预先注册的示例工厂。"""

from io import StringIO
from keyword import iskeyword
from tokenize import COMMENT, NAME, NUMBER, STRING, TokenError, generate_tokens

from PySide6.QtCore import QObject, QTimer, Qt
from PySide6.QtGui import QFont, QSyntaxHighlighter, QTextCharFormat, QTextOption
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QPlainTextEdit, QSizePolicy, QWidget,
)
from shiboken6 import isValid

from InstructionX_UIKit import set_screen_adaptation
from InstructionX_UIKit._theme_refresh import defer_update
from InstructionX_UIKit.components import Button
from InstructionX_UIKit.theme import T, ThemeManager, set_property
from InstructionX_UIKit.tokens import MONO_FAMILY

from ..brand import window_icon
from .examples import Lesson
from .primitives import Link, column, ink, label


class _PythonColors(QSyntaxHighlighter):
    """对只读示例着色。以 UTF-16 偏移给 Qt 定位中文和补充平面字符。"""

    def __init__(self, document):
        super().__init__(document)
        self._spans = {}
        self._formats = {}
        self._refresh()
        ThemeManager.instance().theme_changed.connect(self._refresh)

    def _refresh(self):
        if defer_update(self._refresh):
            return
        for key, role in (("keyword", "primary"), ("type", "primary"),
                          ("value", "success"), ("comment", "text.tertiary")):
            fmt = QTextCharFormat()
            fmt.setForeground(ink(role))
            if key == "keyword":
                fmt.setFontWeight(QFont.DemiBold)
            self._formats[key] = fmt
        self.rehighlight()

    def scan(self, source):
        self._spans.clear()
        lines = source.splitlines()
        try:
            for token in generate_tokens(StringIO(source).readline):
                kind, word, (row, start), (last, stop), _ = token
                if row != last:
                    continue
                if kind == NAME and iskeyword(word):
                    role = "keyword"
                elif kind == NAME and word[:1].isupper():
                    role = "type"
                elif kind in (STRING, NUMBER):
                    role = "value"
                elif kind == COMMENT:
                    role = "comment"
                else:
                    continue
                line = lines[row - 1]
                offset = len(line[:start].encode("utf-16-le")) // 2
                length = len(line[start:stop].encode("utf-16-le")) // 2
                self._spans.setdefault(row - 1, []).append((offset, length, role))
        except (TokenError, IndentationError):
            # 单条 API 声明或省略部分正文的片段也可以直接复制。
            pass
        self.rehighlight()

    def highlightBlock(self, text):
        for start, length, role in self._spans.get(self.currentBlock().blockNumber(), ()):
            self.setFormat(start, length, self._formats[role])


class CodeText(QPlainTextEdit):
    """原文选择和复制不带行号，不截断长行。短示例随实际折行数调整高度。"""

    def __init__(self, parent, *, python=True):
        super().__init__(parent)
        self.setObjectName("manualCode")
        self.setAccessibleName("Python 源代码" if python else "终端命令")
        self.setReadOnly(True)
        self.setUndoRedoEnabled(False)
        self.setTabChangesFocus(True)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setFrameShape(QFrame.NoFrame)
        self.setStyleSheet(
            f"QPlainTextEdit#manualCode {{ background: transparent; border: none; "
            f"padding: 0px; font-family: {MONO_FAMILY}; font-size: {T('font.lg')}px; }}"
        )
        self._color = _PythonColors(self.document()) if python else None
        self._defer = QTimer(self, singleShot=True)
        self._defer.timeout.connect(self._fit)

    def display(self, text):
        self.setPlainText(text.rstrip())
        if self._color is not None:
            self._color.scan(text)
        self._fit()

    def _fit(self):
        # QPlainTextDocumentLayout 按需排版，显式读取各块，避免首帧只按换行符计数。
        doc = self.document()
        block = doc.firstBlock()
        total = 2 * doc.documentMargin()
        limit = self.fontMetrics().lineSpacing() * 22
        while block.isValid() and total < limit:
            total += doc.documentLayout().blockBoundingRect(block).height()
            block = block.next()
        height = int(min(total, limit)) + T("space.1")
        if self.height() != height:
            self.setFixedHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._defer.start(0)

    def wheelEvent(self, event):
        bar = self.verticalScrollBar()
        delta = event.pixelDelta().y() or event.angleDelta().y()
        if (delta >= 0 and bar.value() == bar.minimum()) or (delta <= 0 and bar.value() == bar.maximum()):
            event.ignore()
        else:
            super().wheelEvent(event)


class CodeSample(QFrame):
    """在核心逻辑和独立脚本之间切换，复制内容与当前可见源码一致。"""

    def __init__(self, parent, source: str | Lesson, *, title="Python", python=True, name=""):
        super().__init__(parent)
        set_property(self, "role", "code")
        self._lesson = source if isinstance(source, Lesson) else None
        self._options = {}
        self._name = name
        self._literal = source if isinstance(source, str) else ""
        content = column(self, "space.1")
        pad = T("layout.code.pad")
        content.setContentsMargins(pad, pad, pad, pad)
        tools = QHBoxLayout()
        self.tools = tools
        tools.setSpacing(T("space.2"))
        content.addLayout(tools)
        self._caption = label(self, title, "md", "semibold", "secondary")
        tools.addWidget(self._caption)
        tools.addStretch(1)
        if self._lesson:
            self.toggle = Link("完整脚本", parent=self, scale="md")
            self.toggle.setCheckable(True)
            self.toggle.toggled.connect(self._change)
            tools.addWidget(self.toggle)
        self.copy = Link("复制", parent=self, symbol="copy", scale="md", tone="text.secondary")
        self.copy.clicked.connect(self._copy)
        self.copy.setAccessibleName("复制当前代码")
        tools.addWidget(self.copy)
        if self._lesson:
            self.run = Button("运行示例", variant="primary", parent=self)
            self.run.setAccessibleName(f"运行示例 {name}")
            self.run.clicked.connect(self._run)
            tools.addWidget(self.run)
        self.text = CodeText(self, python=python)
        content.addWidget(self.text)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._notice = QTimer(self, singleShot=True)
        self._notice.timeout.connect(self._reset)
        self._change(False)

    def set_literal(self, text, *, title):
        self._literal = text
        self._caption.setText(title)
        self._change(False)

    def _reset(self):
        self.copy.setText("复制")
        self.copy.symbol = "copy"
        self.copy.updateGeometry()
        self.copy.update()

    def _copy(self):
        QApplication.clipboard().setText(self.text.toPlainText())
        self.copy.symbol = "check"
        self.copy.setText("已复制")
        self.copy.updateGeometry()
        self._notice.start(1400)

    def _change(self, runnable):
        self._reset()
        if self._lesson:
            self.toggle.setText("核心代码" if runnable else "完整脚本")
            self.toggle.setAccessibleName("查看" + self.toggle.text())
            self._caption.setText("Python · 完整脚本" if runnable else "Python · 核心代码")
            self.text.display(self._lesson.source(runnable=runnable, **self._options))
        else:
            self.text.display(self._literal)

    def set_options(self, **options):
        """示例的启动参数同时用于屏幕代码、复制脚本与运行按钮。"""
        self._options = options
        self._change(self.toggle.isChecked())

    def _run(self):
        ExampleRunner.for_window(self.window()).open(self._name, self._lesson, **self._options)


class ExampleRunner(QObject):
    """每个手册窗口只保留一个可重新打开的独立预览，避免重复运行累积窗口。"""

    @staticmethod
    def for_window(owner):
        runner = getattr(owner, "_example_runner", None)
        if runner is None:
            runner = ExampleRunner(owner)
            owner._example_runner = runner
        return runner

    def __init__(self, parent):
        super().__init__(parent)
        self.preview = None
        self._active = None
        parent.destroyed.connect(self.close)

    def close(self):
        preview, self.preview = self.preview, None
        self._active = None
        if preview is not None and isValid(preview):
            preview.close()
            preview.deleteLater()

    def open(self, name, lesson, **options):
        if (self.preview is not None and isValid(self.preview)
                and self.preview.isVisible() and self.preview.property("reusePreview")
                and self._active == (lesson, options)):
            if self.preview.isMinimized():
                self.preview.showNormal()
            self.preview.raise_()
            self.preview.activateWindow()
            return
        self.close()
        preview = lesson.window(**options)
        self.preview = preview
        self._active = lesson, options
        preview.setWindowIcon(window_icon())
        if not preview.property("reusePreview"):
            preview.setWindowTitle(f"{name} · 运行示例")
        place = getattr(preview, "place_on_screen", None)
        if callable(place):
            place(QApplication.screenAt(self.parent().frameGeometry().center()))
        preview.setAttribute(Qt.WA_DeleteOnClose)
        set_screen_adaptation(preview)
        preview.show()
        preview.raise_()
