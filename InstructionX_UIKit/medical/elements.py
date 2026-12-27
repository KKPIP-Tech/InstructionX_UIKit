# -*- coding: utf-8 -*-
"""可搜索的元素树。按 QModelIndex 展开可见项，不为每个字段创建控件。"""

from __future__ import annotations

from PySide6.QtCore import QAbstractItemModel, QModelIndex, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHeaderView, QStyledItemDelegate, QStyle, QTreeView, QWidget
from shiboken6 import isValid

from ..components import Button, CheckBox, LineEdit
from ..theme import T
from ._panel import Panel, caption, card, layout
from ._render.controls import box
from ._render.view import label
from .documents import FieldTree

_NAMES = {
    0x00200032: "tagPosition", 0x00200037: "tagOrientation", 0x00280030: "tagSpacing",
    0x7FE00010: "tagPixel", 0x52009230: "tagFrame", 0x52009229: "tagShared",
    0x00209113: "tagPair", 0x00080060: "tagModality", 0x00280008: "tagFrames",
    0x54000100: "tagWave", 0x54001010: "tagWaveData", 0x003A0200: "tagChannels",
    0x00020010: "tagSyntax", 0x00280010: "tagHeight", 0x00280011: "tagWidth",
    0x00281053: "tagSlope", 0x00281052: "tagIntercept", 0x0020000D: "tagStudy",
    0x0020000E: "tagSeries", 0x00080018: "tagInstance",
    0x00200052: "tagReference", 0x00200010: "tagStudyID", 0x00200011: "tagSeriesNo",
    0x00200012: "tagAcquisitionNo", 0x00200013: "tagInstanceNo", 0x00280002: "tagSamples",
    0x00280004: "tagPhoto", 0x00280100: "tagAllocated", 0x00280101: "tagStored",
    0x00280102: "tagHigh", 0x00280103: "tagRepresentation", 0x00281050: "tagCenter",
    0x00281051: "tagWindow", 0x00281054: "tagUnit", 0x00180050: "tagThickness",
    0x00100010: "tagName", 0x00100020: "tagID", 0x00080016: "tagSop",
    0x00080005: "tagCharset", 0x00080008: "tagType", 0x0008103E: "tagDescription",
    0x00020002: "tagMediaSop", 0x00020003: "tagMediaInstance", 0x00020000: "tagMetaLength",
    0x00020001: "tagMetaVersion", 0x00020012: "tagImpl", 0x003A001A: "tagFrequency",
    0x003A0005: "tagSignals", 0x003A0010: "tagLength", 0x003A0203: "tagLead",
}
_COLUMNS = ("tag", "field", "vr", "vm", "value")


class _Node:
    __slots__ = ("field", "parent", "row", "source_row", "shown", "nodes", "limit")

    def __init__(self, field, parent=None, row=-1, source_row=-1):
        self.field = field
        self.parent, self.row, self.source_row = parent, row, source_row
        self.shown = None
        self.nodes = {}
        self.limit = 128


class _Model(QAbstractItemModel):
    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.root = _Node(FieldTree("DICOM"))

    def replace(self, root):
        self.beginResetModel()
        self.root = _Node(root)
        self.endResetModel()

    def _children(self, node):
        if node.shown is None:
            fields = node.field.children
            node.shown = (range(len(fields)) if self.view._private.isChecked() else
                          tuple(i for i, field in enumerate(fields) if not field.metadata.get("private")))
        return node.shown

    def _node(self, index):
        return index.internalPointer() if index.isValid() else self.root

    def index(self, row, column, parent=QModelIndex()):
        node = self._node(parent)
        if not 0 <= column < 5 or not 0 <= row < self.rowCount(parent):
            return QModelIndex()
        if row not in node.nodes:
            i = node.shown[row]
            node.nodes[row] = _Node(node.field.children[i], node, row, i)
        return self.createIndex(row, column, node.nodes[row])

    def parent(self, index):
        p = self._node(index).parent
        if p is None or p is self.root:
            return QModelIndex()
        return self.createIndex(p.row, 0, p)

    def rowCount(self, parent=QModelIndex()):
        node = self._node(parent)
        return min(node.limit, len(self._children(node))) if parent.column() <= 0 else 0

    def canFetchMore(self, parent):
        node = self._node(parent)
        return parent.column() <= 0 and node.limit < len(self._children(node))

    def fetchMore(self, parent):
        self.reveal(parent, self._node(parent).limit + 128)

    def reveal(self, parent, count):
        node = self._node(parent)
        count = min(count, len(self._children(node)))
        if count > node.limit:
            self.beginInsertRows(parent, node.limit, count-1)
            node.limit = count
            self.endInsertRows()

    def columnCount(self, parent=QModelIndex()):
        return len(_COLUMNS)

    def headerData(self, section, orientation, role):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal and 0 <= section < 5 and isValid(self.view):
            return self.view._text(_COLUMNS[section])
        return None

    def data(self, index, role):
        if not index.isValid():
            return None
        if role in (Qt.DisplayRole, Qt.AccessibleTextRole):
            node = self._node(index)
            return self.view._values(node.field, node.source_row)[index.column()]
        if role == Qt.TextAlignmentRole and index.column() in (2, 3):
            return int(Qt.AlignCenter)
        return None


class _Cells(QStyledItemDelegate):
    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        size.setHeight(max(T("space.8"), option.fontMetrics.height()+T("space.2")))
        return size

    def paint(self, painter, option, index):
        painter.save()
        try:
            if index.column() == 2:
                painter.setRenderHint(QPainter.Antialiasing)
                selected = option.state & QStyle.State_Selected
                rect = QRectF(option.rect)
                if selected:
                    painter.fillRect(rect, QColor(T("color.primary.subtle")))
                text = index.data()
                if text:
                    pill = QRectF(0, 0, 34, 20)
                    pill.moveCenter(rect.center())
                    role = "medical.teal" if text == "SQ" else "primary"
                    box(painter, pill, role, alpha=.09)
                    label(painter, pill, text, role, "xs")
            else:
                super().paint(painter, option, index)
            painter.fillRect(option.rect.adjusted(0, option.rect.height()-1, 0, 0),
                             QColor(T("color.border.subtle")))
        finally:
            painter.restore()


class DicomElementView(Panel):
    """显示经过授权的 FieldTree，路径由标签与一基序列项号共同组成。"""

    element_selected = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._names = {}
        self._frame = ""
        self._query = LineEdit(parent=self._top)
        self._query.setClearButtonEnabled(True)
        self._count = caption(self._top, scale="xs", role="secondary")
        self._prev, self._next = Button(parent=self._top), Button(parent=self._top)
        self._private = CheckBox(parent=self._top)
        self._bar.addWidget(self._query, 1)
        for child in (self._count, self._prev, self._next, self._private):
            self._bar.addWidget(child)
        self._view = QTreeView(self)
        self._model = _Model(self)
        self._view.setModel(self._model)
        self._view.setUniformRowHeights(True)
        self._view.setIndentation(T("space.4"))
        self._view.setItemDelegate(_Cells(self._view))
        self._view.setHorizontalScrollMode(QTreeView.ScrollPerPixel)
        self._view.setVerticalScrollMode(QTreeView.ScrollPerPixel)
        self._view.setSelectionBehavior(QTreeView.SelectRows)
        self._view.header().setSectionResizeMode(QHeaderView.Interactive)
        for i, width in enumerate((200, 242, 62, 66, 180)):
            self._view.setColumnWidth(i, width)
        self._view.header().setStretchLastSection(True)
        self._body.addWidget(self._view, 1)
        self._details = card(self)
        band = layout(self._details, True, margin=T("layout.gutter"))
        left = QWidget(self._details)
        column = layout(left, gap="space.1")
        self._summary = caption(left, weight="semibold", wrap=True)
        self._path = caption(left, scale="xs", role="secondary", wrap=True)
        column.addWidget(self._summary)
        column.addWidget(self._path)
        band.addWidget(left, 1)
        self._numbers = []
        for i in range(3):
            part = QWidget(self._details)
            part.setMinimumWidth(T("space.16"))
            detail = layout(part, gap="space.1")
            detail.addWidget(caption(part, "XYZ"[i]+" / mm", "xs", role="secondary"))
            value = caption(part, scale="title.lg", weight="bold")
            detail.addWidget(value)
            self._numbers.append((part, value))
            band.addWidget(part, 1)
        band.setStretch(0, 4)
        self._body.addWidget(self._details)
        self._search = QTimer(self)
        self._search.setSingleShot(True)
        self._search.timeout.connect(self._batch)
        self._results, self._position = [], -1
        self._walker = None
        self._query.textChanged.connect(self.find)
        self._query.returnPressed.connect(self.next_match)
        self._prev.clicked.connect(self.previous_match)
        self._next.clicked.connect(self.next_match)
        self._private.toggled.connect(self._rebuild)
        self._view.selectionModel().currentChanged.connect(self._select)
        self._translate()

    def _translate(self):
        self._title.setText(self._text("dicomTitle"))
        self._query.setPlaceholderText(self._text("findTag"))
        self._prev.setText(self._text("prev"))
        self._next.setText(self._text("next"))
        self._private.setText(self._text("private"))
        self._model.headerDataChanged.emit(Qt.Horizontal, 0, 4)
        self._view.viewport().update()
        self._select(self._view.currentIndex(), emit=False)
        self.find(self._query.text())

    def set_document(self, tree: FieldTree | None, *, frame_key="", names=None):
        """输入已脱敏元素树，names 用整数标签映射专业名称。"""
        if tree is not None and not isinstance(tree, FieldTree):
            raise TypeError("fields")
        self._frame = frame_key
        self._names = dict(names or {})
        self._load(tree or FieldTree("DICOM"))

    def _load(self, root):
        self._search.stop()
        self._walker = None
        self._model.replace(root)
        self._select(QModelIndex(), emit=False)
        self.find(self._query.text())

    def _rebuild(self):
        self._load(self._model.root.field)

    def set_private_visible(self, visible):
        """切换私有字段结构的可见性，不会扩大值的显示权限。"""
        self._private.setChecked(bool(visible))

    def _values(self, f, index):
        m = f.metadata
        if f.key == "DICOM":
            return self._text("nth", number=index+1), self._text("frameIndex", number=index+1), "", "", ""
        tag = m.get("tag", 0)
        name = f.mapped or self._names.get(tag, "")
        if not name:
            code = _NAMES.get(tag, "unknownTag")
            if m.get("private"):
                code = "creator" if 16 <= (tag & 65535) <= 255 else "privateUnknown"
            name = self._text(code)
        vr, size = m.get("vr", ""), m.get("size", 0)
        if f.children or vr == "SQ":
            value = self._text("items", count=len(f.children))
        elif size > 4096 or vr in ("OB", "OW", "OD", "OF", "UN"):
            count = f"{size/(1 << 20):.1f} MiB" if size >= 1 << 20 else f"{size} B"
            value = self._text("bytesHidden", size=count)
        elif m.get("allowed", True):
            value = f.value
        else:
            value = self._text("denied")
        vm = str(f.value.count("\\")+1) if m.get("allowed", True) and value else ""
        return f.key, name, vr, vm, value

    def _info(self, index):
        node = index.internalPointer()
        f = node.field
        path, frame = [], self._frame
        while node.parent is not None:
            if node.field.key == "DICOM":
                path.append(node.source_row+1)
                if node.parent.field.metadata.get("tag") == 0x52009230:
                    frame = node.source_row+1
            else:
                path.append(node.field.key)
            node = node.parent
        return dict(path=tuple(reversed(path)), frame=frame, span=f.span,
                    allowed=bool(f.metadata.get("allowed", True)), tag=f.metadata.get("tag"))

    def _select(self, index, previous=None, *, emit=True):
        values = ()
        if index.isValid():
            info = self._info(index)
            node = index.internalPointer()
            _, name, _, _, value = self._values(node.field, node.source_row)
            self._summary.setText(name)
            self._path.setText("  ›  ".join(map(str, info["path"])))
            if info["tag"] == 0x00200032 and info["allowed"]:
                values = value.split("\\")
            elif value:
                self._summary.setText(name+"   ·   "+value[:96])
        else:
            self._summary.setText(self._text("details" if self._model.root.field.children else "emptyTree"))
            self._path.clear()
        for i, (part, value) in enumerate(self._numbers):
            value.setText(values[i] if len(values) == 3 else "")
            part.setVisible(len(values) == 3)
        if index.isValid() and emit:
            self.element_selected.emit(info)

    def _paths(self, query):
        show_private = self._private.isChecked()
        stack = [(enumerate(self._model.root.field.children), ())]
        while stack:
            entries, parent = stack[-1]
            pair = next(entries, None)
            if pair is None:
                stack.pop()
                continue
            i, node = pair
            if not show_private and node.metadata.get("private"):
                yield None
                continue
            path = (*parent, i)
            values = self._values(node, i)
            yield path if query in " ".join(values).casefold() else None
            if node.children:
                stack.append((enumerate(node.children), path))

    def find(self, text):
        """分批搜索允许的字段。匹配首项时自动展开父节点。"""
        if self._query.text() != text:
            self._query.setText(text)
            return
        self._search.stop()
        self._position = -1
        self._results.clear()
        needle = text.strip().casefold()
        self._walker = self._paths(needle) if needle else None
        self._count.clear()
        if needle:
            self._count.setText(self._text("searching"))
            self._search.start(0)

    def _batch(self):
        if self._walker is None:
            return
        for _ in range(512):
            path = next(self._walker, False)
            if path is False:
                self._walker = None
                break
            if path:
                self._results.append(path)
        if self._results and self._position == -1:
            self.next_match()
        self._count.setText(f"{self._position+1} / {len(self._results)}")
        if self._walker is not None:
            self._search.start(1)

    def _go(self, step):
        if not self._results:
            return
        self._position = (self._position+step) % len(self._results)
        current = QModelIndex()
        for source_row in self._results[self._position]:
            parent = self._model._node(current)
            row = self._model._children(parent).index(source_row)
            self._model.reveal(current, row+1)
            current = self._model.index(row, 0, current)
            self._view.expand(current)
        self._view.setCurrentIndex(current)
        self._view.scrollTo(current, QTreeView.PositionAtCenter)
        self._count.setText(f"{self._position+1} / {len(self._results)}")

    def next_match(self):
        """定位到下一处，末项后回到首项。"""
        self._go(1)

    def previous_match(self):
        """定位到上一处，首项前回到末项。"""
        self._go(-1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = self.width()
        self._title.setVisible(w >= 680)
        self._private.setVisible(w >= 490)
        self._view.setColumnWidth(0, min(240, max(165, w//4)))
        self._view.setColumnWidth(1, min(360, max(170, w//3)))

    def hideEvent(self, event):
        self._search.stop()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if self._walker is not None:
            self._search.start(0)
