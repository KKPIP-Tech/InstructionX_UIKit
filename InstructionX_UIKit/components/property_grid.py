# -*- coding: utf-8 -*-
"""基于 Model/View 的属性网格。

``PropertyGrid`` 只展示和编辑调用方提供的属性条目。它不读取对象反射、
不创建业务字段，也不包含演示数据。属性值通过稳定 ID 访问，编辑后由信号
交给宿主处理。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time
from enum import Enum
import json
from types import MappingProxyType

from PySide6.QtCore import (
    QAbstractTableModel,
    QDate,
    QDateTime,
    QEvent,
    QModelIndex,
    QTime,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
    QDateTimeEdit,
    QDoubleSpinBox,
    QFileDialog,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QStyledItemDelegate,
    QTableView,
    QTimeEdit,
    QHBoxLayout,
    QWidget,
)

from InstructionX_UIKit.theme import T, ThemeManager, set_font, set_property
from ..i18n import bind_locale, bind_text, default_text, resolve, text_value, tr, watch
from ._model_view import (
    close_table_editor, configure_fixed_rows, notify_table_entry, table_cursor_target,
)
from .color_picker import ColorPicker

_EDITOR_KINDS = frozenset(
    {
        "auto",
        "text",
        "integer",
        "number",
        "bool",
        "enum",
        "date",
        "time",
        "datetime",
        "color",
        "file",
        "directory",
        "structured",
        "custom",
    }
)

__all__ = ["PropertyEditorSpec", "PropertyEntry", "PropertyGrid"]


@dataclass(frozen=True)
class PropertyEditorSpec:
    """属性值编辑器描述。

    ``kind`` 支持 ``text``、``integer``、``number``、``bool``、``enum``、
    ``date``、``time``、``datetime``、``color``、``file``、``directory``、
    ``structured`` 和 ``custom``。编辑器选项由调用方提供，组件不会读取
    业务对象或执行文件写入。自定义编辑器通过 ``factory`` 创建控件，
    ``get_value`` 和 ``set_value`` 负责值的读写。
    """

    kind: str = "auto"
    options: Mapping[str, object] = field(default_factory=dict)
    factory: Callable[[QWidget], QWidget] | None = None
    get_value: Callable[[QWidget], object] | None = None
    set_value: Callable[[QWidget, object], None] | None = None

    def __post_init__(self) -> None:
        kind = str(self.kind).strip().casefold()
        if not kind:
            raise ValueError("属性编辑器类型不能为空")
        if kind not in _EDITOR_KINDS:
            raise ValueError(f"不支持的属性编辑器类型: {kind}")
        if not isinstance(self.options, Mapping):
            raise TypeError("属性编辑器 options 必须是映射")
        if self.factory is not None and not callable(self.factory):
            raise TypeError("属性编辑器 factory 必须可调用")
        if self.get_value is not None and not callable(self.get_value):
            raise TypeError("属性编辑器 get_value 必须可调用")
        if self.set_value is not None and not callable(self.set_value):
            raise TypeError("属性编辑器 set_value 必须可调用")
        object.__setattr__(self, "kind", kind)
        object.__setattr__(self, "options", MappingProxyType(dict(self.options)))

    @classmethod
    def custom(
        cls,
        factory: Callable[[QWidget], QWidget],
        *,
        get_value: Callable[[QWidget], object] | None = None,
        set_value: Callable[[QWidget, object], None] | None = None,
        options: Mapping[str, object] | None = None,
    ) -> "PropertyEditorSpec":
        """创建宿主提供的自定义编辑器描述。"""
        return cls(
            "custom",
            options or {},
            factory=factory,
            get_value=get_value,
            set_value=set_value,
        )


@dataclass(frozen=True)
class PropertyEntry:
    """一个可展示的属性条目。"""

    property_id: str
    label: str
    value: object = None
    group: str = ""
    editable: bool = True
    editor: PropertyEditorSpec | str | None = None

    def __post_init__(self) -> None:
        property_id = str(self.property_id).strip()
        label = str(self.label).strip()
        group = str(self.group).strip()
        if not property_id or not label:
            raise ValueError("属性 ID 和标签不能为空")
        object.__setattr__(self, "property_id", property_id)
        object.__setattr__(self, "label", label)
        object.__setattr__(self, "group", group)
        object.__setattr__(self, "editable", bool(self.editable))
        editor = self.editor
        if isinstance(editor, str):
            editor = PropertyEditorSpec(editor)
        elif editor is not None and not isinstance(editor, PropertyEditorSpec):
            raise TypeError("属性 editor 必须是字符串或 PropertyEditorSpec")
        object.__setattr__(self, "editor", editor)


class _PropertyModel(QAbstractTableModel):
    """PropertyGrid 的内部两列表格模型。"""

    value_changed = Signal(str, object)
    _HEADERS = ("property_grid.name", "property_grid.value")

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._entries: list[PropertyEntry] = []

    @property
    def entries(self) -> tuple[PropertyEntry, ...]:
        return tuple(self._entries)

    def entry_at(self, row: int) -> PropertyEntry | None:
        """返回指定行的属性条目，越界时返回 ``None``。"""
        if 0 <= int(row) < len(self._entries):
            return self._entries[int(row)]
        return None

    def set_entries(self, entries: Sequence[PropertyEntry]) -> None:
        self.beginResetModel()
        self._entries = list(entries)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._entries)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else 2

    def data(self, index: QModelIndex, role=Qt.DisplayRole):
        if not index.isValid() or index.row() >= len(self._entries):
            return None
        entry = self._entries[index.row()]
        if index.column() == 0:
            if role == Qt.DisplayRole:
                return (tr(self, "property_grid.group", group=entry.group, label=entry.label)
                        if entry.group else entry.label)
            if role == Qt.ToolTipRole and entry.group:
                return entry.group
            return None
        if index.column() != 1:
            return None
        if role == Qt.EditRole:
            return entry.value
        if role == Qt.CheckStateRole and isinstance(entry.value, bool):
            return Qt.Checked if entry.value else Qt.Unchecked
        if role == Qt.DisplayRole:
            return _display_value(entry.value, self)
        return None

    def headerData(self, section: int, orientation, role=Qt.DisplayRole):  # noqa: N802
        if role != Qt.DisplayRole or orientation != Qt.Horizontal:
            return None
        return tr(self, self._HEADERS[section]) if 0 <= section < len(self._HEADERS) else None

    def flags(self, index: QModelIndex):
        flags = super().flags(index)
        if not index.isValid():
            return flags
        entry = self._entries[index.row()]
        if index.column() == 1 and entry.editable:
            flags |= Qt.ItemIsEditable
            if isinstance(entry.value, bool):
                flags |= Qt.ItemIsUserCheckable
        return flags

    def setData(self, index: QModelIndex, value, role=Qt.EditRole) -> bool:  # noqa: N802
        if not index.isValid() or index.column() != 1:
            return False
        entry = self._entries[index.row()]
        if not entry.editable:
            return False
        try:
            if isinstance(value, str) and (isinstance(entry.value, bool)
                                           or _editor_spec(entry).kind == "bool"):
                # 原有布尔输入别名保持有效，另接受当前界面唯一的显示名。
                yes = tr(self, "property_grid.yes").strip().casefold()
                no = tr(self, "property_grid.no").strip().casefold()
                candidate = value.strip().casefold()
                if candidate and yes != no and candidate in (yes, no):
                    value = candidate == yes
            normalized = _coerce_editor_value(entry, value, role)
        except (TypeError, ValueError):
            return False
        if normalized == entry.value:
            return True
        updated = replace(entry, value=normalized)
        self._entries[index.row()] = updated
        self.dataChanged.emit(index, index, [Qt.DisplayRole, Qt.EditRole, Qt.CheckStateRole])
        self.value_changed.emit(updated.property_id, updated.value)
        return True

    def index_of(self, property_id: str) -> int:
        key = str(property_id)
        for row, entry in enumerate(self._entries):
            if entry.property_id == key:
                return row
        return -1

    def set_value(self, property_id: str, value: object) -> bool:
        row = self.index_of(property_id)
        if row < 0:
            return False
        return self.setData(self.index(row, 1), value, Qt.EditRole)


def _display_value(value: object, context=None) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return tr(context, "property_grid.yes" if value else "property_grid.no")
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, QColor):
        return value.name().upper()
    if isinstance(value, (QDate, QTime, QDateTime)):
        return value.toString(Qt.ISODate)
    if isinstance(value, (date, datetime, time)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def _coerce_value(old: object, value: object, role: int) -> object:
    if isinstance(old, bool):
        if role == Qt.CheckStateRole:
            return value == Qt.Checked
        if isinstance(value, str):
            normalized = value.strip().casefold()
            if normalized in {"true", "1", "yes", default_text("property_grid.yes")}:
                return True
            if normalized in {"false", "0", "no", default_text("property_grid.no")}:
                return False
            raise ValueError("布尔值格式无效")
        return bool(value)
    if isinstance(old, Enum):
        if isinstance(value, type(old)):
            return value
        for member in type(old):
            if value in (member.name, member.value, str(member.value)):
                return member
        raise ValueError("枚举值无效")
    if isinstance(old, datetime):
        if isinstance(value, QDateTime):
            return value.toPython()
        if isinstance(value, datetime):
            return value
        raise TypeError("时间戳值类型无效")
    if isinstance(old, date) and not isinstance(old, datetime):
        if isinstance(value, QDate):
            return value.toPython()
        if isinstance(value, date) and not isinstance(value, datetime):
            return value
        raise TypeError("日期值类型无效")
    if isinstance(old, time):
        if isinstance(value, QTime):
            return value.toPython()
        if isinstance(value, time):
            return value
        raise TypeError("时间值类型无效")
    if isinstance(old, QDate) and isinstance(value, QDate):
        return value
    if isinstance(old, QDate):
        raise TypeError("Qt 日期值类型无效")
    if isinstance(old, QDateTime) and isinstance(value, QDateTime):
        return value
    if isinstance(old, QDateTime):
        raise TypeError("Qt 时间戳值类型无效")
    if isinstance(old, QTime) and isinstance(value, QTime):
        return value
    if isinstance(old, QTime):
        raise TypeError("Qt 时间值类型无效")
    if isinstance(old, QColor):
        color = value if isinstance(value, QColor) else QColor(value)
        if not color.isValid():
            raise ValueError("颜色值无效")
        return color
    if isinstance(old, QColor):
        raise TypeError("颜色值类型无效")
    if isinstance(old, (dict, list, tuple)) and isinstance(value, str):
        parsed = json.loads(value)
        if isinstance(old, tuple):
            if not isinstance(parsed, list):
                raise ValueError("结构化值类型不匹配")
            return tuple(parsed)
        if not isinstance(parsed, type(old)):
            raise ValueError("结构化值类型不匹配")
        return parsed
    if isinstance(old, (dict, list, tuple)):
        if not isinstance(value, type(old)):
            raise TypeError("结构化值类型不匹配")
        return value
    if old is None:
        return value
    if isinstance(old, int) and not isinstance(old, bool):
        return int(value)
    if isinstance(old, float):
        return float(value)
    if isinstance(old, str):
        return str(value)
    return value


def _coerce_editor_value(entry: PropertyEntry, value: object, role: int) -> object:
    """按显式编辑器类型归一化值，保持宿主可预测的值类型。"""
    spec = _editor_spec(entry)
    kind = spec.kind
    if kind in {"auto", "custom", "file", "directory", "text"}:
        return _coerce_value(entry.value, value, role)
    if kind == "bool":
        return _coerce_value(True, value, role)
    if kind == "integer":
        return int(value)
    if kind == "number":
        return float(value)
    if kind == "enum":
        for _, candidate in _enum_choices(spec.options, entry.value):
            if value == candidate or value == str(candidate):
                return candidate
        return _coerce_value(entry.value, value, role)
    if kind == "date":
        if isinstance(value, QDate):
            return value.toPython() if isinstance(entry.value, date) and not isinstance(entry.value, datetime) else value
        if isinstance(value, (date, QDate)):
            return value
        converted = QDate.fromString(str(value), Qt.ISODate)
        if not converted.isValid():
            raise ValueError("日期值无效")
        return converted.toPython()
    if kind == "datetime":
        if isinstance(value, QDateTime):
            return value.toPython() if isinstance(entry.value, datetime) else value
        if isinstance(value, (datetime, QDateTime)):
            return value
        converted = QDateTime.fromString(str(value), Qt.ISODate)
        if not converted.isValid():
            raise ValueError("时间戳值无效")
        return converted.toPython()
    if kind == "time":
        if isinstance(value, QTime):
            return value.toPython() if isinstance(entry.value, time) else value
        if isinstance(value, (time, QTime)):
            return value
        converted = QTime.fromString(str(value), Qt.ISODate)
        if not converted.isValid():
            converted = QTime.fromString(str(value), "hh:mm:ss")
        if not converted.isValid():
            raise ValueError("时间值无效")
        return converted.toPython()
    if kind == "color":
        color = value if isinstance(value, QColor) else QColor(str(value))
        if not color.isValid():
            raise ValueError("颜色值无效")
        return color
    if kind == "structured":
        if isinstance(value, str):
            value = json.loads(value)
        if not isinstance(value, (dict, list, tuple)):
            raise TypeError("结构化值类型无效")
        return value
    return value


def _infer_editor_kind(value: object) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, Enum):
        return "enum"
    if isinstance(value, int) and not isinstance(value, bool):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, QColor):
        return "color"
    if isinstance(value, QDate) or (isinstance(value, date) and not isinstance(value, datetime)):
        return "date"
    if isinstance(value, QDateTime) or isinstance(value, datetime):
        return "datetime"
    if isinstance(value, QTime) or isinstance(value, time):
        return "time"
    if isinstance(value, (dict, list, tuple)):
        return "structured"
    return "text"


def _editor_spec(entry: PropertyEntry) -> PropertyEditorSpec:
    spec = entry.editor or PropertyEditorSpec()
    if spec.kind != "auto":
        return spec
    kind = _infer_editor_kind(entry.value)
    options = dict(spec.options)
    if kind == "enum" and "choices" not in options:
        options["choices"] = [(member.name, member) for member in type(entry.value)]
    return PropertyEditorSpec(
        kind,
        options,
        factory=spec.factory,
        get_value=spec.get_value,
        set_value=spec.set_value,
    )


def _enum_choices(options: Mapping[str, object], current: object) -> list[tuple[str, object]]:
    choices = options.get("choices", ())
    if isinstance(choices, Mapping):
        return [(str(label), value) for label, value in choices.items()]
    result = []
    for choice in choices:
        if isinstance(choice, (tuple, list)) and len(choice) == 2:
            result.append((str(choice[0]), choice[1]))
        else:
            result.append((str(choice), choice))
    if not result and isinstance(current, Enum):
        result = [(member.name, member) for member in type(current)]
    return result


class _PathEditor(QWidget):
    """文件或目录路径编辑器，只负责展示和选择路径。"""

    def __init__(self, kind: str, options: Mapping[str, object], parent=None):
        super().__init__(parent)
        self._kind = kind
        self._options = options
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(int(T("space.1")))
        self.line_edit = QLineEdit(self)
        self.button = QPushButton(self)
        bind_text(self.button, "property_grid.browse")
        self.button.clicked.connect(self._browse)
        layout.addWidget(self.line_edit, 1)
        layout.addWidget(self.button, 0)

    def value(self) -> str:
        return self.line_edit.text()

    def set_value(self, value: object) -> None:
        self.line_edit.setText("" if value is None else str(value))

    def _browse(self) -> None:
        key = "property_grid.directory" if self._kind == "directory" else "property_grid.file"
        title = str(self._options.get("dialog_title", tr(self, key)))
        current = self.line_edit.text()
        if self._kind == "directory":
            path = QFileDialog.getExistingDirectory(self, title, current)
        else:
            path, _ = QFileDialog.getOpenFileName(
                self,
                title,
                current,
                str(self._options.get("filter", tr(self, "property_grid.filter"))),
            )
        if path:
            self.line_edit.setText(path)


class _BooleanEditor(QComboBox):
    """刷新可见选项，保留正在编辑的布尔值。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.addItem("", False)
        self.addItem("", True)
        self._retranslate()
        watch(self)

    def _retranslate(self):
        self.setItemText(0, tr(self, "property_grid.no"))
        self.setItemText(1, tr(self, "property_grid.yes"))


class _PropertyDelegate(QStyledItemDelegate):
    """按属性条目创建编辑器的委托。"""

    def createEditor(self, parent, option, index):  # noqa: N802
        model = index.model()
        entry = model.entry_at(index.row()) if hasattr(model, "entry_at") else None
        if entry is None or not entry.editable or index.column() != 1:
            return None
        spec = _editor_spec(entry)
        kind = spec.kind
        options = spec.options
        if kind == "custom":
            if spec.factory is None:
                raise ValueError("custom 属性编辑器缺少 factory")
            editor = spec.factory(parent)
            if not isinstance(editor, QWidget):
                raise TypeError("custom factory 必须返回 QWidget")
            return editor
        if kind == "enum" or kind == "bool":
            editor = _BooleanEditor(parent) if kind == "bool" else QComboBox(parent)
            if kind == "enum":
                for label, value in _enum_choices(options, entry.value):
                    editor.addItem(label, value)
            editor.activated.connect(lambda *_: self.commitData.emit(editor))
            return editor
        if kind == "integer":
            editor = QSpinBox(parent)
            bind_locale(editor)
            editor.setRange(int(options.get("minimum", -2147483647)), int(options.get("maximum", 2147483647)))
            editor.setSingleStep(max(1, int(options.get("single_step", 1))))
            return editor
        if kind == "number":
            editor = QDoubleSpinBox(parent)
            bind_locale(editor)
            editor.setRange(float(options.get("minimum", -1e12)), float(options.get("maximum", 1e12)))
            editor.setDecimals(max(0, int(options.get("decimals", 3))))
            editor.setSingleStep(float(options.get("single_step", 0.1)))
            return editor
        if kind == "date":
            editor = QDateEdit(parent)
            bind_locale(editor)
            editor.setCalendarPopup(bool(options.get("calendar_popup", True)))
            return editor
        if kind == "datetime":
            editor = QDateTimeEdit(parent)
            bind_locale(editor)
            editor.setCalendarPopup(bool(options.get("calendar_popup", True)))
            return editor
        if kind == "time":
            editor = QTimeEdit(parent)
            bind_locale(editor)
            return editor
        if kind == "color":
            return ColorPicker(size="md", parent=parent)
        if kind in {"file", "directory"}:
            return _PathEditor(kind, options, parent)
        if kind == "structured":
            editor = QPlainTextEdit(parent)
            editor.setTabChangesFocus(True)
            return editor
        return QLineEdit(parent)

    def setEditorData(self, editor, index):  # noqa: N802
        value = index.model().data(index, Qt.EditRole)
        entry = index.model().entry_at(index.row())
        spec = _editor_spec(entry)
        kind = spec.kind
        if kind == "custom":
            if spec.set_value is not None:
                spec.set_value(editor, value)
            elif hasattr(editor, "setValue"):
                editor.setValue(value)
            elif hasattr(editor, "setText"):
                editor.setText(_display_value(value, editor))
            return
        if kind in {"enum", "bool"}:
            target = editor.findData(value)
            if target < 0:
                target = editor.findText(_display_value(value, editor))
            if target >= 0:
                editor.setCurrentIndex(target)
        elif kind == "integer":
            editor.setValue(int(value or 0))
        elif kind == "number":
            editor.setValue(float(value or 0))
        elif kind == "date":
            editor.setDate(value if isinstance(value, QDate) else QDate(value.year, value.month, value.day))
        elif kind == "datetime":
            editor.setDateTime(value if isinstance(value, QDateTime) else QDateTime(value))
        elif kind == "time":
            editor.setTime(value if isinstance(value, QTime) else QTime(value.hour, value.minute, value.second, value.microsecond // 1000))
        elif kind == "color":
            editor.set_color(value)
        elif kind in {"file", "directory"}:
            editor.set_value(value)
        elif kind == "structured":
            editor.setPlainText(json.dumps(value, ensure_ascii=False, indent=2))
        else:
            editor.setText("" if value is None else str(value))

    def setModelData(self, editor, model, index):  # noqa: N802
        entry = model.entry_at(index.row())
        spec = _editor_spec(entry)
        kind = spec.kind
        try:
            if kind == "custom":
                if spec.get_value is not None:
                    value = spec.get_value(editor)
                elif hasattr(editor, "value"):
                    value = editor.value()
                elif hasattr(editor, "text"):
                    value = editor.text()
                else:
                    raise TypeError("custom 编辑器缺少 get_value")
            elif kind in {"enum", "bool"}:
                value = editor.currentData()
            elif kind in {"integer", "number"}:
                value = editor.value()
            elif kind in {"date", "datetime", "time"}:
                value = {"date": editor.date, "datetime": editor.dateTime, "time": editor.time}[kind]()
            elif kind == "color":
                value = editor.color()
            elif kind in {"file", "directory"}:
                value = editor.value()
            elif kind == "structured":
                value = json.loads(editor.toPlainText() or "null")
            else:
                value = editor.text()
        except (TypeError, ValueError, json.JSONDecodeError):
            return
        model.setData(index, value, Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):  # noqa: N802
        editor.setGeometry(option.rect)


class PropertyGrid(QTableView):
    """展示和编辑属性条目的两列表格。"""

    property_changed = Signal(str, object)

    def __init__(
        self,
        entries: Sequence[PropertyEntry] | Mapping[str, object] | None = None,
        *,
        empty_text: str = default_text("property_grid.empty"),
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._empty_text = text_value(empty_text)
        self._model = _PropertyModel(self)
        self._model.value_changed.connect(self.property_changed)
        self.setModel(self._model)
        self.setItemDelegate(_PropertyDelegate(self))

        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(
            QAbstractItemView.DoubleClicked
            | QAbstractItemView.EditKeyPressed
            | QAbstractItemView.SelectedClicked
        )
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.ElideRight)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

        configure_fixed_rows(self.verticalHeader(), 28)
        horizontal = self.horizontalHeader()
        horizontal.setHighlightSections(False)
        horizontal.setStretchLastSection(False)
        horizontal.setSectionResizeMode(0, QHeaderView.Stretch)
        horizontal.setSectionResizeMode(1, QHeaderView.Interactive)
        horizontal.resizeSection(1, 180)

        self._empty_label = QLabel(self.viewport())
        self._empty_label.setTextFormat(Qt.PlainText)
        self._empty_label.setAlignment(Qt.AlignCenter)
        self._empty_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        set_property(self._empty_label, "role", "tertiary")
        set_font(self._empty_label, "md")
        self.viewport().installEventFilter(self)
        ThemeManager.instance().theme_changed.connect(self.viewport().update)
        self._model.modelReset.connect(self._update_empty_overlay)
        watch(self)
        if entries is not None:
            self.set_entries(entries)
        else:
            self._update_empty_overlay()

    def _retranslate(self):
        # 仅更新表头与绘制内容。重置模型或发出编辑通知会丢弃未提交的输入。
        self._model.headerDataChanged.emit(Qt.Horizontal, 0, 1)
        self._update_empty_overlay()
        self.viewport().update()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        notify_table_entry(self, event.reason())

    def moveCursor(self, action, modifiers) -> QModelIndex:  # noqa: N802
        return table_cursor_target(self, action, super().moveCursor(action, modifiers))

    def closeEditor(self, editor, hint) -> None:  # noqa: N802
        close_table_editor(self, editor, hint, super().closeEditor)

    def set_entries(
        self,
        entries: Sequence[PropertyEntry] | Mapping[str, object],
    ) -> None:
        """替换属性条目，重复 ID 或非法条目会显式失败。"""
        normalized = _normalize_entries(entries)
        self._model.set_entries(normalized)
        self._update_empty_overlay()

    def entries(self) -> tuple[PropertyEntry, ...]:
        """返回属性条目的不可变快照。"""
        return self._model.entries

    def value(self, property_id: str) -> object | None:
        """返回属性值，不存在时返回 ``None``。"""
        row = self._model.index_of(property_id)
        if row < 0:
            return None
        return self._model.entries[row].value

    def set_value(self, property_id: str, value: object) -> bool:
        """按稳定 ID 更新可编辑属性值。"""
        return self._model.set_value(property_id, value)

    def set_empty_text(self, text: str) -> None:
        """设置无属性时的占位文案。"""
        self._empty_text = str(text)
        self._update_empty_overlay()

    def empty_text(self) -> str:
        """返回当前空态文案。"""
        return resolve(self, self._empty_text)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if watched is self.viewport() and event.type() == QEvent.Resize:
            self._update_empty_overlay()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._update_empty_overlay()

    def _update_empty_overlay(self, *_args) -> None:
        viewport = self.viewport()
        self._empty_label.setGeometry(viewport.rect())
        available = max(0, viewport.width() - T("space.6"))
        self._empty_label.setText(
            self._empty_label.fontMetrics().elidedText(
                self.empty_text(), Qt.ElideRight, available
            )
        )
        self._empty_label.setVisible(self._model.rowCount() == 0)
        self._empty_label.raise_()


def _normalize_entries(
    entries: Sequence[PropertyEntry] | Mapping[str, object],
) -> tuple[PropertyEntry, ...]:
    if isinstance(entries, Mapping):
        values = tuple(
            value
            if isinstance(value, PropertyEntry)
            else PropertyEntry(str(key), str(key), value)
            for key, value in entries.items()
        )
    elif isinstance(entries, Sequence) and not isinstance(entries, (str, bytes, bytearray)):
        values = tuple(entries)
    else:
        raise TypeError("属性条目必须是 PropertyEntry 数组或映射")
    if any(not isinstance(entry, PropertyEntry) for entry in values):
        raise TypeError("属性条目必须是 PropertyEntry")
    ids = [entry.property_id for entry in values]
    if len(set(ids)) != len(ids):
        raise ValueError("属性 ID 不能重复")
    return values
