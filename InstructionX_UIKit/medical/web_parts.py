# -*- coding: utf-8 -*-
"""按响应与资源身份浏览宿主提供的 DICOMweb 本地资料。"""

from collections import Counter

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QHeaderView, QPlainTextEdit, QSizePolicy, QSplitter, QStyledItemDelegate,
    QStyle, QTreeView, QTreeWidget, QTreeWidgetItem, QWidget,
)

from ..components import SegmentedControl
from ..theme import T, set_font
from ._panel import Panel, caption, card, layout
from ._render.view import ink, label
from .dicomweb import DicomPart
from .source import MedicalError


_STATUS = dict(stored="medical.teal", warning="warning", failed="danger")
_KINDS = {"query":"webQuery", "instance":"webInstance", "metadata":"webMetadata",
          "frame":"webFrame", "rendered":"webRendered", "bulk":"webBulk", "receipt":"webReceipt"}
_RESULTS = {"stored":"webStored", "warning":"webWarning", "failed":"webFailed"}


class _Parts(QAbstractTableModel):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.rows = ()

    def reset(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 4

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.host._text(("webUid","webClass","webOutcome","webHex")[section])

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or role not in (Qt.DisplayRole, Qt.AccessibleTextRole):
            return None
        p = self.rows[index.row()]
        col = index.column()
        if col == 0:
            uid = p.instance
            if role == Qt.DisplayRole and len(uid) > 19:
                return "… "+uid[-16:]
            return uid or "—"
        if col == 1:
            return self.host._classes.get(p.storage, p.storage) or "—"
        if col == 2:
            result = self.host._text(_RESULTS[p.status] if p.status else _KINDS[p.kind])
            return f"{result} · {p.frame}" if p.frame else result
        return "—" if p.reason is None else f"{p.reason:04X}"


class _Cell(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(120, max(T("space.8"), option.fontMetrics.height()+T("space.3")))

    def paint(self, p, option, index):
        item = index.model().rows[index.row()]
        r = QRectF(option.rect)
        active = bool(option.state & QStyle.State_Selected)
        p.save()
        try:
            if active:
                p.fillRect(r, ink("primary.subtle"))
            elif option.state & QStyle.State_MouseOver:
                p.fillRect(r, ink("primary", .06))
            p.fillRect(QRectF(r.left(),r.bottom()-1,r.width(),1), ink("border"))
            if active and not index.column():
                p.fillRect(QRectF(r.left(),r.top(),2,r.height()),ink("primary"))
            color = "medical.ink"
            r.adjust(10,0,-6,0)
            if index.column() >= 2 and item.status and (index.column()==2 or item.reason is not None):
                color = _STATUS[item.status]
                if index.column()==2:
                    p.setBrush(ink(color))
                    p.setPen(Qt.NoPen)
                    p.drawEllipse(QRectF(r.left(),r.center().y()-3,6,6))
                    r.adjust(12,0,0,0)
            label(p,r,index.data(),color,"sm",align=Qt.AlignLeft | Qt.AlignVCenter,
                  weight="semibold" if active or index.column()==2 else "regular")
        finally:
            p.restore()


class _Distribution(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.amounts = {}
        self.setFixedHeight(T("space.2"))

    def paintEvent(self, event):
        if not self.amounts:
            return
        total = sum(self.amounts.values())
        x = 0
        with QPainter(self) as p:
            for key, n in self.amounts.items():
                if n:
                    end = x+self.width()*n/total
                    p.fillRect(QRectF(x,0,max(1,end-x-2),self.height()),ink(_STATUS[key]))
                    x = end


class DicomWebPartsView(Panel):
    """显示本地响应、授权元数据与逐项存储状态，绝不发起连接或自动重试。"""

    part_activated = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._groups, self._keys, self._classes, self._index = {}, {}, {}, {}
        self._mode = 0
        self._bar.addStretch()
        self._modes = SegmentedControl(size="sm", parent=self._top)
        self._modes.currentChanged.connect(self.set_mode)
        self._bar.addWidget(self._modes)
        self._split = QSplitter(self)
        self._split.setChildrenCollapsible(False)
        self._body.addWidget(self._split, 1)
        self._tree = QTreeWidget(self._split)
        self._tree.setIndentation(T("space.4"))
        self._tree.setMinimumSize(112, 54)
        self._tree.setUniformRowHeights(True)
        self._tree.currentItemChanged.connect(self._group)
        panel = card(self._split)
        column = layout(panel, margin=T("layout.gutter"))
        self._heading = caption(panel, scale="lg", weight="bold")
        self._heading.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._summary = caption(panel, role="secondary", wrap=True)
        self._range = _Distribution(panel)
        for widget in (self._heading, self._summary, self._range):
            column.addWidget(widget)
        self._rows = _Parts(self)
        self._view = QTreeView(panel)
        self._view.setModel(self._rows)
        self._view.setRootIsDecorated(False)
        self._view.setUniformRowHeights(True)
        self._view.setSelectionBehavior(QTreeView.SelectRows)
        self._view.setEditTriggers(QTreeView.NoEditTriggers)
        self._view.setMouseTracking(True)
        self._view.setVerticalScrollMode(QTreeView.ScrollPerPixel)
        self._view.setHorizontalScrollMode(QTreeView.ScrollPerPixel)
        self._view.setItemDelegate(_Cell(self._view))
        header = self._view.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setMinimumSectionSize(108)
        self._view.setMinimumSize(134, 76)
        self._view.selectionModel().currentRowChanged.connect(self._selected)
        self._view.activated.connect(self._activated)
        self._view.clicked.connect(self._activated)
        column.addWidget(self._view, 1)
        self._detail = QPlainTextEdit(panel)
        self._detail.setReadOnly(True)
        self._detail.setUndoRedoEnabled(False)
        self._detail.setMinimumHeight(48)
        self._detail.setMaximumHeight(98)
        set_font(self._detail, "sm")
        column.addWidget(self._detail)
        self._split.setStretchFactor(0, 0)
        self._split.setStretchFactor(1, 1)
        self._split.setSizes([196,642])
        self._translate()
        self.clear()

    def set_document(self, parts, *, classes=None, reasons=None, selected=None):
        """替换一个来源代次的响应集合。每项键必须唯一，可附宿主提供的 SOP 类名和原因说明。"""
        groups, keys, index = {}, {}, {}
        token = None
        for item in parts:
            if (not isinstance(item, DicomPart) or item.ref.key in keys
                    or token is not None and token != item.ref.token):
                raise MedicalError("web.collection")
            token = item.ref.token
            group = (item.service, item.kind)
            rows = groups.setdefault(group, [])
            keys[item.ref.key] = (group,len(rows))
            rows.append(item)
            if item.instance:
                index.setdefault(item.instance, []).append(item)
        if selected is not None and selected not in keys:
            raise MedicalError("web.selection")
        self._reasons = dict(reasons or {})
        self._classes = {str(k):str(v) for k,v in (classes or {}).items()}
        self._groups, self._keys, self._index = groups, keys, index
        self._tree.blockSignals(True)
        self._tree.clear()
        self._nodes = {}
        for service in ("QIDO-RS","WADO-RS","STOW-RS"):
            subset = [key for key in groups if key[0]==service]
            if subset:
                parent = QTreeWidgetItem(self._tree, [service])
                parent.setFlags(parent.flags() & ~Qt.ItemIsSelectable)
                for key in subset:
                    node = QTreeWidgetItem(parent)
                    node.setData(0, Qt.UserRole, key)
                    self._nodes[key] = node
                parent.setExpanded(True)
        self._tree.blockSignals(False)
        self._rows.reset(())
        self._translate()
        if groups:
            self.select_part(selected if selected is not None else next(iter(keys)))
        else:
            self._heading.setText(self._text("webEmpty"))
            self._summary.clear()
            self._range.amounts = {}
            self._range.hide()
            self._detail.clear()

    def clear(self):
        """清空响应、标识索引、原文和选区。"""
        self.set_document(())

    @property
    def current_part(self):
        """返回当前项，无载入项时为 None。"""
        row = self._view.currentIndex().row()
        if 0 <= row < len(self._rows.rows):
            return self._rows.rows[row]

    def related_parts(self, instance):
        """跨查询、实例、原帧、渲染图和回执按原始实例 UID 关联。"""
        return tuple(self._index.get(instance, ()))

    def select_part(self, key, *, emit=False):
        """按稳定部分键切换分组并定位。仅显式请求时发送激活事件。"""
        if key not in self._keys:
            return False
        group, row = self._keys[key]
        self._tree.setCurrentItem(self._nodes[group])
        if self._rows.rows is not self._groups[group]:
            self._group(self._nodes[group])
        target = self._rows.index(row,0)
        self._view.setCurrentIndex(target)
        self._view.scrollTo(target, QTreeView.PositionAtCenter)
        if emit:
            self._activated(target)
        return True

    def set_mode(self, mode):
        """切换资源详情、允许的响应头或经宿主授权的载荷开头。"""
        if mode not in (0,1,2):
            raise MedicalError("web.mode")
        self._mode = mode
        self._modes.set_current(mode, emit=False, animate=False)
        self._selected()

    def _group(self, node, *_):
        key = node.data(0,Qt.UserRole) if node else None
        if isinstance(key,(tuple,list)) and tuple(key) in self._groups:
            key = tuple(key)
            rows = self._groups[key]
            self._rows.reset(rows)
            self._view.setCurrentIndex(self._rows.index(0,0))
            self._summary_for(rows)

    def _summary_for(self, rows):
        first = rows[0]
        codes = sorted({p.http for p in rows if p.http})
        states = Counter(p.status for p in rows if p.status)
        title = [first.service, self._text(_KINDS[first.kind])]
        if codes:
            title.append("HTTP "+", ".join(map(str,codes)))
        if states.get("failed") and (states.get("stored") or states.get("warning")):
            title.append(self._text("webPartial"))
        self._heading.setText("   ·   ".join(title))
        self._range.amounts = {k:states[k] for k in _STATUS} if states else {}
        self._range.setVisible(bool(states))
        self._range.update()
        parts = [str(first.headers.get("content-type",""))]
        parts += [f"{states[k]} {self._text(_RESULTS[k])}" for k in _STATUS if states[k]]
        self._summary.setText("     ".join(parts).strip())

    def _activated(self, index):
        if index.isValid():
            p = self._rows.rows[index.row()]
            self.part_activated.emit(dict(ref=p.ref, kind=p.kind, instance=p.instance, frame=p.frame_ref(),
                                          status=p.status, reason=p.reason, span=p.span))

    def _selected(self, *_):
        p = self.current_part
        if p is None:
            self._detail.clear()
            return
        lines = []
        if self._mode == 1:
            lines = [f"{k}   {v}" for k,v in p.headers.items()]
        elif self._mode == 2:
            lines = [p.preview or self._text("webPrivate")]
        else:
            if p.instance and not p.sequence:
                lines.append(f"UID   {p.instance}")
            if p.sequence:
                lines.append(f"({p.sequence[:4]},{p.sequence[4:]})   ·   {p.ordinal}   ·   "
                             + self._text(_RESULTS[p.status]))
            if p.reason is not None:
                tag = "1197" if p.status=="failed" else "1196"
                lines.append(f"(0008,{tag})    US {p.reason}    /    0x{p.reason:04X}")
                text = self._reasons.get((p.status, p.reason))
                if text:
                    lines.append(str(text))
            if p.sequence and p.instance:
                lines.append(f"UID   {p.instance}")
            if p.kind == "rendered":
                lines.append(self._text("webNoPixels"))
            if p.span:
                lines.append(self._text("webBytes", a=p.span[0], b=p.span[1]))
            lines += [f"({k[:4]},{k[4:]})   {v}" for k,v in p.tags.items()]
        self._detail.setPlainText("\n".join(lines) or "—")

    def _translate(self):
        self._title.setText(self._text("webTitle"))
        self._modes.set_items([self._text(k) for k in ("webTree","webHeaders","webBody")], emit=False)
        self._modes.set_current(self._mode, emit=False, animate=False)
        self._tree.setAccessibleName(self._text("webGroups"))
        self._tree.setHeaderLabel(self._text("webGroups"))
        for key,node in getattr(self, "_nodes", {}).items():
            node.setText(0, self._text(_KINDS[key[1]])+"    "+str(len(self._groups[key])))
        self._rows.headerDataChanged.emit(Qt.Horizontal,0,3)
        self._view.viewport().update()
        if self._rows.rows:
            self._summary_for(self._rows.rows)
            self._selected()
        else:
            self._heading.setText(self._text("webEmpty"))
        self._detail.setAccessibleName(self._text("webBody"))
        self._arrange()

    def _arrange(self):
        small = self.width() < 630
        self._split.setOrientation(Qt.Vertical if small else Qt.Horizontal)
        self._title.setVisible(self.width() >= self._modes.sizeHint().width()+220)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()
