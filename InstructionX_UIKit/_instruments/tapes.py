# -*- coding: utf-8 -*-
"""滚动高度窗和双向升降率尺共用的键鼠单位开关与数字指针。"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF

from ..theme import T
from .base import DataInstrument
from .drawing import ink, label, pen
from .readouts import split


class UnitTape(DataInstrument):
    """空格与单位区域共用显示切换。不回写输入。"""

    _unit_option = ""
    _unit_signal = ""
    _count = 2

    def _layout(self, bottom=0):
        gap = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap-bottom)
        if self.width() < 264:
            h = area.height() / self._count
            return QRectF(), [QRectF(area.x(), area.y()+i*h, area.width(), h)
                              for i in range(self._count)], False
        return split(area, self._count, side=188, breakpoint=458)

    def _toggle(self):
        a, b = self._choices[self._unit_option]
        value = b if self._config[self._unit_option] == a else a
        self.set_config(**{self._unit_option: value})
        self._accessible()
        getattr(self, self._unit_signal).emit(value)

    def mouseReleaseEvent(self, event):
        if (not self._details and event.button() == Qt.LeftButton
                and self._layout()[1][-1].contains(event.position())):
            self._toggle()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if not self._details and event.key() == Qt.Key_Space:
            if not event.isAutoRepeat():
                self._toggle()
            return
        super().keyPressEvent(event)

    def _pointer(self, p, x, y, end, value):
        width = end - x
        h = min(19, width*.19)
        p.setBrush(ink("primary.subtle"))
        p.setPen(pen("instrument.actual", 1.8))
        p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x+h, y-h), QPointF(end, y-h),
                                QPointF(end, y+h), QPointF(x+h, y+h)]))
        label(p, QRectF(x+h, y-h, width-h, h*2), value, "instrument.actual",
              "title.md" if width > 95 else "md", weight="semibold")
