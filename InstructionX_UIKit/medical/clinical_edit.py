# -*- coding: utf-8 -*-
"""不带阈值和默认单位的原文数值输入；语言、精度、比较符和候选均由宿主决定。"""

from decimal import Decimal, InvalidOperation
from re import fullmatch
from unicodedata import decimal

from PySide6.QtCore import QEvent, QLocale, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QGridLayout, QLabel, QSizePolicy, QWidget

from ..components import ComboBox, LineEdit
from ..i18n import tr, watch
from ..theme import T, set_font, set_property
from .source import MedicalError


def _choices(items, *, empty=False):
    if (not isinstance(items, (tuple, list)) or len(items) > 1024 or
            not all(isinstance(v, str) and (v or empty) and len(v) <= 256 for v in items)
            or len(set(items)) != len(items)):
        raise MedicalError("value.choices")
    return tuple(items)


def _digits(text, locale):
    """只按给定地区的十进制符号解释，不猜测小数点或千分位。"""
    value = text.strip()
    for symbol, char in ((locale.negativeSign(), "-"), (locale.positiveSign(), "+")):
        if symbol and value.startswith(symbol):
            value = char+value[len(symbol):]
            break
    sep = locale.decimalPoint()
    if sep != "." and "." in value:
        return ""
    normal = value.replace(sep, ".")
    return "".join(str(decimal(c)) if c.isdecimal() else c for c in normal)


class ClinicalValueEdit(QWidget):
    """保留未归一化原文。只返回解析状态和 Decimal，不写回业务记录。"""

    value_edited = Signal(object)
    value_submitted = Signal(object)
    edit_cancelled = Signal(object)

    def __init__(self, parent=None, *, compact=False):
        super().__init__(parent)
        self._texts = {}
        self._locale = None
        self._compact = bool(compact)
        self._readonly = False
        self._precision = None
        self._units = self._comparators = self._terms = ()
        self._preedit = False
        self._mode = "number"
        self._baseline = ("", "", "")
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(T("layout.inline.gap"))
        self._titles = []
        size = "md" if compact else "lg"
        self._compare = ComboBox(parent=self, size=size)
        self._line = LineEdit(parent=self, size=size)
        self._unit = ComboBox(parent=self, size=size)
        self._options = ComboBox(parent=self, size=size)
        self._options.setEditable(True)
        self._options.setInsertPolicy(ComboBox.NoInsert)
        self._line.setMaxLength(4096)
        self._options.lineEdit().setMaxLength(4096)
        set_font(self._line, "lg", "semibold")
        for col, field in enumerate((self._compare, self._line, self._unit)):
            title = QLabel(self)
            title.setTextFormat(Qt.PlainText)
            set_property(title, "role", "secondary")
            set_font(title, "sm")
            self._titles.append(title)
            self._grid.addWidget(title, 0, col)
            self._grid.addWidget(field, 1, col)
            self._grid.setColumnStretch(col, (2,4,3)[col])
        self._grid.addWidget(self._options, 1, 1)
        for control in (self._compare, self._unit, self._options, self._line):
            control.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            control.installEventFilter(self)
        self._options.lineEdit().installEventFilter(self)
        self._line.textEdited.connect(self._edited)
        self._options.lineEdit().textEdited.connect(self._edited)
        for field in (self._compare, self._unit, self._options):
            field.activated.connect(self._edited)
        watch(self, "_translate")
        self._translate()
        self._arrange()

    def _text(self, key):
        if key in self._texts:
            return self._texts[key]
        return tr(self, "medical."+key)

    def _translate(self):
        keys = ("cvCompare", "cvNumber" if self._mode=="number" else "cvTerm", "cvUnit")
        for title, control, key in zip(self._titles, (self._compare, self._line, self._unit), keys):
            title.setText(self._text(key))
            control.setAccessibleName(self._text(key))
        self._options.setAccessibleName(self._text("cvTerm"))
        self._line.setPlaceholderText(self._text("cvPlaceholder"))
        self._options.lineEdit().setPlaceholderText(self._text("cvTermPlaceholder"))

    def set_texts(self, texts):
        self._texts = dict(texts or {})
        self._translate()

    def set_read_only(self, enabled):
        self._readonly = bool(enabled)
        self._line.setReadOnly(self._readonly)
        self._options.lineEdit().setReadOnly(self._readonly)
        for w in (self._compare, self._options, self._unit):
            w.setEnabled(not self._readonly)

    def _arrange(self):
        number = self._mode == "number"
        self._compare.setVisible(bool(self._comparators) and number)
        self._line.setVisible(number)
        self._unit.setVisible(bool(self._units))
        self._options.setVisible(not number)
        self.setFocusProxy(self._line if number else self._options)
        for i, visible in enumerate((bool(self._comparators) and number, True, bool(self._units))):
            self._titles[i].setVisible(visible and not self._compact)
            self._grid.setColumnStretch(i, (2,4,3)[i] if visible else 0)
        self.updateGeometry()

    def configure(self, *, mode="number", units=(), comparators=(), terms=(), precision=None,
                  locale=None):
        """重新配置清空旧内容。precision 为最多小数位，超出仅标记，不舍入或截断。"""
        units = _choices(units, empty=True)
        comparators = _choices(comparators, empty=True)
        terms = _choices(terms)
        if (mode not in ("number", "text") or mode == "text" and comparators
                or precision is not None and (type(precision) is not int or not 0 <= precision <= 4096)
                or any(v.strip() != v for v in comparators)):
            raise MedicalError("value.options")
        region = QLocale(locale) if locale is not None else None
        self._mode, self._precision, self._locale = mode, precision, region
        self._comparators, self._units, self._terms = comparators, units, terms
        for picker, choices in ((self._compare, comparators), (self._unit, units), (self._options, terms)):
            with QSignalBlocker(picker):
                picker.set_items(choices)
        self.set_value("")
        self._arrange()
        self._translate()

    def set_value(self, text, *, comparator="", unit=""):
        """绑定原始文本并作为 Esc 回退点，空内容不选中第一项。"""
        if (not all(isinstance(s, str) for s in (text, comparator, unit)) or len(text) > 4096
                or len(text.encode("utf-16-le")) > 8192 or comparator and comparator not in self._comparators
                or unit and unit not in self._units):
            raise MedicalError("value.input")
        if self._preedit:
            QGuiApplication.inputMethod().reset()
        self._preedit = False
        for picker, val in ((self._compare, comparator), (self._unit, unit)):
            with QSignalBlocker(picker):
                picker.setCurrentIndex(picker.findText(val, Qt.MatchExactly | Qt.MatchCaseSensitive))
        self._line.setText(text if self._mode == "number" else "")
        with QSignalBlocker(self._options):
            self._options.setCurrentIndex(-1)
            self._options.setEditText(text if self._mode == "text" else "")
        self._baseline = self._raw()
        self._mark(self.value())

    def _raw(self):
        return (self._line.text() if self._mode=="number" else self._options.currentText(),
                self._compare.currentText(), self._unit.currentText())

    def value(self):
        raw, comparator, unit = self._raw()
        stripped = raw.strip()
        value = None
        places = None
        body = stripped
        conflict = False
        if self._mode == "number":
            inline = next((s for s in sorted(self._comparators, key=len, reverse=True)
                           if s and stripped.startswith(s)), "")
            if inline:
                body = stripped[len(inline):].strip()
                conflict = bool(comparator and comparator != inline)
                comparator = inline
        if self._preedit:
            state = "composing"
        elif not stripped:
            state = "empty"
        elif self._mode == "text":
            state = "text"
        elif conflict:
            state = "invalid"
        else:
            token = _digits(body, self._locale or self.locale())
            if not body or token in ("+", "-", ".", "+.", "-.") or token.endswith(".") and fullmatch(
                    r"[+-]?[0-9]+\.", token):
                state = "incomplete"
            elif not fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", token):
                state = "invalid"
            else:
                places = len(token.partition(".")[2])
                try:
                    if self._precision is not None and places > self._precision:
                        state = "precision"
                    else:
                        value = Decimal(token)
                        state = "number"
                except InvalidOperation:
                    state = "invalid"
        return dict(raw=raw, comparator=comparator, unit=unit, number=value, precision=places,
                    state=state, text=raw if state == "text" else None, body=body)

    def _mark(self, result):
        self._line.set_error(result["state"] in ("invalid", "precision"))

    def _edited(self, *_):
        if not self._readonly:
            result = self.value()
            self._mark(result)
            self.value_edited.emit(result)

    def accept_edit(self):
        """提交当前编辑基线。调用者自行决定是否持久化。"""
        current = self.value()
        if self._readonly or current["state"] not in ("number", "text", "empty"):
            return False
        self._baseline = self._raw()
        self.value_submitted.emit(current)
        return True

    def cancel_edit(self):
        """撤销当前编辑，包括单位、比较符和预编辑文本。"""
        if self._preedit:
            QGuiApplication.inputMethod().reset()
            self._preedit = False
        text, comp, unit = self._baseline
        self.set_value(text, comparator=comp, unit=unit)
        self.edit_cancelled.emit(self.value())

    def eventFilter(self, obj, event):
        if not self._readonly:
            kind = event.type()
            if kind == QEvent.InputMethod:
                self._preedit = bool(event.preeditString())
            elif kind == QEvent.KeyPress:
                if event.key() == Qt.Key_Escape:
                    self.cancel_edit()
                    return True
                if not self._preedit and event.key() in (Qt.Key_Return, Qt.Key_Enter):
                    if obj is self._line or obj is self._options.lineEdit():
                        self.accept_edit()
                        return True
            elif kind == QEvent.FocusOut and self._preedit:
                self._preedit = False
        return super().eventFilter(obj, event)
