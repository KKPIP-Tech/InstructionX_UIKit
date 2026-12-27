# -*- coding: utf-8 -*-
"""编辑器的分批文档准备。所有 Qt 对象只在界面线程创建和使用。"""

import weakref
from time import perf_counter

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtGui import QTextCursor, QTextDocument
from PySide6.QtWidgets import QPlainTextDocumentLayout, QPlainTextEdit
from shiboken6 import isValid

from .highlight import _engine_factory


class DocumentLoader(QObject):
    """每个宿主最多保留一个待载入请求，隐藏或最小化时暂停分批任务。"""

    def __init__(self, owner):
        super().__init__(owner)
        self._window = None
        self._task = None
        self._retired = []
        self._release = QTimer(self)
        self._release.setSingleShot(True)
        self._release.setTimerType(Qt.PreciseTimer)
        self._release.timeout.connect(self._release_document)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._advance)
        owner.installEventFilter(self)
        owner.destroyed.connect(self.discard)

    def retire(self, document):
        """同一轮最多保留上次对比的三栏，每轮只请求释放一份旧文档。"""
        if document.blockCount() < 8192:
            document.deleteLater()
            return
        if len(self._retired) >= 3:
            self._release_document()
        self._retired.append(document)
        if not self._release.isActive():
            self._release.start(1)

    def _release_document(self):
        if self._retired:
            document = self._retired.pop(0)
            if isValid(document):
                document.deleteLater()
        if self._retired:
            self._release.start(1)

    def pending(self):
        return self._task is not None

    def start(self, task):
        self.discard()
        self._task = task
        self._watch_window()
        self._resume()

    def discard(self):
        """替换请求或外部同步改写时，旧结果永远不能再提交。"""
        if self._task is None:
            return False
        self._timer.stop()
        task, self._task = self._task, None
        self._unwatch_window()
        if not task.gi_running:
            task.close()
        return True

    def _unwatch_window(self):
        window = self._window() if self._window else None
        self._window = None
        if window is not None and isValid(window) and window is not self.parent():
            window.removeEventFilter(self)

    def _watch_window(self):
        self._unwatch_window()
        window = self.parent().window()
        self._window = weakref.ref(window)
        if window is not self.parent():
            window.installEventFilter(self)

    def _resume(self):
        owner = self.parent()
        if self.pending() and owner.isVisible() and not owner.window().isMinimized():
            self._timer.start(1)

    def eventFilter(self, obj, event):  # noqa: N802
        if self.pending():
            kind = event.type()
            if kind == QEvent.Hide:
                self._timer.stop()
            elif kind in (QEvent.Show, QEvent.ParentChange):
                if obj is self.parent():
                    self._watch_window()
                self._resume()
            elif kind == QEvent.WindowStateChange:
                self._timer.stop()
                self._resume()
        return False

    def _advance(self):
        task = self._task
        if task is None or not self.parent().isVisible() or self.parent().window().isMinimized():
            return
        try:
            next(task)
        except StopIteration as done:
            if self._task is task:
                self.discard()
                owner = self.parent()
                try:
                    owner._commit_loaded(done.value)
                except Exception as exc:
                    if isValid(owner):
                        owner.load_failed.emit(str(exc))
        except Exception as exc:
            if self._task is task:
                self.discard()
                self.parent().load_failed.emit(str(exc))
        else:
            if self._task is task:
                self._resume()


class PreparedDocument:
    """在独立文档中追加完整文本。分批大小同时受行数、字符数与上轮耗时约束。"""

    def __init__(self, editor, language):
        area = editor.text_area()
        original = area.document()
        self.document = doc = QTextDocument(editor)
        doc.setDocumentLayout(QPlainTextDocumentLayout(doc))
        doc.setDefaultFont(original.defaultFont())
        doc.setDefaultTextOption(original.defaultTextOption())
        doc.setDocumentMargin(original.documentMargin())
        doc.setUndoRedoEnabled(False)
        if original.maximumBlockCount():
            doc.setMaximumBlockCount(original.maximumBlockCount())
        self.language = language
        self.tab_size = editor.tab_size()
        self.factory = _engine_factory(language)
        self.engine = None
        self._staging = None
        self.fold_points = {}
        self.depths = []
        self.plain = False
        self._cursor = QTextCursor(doc)

    def discard(self, loader=None):
        self.release_layout()
        if self.document is not None and isValid(self.document):
            if self.engine is not None and isValid(self.engine) and self.engine.parent() is not self.document:
                self.engine.setDocument(None)
                self.engine.deleteLater()
            if loader is not None and isValid(loader):
                loader.retire(self.document)
            else:
                self.document.deleteLater()
            self.document = None

    def prepare(self, editor, text):
        """按完整段落追加，特别长的单行按字符切开，避免在 CRLF 中间断开。"""
        if self.factory is not None:
            self.engine = self.factory(self.document)
            # 让高亮器先处理新建空文档时排队的首次着色。
            yield
        size = 2048 if self.engine is None else 32
        start = 0
        while start < len(text):
            then = perf_counter()
            end = min(start + size * 48, len(text))
            if end < len(text):
                last = text.rfind("\n", start, end)
                if last >= start:
                    end = last + 1
                elif text[end - 1] == "\r" and text[end] == "\n":
                    end += 1
            # 极短行也受每批行数限制。
            chunk = text[start:end]
            if chunk.count("\n") > size:
                end = start + len("\n".join(chunk.split("\n", size)[:size])) + 1
            self._cursor.insertText(text[start:end])
            start = end
            elapsed = perf_counter() - then
            if elapsed > 0.010:
                size = max(1, size // 2)
            elif elapsed < 0.004:
                size = min(4096, size * 2)
            yield
        self._cursor = None
        self.document.setModified(False)
        yield from editor._prepare_structure(self, text)

    def prepare_layout(self, editor):
        """逐栏完成 Qt 首次布局，保留临时视口直到新视口已接管文档。"""
        if self.document.blockCount() < 8192:
            return
        area = editor.text_area()
        staging = self._staging = QPlainTextEdit(area)
        staging.hide()
        staging.resize(area.size())
        staging.setLineWrapMode(area.lineWrapMode())
        staging.setFont(area.font())
        # 隐藏控件只调整外框不会同步正文宽度。先按目标视口排版，提早释放
        # 临时视口会让 Qt 丢失这份布局并在提交时重新遍历所有文本块。
        staging.viewport().resize(area.viewport().size())
        staging.setDocument(self.document)
        cursor = staging.textCursor()
        cursor.setPosition(0)

    def release_layout(self):
        if self._staging is not None and isValid(self._staging):
            self._staging.deleteLater()
        self._staging = None


class FoldBuilder:
    """增量计算缩进折叠点。空行只计行号，结尾的空行不计入折叠范围。"""

    def __init__(self):
        self.points = {}
        self._stack = []
        self._line = 0
        self._previous = 0
        self._previous_indent = 0

    def feed(self, indents):
        for indent in indents:
            self._line += 1
            if indent is None:
                continue
            while self._stack and self._stack[-1][0] >= indent:
                _, start = self._stack.pop()
                self.points[start] = self._previous
            if self._previous and indent > self._previous_indent:
                self.points[self._previous] = self._line
                self._stack.append((self._previous_indent, self._previous))
            self._previous = self._line
            self._previous_indent = indent

    def finish(self):
        for _, start in self._stack:
            self.points[start] = self._previous
        return self.points
