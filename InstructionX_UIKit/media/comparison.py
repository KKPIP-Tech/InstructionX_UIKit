# -*- coding: utf-8 -*-
"""A/B 两侧的源图、工作域、时刻和命中。无共同线性域时保留画面比较，拒绝数值比较。"""

from dataclasses import dataclass
from math import isfinite

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainterPath, QTransform

from .composition import MediaTransform
from .frames import MediaFrame, MediaMapping, MediaView
from .planes import NV12, cpu_image
from .timing import rational


@dataclass(frozen=True, slots=True)
class ComparisonFrame:
    """源到项目矩阵独立于缩放。project_time 未提供时取源 PTS。"""

    frame: MediaFrame
    name: str = ""
    transfer: str = ""
    space: str = ""
    version: int = 0
    transform: MediaTransform | None = None
    project_time: object = None

    def __post_init__(self):
        if not isinstance(self.frame, MediaFrame) or type(self.version) is not int or self.version < 0:
            raise ValueError("对比帧无效")
        now = self.frame.pts if self.project_time is None else rational(self.project_time)
        object.__setattr__(self, "project_time", now)

    @property
    def key(self):
        return self.frame.identity, self.version


def linear_rgb(rgb, transfer):
    """线性、sRGB 和 BT.709 归一化输入。其他变换由调用方预先转换至共同工作域。"""
    import numpy as np

    x = np.asarray(rgb, dtype=float)
    if transfer == "linear":
        return x
    if transfer == "srgb":
        return np.where(x <= .04045, x/12.92, (np.maximum(0, (x+.055)/1.055))**2.4)
    if transfer == "bt709":
        return np.where(x < .081, x/4.5, np.maximum(0, (x+.099)/1.099)**(1/.45))
    raise ValueError("需要受支持的传递函数")


def linear_difference(a, b, transfer_a="linear", transfer_b="linear"):
    """在共同原色空间内逐通道求绝对差，保留浮点，不经显示变换或夹断。"""
    return abs(linear_rgb(a, transfer_a)-linear_rgb(b, transfer_b))


def _shift(mapping, dx):
    if not dx:
        return
    mapping.forward *= QTransform.fromTranslate(dx, 0.)
    mapping.inverse, mapping.valid = mapping.forward.inverted()
    mapping.bounds = mapping.forward.mapRect(mapping.source_rect)


class ComparisonMapping:
    """两张输入纹理使用逻辑视口坐标，源几何按侧独立反算。"""

    def __init__(self, pair, viewport, *, views=(MediaView(), MediaView()), mode="wipe", split=.5,
                 dpr=1., revision=0, time_lock=True):
        if (mode not in ("side_by_side", "wipe", "difference") or not isfinite(split)
                or len(pair) != 2 or not any(pair)):
            raise ValueError("需要至少一个有效对比帧")
        self.pair, self.viewport = tuple(pair), viewport
        self.mode, self.split = mode, min(1., max(0., split))
        self.revision, self.maps = revision, []
        self.valid, self.reason = True, ""
        w, h = viewport
        side = mode == "side_by_side"
        for i, sample in enumerate(pair):
            if sample is None:
                self.maps.append(None)
                continue
            m = MediaMapping(sample.frame, (w/2 if side else w, h), views[i], dpr=dpr,
                             revision=revision, composition=sample.transform, side="AB"[i])
            _shift(m, w/2 if side and i else 0.)
            m.viewport = viewport
            self.maps.append(m)
        self.first = self.maps[0] or self.maps[1]
        self.frame = self.first.frame
        self.view = self.first.view
        self.bounds = self.first.bounds.intersected(QRectF(0, 0, w, h))
        self.divider = self.bounds.x()+self.bounds.width()*self.split
        self.cut = w/2 if side else self.divider
        if mode == "wipe" and self.split in (0., 1.):
            # 两侧宽高比或视图可不同，隐藏的一侧不能从有效画面的留白处透出。
            self.cut = w*self.split
        self.reason = self._problem(time_lock)
        self.valid = all(m.valid for m in self.maps if m) and (not self.reason or mode != "difference")

    def _problem(self, time_lock):
        a, b = self.pair
        if a is None or b is None:
            return "missingPair"
        if a.project_time != b.project_time:
            return "pairTime" if time_lock else "asyncPair"
        if not a.space or a.space != b.space:
            return "pairSpace"
        if any(sample.transfer not in ("srgb", "linear", "bt709") for sample in self.pair):
            return "pairTransfer"
        if self.mode == "difference":
            areas = []
            for m in self.maps:
                path = QPainterPath()
                path.addRect(m.source_rect)
                areas.append(m.forward.map(path))
            viewport = QPainterPath()
            viewport.addRect(QRectF(0, 0, *self.viewport))
            if areas[0].intersected(areas[1]).intersected(viewport).isEmpty():
                return "pairOverlap"
        return ""

    def keep_available(self, missing):
        """当前提交仅展示可用侧，不能让未更新的纹理参加命中或差值。"""
        self.unavailable = tuple(missing)
        if self.mode == "difference" or not all(self.maps) or len(missing) != 1:
            return False
        index = int(missing[0][0] == "B")
        self.requested_frame = self.frame
        self.pair = tuple(None if i == index else ref for i, ref in enumerate(self.pair))
        self.maps[index] = None
        self.first = self.maps[1-index]
        self.frame, self.view = self.first.frame, self.first.view
        self.reason = "textureMissing"
        return True

    def hits(self, x, y):
        if not self.valid:
            return ()
        if self.mode == "difference":
            hits = tuple(m.hit(x, y) for m in self.maps)
            return hits if all(hits) else ()
        m = self.maps[int(x >= self.cut)]
        hit = m.hit(x, y) if m else None
        return (hit,) if hit else ()

    def hit(self, x, y):
        results = self.hits(x, y)
        return results[0] if results else None

    def project(self, x, y):
        return self.first.project(x, y)

    def source_at(self, x, y):
        return self.first.source_at(x, y)

    def color_at(self, x, y):
        hits = self.hits(x, y)
        if not hits:
            return None
        values = []
        for hit in hits:
            sample = self.pair[int(hit.side == "B")]
            img = cpu_image(sample.frame.image)
            if img is None:
                return None
            px, py = hit.uv
            if isinstance(img, NV12):
                i, j = int(px*img.width), int(py*img.height)
                y_plane, uv_plane = img._buffers()
                luma = y_plane[j*img.y_stride+i]
                uv = (j//2)*img.uv_stride+2*(i//2)
                u, v = (k-128 for k in uv_plane[uv:uv+2])
                if img.limited:
                    luma, u, v = (luma-16)*255/219, u*255/224, v*255/224
                r, gu, gv, b = img.coefficients()
                values.append(tuple(min(1., max(0., (luma+c)/255)) for c in (r*v, gu*u+gv*v, b*u)))
            else:
                values.append(img.pixelColor(int(px*img.width()), int(py*img.height())).getRgbF()[:3])
        if len(values) == 1:
            return values[0]
        return tuple(linear_difference(*values, *(s.transfer for s in self.pair)))

    def paint_raster(self, painter):
        """仅用于无图形设备的参考显示。差值仅覆盖有效交集。"""
        w, h = self.viewport
        if self.mode == "difference":
            return self._paint_difference(painter)
        for i, m in enumerate(self.maps):
            if not m:
                continue
            painter.save()
            painter.setClipRect(QRectF(0, 0, self.cut, h) if not i else QRectF(self.cut, 0, w-self.cut, h))
            painter.setTransform(m.forward)
            painter.setClipRect(m.source_rect, Qt.IntersectClip)
            img = cpu_image(m.frame.image)
            if img is None:
                painter.restore()
                continue
            painter.drawImage(QRectF(0, 0, *m.frame.source_size), img.to_image() if isinstance(img, NV12) else img)
            painter.restore()

    def _paint_difference(self, painter):
        import numpy as np
        from PySide6.QtGui import QPainter

        w, h = self.viewport
        buffers = []
        for m in self.maps:
            img = cpu_image(m.frame.image)
            if img is None:
                return
            target = QImage(w, h, QImage.Format_RGBA8888)
            target.fill(0)
            with QPainter(target) as p:
                p.setRenderHint(QPainter.SmoothPixmapTransform)
                p.setTransform(m.forward)
                p.setClipRect(m.source_rect)
                p.drawImage(QRectF(0, 0, *m.frame.source_size), img.to_image() if isinstance(img, NV12) else img)
            buffers.append(target)
        out, other = (np.frombuffer(b.bits(), np.uint8).reshape(h, w, 4) for b in buffers)
        for i in range(0, h, 64):
            a, b = out[i:i+64], other[i:i+64]
            d = linear_difference(a[..., :3]/255, b[..., :3]/255, *(s.transfer for s in self.pair))
            a[..., :3] = np.rint(255*np.clip(d, 0, 1))
            a[..., 3] = np.minimum(a[..., 3], b[..., 3])
        painter.drawImage(0, 0, buffers[0])
