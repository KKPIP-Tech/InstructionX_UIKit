# -*- coding: utf-8 -*-
"""按设备标识保留选择的可翻页表组。每次绘制从同一快照读取原下标。"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from PySide6.QtCore import QRectF, Qt

from ..theme import T
from .channels import member, sequence, unit_name
from .drawing import ink, label, pen


class IndexedSelection:
    """按主键而非屏幕位置选中，点击或方向键移动，回车展开当前通道。"""

    _id_column = "ids"
    _record_key = ""
    _id_kind = "str"
    _selection_signal = "selection_changed"
    _column_width = 144
    _columns_max = 6
    _minimum = (224, 194)
    _preferred = (580, 300)

    def __init__(self, parent=None, *, clock=None):
        self._index = {}
        self._selected = None
        self._expanded = False
        super().__init__(parent, clock=clock)

    def _identifiers(self):
        for i, row in enumerate(sequence(self._value(self._id_column, trusted=True))):
            value = row
            if self._record_key:
                value = row.get(self._record_key) if isinstance(row, Mapping) else None
            identifier, _ = member(value, self._id_kind, self._now(), trusted=True)
            if identifier is not None and identifier != "":
                yield identifier, i

    def _changed(self, previous):
        pairs = tuple(self._identifiers())
        totals = Counter(k for k, i in pairs)
        self._index = {k: i for k, i in pairs if totals[k] == 1}
        if self._selected not in self._index:
            self._selected = next(iter(self._index), None)
            self._expanded = False

    def selected_id(self):
        """当前查看的设备或通道编号。重排后仍由编号定位。"""
        return self._selected

    def set_selected_id(self, key) -> None:
        """按当前帧内唯一的编号选中。编号缺失或重复时拒绝选择。"""
        self._check_thread()
        if key not in self._index:
            raise KeyError(key)
        if self._selected != key:
            self._selected = key
            self._accessible()
            self.update()
            self._selection_changed(key)

    def _selection_changed(self, key):
        getattr(self, self._selection_signal).emit(key)

    def _expand(self, value):
        self._expanded = value
        self._accessible()
        self.update()

    def _at(self, key, field, kind=None):
        if key not in self._index:
            return None, "missing"
        source = self._id_column if self._record_key else field
        values = sequence(self._value(source))
        i = self._index[key]
        if i >= len(values):
            state = self.quality(source)
            return None, "missing" if state == "valid" else state
        value = values[i]
        if self._record_key:
            value = value.get(field) if isinstance(value, Mapping) else None
        kind = kind or self._fields[source].rstrip("?").removesuffix("[]").rstrip("?")
        result, status = member(value, kind, self._now())
        if status == "valid" and self.quality(source) == "suspect":
            status = "suspect"
        return result, status

    def _cell(self, key, field, kind=None, *, digits=None, units=True):
        value, state = self._at(key, field, kind)
        if value is None:
            return self._text(state)
        if isinstance(value, bool):
            return self._text("on" if value else "off")
        if isinstance(value, str):
            return value
        text = f"{value:g}" if digits is None else f"{value:.{digits}f}"
        unit = unit_name(kind or self._fields[field].rstrip("?").removesuffix("[]").rstrip("?"))
        if unit and units:
            text += " " + self._text("unit."+field, self._text("unit."+unit, unit))
        if state != "valid":
            text += " " + self._text(state)
        return text

    def _step(self, delta):
        if self._index:
            keys = tuple(self._index)
            self.set_selected_id(keys[(keys.index(self._selected)+delta) % len(keys)])

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Left, Qt.Key_Up):
            self._step(-1)
        elif key in (Qt.Key_Right, Qt.Key_Down):
            self._step(1)
        elif key in (Qt.Key_Return, Qt.Key_Enter) and self._index:
            if not event.isAutoRepeat():
                self._expand(not self._expanded)
        elif key == Qt.Key_Escape and self._expanded:
            self._expand(False)
        else:
            super().keyPressEvent(event)

    def _boxes(self):
        if not self._index:
            return {}
        gap = T("layout.inline.gap")
        rect = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        columns = self._config.get("columns", self._columns_max)
        count = min(columns, max(1, int(rect.width()/self._column_width)), len(self._index))
        keys = tuple(self._index)
        start = min(len(keys)-count, keys.index(self._selected)//count*count)
        if len(keys) > count:
            rect.adjust(0, 0, 0, -self._hit_size())
        w = (rect.width()+gap)/count
        return {key: QRectF(rect.x()+i*w, rect.y(), w-gap, rect.height())
                for i, key in enumerate(keys[start:start+count])}

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            boxes = self._boxes()
            for key, box in boxes.items():
                if box.contains(event.position()):
                    self.set_selected_id(key)
                    return
            if len(boxes) < len(self._index) and event.position().y() > self.height()-self._hit_size()-8:
                self._step(-1 if event.position().x() < self.width()/2 else 1)
                return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        boxes = self._boxes()
        if not boxes:
            state = self.quality(self._id_column)
            if state == "valid":
                state = "invalid" if len(sequence(self._value(self._id_column))) else "empty"
            label(p, area, self._text(state), "text.secondary")
            return
        gap = T("layout.icon.gap")
        for key, box in boxes.items():
            chosen = self._selected == key
            p.setBrush(ink("bg.muted" if chosen else "bg.base"))
            p.setPen(pen("instrument.actual" if chosen else "border", 1.5 if chosen else 1))
            p.drawRoundedRect(box, T("radius.md"), T("radius.md"))
            self._draw_column(p, box.adjusted(gap, gap, -gap, -gap), key, chosen)
        if len(boxes) < len(self._index):
            box = QRectF(0, area.height()-self._hit_size()-gap, area.width(), self._hit_size())
            pos = tuple(self._index).index(self._selected)+1
            label(p, box, f"‹     {pos} / {len(self._index)}     ›", "text.secondary", weight="medium")


class RecordRows(IndexedSelection):
    """统一行命中和按页浏览。具体列、排序和详情由各视图定义。"""

    _preferred = (656, 326)
    _minimum = (264, 235)
    _record_key = "id"
    _head_height = 42
    _title_height = None
    _foot_height = 52
    _row_height = 50
    _compact_width = 474

    def _ordered(self):
        return tuple(self._index)

    def set_selected_id(self, key) -> None:
        """按可见行编号选中并定位。隐藏和无效记录不能成为当前行。"""
        if key not in self._ordered():
            raise KeyError(key)
        super().set_selected_id(key)

    def _changed(self, previous):
        old = self._selected
        super()._changed(previous)
        keys = self._ordered()
        if old not in keys:
            self._selected = keys[0] if keys else None
            self._expanded = False

    def _configured(self, previous):
        self._changed(None)
        self._accessible()

    def _step(self, delta):
        keys = self._ordered()
        if keys:
            self.set_selected_id(keys[(keys.index(self._selected)+delta) % len(keys)])

    def _boxes(self):
        keys = self._ordered()
        if not keys:
            return {}
        gap = T("layout.inline.gap")
        width = self.width()-2*gap
        height = self.height()-self._head_height-self._foot_height
        step = max(self._row_height + (16 if width < self._compact_width else 0), self._hit_size())
        count = max(1, min(len(keys), int(height//step)))
        step = min(step*1.32, height/count)
        pos = keys.index(self._selected) if self._selected in keys else 0
        start = min(len(keys)-count, pos//count*count)
        return {key: QRectF(gap, self._head_height+i*step, width, step)
                for i, key in enumerate(keys[start:start+count])}

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for key, row in self._boxes().items():
                if row.contains(event.position()):
                    self.set_selected_id(key)
                    return
            if event.position().y() <= self._head_height:
                self._step(-1 if event.position().x() < self.width()/2 else 1)
                return
        super(IndexedSelection, self).mousePressEvent(event)

    def wheelEvent(self, event):
        if len(self._ordered()) > len(self._boxes()) and self.hasFocus() and event.angleDelta().y():
            self._step(-1 if event.angleDelta().y() > 0 else 1)
            event.accept()
            return
        super().wheelEvent(event)

    def _draw(self, p, area):
        gap = T("layout.inline.gap")
        header = QRectF(gap, 0, area.width()-2*gap, self._title_height or self._head_height)
        footer = QRectF(gap, area.height()-self._foot_height, header.width(), self._foot_height)
        boxes = self._boxes()
        keys = self._ordered()
        index = keys.index(self._selected)+1 if self._selected in keys else 0
        label(p, header.adjusted(0, 0, -96, 0), self._heading(), "text.primary", "title.sm",
              align=Qt.AlignLeft, weight="semibold")
        label(p, header, f"‹   {index} / {len(keys)}   ›", "text.secondary", "sm", align=Qt.AlignRight)
        if not boxes:
            state = self.quality(self._id_column)
            if state == "valid":
                state = "empty"
            label(p, area, self._text(state), "text.secondary")
            return
        for key, row in boxes.items():
            selected = key == self.selected_id()
            if selected:
                p.fillRect(row, ink("primary.subtle"))
            p.setPen(pen("border"))
            p.drawLine(row.bottomLeft(), row.bottomRight())
            self._draw_row(p, row.adjusted(gap, 1, -gap, -1), key, selected)
        self._draw_footer(p, footer)

    def _heading(self):
        return self._title_text()

    def _draw_footer(self, p, box):
        label(p, box, self._summary(), "text.secondary", "sm", align=Qt.AlignLeft)

    def _entry(self, key):
        return self._value(self._id_column)[self._index[key]] if key in self._index else {}

    def _row_text(self, key, field, default=None):
        value, state = self._at(key, field, "str")
        if value is None:
            return self._text(state) if default is None else default
        return value
