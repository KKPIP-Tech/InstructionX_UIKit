# -*- coding: utf-8 -*-
"""HL7 v2 原文、段字段和分量的双向定位。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHeaderView, QSizePolicy, QSplitter, QTreeWidget, QTreeWidgetItem

from ..components import SegmentedControl
from ..theme import T, set_font
from ._message_text import MessageText
from ._panel import Panel, caption, card, layout
from ._render.view import ink
from .hl7 import Hl7Message
from .source import MedicalError


class _Fields(QTreeWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setColumnCount(3)
        self.setUniformRowHeights(True)
        self.setRootIsDecorated(False)
        self.setMinimumSize(106,64)
        self.setHorizontalScrollMode(QTreeWidget.ScrollPerPixel)
        self.header().setMinimumSectionSize(60)
        self.header().setSectionResizeMode(QHeaderView.Stretch)
        set_font(self,"sm")

    def populate(self, labels, rows, current):
        self.blockSignals(True)
        try:
            self.clear()
            self.setHeaderLabels(labels)
            self.header().setSectionResizeMode(0,QHeaderView.ResizeToContents)
            selected = None
            for path,values in rows:
                item = QTreeWidgetItem(self,list(values))
                item.setData(0,Qt.UserRole,path)
                item.setForeground(0,ink("primary"))
                if current[:len(path)]==path:
                    selected = item
            if selected is not None:
                self.setCurrentItem(selected)
                self.scrollToItem(selected)
        finally:
            self.blockSignals(False)


class Hl7MessageView(Panel):
    """单报文只读检查器。选择字段仅发出位置，不回送消息内容。"""

    field_selected = Signal(object)

    def __init__(self,parent=None):
        super().__init__(parent)
        self._doc, self._path, self._mode = None, (), 0
        self._names = {}
        self._summary = caption(self._top,role="secondary")
        self._summary.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self._bar.addWidget(self._summary,1)
        self._separators = caption(self._top,role="secondary",scale="sm")
        self._bar.addWidget(self._separators)
        self._modes = SegmentedControl(size="sm",parent=self._top)
        self._modes.currentChanged.connect(self.set_mode)
        self._bar.addWidget(self._modes)
        self._issue = caption(self,role="secondary",wrap=True)
        self._body.addWidget(self._issue)
        self._split = QSplitter(Qt.Vertical,self)
        self._body.addWidget(self._split,1)
        self._raw = MessageText(self._split,dark=True)
        self._raw.marked.connect(self._marked)
        self._bottom = QSplitter(Qt.Horizontal,self._split)
        for split in (self._bottom,self._split):
            split.setChildrenCollapsible(False)
            split.setHandleWidth(T("layout.inline.gap"))
        self._panes = []
        for _ in range(2):
            box = card(self._bottom)
            body = layout(box,margin=T("space.2"))
            title = caption(box,weight="bold")
            title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            body.addWidget(title)
            table = _Fields(box)
            table.currentItemChanged.connect(self._picked)
            body.addWidget(table,1)
            self._panes.append((title,table))
        self._split.setSizes([218,262])
        self._location = caption(self,role="secondary",scale="sm")
        self._body.addWidget(self._location)
        self._translate()

    def set_document(self, message, *, names=None, selected=None):
        """切换消息。names 由调用方按 OBX-3 或 OBX-3.2 路径提供本地化名称。"""
        if not isinstance(message,Hl7Message):
            raise MedicalError("hl7.document")
        if selected is not None and not message.at(selected):
            raise MedicalError("hl7.selection")
        self._doc = message
        self._names = dict(names or {})
        self._path = tuple(selected or ((1,1) if message.segments else ()))
        self._raw.set_source(message.raw,message.encoding)
        self._translate()
        if self._path:
            self.select_field(self._path)
        elif message.issue:
            self._raw.reveal(message.offset,min(message.offset+1,len(message.raw)))

    def clear(self):
        """清空原文、名称、结构和光标。"""
        self._doc, self._path, self._names = None, (), {}
        self._raw.set_source(b"")
        self._translate()

    @property
    def current_path(self):
        """返回一基路径。未知版本和解析失败的消息没有有效路径。"""
        return self._path

    def select_field(self, path, *, emit=False):
        """按结构坐标定位原文并更新两张表。"""
        node = self._doc.at(path) if self._doc else None
        if node is None:
            return False
        self._raw.reveal(*node.span)
        self._select(node,emit)
        return True

    def select_bytes(self, start, end=None, *, emit=False):
        """从原始字节范围定位对应字段，保留原文选区。"""
        end = start if end is None else end
        if not self._doc or not 0<=start<=end<=len(self._doc.raw):
            return False
        self._raw.reveal(start,end)
        self._marked(start,end,emit)
        return True

    def set_mode(self, mode):
        """显示联动、单独原文或单独结构。消息不可解读时始终保留原文。"""
        if mode not in (0,1,2):
            raise MedicalError("hl7.mode")
        self._mode = mode
        ready = bool(self._doc and self._doc.segments)
        self._modes.set_current(mode if ready else 1,emit=False,animate=False)
        self._modes.setEnabled(ready)
        self._bottom.setVisible(ready and mode!=1)
        self._raw.setVisible(not ready or mode!=2)

    def _picked(self,item,*_):
        if item:
            self.select_field(item.data(0,Qt.UserRole),emit=True)

    def _marked(self,start,end,emit=True):
        node = self._doc.locate(start,end) if self._doc else None
        if node:
            self._select(node,emit)

    def _select(self,node,emit):
        self._path = node.path
        self._fill()
        if emit:
            line = node.path[0]
            name,n = self._doc.segment_key(line)
            self.field_selected.emit(dict(ref=self._doc.ref,path=node.path,segment=name,
                                          occurrence=n,span=node.span))

    def _fill(self):
        (left,fields),(right,components) = self._panes
        if not self._path:
            for pane,table in self._panes:
                pane.clear()
                table.clear()
            self._location.clear()
            return
        line = self._path[0]
        doc = self._doc
        seg = doc.at((line,))
        code,n = doc.segment_key(line)
        left.setText(self._text("hl7Segment",code=code,i=n))
        rows = []
        for f in seg.children:
            key = f"{code}-{f.path[1]}"
            rows.append((f.path,(key,str(self._names.get(key,"")),f.value)))
        fields.populate([self._text("hl7Field"),self._text("hl7Name"),self._text("hl7Data")],
                        rows,self._path)
        f = doc.at(self._path[:2]) if len(self._path)>1 else None
        rows, title = [], ""
        if f:
            title = f"{code}-{f.path[1]}"
            for rep in f.children:
                for comp in rep.children or (rep,):
                    i = comp.path[3] if len(comp.path)>3 else 1
                    for leaf in comp.children or (comp,):
                        key = f"{title}.{i}"
                        if len(comp.children)>1:
                            key += f".{leaf.path[-1]}"
                        rows.append((leaf.path,(f"{rep.path[2]}  /  {key}",
                                                str(self._names.get(key,"")),leaf.value)))
        right.setText("   ·   ".join(v for v in (title,self._text("hl7Detail")) if v))
        components.populate([self._text("hl7Repeat"),self._text("hl7Field"),self._text("hl7Decoded")],
                            rows,self._path)
        start,end = doc.at(self._path).span
        self._location.setText(self._text("hl7Select",line=line,a=start,b=end))

    def _theme(self):
        self._raw.restyle()
        self._fill()

    def _translate(self):
        doc = self._doc
        self._title.setText(self._text("hl7Title",version=doc.version if doc and not doc.issue else "2"))
        self._modes.set_items([self._text(k) for k in ("msgLinked","msgRaw","msgTree")],emit=False)
        self._issue.setVisible(bool(doc and doc.issue))
        if doc and doc.issue:
            key = doc.issue.split(".")[-1].capitalize()
            self._issue.setText(self._text("hl7Reason",n=doc.offset,reason=self._text("hl7"+key+"Error")))
        else:
            self._issue.clear()
        self._summary.setText("   ·   ".join(x for x in (doc.message,doc.charset) if x)
                              if doc and not doc.issue else "")
        self._separators.setText(self._text("hl7Separators",sep=doc.separators[0],enc=doc.separators[1:])
                                 if doc and doc.separators else "")
        self._raw.setPlaceholderText(self._text("hl7Empty"))
        self._raw.setAccessibleName(self._text("msgRaw"))
        self._fill()
        self.set_mode(self._mode)
        self._arrange()

    def _arrange(self):
        self._bottom.setOrientation(Qt.Horizontal if self.width()>=660 else Qt.Vertical)
        self._separators.setVisible(self.width()>=760)
        self._summary.setVisible(self.width()>=480)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self._arrange()
