# -*- coding: utf-8 -*-
"""虚拟字段树及位置同步，选中字段与外部动作相互独立。"""

from PySide6.QtCore import QAbstractItemModel, QModelIndex, QSize, Qt, Signal
from PySide6.QtWidgets import QHeaderView, QStyledItemDelegate, QTreeView

from ..theme import T, set_font
from ._render.view import ink


class _Fields(QAbstractItemModel):
    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.fields = None

    def replace(self, data):
        self.beginResetModel()
        self.fields = data
        self.endResetModel()

    def columnCount(self,parent=QModelIndex()):
        return 1

    def at(self,path):
        if not self.fields or path not in self.fields.nodes:
            return QModelIndex()
        return self.createIndex(path[-1],0,self.fields.row_ids[path])

    def path(self,index):
        return self.fields.paths[index.internalId()] if index.isValid() and self.fields else ()

    def rowCount(self,parent=QModelIndex()):
        if not self.fields or parent.column()>0:
            return 0
        return len(self.fields.children(self.path(parent)))

    def index(self,row,column,parent=QModelIndex()):
        if column!=0 or not 0<=row<self.rowCount(parent):
            return QModelIndex()
        return self.at(self.path(parent)+(row,))

    def parent(self,index):
        return self.at(self.path(index)[:-1])

    def data(self,index,role=Qt.DisplayRole):
        path = self.path(index)
        if not path:
            return None
        if role in (Qt.DisplayRole,Qt.AccessibleTextRole):
            return self.view.owner._field_name(path)
        if role == Qt.ForegroundRole:
            return ink(self.view.owner._field_color(path))


class _Row(QStyledItemDelegate):
    def sizeHint(self,option,index):
        return QSize(146,max(T("space.7"),option.fontMetrics.height()+T("space.2")))


class MessageTree(QTreeView):
    chosen = Signal(tuple)

    def __init__(self,owner,parent):
        super().__init__(parent)
        self.owner = owner
        self.rows = _Fields(self)
        self.setModel(self.rows)
        self.setUniformRowHeights(True)
        self.setHeaderHidden(True)
        self.setEditTriggers(QTreeView.NoEditTriggers)
        self.setVerticalScrollMode(QTreeView.ScrollPerPixel)
        self.setHorizontalScrollMode(QTreeView.ScrollPerPixel)
        self.setMinimumSize(102,68)
        self.setIndentation(T("space.3"))
        self.setItemDelegate(_Row(self))
        self.setTextElideMode(Qt.ElideMiddle)
        self.header().setSectionResizeMode(QHeaderView.Stretch)
        self.selectionModel().currentChanged.connect(self._picked)
        set_font(self,"sm")

    def _picked(self,current,*_):
        if current.isValid():
            self.chosen.emit(self.rows.path(current))

    def select(self,path):
        index = self.rows.at(path)
        if index.isValid():
            self.blockSignals(True)
            try:
                for i in range(1,len(path)):
                    self.setExpanded(self.rows.at(path[:i]),True)
                self.setCurrentIndex(index)
                self.scrollTo(index)
            finally:
                self.blockSignals(False)
