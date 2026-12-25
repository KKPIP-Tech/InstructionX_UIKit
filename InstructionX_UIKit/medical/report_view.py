# -*- coding: utf-8 -*-
"""结构化测量内容、关联图像和可追溯的定位请求。"""

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import QBoxLayout, QSizePolicy, QWidget

from ..components import Button, SegmentedControl
from ._panel import Panel, caption, layout
from ._report_preview import ReportPreview
from ._report_tree import ReportTree, TreeModel
from .references import ReportReferences
from .reports import MeasurementReport
from .source import MedicalError


def _field(parent, scale="sm", weight="regular", role="primary", right=False):
    child = caption(parent, scale=scale, weight=weight, role=role)
    if right:
        child.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    child.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    child.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return child


def _display(child, value, detail=""):
    from html import escape
    child.setText(str(value))
    text = "\n".join(str(x) for x in (value, detail) if x)
    child.setAccessibleName(text)
    child.setToolTip("<qt>"+escape(text).replace("\n", "<br>")+"</qt>" if text else "")


class MeasurementReportView(Panel):
    """按源树或测量组浏览，关联图像始终来自调用者显式提供的引用索引。"""

    selection_changed = Signal(object)
    reference_activated = Signal(object)

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent)
        self._report = None
        self._index = ReportReferences()
        self._path = ()
        self._positions = ()
        self._at = self._mode = 0
        self._expanded = False
        self._problem = ""
        self._format = _field(self._top, role="secondary")
        self._bar.addWidget(self._format, 1)
        self._modes = SegmentedControl(size="sm", parent=self._top)
        self._modes.currentChanged.connect(self._choose)
        self._bar.addWidget(self._modes)
        self._expand = Button(size="sm", parent=self._top)
        self._expand.clicked.connect(self._toggle)
        self._bar.addWidget(self._expand)
        container = QWidget(self)
        self._body.addWidget(container, 1)
        self._split = layout(container, True, gap="layout.card.gap")
        left, right = QWidget(container), QWidget(container)
        self._split.addWidget(left, 1)
        self._split.addWidget(right, 1)
        column = layout(left)
        head = QWidget(left)
        h = layout(head, True)
        self._subtitle = _field(head, "md", "semibold")
        h.addWidget(self._subtitle, 1)
        self._read = caption(head, scale="xs", role="secondary")
        h.addWidget(self._read)
        column.addWidget(head)
        self._model = TreeModel(self)
        self._tree = ReportTree(left, self._model)
        self._tree.selectionModel().currentChanged.connect(self._choose_item)
        self._tree.activated.connect(self._activate)
        column.addWidget(self._tree, 1)
        details = layout(right, gap="space.2")
        self._preview = ReportPreview(right, backend)
        details.addWidget(self._preview, 1)
        row = QWidget(right)
        band = layout(row, True)
        self._name = _field(row, "md", "semibold")
        self._value = _field(row, "title.md", "bold", "primary", True)
        band.addWidget(self._name, 4)
        band.addWidget(self._value, 6)
        details.addWidget(row)
        self._labels, self._fields = {}, {}
        for k in ("srKind", "srUnit", "srTrack", "srRef"):
            line = QWidget(right)
            band = layout(line, True)
            self._labels[k] = caption(line, scale="xs", role="secondary")
            self._fields[k] = _field(line, "sm", "medium", right=True)
            band.addWidget(self._labels[k])
            band.addWidget(self._fields[k], 1)
            details.addWidget(line)
        footer = QWidget(right)
        actions = layout(footer, True)
        self._prev = Button("‹", size="sm", parent=footer)
        self._next = Button("›", size="sm", parent=footer)
        self._prev.clicked.connect(self._prior)
        self._next.clicked.connect(self._after)
        actions.addWidget(self._prev)
        actions.addWidget(self._next)
        actions.addStretch(1)
        self._go = Button(variant="primary", size="sm", parent=footer)
        self._go.clicked.connect(self.activate_reference)
        actions.addWidget(self._go)
        details.addWidget(footer)
        self._translate()

    @property
    def selected(self):
        """当前一基内容路径，未选时为空元组。"""
        return self._path

    @property
    def location_count(self):
        """当前项已验证的关联帧数量。"""
        return len(self._positions)

    @property
    def location(self):
        """当前预览的位置记录，缺件时返回 None。"""
        return self._positions[self._at] if self._positions else None

    @property
    def issue(self):
        """当前无法定位的原因码，成功时为空。"""
        return self._problem

    def set_document(self, report, references=None, *, path=None, grouped=False):
        """整体切换报告，默认不复用上一份文档的引用集合。"""
        if report is not None and not isinstance(report, MeasurementReport):
            raise TypeError("report.type")
        if references is not None and not isinstance(references, ReportReferences):
            raise TypeError("report.references")
        if path is not None and (not report or tuple(path) not in report.items):
            raise MedicalError("report.item")
        self._report = report
        self._index = references or ReportReferences()
        self._path = tuple(path or ())
        self._mode = int(bool(grouped and report and report.groups))
        self._preview.display(None, "")
        self._rebuild()
        self._translate()

    def clear(self):
        """移除来源、已解析目标和关联视口内容。"""
        self.set_document(None)

    def set_references(self, references=None, *, expected=None):
        """替换本地目标。提供报告引用以拒绝上一代异步结果。"""
        if expected is not None and (not self._report or expected != self._report.ref):
            raise MedicalError("stale")
        if references is not None and not isinstance(references, ReportReferences):
            raise TypeError("report.references")
        self._index = references or ReportReferences()
        self._resolve()

    def set_grouped(self, enabled):
        """切换完整树和测量组视图，尽量保留选区。"""
        mode = int(bool(enabled and self._report and self._report.groups))
        if mode != self._mode:
            self._mode = mode
            self._modes.set_current(mode, emit=False, animate=False)
            self._rebuild()

    def _choose(self, index):
        self.set_grouped(index == 1)

    def _rebuild(self):
        self._expanded = False
        self._model.replace(self._report, self._mode)
        self._tree.collapseAll()
        if self._report:
            p = self._path
            if not p or self._mode and not self._report.group_of(p):
                p = self._model.roots[0]
            if not self._mode or len(p) <= len(self._model.roots[0]):
                self._tree.expand(self._model.at(self._model.roots[0]))
            self.select(p)
        else:
            self._resolve()
        self._expand.setText(self._text("srExpand"))

    def _toggle(self):
        self._expanded = not self._expanded
        if self._expanded:
            self._tree.expandAll()
        else:
            self._tree.collapseAll()
        self._expand.setText(self._text("srCollapse" if self._expanded else "srExpand"))

    def select(self, path):
        """按一基路径显示原图。完整值可复制，未解析引用不发出定位事件。"""
        p = tuple(path)
        if not self._report or p not in self._report.items:
            raise MedicalError("report.item")
        if self._mode and not self._report.group_of(p):
            self._path = p
            self.set_grouped(False)
            return
        index = self._model.at(p)
        with QSignalBlocker(self._tree.selectionModel()):
            self._tree.setCurrentIndex(index)
        self._tree.scrollTo(index)
        self._show(p)

    def _choose_item(self, current, old):
        if current.isValid():
            self._show(self._model.path(current))

    def _show(self, p):
        changed = self._path != p
        self._path = p
        self._resolve()
        if changed:
            self.selection_changed.emit(dict(ref=self._report.ref, path=p))

    def _resolve(self):
        self._at, self._positions, self._problem = 0, (), ""
        if self._report and self._path:
            try:
                self._positions = self._index.locations(self._report, self._path)
            except MedicalError as e:
                self._problem = e.code
        self._refresh()

    def set_location(self, index):
        """在目标范围内切换零基位置，不能越界浏览相似序列。"""
        if type(index) is not int or not 0 <= index < len(self._positions):
            raise MedicalError("report.range")
        self._at = index
        self._refresh()

    def _prior(self):
        if self._at:
            self.set_location(self._at-1)

    def _after(self):
        if self._at+1 < len(self._positions):
            self.set_location(self._at+1)

    def _activate(self, index):
        if index.isValid() and self._model.path(index) == self._path:
            self.activate_reference()

    def activate_reference(self):
        """只发出定位意图和稳定引用。宿主决定是否路由。"""
        loc = self.location
        if loc is None:
            return False
        event = dict(ref=self._report.ref, path=self._path, target=loc.frame.ref,
                     frame=loc.frame.dimensions.get("frame", 1), segmentation=loc.segmentation,
                     segment=loc.segment, segmentation_frame=loc.number,
                     tracking=self._report.tracking(self._path), index=self._at,
                     count=len(self._positions), graphic=loc.graphic, points=loc.points)
        self.reference_activated.emit(event)
        return True

    def _refresh(self):
        r, p, loc = self._report, self._path, self.location
        item = r.items[p] if p and r else None
        track, uid = r.tracking(p) if item else ("", "")
        title = item.name.label or item.kind if item else self._text("srEmpty")
        code = " / ".join(filter(None, (item.name.value, item.name.scheme))) if item else ""
        unit = " / ".join(filter(None, (item.unit.value, item.unit.scheme))) if item else ""
        value = item.display if item else ""
        _display(self._name, title, code)
        _display(self._value, value if value != title else "")
        _display(self._fields["srKind"], "  ·  ".join(filter(None, (item.kind, code))) if item else "—")
        _display(self._fields["srUnit"], unit or "—", item.unit.meaning if item else "")
        _display(self._fields["srTrack"], track or uid or "—", uid)
        hint = "srEmpty" if not item else "srUnlinked" if self._problem == "report.unlinked" else "srMissing"
        source, detail = self._text(hint), self._problem
        if loc:
            f = loc.frame
            desc = f.dimensions.get("modality", "")
            parts = [desc]
            if not loc.number or f.dimensions.get("frames", 1) > 1:
                parts.append(self._text("frameIndex", number=f.dimensions.get("frame", 1)))
            elif loc.number:
                parts.append(self._text("srSegFrame", number=loc.number))
            if loc.segment is not None:
                parts.append(self._text("srSegment", number=loc.segment))
            source = "  ·  ".join(filter(None, parts))
            detail = f.ref.key
            if loc.segmentation:
                detail += "\n"+loc.segmentation.key
        elif item and item.targets:
            detail += "\n"+item.targets[0].key
        _display(self._fields["srRef"], source, detail)
        self._preview.hint = self._text(hint)
        self._preview.counter = f"{self._at+1:03} / {len(self._positions):03}"
        self._preview.header = self._text("srImage")
        self._preview.display(loc, value if item and item.kind == "NUM" else "")
        self._go.setEnabled(bool(loc))
        self._prev.setVisible(len(self._positions) > 1)
        self._next.setVisible(len(self._positions) > 1)
        self._prev.setEnabled(self._at > 0)
        self._next.setEnabled(self._at+1 < len(self._positions))

    def _translate(self):
        self._title.setText(self._text("srTitle"))
        template = self._report.items[1,].template if self._report else ""
        parser = self._report.ref.parser if self._report else ""
        _display(self._format, parser+("  /  TID "+template if template else ""))
        self._subtitle.setText(self._text("srReport"))
        self._read.setText(self._text("srRead"))
        self._modes.set_items([self._text(k) for k in ("srTree", "srGroup")], emit=False)
        self._modes.set_current(self._mode, emit=False, animate=False)
        self._modes.setEnabled(bool(self._report and self._report.groups))
        self._expand.setEnabled(self._report is not None)
        self._expand.setText(self._text("srCollapse" if self._expanded else "srExpand"))
        self._tree.setAccessibleName(self._text("srReport"))
        self._tree.viewport().update()
        self._go.setText(self._text("srLocate"))
        for key, child in self._labels.items():
            child.setText(self._text(key))
        for button, key in ((self._prev, "srPrior"), (self._next, "srAfter")):
            button.setAccessibleName(self._text(key))
            button.setToolTip(self._text(key))
        self._preview.set_texts(self._texts)
        self._refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        narrow = self.width() < 612
        self._split.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight)
        self._split.setStretch(1, 2 if narrow else 1)
        self._title.setVisible(self.width() >= 432)
        self._format.setVisible(not narrow)
