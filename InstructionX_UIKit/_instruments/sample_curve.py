# -*- coding: utf-8 -*-
"""按原样本编号检查距离或时间曲线。缺测区间不连线。"""

from PySide6.QtCore import QPointF, QRectF, Qt

from .drawing import disc, ink, label, pen
from .zones import zone


class SampleCurve:
    """子类生成 (横轴位置、米数、预报标志、原始时刻) 四元组。"""

    _preferred = (656, 314)
    _minimum = (288, 218)

    def __init__(self, parent=None, *, clock=None):
        self._points = {}
        self._selected = self._identity = None
        super().__init__(parent, clock=clock)

    def _validate_config(self, options):
        zone(options["time_zone"])

    def _configured(self, previous):
        self._accessible()

    def _time(self, stamp, full=False):
        if stamp is None:
            return self._text("missing")
        local = stamp.astimezone(zone(self._config["time_zone"]))
        return local.strftime("%Y-%m-%d %H:%M %Z" if full else "%H:%M")

    def _changed(self, previous):
        identity = self._basis()
        changed = identity != self._identity
        old = self._points.get(self._selected)
        self._identity = identity
        self._points = {}
        last = None
        for i, record in self._samples():
            x = record[0]
            if last is None or x > last:
                self._points[i] = record
                last = x
        if changed or old is None:
            self._selected = self._first()
        else:
            self._selected = next((i for i, row in self._points.items() if row[0] == old[0]), self._first())
        self._accessible()

    def _first(self):
        return next(iter(self._points), None)

    def selected_index(self) -> int | None:
        """当前原始输入序号，包含有位置但缺测的点。"""
        return self._selected

    def _choose(self, index):
        if index is not None and index != self._selected:
            self._selected = index
            self._accessible()
            self.update()
            self.sample_selected.emit(index)

    def _segments(self):
        previous = None
        for i, row in self._points.items():
            if row[1] is not None and previous is not None and i == previous+1:
                yield previous, i
            previous = i if row[1] is not None else None

    def _plot(self):
        return QRectF(self.rect()).adjusted(52, 52, -30, -99)

    def _x(self, value):
        box = self._plot()
        first = self._points[next(iter(self._points))][0]
        last = self._points[next(reversed(self._points))][0]
        return box.center().x() if last == first else box.left()+box.width()*((value-first)/(last-first))

    def _pick(self, point):
        if not self._details and self._points and self._plot().adjusted(-10, -10, 10, 24).contains(point):
            self._choose(min(self._points, key=lambda i: abs(point.x()-self._x(self._points[i][0]))))

    def mouseMoveEvent(self, event):
        if self._track or event.buttons() & Qt.LeftButton:
            self._pick(event.position())
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._pick(event.position())
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        k = event.key()
        if self._points and not self._details and k in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End):
            keys = tuple(self._points)
            i = keys.index(self._selected)
            if k in (Qt.Key_Home, Qt.Key_End):
                i = 0 if k == Qt.Key_Home else len(keys)-1
            else:
                i = max(0, min(len(keys)-1, i+(1 if k == Qt.Key_Right else -1)))
            self._choose(keys[i])
            return
        super().keyPressEvent(event)

    def _draw(self, p, area):
        if not self._points:
            label(p, area, self._empty_text(), "text.secondary")
            return
        box = self._plot()
        readings = [r[1] for r in self._points.values() if r[1] is not None]
        low, high = min([0., *readings]), max([0., *readings])
        if low == high:
            high += 1
        def y(v):
            return box.bottom()-box.height()*((v-low)/(high-low))
        def position(i):
            row = self._points[i]
            return QPointF(self._x(row[0]), y(row[1]))
        label(p, QRectF(12, 2, area.width()-24, 32), self._heading(), "text.primary",
              "md", align=Qt.AlignLeft, weight="medium")
        if not box.isEmpty():
            ticks = 4 if box.height() > 125 else 2
            for i in range(ticks+1):
                value = low+(high-low)*i/ticks
                py = y(value)
                p.setPen(pen("border"))
                p.drawLine(QPointF(box.x(), py), QPointF(box.right(), py))
                label(p, QRectF(2, py-11, box.left()-10, 22), f"{value:.3g}", "text.secondary", "sm",
                      align=Qt.AlignRight)
            keys = tuple(self._points)
            count = min(max(1, int(box.width()/76)), len(keys)-1)
            previous_x = None
            for i in range(count+1):
                row = self._points[keys[round(i*(len(keys)-1)/max(1, count))]]
                px = self._x(row[0])
                if previous_x is not None and (px-previous_x < 64 or i < count and box.right()-px < 64):
                    continue
                previous_x = px
                label(p, QRectF(px-31, box.bottom()+3, 62, 22),
                      self._tick(row), "text.secondary", "sm")
            for a, b in self._segments():
                forecast = self._points[b][2]
                p.setPen(pen("instrument.selected" if forecast else "instrument.actual", 2.5,
                             dashed=forecast and not self._track))
                p.drawLine(position(a), position(b))
            for i, row in self._points.items():
                if row[1] is not None:
                    role = "instrument.selected" if row[2] else "instrument.actual"
                    p.setPen(pen(role, 2))
                    p.drawPoint(position(i))
            self._marks(p, box, position)
            current = self._points[self._selected]
            cursor = self._x(current[0])
            p.setPen(pen("text.primary", 1, dashed=True))
            p.drawLine(QPointF(cursor, box.top()), QPointF(cursor, box.bottom()))
            if current[1] is not None:
                p.setPen(pen("text.primary", 2))
                p.setBrush(ink("bg.base"))
                p.drawEllipse(disc(position(self._selected), 4))
        footer = QRectF(6, area.bottom()-68, area.width()-12, 30)
        label(p, footer, self._sample_text(), "text.primary", "md", weight="semibold")
        label(p, footer.translated(0, 28), self._note(), "instrument.draft", "sm", weight="medium")

    def _summary(self):
        if not self._points:
            return self._empty_text()
        return " · ".join(filter(None, (self._heading(), self._sample_text(), self._note())))
