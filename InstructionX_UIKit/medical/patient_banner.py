# -*- coding: utf-8 -*-
"""仅显示宿主筛选的身份槽、就诊摘要和提示。复制与辅助内容共用遮蔽后的字段。"""

from collections.abc import Mapping
from math import ceil

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFontMetricsF, QKeySequence, QPainter
from PySide6.QtWidgets import QSizePolicy

from ._render.controls import box
from ._render.view import ink, label, pen
from ._status_widget import StatusWidget
from ._wave_scene import line
from .source import MedicalError
from ..icons import get_pixmap
from ..theme import T
from ..tokens import TokenState


class PatientBanner(StatusWidget):
    """窄宽自适应摘要条。遮蔽默认为全部字段，单个字段可由宿主指定替代文本。"""

    field_activated = Signal(object)
    mask_changed = Signal(bool)

    def __init__(self, parent=None, *, compact=False, masked=False, allow_copy=False):
        super().__init__(parent)
        self._compact, self._masked = bool(compact), bool(masked)
        self._copy = bool(allow_copy)
        self._fields, self._hits = (), {}
        self._cursor = self._pressed = None
        self._serial = 0
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy = self.sizePolicy()
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self._sync()

    def _validate(self, values):
        if not isinstance(values, Mapping) or set(values) != {"fields"}:
            raise MedicalError("patient.fields")
        rows = values["fields"]
        if not isinstance(rows, tuple) or not 1 <= len(rows) <= 32:
            raise MedicalError("patient.fields")
        keys = set()
        for item in rows:
            if (not isinstance(item, Mapping) or set(item)-{"key", "label", "value", "kind", "masked", "tone"}
                    or not all(isinstance(s, str) and len(s) <= 1024 for s in item.values())
                    or not item.get("key") or item["key"] in keys or "value" not in item
                    or item.get("kind", "field") not in ("identity", "detail", "field", "flag", "note")
                    or item.get("tone", "primary") not in ("primary", "warning", "success", "danger")):
                raise MedicalError("patient.field")
            keys.add(item["key"])

    def set_masked(self, enabled):
        """同时遮蔽姓名、标识、摘要、提示和辅助文本，禁止复制原始值。"""
        enabled = bool(enabled)
        if self._masked != enabled:
            self._masked = enabled
            self._sync()
            self.mask_changed.emit(enabled)

    def is_masked(self):
        """是否正在使用遮蔽显示。"""
        return self._masked

    def set_compact(self, enabled):
        """切换紧凑排版。过窄或关键字段较长时自动换行。"""
        self._compact = bool(enabled)
        self._sync()

    def set_copy_enabled(self, enabled):
        """明确允许或禁止用复制快捷键取得当前可见字段。默认关闭。"""
        self._copy = bool(enabled)

    def displayed_fields(self):
        """只返回当前允许展示的字段，不包含对应的隐藏值。"""
        return tuple(dict(f) for f in self._fields)

    def copy_text(self):
        """返回当前焦点字段可复制的文本。未获允许或快照无效时返回空串。"""
        if not self._copy or self._masked or not self._feed.ready():
            return ""
        return next((f["value"] for f in self._fields if f["key"] == self._cursor), "")

    def _sync(self):
        self._serial += 1
        self._pressed = None
        self._hits.clear()
        self.setToolTip("")
        self.setStatusTip("")
        self.setWhatsThis("")
        self._fields = ()
        self.setAccessibleName(self._text("patientTitle"))
        self.setAccessibleDescription("")
        if self._feed.state == "valid":
            result = []
            for f in self._feed.current.values["fields"]:
                kind = f.get("kind", "field")
                value = f["value"]
                if self._masked:
                    value = f.get("masked") or self._text("patientPrivate" if kind == "flag" else "patientMask")
                result.append(dict(key=f["key"], label=f.get("label", ""), value=value, kind=kind,
                                   tone="primary" if self._masked else f.get("tone", "primary")))
            self._fields = tuple(result)
        self._cursor = self._fields[0]["key"] if self._fields else None
        summary = [self._text("patientFields", label=f["label"], value=f["value"]) for f in self._fields]
        self.setAccessibleDescription("\n".join(summary) or self._status() or self._text("patientPlaceholder"))
        self.updateGeometry()
        self.update()

    def _layout(self, width):
        pad, gap = T("layout.gutter"), T("layout.inline.gap")
        available = max(92., width-2*pad)
        compact = self._compact and width >= 650
        unit = 28 if compact else 42
        columns = []
        for i, item in enumerate(self._fields):
            kind = item["kind"]
            lead = kind == "identity" or i == 0
            scale = "lg" if lead and compact else "title.md" if lead else "md" if compact else "lg"
            weight = "bold" if lead else "semibold"
            if kind in ("flag", "note", "detail"):
                scale = "sm"
            metrics = QFontMetricsF(TokenState.instance().font(scale, weight))
            label_width = QFontMetricsF(TokenState.instance().font("xs", "regular")).horizontalAdvance(item["label"])
            value_width = ceil(metrics.horizontalAdvance(item["value"]))+2
            label_on = bool(item["label"] and not compact and kind not in ("flag", "note"))
            icon = unit+gap if lead else 0
            tag = 20 if kind == "flag" else 0
            ideal = max(value_width, label_width if label_on else 0)+icon+tag
            minimum = 70 if kind in ("flag", "note", "detail") else 128 if lead else 106
            span = min(available, max(ideal, minimum))
            usable = max(1., span-icon-tag)
            wrapped = value_width > usable or "\n" in item["value"]
            if wrapped:
                flags = Qt.TextWrapAnywhere.value | Qt.AlignLeft.value
                bounds = metrics.boundingRect(QRectF(0, 0, usable, 100000), flags, item["value"])
                height = max(24, ceil(bounds.height())+4)
            else:
                height = max(22, ceil(metrics.height())+2)
            height += 18 if label_on else 0
            columns.append((item, span, max(height, unit if lead else 28), scale, weight, label_on, icon))
        rows = []
        for group in (("identity", "detail", "field", "flag", "note"),) if compact else (
                ("identity", "detail", "field"), ("flag", "note")):
            part, total = [], 0.
            for col in columns:
                if col[0]["kind"] not in group:
                    continue
                if part and total+gap*2+col[1] > available:
                    rows.append(part)
                    total, part = 0., []
                total += col[1]+(gap*2 if part else 0.)
                part.append(col)
            if part:
                rows.append(part)
        y = float(pad)
        items = []
        for i, row in enumerate(rows):
            h = max(c[2] for c in row)
            space = available-sum(c[1] for c in row)
            advance = max(gap*2, space/max(1, len(row)-1))
            x = float(pad)
            for j, col in enumerate(row):
                items.append((QRectF(x, y, col[1], h), col, i, j))
                x += col[1]+advance
            y += h+gap*2
        return items, max(58, ceil(y+pad-gap*2))

    def heightForWidth(self, width):
        return self._layout(width)[1]

    def sizeHint(self):
        return QSize(840, self.heightForWidth(840))

    def minimumSizeHint(self):
        return QSize(172, self.heightForWidth(max(172, self.width())))

    def resizeEvent(self, event):
        self._hits.clear()
        self._pressed = None
        if event.size().width() != event.oldSize().width():
            self.updateGeometry()
        super().resizeEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            self._draw(p)
        finally:
            p.end()

    def _draw(self, p):
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        box(p, rect, "bg.base", "border", 9)
        self._hits.clear()
        if not self._fields:
            label(p, rect, self._status() or self._text("patientPlaceholder"), "medical.muted")
            return
        metrics, height = self._layout(self.width())
        dy = max(0, (self.height()-height)*.5)
        if dy:
            p.translate(0., dy)
        for r, col, i, j in metrics:
            item, _, _, scale, weight, title, lead = col
            x, y, w, h = r.getRect()
            tag = item["kind"] == "flag"
            key = item["key"]
            self._hits[key] = r.translated(0, dy)
            if i and not j:
                p.setPen(pen("border"))
                line(p, 12, y-8, self.width()-12, y-8)
            if self.hasFocus() and key == self._cursor:
                box(p, r.adjusted(-3, -3, 3, 3), None, "primary")
            if lead:
                size = lead-T("layout.inline.gap")
                cy = r.center().y()-size*.5
                box(p, QRectF(x, cy, size, size), "primary.subtle", radius=size*.5)
                icon = "lock" if self._masked else "user"
                image = get_pixmap(icon, int(size*.57), T("color.primary"))
                p.drawPixmap(round(x+size*.215), round(cy+size*.215), image)
                x += lead
                w -= lead
            role = "medical.ink"
            if tag:
                role = item["tone"]
                box(p, r, role+".subtle")
                x += 10
                w -= 20
            if title:
                label(p, QRectF(x, y, w, 18), item["label"], "medical.muted", "xs", align=Qt.AlignLeft)
                y += 18
                h -= 18
            p.setFont(TokenState.instance().font(scale, weight))
            p.setPen(ink(role))
            flags = Qt.TextWrapAnywhere.value | Qt.AlignVCenter.value | Qt.AlignLeft.value
            p.drawText(QRectF(x, y, w, h), flags, item["value"])

    def _activate(self, key):
        if not self._readonly and self._feed.ready() and key is not None:
            self.field_activated.emit(dict(key=key, ref=self._feed.current.ref))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setFocus(Qt.MouseFocusReason)
            key = next((k for k, r in self._hits.items() if r.contains(event.position())), None)
            self._pressed = self._serial, key
            if key is not None:
                self._cursor = key
                self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._pressed:
            version, key = self._pressed
            self._pressed = None
            if version == self._serial and key in self._hits and self._hits[key].contains(event.position()):
                self._activate(key)
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        keys = [f["key"] for f in self._fields]
        if event.matches(QKeySequence.Copy):
            if value := self.copy_text():
                from PySide6.QtWidgets import QApplication
                QApplication.clipboard().setText(value)
        elif event.key() in (Qt.Key_Left, Qt.Key_Right) and keys:
            step = -1 if event.key() == Qt.Key_Left else 1
            self._cursor = keys[(keys.index(self._cursor)+step)%len(keys)]
            self.update()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self._activate(self._cursor)
        else:
            super().keyPressEvent(event)
