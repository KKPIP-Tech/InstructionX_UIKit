# -*- coding: utf-8 -*-
"""固定表位的组合显示。子表只接收当前帧，各自独立判定通道时效。"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping

from PySide6.QtCore import QEvent, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QGuiApplication

from ..i18n import tr
from ..theme import T
from .base import PanelInstrument
from .drawing import ink, label, pen
from .model import Reading


class CanvasPanel:
    """已知绘图原语的组合面板共享一个设备视口，其他仪表默认不创建。"""

    _surface_below = False

    def _surface_parts(self):
        # 含有独立地图、输入控件的面板只绘制自身，其余子控件保持原有层级。
        return () if self._surface_below else self._parts.values()

    def _compact(self):
        return self.width() < self._minimum[0] or self.height() < self._minimum[1]

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._panel_surface is not None:
            self._panel_surface.setGeometry(self.rect())
            self._panel_surface.schedule()

    def _init_surface(self):
        if (QGuiApplication.platformName() in ("offscreen", "minimal", "minimalegl")
                or os.environ.get("UIKIT_INSTRUMENT_BACKEND", "").lower() == "raster"):
            return
        try:
            from .panel_canvas import PanelSurface
            surface = PanelSurface(self)
        except (ImportError, OSError):
            return
        surface.failed.connect(self._fallback, Qt.QueuedConnection)
        self._panel_surface = surface
        for child in self._surface_parts():
            child._panel_surface = surface
        surface.schedule()

    def _fallback(self, reason):
        surface = self._panel_surface
        if surface is None:
            return
        logging.getLogger(__name__).warning(
            "%s", tr(self, "instrument.panel_fallback", component=type(self).__name__, reason=reason))
        self._panel_surface = None
        for child in self._surface_parts():
            child._panel_surface = None
            child._invalidate()
        surface.hide()
        surface.deleteLater()
        self._invalidate()


class Mosaic(CanvasPanel, PanelInstrument):
    """共享一次输入发布的多个原生表位。方向键检查，回车放大，Esc 还原。"""

    focus_changed = Signal(str, arguments=["instrument"])
    _instruments = {}
    _preferred = (960, 600)
    _minimum = (640, 400)
    _columns = 3

    def __init__(self, parent=None, *, clock=None):
        self._parts = {}
        self._current = next(iter(self._instruments))
        self._zoomed = None
        self._slots = {}
        super().__init__(parent, clock=clock)
        for key, cls in self._instruments.items():
            child = cls(self, clock=self._clock)
            child.setFocusPolicy(Qt.NoFocus)
            child.installEventFilter(self)
            child.setObjectName("instrument_" + key)
            self._parts[key] = child
        self._arrange()
        self._init_surface()

    def instrument(self, key: str):
        """按帧字段读取固定子表，可在此配置其外观。请通过整帧入口更新观测。"""
        return self._parts[key]

    def focused_instrument(self) -> str:
        """当前检查的子表名称。"""
        return self._current

    def set_focus_instrument(self, key: str) -> None:
        """移动检查焦点并保留同一快照。"""
        self._check_thread()
        if key not in self._parts:
            raise KeyError(key)
        if self._current != key:
            self._current = key
            if self._zoomed:
                self._zoomed = key
                self._arrange()
            self._accessible()
            self.update()
            self.focus_changed.emit(key)

    def _summary(self):
        if not self._parts:
            return super()._summary()
        child = self._parts[self._current]
        return child._title_text() + " · " + child._summary()

    def set_frame(self, payload) -> None:
        """同一次更新替换全部表位。子字段名先校验，避免输入错误引起半幅刷新。"""
        self._check_thread()
        if isinstance(payload, Mapping):
            for key, child in self._parts.items():
                fields = payload.get(key)
                if isinstance(fields, Mapping):
                    unknown = fields.keys() - child._fields.keys()
                    if unknown:
                        raise TypeError(f"{key} 包含未知字段 {unknown}")
        super().set_frame(payload)

    def _child_payload(self, key):
        fields = self._value(key)
        state = self.quality(key)
        if fields is None:
            if state == "missing":
                return None
            child = self._parts[key]
            return {k: Reading(quality=state) for k in child._fields}
        return fields

    def _changed(self, previous):
        for key, child in self._parts.items():
            child._publish(self._child_payload(key))

    def _update_data(self):
        # 宽屏表位的边框、标题和检查焦点与读数无关。子表在接收各自的读数后自行绘制。
        # 紧凑模式由 _sync 在确认最终接受的子表快照后统一更新。
        if self._details or self._layers:
            self.update()

    def _sync(self, now, previous, published):
        super()._sync(now, previous, published)
        if not published:
            for child in self._parts.values():
                child.refresh_data()
        self._reconcile()
        if self._compact():
            self._schedule(now)
            self._accessible()
            self.update()

    def _schedule(self, now):
        if self._compact():
            ends = [c._channels.deadline for c in self._parts.values() if c._channels.deadline is not None]
            if self._channels.deadline is not None:
                ends.append(self._channels.deadline)
            self._channels.deadline = min(ends, default=None)
        super()._schedule(now)

    def _reconcile(self):
        """嵌套通道可能拒绝旧包，公开帧查询反映最终接受的同一组读数。"""
        frame = self.frame()
        if frame is None:
            return
        accepted = {key: child._channels.packet for key, child in self._parts.items()
                    if child._channels.packet is not None and self._value(key) is not None
                    and not isinstance(frame.get(key), Reading)}
        if accepted and any(frame.get(key) is not value for key, value in accepted.items()):
            self._channels.packet = type(frame)(dict(frame) | accepted, meta=frame.meta)

    def reset_stream(self) -> None:
        """清除组合和子表的排序历史。表位与查看选择保持不变。"""
        self._check_thread()
        for child in self._parts.values():
            child.reset_stream()
        super().reset_stream()

    def set_reduced_motion(self, reduced: bool) -> None:
        """同步关闭或开启支持动画的子表过渡。"""
        for child in self._parts.values():
            if hasattr(child, "set_reduced_motion"):
                child.set_reduced_motion(reduced)

    def activate_session(self, source: str, session: str, channel: str = "") -> None:
        """向所有子表同步指定通道的会话。"""
        super().activate_session(source, session, channel)
        for child in self._parts.values():
            child.activate_session(source, session, channel)

    def _configured(self, previous):
        if not self._config.get("zoomable"):
            self._zoomed = None
        self._arrange()

    def _rects(self):
        w, h = self.width(), self.height()
        cols = self._columns
        rows = (len(self._parts)+cols-1)//cols
        for i, key in enumerate(self._parts):
            x, y = i%cols, i//cols
            yield key, QRect(round(x*w/cols), round(y*h/rows),
                             round((x+1)*w/cols)-round(x*w/cols),
                             round((y+1)*h/rows)-round(y*h/rows))

    def _arrange(self):
        self._slots = dict(self._rects())
        if self._compact():
            self._compact_layout()
            return
        head = 24 if self._config.get("show_labels", False) else 0
        for key, child in self._parts.items():
            active = not self._zoomed or self._zoomed == key
            if active:
                box = self.rect() if self._zoomed else self._slots[key]
                child.setGeometry(box.adjusted(3, head+3, -3, -3))
            child.setVisible(active)
        self.update()

    def _compact_layout(self):
        for child in self._parts.values():
            child.hide()
        self._schedule(self._now())
        self.update()

    def _cycle(self, step):
        keys = tuple(self._parts)
        self.set_focus_instrument(keys[(keys.index(self._current)+step) % len(keys)])

    def _draw_compact(self, p, area):
        child = self._parts[self._current]
        height = self._hit_size()
        gap = T("layout.inline.gap")
        head = QRectF(0, 0, area.width(), height)
        p.fillRect(head, ink("bg.muted"))
        label(p, QRectF(0, 0, height, height), "‹", "primary", "title.lg")
        label(p, QRectF(area.width()-height, 0, height, height), "›", "primary", "title.lg")
        index = tuple(self._parts).index(self._current)+1
        label(p, head.adjusted(height, 0, -height, 0),
              f"{index}/{len(self._parts)}   "+self._name(self._current), weight="semibold")
        cols = 2 if area.width() >= 320 and len(child._fields) > 3 else 1
        fields = tuple(child._fields)
        size = (len(fields)+cols-1)//cols
        step = min(54., max(20., (area.height()-height)/size))
        for i, key in enumerate(fields):
            cell = QRectF(i%cols*area.width()/cols, height+i//cols*step, area.width()/cols, step)
            state = child.quality(key)
            text = child._format(key) if state == "valid" else child._text(state)
            p.setPen(pen("border"))
            p.drawLine(cell.bottomLeft(), cell.bottomRight())
            label(p, cell.adjusted(gap, 0, -cell.width()*.56, 0), child._name(key),
                  "text.secondary", "sm", align=Qt.AlignLeft)
            label(p, cell.adjusted(cell.width()*.44, 0, -gap, 0), text,
                  "instrument.actual" if state == "valid" else "text.primary",
                  "md", align=Qt.AlignRight, weight="medium")

    def _draw_details(self, p, area):
        if self._compact():
            self._parts[self._current]._draw_details(p, area)
        else:
            super()._draw_details(p, area)

    def mousePressEvent(self, event):
        if self._compact() and event.button() == Qt.LeftButton and event.position().y() <= self._hit_size():
            self._cycle(-1 if event.position().x() < self.width()/2 else 1)
            return
        super().mousePressEvent(event)

    def resizeEvent(self, event):
        if not self._compact():
            self._details = False
        self._arrange()
        super().resizeEvent(event)

    def _move_focus(self, key):
        order = tuple(self._parts)
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -self._columns, Qt.Key_Down: self._columns}[key]
        self.set_focus_instrument(order[(order.index(self._current) + step) % len(order)])

    def _toggle_zoom(self):
        self._zoomed = None if self._zoomed else self._current
        self._arrange()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            for key, child in self._parts.items():
                if obj is child:
                    self.setFocus(Qt.MouseFocusReason)
                    self.set_focus_instrument(key)
                    break
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        key = event.key()
        if self._compact():
            if self._details and key in (Qt.Key_Up, Qt.Key_Down):
                self._parts[self._current]._details = True
                self._parts[self._current].keyPressEvent(event)
                self._parts[self._current]._details = False
                self.update()
            elif key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right):
                self._cycle(-1 if key in (Qt.Key_Up, Qt.Key_Left) else 1)
            else:
                super().keyPressEvent(event)
            return
        if key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right):
            self._move_focus(key)
        elif key == Qt.Key_Escape:
            if self._zoomed:
                self._toggle_zoom()
            elif self._parts[self._current]._details:
                self._parts[self._current].keyPressEvent(event)
            else:
                super().keyPressEvent(event)
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            if self._config.get("zoomable") and not event.isAutoRepeat():
                self._toggle_zoom()
            else:
                self._parts[self._current].keyPressEvent(event)
        else:
            super().keyPressEvent(event)

    def _draw(self, p, area):
        if self._compact():
            self._draw_compact(p, area)
            return
        for key, box in self._slots.items():
            if self._zoomed and key != self._zoomed:
                continue
            rect = QRectF(self.rect() if self._zoomed else box)
            focused = self.hasFocus() and self._current == key
            p.setPen(pen("focus" if focused else "border", 1.5 if focused else 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(rect.adjusted(1.5, 1.5, -1.5, -1.5))
            if self._config.get("show_labels"):
                head = QRectF(rect.x()+3, rect.y()+3, rect.width()-6, 23)
                p.fillRect(head, ink("primary.subtle" if focused else "bg.subtle"))
                label(p, head.adjusted(T("layout.inline.gap"), 0, 0, 0), self._name(key),
                      "primary" if focused else "text.secondary", "sm", align=Qt.AlignLeft, weight="medium")
