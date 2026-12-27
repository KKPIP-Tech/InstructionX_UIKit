# -*- coding: utf-8 -*-
"""检视器的蒙版数值栏。手柄、路径参数与精确节点编辑使用同一个草稿。"""

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QSizePolicy,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..i18n import bind_text, tr, watch
from ..media._surface import ink
from ..theme import T, set_font
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .line_edit import LineEdit
from .segmented import SegmentedControl
from .slider import Slider


def _text(parent, key=None, *, emphasis=False):
    label = QLabel(parent)
    label.setTextFormat(Qt.PlainText)
    set_font(label, "sm", "semibold" if emphasis else "regular")
    if key:
        bind_text(label, "media."+key)
    return label


def _layout(box, parent=None):
    root = box(parent)
    root.setContentsMargins(0, 0, 0, 0)
    root.setSpacing(T("layout.inline.gap"))
    return root


def _button(parent, label, action, primary=False):
    b = Button(parent=parent, variant="primary" if primary else "default")
    bind_text(b, "media."+label)
    b.clicked.connect(action)
    return b


def _field(parent):
    edit = LineEdit(parent=parent, size="sm")
    edit.setMinimumWidth(T("layout.control.h.md")*2)
    edit.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    edit.setAlignment(Qt.AlignRight)
    return edit


class MaskPanel(QWidget):
    """控件只更改局部草稿。所有提交与失败回执均由现有编辑通道转发。"""

    modes = ("add", "subtract", "intersect")
    names = ("maskPosition", "maskIncoming", "maskOutgoing")
    fields = ("point", "incoming", "outgoing")

    def __init__(self, viewer):
        super().__init__(viewer)
        self.v = viewer
        self.tool = viewer._masks
        self.hide()
        self.setMinimumWidth(184)
        self.setMaximumWidth(252)
        self._keys = self._list = self._path = None
        self._loading = False
        self._invalid = self._reason = ""
        self._changed = set()
        self._last = 2
        self._index = 0
        space = T("layout.inline.gap")
        col = _layout(QVBoxLayout, self)
        col.setContentsMargins(space, space, space, space)
        self.paths = ComboBox(parent=self)
        bind_text(self.paths, "media.maskPick", "accessibleName")
        self.paths.activated.connect(self._choose_path)
        col.addWidget(self.paths)
        self.name = _text(self, emphasis=True)
        self.name.setWordWrap(True)
        col.addWidget(self.name)
        self.badge = _text(self, emphasis=True)
        self.badge.setWordWrap(True)
        col.addWidget(self.badge)
        self.tabs = SegmentedControl(parent=self)
        bind_text(self.tabs, "media.maskPanel", "accessibleName")
        col.addWidget(self.tabs)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setAutoFillBackground(False)
        scroll.viewport().setAutoFillBackground(False)
        scroll.viewport().setProperty("role", "plain")
        self.stack = QStackedWidget(scroll)
        scroll.setWidget(self.stack)
        self.stack.setAutoFillBackground(False)
        self.stack.setProperty("role", "plain")
        self.tabs.currentChanged.connect(self.stack.setCurrentIndex)
        col.addWidget(scroll, 1)
        self._path_page()
        self._node_page()
        for i in range(self.stack.count()):
            self.stack.widget(i).setProperty("role", "plain")
        self.proposal = QWidget(self)
        self.proposal.setProperty("role", "plain")
        choices = _layout(QHBoxLayout, self.proposal)
        self.keep = _button(self.proposal, "maskManual", self._keep)
        self.accept = _button(self.proposal, "maskLoad", self._accept)
        bind_text(self.accept, "media.maskResult", "toolTip")
        bind_text(self.keep, "media.maskKeep", "toolTip")
        choices.addWidget(self.keep)
        choices.addWidget(self.accept)
        col.addWidget(self.proposal)
        self.info = _text(self)
        self.info.setWordWrap(True)
        col.addWidget(self.info)
        self.recover = _button(self, "maskRecover", self._recover)
        col.addWidget(self.recover)
        row = _layout(QHBoxLayout)
        self.cancel = _button(self, "cancel", viewer.cancel_edit)
        self.apply = _button(self, "maskSubmit", self._commit, True)
        row.addWidget(self.cancel)
        row.addWidget(self.apply)
        col.addLayout(row)
        viewer.edit_rejected.connect(self._reject)
        viewer.mask_edit_requested.connect(self.refresh)
        viewer.mask_previewed.connect(self.refresh)
        viewer.mask_selection_changed.connect(self.refresh)
        watch(self)
        self._retranslate()

    def _path_page(self):
        page = QWidget(self.stack)
        self.stack.addWidget(page)
        root = _layout(QVBoxLayout, page)
        self.values = {}
        labels = []
        for name, key, suffix in (("feather_px", "maskFeather", "maskPx"), ("expand_px", "maskExpand", "maskPx"),
                                  ("opacity", "maskOpacity", "maskPercent")):
            row = _layout(QHBoxLayout)
            label = _text(page, key)
            field = _field(page)
            self.values[name] = field
            field.setObjectName(name)
            bind_text(field, "media."+key, "accessibleName")
            label.setBuddy(field)
            field.textEdited.connect(self._typed)
            field.editingFinished.connect(self._read)
            row.addWidget(label)
            row.addWidget(field, 1)
            unit = _text(page, suffix)
            labels.append((label, unit))
            row.addWidget(unit)
            root.addLayout(row)
            if name == "feather_px":
                self.feather = Slider(parent=page)
                bind_text(self.feather, "media.maskFeather", "accessibleName")
                self.feather.valueChanged.connect(self._slide)
                root.addWidget(self.feather)
        self._labels = labels
        self.invert = CheckBox(parent=page)
        bind_text(self.invert, "media.maskInvert")
        self.invert.clicked.connect(self._flags)
        root.addWidget(self.invert)
        root.addWidget(_text(page, "maskCombine"))
        self.combine = SegmentedControl(size="sm", parent=page)
        bind_text(self.combine, "media.maskCombine", "accessibleName")
        self.combine.currentChanged.connect(self._flags)
        root.addWidget(self.combine)
        order = _layout(QHBoxLayout)
        self.up = _button(page, "maskRaise", self._up)
        self.down = _button(page, "maskLower", self._down)
        order.addWidget(self.up)
        order.addWidget(self.down)
        root.addLayout(order)
        root.addStretch(1)

    def _node_page(self):
        page = QWidget(self.stack)
        self.stack.addWidget(page)
        col = _layout(QVBoxLayout, page)
        self.nodes = ComboBox(parent=page)
        bind_text(self.nodes, "media.maskSelectNode", "accessibleName")
        self.nodes.activated.connect(self._choose_node)
        col.addWidget(self.nodes)
        grid = _layout(QGridLayout)
        self.coords = []
        col.setSpacing(T("space.1"))
        grid.setVerticalSpacing(T("space.1"))
        grid.setColumnStretch(2, 1)
        for i, name in enumerate(self.names):
            grid.addWidget(_text(page, name), 2*i, 0, 2, 1)
            for j, axis in enumerate(("maskX", "maskY")):
                f = _field(page)
                f.setObjectName(self.fields[i]+str(j))
                label = _text(page, axis)
                label.setBuddy(f)
                grid.addWidget(label, 2*i+j, 1)
                grid.addWidget(f, 2*i+j, 2)
                f.textEdited.connect(self._typed)
                f.editingFinished.connect(self._read)
                self.coords.append(f)
        col.addLayout(grid)
        self.link = CheckBox(parent=page)
        bind_text(self.link, "media.linkTangents")
        self.link.clicked.connect(self._linked)
        col.addWidget(self.link)
        row = _layout(QHBoxLayout)
        self.corner = _button(page, "maskCorner", self._corner)
        self.insert = _button(page, "maskInsert", self._insert)
        bind_text(self.insert, "media.maskInsertHelp", "toolTip")
        row.addWidget(self.corner)
        row.addWidget(self.insert)
        col.addLayout(row)
        note = _text(page, "maskUnits")
        note.setWordWrap(True)
        col.addWidget(note)
        col.addStretch(1)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(ink("bg.subtle"))
            r = T("radius.md")
            p.drawRoundedRect(self.rect(), r, r)

    def _retranslate(self):
        def items(control, keys):
            i = control.current()
            control.set_items([tr(self, "media."+key) for key in keys], emit=False)
            control.set_current(max(0, i), animate=False, emit=False)
        items(self.tabs, ("maskPath", "maskPoint"))
        items(self.combine, ("maskAdd", "maskSubtract", "maskIntersect"))
        for i, widget in enumerate(self.coords):
            widget.setAccessibleName(tr(self, "media.maskNumber", name=tr(self, "media."+self.names[i//2]),
                                        axis=tr(self, "media."+("x", "y")[i % 2])))
        for column in zip(*self._labels):
            size = max(label.sizeHint().width() for label in column)
            for label in column:
                label.setFixedWidth(size + size % 2)
        width = max(self.combine.sizeHint().width(), self.stack.minimumSizeHint().width()) + 2*T("layout.gutter")
        self.setMinimumWidth(max(184, min(252, width + width % 2)))
        self._keys = self._list = None
        self.refresh()

    def _choose_path(self, index):
        if not self.tool.draft and 0 <= index < len(self.tool.paths):
            path = self.tool.paths[index]
            self.tool.select(path.id, path.nodes[0].id if path.nodes else None)

    def _choose_node(self, index):
        if self._path and not self._invalid and 0 <= index < len(self._path.nodes):
            self.tool.select(self._path.id, self._path.nodes[index].id)

    def _typed(self):
        if not self._loading:
            f = self.sender()
            self._changed.add(f)
            if f in self.coords[2:]:
                self._last = self.coords.index(f)//2
            self._status()

    def _read(self):
        if not self._changed or self._loading:
            return not self._invalid
        path = self._path
        if not path or not self._editable():
            self.refresh(reset=True)
            return False
        try:
            edits = {k: float(f.text())/(100 if k == "opacity" else 1)
                     for k, f in self.values.items() if f in self._changed}
            path = replace(path, **edits)
            if any(f in self._changed for f in self.coords):
                node = path.nodes[self._index]
                points = {}
                for i, k in enumerate(self.fields):
                    base = getattr(node, k)
                    pair = tuple(float(f.text()) if f in self._changed else base[j]
                                 for j, f in enumerate(self.coords[i*2:i*2+2]))
                    if pair != base:
                        points[k] = pair
                changed = replace(node, **points)
                if changed.linked and set(points).intersection(("incoming", "outgoing")):
                    side = self.fields[self._last]
                    changed = changed.tangent(side, getattr(changed, side))
                path = self._replace_node(path, changed)
        except (ValueError, OverflowError):
            return self._error()
        return self._preview(path)

    def _error(self):
        self._invalid = "media.maskOutside"
        self._status()
        return False

    def _replace_node(self, path, node):
        frame = self.v.displayed_frame
        if not frame or not all(0 <= x <= n for x, n in zip(node.point, frame.source_size)):
            raise ValueError("节点超出源画面")
        return path.with_node(self._index, node)

    def _editable(self):
        return bool(self._path and not self._path.locked and self.tool.visible and not self.tool.read_only
                    and not self.tool.session.pending and self.v._ready())

    def _preview(self, path):
        if not self._editable():
            return False
        self._changed.clear()
        self._invalid = self._reason = ""
        if path == self._path:
            self.refresh()
            return True
        if path.nodes:
            self.tool.node = path.nodes[self._index].id
        self.tool.active = path.id
        ok = self.tool.edit(path, preview=True)
        self.refresh()
        return ok

    def _linked(self):
        if not self._editable() or self._invalid:
            return
        node = replace(self._path.nodes[self._index], linked=self.link.isChecked())
        if node.linked:
            side = self.fields[self._last]
            if not any(getattr(node, side)):
                side = self.fields[3-self._last]
            node = node.tangent(side, getattr(node, side))
        self._preview(self._replace_node(self._path, node))

    def _insert(self):
        if not self._editable() or not self._path.closed or self._invalid:
            return
        new = self._path.insert(self._index, .5)
        self._index += 1
        self._preview(new)

    def _corner(self):
        if not self._editable() or self._invalid:
            return
        node = replace(self._path.nodes[self._index], incoming=(0, 0), outgoing=(0, 0), linked=False)
        self._preview(self._path.with_node(self._index, node))

    def _flags(self):
        if not self._loading and self._editable() and not self._invalid:
            self._preview(replace(self._path, inverted=self.invert.isChecked(),
                                  combine=self.modes[self.combine.current()]))

    def _slide(self, number):
        if not self._loading and self._editable() and not self._invalid:
            self._preview(replace(self._path, feather_px=number))

    def _keep(self):
        self.v.resolve_mask_result(False)

    def _accept(self):
        self.v.resolve_mask_result(True)

    def _up(self):
        if self._path and self.up.isEnabled():
            self.v.move_mask(self._path.id, self.paths.currentIndex()-1)

    def _down(self):
        if self._path and self.down.isEnabled():
            self.v.move_mask(self._path.id, self.paths.currentIndex()+1)

    def _commit(self):
        if self._read() and self._editable():
            self.v.commit_mask()
            self.refresh(reset=True)

    def _reject(self, operation, reason):
        edit = self.tool.session.last_rejected
        if edit and operation is edit:
            self._reason = reason
            self.refresh(reset=True)

    def _can_recover(self):
        edit = self.tool.session.last_rejected
        frame = self.v.displayed_frame
        return bool(edit and edit.kind == "mask" and frame and edit.context["frame"] == frame.identity
                    and not self.tool.draft
                    and self.tool.session.revision == edit.base_revision and self.tool.visible
                    and not self.tool.read_only and not self.tool.session.pending and self.v._ready())

    def _recover(self):
        if self._can_recover():
            edit = self.tool.session.last_rejected
            self.tool.active, self.tool.node = edit.after.id, edit.context.get("node_id")
            self._reason = ""
            self.tool.edit(edit.after, preview=True)
            self.refresh(reset=True)

    def _status(self):
        p = self._path
        edit = self._editable()
        dirty = bool(self.tool.draft or self._changed)
        msg = ""
        if self.tool.session.pending:
            msg = tr(self, "media.pending")
        elif self.tool.proposal:
            msg = tr(self, "media.maskOffer")
        elif self._invalid:
            msg = tr(self, self._invalid)
        elif self._reason and self.tool.session.last_rejected and not dirty:
            msg = tr(self, "media.maskFailed", reason=self._reason)
        elif not p:
            msg = tr(self, "media.maskNoPath")
        elif p.locked or self.tool.read_only:
            msg = tr(self, "media.readonly")
        elif not p.closed:
            msg = tr(self, "media.maskClosedOnly")
        self.info.setText(msg)
        self.info.setVisible(bool(msg))
        self.paths.setVisible(self.paths.count() > 1)
        self.paths.setEnabled(not dirty and self.paths.count() > 1 and not self.tool.session.pending)
        self.name.setVisible(self.paths.count() == 1)
        self.name.setText(self.paths.currentText() if self.paths.count() == 1 else "")
        self.tabs.setEnabled(p is not None)
        self.nodes.setEnabled(bool(p and p.nodes and not self._invalid and not self.tool.gesture))
        self.cancel.setEnabled(dirty or bool(self._invalid))
        self.apply.setEnabled(bool(edit and p.closed and dirty and not self._invalid and not self.tool.proposal))
        self.proposal.setVisible(bool(self.tool.proposal))
        self.accept.setEnabled(not self.tool.gesture and self.tool.can_change_stack())
        paths = self.tool.paths
        i = self.paths.currentIndex()
        move = bool(edit and not dirty and not self.tool.proposal and not self.tool.gesture
                    and self.tool.can_change_stack() and len(paths) > 1 and 0 <= i < len(paths))
        self.up.setEnabled(move and i > 0 and not paths[i-1].locked)
        self.down.setEnabled(move and i < len(paths)-1 and not paths[i+1].locked)
        self.up.setVisible(len(paths) > 1)
        self.down.setVisible(len(paths) > 1)
        self.recover.setVisible(self._can_recover() and bool(self._reason))
        for widget in self.values.values():
            widget.setEnabled(edit)
        for widget in self.coords:
            widget.setEnabled(bool(edit and p.nodes and not self.tool.gesture))
        for widget in (self.combine, self.invert, self.feather):
            widget.setEnabled(bool(edit and not self._invalid))
        for widget in (self.link, self.corner, self.insert):
            widget.setEnabled(bool(edit and p.nodes and not self._invalid and p.closed))

    def refresh(self, *_, reset=False):
        if self._loading or self.v.tool not in self.tool.names:
            return
        if reset:
            self._changed.clear()
            self._invalid = ""
        if not self.tool.session.last_rejected:
            self._reason = ""
        self._loading = True
        try:
            self._load()
            self._status()
        finally:
            self._loading = False

    def _load(self):
        paths = self.tool.current()
        path = self._path = self.tool.draft or self.tool.selected or (paths[0] if paths else None)
        keys = tuple((p.id, p.label) for p in paths)
        if self._keys != keys:
            self.paths.set_items([name or tr(self, "media.maskLabel", number=i+1) for i, (_, name) in enumerate(keys)])
            self._keys = keys
        if path:
            self.paths.setCurrentIndex(next((i for i, p in enumerate(paths) if path.id == p.id), -1))
        nodes = path.nodes if path else ()
        self.badge.setText(tr(self, "media.maskBadge", count=len(nodes), state=tr(
            self, "media.maskClosed" if path.closed else "media.maskOpen")) if path else "")
        self._index = next((i for i, n in enumerate(nodes)
                            if self.tool.active == path.id and n.id == self.tool.node), 0)
        if len(nodes) != self._list:
            self.nodes.set_items([tr(self, "media.maskIndex", index=i+1, count=len(nodes)) for i in range(len(nodes))])
            self._list = len(nodes)
        if nodes:
            self.nodes.setCurrentIndex(self._index)
        for k, field in self.values.items():
            if field not in self._changed:
                value = getattr(path, k)*(100 if k == "opacity" else 1) if path else None
                field.setText(f"{value:.9g}" if value is not None else "")
        for i, field in enumerate(self.coords):
            if field not in self._changed:
                value = getattr(nodes[self._index], self.fields[i//2])[i%2] if nodes else None
                field.setText(f"{value:.10g}" if nodes else "")
                field.setToolTip(str(value) if nodes else "")
        self.link.setChecked(bool(nodes and nodes[self._index].linked))
        self.invert.setChecked(bool(path and path.inverted))
        self.combine.set_current(self.modes.index(path.combine) if path else 0, animate=False, emit=False)
        if not self.feather.isSliderDown():
            self.feather.setMaximum(min(2**31-1, max(100, round(path.feather_px) if path else 0)))
            self.feather.setValue(round(min(2**31-1, path.feather_px)) if path else 0)
