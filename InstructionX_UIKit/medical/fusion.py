# -*- coding: utf-8 -*-
"""经宿主确认的第二序列，按主视口的当前切面直接投影到第二纹理。"""

from math import hypot, isfinite

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor

from ._layer import Layer
from ._render.controls import box
from ._render.fusion import FusionPass, MODES
from ._render.layers import Plane
from ._render.pixels import default_window, plane_window
from ._render.registered import planes, paint_tiles, size
from ._render.view import ink, label, pen
from .documents import FrameRef, Volume
from .registration import SpatialMapping
from .source import MedicalError


def _window(obj):
    if isinstance(obj, FrameRef):
        return plane_window(*default_window(obj))
    values = obj.voxels
    if values.dtype.kind == "f":
        values = values[np.isfinite(values)]
    if not values.size:
        raise MedicalError("volume.empty")
    low, high = sorted(float(v)*obj.slope+obj.intercept for v in (values.min(), values.max()))
    return (low+high)*.5, max(1.e-6, high-low)


def _index_matrix(base, target, mapping):
    if not mapping or not base or not target or not mapping.accepts(base, target):
        return None
    matrix = mapping.index_matrix(base, target)
    if isinstance(target, FrameRef):
        if not isinstance(base, FrameRef):
            return None
        w, h, _ = size(base)
        if any(abs(matrix[2] @ (x, y, 0, 1)) > 1.e-4 for x in (0, w-1) for y in (0, h-1)):
            return None
    return matrix


class FusionLayer(Layer):
    """装在 ImageViewport 或 MprView 上，变换方向为主视口到第二序列。"""

    blend_changed = Signal(object)
    availability_changed = Signal(bool)

    def __init__(self, view=None, *, mode="blend", opacity=.5):
        super().__init__()
        if mode not in MODES or not 0 <= opacity <= 1:
            raise ValueError("fusion.mode")
        self._mode, self._opacity = mode, float(opacity)
        self._secondary = self._mapping = self._matrix = self._base = None
        self._last_mapping = None
        self._center, self._width = 0., 1.
        self._lens, self._radius = (.5, .5), 112.
        self._cell = 56.
        self._revision = 0
        self._title = ""
        self._tint = self._drag = None
        self._linear = True
        self._invert = self._readonly = False
        self._mpr = False
        if view is not None:
            view.add_layer(self)

    def _attach(self, host):
        from .image import ImageViewport
        from .mpr import MprView
        if not isinstance(host, (MprView, ImageViewport)) or any(isinstance(l, FusionLayer) for l in host._layers):
            raise ValueError("fusion.host")
        super()._attach(host)
        self._mpr = isinstance(host, MprView)
        self._connect(host.volume_changed if self._mpr else host.frame_changed, self._bind)
        self._bind()

    def _detach(self, host):
        super()._detach(host)
        self._bind()

    def _bind(self, *_):
        host = self.parent()
        old = self._matrix is not None
        self._base = None if host is None else (host.volume if self._mpr else host.frame)
        self._matrix = _index_matrix(self._base, self._secondary, self._mapping)
        self._drag = None
        self._revision += 1
        if old != self.available:
            self.availability_changed.emit(self.available)
        self._refresh()

    @property
    def available(self):
        """是否有与当前两份来源、方向和修订严格一致的可用映射。"""
        return self._matrix is not None

    @property
    def secondary(self):
        """返回可交给另一视口独立查看的只读对象。"""
        return self._secondary

    def set_document(self, document, mapping=None, *, title="", window=None):
        """给定第二帧或第二规则体。缺少确认时只保留引用，不叠加或提供组合探针。"""
        if document is None:
            self.clear()
            return
        if (not isinstance(document, (FrameRef, Volume)) or
                isinstance(document, Volume) and document.voxels.ndim != 3 or
                mapping is not None and not isinstance(mapping, SpatialMapping)):
            raise MedicalError("fusion.input")
        center, width = _window(document) if window is None else tuple(map(float, window))
        if not isfinite(center) or not isfinite(width) or width < 0:
            raise ValueError("fusion.window")
        self._center, self._width = center, width
        self._title = str(title)
        if self._secondary is None or self._secondary.ref != document.ref:
            self._last_mapping = None
        self._secondary = document
        self._invert = False
        self.set_mapping(mapping)

    def set_mapping(self, mapping):
        """替换确认关系。None 撤销关联，旧版本不能覆盖更高版本。"""
        if mapping is not None:
            if not isinstance(mapping, SpatialMapping):
                raise MedicalError("fusion.mapping")
            old = self._last_mapping
            if (old and old.source == mapping.source and old.target == mapping.target
                    and (mapping.revision < old.revision or mapping.revision == old.revision
                         and not np.array_equal(mapping.matrix, old.matrix))):
                self._mapping = None
                self._bind()
                raise MedicalError("mapping.stale")
            self._last_mapping = mapping
        self._mapping = mapping
        self._bind()

    def clear(self):
        """释放第二来源和配准，不改变原始视口。"""
        self._secondary = self._mapping = self._last_mapping = None
        self._title = ""
        self._bind()

    def set_read_only(self, enabled):
        """阻止透镜拖动和快捷键修改，允许宿主更新参数。"""
        self._readonly = bool(enabled)
        self._drag = None

    def set_visible(self, enabled):
        """暂停时停止当前手势，设备在下一次提交释放第二纹理。"""
        self._drag = None
        super().set_visible(enabled)

    def set_window(self, center, width, *, invert=False):
        """按第二序列定量域设置中心与跨度，零跨度为阈值。"""
        if not isfinite(center) or not isfinite(width) or width < 0:
            raise ValueError("fusion.window")
        self._center, self._width, self._invert = float(center), float(width), bool(invert)
        self._changed()

    def set_blend(self, mode=None, *, opacity=None, tint=None, cell=None, linear=None):
        """blend 混合、tint 着色、checker 棋盘或 lens 透镜。格长按逻辑像素。"""
        mode = mode if mode is not None else self._mode
        opacity = float(opacity) if opacity is not None else self._opacity
        cell = float(cell) if cell is not None else self._cell
        color = QColor(tint) if tint is not None else None
        if (mode not in MODES or not 0 <= opacity <= 1 or not 2 <= cell <= 4096
                or color is not None and not color.isValid()):
            raise ValueError("fusion.blend")
        if self._mode != mode:
            self._drag = None
        self._mode, self._opacity, self._cell = mode, opacity, cell
        if color is not None:
            self._tint = color.name()
        if linear is not None:
            self._linear = bool(linear)
        self._changed()

    def set_lens(self, center=None, *, radius=None):
        """中心为切面归一化位置，半径使用逻辑像素，跨屏时按设备比例渲染。"""
        pos = self._lens if center is None else tuple(map(float, center))
        radius = self._radius if radius is None else float(radius)
        if len(pos) != 2 or not all(0 <= t <= 1 for t in pos) or not 4 <= radius <= 8192:
            raise ValueError("fusion.lens")
        self._radius, self._lens = radius, pos
        self._changed()

    def _changed(self):
        self._revision += 1
        self._refresh()
        self.blend_changed.emit(self.state())

    def state(self):
        """只读出当前参数和双方绑定键，不给出配准质量结论。"""
        return dict(mode=self._mode, opacity=self._opacity, lens=self._lens, radius=self._radius,
                    cell=self._cell, tint=self._tint or ink("medical.cyan").name(),
                    window=(self._center, self._width), invert=self._invert, linear=self._linear,
                    source=self._base.ref if self._base else None, revision=self._revision,
                    target=self._secondary.ref if self._secondary else None, available=self.available,
                    mapping_revision=self._mapping.revision if self._mapping else None)

    def index_at(self, point):
        """按主视口当前切面查询连续的第二序列索引。受限、面外或无交点返回 None。"""
        if not self.available or not self.visible:
            return None
        view = self.parent()
        point = QPointF(point)
        if self._mpr:
            if view._projection != "plane":
                return None
            world = view.view_to_world(point)
            if world is None:
                return None
            xyz = self._base.geometry.to_index(world)
        else:
            pos = view.view_to_image(point)
            if pos is None:
                return None
            xyz = (*pos.toTuple(), 0.)
        mapped = self._matrix[:3] @ (*xyz, 1.)
        if (np.any(np.asarray(xyz) < -.5) or np.any(np.asarray(xyz) >= size(self._base)-.5)
                or np.any(mapped < -.5) or np.any(mapped >= size(self._secondary)-.5)):
            return None
        return tuple(map(float, mapped))

    def _attachment(self, base):
        if not self.available or base.source is not self._base:
            return None
        sections = planes(self.parent(), base, self._matrix, self._secondary)
        if not sections:
            return None
        obj = self._secondary
        photo = obj.photometric if isinstance(obj, FrameRef) else obj.dimensions.get("photometric")
        plane = Plane(obj, self._center, self._width, self._invert != (photo == "MONOCHROME1"), self._linear)
        view = self.parent()
        return FusionPass(plane, (view.width(), view.height()), sections, self._mode, self._opacity,
                          self.state()["tint"], self._lens, self._radius, self._cell)

    def _paint_reference(self, p, base):
        if layer := self._attachment(base):
            for part in layer.planes:
                paint_tiles(p, part, self.parent().devicePixelRatioF(), layer.sample)

    def _decorate_part(self, p, part):
        if hasattr(part, "start"):
            self._draw(p, part.rect, part.mode == "plane")

    def _center_at(self, r):
        return QPointF(r.x()+self._lens[0]*r.width(), r.y()+self._lens[1]*r.height())

    def _draw(self, p, rect, plane=True):
        if not self._secondary:
            return
        view = self.parent()
        if not self.available or not plane:
            tip = QRectF(rect.x()+8, rect.bottom()-68, max(10, min(rect.width()-16, 286)), 24)
            box(p, tip, "medical.scope")
            label(p, tip, view._text("fusionLimited" if not self.available else "fusionPlane"),
                  "medical.amber", "sm")
            return
        if self._mode != "lens":
            return
        center = self._center_at(rect)
        radius = self._radius
        x, y = center.toTuple()
        ring = QRectF(x-radius, y-radius, 2*radius, 2*radius)
        p.setBrush(Qt.NoBrush)
        for role, width in (("medical.image", 4.), ("medical.mint", 1.5)):
            p.setPen(pen(role, width))
            p.drawEllipse(ring)
        p.setBrush(ink("medical.scope"))
        p.drawEllipse(QRectF(x+radius-5, y-5, 10, 10))
        p.setBrush(ink("medical.mint"))
        p.drawEllipse(QRectF(x-2, y-2, 4, 4))
        p.setBrush(Qt.NoBrush)
        if rect.width() >= 238:
            start = center+QPointF(.707*radius, -.707*radius)
            w = min(140, max(76, 9*len(self._title)+18))
            tip = QRectF(min(rect.right()-w-8, max(rect.x()+8, start.x()+34)),
                         min(rect.bottom()-32, max(rect.top()+32, start.y()-42)), w, 24)
            p.setPen(pen("medical.mint", 1.2))
            p.drawLine(start, QPointF(tip.left(), tip.center().y()))
            box(p, tip, "medical.scope", "medical.mint")
            label(p, tip, self._title or view._text("fusionLayer"), "medical.mint", "xs")

    def _handle(self, kind, event):
        if self._readonly or not self.available or self._mode != "lens":
            return False
        host = self.parent()
        if self._mpr and host._projection != "plane":
            self._drag = None
            return False
        if kind == "key" and event.modifiers() & Qt.AltModifier:
            keys = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
            if event.key() in keys:
                self.set_lens(tuple(max(0., min(1., pos+step*.01)) for pos, step in zip(self._lens, keys[event.key()])))
                return True
        if kind == "press" and event.button() == Qt.LeftButton:
            p = event.position()
            if self._mpr:
                part = host._part(host.plane_at(p))
                if not part:
                    return False
                r = part.rect
            else:
                r = host.image_rect()
            delta = p-self._center_at(r)
            dist = hypot(*delta.toTuple())
            if dist > self._radius+8:
                return False
            host.setFocus(Qt.MouseFocusReason)
            self._drag = (r, delta, abs(dist-self._radius) < 8)
            return True
        if self._drag and kind in ("move", "release"):
            r, delta, edge = self._drag
            if kind == "release":
                self._drag = None
            p = event.position()
            if edge:
                distance = hypot(*(p-self._center_at(r)).toTuple())
                self.set_lens(radius=max(4., min(8192., distance)))
            elif r.width() and r.height():
                x, y = (p-delta-r.topLeft()).toTuple()
                self.set_lens((max(0., min(1., x/r.width())), max(0., min(1., y/r.height()))))
            return True
        return False
