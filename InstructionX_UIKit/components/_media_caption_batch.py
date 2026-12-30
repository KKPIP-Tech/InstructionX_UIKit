# -*- coding: utf-8 -*-
"""按语言和选区核对文本差异。候选结果与已提交字幕始终分开。"""

from dataclasses import replace

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPoint, Qt
from PySide6.QtGui import QTextCharFormat, QTextLayout
from PySide6.QtWidgets import QDialog, QHBoxLayout, QHeaderView, QLabel, QStyledItemDelegate, QTableView, QVBoxLayout

from ..i18n import bind_text, tr, watch
from ..media._surface import ink
from ..media.captions import CaptionSource, CaptionTask
from ..media.edits import identity
from ..media.sequence import EditConflict
from ..theme import T
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .line_edit import LineEdit


class _Diff(QStyledItemDelegate):
    """高亮字素匹配区间。通过 QTextLayout 避免把宿主正文当成富文本。"""

    def paint(self, painter, option, index):
        spans = index.data(Qt.UserRole)
        if not spans:
            return super().paint(painter, option, index)
        painter.save()
        try:
            text = index.data(Qt.DisplayRole).replace("\n", " ")
            painter.setClipRect(option.rect)
            painter.setPen(ink("text.primary"))
            layout = QTextLayout(text, option.font)
            fmt = QTextCharFormat()
            fmt.setBackground(ink("primary", .25))
            ranges = []
            for a, b in spans:
                region = QTextLayout.FormatRange()
                region.start = len(text[:a].encode("utf-16-le"))//2
                region.length = len(text[a:b].encode("utf-16-le"))//2
                region.format = fmt
                ranges.append(region)
            layout.setFormats(ranges)
            layout.beginLayout()
            line = layout.createLine()
            if line.isValid():
                line.setLineWidth(max(1, option.rect.width()-8))
            layout.endLayout()
            layout.draw(painter, option.rect.topLeft()+QPoint(4, 6))
        finally:
            painter.restore()


class _Results(QAbstractTableModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.rows, self.selected = (), set()

    def refresh(self, rows, choose=False):
        self.beginResetModel()
        self.rows = tuple(rows)
        self.selected = {row[0].id for row in self.rows if not row[1]} if choose else set()
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 4

    def headerData(self, section, orientation, role):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return tr(self.parent(), "media."+("cueIssue", "cueSpan", "cueBefore", "cueAfter")[section])
        return None

    def flags(self, index):
        flags = super().flags(index)
        if index.isValid() and index.column() == 0 and not self.rows[index.row()][1]:
            flags |= Qt.ItemIsUserCheckable
        return flags

    def setData(self, index, value, role):
        if role != Qt.CheckStateRole or not self.flags(index) & Qt.ItemIsUserCheckable:
            return False
        key = self.rows[index.row()][0].id
        if value in (Qt.Checked, Qt.Checked.value):
            self.selected.add(key)
        else:
            self.selected.discard(key)
        self.dataChanged.emit(index, index, [role])
        return True

    def data(self, index, role):
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        c, locked, before, spans = self.rows[index.row()]
        if role == Qt.CheckStateRole and index.column() == 0 and not locked:
            return Qt.Checked if c.id in self.selected else Qt.Unchecked
        if role == Qt.UserRole and index.column() == 2:
            return spans
        if role in (Qt.DisplayRole, Qt.ToolTipRole):
            return (tr(self.parent(), "media.locked") if locked else "", f"[{c.start}, {c.end})",
                    before, c.text)[index.column()]
        return None


class BatchReview(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner, self.sources, self.kinds = owner, {}, ()
        self.current = self.preview = self.batch = None
        self.expired = False
        self.resize(792, 424)
        self.column = QVBoxLayout(self)
        gap = T("layout.gutter")
        self.column.setContentsMargins(gap, gap, gap, gap)
        self.column.setSpacing(T("layout.inline.gap"))
        bind_text(self, "media.cueBatch", "windowTitle")
        self.find, self.replacement = LineEdit(parent=self), LineEdit(parent=self)
        self.skip, self.scope = CheckBox(parent=self), CheckBox(parent=self)
        self.start, self.end = LineEdit(parent=self), LineEdit(parent=self)
        self.source, self.task, self.language = (ComboBox(parent=self) for _ in range(3))
        for w, key in ((self.find, "cueMatch"), (self.replacement, "cueWith"), (self.start, "startAt"),
                       (self.end, "cueEnd"), (self.source, "cueAudio"), (self.task, "cueType"),
                       (self.language, "cueLang")):
            bind_text(w, "media."+key, "accessibleName")
            if isinstance(w, LineEdit):
                bind_text(w, "media."+key, "placeholderText")
        bind_text(self.skip, "media.cueExcept")
        bind_text(self.scope, "media.cueScope")
        self.apply = Button(parent=self, variant="primary")
        self.compare = Button(parent=self)
        self.run = Button(parent=self)
        self.cancel = Button(parent=self)
        for w, key in ((self.apply, "cueAccept"), (self.compare, "cueCompare"), (self.run, "cueRun"),
                       (self.cancel, "cueCancel")):
            bind_text(w, "media."+key)
        self._row(self.language, self.find, self.replacement, self.skip, self.scope, self.compare)
        self.jobs = (self.task, self.source, self.start, self.end, self.run, self.cancel)
        self._row(*self.jobs)
        self.table = QTableView(self)
        self.model = _Results(self)
        self.table.setModel(self.model)
        self.table.setItemDelegateForColumn(2, _Diff(self.table))
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(36)
        header = self.table.horizontalHeader()
        for i in (2, 3):
            header.setSectionResizeMode(i, QHeaderView.Stretch)
        self.column.addWidget(self.table, 1)
        self.info = QLabel(self)
        self.info.setTextFormat(Qt.PlainText)
        self.info.setWordWrap(True)
        self._row(self.info, self.apply)
        self.apply.clicked.connect(self.accept_selection)
        self.compare.clicked.connect(self.compare_rows)
        self.run.clicked.connect(self.request)
        self.cancel.clicked.connect(self.stop)
        self.find.textChanged.connect(self.clear_preview)
        self.replacement.textChanged.connect(self.clear_preview)
        self.scope.toggled.connect(self.clear_preview)
        self.skip.toggled.connect(self.clear_preview)
        self.language.currentTextChanged.connect(self.clear_preview)
        self.model.dataChanged.connect(self._ready)
        watch(self)
        self._retranslate()
        self._ready()

    def _row(self, *widgets):
        line = QHBoxLayout()
        line.setSpacing(T("layout.inline.gap"))
        self.column.addLayout(line)
        for w in widgets:
            line.addWidget(w, int(w is getattr(self, "info", None)))

    def _retranslate(self):
        for w in self.jobs:
            w.setVisible(bool(self.kinds and self.sources))
        self.task.clear()
        for kind in self.kinds:
            self.task.addItem(tr(self, "media.cue"+kind.title()), kind)
        self.model.headerDataChanged.emit(Qt.Horizontal, 0, 3)

    def show_review(self):
        v = self.owner
        if v._blocked() and not self.current:
            v._report(tr(v, "media.cueUnsaved"))
            return
        self.language.set_items(list(dict.fromkeys(
            [v._locale.itemText(i) for i in range(v._locale.count())]+list(v.languages()))))
        self.language.setEditable(True)
        self.language.setCurrentText(v._language or "")
        self.start.setText(str(round(v._window.start)))
        self.end.setText(str(round(v._window.end)))
        self.show()
        self.raise_()

    def configure(self, sources, kinds):
        kinds = tuple(kinds)
        if set(kinds)-{"transcribe", "translate"}:
            raise ValueError("不支持的字幕任务类型")
        sources = tuple(sources)
        if not all(isinstance(s, CaptionSource) for s in sources) or len({s.id for s in sources}) != len(sources):
            raise ValueError("音源标识重复或无效")
        self.sources = {s.id: s for s in sources}
        self.kinds = kinds
        self.source.clear()
        for s in sources:
            self.source.addItem(s.name, s.id)
        self._retranslate()
        self.sync()

    def _ready(self):
        allowed = not self.current and not self.owner._blocked()
        self.compare.setEnabled(allowed)
        self.apply.setEnabled(bool(allowed and self.model.selected and not self.expired))
        self.run.setEnabled(allowed)
        self.cancel.setEnabled(bool(self.current))

    def clear_preview(self):
        if self.preview is not None:
            self.preview = None
            self.model.refresh(())
            self.info.clear()
            self._ready()

    def sync(self, reset=False):
        if self.preview and (reset or self.preview.base_revision != self.owner.track().revision):
            self.clear_preview()
        job = self.current or self.batch
        if job and (reset or job.source != self.sources.get(job.source.id) or job.kind not in self.kinds
                    or job.revision != self.owner.track().revision):
            self.current = self.batch = None
            self.model.refresh(())
            self.expired = True
            self.info.setText(tr(self, "media.cueExpired"))
        self._ready()

    def compare_rows(self):
        if self.current or self.owner._blocked():
            return
        v = self.owner
        self.batch, self.expired = None, False
        e = self.preview = v.track().substitute(self.find.text(), self.replacement.text(), self.language.currentText(),
                                                ids=v._model.indexes if self.scope.isChecked() else None,
                                                skip_locked=self.skip.isChecked(), preview=True)
        hits, locked = e.context["matches"], e.context["locked"]
        rows = [(c, c.id in locked, v.track().by_id[c.id].text, hits.get(c.id, ())) for c in e.after
                if c.id in hits or c.id in locked]
        self.model.refresh(rows, choose=True)
        self.info.setText(tr(self, "media.cueHits", rows=len(hits), hits=sum(map(len, hits.values())), locks=len(locked)))
        self._ready()

    def request(self):
        try:
            self.begin(self.task.currentData(), self.source.currentData(), int(self.start.text()),
                       int(self.end.text()), self.language.currentText())
        except ValueError:
            self.info.setText(tr(self, "media.invalid"))

    def begin(self, kind, source, start, end, language):
        if self.current or self.owner._blocked():
            return None
        if (kind not in self.kinds or source not in self.sources or not language or end <= start
                or type(start) is not int or type(end) is not int):
            raise ValueError("任务来源、语言或范围无效")
        self.batch = self.preview = None
        self.expired = False
        self.model.refresh(())
        self.info.setText(tr(self, "media.cueWaiting"))
        job = self.current = CaptionTask(identity(), kind, self.sources[source], self.owner.track().revision,
                                         start, end, language)
        self._ready()
        self.owner.transcription_requested.emit(job)
        return job

    def stop(self):
        if self.current:
            job, self.current = self.current, None
            self.info.clear()
            self._ready()
            self.owner.transcription_cancelled.emit(job)
            return True
        return False

    def receive(self, job, cues, error):
        if self.current != job or job is None:
            return False
        self.sync()
        if not self.current:
            return False
        if error:
            self.current = None
            self.info.setText(str(error))
            self._ready()
            return True
        cues = tuple(cues)
        lookup = self.owner.track().by_id
        if len({c.id for c in cues}) != len(cues):
            raise EditConflict("duplicate")
        rows = []
        for c in cues:
            old = lookup.get(c.id)
            if (not job.start <= c.start < c.end <= job.end or c.language != job.language or
                    (old and (old.language != c.language or old.start < job.start or old.end > job.end))):
                raise EditConflict("candidate", c.id)
            rows.append((replace(old, text=c.text, start=c.start, end=c.end) if old else c,
                         bool(old and old.locked), old.text if old else "", ()))
        self.current, self.batch = None, job
        self.model.refresh(rows)
        self.info.setText(tr(self, "media.cueCount", count=len(rows)))
        self._ready()
        return True

    def accept_selection(self):
        self.sync()
        if self.expired or self.current or self.owner._blocked() or not self.model.selected:
            return False
        if self.preview and self.preview.context["locked"] and not self.skip.isChecked():
            self.info.setText(tr(self, "media.locked"))
            return False
        rows = [replace(c, version=self.owner.track().by_id[c.id].version) if self.preview else c
                for c, locked, *_ in self.model.rows if c.id in self.model.selected and not locked]
        name = "replace" if self.preview else "candidates"
        v = self.owner
        if v._request(v.track().change, name, rows, context={"task": self.batch}):
            self.preview = self.batch = None
            self.model.refresh(())
            self.info.clear()
            self.hide()
            return True
        self.info.setText(v._status.text())
        return False
