# -*- coding: utf-8 -*-
"""树节点索引只保存路径及行号，展开时按需查询可见列。"""

from PySide6.QtCore import QAbstractItemModel, QModelIndex, QRectF, QSize, Qt
from PySide6.QtWidgets import QStyledItemDelegate, QStyle, QTreeView

from ..theme import T
from ._render.view import ink, label


class TreeModel(QAbstractItemModel):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.replace(None, False)

    def replace(self, report, grouped):
        self.beginResetModel()
        self.report = report
        self.roots = ()
        self.rows = {}
        self.root_set = frozenset()
        self.ids = {}
        self.paths = ()
        if report:
            self.paths = tuple(report.items)
            self.ids = {p: i for i, p in enumerate(self.paths)}
            self.roots = report.groups if grouped else report.children()
            self.root_set = frozenset(self.roots)
            self.rows = {child: n for p in self.paths for n, child in enumerate(report.children(p))}
            self.rows.update({p: i for i, p in enumerate(self.roots)})
        self.endResetModel()

    def columnCount(self, parent=QModelIndex()):
        return 1

    def path(self, index):
        return self.paths[index.internalId()] if index.isValid() else ()

    def _children(self, parent):
        return self.report.children(self.path(parent)) if parent.isValid() else self.roots

    def rowCount(self, parent=QModelIndex()):
        return len(self._children(parent)) if self.report else 0

    def at(self, path):
        if path not in self.rows:
            return QModelIndex()
        return self.createIndex(self.rows[path], 0, self.ids[path])

    def index(self, row, column, parent=QModelIndex()):
        if column != 0 or not 0 <= row < self.rowCount(parent):
            return QModelIndex()
        return self.at(self._children(parent)[row])

    def parent(self, index):
        path = self.path(index)
        if not path or path in self.root_set:
            return QModelIndex()
        return self.at(path[:-1])

    def values(self, path):
        node = self.report.items[path]
        title = node.name.label or node.kind
        if node.group:
            title = self.report.tracking(path)[0] or title
        value = node.display
        if node.issue:
            value = self.host._text("srUnknown")
        elif node.targets and node.targets[0].segments:
            value = self.host._text("srSegment", number=", ".join(map(str, node.targets[0].segments)))
        elif node.targets and node.targets[0].frames:
            value = self.host._text("frameIndex", number=", ".join(map(str, node.targets[0].frames)))
        elif node.link:
            value = " · ".join(map(str, node.link))
        elif value == title:
            value = ""
        return title, value

    def data(self, index, role=Qt.DisplayRole):
        if index.isValid() and role in (Qt.DisplayRole, Qt.AccessibleTextRole):
            return "  ".join(self.values(self.path(index)))


class _Cell(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(150, max(T("space.8"), option.fontMetrics.height()+T("space.3")))

    def paint(self, p, option, index):
        m = index.model()
        path = m.path(index)
        obj = m.report.items[path]
        name, value = m.values(path)
        active = option.state & QStyle.State_Selected
        p.save()
        try:
            r = QRectF(option.rect)
            if active:
                p.fillRect(r, ink("primary.subtle"))
                p.fillRect(QRectF(r.x(), r.y(), 2, r.height()), ink("primary"))
            elif option.state & QStyle.State_MouseOver:
                p.fillRect(r, ink("primary", .06))
            r.adjust(8, 0, -8, 0)
            width = min(r.width()*.48, option.fontMetrics.horizontalAdvance(value)+12)
            if r.width() < 135:
                width = 0
            label(p, r.adjusted(0, 0, -width, 0), name, "primary" if active else "text.primary",
                  "sm", align=Qt.AlignLeft | Qt.AlignVCenter,
                  weight="semibold" if active or obj.kind == "CONTAINER" else "regular")
            if width > 0:
                label(p, r.adjusted(r.width()-width+6, 0, 0, 0), value,
                      "medical.amber" if obj.issue else "primary" if active else "text.secondary",
                      "xs", align=Qt.AlignRight | Qt.AlignVCenter)
        finally:
            p.restore()


class ReportTree(QTreeView):
    def __init__(self, parent, model):
        super().__init__(parent)
        self.setModel(model)
        self.setUniformRowHeights(True)
        self.setHeaderHidden(True)
        self.setIndentation(T("space.4"))
        self.setVerticalScrollMode(QTreeView.ScrollPerPixel)
        self.setMouseTracking(True)
        self.setItemDelegate(_Cell(self))
        self.setEditTriggers(QTreeView.NoEditTriggers)
        self.setMinimumSize(114, 84)
        self.setTextElideMode(Qt.ElideRight)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.currentIndex().isValid():
            self.scrollTo(self.currentIndex())
