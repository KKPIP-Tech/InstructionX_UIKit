# -*- coding: utf-8 -*-
"""检视器的蒙版手势。仅在工具激活时拥有输入，宿主回填不会触发新请求。"""

from dataclasses import replace
from math import hypot
from PySide6.QtCore import QObject, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPen, QPainterPath

from ..components.dialog import overlay_color
from ..theme import T
from ._targets import hit_size
from .edits import EditSession, MediaEdit, identity
from .masks import MaskNode, MediaMask, mask_coverage


class MaskTool(QObject):
    names = ("mask", "pen", "rectangle", "ellipse")

    def __init__(self, viewer):
        super().__init__(viewer)
        self.viewer = viewer
        self.session = EditSession(self)
        self.session.previewed.connect(viewer.mask_previewed)
        self.session.requested.connect(viewer.mask_edit_requested)
        self.session.rejected.connect(viewer.edit_rejected)
        self.session.cancelled.connect(viewer.cancelled)
        self.paths = ()
        self.draft = self.gesture = self.active = self.node = None
        self.hover = None
        self._key = self._shade = None
        self.read_only = False
        self.visible = True

    def refresh(self):
        if self.viewer._backend == "rhi":
            self.viewer._picture.refresh_frame()
            if self.viewer._shown and self.gpu(self.viewer._shown):
                return
        self.viewer.viewport().update()

    def gpu(self, mapping):
        if self.viewer._backend != "rhi" or hasattr(mapping, "pair"):
            return False
        # 超大代理画布仍按屏幕分辨率走软件叠层，避免按宿主声明的虚拟分辨率分配纹理。
        w, h = mapping.frame.source_size
        return w*h <= 8192*4320 and max(w, h) <= 8192

    def current(self):
        if not self.visible:
            return ()
        if not self.draft:
            return self.paths
        if any(m.id == self.draft.id for m in self.paths):
            return tuple(self.draft if m.id == self.draft.id else m for m in self.paths)
        return self.paths+(self.draft,)

    def sync(self, paths, revision, operation_id, reset):
        paths = tuple(paths)
        if not all(isinstance(s, MediaMask) for s in paths) or len({s.id for s in paths}) != len(paths):
            raise ValueError("蒙版必须具有唯一标识")
        if not self.session.sync(revision, operation_id=operation_id, reset=reset):
            return False
        self.cancel()
        self.paths = paths
        if self.active not in {s.id for s in paths}:
            self.active = paths[0].id if paths else None
            self.node = None
        if self.selected and self.node not in {n.id for n in self.selected.nodes}:
            self.node = None
        self.refresh()
        self.viewer._sync_mask_panel(reset=True)
        return True

    @property
    def selected(self):
        return next((s for s in self.paths if s.id == self.active), None)

    def cancel(self):
        staged = self.draft
        self.draft = self.gesture = self.hover = None
        if staged is not None:
            self.refresh()
        self.session.cancel()
        if staged is not None:
            self.viewer._sync_mask_panel(reset=True)

    def edit(self, path, *, preview=False):
        old = next((s for s in self.paths if s.id == path.id), None)
        if self.read_only or self.session.pending or (old and old.locked):
            return False
        frame = self.viewer.displayed_frame
        if not frame or not self.viewer._ready():
            return False
        context = dict(frame=frame.identity, node_id=self.node, view_revision=self.viewer._revision)
        edit = MediaEdit("mask", self.session.revision, (path.id,), old, path,
                         self.session.draft.operation_id if self.session.draft else identity(), context)
        if preview:
            self.active = path.id
            self.draft = path
            self.refresh()
            return self.session.preview(edit)
        if not path.closed:
            return False
        self.draft = self.gesture = self.hover = None
        self.active = path.id
        self.refresh()
        accepted = self.session.submit(edit)
        self.viewer._sync_mask_panel(reset=True)
        return accepted

    def _local(self, point):
        mapping = self.viewer._shown
        pos = mapping.source_at(point.x(), point.y())
        l, t, w, h = mapping.crop
        return max(l, min(l+w, pos[0])), max(t, min(t+h, pos[1]))

    def _nearest(self, point):
        mapping = self.viewer._shown
        candidates = []
        radius = hit_size(self.viewer.viewport())/2
        for mask in reversed(self.paths):
            for n, node in enumerate(mask.nodes):
                for handle in ("point", "incoming", "outgoing"):
                    pt = node.point
                    if handle != "point":
                        delta = getattr(node, handle)
                        if self.active != mask.id or self.node != node.id or not any(delta):
                            continue
                        pt = pt[0]+delta[0], pt[1]+delta[1]
                    p = mapping.forward.map(QPointF(*pt))
                    distance = hypot(p.x()-point.x(), p.y()-point.y())
                    if distance <= radius:
                        candidates.append((distance, mask, n, handle))
        def order(entry):
            distance, mask, i, handle = entry
            node = mask.nodes[i]
            current = self.active == mask.id and self.node == node.id
            return (distance, not current, mask.id, node.id, handle != "point")
        return min(candidates, key=order, default=None)

    def press(self, point):
        v = self.viewer
        if (self.read_only or self.session.pending or not self.visible
                or self.draft and (self.draft.closed or v.tool != "pen")):
            return
        origin = self._local(point)
        if v.tool == "mask":
            near = self._nearest(point)
            if near is None:
                return
            _, path, index, handle = near
            self.select(path.id, path.nodes[index].id)
            if path.locked:
                return
        elif v.map_to_source(point) is None:
            return
        elif v.tool == "pen":
            path = self.draft or MediaMask((), closed=False)
            if path.closed:
                return
            if path.nodes:
                a, b = v._shown.project(*path.nodes[0].point)
                if hypot(a-point.x(), b-point.y()) <= hit_size(v.viewport())/2:
                    if len({node.point for node in path.nodes}) >= 3:
                        self.edit(replace(path, closed=True), preview=True)
                    return
            path = replace(path, nodes=path.nodes+(MaskNode(origin, linked=True),))
            index, handle = len(path.nodes)-1, "outgoing"
            self.active, self.node = path.id, path.nodes[index].id
            self.edit(path, preview=True)
        else:
            self.cancel()
            path, index, handle = None, identity(), v.tool
        self.gesture = origin, path, index, handle, v._shown

    def select(self, mask_id, node_id):
        self.active, self.node = mask_id, node_id
        self.refresh()
        self.viewer.mask_selection_changed.emit(mask_id, node_id)

    def move(self, point):
        if not self.gesture:
            if self.draft and not self.draft.closed:
                self.hover = point
                self.refresh()
            return
        origin, path, index, handle, mapping = self.gesture
        if mapping is not self.viewer._shown:
            self.cancel()
            return
        x, y = self._local(point)
        if path is None:
            if x != origin[0] and y != origin[1]:
                mask = MediaMask.shape(handle, origin, (x, y), id=index)
                self.edit(mask, preview=True)
            else:
                self.draft = None
                self.refresh()
            return
        dx, dy = x-origin[0], y-origin[1]
        node = path.nodes[index]
        a, b = getattr(node, handle)
        if handle == "point":
            l, t, w, h = mapping.crop
            node = replace(node, point=(min(l+w, max(l, a+dx)), min(t+h, max(t, b+dy))))
        else:
            node = node.tangent(handle, (a+dx, b+dy))
        try:
            new = path.with_node(index, node)
        except ValueError:
            self.cancel()
            return
        self.edit(new, preview=True)

    def release(self, point):
        if not self.gesture:
            return
        self.move(point)
        self.gesture = None
        self.viewer._sync_mask_panel()
        if self.viewer.tool == "mask" and self.draft:
            self.edit(self.draft)
        elif not self.draft:
            self.session.cancel()

    def insert(self, point):
        if self.read_only or not self.visible or self.session.pending or self.draft:
            return
        choice = None
        m = self.viewer._shown
        for mask in self.paths:
            if mask.locked:
                continue
            for i in range(len(mask.nodes)-int(not mask.closed)):
                a, b, c, d = [m.forward.map(QPointF(*p)) for p in mask.segment(i)]
                def distance(t):
                    delta = a*((1-t)**3)+b*(3*t*(1-t)**2)+c*(3*t*t*(1-t))+d*(t**3)-point
                    return delta.x()**2+delta.y()**2
                j = min(range(25), key=lambda j: distance(j/24))
                lo, hi = max(0, (j-1)/24), min(1, (j+1)/24)
                for _ in range(22):
                    u, v = (lo*2+hi)/3, (lo+hi*2)/3
                    if distance(u) < distance(v):
                        hi = v
                    else:
                        lo = u
                t = (lo+hi)/2
                if choice is None or distance(t) < choice[0]:
                    choice = distance(t), mask, i, t
        if choice and choice[0] <= (hit_size(self.viewer.viewport())/2)**2:
            _, mask, index, t = choice
            updated = mask.insert(index, t)
            self.select(mask.id, updated.nodes[index+1].id)
            self.edit(updated)

    def paint(self, p, mapping):
        if not self.visible or not mapping.valid or self.gpu(mapping):
            return
        paths = self.current()
        if not paths:
            return
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing)
        source_clip = QPainterPath()
        source_clip.addRect(mapping.source_rect)
        p.setClipPath(mapping.forward.map(source_clip))
        ink = QColor(T("color.primary"))
        light = QColor(T("color.bg.base"))
        if any(s.closed for s in paths):
            w, h = mapping.viewport
            dpr = self.viewer.viewport().devicePixelRatioF()
            key = tuple(paths), mapping.revision, mapping.crop, mapping.frame.source_size, dpr
            if key != self._key:
                import numpy as np
                from PySide6.QtGui import QTransform
                size = round(w*dpr), round(h*dpr)
                transform = mapping.forward * QTransform.fromScale(dpr, dpr)
                alpha = mask_coverage(paths, size, transform)
                self._shade = QImage(*size, QImage.Format_RGBA8888)
                pixels = np.frombuffer(self._shade.bits(), np.uint8).reshape(size[1], size[0], 4)
                shade = overlay_color()
                pixels[..., :3] = shade.getRgb()[:3]
                pixels[..., 3] = np.rint((1-alpha)*shade.alpha())
                self._shade.setDevicePixelRatio(dpr)
                self._key = key
            p.drawImage(QPointF(), self._shade)
        for mask in paths:
            line = mapping.forward.map(mask.path())
            if not mask.closed and self.hover is not None:
                line.lineTo(self.hover)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(ink, 3))
            p.drawPath(line)
            p.setPen(QPen(light, 1.5))
            p.drawPath(line)
            if self.read_only or mask.locked or self.viewer.tool not in self.names:
                continue
            for node in mask.nodes:
                pos = mapping.forward.map(QPointF(*node.point))
                selected = mask.id == self.active and node.id == self.node
                p.setPen(QPen(ink, 1.4))
                p.setBrush(ink if selected else light)
                if selected:
                    for dx, dy in (node.incoming, node.outgoing):
                        if dx or dy:
                            tip = mapping.forward.map(QPointF(node.point[0]+dx, node.point[1]+dy))
                            p.drawLine(pos, tip)
                            p.drawEllipse(tip, 4, 4)
                    p.setPen(QPen(light, 2))
                r = 5 if selected else 3.5
                p.drawEllipse(pos, r, r)
        p.restore()
