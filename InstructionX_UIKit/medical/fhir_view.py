# -*- coding: utf-8 -*-
"""仅解析本地资源的 FHIR R4 原文与引用浏览器。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QPlainTextEdit, QSizePolicy, QSplitter

from ..components import Button
from ..theme import T, set_font
from ._message_text import MessageText
from ._message_tree import MessageTree
from ._panel import Panel, caption, card, layout
from .fhir import FhirDocument
from .source import MedicalError


class FhirResourceView(Panel):
    """显示所交付的 JSON 或 XML，分离字段选择、目标预览与显式引用请求。"""

    reference_requested = Signal(object)
    field_selected = Signal(object)

    def __init__(self,parent=None):
        super().__init__(parent)
        self._doc, self._path = None, ()
        self._summary = caption(self._top,role="secondary")
        self._summary.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self._bar.addWidget(self._summary,1)
        self._format = caption(self._top,role="secondary")
        self._bar.addWidget(self._format)
        self._go = Button(size="sm",parent=self._top)
        self._go.clicked.connect(self.activate_reference)
        self._bar.addWidget(self._go)
        self._split = QSplitter(Qt.Horizontal,self)
        self._split.setHandleWidth(T("layout.inline.gap"))
        self._split.setChildrenCollapsible(False)
        self._body.addWidget(self._split,1)

        def column():
            section = card(self._split)
            body = layout(section,margin=T("space.2"))
            title = caption(section,weight="bold")
            title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            body.addWidget(title)
            return section,body,title

        left,a,self._tree_title = column()
        self._tree = MessageTree(self,left)
        self._tree.chosen.connect(self._from_tree)
        a.addWidget(self._tree,1)
        self._refs = caption(left,role="secondary",scale="sm")
        a.addWidget(self._refs)
        center,b,self._source_title = column()
        self._raw = MessageText(center)
        self._raw.marked.connect(self._marked)
        b.addWidget(self._raw,1)
        right,c,self._detail = column()
        self._target = caption(right,scale="sm",weight="semibold",role="secondary")
        c.addWidget(self._target)
        self._preview = QPlainTextEdit(right)
        self._preview.setReadOnly(True)
        self._preview.setUndoRedoEnabled(False)
        self._preview.setMinimumSize(104,48)
        set_font(self._preview,"md")
        c.addWidget(self._preview,1)
        self._note = caption(right,role="secondary",scale="sm")
        c.addWidget(self._note)
        self._split.setSizes([218,412,210])
        self._translate()

    def set_document(self, document, *, selected=None):
        """使用一份已解析的 R4 文档。缺省选择根资源。"""
        if not isinstance(document,FhirDocument):
            raise MedicalError("fhir.document")
        path = (0,) if selected is None else tuple(selected)
        if path not in document.index.nodes:
            raise MedicalError("fhir.path")
        self._doc, self._path = document,path
        self._tree.rows.replace(document.index)
        self._raw.set_source(document.raw)
        self._translate()
        self.select_path(path)

    def clear(self):
        """清除已加载的资源、原文字节、引用和位置。"""
        self._doc, self._path = None,()
        self._tree.rows.replace(None)
        self._raw.set_source(b"")
        self._translate()

    @property
    def current_path(self):
        """当前字段的零基树路径。"""
        return self._path

    def select_path(self, path, *, emit=False):
        """定位指定字段。宿主可以通过 location 引用反查原始位置。"""
        path = tuple(path)
        if not self._doc or path not in self._doc.index.nodes:
            return False
        node = self._doc.index.nodes[path]
        a,b = node.metadata.get("value_span",node.span)
        self._raw.reveal(a,b if not node.children and b-a<=4096 else a)
        self._tree.select(path)
        self._set(path,emit)
        return True

    def select_bytes(self, start, end=None, *, emit=False):
        """原文左闭右开字节范围定位字段。"""
        end = start if end is None else end
        if not self._doc or not self._raw.reveal(start,end):
            return False
        return self._marked(start,end,emit)

    def activate_reference(self):
        """发出显式目标请求。只有已加载并唯一匹配的目标会在本视图跳转。"""
        doc = self._doc
        link = doc.links.get(self._path) if doc else None
        if not link:
            return False
        self.reference_requested.emit(dict(ref=doc.ref,path=link.path,literal=link.literal,
                                           state=link.state,target=link.target,host=link.host,
                                           location=doc.location(link.path)))
        if self._doc is doc and link.target and self._path==link.path:
            self.select_path(link.target,emit=True)
        return True

    def _set(self,path,emit):
        self._path = path
        self._show_preview()
        if emit:
            self.field_selected.emit(dict(path=path,location=self._doc.location(path)))

    def _from_tree(self,path):
        self.select_path(path,emit=True)

    def _marked(self,start,end,emit=True):
        path = self._doc.index.locate(start,end) if self._doc else ()
        if path:
            self._tree.select(path)
            self._set(path,emit)
            return True
        return False

    def _field_name(self,path):
        resource = self._doc.resources.get(path)
        if resource:
            if self._doc.index.nodes[path].key=="resource":
                return "resource"
            return " / ".join(v for v in (resource.resource_type,resource.identifier) if v)
        tree = self._doc.index
        key = tree.nodes[path].key
        if key=="entry":
            child = tree.one(path,"resource")
            if child in self._doc.resources:
                target = self._doc.resources[child]
                return " / ".join(v for v in (target.resource_type,target.identifier) if v)
        return key

    def _field_color(self,path):
        if path in self._doc.links:
            return "primary"
        return "medical.teal" if self._doc.index.nodes[path].key in ("extension","modifierExtension") else "medical.ink"

    def _show_preview(self):
        doc = self._doc
        link = doc.links.get(self._path) if doc else None
        self._go.setEnabled(bool(link))
        self._detail.setText(self._text("fhPreview" if link or not doc else "fhField"))
        self._target.setText(self._text("fh"+link.state.capitalize()) if link else "")
        self._target.setVisible(bool(link))
        if not doc:
            self._preview.clear()
            self._source_title.clear()
            return
        idx = doc.index
        name = idx.describe(self._path)
        self._source_title.setText(self.fontMetrics().elidedText(name,Qt.ElideLeft,
                                               max(96,self._source_title.width())))
        self._source_title.setAccessibleName(name)
        if link:
            lines = [".".join(name.rsplit(".",2)[-2:]),"",link.literal]
            if link.target:
                item = doc.resources[link.target]
                lines += ["",idx.describe(link.target),"",f"resourceType   {item.resource_type}",
                          f"id   {item.identifier}"]
                if item.version:
                    lines.append("versionId   "+item.version)
                if item.full_url:
                    lines.extend(("","fullUrl",item.full_url))
        else:
            node = idx.nodes[self._path]
            resource = doc.resources.get(self._path)
            kind = resource.resource_type if resource else self._field_name(self._path)
            lines = [name,"",node.value[:4096] or kind]
            lines += [f"{idx.nodes[p].key}   {idx.nodes[p].value[:128]}"
                      for p in idx.children(self._path)[:20] if idx.nodes[p].value]
        self._preview.setPlainText("\n".join(lines))

    def _translate(self):
        doc = self._doc
        self._title.setText(self._text("fhTitle"))
        self._summary.setText(self._text("fhCount",n=len(doc.resources)) if doc else "")
        self._format.setText(self._text("fhFormat",format=doc.format.upper()) if doc else "")
        self._tree_title.setText(self._text("fhTree"))
        self._tree.setAccessibleName(self._tree_title.text())
        self._refs.setText(self._text("fhRefs",n=len(doc.links)) if doc else "")
        self._go.setText(self._text("fhGo"))
        self._note.setText(self._text("fhNote"))
        self._raw.setPlaceholderText(self._text("fhEmpty"))
        self._raw.setAccessibleName(self._text("msgRaw"))
        self._preview.setPlaceholderText(self._text("fhNoTarget"))
        self._preview.setAccessibleName(self._text("fhPreview"))
        self._show_preview()

    def _theme(self):
        self._tree.viewport().update()
        self._raw.restyle()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        compact = self.width()<724
        self._format.setVisible(not compact)
        self._split.setOrientation(Qt.Vertical if compact else Qt.Horizontal)
        self._note.setVisible(not compact)
        self._refs.setVisible(not compact)
        self._show_preview()
