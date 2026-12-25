# -*- coding: utf-8 -*-
"""按类型或成员筛选声明。默认只创建首批按钮，详情按需展开。"""

from PySide6.QtCore import QRect, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QHBoxLayout, QLineEdit, QSizePolicy, QWidget,
)

from InstructionX_UIKit.components import ComboBox
from InstructionX_UIKit.theme import T
from InstructionX_UIKit.tokens import TokenState

from .code import CodeSample
from .primitives import Link, Rule, column, icon, ink, label
from .reference import import_line, reference


def _category(member):
    if member.kind.startswith("Qt"):
        return "继承自 Qt"
    if member.kind in {"构造器", "函数", "枚举"}:
        return "构造与函数"
    if member.kind in {"属性", "实例属性", "数据字段"}:
        return "属性"
    if member.kind == "信号":
        return "信号"
    return "方法"


class _DeclarationCode(CodeSample):
    """切换可复制的公开导入语句和当前成员签名。"""

    def __init__(self, parent, key, member):
        self._member = member
        self._title = f"{member.owner} · {member.kind}"
        self._import = import_line(key, member.owner)
        super().__init__(parent, member.signature, title=self._title)
        self.imports = Link("导入语句", parent=self, scale="md")
        self.imports.setCheckable(True)
        self.imports.setToolTip(self._import)
        self.imports.setAccessibleName(f"查看 {member.owner} 的导入语句")
        self.imports.toggled.connect(self._switch)
        self.tools.insertWidget(self.tools.indexOf(self.copy), self.imports)

    def _switch(self, checked):
        self.imports.setText("接口声明" if checked else "导入语句")
        self.imports.setToolTip(self._member.signature if checked else self._import)
        self.imports.setAccessibleName(f"查看 {self._member.owner} 的{self.imports.text()}")
        self.set_literal(self._import if checked else self._member.signature,
                         title="Python · 导入" if checked else self._title)


class _Declaration(QAbstractButton):
    """每项用一行声明和一行释义。完整签名可在展开后选择和复制。"""

    activated = Signal(object)

    def __init__(self, member, parent):
        super().__init__(parent)
        self.member = member
        self.setText(member.signature)
        self.setToolTip(member.signature)
        self.setAccessibleName(f"{member.kind} {member.owner} {member.name}")
        self.setAccessibleDescription(member.summary)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedHeight(T("space.16"))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.toggled.connect(self._toggle)

    def _toggle(self, value):
        self.activated.emit(self)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        left = T("space.2")
        width, height = self.width(), self.height()
        expanded = self.isChecked()
        if self.hasFocus() or self.underMouse() or expanded:
            p.setPen(QPen(ink("focus")) if self.hasFocus() else Qt.NoPen)
            p.setBrush(ink("primary.subtle" if expanded else "bg.subtle"))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1),
                              T("radius.md"), T("radius.md"))
        else:
            p.setPen(ink("border.subtle"))
            p.drawLine(left, height - 1, width - left, height - 1)
        edge = T("space.4")
        box = QRect(width - edge - left, (height - edge) // 2, edge, edge)
        icon("nav-arrow-down" if expanded else "nav-arrow-right", edge).paint(p, box)
        ts = TokenState.instance()
        text_width = width - left * 4 - edge
        p.setFont(ts.font("sm", "medium"))
        kind = self.member.kind
        tag_width = p.fontMetrics().horizontalAdvance(kind)
        p.setPen(ink("text.secondary"))
        middle = height // 2
        p.drawText(QRect(left, 0, tag_width, middle), Qt.AlignLeft | Qt.AlignBottom, kind)
        offset = tag_width + T("space.3")
        p.setPen(ink("primary"))
        p.setFont(ts.font("lg", "semibold"))
        signature = p.fontMetrics().elidedText(self.member.signature, Qt.ElideRight, text_width - offset)
        p.drawText(QRect(left + offset, 0, text_width - offset, middle),
                   Qt.AlignLeft | Qt.AlignBottom, signature)
        p.setPen(ink("text.secondary"))
        p.setFont(ts.font("md"))
        p.drawText(QRect(left, middle + T("space.1"), text_width, middle),
                   Qt.AlignLeft | Qt.AlignTop,
                   p.fontMetrics().elidedText(self.member.summary, Qt.ElideRight, text_width))
        p.end()


class ReferencePanel(QWidget):
    """保持查询状态。关闭详情时销毁选中的代码和说明控件。"""

    located = Signal(QWidget)
    _BATCH = 10

    def __init__(self, key, parent):
        super().__init__(parent)
        self.key = key
        self.entries = reference(key)
        self._selected = self._detail = None
        self._drawn = []
        self._filtered = []
        self._layouts = column(self, "space.2")
        self._layouts.addWidget(Rule(self))
        self._layouts.addSpacing(T("space.1"))
        header = QHBoxLayout()
        header.setSpacing(T("layout.gutter"))
        self.heading = label(self, "接口参考", "title.lg", "semibold")
        header.addWidget(self.heading)
        self.count = label(self, "", "md", role="secondary")
        header.addWidget(self.count)
        header.addStretch(1)
        self.search = QLineEdit(self)
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("筛选名称、参数或用途")
        self.search.setAccessibleName("在当前条目中筛选接口")
        owners = list(dict.fromkeys(member.owner for member in self.entries))
        self.owner = ComboBox(["全部类型", *owners], parent=self)
        self.owner.setAccessibleName("按所属类型或函数筛选")
        self._layouts.addLayout(header)
        if len(owners) > 1:
            controls = QHBoxLayout()
            controls.setSpacing(T("layout.gutter"))
            self.owner.setMinimumWidth(T("layout.sidebar.w"))
            controls.addWidget(self.owner)
            controls.addWidget(self.search, 1)
            self._layouts.addLayout(controls)
        else:
            self.owner.hide()
            controls = header
            self.search.setFixedWidth(T("layout.sidebar.w") - T("space.8"))
            controls.addWidget(self.search)
        self.kind = ComboBox(parent=self)
        self.kind.setAccessibleName("接口类型")
        self.kind.addItem("全部接口")
        kinds = {_category(member) for member in self.entries}
        for name in ("构造与函数", "方法", "属性", "信号", "继承自 Qt"):
            if name in kinds:
                self.kind.addItem(name)
        controls.addWidget(self.kind)
        self.list = QWidget(self)
        self.body = column(self.list, "space.0")
        self._layouts.addWidget(self.list)
        self.more = Link("", parent=self, after="nav-arrow-down")
        self.more.clicked.connect(self._expand)
        self._layouts.addWidget(self.more, 0, Qt.AlignLeft)
        self.empty = label(self, "没有匹配的接口，试试缩短关键词或切换类型。", role="secondary")
        self._layouts.addWidget(self.empty)
        self.search.textChanged.connect(self.filter)
        self.kind.currentIndexChanged.connect(self.filter)
        self.owner.currentIndexChanged.connect(self.filter)
        self.search.returnPressed.connect(self._select_first)
        self.filter()

    def filter(self, *_):
        query = self.search.text().strip().casefold()
        kind = self.kind.currentText() if self.kind.currentIndex() else ""
        owner = self.owner.currentText() if self.owner.currentIndex() else ""
        self._filtered = [
            member for member in self.entries
            if (not owner or member.owner == owner) and (not kind or _category(member) == kind)
            and query in f"{member.owner}.{member.signature} {member.summary}".casefold()
        ]
        self.count.setText(f"{len(self._filtered)} 项")
        self.empty.setVisible(not self._filtered)
        self._render(min(len(self._filtered), self._BATCH))

    def _render(self, count):
        self._detail = self._selected = None
        self._drawn.clear()
        while self.body.count():
            widget = self.body.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        last = ""
        for member in self._filtered[:count]:
            if member.owner != last:
                last = member.owner
                title = label(self.list, last, "title.sm", "medium")
                title.setContentsMargins(0, T("space.3"), 0, T("space.1"))
                self.body.addWidget(title)
            button = _Declaration(member, self.list)
            button.activated.connect(self._open)
            self._drawn.append(button)
            self.body.addWidget(button)
        remains = len(self._filtered) - count
        self.more.setVisible(len(self._filtered) > self._BATCH)
        self.more.setText(f"展开其余 {remains} 项" if remains else "收起接口列表")
        self.more.after = "nav-arrow-down" if remains else "nav-arrow-up"
        self.more.setAccessibleName(self.more.text())

    def _expand(self):
        if len(self._drawn) < len(self._filtered):
            offset = len(self._drawn)
            self._render(len(self._filtered))
            self.located.emit(self._drawn[offset])
        else:
            self._render(self._BATCH)
            self.located.emit(self.heading)

    def _open(self, button):
        if self._detail is not None:
            self.body.removeWidget(self._detail)
            self._detail.hide()
            self._detail.deleteLater()
            self._detail = None
        previous, self._selected = self._selected, None
        if previous is not None and previous is not button:
            previous.blockSignals(True)
            previous.setChecked(False)
            previous.blockSignals(False)
        if not button.isChecked():
            return
        self._selected = button
        member = button.member
        self._detail = QWidget(self.list)
        box = column(self._detail, "space.2")
        box.setContentsMargins(T("space.2"), T("space.2"), T("space.2"), T("space.3"))
        box.addWidget(_DeclarationCode(self._detail, self.key, member))
        box.addWidget(label(self._detail, member.summary, wrap=True))
        if member.detail:
            box.addWidget(label(self._detail, member.detail, "md", role="secondary", wrap=True))
        self.body.insertWidget(self.body.indexOf(button) + 1, self._detail)
        self.located.emit(button)

    def _select_first(self):
        if self._drawn:
            target = next((row for row in self._drawn
                           if row.member.name.casefold() == self.search.text().strip().casefold()),
                          self._drawn[0])
            target.setChecked(True)

    def show_owner(self, name):
        """切换单项演示时只列出对应接口，清除上一个条目的筛选。"""
        with QSignalBlocker(self.search), QSignalBlocker(self.kind), QSignalBlocker(self.owner):
            self.owner.setCurrentIndex(max(0, self.owner.findText(name)))
            self.kind.setCurrentIndex(0)
            self.search.clear()
        self.filter()

    def state(self):
        """记录筛选条件与已展开的成员，不保留控件引用。"""
        anchor = self._selected.member.anchor if self._selected else None
        return self.search.text(), self.kind.currentIndex(), self.owner.currentIndex(), len(self._drawn), anchor

    def restore(self, state):
        text, category, owner, count, anchor = state
        with QSignalBlocker(self.search), QSignalBlocker(self.kind), QSignalBlocker(self.owner):
            self.owner.setCurrentIndex(owner)
            self.search.setText(text)
            self.kind.setCurrentIndex(category)
        self.filter()
        if count > len(self._drawn):
            self._render(min(count, len(self._filtered)))
        if anchor:
            with QSignalBlocker(self):
                for button in self._drawn:
                    if button.member.anchor == anchor:
                        button.setChecked(True)
                        break

    def reveal(self, anchor):
        """从全局检索精确定位声明，展开参数、说明与可复制签名。"""
        entry = next((m for m in self.entries if m.anchor == anchor), None)
        if not entry:
            return False
        with QSignalBlocker(self.search), QSignalBlocker(self.kind), QSignalBlocker(self.owner):
            self.owner.setCurrentIndex(self.owner.findText(entry.owner) if self.owner.count() > 2 else 0)
            self.kind.setCurrentIndex(0)
            self.search.setText(entry.name)
        self.filter()
        if not any(b.member == entry for b in self._drawn):
            self._render(len(self._filtered))
        button = next(b for b in self._drawn if b.member == entry)
        if button.isChecked():
            self.located.emit(button)
        else:
            button.setChecked(True)
        return True
