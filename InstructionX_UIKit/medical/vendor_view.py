# -*- coding: utf-8 -*-
"""按宿主授权代次联动原始字段和标准字段，不保留剪贴板或检索历史。"""

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, QSize, Qt, Signal, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QHeaderView, QSplitter, QStyle, QStyledItemDelegate, QTreeView, QWidget, QSizePolicy,
)

from ..components import LineEdit, SegmentedControl
from ..theme import T
from ._panel import Panel, caption, card, layout
from ._render.view import ink, label
from ._source import SourceToken
from .source import MedicalError
from .vendor import VendorDocument


_ISSUES = {"restricted":"vfNeed", "unsupported":"vfUnavailable", "unverified":"vfUnverified",
           "unsupported_version":"vfUnsupportedVersion", "backend":"vfBackend"}
_MAPPED = ("identity","scaled","codes")


class _Rows(QAbstractTableModel):
    def __init__(self, owner, left):
        super().__init__(owner)
        self.host, self.left = owner,left

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.host._shown)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 4

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role==Qt.DisplayRole and orientation==Qt.Horizontal:
            names = ("Row","Name","Value","Unit") if self.left else ("Kind","Target","Value","Unit")
            return self.host._text("vf"+names[section])

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or role not in (Qt.DisplayRole,Qt.AccessibleTextRole):
            return None
        if not self.host._doc or not 0<=index.row()<len(self.host._shown):
            return None
        i = self.host._shown[index.row()]
        row = self.host._doc.rows[i]
        if self.left:
            values = str(i+1),row.name,row.raw if row.revealed else "",row.unit
        else:
            values = self.host._text("vf"+row.kind.capitalize()),row.target,row.value,row.output_unit
        return values[index.column()] or "—"


class _Cell(QStyledItemDelegate):
    def sizeHint(self,option,index):
        return QSize(108,max(T("space.8"),option.fontMetrics.height()+T("space.3")))

    def paint(self,p,option,index):
        m = index.model()
        r = QRectF(option.rect)
        active = bool(option.state & QStyle.State_Selected)
        p.save()
        try:
            if active:
                p.fillRect(r,ink("primary.subtle"))
                if index.column()==0:
                    p.fillRect(QRectF(r.left(),r.top(),2,r.height()),ink("primary"))
            elif option.state & QStyle.State_MouseOver:
                p.fillRect(r,ink("primary",.06))
            p.fillRect(QRectF(r.left(),r.bottom()-1,r.width(),1),ink("border"))
            color = "primary" if active else "medical.ink"
            if index.column()==0:
                if m.left:
                    color = "medical.muted"
                else:
                    row = m.host._doc.rows[m.host._shown[index.row()]]
                    color = "medical.teal" if row.kind in _MAPPED else "warning"
            label(p,r.adjusted(7,0,-4,0),index.data(),color,"sm",
                  weight="semibold" if active else "regular",align=Qt.AlignVCenter | Qt.AlignLeft)
        finally:
            p.restore()


class _Table(QTreeView):
    def __init__(self,owner,parent,left):
        super().__init__(parent)
        self.setModel(_Rows(owner,left))
        self.setEditTriggers(QTreeView.NoEditTriggers)
        self.setSelectionMode(QTreeView.SingleSelection)
        self.setSelectionBehavior(QTreeView.SelectRows)
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.setVerticalScrollMode(QTreeView.ScrollPerPixel)
        self.setHorizontalScrollMode(QTreeView.ScrollPerPixel)
        self.setItemDelegate(_Cell(self))
        self.setDragEnabled(False)
        self.setMouseTracking(True)
        self.setMinimumSize(138,72)
        self.setContextMenuPolicy(Qt.NoContextMenu)
        header = self.header()
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(50)
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setSectionResizeMode(1,QHeaderView.Stretch)
        self.setColumnWidth(0,60 if left else 88)
        self.setColumnWidth(2,105)
        self.setColumnWidth(3,68)

    def keyPressEvent(self,event):
        if event.matches(QKeySequence.Copy):
            event.accept()
            return
        super().keyPressEvent(event)


class VendorFieldView(Panel):
    """两栏联动查看宿主允许披露的字段。撤销后旧代次无法覆盖或恢复内容。"""

    mapping_selected = Signal(object)
    preview_changed = Signal(object)

    def __init__(self,parent=None):
        super().__init__(parent)
        self._generation = 0
        self._has_preview = False
        self._issue = ""
        self._access, self._doc = None,None
        self._shown, self._index = (),{}
        self._sync = False
        self._mode = 0
        self._summary = caption(self._top,role="secondary")
        self._summary.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self._bar.addWidget(self._summary,1)
        self._modes = SegmentedControl(size="sm",parent=self._top)
        self._modes.currentChanged.connect(self.set_mode)
        self._bar.addWidget(self._modes)
        row = QWidget(self)
        top = layout(row,True)
        self._query = LineEdit(parent=row)
        self._query.setClearButtonEnabled(True)
        self._query.setMaxLength(256)
        top.addWidget(self._query,1)
        self._revision = caption(row,role="secondary",scale="sm")
        top.addWidget(self._revision)
        self._body.addWidget(row)
        self._notice = caption(self,role="secondary",wrap=True)
        self._body.addWidget(self._notice)
        self._split = QSplitter(Qt.Horizontal,self)
        self._split.setChildrenCollapsible(False)
        self._split.setHandleWidth(T("layout.inline.gap"))
        self._body.addWidget(self._split,1)
        self._views = []
        self._titles = []
        for left in (True,False):
            side = card(self._split)
            body = layout(side,margin=T("space.2"))
            title = caption(side,weight="bold")
            body.addWidget(title)
            table = _Table(self,side,left)
            body.addWidget(table,1)
            self._views.append(table)
            self._titles.append(title)
        self._views[0].verticalScrollBar().valueChanged.connect(self._from_left)
        self._views[1].verticalScrollBar().valueChanged.connect(self._from_right)
        self._views[0].selectionModel().currentRowChanged.connect(self._picked)
        self._views[1].selectionModel().currentRowChanged.connect(self._picked)
        self._views[0].clicked.connect(self._click)
        self._views[1].clicked.connect(self._click)
        self._bottom = card(self)
        self._body.addWidget(self._bottom)
        bottom = layout(self._bottom,margin=T("space.3"))
        self._where = caption(self._bottom,scale="sm",role="secondary")
        self._info = caption(self._bottom,weight="semibold")
        for item in (self._where,self._info):
            item.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            bottom.addWidget(item)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._filter)
        self._query.textChanged.connect(self._schedule)
        self._query.returnPressed.connect(self._filter)
        self._translate()

    def authorize(self, token, revision, *, allow_copy=False):
        """由宿主单独明确授予来源和字典修订，返回仅本次有效的代次。"""
        if not isinstance(token,SourceToken) or not isinstance(revision,str):
            raise MedicalError("vendor.access")
        self.revoke()
        self._access = (token,revision,allow_copy is True)
        self._translate()
        return self._generation

    def set_document(self, document, *, generation, selected=None):
        """只接收当前授权的投影。迟到或异版返回 False，不替换现有内容。"""
        if (self._access is None or type(generation) is not int or generation!=self._generation
                or not isinstance(document,VendorDocument)
                or self._access[:2]!=(document.ref.token,document.revision)
                or self._doc and document.ref.key==self._doc.ref.key
                and document.ref.revision<self._doc.ref.revision):
            return False
        if not document.revision and any(r.revealed or r.raw or r.value for r in document.rows):
            raise MedicalError("vendor.disclosure")
        self._reset(document)
        if self._generation!=generation or self._doc is not document:
            return False
        self._filter()
        if selected is not None:
            self.select_key(selected)
        return True

    def set_inspection(self, result, *, generation, selected=None):
        """按授权代次安装采集摘要。预览仅通过信号交给宿主指定的影像视口。"""
        from .acquisition import AcquisitionInspection
        if (not isinstance(result,AcquisitionInspection) or self._access is None
                or type(generation) is not int or generation!=self._generation
                or result.ref.token!=self._access[0] or self._access[1]!=result.ref.mapping
                or self._doc and result.ref.key==self._doc.ref.key
                and result.ref.revision<self._doc.ref.revision):
            return False
        if result.summary is None:
            self.show_restriction(result.issue)
            return True
        if not self.set_document(result.summary,generation=generation,selected=selected):
            return False
        if generation!=self._generation or self._doc is not result.summary:
            return False
        self._issue = result.issue
        self._translate()
        if result.preview is not None:
            self._has_preview = True
            self.preview_changed.emit(result.preview)
        return True

    def show_restriction(self, reason="restricted"):
        """宿主同步报告无读取器或无权限，撤销旧代次并清除旧内容。"""
        if reason not in _ISSUES:
            raise MedicalError("vendor.inspection")
        self.revoke()
        self._issue = reason
        self._translate()

    def clear(self):
        """清空内容并使当前授权失效。"""
        self.revoke()

    def revoke(self):
        """取消在途筛选并释放两侧模型、授权内容、搜索历史和选区。"""
        self._generation += 1
        self._access = None
        self._mode = 0
        self._reset(None)
        self._translate()

    def _reset(self, doc):
        self._issue = ""
        self._timer.stop()
        self._query.blockSignals(True)
        self._query.setText("")
        self._query.blockSignals(False)
        self._replace(doc,())
        if self._has_preview:
            self._has_preview = False
            self.preview_changed.emit(None)

    def _replace(self,doc,shown):
        self._sync = True
        try:
            for table in self._views:
                table.model().beginResetModel()
            self._doc = doc
            self._shown = shown
            self._index = {doc.rows[row].key:i for i,row in enumerate(shown)}
            for table in self._views:
                table.model().endResetModel()
                table.scrollToTop()
        finally:
            self._sync = False

    def _schedule(self):
        if self._access:
            self._timer.start()

    def set_mode(self, mode):
        """显示全部、已映射或未映射项。"""
        if mode not in (0,1,2):
            raise MedicalError("vendor.mode")
        self._mode = mode
        self._modes.set_current(mode,emit=False,animate=False)
        self._filter()

    def set_filter(self, query):
        """只搜索当前投影中已获授权的名称、值或映射键。"""
        if self._doc:
            self._query.setText(str(query))
            self._filter()

    def _filter(self):
        self._timer.stop()
        if self._doc is None:
            return
        current = self.current_field
        term = self._query.text().casefold().strip()
        shown = []
        for i,row in enumerate(self._doc.rows):
            if self._mode and (row.kind in _MAPPED)!=(self._mode==1):
                continue
            if not term or any(term in v.casefold() for v in (row.name,row.target,row.raw,row.value)):
                shown.append(i)
        self._replace(self._doc,tuple(shown))
        if shown:
            self._select(self._index.get(current.key,0) if current else 0,False)
        self._translate()

    @property
    def current_field(self):
        """当前获准查看的对照项。"""
        i = self._views[0].currentIndex().row()
        if self._doc and 0<=i<len(self._shown):
            return self._doc.rows[self._shown[i]]

    def select_key(self, key, *, emit=False):
        """从稳定字段键定位两侧。"""
        if key not in self._index:
            return False
        self._select(self._index[key],emit)
        return True

    def copy_text(self, *, generation):
        """显式获准才返回当前可披露的可复制文本。组件不写入或读取系统剪贴板。"""
        row = self.current_field
        if (type(generation) is int and generation==self._generation and self._access
                and self._access[2] and row and row.revealed and not self._read_only):
            return "\t".join((row.name,row.raw,row.unit,row.target,row.value,row.output_unit))
        return ""

    def _from_left(self,n):
        self._scroll(1,n)

    def _from_right(self,n):
        self._scroll(0,n)

    def _scroll(self,other,n):
        if not self._sync:
            self._sync = True
            try:
                self._views[other].verticalScrollBar().setValue(n)
            finally:
                self._sync = False

    def _picked(self,index,*_):
        if index.isValid() and not self._sync:
            self._select(index.row(),True)

    def _click(self,index):
        if index.isValid() and self.current_field is None:
            self._select(index.row(),True)

    def _select(self,i,emit):
        self._sync = True
        try:
            for table in self._views:
                idx = table.model().index(i,0)
                table.setCurrentIndex(idx)
                table.scrollTo(idx)
        finally:
            self._sync = False
        self._details()
        row = self.current_field
        if emit and row:
            self.mapping_selected.emit(dict(ref=self._doc.ref,key=row.key,target=row.target,
                                            revision=self._doc.revision,span=row.span))

    def _details(self):
        row = self.current_field
        self._where.clear()
        self._info.clear()
        if row:
            spans = self._text("vfLocation",start=row.span[0],end=row.span[1]) if row.span else ""
            self._where.setText("   ·   ".join(x for x in (row.name,spans,row.target) if x))
            result = self._text("vf"+row.kind.capitalize())
            if row.formula:
                result = f"{row.formula}  =  {row.value} {row.output_unit}"
            elif row.revealed:
                result = "   ·   ".join(x for x in (result,row.raw,row.value if row.value!=row.raw else "") if x)
            self._info.setText(result)
        else:
            self._info.setText(self._text("vfNoMatch" if self._doc else
                                          "vfWaiting" if self._access else _ISSUES.get(self._issue,"vfNeed")))

    def _translate(self):
        self._title.setText(self._text("vfTitle"))
        self._notice.setText(self._text("vfPreviewDenied" if self._issue=="restricted"
                                        else _ISSUES[self._issue]) if self._issue else "")
        self._notice.setVisible(bool(self._issue and self._doc))
        self._modes.set_items([self._text(k) for k in ("vfAll","vfMapped","vfUnmapped")],emit=False)
        self._modes.set_current(self._mode,emit=False,animate=False)
        self._modes.setEnabled(bool(self._doc))
        self._query.setEnabled(bool(self._doc))
        self._query.setPlaceholderText(self._text("vfSearch"))
        self._revision.setText(self._text("vfVersion",version=self._doc.revision or self._text("vfUnknown"))
                               if self._doc else "")
        self._summary.setText(self._doc.identity.model+"   ·   "+self._doc.identity.firmware if self._doc else "")
        self._titles[0].setText(self._text("vfLeft"))
        count = sum(r.kind in _MAPPED for r in self._doc.rows) if self._doc else 0
        suffix = "    "+self._text("vfCount",mapped=count,total=len(self._doc.rows)) if self._doc else ""
        self._titles[1].setText(self._text("vfRight")+suffix)
        for t,title in zip(self._views,self._titles):
            t.setAccessibleName(title.text())
            t.model().headerDataChanged.emit(Qt.Horizontal,0,3)
            t.viewport().update()
        self._details()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self._split.setOrientation(Qt.Vertical if self.width()<778 else Qt.Horizontal)
        self._summary.setVisible(self.width()>=650)
        self._title.setVisible(self.width()>=452)
