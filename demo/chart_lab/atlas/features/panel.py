# -*- coding: utf-8 -*-
"""预览下方的特性栏。按当前图的能力和实际列宽成组浏览，图表保持可见。"""

from dataclasses import replace
from math import ceil
from decimal import Decimal

from PySide6.QtCore import Qt, Signal, QSignalBlocker
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QStyle, QStyleOptionComboBox, QWidget

from InstructionX_UIKit.components import CheckBox, ColorPicker, ComboBox, DoubleSpinBox, LineEdit, SpinBox
from InstructionX_UIKit.theme import T, ThemeManager
from ....manual.primitives import Link, label
from .fields import activate, changes, paths


class _Choice(ComboBox):
    """为最长选项和当前样式的下拉箭头留足空间，包括换图后的分组名称。"""

    def minimumSizeHint(self):
        size = super().minimumSizeHint()
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        option.rect.setWidth(T("layout.sidebar.w"))
        edit = self.style().subControlRect(QStyle.CC_ComboBox, option, QStyle.SC_ComboBoxEditField, self)
        padding = option.rect.width()-edit.width()
        metrics = self.fontMetrics()
        text = max((metrics.horizontalAdvance(self.itemText(i)) for i in range(self.count())), default=0)
        size.setWidth(max(size.width(), text+padding+T("space.1")))
        return size

    def sizeHint(self):
        return super().sizeHint().expandedTo(self.minimumSizeHint())


class _Cell(QWidget):
    changed = Signal(str, object)

    def __init__(self, field, value, parent):
        super().__init__(parent)
        self.field = field
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(T("space.1"))
        if field.choices or field.bounds or field.token or field.limit:
            row.addWidget(label(self, field.title, "md", role="secondary"))
        if field.limit:
            widget = LineEdit(value, placeholder=field.title, size="sm", parent=self)
            widget.setMaxLength(field.limit)
            widget.editingFinished.connect(self._edited)
        elif field.token:
            widget = ColorPicker(value or T(field.token), size="sm", parent=self)
            widget.colorChanged.connect(self._color)
            ThemeManager.instance().theme_changed.connect(self._theme)
        elif field.choices:
            widget = _Choice([name for name, _ in field.choices], size="sm", parent=self)
            widget.setCurrentIndex(value)
            widget.currentIndexChanged.connect(self._changed)
        elif field.bounds:
            low, high, step = field.bounds
            if type(field.default) is float:
                decimals = max(1, *(-Decimal(str(v)).as_tuple().exponent for v in (*field.bounds, field.default)))
                widget = DoubleSpinBox(low, high, value, step, decimals=decimals, size="sm", parent=self)
            else:
                widget = SpinBox(low, high, value, step, size="sm", parent=self)
            widget.setKeyboardTracking(False)
            widget.valueChanged.connect(self._changed)
        else:
            widget = CheckBox(field.title, checked=value, size="sm", parent=self)
            widget.toggled.connect(self._changed)
        widget.setAccessibleName(field.title)
        info = "、".join(paths(field))
        self.hint = (field.hint+"\n" if field.hint else "")+info
        self.control = widget
        row.addWidget(widget, 1)

    def _edited(self):
        self._changed(self.control.text())

    def reflect(self, values, fields):
        field = self.field
        value = values.get(field.path, field.initial())
        hint = self.hint
        if width := field.outline(fields):
            if values.get(width, fields[width].initial()) == 0:
                hint = "选择颜色时将自动显示描边。\n"+hint
        for key, *allowed in field.requires:
            parent = fields[key]
            if values.get(key, parent.initial()) not in allowed:
                title = parent.choices[allowed[0]][0] if parent.choices else ("开启" if allowed[0] else "关闭")
                hint = f"调节时将把“{parent.title}”切换为“{title}”\n"+hint
        if value != field.initial() and not field.active(values, fields):
            hint = "当前设置暂未启用。\n"+hint
        self.setToolTip(hint)
        self.control.setToolTip(hint)
        self.control.setAccessibleDescription(hint)
        with QSignalBlocker(self.control):
            if field.choices:
                self.control.setCurrentIndex(value)
            elif field.bounds:
                self.control.setValue(value)
            elif field.limit:
                if value != self.control.text():
                    self.control.setText(value)
            elif field.token:
                self.control.set_color(value or T(field.token))
            else:
                self.control.setChecked(value)

    def _theme(self, *_):
        if self.field.path not in self.parent().values:
            with QSignalBlocker(self.control):
                self.control.set_color(T(self.field.token))

    def _color(self, value):
        self._changed(value.name())

    def _changed(self, value):
        self.changed.emit(self.field.path, value)


class FeatureBar(QWidget):
    """每次只实例化当前分组的控件。变更转换为公开选项路径，脚本和预览共用。"""

    changed = Signal(dict)

    def __init__(self, parent):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(T("space.2"))
        self.index = None
        self.browse = Link("特性", parent=self, symbol="settings", scale="md", height="space.6")
        self.browse.clicked.connect(self._browse)
        row.addWidget(self.browse)
        self.selector = _Choice(size="sm", parent=self)
        self.selector.setSizeAdjustPolicy(ComboBox.AdjustToContents)
        self.selector.setAccessibleName("图表特性分组")
        self.selector.setToolTip("切换下方特性分组，保留已调参数")
        self.selector.currentIndexChanged.connect(self._select)
        row.addWidget(self.selector)
        self.controls = QHBoxLayout()
        self.controls.setContentsMargins(0, 0, 0, 0)
        self.controls.setSpacing(T("space.3"))
        row.addLayout(self.controls, 1)
        self.next = Link("", parent=self, symbol="nav-arrow-right", height="space.6")
        self.next.clicked.connect(self._next)
        row.addWidget(self.next)
        self.pages = []
        self.cells = {}
        self.fields = {}
        self._defaults = {}
        self.values = {}
        self.groups = {}
        self._count = 0
        self.hide()

    def bind(self, form):
        if self.index is not None:
            self.index.hide()
        self.cells.clear()
        self.fields = {path: f for path, (_, f) in form.items()}
        self._defaults = self.fields.copy()
        self.values.clear()
        self.groups.clear()
        for path, (group, _) in form.items():
            self.groups.setdefault(group, []).append(path)
        self.browse.setText(f"特性 {len(form)}")
        self.browse.updateGeometry()
        self.browse.setAccessibleName(f"搜索全部 {len(form)} 项图表特性")
        self.browse.setToolTip(self.browse.accessibleName())
        self.setVisible(bool(form))
        self._reflow(True)

    def _browse(self):
        if self.index is None:
            from .index import FeatureIndex
            self.index = FeatureIndex(self)
            self.index.picked.connect(self.focus_option)
            self.index.cleared.connect(self.restore)
            self.index.reset.connect(self.restore_all)
        self.index.browse(self.browse, self.groups, self.fields, self.values)

    def focus_option(self, key, *, focus=True):
        for index, page in enumerate(self.pages):
            if key in page:
                self.selector.setCurrentIndex(index)
                if focus:
                    self.cells[key].control.setFocus(Qt.ShortcutFocusReason)
                return

    def _replace_choices(self, key, choices):
        field = self.fields[key]
        if field.choices == choices:
            return
        self.fields[key] = replace(field, choices=choices)
        if cell := self.cells.get(key):
            cell.field = self.fields[key]
            with QSignalBlocker(cell.control):
                cell.control.set_items([label for label, _ in choices])

        # 依赖所有非默认预设的子控件同样适用于拖动区间。仅在存在手动值时扩展。
        enabled = (key, *range(1, len(self._defaults[key].choices)))
        for name, original in self._defaults.items():
            if enabled in original.requires:
                rules = tuple((key, *range(1, len(choices))) if r == enabled else r for r in original.requires)
                self.fields[name] = replace(original, requires=rules)
                if cell := self.cells.get(name):
                    cell.field = self.fields[name]

    def reflect_choices(self, mapping):
        """保留最近一次拖动的自定义值。再次拖动时替换它，避免不断增加下拉菜单项。"""
        values = {}
        for key, value in mapping.items():
            base = self._defaults[key].choices
            index = next((i for i, (_, choice) in enumerate(base) if value == choice), None)
            if index is None:
                index = len(base)
                self._replace_choices(key, (*base, ("手动", value)))
            values[key] = index
        return self.shortcut(values)

    def copy_values(self, other):
        for key, field in self._defaults.items():
            if field.choices:
                self._replace_choices(key, other.fields[key].choices)
        self.values = other.values.copy()
        self._sync()
        if other.cells:
            self.focus_option(next(iter(other.cells)), focus=False)

    def shortcut(self, values):
        for key, raw in values.items():
            if raw == self.fields[key].initial():
                self.values.pop(key, None)
            else:
                activate(self.fields, self.values, key, raw)
        self._sync()
        return changes(self.fields, self.values)

    def restore_all(self):
        if self.values:
            self.values.clear()
            self._sync()
            self.changed.emit({})

    def restore(self, key):
        if key in self.values:
            self.values.pop(key)
            self._sync()
            self.changed.emit(changes(self.fields, self.values))

    def _reflow(self, initial=False):
        width = self.width()
        symbol = "settings" if width >= 2*T("layout.sidebar.w") else ""
        if symbol != self.browse.symbol:
            self.browse.symbol = symbol
            self.browse.updateGeometry()
            self.browse.update()
        reserved = T("layout.sidebar.w") - T("space.6")
        slot = reserved - T("space.16")
        count = max(1, min(4, (width - reserved) // slot))
        if not initial and count == self._count:
            return
        self._count = count
        selected = None
        if not initial:
            selected = next((k for k, c in self.cells.items() if c.control.hasFocus()), next(iter(self.cells), None))
        self.pages.clear()
        titles = []
        index = 0
        for group, keys in self.groups.items():
            total = ceil(len(keys)/count)
            for i in range(total):
                page = keys[i*count:(i+1)*count]
                if selected in page:
                    index = len(self.pages)
                self.pages.append(page)
                titles.append(group if total == 1 else f"{group}  {i+1}/{total}")
        with QSignalBlocker(self.selector):
            self.selector.set_items(titles)
            self.selector.setCurrentIndex(index)
        self.next.setVisible(len(self.pages)>1)
        self.selector.setEnabled(len(self.pages)>1)
        self._select(index)

    def _select(self, index):
        while self.controls.count():
            item = self.controls.takeAt(0)
            if widget := item.widget():
                widget.hide()
                widget.deleteLater()
        self.cells.clear()
        if not 0 <= index < len(self.pages):
            return
        for path in self.pages[index]:
            field = self.fields[path]
            cell = _Cell(field, self.values.get(path, field.initial()), self)
            self.cells[path] = cell
            self.controls.addWidget(cell)
            cell.changed.connect(self._change)
        self.controls.addStretch()
        following = self.selector.itemText((index+1) % len(self.pages))
        self.next.setAccessibleName("下一组特性  "+following)
        self.next.setToolTip(self.next.accessibleName())
        self._sync()

    def _sync(self):
        for cell in self.cells.values():
            cell.reflect(self.values, self.fields)

    def _change(self, key, raw):
        if self.sender() is not self.cells.get(key) and self.sender() is not None:
            return
        if raw == self.values.get(key, self.fields[key].initial()):
            return
        activate(self.fields, self.values, key, raw)
        self._sync()
        self.changed.emit(changes(self.fields, self.values))

    def _next(self):
        if self.pages:
            self.selector.setCurrentIndex((self.selector.currentIndex()+1) % len(self.pages))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow()
