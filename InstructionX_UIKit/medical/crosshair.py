# -*- coding: utf-8 -*-
"""世界点的事务式联动。只在参考空间、坐标约定和单位都一致时传播。"""

from collections import OrderedDict
from uuid import uuid4
from weakref import WeakSet

import numpy as np
from PySide6.QtCore import QObject, QRectF, Qt, Signal
from shiboken6 import isValid

from ._layer import Layer
from ._mpr_scene import lines
from ._render.controls import box
from ._render.view import ink, label, pen
from ._wave_scene import line
from .source import MedicalError


class ViewLink(QObject):
    """宿主显式组建的联动组。一个事务最多交付给每个接收层一次。"""

    dispatched = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._members = WeakSet()
        self._serial = 0
        self._sending = False
        self._id = uuid4().hex

    def add(self, layer):
        """将已挂载的十字层加入此组。一个层同时只能位于一个联动组。"""
        if not isinstance(layer, CrosshairLayer) or layer.parent() is None:
            raise ValueError("link.layer")
        if layer._link and layer._link is not self:
            layer._link.remove(layer)
        self._members.add(layer)
        layer._link = self

    def remove(self, layer):
        """退出此联动组并停止接收世界点。"""
        self._members.discard(layer)
        if layer._link is self:
            layer._link = None

    def _send(self, owner, position):
        if self._sending:
            return
        self._serial += 1
        payload = dict(position, origin=owner._id, transaction=self._serial, group=self._id)
        self._sending = True
        try:
            owner._emit(payload)
            delivered = []
            for layer in tuple(self._members):
                if layer is not owner and isValid(layer) and layer.accept_position(payload):
                    delivered.append(layer._id)
            self.dispatched.emit(dict(payload, delivered=tuple(delivered)))
        finally:
            self._sending = False


class CrosshairLayer(Layer):
    """物理定位、吸附和键盘步进。接受 MprView 或带物理方向的 ImageViewport。"""

    position_changed = Signal(object)
    mode_changed = Signal(str)

    def __init__(self, view=None, *, link=None, mode="snap", key=None):
        super().__init__()
        self._mode = ""
        self._id = key or uuid4().hex
        self._link = None
        self._mpr = False
        self._world = None
        self._emitting = self._moving = False
        self._serial = 0
        self._last = OrderedDict()
        self._received = None
        self.set_mode(mode)
        if view:
            view.add_layer(self)
        if link:
            link.add(self)

    def _attach(self, view):
        from .image import ImageViewport
        from .mpr import MprView
        if not isinstance(view, (ImageViewport, MprView)) or getattr(view, "_crosshair", None):
            raise ValueError("crosshair.host")
        super()._attach(view)
        view._crosshair = self
        self._mpr = isinstance(view, MprView)
        if self._mpr:
            self._connect(view.position_changed, self._changed)
            if view.volume and self._mode == "snap":
                self._locate(view._world)
        else:
            self._connect(view.frame_changed, self._image_frame)
            self._image_frame()

    def _detach(self, view):
        if self._link:
            self._link.remove(self)
        view._crosshair = None
        self._world = None
        self._last.clear()
        super()._detach(view)

    def _image_frame(self, *_):
        self._moving = False
        self._world = None
        frame = self.parent().frame
        if frame and frame.geometry.calibrated:
            h, w = frame.pixels.shape[:2]
            self._world = frame.geometry.to_world((w//2, h//2, 0))
        self._refresh()

    def mode(self):
        """当前为 free、snap 或 locked。"""
        return self._mode

    def set_mode(self, mode):
        """自由定位、体素中心吸附或锁定。锁定时也不接收联动事务。"""
        if mode not in ("free", "snap", "locked"):
            raise ValueError("crosshair.mode")
        self._mode = mode
        if mode == "snap" and (state := self.position()):
            self._locate(state["world"])
        self._moving = False
        self.mode_changed.emit(mode)
        self._refresh()

    def _options(self):
        options = ("freePosition", "snapVoxel", "lockPosition")
        return options, options[("free", "snap", "locked").index(self._mode)]

    def _action(self, key):
        options, _ = self._options()
        if key in options:
            self.set_mode(("free", "snap", "locked")[options.index(key)])
        elif key == "centerPosition":
            self.center()
        else:
            return False
        return True

    def center(self):
        """将交点移回体或图像中心，遵守锁定和吸附。"""
        view = self.parent()
        if self._mpr and view and view.volume:
            self._locate(view._grid.center)
        elif view and self._world is not None:
            h, w = view.frame.pixels.shape[:2]
            self._locate(view.frame.geometry.to_world(((w-1)*.5, (h-1)*.5, 0)))

    def position(self):
        """读取世界点、连续索引、来源、空间、单位和参考标识。"""
        view = self.parent()
        if not view:
            return None
        if self._mpr:
            return view.position()
        if self._world is None or not view.frame:
            return None
        frame = view.frame
        return dict(ref=frame.ref, world=tuple(self._world),
                    index=tuple(frame.geometry.to_index(self._world)), space=frame.geometry.space,
                    reference=frame.dimensions.get("reference", ""), unit=frame.geometry.unit,
                    plane="image", revision=view._version)

    def set_position(self, world):
        """移动交点。拒绝超出本体、离开帧平面或无物理依据的位置。"""
        return self._locate(world, clamp=False)

    def _locate(self, world, *, clamp=True):
        if not self.parent() or self._mode == "locked" or self._emitting:
            return False
        view = self.parent()
        snap = self._mode == "snap" and self._received is None
        if self._mpr:
            return view.set_position(world, snap=snap, clamp=clamp)
        if self._world is None:
            return False
        point = view.frame.geometry.to_index(world)
        bounds = np.asarray(view.frame.pixels.shape[:2][::-1])-1
        if (point.shape != (3,) or not np.isfinite(point).all() or abs(point[2]) > 1.e-5 or
                not clamp and ((point[:2] < -1.e-7).any() or (point[:2] > bounds+1.e-7).any())):
            return False
        point[:2] = np.clip(point[:2], 0., bounds)
        point[2] = 0.
        if snap:
            point = np.floor(point+.5)
        result = view.frame.geometry.to_world(point)
        if np.allclose(result, self._world, rtol=0., atol=1.e-10):
            return False
        self._world = result
        self._refresh()
        self._changed(self.position())
        return True

    def _emit(self, payload):
        self._emitting = True
        try:
            self.position_changed.emit(dict(payload))
        finally:
            self._emitting = False

    def _changed(self, state):
        if not state or self._emitting:
            return
        if self._received:
            self._emit(dict(state, **self._received))
        elif self._link and isValid(self._link):
            self._link._send(self, state)
        else:
            self._serial += 1
            self._emit(dict(state, origin=self._id, transaction=self._serial, group=self._id))

    def accept_position(self, message):
        """核对外部事务和参考空间。重复、自发、无参考或不兼容的事件返回 False。"""
        state = self.position()
        if (not state or self._emitting or not self.visible or self._mode == "locked" or self._received
                or not state["reference"] or not state["space"] or state["space"] == "frame"
                or any(message.get(k) != state[k] for k in ("reference", "space", "unit"))):
            return False
        try:
            transaction = message["transaction"]
            source = message["origin"]
            group = message["group"]
            ref = message["ref"]
            key = group, source
            if (not isinstance(source, str) or not isinstance(group, str) or source == self._id or
                    type(transaction) is not int or transaction <= self._last.get(key, 0) or
                    ref.token.source_id == state["ref"].token.source_id and ref.token != state["ref"].token):
                return False
            world = message["world"]
            self._received = dict(group=group, origin=source, transaction=transaction)
            self._last[key] = transaction
            self._last.move_to_end(key)
            if len(self._last) > 64:
                self._last.popitem(last=False)
            return self.set_position(world)
        except (MedicalError, ValueError, TypeError, KeyError, AttributeError):
            return False
        finally:
            self._received = None

    def _handle(self, kind, event):
        if self._mpr or self._world is None:
            return False
        view = self.parent()
        if kind == "key":
            keys = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
            if event.key() not in keys:
                return False
            point = np.array(self.position()["index"])
            point[:2] += keys[event.key()]
        elif kind in ("press", "move", "release"):
            if kind == "press":
                self._moving = event.button() == Qt.LeftButton
            if not self._moving:
                return False
            if kind == "release":
                self._moving = False
            pt = view.view_to_image(event.position(), bounded=False)
            point = (*pt.toTuple(), 0.)
        else:
            return False
        self._locate(view.frame.geometry.to_world(point))
        return True

    def _draw(self, p, rect):
        if self._world is None:
            return
        view = self.parent()
        index = self.position()["index"]
        pt = view.image_to_view(*index[:2])
        x, y = pt.toTuple()
        if rect.contains(pt):
            p.setPen(pen("medical.amber", 1.2))
            line(p, x, rect.top(), x, y-8)
            line(p, x, y+8, x, rect.bottom())
            p.setPen(pen("medical.mint", 1.2))
            line(p, rect.left(), y, x-8, y)
            line(p, x+8, y, rect.right(), y)
            self._tag(p, rect, pt, index[:2])

    def _tag(self, p, rect, pt, index):
        n = self._mode == "free" or any(abs(v-round(v)) > 1.e-6 for v in index)
        value = ", ".join(f"{v:.1f}" if n else f"{v:.0f}" for v in index)
        tag = QRectF(0, 0, min(rect.width()*.6, max(124, len(value)*8+24)), 26)
        tag.moveLeft(min(pt.x()+14, rect.right()-tag.width()-6))
        tag.moveTop(min(pt.y()+20, rect.bottom()-36))
        box(p, tag, "medical.bar", "medical.mint")
        label(p, tag, value, "medical.mint", "sm", weight="semibold")

    def _slice(self, p, part):
        view = self.parent()
        r = part.rect
        primary = view._layout == "linked" and part.name == "axial"
        lines(p, part, view._world, extra=primary)
        if not primary or r.width() < 222:
            return
        state = self.position()
        pos = part.screen(view._world)
        if r.contains(pos):
            self._tag(p, r, pos, state["index"])
        y = r.bottom()-55
        label(p, QRectF(r.x()+14, y-27, 200, 22), view._text("spaceOrigin", space=state["space"]),
              "medical.caption", "sm", align=Qt.AlignLeft | Qt.AlignVCenter)
        roles = ("medical.amber", "medical.mint", "medical.cyan")
        width = min(102., (r.width()-36)/3.)
        for i, (v, role) in enumerate(zip(state["world"], roles)):
            tag = QRectF(r.left()+14+i*(width+4), y, width, 26)
            box(p, tag, "medical.bar")
            label(p, tag, f'{"XYZ"[i]} {v:+.4g} {state["unit"]}', role, "sm")
        if r.width() > 508:
            hint = QRectF(r.right()-162, y, 148, 26)
            box(p, hint, "medical.bar")
            label(p, hint, view._text("positionHint"), "medical.caption", "sm")
