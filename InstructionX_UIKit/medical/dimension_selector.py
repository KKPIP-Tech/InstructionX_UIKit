# -*- coding: utf-8 -*-
"""稀疏维度表的选择器。组合先验证唯一引用，再发出带修订与请求号的事件。"""

from PySide6.QtCore import QRectF, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from ..components import ComboBox, SegmentedControl, Slider
from ..i18n import tr, watch
from ..theme import T, ThemeManager, set_font, set_property
from ._render.controls import box
from ._render.view import label
from .dimensions import DimensionIndex
from .source import MedicalError


def _title(parent, scale="sm", weight="medium", role="primary"):
    item = QLabel(parent)
    item.setTextFormat(Qt.PlainText)
    item.setMinimumWidth(0)
    item.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    item.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
    set_font(item, scale, weight)
    if role != "primary":
        set_property(item, "role", role)
    return item


class _Band(SegmentedControl):
    def _item_widths(self):
        if not self.count():
            return []
        width = max(0, self.width()-4)
        return [(i+1)*width//self.count()-i*width//self.count() for i in range(self.count())]

    def minimumSizeHint(self):
        return QSize(0, T("layout.control.h.md"))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._realign_thumb()


class _Choice(QWidget):
    def __init__(self, owner, index):
        super().__init__(owner._form)
        self.owner, self.index = owner, index
        self.axis = axis = owner._doc.axes[index]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(T("layout.card.title_gap"))
        titles = QHBoxLayout()
        titles.setSpacing(T("layout.inline.gap"))
        self.title = _title(self, "sm", "semibold")
        titles.addWidget(self.title, 2)
        self.value = _title(self, role="primary")
        self.value.setAlignment(Qt.AlignVCenter | Qt.AlignRight)
        titles.addWidget(self.value, 1)
        layout.addLayout(titles)
        self.band = not axis.spatial and len(axis.labels) <= 5
        if self.band:
            self.control = _Band(axis.labels, parent=self)
            self.control.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.control.currentChanged.connect(self._pick)
        else:
            self.control = Slider(parent=self, maximum=len(axis.labels)-1)
            self.control.set_tip_enabled(False)
            self.control.valueChanged.connect(self._pick)
        layout.addWidget(self.control)

    def _pick(self, value):
        if not self.owner._readonly and self is self.owner._rows.get(self.index):
            if not self.owner._choose(self.index, value):
                self.sync()

    def sync(self):
        axis = self.axis
        current = self.owner._current[self.index]
        title = axis.title or axis.key
        if axis.unit:
            title = self.owner._text("dimUnit", title=title, unit=axis.unit)
        self.title.setText(title)
        self.title.setToolTip(title)
        self.control.setAccessibleName(title)
        self.control.setAccessibleDescription(axis.labels[current])
        self.control.setEnabled(not self.owner._readonly)
        self.value.setText(axis.labels[current])
        self.value.setToolTip(axis.labels[current])
        if self.band:
            for i in range(len(axis.labels)):
                self.control.set_item_enabled(i, self.owner._option(self.index, i) is not None)
            self.control.set_current(current, emit=False)
        else:
            with QSignalBlocker(self.control):
                self.control.setValue(current)


class _Matrix(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.cells = []
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumHeight(T("layout.control.h.md")*3)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def sizeHint(self):
        return QSize(350, 150)

    def paintEvent(self, event):
        self.cells = []
        if not self.owner._doc:
            return
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            self._draw(p)
        finally:
            p.end()

    @staticmethod
    def _subset(n, center, count):
        start = min(max(0, n-count), max(0, center-count//2))
        return range(start, min(n, start+count))

    def _draw(self, p):
        owner = self.owner
        i, j = owner._axes
        row_axis = owner._doc.axes[i]
        col_axis = owner._doc.axes[j] if j is not None else None
        h, w = self.height(), self.width()
        edge = min(96, w*.28)
        columns = self._subset(len(col_axis.labels), owner._current[j], max(1, int((w-edge)//64))) if col_axis else [0]
        rows = self._subset(len(row_axis.labels), owner._current[i], max(1, int((h-22)//24)))
        cw = (w-edge)/len(columns)
        rh = min(34, (h-22)/len(rows))
        for x, b in enumerate(columns):
            txt = col_axis.labels[b] if col_axis else owner._text("dimChoice")
            label(p, QRectF(edge+x*cw, 0, cw, 22), txt, "medical.muted", "sm")
        for y, a in enumerate(rows):
            sy = 22+y*rh
            label(p, QRectF(0, sy, edge-4, rh), row_axis.labels[a], "medical.muted", "sm",
                  align=Qt.AlignLeft | Qt.AlignVCenter)
            for x, b in enumerate(columns):
                coords = list(owner._current)
                coords[i] = a
                if col_axis:
                    coords[j] = b
                key = tuple(coords)
                count = len(owner._doc.records.get(key, ()))
                active = owner._current == key
                rect = QRectF(edge+x*cw+1, sy+1, cw-2, rh-2)
                text, bg, fg = "", "primary.subtle", "medical.ink"
                if active:
                    text, bg, fg = owner._text("dimCurrent"), "primary", "bg.base"
                elif not count:
                    text, bg, fg = owner._text("navGap"), "bg.muted", "medical.muted"
                elif count > 1:
                    text, bg, fg = owner._text("dimConflict"), "warning.subtle", "warning.hover"
                box(p, rect, bg, "medical.teal" if active and self.hasFocus() else None, radius=3)
                if text:
                    label(p, rect, text, fg, "xs")
                if count == 1:
                    self.cells.append((rect, key))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self.owner._readonly:
            for rect, key in self.cells:
                if rect.contains(event.position()):
                    self.owner.select(key)
                    event.accept()
                    return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        i, j = self.owner._axes
        k = event.key()
        if k in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Down, Qt.Key_Up) and not self.owner._readonly:
            dim = i if k in (Qt.Key_Down, Qt.Key_Up) or j is None else j
            step = -1 if k in (Qt.Key_Up, Qt.Key_Left) else 1
            target = list(self.owner._current)
            while 0 <= target[dim]+step < len(self.owner._doc.axes[dim].labels):
                target[dim] += step
                if self.owner._doc.resolve(target):
                    self.owner.select(target)
                    return
            return
        super().keyPressEvent(event)


class DimensionSelector(QWidget):
    """先选非空间维，再选空间层。矩阵可交换横纵轴并保留其余维度。"""

    index_changed = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._texts = {}
        self._doc, self._current = None, ()
        self._axes = (0, None)
        self._ticket = 0
        self._rows = {}
        self._readonly = False
        self._name = ""
        layout = QVBoxLayout(self)
        pad = T("layout.card.pad_x")
        layout.setContentsMargins(pad, T("layout.card.pad_top"), pad, T("layout.card.pad_bottom"))
        layout.setSpacing(T("layout.card.gap"))
        top = QHBoxLayout()
        self._header = _title(self, "md", "semibold")
        self._caption = _title(self, role="secondary")
        self._caption.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        top.addWidget(self._header, 1)
        top.addWidget(self._caption, 1)
        layout.addLayout(top)
        self._empty = _title(self, "md", role="secondary")
        self._empty.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._empty, 1)
        self._scroll = QScrollArea(self)
        self._scroll.setFrameShape(QScrollArea.NoFrame)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._form = QWidget(self._scroll)
        self._fields = QVBoxLayout(self._form)
        self._fields.setAlignment(Qt.AlignTop)
        self._fields.setContentsMargins(0, 0, 0, 0)
        self._fields.setSpacing(T("layout.card.gap") + T("layout.icon.gap"))
        self._scroll.setWidget(self._form)
        layout.addWidget(self._scroll, 3)
        self._options = QWidget(self)
        axes = QHBoxLayout(self._options)
        axes.setContentsMargins(0, 0, 0, 0)
        axes.setSpacing(T("layout.icon.gap"))
        self._combos = []
        self._heading = _title(self, "sm", "semibold")
        axes.addWidget(self._heading, 1)
        for _ in range(2):
            control = ComboBox(size="sm", parent=self._options)
            control.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            axes.addWidget(control, 1)
            control.currentIndexChanged.connect(self._switch)
            self._combos.append(control)
        layout.addWidget(self._options)
        self._matrix = _Matrix(self)
        layout.addWidget(self._matrix, 2)
        ThemeManager.instance().theme_changed.connect(self._sync)
        watch(self, "_sync")
        self._sync()

    def sizeHint(self):
        return QSize(440, 460)

    def minimumSizeHint(self):
        return QSize(248, 264)

    def _text(self, key, **values):
        if key in self._texts:
            return self._texts[key].format(**values)
        return tr(self, "medical."+key, **values)

    def set_texts(self, texts):
        """设置本实例文案覆盖，维度、取值和单位由轴定义提供。"""
        self._texts = dict(texts or {})
        self._sync()

    def set_read_only(self, enabled):
        """只读时不允许用户修改选择，宿主仍可设置索引。"""
        self._readonly = bool(enabled)
        self._sync()

    def clear(self):
        """清空来源，作废尚未完成的帧请求。"""
        self.set_document(None)

    def set_document(self, index, *, current=None, title=""):
        """装入 DimensionIndex。初始坐标必须对应唯一可用帧。"""
        selected = ()
        if index is not None:
            if not isinstance(index, DimensionIndex):
                raise TypeError("dimension.index")
            if current is not None:
                selected = index.coordinate(current)
            else:
                selected = next((k for k, v in index.records.items() if len(v) == 1), ())
            if not selected or not index.resolve(selected):
                raise MedicalError("dimension.unavailable")
        self._ticket += 1
        self._name = str(title) if index else ""
        for row in self._rows.values():
            self._fields.removeWidget(row)
            row.hide()
            row.deleteLater()
        self._rows.clear()
        self._doc = index
        self._current = selected
        self._matrix.cells.clear()
        for control in self._combos:
            with QSignalBlocker(control):
                control.clear()
                if index:
                    control.addItems([a.title or a.key for a in index.axes])
        if index:
            order = sorted(range(len(index.axes)), key=lambda i: index.axes[i].spatial)
            self._axes = (order[0], order[1] if len(order) > 1 else None)
            for i in order:
                self._rows[i] = row = _Choice(self, i)
                self._fields.addWidget(row)
            self._scroll.setMaximumHeight(self._fields.sizeHint().height()+T("layout.inline.gap"))
        self._sync()
        if index:
            self.index_changed.emit(self.selection())

    def selection(self):
        """返回候选帧、各轴下标、来源代次、表修订和本次请求号。"""
        if not self._doc:
            return None
        return dict(indices=self._doc.values(self._current), revision=self._doc.revision,
                    ref=self._doc.resolve(self._current), token=self._doc.token, ticket=self._ticket)

    def accepts(self, event):
        """异步读回时校验完整选择。返回同一组合也不能接收早先的请求。"""
        return bool(self._doc and event == self.selection())

    def _option(self, axis, value):
        target = list(self._current)
        target[axis] = value
        if len(self._doc.records.get(tuple(target), ())) == 1:
            return tuple(target)
        return None

    def _choose(self, axis, value):
        point = self._option(axis, value)
        if point is not None:
            return self.select(point)
        return False

    def select(self, indices):
        """按轴映射或下标序列切换。缺失或冲突时保持原选择并返回 False。"""
        if self._doc is None:
            return False
        key = self._doc.coordinate(indices)
        if not self._doc.resolve(key):
            return False
        if key != self._current:
            self._current = key
            self._ticket += 1
            self._sync()
            self.index_changed.emit(self.selection())
        return True

    def set_matrix_axes(self, row, column=None):
        """按轴键改变矩阵行列，其余维度固定为当前选择。"""
        if not self._doc:
            raise MedicalError("dimension.empty")
        keys = [axis.key for axis in self._doc.axes]
        if row not in keys or (column not in keys and not (len(keys) == 1 and column is None)) or row == column:
            raise MedicalError("dimension.axes")
        self._axes = keys.index(row), keys.index(column) if column is not None else None
        self._sync()

    def _switch(self, value):
        if value < 0 or not self._doc or self._readonly:
            return
        a, b = self._axes
        if self.sender() is self._combos[0]:
            self._axes = value, a if value == b else b
        else:
            self._axes = b if value == a else a, value
        self._sync()

    def _sync(self):
        self._caption.setText(self._name)
        self._header.setText(self._text("dimTitle"))
        self._empty.setText(self._text("emptySeries"))
        self._empty.setVisible(not self._doc)
        self._heading.setText(self._text("dimChoice"))
        self._matrix.setAccessibleName(self._text("dimChoice"))
        self._matrix.cells.clear()
        for widget in (self._scroll, self._options, self._matrix):
            widget.setVisible(bool(self._doc))
        if not self._doc:
            self._matrix.setAccessibleDescription("")
            self._matrix.update()
            return
        for n, control in enumerate(self._combos):
            control.setEnabled(not self._readonly)
            control.setAccessibleName(self._text("dimRows" if not n else "dimColumns"))
            control.setVisible(self._axes[n] is not None)
            with QSignalBlocker(control):
                control.setCurrentIndex(self._axes[n] if self._axes[n] is not None else -1)
        for row in self._rows.values():
            row.sync()
        names = [f"{axis.title or axis.key} {axis.labels[i]}" for axis, i in zip(self._doc.axes, self._current)]
        self._matrix.setAccessibleDescription(" · ".join(names))
        self._matrix.update()
