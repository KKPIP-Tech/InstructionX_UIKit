# -*- coding: utf-8 -*-
"""双窗电台交互。频率或信道由具体电台解释。"""

from PySide6.QtCore import QRectF, Qt

from ..theme import T
from .base import DataInstrument
from .drawing import ink, label, pen
from .intent import IntentEditor


class RadioTuner(IntentEditor, DataInstrument):
    """主用和待用始终分开。方向键预览，交换键和回车只发意图。"""

    _minimum = (256, 224)
    _preferred = (570, 242)

    def _boxes(self):
        pad = T("layout.gutter")
        rect = QRectF(self.rect()).adjusted(pad, 42, -pad, -68)
        gap = T("layout.inline.gap")
        swap = self._config.get("show_swap", True)
        if self.width() < 420:
            w = 50 if swap else 0
            cell = QRectF(rect.x(), rect.y(), rect.width()-w, (rect.height()-gap)/2)
            button = QRectF(rect.right()-42, rect.center().y()-22, 42, 44)
            return cell, cell.translated(0, cell.height()+gap), button
        w = 56 if swap else 0
        cell = QRectF(rect.x(), rect.y(), (rect.width()-w-gap*2)/2, rect.height())
        return (cell, cell.translated(cell.width()+2*gap+w, 0),
                QRectF(cell.right()+gap, cell.center().y()-22, w, 44))

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Down, Qt.Key_Up):
            if self._can_edit():
                self._change(1 if key in (Qt.Key_Up, Qt.Key_Right) else -1)
        elif key in (Qt.Key_Enter, Qt.Key_Return) and not event.isAutoRepeat():
            self._swap()
        else:
            super().keyPressEvent(event)

    def _swap(self):
        if self._can_edit():
            if self._draft is None:
                self._stage(self._value("standby", trusted=True))
            self.submit()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._can_edit():
            _, standby, button = self._boxes()
            if self._config.get("show_swap", True) and button.contains(event.position()):
                self._swap()
                return
            if standby.contains(event.position()):
                self._change(1 if event.position().x() >= standby.center().x() else -1)
                return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        gap = T("layout.gutter")
        top = area.adjusted(gap, 4, -gap, 36-area.height())
        width = top.width()
        label(p, top.adjusted(0, 0, -width*.52, 0), self._format(self._device),
              align=Qt.AlignLeft, weight="semibold")
        label(p, top.adjusted(width*.5, 0, 0, 0), self._format(self._activity_field),
              "instrument.actual", align=Qt.AlignRight, weight="semibold")
        active, standby, button = self._boxes()
        for field, cell in (("active", active), ("standby", standby)):
            editing = field == "standby" and self._draft is not None
            role = "instrument.draft" if editing else (
                "instrument.actual" if field == "active" else "instrument.selected")
            p.setPen(pen(role if editing else "border", 1.6 if editing else 1))
            p.setBrush(ink("bg.muted"))
            p.drawRoundedRect(cell, T("radius.md"), T("radius.md"))
            name = self._name(field)
            title = QRectF(cell.left()+gap, cell.top()+2, cell.width()-2*gap, 22)
            label(p, title, name, "text.secondary", "sm", align=Qt.AlignLeft)
            displayed = self._display(self._draft) if editing else self._format(field)
            number = cell.adjusted(4, 20, -4, -2)
            scale = "display" if number.height() > 45 and number.width() > 154 else "title.sm"
            if field == "standby":
                label(p, number.adjusted(6, 0, -6, 0), "‹", role, align=Qt.AlignLeft)
                label(p, number.adjusted(6, 0, -6, 0), "›", role, align=Qt.AlignRight)
                number.adjust(14, 0, -14, 0)
            label(p, number, displayed, role, scale, weight="semibold")
        if self._config.get("show_swap", True):
            p.setPen(pen("border.strong"))
            p.setBrush(ink("primary.subtle" if self._can_edit() else "bg.muted"))
            p.drawRoundedRect(button, T("radius.md"), T("radius.md"))
            label(p, button, self._text("exchange"), "text.primary", "title.sm", weight="medium")
        footer = QRectF(gap, area.bottom()-64, area.width()-2*gap, 30)
        label(p, footer, self._footer(), "text.primary", "md", weight="medium")
        label(p, footer.translated(0, 28), self._status(), "instrument.draft", "sm")
