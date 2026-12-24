# -*- coding: utf-8 -*-
"""具名轴的只读键盘和指针检查，不从指针位置构造实测量。"""

from PySide6.QtCore import QRectF, Qt

from ..theme import T


class AxisSelection:
    """按显示顺序导航，值与中立点仍按稳定字段键读取。"""

    _axes = ()
    _header = 0
    _footer = 34

    def __init__(self, parent=None, *, clock=None):
        self._selected = self._axes[0]
        super().__init__(parent, clock=clock)

    def selected_axis(self) -> str:
        """当前检查的轴名，调整显示顺序不会改变它。"""
        return self._selected

    def _order(self):
        return self._config.get("axis_order", self._axes)

    def _rows(self):
        pad = T("layout.inline.gap")
        rect = QRectF(self.rect()).adjusted(pad, self._header+pad, -pad, -self._footer)
        dy = rect.height()/len(self._order())
        return {key: QRectF(rect.x(), rect.y()+i*dy, rect.width(), dy) for i, key in enumerate(self._order())}

    def _select(self, key):
        if key != self._selected:
            self._selected = key
            self._accessible()
            self.update()
            self._selected_changed(key)

    def _selected_changed(self, key):
        self.selection_changed.emit(key)

    def keyPressEvent(self, event):
        key = event.key()
        if not self._details and key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right):
            order = self._order()
            step = -1 if key in (Qt.Key_Up, Qt.Key_Left) else 1
            self._select(order[(order.index(self._selected)+step)%len(order)])
            return
        super().keyPressEvent(event)

    def _inspect(self, point):
        if not self._details:
            for key, row in self._rows().items():
                if row.contains(point):
                    self._select(key)
                    break

    def mouseMoveEvent(self, event):
        if not event.buttons():
            self._inspect(event.position())
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._inspect(event.position())
        super().mousePressEvent(event)


class ColumnAxes(AxisSelection):
    """宽屏三段式图形和读数共用命中列，窄屏依次转成行。"""

    _header = 26
    _footer = 46

    def _wide(self):
        return self.width() >= 420 and self.height() >= self._header+self._footer+122

    def _rows(self):
        if not self._wide():
            return super()._rows()
        pad = T("layout.inline.gap")
        box = QRectF(self.rect()).adjusted(pad, self._header+pad, -pad, -self._footer)
        n = len(self._order())
        return {key: QRectF(box.x()+i*box.width()/n, box.y(), box.width()/n, box.height())
                for i, key in enumerate(self._order())}
