# -*- coding: utf-8 -*-
"""雷达的扫描、量测游标与参数栏。"""

from __future__ import annotations

from math import ceil

from PySide6.QtCore import QPointF, QRectF, Qt

from ..theme import T
from .base import EchoInstrument
from .channels import finite
from .drawing import disc, ink, label, pen
from .echo import EchoGrid
from .viewport import LayeredViewport


class EchoViewport(LayeredViewport):
    """雷达与导航叠层共用的自适应回波纹理。"""

    def _create_viewport(self):
        from .echo_rhi import EchoSurface
        return EchoSurface(self)


class Radar(EchoViewport, EchoInstrument):
    """接收整帧扫描，游标仅保留观测坐标。"""

    def __init__(self, parent=None, *, clock=None):
        self._grid = self._cursor = None
        self._scan_state = "missing"
        super().__init__(parent, clock=clock)

    def _direct_marks(self):
        # 自定义附加图层可能需要任意 QPainter 操作，维持独立透明标注层。
        return self._large_surface() and not self._layers and self._grid is not None and not self._details

    def _echo_layer(self):
        if self._details or self._grid is None:
            return None
        view = self._axis()
        if view is None:
            return None
        from .echo_rhi import EchoLayer
        if view.full:
            echo = self._echo_axis(view)
            if echo is not None:
                return EchoLayer(self._grid, echo, disc(view.center, view.radius), view.radius)
            return None
        return EchoLayer(self._grid, view, self._areas()[1])

    def _changed(self, previous):
        # 软件路径缓存整帧，设备路径的刻度缓存独立于扫描矩阵。
        if self._viewport is None:
            self._static.clear()
        old_grid, self._grid = self._grid, None
        keys = ("range", "intensity", "valid")
        for key in keys:
            if self.quality(key) != "valid":
                self._scan_state = self.quality(key)
                return
        if not .0001 <= self._value("range") <= 1e6:
            self._scan_state = "invalid"
            return
        reason = self._value("reason") if "reason" in self._fields else None
        try:
            self._grid = EchoGrid(self._value("intensity"), self._value("valid"), reason, previous=old_grid)
        except (TypeError, ValueError, OverflowError):
            self._scan_state = "invalid"
            return
        self._scan_state = "echo" if self._grid.has_echo else "no_echo"

    def scan_state(self) -> str:
        """当前扫描状态。有效零值为 no_echo，待机、过期和格式错误各自独立。"""
        return self._scan_state

    def _status(self):
        states = [self._text(self._scan_state)]
        if self._grid is not None:
            if self._grid.has_blocked:
                states.append(self._text("blocked"))
            if self._grid.has_missing:
                states.append(self._text("uncovered"))
        return " · ".join(states)

    def _summary(self):
        return " · ".join(filter(None, (self._title_text(), self._format("scan_id"),
                                        self._format("range"), self._status(), self._cursor_text())))

    def _extent(self):
        value = self._value("range", trusted=True)
        return value if value is not None and .0001 <= value <= 1e6 else None

    def _areas(self):
        gap = T("layout.inline.gap")
        rect = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        head = QRectF(rect.left(), rect.top(), rect.width(), 24)
        footer = QRectF(rect.left(), rect.bottom() - 24, rect.width(), 24)
        side = QRectF()
        body = rect.adjusted(0, 24, 0, -24)
        if rect.width() >= 534 and rect.height() >= 280:
            w = min(204., rect.width() * .285)
            side = QRectF(rect.right() - w, body.top(), w, body.height())
            body.setRight(side.left() - gap)
        return head, body, side, footer

    def _panel(self, p, side, items):
        if side.isEmpty():
            return
        p.setPen(pen("border"))
        p.drawLine(side.topLeft(), side.bottomLeft())
        gap = T("layout.gutter")
        step = min(68., side.height() / len(items))
        for i, (title, value) in enumerate(items):
            row = QRectF(side.x()+gap, side.y()+step*i, side.width()-gap, step * .43)
            label(p, row, title, "text.secondary", "sm", align=Qt.AlignLeft)
            label(p, row.translated(0, step * .48), value, "text.primary",
                  "title.sm" if step >= 43 else "sm", align=Qt.AlignLeft, weight="medium")

    def _axis(self):
        raise NotImplementedError

    def _cursor_point(self):
        if self._cursor is None or self._extent() is None:
            return None
        view = self._axis()
        if view is None or self._cursor[1] > view.extent:
            return None
        return view.project(*self._cursor)

    def _cursor_text(self):
        if self._cursor is None or self._extent() is None:
            return ""
        angle, distance = self._cursor
        return f"{angle:05.1f}{self._text('unit.deg', '°')}   {distance:.2f} {self._unit('range')}"

    def cursor_position(self) -> tuple[float, float] | None:
        """游标的方位或仰角与距离，单位为度和海里。"""
        return self._cursor

    def set_cursor(self, angle: float, distance_nm: float) -> None:
        """按观测坐标放置游标。程序回填不触发用户移动信号。"""
        self._check_thread()
        if not finite(angle) or not finite(distance_nm) or distance_nm < 0:
            raise ValueError("请使用有限角度和非负海里数")
        view = self._axis()
        if view is None or not view.start <= angle <= view.stop or distance_nm > view.extent:
            raise ValueError("游标超出当前视口")
        self._cursor = (float(angle % 360 if view.full else angle), float(distance_nm))
        self._accessible()
        self.update()

    def _move(self, angle, distance):
        old = self._cursor
        self.set_cursor(angle, distance)
        if self._cursor != old:
            self._moved()

    def _moved(self):
        pass

    def _draw_cursor(self, p):
        point = self._cursor_point()
        if point is None:
            return
        p.setPen(pen("instrument.selected", 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(disc(point, 5))
        for offset in (QPointF(10, 0), QPointF(0, 10)):
            p.drawLine(point-offset, point+offset)

    def mousePressEvent(self, event):
        if not self._details and event.button() == Qt.LeftButton:
            view = self._axis()
            if view is not None:
                a, dist = view.inverse(event.position())
                if view.start <= a <= view.stop and dist <= view.extent:
                    self._move(a, dist)
                    return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if not self._details:
            if key == Qt.Key_Escape and self._cursor:
                self._cursor = None
                self._accessible()
                self.update()
                return
            view = self._axis()
            if view and key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right):
                angle, distance = self._cursor or ((view.start+view.stop)/2 if not view.full else 0,
                                                    view.extent * .5)
                angle += int(key == Qt.Key_Right) - int(key == Qt.Key_Left)
                distance += (int(key == Qt.Key_Up) - int(key == Qt.Key_Down)) * view.extent / 50
                angle = angle % 360 if view.full else min(view.stop, max(view.start, angle))
                self._move(angle, min(view.extent, max(0, distance)))
                return
        super().keyPressEvent(event)

    def _rings(self, extent):
        step = self._config["ring_step_nm"]
        # 极小的距圈步长按整倍数抽取标注，仍保留外边界。
        step *= max(1, ceil(extent / step / 12))
        return [step * i for i in range(1, ceil(extent / step))] + [extent]

    def _paint_echo(self, p, axis, body):
        if self._grid is None:
            return
        img = self._grid.image(axis, body, self.devicePixelRatioF())
        p.drawImage(body.topLeft(), img)

    def _chrome(self, p, title, items):
        head, body, side, foot = self._areas()
        left = head.adjusted(0, 0, -head.width() * .35, 0)
        label(p, left, title, "instrument.actual", "md", align=Qt.AlignLeft, weight="semibold")
        label(p, head.adjusted(head.width() * .65, 0, 0, 0), self._format("scan_id"),
              "text.secondary", "sm", align=Qt.AlignRight)
        self._panel(p, side, items)
        text = self._cursor_text()
        available = foot.width() * .52 if text else foot.width()
        label(p, QRectF(foot.x(), foot.y(), available, foot.height()), self._status(),
              "text.primary", "sm", align=Qt.AlignLeft, weight="medium")
        if text:
            label(p, foot.adjusted(available, 0, 0, 0), text, "instrument.selected", "sm",
                  align=Qt.AlignRight, weight="medium")
