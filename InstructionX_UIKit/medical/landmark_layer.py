# -*- coding: utf-8 -*-
"""两个独立原生视口共享的配对复核会话及原始点拖动。"""

from math import hypot

import numpy as np
from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPolygonF

from ._layer import Layer
from ._render.controls import box
from ._render.registered import size
from ._render.view import ink, label, pen
from .documents import FrameRef, Volume
from .landmarks import LandmarkPair
from .registration import SpatialMapping
from .source import MedicalError


def _valid(obj):
    return (isinstance(obj, (FrameRef, Volume)) and obj.geometry.calibrated
            and obj.geometry.unit == "mm" and obj.geometry.space not in ("", "frame")
            and not obj.dimensions.get("lossy") and not obj.dimensions.get("conflict")
            and obj.dimensions.get("quantitative") is not False)


class LandmarkReview(QObject):
    """共享点集、来源和选区，未提供变换时可以手动配对，不显示残差。"""

    changed = Signal()
    pair_changed = Signal(object)
    selection_changed = Signal(object)

    def __init__(self, parent=None, *, capacity=4096):
        super().__init__(parent)
        if type(capacity) is not int or not 0 < capacity <= 65536:
            raise ValueError("landmark.capacity")
        self._capacity = capacity
        self._docs = (None, None)
        self._pairs = {}
        self._mapping = self._selected = self._last = None
        self._revision = 0

    @property
    def available(self):
        """来源和目标与当前有向变换均已确认。"""
        return self._mapping is not None and self._mapping.accepts(*self._docs)

    @property
    def selected(self):
        """当前点对键，未选中时为 None。"""
        return self._selected

    def clear(self):
        """解除两端来源、选择、映射及点对。"""
        self._docs, self._pairs = (None, None), {}
        self._selected = self._mapping = self._last = None
        self._revision += 1
        self.changed.emit()

    def set_document(self, left, right, pairs=(), mapping=None):
        """一次装入两端来源和有序点集。拒绝重复键和无依据的物理坐标。"""
        if not _valid(left) or not _valid(right):
            raise MedicalError("landmark.geometry")
        data = {}
        for pair in pairs:
            if not isinstance(pair, LandmarkPair) or pair.key in data or len(data) >= self._capacity:
                raise MedicalError("landmark.pair")
            data[pair.key] = pair
        if mapping is not None and not isinstance(mapping, SpatialMapping):
            raise MedicalError("landmark.mapping")
        if self._docs[0] is None or (left.ref, right.ref) != tuple(doc.ref for doc in self._docs):
            self._last = None
        self._docs, self._pairs = (left, right), data
        self._selected = next(iter(data), None)
        self.set_mapping(mapping)

    def set_mapping(self, mapping, *, reverse=False):
        """默认从左向右。宿主显式要求反向时才使用逆矩阵，并同步检查绑定。"""
        if mapping is not None:
            if not isinstance(mapping, SpatialMapping):
                raise MedicalError("landmark.mapping")
            if reverse:
                mapping = mapping.inverse()
            old = self._last
            if (old and old.source == mapping.source and old.target == mapping.target and
                    (mapping.revision < old.revision or mapping.revision == old.revision
                     and not np.allclose(mapping.matrix, old.matrix, atol=1.e-10, rtol=0.))):
                self._mapping = None
                self._revision += 1
                self.changed.emit()
                raise MedicalError("mapping.stale")
            if mapping.accepts(*self._docs):
                self._last = mapping
        self._mapping = mapping
        self._revision += 1
        self.changed.emit()

    def pairs(self):
        """按装入顺序返回不可变点对。"""
        return tuple(self._pairs.values())

    def result(self, key):
        """复核结果，残差为目标空间毫米值，缺少任一端时为空。"""
        pair = self._pairs[key]
        return dict(key=key, left=pair.left, right=pair.right, complete=pair.complete,
                    revision=pair.revision, source=self._docs[0].ref, target=self._docs[1].ref,
                    residual=pair.residual(*self._docs, self._mapping))

    def select(self, key):
        """按稳定键更改选择。"""
        if key is not None and key not in self._pairs:
            raise MedicalError("landmark.key")
        if self._selected != key:
            self._selected = key
            self.changed.emit()
            self.selection_changed.emit(key)

    def add(self, pair):
        """添加一条待配对或已配对记录并选中。"""
        if (self._docs[0] is None or len(self._pairs) >= self._capacity or
                not isinstance(pair, LandmarkPair) or pair.key in self._pairs):
            raise MedicalError("landmark.pair")
        self._pairs[pair.key] = pair
        self._revision += 1
        self.select(pair.key)

    def update_point(self, key, side, point, *, expected):
        """修订指定端，传入 None 清除这一端及其残差。"""
        if key not in self._pairs:
            raise MedicalError("landmark.key")
        pair = self._pairs[key]
        updated = pair.update(side, point, expected=expected)
        if updated.left == pair.left and updated.right == pair.right:
            return False
        self._pairs[key] = updated
        self._revision += 1
        event = self.result(key)
        self.changed.emit()
        self.pair_changed.emit(event)
        return True


class LandmarkLayer(Layer):
    """在两个视口各放一层，传入同一 LandmarkReview 并分别指定 left 和 right。"""

    pair_changed = Signal(object)
    selection_changed = Signal(object)

    def __init__(self, view=None, *, side="left", review=None):
        super().__init__()
        if side not in ("left", "right"):
            raise ValueError("landmark.side")
        self._review = review if review is not None else LandmarkReview()
        if not isinstance(self._review, LandmarkReview):
            raise TypeError("landmark.review")
        self._side = side
        self._right = int(side == "right")
        self._mode = "vectors"
        self._factor = 1.
        self._readonly = False
        self._drag = None
        self._review.pair_changed.connect(self.pair_changed)
        self._review.selection_changed.connect(self.selection_changed)
        self._review.changed.connect(self._refresh)
        if view is not None:
            view.add_layer(self)

    @property
    def review(self):
        """当前共享的点对复核会话。"""
        return self._review

    def _attach(self, host):
        from .image import ImageViewport
        from .mpr import MprView
        if not isinstance(host, (ImageViewport, MprView)):
            raise ValueError("landmark.host")
        super()._attach(host)
        self._mpr = isinstance(host, MprView)
        self._connect(host.volume_changed if self._mpr else host.frame_changed, self._cancel)
        self._connect(host.view_changed, self._cancel)

    def _detach(self, host):
        self._cancel()
        super()._detach(host)

    def _cancel(self, *_):
        self._drag = None
        self._refresh()

    def set_visible(self, enabled):
        """隐藏时停止输入。"""
        self._drag = None
        super().set_visible(enabled)

    def set_read_only(self, enabled):
        """限制修订，仍能点选原始坐标。"""
        self._readonly = bool(enabled)
        self._cancel()

    def set_display(self, mode, *, factor=1.):
        """points 显示实测点，vectors 在右侧画残差方向，overlay 在右侧绘制预测位置。"""
        if mode not in ("points", "vectors", "overlay") or not 1 <= factor <= 1000:
            raise ValueError("landmark.mode")
        self._mode, self._factor = mode, float(factor)
        self._refresh()

    def _document(self):
        view = self.parent()
        doc = self._review._docs[self._right]
        if view is not None and doc:
            current = view.volume if self._mpr else view.frame
            if current and doc.ref == current.ref and _valid(current):
                return doc

    def _projection(self, rect, part=None):
        doc = self._document()
        if doc is None:
            return {}
        view = self.parent()
        pairs = self._review.pairs()
        candidates = [(pair, getattr(pair, self._side)) for pair in pairs if getattr(pair, self._side) is not None]
        if not candidates:
            return {}
        world = np.array([p for _, p in candidates])
        if self._mpr:
            delta = world-part.origin
            radius = .5/np.linalg.norm(view._grid.inverse@part.normal)
            valid = np.abs(delta@part.normal) <= radius+1.e-5
            xy = np.column_stack((rect.x()+rect.width()*(delta@part.u)/(part.u@part.u),
                                  rect.y()+rect.height()*(delta@part.v)/(part.v@part.v)))
        else:
            index = doc.geometry.to_index(world)
            valid = abs(index[:, 2]) <= 1.e-4
            trans = view._mapping()
            xy = (index[:, :2] @ [[trans.m11(), trans.m12()], [trans.m21(), trans.m22()]]
                  + (trans.dx(), trans.dy()))
        valid &= (xy[:, 0] >= rect.left()) & (xy[:, 0] <= rect.right())
        valid &= (xy[:, 1] >= rect.top()) & (xy[:, 1] <= rect.bottom())
        return {candidates[i][0].key: QPointF(*xy[i]) for i in np.flatnonzero(valid)}

    def _world(self, point, part):
        view, doc = self.parent(), self._document()
        if self._mpr:
            if not part.rect.contains(point):
                return None
            xyz = part.world(point)
            index = doc.geometry.to_index(xyz)
            if ((index < -.5) | (index >= size(doc)-.5)).any():
                return None
            return tuple(xyz)
        pos = view.view_to_image(point)
        if pos is not None:
            return tuple(doc.geometry.to_world((*pos.toTuple(), 0.)))

    def _handle(self, kind, event):
        if not self._document() or (self._mpr and self.parent()._projection != "plane"):
            return False
        review = self._review
        if kind == "key":
            if review.selected and event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and not self._readonly:
                pair = review._pairs[review.selected]
                review.update_point(pair.key, self._side, None, expected=pair.revision)
                return True
            if event.key() == Qt.Key_Escape and self._drag:
                self._cancel()
                return True
            if event.key() in (Qt.Key_PageUp, Qt.Key_PageDown) and review._pairs:
                keys = tuple(review._pairs)
                index = keys.index(review.selected) if review.selected else 0
                review.select(keys[(index+(1 if event.key() == Qt.Key_PageDown else -1)) % len(keys)])
                return True
            return False
        if kind not in ("press", "move", "release"):
            return False
        view = self.parent()
        p = event.position()
        if kind == "press" and event.button() == Qt.LeftButton:
            part = view._part(view.plane_at(p)) if self._mpr else None
            if self._mpr and part is None:
                return False
            rect = part.rect if part else view.image_rect()
            points = self._projection(rect, part)
            key = min(points, key=lambda k: (points[k]-p).manhattanLength(), default=None)
            if key and (points[key]-p).manhattanLength() <= 14:
                review.select(key)
                view.setFocus(Qt.MouseFocusReason)
                if not self._readonly and key in review._pairs:
                    self._drag = (key, part, review._revision, p-points[key])
                return True
            if self._readonly or not review.selected:
                return False
            pair = review._pairs[review.selected]
            if getattr(pair, self._side) is not None and not event.modifiers() & Qt.ShiftModifier:
                return False
            if (xyz := self._world(p, part)) is not None:
                view.setFocus(Qt.MouseFocusReason)
                review.update_point(pair.key, self._side, xyz, expected=pair.revision)
                return True
        if self._drag and kind in ("move", "release"):
            key, part, revision, offset = self._drag
            self._drag = None
            if self._readonly or review._revision != revision or key != review.selected:
                return True
            if (xyz := self._world(p-offset, part)) is not None:
                review.update_point(key, self._side, xyz, expected=review._pairs[key].revision)
            if kind != "release" and key == review.selected:
                self._drag = key, part, review._revision, offset
            return True
        return False

    def _decorate_part(self, p, part):
        if hasattr(part, "start") and part.mode == "plane":
            self._draw(p, part.rect, part)

    def _draw(self, p, rect, part=None):
        review = self._review
        if not review._pairs:
            return
        if not self._document():
            self._note(p, rect, "lmMismatch")
            return
        points = self._projection(rect, part)
        if self._right and self._mode != "points" and review.available:
            self._arrows(p, rect, points, part)
            if self._mode == "vectors":
                self._note(p, rect, "lmFactor", factor=f"{self._factor:g}")
        elif not review.available:
            self._note(p, rect, "lmWarning")
        used = set()
        for key in [review.selected, *(k for k in points if k != review.selected)]:
            if key not in points:
                continue
            pos = points[key]
            active = key == review.selected
            role = "medical.amber" if active else "medical.mint"
            x, y = pos.toTuple()
            radius = 6 if active else 4
            p.setPen(pen(role, 1.6))
            p.setBrush(ink("medical.image"))
            p.drawEllipse(QRectF(x-radius, y-radius, 2*radius, 2*radius))
            p.setBrush(Qt.NoBrush)
            w = min(98, max(22, len(key)*8+10))
            tag = QRectF(max(rect.x(), min(x+8, rect.right()-w)),
                         max(rect.y()+3, min(y-28, rect.bottom()-22)), w, 21)
            bins = {(int(a//20), int(b//16)) for a in (tag.left(), tag.right())
                    for b in (tag.top(), tag.bottom())}
            if not bins.isdisjoint(used):
                continue
            used.update(bins)
            box(p, tag, "medical.image", role, 9)
            label(p, tag, key, role, "xs", weight="semibold")

    def _note(self, p, rect, key, **kwargs):
        warning = key != "lmFactor"
        width = min(235 if warning else 134, rect.width()-12)
        tip = QRectF(rect.right()-width-6, rect.bottom()-62, width, 23)
        box(p, tip, "medical.scope")
        label(p, tip, self.parent()._text(key, **kwargs), "medical.amber" if warning else "medical.caption", "xs")

    def _arrows(self, p, rect, points, part):
        review = self._review
        rows = [review._pairs[key] for key in points if review._pairs[key].complete]
        if not rows:
            return
        expected = review._mapping.map_world(*review._docs, [pair.left for pair in rows])
        if not self._mpr:
            indices = self._document().geometry.to_index(expected)
            trans = self.parent()._mapping()
        p.setBrush(Qt.NoBrush)
        for i, pair in enumerate(rows):
            pos = points[pair.key]
            if self._mpr:
                predicted = part.screen(expected[i])
            else:
                predicted = trans.map(QPointF(*indices[i, :2]))
            if self._mode == "overlay":
                p.setPen(pen("medical.cyan", 1.5, True))
                p.drawEllipse(QRectF(predicted.x()-8, predicted.y()-8, 16, 16))
                continue
            delta = (pos-predicted)*self._factor
            length = hypot(*delta.toTuple())
            if length < 1:
                continue
            start = pos-delta
            if length > 2*max(rect.width(), rect.height()):
                start = pos-delta*(2*max(rect.width(), rect.height())/length)
            p.setPen(pen("medical.bright", 1.4))
            p.drawLine(start, pos)
            p.drawEllipse(QRectF(start.x()-3, start.y()-3, 6, 6))
            if length > 14:
                t = delta/length
                normal = QPointF(-t.y(), t.x())*3
                p.drawPolyline(QPolygonF([pos-t*13+normal, pos-t*7, pos-t*13-normal]))
