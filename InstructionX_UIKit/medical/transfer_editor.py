# -*- coding: utf-8 -*-
"""可独立装配的传递函数编辑器，预览只接收明确提供的规则体。"""

from bisect import bisect_left
from collections import deque
from dataclasses import replace
from math import ceil, isfinite, log10

import numpy as np
from PySide6.QtCore import QRectF, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QBoxLayout, QGridLayout, QWidget

from ..components import Button, ColorPicker, ComboBox, DoubleSpinBox, SegmentedControl
from ..theme import T
from ._panel import Panel, caption, layout
from ._render.rays import default_curve
from ._render.view import ink, label
from ._transfer_plot import TransferPlot
from .models import readonly
from .transfer import INTERPOLATION, MAX_NODES, TransferCurve
from .volume import VolumeView


class _Preview(VolumeView):
    def __init__(self, editor, *args, **kwargs):
        self.editor = editor
        super().__init__(*args, **kwargs)

    def reset_view(self):
        self._drag = self._corner = None
        if self.volume is not None:
            self.set_camera(angles=(-18., 24., -12.), zoom=1.45, perspective=False, pan=(0., 0.))

    def _overlay(self, p):
        super()._overlay(p)
        if not self.volume:
            return
        e = self.editor
        w, h = self.width(), self.height()
        left, right = Qt.AlignLeft | Qt.AlignVCenter, Qt.AlignRight | Qt.AlignVCenter
        label(p, QRectF(12, 8, w-24, 24), e._text("tfPreview"), "medical.bright", "sm",
              align=left, weight="semibold")
        if self._title and w >= 198:
            label(p, QRectF(w*.5, 8, w*.5-12, 24), self._title, "medical.caption", "xs", align=right)
        if e._curve and w >= 234:
            label(p, QRectF(90, h-54, w-104, 20), e._node_label(), "medical.caption", "xs", align=right)
            label(p, QRectF(90, h-32, w-104, 22), e._point_label(), "medical.bright", "sm", align=right)

    def mousePressEvent(self, event):
        if event.button() != Qt.RightButton:
            super().mousePressEvent(event)


class TransferFunctionEditor(Panel):
    """编辑归一化节点，直方图和输入字段使用宿主声明的标量域。"""

    curve_changed = Signal(object)
    selection_changed = Signal(int)

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent)
        self._mode = 2
        self._curve = self._initial = self._hist = None
        self._domain = (0., 1.)
        self._selected = -1
        self._revision = 0
        self._past, self._future = deque(maxlen=64), deque(maxlen=64)
        self._bar.addStretch(1)
        self._modes = SegmentedControl(size="sm", parent=self._top)
        self._modes.currentChanged.connect(self._choose_mode)
        self._bar.addWidget(self._modes)
        self._reset = Button(size="sm", parent=self._top)
        self._reset.clicked.connect(self.reset)
        self._bar.addWidget(self._reset)
        self._middle = QWidget(self)
        self._body.addWidget(self._middle, 1)
        self._row = layout(self._middle, True, gap="layout.card.gap")
        self._preview = _Preview(self, self._middle, controls=False,
                                 backend="raster" if backend == "raster" else "auto")
        self._preview.setMinimumSize(158, 128)
        self._preview.hide()
        self._row.addWidget(self._preview, 31)
        group = QWidget(self._middle)
        self._row.addWidget(group, 69)
        stack = layout(group)
        self._plot = TransferPlot(self, group, backend)
        stack.addWidget(self._plot, 1)
        fields = QWidget(group)
        stack.addWidget(fields)
        self._grid = QGridLayout(fields)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(T("layout.inline.gap"))
        self._input = DoubleSpinBox(parent=fields, size="sm", decimals=4)
        self._alpha = DoubleSpinBox(parent=fields, minimum=0., maximum=100., suffix="%", size="sm", decimals=2)
        self._color = ColorPicker(ink("primary"), size="sm", parent=fields)
        self._styles = ComboBox(size="sm", parent=fields)
        self._fields = (self._input, self._alpha, self._color, self._styles)
        self._labels = [caption(fields, scale="sm", role="secondary") for _ in self._fields]
        self._narrow = None
        for field in self._input, self._alpha:
            field.setKeyboardTracking(False)
        self._input.valueChanged.connect(self._change_input)
        self._alpha.valueChanged.connect(self._change_alpha)
        self._color.colorChanged.connect(self._change_color)
        self._styles.currentIndexChanged.connect(self._change_style)
        self._footer = QWidget(group)
        stack.addWidget(self._footer)
        bar = layout(self._footer, True)
        self._node = caption(self._footer, scale="sm", role="secondary")
        bar.addWidget(self._node)
        bar.addStretch()
        self._undo = Button(size="sm", parent=self._footer)
        self._redo = Button(size="sm", parent=self._footer)
        self._remove = Button(size="sm", parent=self._footer)
        for button, handler in ((self._undo, self.undo), (self._redo, self.redo), (self._remove, self.remove_node)):
            button.clicked.connect(handler)
            bar.addWidget(button)
        self._arrange()
        self._translate()

    @property
    def backend(self):
        """体预览的渲染后端，可用于判断大型数据能否自动打开。"""
        return self._preview.backend

    def sizeHint(self):
        return QSize(974, 534)

    def _arrange(self):
        preview = self._preview.volume is not None
        small = self.width() < 706 and preview
        narrow = self.width() < (812 if preview and not small else 536)
        self._row.setDirection(QBoxLayout.TopToBottom if small else QBoxLayout.LeftToRight)
        self._title.setVisible(self.width() >= 474)
        self._node.setVisible(self.width() >= (732 if preview and not small else 426))
        if narrow == self._narrow:
            return
        self._narrow = narrow
        cols = 2 if narrow else 4
        for j, (term, field) in enumerate(zip(self._labels, self._fields)):
            self._grid.addWidget(term, (j//cols)*2, j % cols)
            self._grid.addWidget(field, (j//cols)*2+1, j % cols)
        self._color.set_show_text(not narrow or self.width() >= 342)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def _translate(self):
        self._title.setText(self._text("tfTitle"))
        self._modes.set_items([self._text(k) for k in ("tfColor", "volumeOpacity", "tfLinked")], emit=False)
        self._modes.set_current(self._mode, emit=False, animate=False)
        for item, key in ((self._undo, "tfUndo"), (self._redo, "tfRedo"),
                          (self._remove, "tfRemove"), (self._reset, "tfReset")):
            item.setText(self._text(key))
        for title, field, key in zip(self._labels, self._fields,
                                      ("tfInput", "volumeOpacity", "tfColor", "tfStyle")):
            title.setText(self._text(key))
            field.setAccessibleName(title.text())
        with QSignalBlocker(self._styles):
            self._styles.clear()
            self._styles.addItems([self._text(k) for k in ("tfLinear", "tfStep", "tfSmooth")])
        self._plot.setAccessibleName(self._title.text())
        self._plot.setToolTip(self._text("tfHint"))
        self._preview.set_texts(self._texts)
        self._sync()

    def set_read_only(self, enabled):
        """锁定数据编辑，仍允许选择节点和检查预览。"""
        self._plot._drag = None
        super().set_read_only(enabled)

    def set_histogram(self, counts, domain, *, curve=None, volume=None, title="", selected=0):
        """设置等宽分桶和标量域。可附带已标定体用于预览，换源时清除历史和拖动。"""
        hist = readonly(counts, dtype=float, ndim=1)
        a, b = map(float, domain)
        if (not 0 < len(hist) <= 65536 or not np.isfinite(hist).all() or hist.min() < 0
                or not hist.max() or not isfinite(b-a) or a >= b):
            raise ValueError("transfer.histogram")
        if curve is None:
            curve = TransferCurve(default_curve())
        if not isinstance(curve, TransferCurve) or type(selected) is not int or not 0 <= selected < len(curve.points):
            raise ValueError("transfer.node")
        self.clear()
        if volume is not None:
            self._preview.set_document(volume, title=title)
            self._preview.set_window(a+(b-a)*.5, b-a)
            self._preview.set_box_visible(False)
            self._preview.set_camera(zoom=1.45, perspective=False, pan=(0., 0.))
            self._preview.show()
        self._domain = (a, b)
        self._hist = hist/hist.max()
        self._revision = max(curve.revision, self._revision+1)
        self._curve = self._initial = replace(curve, revision=self._revision)
        self._selected = selected
        self._arrange()
        self._sync(changed=True)

    def clear(self):
        """释放预览、直方图、曲线与两侧历史。"""
        self._plot._drag = self._curve = self._initial = self._hist = None
        self._past.clear()
        self._future.clear()
        self._preview.hide()
        self._preview.clear()
        self._selected = -1
        self._arrange()
        self._sync()

    def curve(self):
        """当前不可变曲线，未装入直方图时为 None。"""
        return self._curve

    def preview(self):
        """返回可选体绘制预览的视口，宿主可调节相机。"""
        return self._preview

    def selected_node(self):
        """当前零基节点索引，空态为 -1。"""
        return self._selected

    def select_node(self, index):
        """同步选中折线、颜色带、数值与预览中的同一节点。"""
        if self._curve is None or type(index) is not int or not 0 <= index < len(self._curve.points):
            raise ValueError("transfer.index")
        if index != self._selected:
            self._plot._drag = None
            self._selected = index
            self._sync()
            self.selection_changed.emit(index)

    def _apply(self, curve, index, *, record=True):
        if self._read_only or not self._curve:
            return False
        if curve.points == self._curve.points and curve.interpolation == self._curve.interpolation:
            self._sync()
            return False
        if record:
            self._past.append((self._curve, self._selected))
        self._future.clear()
        self._publish(curve, index)
        return True

    def _publish(self, curve, index):
        self._revision += 1
        self._curve = replace(curve, revision=self._revision)
        old, self._selected = self._selected, index
        self._sync(changed=True)
        current = self._curve
        self.curve_changed.emit(current)
        if self._curve is current and index != old:
            self.selection_changed.emit(index)

    def set_curve(self, curve):
        """替换曲线并将变动写入撤销历史。"""
        if not self._curve or self._read_only:
            return False
        if not isinstance(curve, TransferCurve):
            raise TypeError("transfer.curve")
        self._plot._drag = None
        return self._apply(curve, min(self._selected, len(curve.points)-1))

    def add_node(self, position, *, color=None, opacity=None):
        """插入归一化位置，未给定的值按当前插值求取。设备精度下重合时只选中。"""
        if self._read_only or not self._curve:
            return False
        if not 0 <= position <= 1:
            raise ValueError("transfer.position")
        points = list(self._curve.points)
        j = bisect_left(points, position, key=lambda pt: pt[0])
        for k in (j-1, j):
            if 0 <= k < len(points) and np.float32(points[k][0]) == np.float32(position):
                self.select_node(k)
                return False
        if len(points) >= MAX_NODES:
            return False
        r, g, b, a = self._curve.sample(position)
        points.insert(j, (position, QColor.fromRgbF(r, g, b) if color is None else color,
                          a if opacity is None else opacity))
        self._plot._drag = None
        return self._apply(replace(self._curve, points=points), j)

    def remove_node(self):
        """移除选中内点，域的两个端点始终保留。"""
        if not self._curve or not 0 < self._selected < len(self._curve.points)-1:
            return False
        points = list(self._curve.points)
        points.pop(self._selected)
        self._plot._drag = None
        return self._apply(replace(self._curve, points=points), self._selected)

    def _drag_node(self, i, x, alpha, start):
        if self._read_only or not self._curve:
            return
        points = list(self._curve.points)
        if i in (0, len(points)-1):
            x = points[i][0]
        else:
            lo = np.nextafter(np.float32(points[i-1][0]), np.float32(1.))
            hi = np.nextafter(np.float32(points[i+1][0]), np.float32(0.))
            x = max(float(lo), min(float(hi), x))
        points[i] = x, points[i][1], min(1., max(0., alpha))
        self._apply(replace(self._curve, points=points), i, record=start is None or start is self._curve)

    def undo(self):
        """撤销一次操作，连续拖动仅占一项，恢复后生成新修订。"""
        return self._restore(self._past, self._future)

    def redo(self):
        """重做上次撤销的操作。"""
        return self._restore(self._future, self._past)

    def _restore(self, source, target):
        if self._read_only or not source:
            return False
        self._plot._drag = None
        target.append((self._curve, self._selected))
        self._publish(*source.pop())
        return True

    def reset(self):
        """恢复初始节点与插值，保留可撤销历史。"""
        if self._initial:
            return self.set_curve(self._initial)
        return False

    def _choose_mode(self, i):
        self._mode = i
        self._plot._drag = None
        self._sync()

    def _change_style(self, i):
        if self._curve and i >= 0:
            self.set_curve(replace(self._curve, interpolation=INTERPOLATION[i]))

    def _change_input(self, raw):
        if self._curve:
            a, b = self._domain
            self._drag_node(self._selected, (raw-a)/(b-a), self._curve.points[self._selected][2], None)

    def _change_alpha(self, value):
        if self._curve and self._mode:
            self._drag_node(self._selected, self._curve.points[self._selected][0], value/100, None)

    def _change_color(self, color):
        if self._curve and self._mode != 1:
            points = list(self._curve.points)
            x, _, a = points[self._selected]
            points[self._selected] = x, color, a
            self.set_curve(replace(self._curve, points=points))

    def _value(self, x):
        a, b = self._domain
        return a+x*(b-a)

    def _format(self, x):
        return f"{self._value(x):.5g}"

    def _node_label(self):
        return self._text("tfNode", current=f"{self._selected+1:02}", count=f"{len(self._curve.points):02}")

    def _point_label(self):
        x, _, a = self._curve.points[self._selected]
        return self._text("tfValue", value=self._format(x), alpha=f"{a*100:.0f}")

    def _sync(self, changed=False):
        curve = self._curve
        editable = curve is not None and not self._read_only
        interior = editable and 0 < self._selected < len(curve.points)-1
        self._input.setEnabled(interior)
        self._alpha.setEnabled(editable and self._mode != 0)
        self._color.setEnabled(editable and self._mode != 1)
        self._styles.setEnabled(editable)
        self._remove.setEnabled(interior)
        self._undo.setEnabled(editable and bool(self._past))
        self._redo.setEnabled(editable and bool(self._future))
        self._reset.setEnabled(editable)
        self._node.setText(self._node_label() if curve else "")
        self._plot.setAccessibleDescription(self._point_label() if curve else "")
        with QSignalBlocker(self._input), QSignalBlocker(self._alpha), QSignalBlocker(self._color), QSignalBlocker(self._styles):
            x, color, alpha = curve.points[self._selected] if curve else (0., ink("primary"), 0.)
            a, b = self._domain if curve else (0., 1.)
            self._input.setDecimals(max(0, min(12, ceil(5-log10(b-a)))))
            self._input.setRange(a, b)
            self._input.setSingleStep((b-a)/len(self._hist) if curve else 1.)
            self._input.setValue(self._value(x) if curve else 0.)
            self._alpha.setValue(alpha*100)
            self._color.set_color(color)
            self._styles.setCurrentIndex(INTERPOLATION.index(curve.interpolation) if curve else -1)
        if self._preview.volume:
            if changed:
                self._preview.set_transfer(curve)
            else:
                self._preview._refresh()
        self._plot._refresh()
