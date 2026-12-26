# -*- coding: utf-8 -*-
"""按分册展示 WS/T 846 消息的结构、原始 XML 与本地字段说明。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QSizePolicy, QSplitter

from ..components import SegmentedControl
from ..theme import T
from ._message_text import MessageText
from ._message_tree import MessageTree
from ._panel import Panel, caption, card, layout
from .source import MedicalError
from .wst import WstDocument


class Wst846MessageView(Panel):
    """只读的分册查看器。未知模板仅显示原文和原因，不解释上一份消息的字段。"""

    path_selected = Signal(object)

    def __init__(self,parent=None):
        super().__init__(parent)
        self._doc, self._path, self._mode = None, (), 0
        self._summary = caption(self._top,role="secondary")
        self._summary.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self._bar.addWidget(self._summary,1)
        self._modes = SegmentedControl(size="sm",parent=self._top)
        self._modes.currentChanged.connect(self.set_mode)
        self._bar.addWidget(self._modes)
        self._issue = caption(self,role="secondary",wrap=True)
        self._body.addWidget(self._issue)
        self._split = QSplitter(Qt.Horizontal,self)
        self._split.setHandleWidth(T("layout.inline.gap"))
        self._split.setChildrenCollapsible(False)
        self._body.addWidget(self._split,1)
        self._left = card(self._split)
        left = layout(self._left,margin=T("space.2"))
        self._tree_caption = caption(self._left,weight="bold")
        self._tree = MessageTree(self,self._left)
        self._tree.chosen.connect(self._from_tree)
        left.addWidget(self._tree_caption)
        left.addWidget(self._tree,1)
        self._right = card(self._split)
        right = layout(self._right,margin=T("space.2"))
        self._source_caption = caption(self._right,weight="bold")
        right.addWidget(self._source_caption)
        self._raw = MessageText(self._right)
        self._raw.marked.connect(self._marked)
        right.addWidget(self._raw,1)
        self._split.setSizes([328,568])
        self._bottom = card(self)
        self._body.addWidget(self._bottom)
        self._grid = QGridLayout(self._bottom)
        pad = T("layout.inline.gap")
        self._grid.setContentsMargins(pad,pad,pad,pad)
        self._grid.setSpacing(pad)
        self._items = []
        for _ in range(6):
            name = caption(self._bottom,role="secondary",scale="sm")
            value = caption(self._bottom,weight="semibold",scale="sm")
            for item in (name,value):
                item.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            self._items.append((name,value))
        self._cols = 0
        self._translate()
        self._arrange()

    def set_document(self, document, *, selected=None):
        """整体切换分册与本地字典。默认展示代表性字段，未知版本清除结构。"""
        if not isinstance(document,WstDocument):
            raise MedicalError("wst.document")
        path = tuple(selected if selected is not None else document.identity)
        if path and path not in document.index.nodes:
            raise MedicalError("wst.path")
        self._doc,self._path = document,path
        self._tree.rows.replace(document.index)
        self._raw.set_source(document.raw,"latin1" if document.issue and not _utf8(document.raw) else "utf8")
        self._translate()
        if path:
            self.select_path(path)

    def clear(self):
        """清除消息、模板、原文和选区。"""
        self._doc,self._path = None,()
        self._tree.rows.replace(None)
        self._raw.set_source(b"")
        self._translate()

    @property
    def current_path(self):
        """返回当前原文对应的树路径。"""
        return self._path

    def set_mode(self, mode):
        """选择联动、原文或结构，未匹配时固定显示原文。"""
        if mode not in (0,1,2):
            raise MedicalError("wst.mode")
        self._mode = mode
        valid = bool(self._doc and self._doc.template)
        self._modes.set_current(mode if valid else 1,animate=False,emit=False)
        self._modes.setEnabled(valid)
        self._left.setVisible(valid and mode!=1)
        self._right.setVisible(not valid or mode!=2)
        self._bottom.setVisible(valid)

    def select_path(self, path, *, emit=False):
        """从树路径定位 XML 节点或属性原始字节范围。"""
        path = tuple(path)
        if not self._doc or path not in self._doc.index.nodes:
            return False
        node = self._doc.index.nodes[path]
        self._tree.select(path)
        if node.span:
            a,b = node.metadata["value_span"]
            self._raw.reveal(a,b if not node.children and b-a<4096 else a)
        self._set(path,emit)
        return True

    def select_bytes(self, start, end=None, *, emit=False):
        """从原文选区定位到最深层字段。"""
        end = start if end is None else end
        if not self._doc or not self._raw.reveal(start,end):
            return False
        return self._marked(start,end,emit)

    def _marked(self,start,end,emit=True):
        path = self._doc.index.locate(start,end) if self._doc else ()
        if not path:
            return False
        self._tree.select(path)
        self._set(path,emit)
        return True

    def _from_tree(self,path):
        self.select_path(path,emit=True)

    def _set(self,path,emit):
        self._path = path
        self._details()
        node = self._doc.index.nodes[path]
        if node.span and emit:
            self.path_selected.emit(dict(part=self._doc.part,edition=self._doc.edition,
                                         location=self._doc.location(path),site=self._doc.site,
                                         service=self._doc.template.service,
                                         namespace=node.metadata["namespace"]))

    def _field_name(self,path):
        node = self._doc.index.nodes[path]
        if len(path)==2:
            if node.key=="extension":
                missing = len(self._doc.unmapped_extensions)
                if missing:
                    return self._text("wsExtUnmapped",n=len(self._doc.extensions),missing=missing)
                return self._text("wsExtCount",n=len(self._doc.extensions))
            return self._text("ws"+node.key.capitalize())
        return node.key

    def _field_color(self,path):
        node = self._doc.index.nodes[path]
        if node.metadata.get("section")=="extension":
            return "warning"
        return "primary" if node.metadata.get("attribute") or len(path)==2 else "medical.ink"

    def _details(self):
        values = ()
        if self._path:
            node = self._doc.index.nodes[self._path]
            meta = node.metadata
            values = (node.mapped or self._text("wsUnknown"),node.value,meta.get("cardinality"),
                      meta.get("constraint"),"  ".join(x for x in (meta.get("type"),meta.get("unit")) if x),
                      meta.get("source") or self._doc.template.revision)
        for i,(_,label) in enumerate(self._items):
            val = str(values[i] or "—") if values else ""
            label.setText(label.fontMetrics().elidedText(val,Qt.ElideRight,max(48,label.width())))
            label.setAccessibleName(val)
        self._source_caption.setText(self._text("wsXml")+"   ·   UTF-8" if values else self._text("wsXml"))

    def _translate(self):
        doc = self._doc
        self._title.setText(self._text("wsTitle")+(f".{doc.part}—{doc.edition}" if doc else ""))
        self._modes.set_items([self._text(k) for k in ("msgLinked","msgRaw","msgTree")],emit=False)
        self._summary.setText(doc.template.service if doc and doc.template else "")
        self._tree_caption.setText(self._text("wsTree"))
        self._tree.setAccessibleName(self._text("wsTree"))
        self._raw.setAccessibleName(self._text("wsXml"))
        self._raw.setPlaceholderText(self._text("wsEmpty"))
        self._issue.setVisible(bool(doc and doc.issue))
        self._issue.setText(self._text("ws"+doc.issue.split(".")[-1].capitalize()) if doc and doc.issue else "")
        for (name,_),key in zip(self._items,("Label","Value","Cardinality","Constraint","Type","Source")):
            name.setText(self._text("ws"+key))
        self._tree.viewport().update()
        self._details()
        self.set_mode(self._mode)

    def _theme(self):
        self._raw.restyle()
        self._tree.viewport().update()

    def _arrange(self):
        width = self.width()
        cols = 6 if width>=830 else 3
        if self._cols!=cols:
            for i,(name,value) in enumerate(self._items):
                self._grid.addWidget(name,i//cols*2,i%cols)
                self._grid.addWidget(value,i//cols*2+1,i%cols)
            for i in range(6):
                self._grid.setColumnStretch(i,int(i<cols))
            self._cols = cols
        self._split.setOrientation(Qt.Horizontal if width>=580 else Qt.Vertical)
        self._summary.setVisible(width>=660)
        self._details()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self._arrange()


def _utf8(raw):
    try:
        raw.decode("utf8")
        return True
    except UnicodeError:
        return False
