# -*- coding: utf-8 -*-
"""分割图层，原始掩膜、局部编辑、像素坐标绑定和毫米空间绑定相互独立。"""

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPen, QPolygonF

from ._layer import Layer
from ._mask_brush import stroke_indices
from ._render.controls import box
from ._render.mask_pass import MAX_LABELS, STYLES, mask_pass
from ._render.registered import paint_tiles, planes
from ._render.view import ink, label, pen
from .documents import FrameRef
from .fusion import _index_matrix
from .mask_edit import MaskEdits
from .registration import SpatialMapping
from .source import MedicalError

_ROLES = ("medical.mint", "medical.violet", "medical.amber", "medical.cyan", "medical.rose")


class SegmentationLayer(Layer):
    """挂载到单帧、多平面或三维视口，三维分区只查看。"""

    mask_patch_created = Signal(object)
    selection_changed = Signal(int)
    availability_changed = Signal(bool)
    edit_rejected = Signal(str)

    def __init__(self, view=None):
        super().__init__()
        self._source = self._edits = self._mapping = self._matrix = None
        self._selected = self._stroke = self._hover = self._last = None
        self._colors, self._hidden = {}, set()
        self._alpha, self._style, self._edge = .43, "both", 1.5
        self._mode, self._diameter = "view", 36.
        self._frame = self._volume = False
        self._readonly = False
        self._fraction = None
        if view is not None:
            view.add_layer(self)

    def _attach(self, host):
        from .image import ImageViewport
        from .mpr import MprView
        from .volume import VolumeView
        if not isinstance(host, (ImageViewport, MprView, VolumeView)):
            raise ValueError("mask.host")
        super()._attach(host)
        self._frame = isinstance(host, ImageViewport)
        self._volume = isinstance(host, VolumeView)
        self._connect(host.frame_changed if self._frame else host.volume_changed, self._bind)
        self._connect(host.camera_changed if self._volume else host.view_changed, self._cancel)
        self._bind()

    def _detach(self, host):
        super()._detach(host)
        self._bind()

    def _cancel(self, *_):
        self._stroke = self._hover = None

    def _bind(self, *_):
        host = self.parent()
        old = self.available
        self._source = (host.frame if self._frame else host.volume) if host is not None else None
        self._matrix = None
        self._cancel()
        if self._source and self._edits:
            mask = self._edits.mask
            if mask.pixel_reference is not None:
                if (self._frame and self._source.ref == mask.pixel_reference and
                        self._source.pixels.shape[:2] == mask.samples.shape and self._mapping is None):
                    self._matrix = np.eye(4)
            else:
                self._matrix = _index_matrix(self._source, mask.grid, self._mapping)
        if old != self.available:
            self.availability_changed.emit(self.available)
        self._refresh()

    @property
    def available(self):
        """当前帧或规则体是否与分割网格建立了可验证的对应。"""
        return self._matrix is not None

    @property
    def edits(self):
        """当前掩膜的编辑会话。可在多个视口之间共用，修改后调用 refresh。"""
        return self._edits

    def set_document(self, mask, mapping=None, *, colors=None):
        """设置分割或共享会话。映射为影像到掩膜的确认变换。二维像素绑定须提供完整源帧引用。"""
        if mask is None:
            self.clear()
            return
        edits = mask if isinstance(mask, MaskEdits) else MaskEdits(mask)
        if len(edits.segments) > MAX_LABELS:
            raise MedicalError("mask.palette")
        if mapping is not None and not isinstance(mapping, SpatialMapping):
            raise MedicalError("mask.mapping")
        palette = {}
        for number, value in (colors or {}).items():
            c = QColor(value)
            if number not in edits.segments or not c.isValid():
                raise MedicalError("mask.color")
            palette[number] = c.name()
        if not self._edits or self._edits.mask.grid.ref != edits.mask.grid.ref:
            self._last = None
        self._colors = palette
        self._hidden.clear()
        self._selected = min(edits.segments)
        self._edits = edits
        self._fraction = None
        self.set_mapping(mapping)

    def set_mapping(self, mapping):
        """更改空间绑定。变换过期时停止刷写，保留原始掩膜。"""
        old = self._last
        if mapping is not None:
            if not isinstance(mapping, SpatialMapping):
                raise MedicalError("mask.mapping")
            if (old and old.source == mapping.source and old.target == mapping.target and
                    (mapping.revision < old.revision or mapping.revision == old.revision and
                     not np.array_equal(mapping.matrix, old.matrix))):
                self._mapping = None
                self._bind()
                raise MedicalError("mapping.stale")
            self._last = mapping
        self._mapping = mapping
        self._bind()

    def clear(self):
        """移除当前分割、编辑历史及配准引用。"""
        self._mapping = self._edits = self._selected = self._last = None
        self._colors.clear()
        self._hidden.clear()
        self._bind()

    def refresh(self, *_):
        """共享会话在其他视口完成编辑后安排重绘。"""
        self._cancel()
        self._refresh()

    def set_visible(self, enabled):
        """隐藏时终止当前未完成的笔画。"""
        self._cancel()
        super().set_visible(enabled)

    def set_read_only(self, enabled):
        """禁止笔刷、撤销和重做，仍可检查各分段。"""
        self._readonly = bool(enabled)
        self.refresh()

    def set_display(self, style=None, *, opacity=None, edge=None):
        """选择 fill、outline、both，轮廓宽度使用逻辑像素。"""
        style = self._style if style is None else style
        alpha = self._alpha if opacity is None else float(opacity)
        width = self._edge if edge is None else float(edge)
        if style not in STYLES or not 0 <= alpha <= 1 or not .25 <= width <= 16:
            raise ValueError("mask.style")
        self._style, self._alpha, self._edge = style, alpha, width
        self._refresh()

    def _validate(self, number):
        if not self._edits or type(number) is not int or number not in self._edits.segments:
            raise MedicalError("mask.segment")

    def set_segment_visible(self, number, visible):
        """独立设置分段显隐。隐藏的当前分段不会接受笔画。"""
        self._validate(number)
        (self._hidden.discard if visible else self._hidden.add)(number)
        self.refresh()

    def set_color(self, number, color):
        """按原始编号覆盖分段颜色。"""
        self._validate(number)
        c = QColor(color)
        if not c.isValid():
            raise MedicalError("mask.color")
        self._colors[number] = c.name()
        self._refresh()

    def select_segment(self, number):
        """切换笔刷目标，不改变可见性。"""
        self._validate(number)
        if number != self._selected:
            self._selected = number
            self.refresh()
            self.selection_changed.emit(number)

    def set_brush(self, mode, *, diameter=None, code=None):
        """选择 view、paint 或 erase。直径按切面逻辑像素，分数掩膜可指定原始码值。"""
        d = float(diameter) if diameter is not None else self._diameter
        if mode not in ("view", "paint", "erase") or not 1 <= d <= 2048:
            raise ValueError("mask.brush")
        if code is not None and (type(code) is not int or not self._edits or
                                 self._edits.mask.kind != "fractional" or not 0 <= code <= self._edits.mask.maximum):
            raise MedicalError("mask.value")
        self._mode, self._diameter, self._fraction = mode, d, code
        self.refresh()

    def state(self):
        """报告当前编号、分段显隐、颜色、显示和编辑参数以及双方修订。"""
        colors = {}
        if self._edits:
            for i, number in enumerate(sorted(self._edits.segments)):
                colors[number] = self._colors.get(number) or ink(_ROLES[i % len(_ROLES)]).name()
        return dict(available=self.available, visible=tuple(n for n in colors if n not in self._hidden),
                    selected=self._selected, colors=colors, opacity=self._alpha, edge=self._edge,
                    style=self._style, mode=self._mode, diameter=self._diameter, code=self._fraction,
                    source=self._source.ref if self._source else None,
                    mapping_revision=self._mapping.revision if self._mapping else None,
                    revision=self._edits.revision if self._edits else None)

    def _attachment(self, base):
        if not self.available or base.source is not self._source:
            return None
        s = self.state()
        colors = tuple((number, s["colors"][number]) for number in s["visible"])
        return mask_pass(self.parent(), base, self._matrix, self._edits, colors,
                         self._style, self._alpha, self._edge)

    def _paint_reference(self, p, base):
        if layer := self._attachment(base):
            for part in layer.parts:
                paint_tiles(p, part, self.parent().devicePixelRatioF(), layer.sample)

    def _part(self, pos):
        if self._volume or not self.available or not self.visible:
            return None
        view = self.parent()
        return next((part for part in planes(view, view._layer(), self._matrix, self._edits.mask.grid)
                     if part.rect.contains(pos)), None)

    def index_at(self, point):
        """按当前切面返回最近的掩膜列行层，越界或无依据时返回 None。"""
        point = QPointF(point)
        part = self._part(point)
        if part is None:
            return None
        p = point-part.rect.topLeft()
        uv = part.start+part.du*p.x()/part.rect.width()+part.dv*p.y()/part.rect.height()
        if np.any(uv < 0.) or np.any(uv >= 1.):
            return None
        return tuple(int(x) for x in np.floor(uv*self._edits._data.shape[::-1]))

    def _can_edit(self):
        return bool(self._edits and self.available and not self._readonly and not self._volume
                    and self.visible and (self._frame or self.parent()._projection == "plane"))

    def _send(self, patch):
        if patch is not None:
            self._refresh()
            self.mask_patch_created.emit(patch)
        return patch

    def undo(self):
        """撤销一笔并发布反向补丁。"""
        if self._can_edit():
            self._cancel()
            return self._send(self._edits.undo())

    def redo(self):
        """重做一笔。"""
        if self._can_edit():
            self._cancel()
            return self._send(self._edits.redo())

    def _leave(self):
        self._hover = None
        self._refresh()

    def _handle(self, kind, event):
        if not self._can_edit():
            return False
        if kind == "key":
            if event.matches(QKeySequence.Undo):
                self.undo()
            elif event.matches(QKeySequence.Redo):
                self.redo()
            elif event.key() == Qt.Key_Escape:
                self.refresh()
            else:
                return False
            return True
        if self._mode == "view" or self._selected in self._hidden or kind not in ("press", "move", "release"):
            return False
        pt = event.position()
        if kind == "press":
            if event.button() != Qt.LeftButton or (part := self._part(pt)) is None:
                return False
            self.parent().setFocus(Qt.MouseFocusReason)
            self._stroke = (part, [pt], self._edits.revision)
        elif not self._stroke:
            if kind == "move":
                self._hover = pt
                self._refresh()
            return False
        self._hover = pt
        part, path, revision = self._stroke
        if (pt-path[-1]).manhattanLength() > .25:
            if len(path) >= 8192:
                self.refresh()
                self.edit_rejected.emit("mask.history")
                return True
            path.append(pt)
        if kind == "release":
            self._stroke = None
            try:
                keys = stroke_indices(part, path, self._diameter*.5, self._edits._data.shape,
                                      self._edits.state()["capacity"]//8)
                self._send(self._edits._modify(keys, self._selected, self._fraction,
                                               self._mode == "erase", revision))
            except MedicalError as exc:
                self.edit_rejected.emit(exc.code)
        self._refresh()
        return True

    def _decorate_part(self, p, part):
        self._draw(p, part.rect, getattr(part, "mode", "plane") == "plane" or part.name == "spaceView")

    def _draw(self, p, rect, plane=True):
        if self._edits and (not self.available or not plane):
            r = QRectF(rect.left()+8, rect.bottom()-68, min(278, rect.width()-16), 26)
            box(p, r, "medical.scope")
            label(p, r, self.parent()._text("maskMapping" if not self.available else "maskPlane"),
                  "medical.amber", "xs")
            return
        if not (self._can_edit() and self._hover is not None and rect.contains(self._hover)):
            return
        if self._stroke and self._stroke[0].rect != rect:
            return
        color = QColor(self.state()["colors"][self._selected])
        if self._mode == "erase":
            color = ink("medical.bright")
        if self._stroke and len(self._stroke[1]) > 1:
            trace = QColor(color)
            trace.setAlphaF(.58)
            p.setPen(QPen(trace, self._diameter, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline(QPolygonF(self._stroke[1]))
        pt, d = self._hover, self._diameter
        ring = QRectF(pt.x()-d*.5, pt.y()-d*.5, d, d)
        p.setBrush(Qt.NoBrush)
        p.setPen(pen("medical.image", 3))
        p.drawEllipse(ring)
        p.setPen(QPen(color, 1.6))
        p.drawEllipse(ring)
        p.setPen(pen("medical.bright", 1.))
        p.drawEllipse(QRectF(pt.x()-2, pt.y()-2, 4, 4))
