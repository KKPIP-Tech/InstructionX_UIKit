# -*- coding: utf-8 -*-
"""源帧、代理画面和视口之间的双向几何。显示与拾取使用同一套矩阵。"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from math import floor, isfinite

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QImage, QTransform

from .planes import NV12, VideoTexture
from .timing import MediaTime, rational


def _positive_pair(value):
    a, b = value
    if not all(isfinite(x) and x > 0 for x in (a, b)):
        raise ValueError("宽高必须为正数")
    return a, b


@dataclass(frozen=True, slots=True, eq=False)
class MediaFrame:
    """一次完整帧的展示凭证。代理图覆盖全幅，裁剪和拾取均以原片像素为单位。

    image 使用 Qt 写时复制。外部内存包装的 QImage 在提交前应先 copy()。
    同源的 epoch 单调递增，定位、重连和切换代理时由宿主推进。
    """

    image: QImage | NV12 | VideoTexture = field(repr=False)
    source_id: str = ""
    frame_id: int = 0
    pts: Fraction | MediaTime = Fraction(0)
    epoch: int = 0
    source_size: tuple[int, int] | None = None
    crop: tuple[float, float, float, float] | None = None
    sar: Fraction = Fraction(1)
    rotation: int = 0
    mirror_x: bool = False
    mirror_y: bool = False
    clip_id: str | None = None
    duration: Fraction | None = None
    color_info: str = ""

    def __post_init__(self):
        if not isinstance(self.image, (NV12, VideoTexture)) and (not isinstance(self.image, QImage) or self.image.isNull()):
            raise ValueError("帧图像无效")
        if type(self.frame_id) is not int or type(self.epoch) is not int or self.epoch < 0:
            raise ValueError("帧号或世代无效")
        image = self.image
        if isinstance(image, (NV12, VideoTexture)):
            size = image.width, image.height
        else:
            image = QImage(image)
            image.setDevicePixelRatio(1.0)
            size = image.width(), image.height()
        w, h = _positive_pair(self.source_size if self.source_size is not None else size)
        if type(w) is not int or type(h) is not int:
            raise ValueError("源尺寸须为整数")
        x, y, cw, ch = self.crop if self.crop is not None else (0, 0, w, h)
        if not (0 <= x < x+cw <= w and 0 <= y < y+ch <= h):
            raise ValueError("源裁剪框超出边界或退化")
        if self.rotation not in (0, 90, 180, 270) or rational(self.sar) <= 0:
            raise ValueError("无效的旋转或像素宽高比")
        if self.duration is not None:
            duration = rational(self.duration)
            if duration <= 0:
                raise ValueError("帧时长须为正")
            object.__setattr__(self, "duration", duration)
        object.__setattr__(self, "image", image)
        object.__setattr__(self, "source_size", (w, h))
        object.__setattr__(self, "crop", (x, y, cw, ch))
        object.__setattr__(self, "pts", rational(self.pts))
        object.__setattr__(self, "sar", rational(self.sar))

    @property
    def identity(self):
        return self.source_id, self.epoch, self.clip_id, self.frame_id, self.pts


@dataclass(frozen=True, slots=True)
class MediaView:
    """适应、填充或原大显示。pan 为逻辑像素，transform 为项目画布的六个仿射系数。"""

    fit: str = "contain"
    zoom: float = 1.0
    pan: tuple[float, float] = (0.0, 0.0)
    transform: tuple[float, ...] = (1, 0, 0, 1, 0, 0)

    def __post_init__(self):
        if self.fit not in ("contain", "cover", "native"):
            raise ValueError("fit 须为 contain、cover 或 native")
        if (len(self.pan) != 2 or len(self.transform) != 6 or self.zoom <= 0 or
                not all(isfinite(v) for v in (self.zoom, *self.pan, *self.transform))):
            raise ValueError("视图变换必须为有限值，倍率须为正")
        object.__setattr__(self, "pan", tuple(self.pan))
        object.__setattr__(self, "transform", tuple(self.transform))


@dataclass(frozen=True, slots=True)
class MediaHit:
    """一次取点，坐标始终来自完成绘制的那一帧。"""

    logical: tuple[float, float]
    source: tuple[float, float]
    pixel: tuple[int, int]
    uv: tuple[float, float]
    source_id: str
    epoch: int
    frame_id: int
    pts: Fraction
    view_revision: int
    clip_id: str | None = None
    side: str = "A"
    inside: bool = True


def _edge(value):
    # 直角旋转或缩放往返恰落在像素边界时消除矩阵运算的末位误差。
    return round(value) if abs(value - round(value)) < 1e-10 else value


class MediaMapping:
    """一帧的视图快照。局部原点位于画面子视口左上角，DPR 只影响原大倍率。"""

    def __init__(self, frame: MediaFrame, viewport, view=MediaView(), *, dpr=1.0,
                 revision=0, side="A", composition=None, editing=False):
        self.frame, self.view = frame, view
        self.revision, self.side = revision, side
        self.viewport = vw, vh = _positive_pair(viewport)
        if dpr <= 0 or not isfinite(dpr):
            raise ValueError("无效的屏幕密度")
        self.composition = composition
        visible = QRectF(*frame.crop)
        if composition and not editing:
            visible = visible.intersected(QRectF(*composition.bounds))
        self.crop = visible.getRect()
        x, y, cw, ch = frame.crop
        w, h = cw*float(frame.sar), ch
        if frame.rotation in (90, 270):
            w, h = h, w
        factor = {"contain": min(vw/w, vh/h), "cover": max(vw/w, vh/h),
                  "native": 1/dpr}[view.fit] * view.zoom
        t = QTransform()
        t.translate(vw/2 + view.pan[0], vh/2 + view.pan[1])
        t.scale(factor, factor)
        t.translate(-w/2, -h/2)
        t = QTransform(*view.transform) * t
        t.translate(w/2, h/2)
        t.scale(-1 if frame.mirror_x else 1, -1 if frame.mirror_y else 1)
        t.rotate(frame.rotation)
        t.scale(float(frame.sar), 1)
        t.translate(-x-cw/2, -y-ch/2)
        if composition is not None:
            t = QTransform(*composition.matrix) * t
        self.forward = t
        self.inverse, self.valid = t.inverted()
        self.source_rect = visible
        self.bounds = t.mapRect(self.source_rect)

    def project(self, x, y):
        """从全幅连续源坐标映射至局部逻辑坐标。"""
        p = self.forward.map(QPointF(x, y))
        return p.x(), p.y()

    def source_at(self, x, y):
        """允许几何手柄落在画面边界之外，像素取样另用 hit。"""
        if not self.valid or not all(map(isfinite, (x, y))):
            return None
        p = self.inverse.map(QPointF(x, y))
        if not isfinite(p.x()) or not isfinite(p.y()):
            return None
        return _edge(p.x()), _edge(p.y())

    def hit(self, x, y):
        vw, vh = self.viewport
        if not (0 <= x < vw and 0 <= y < vh):
            return None
        point = self.source_at(x, y)
        if point is None:
            return None
        sx, sy = point
        f = self.frame
        l, t, w, h = self.crop
        if not (l <= sx < l+w and t <= sy < t+h):
            return None
        sw, sh = f.source_size
        return MediaHit((x, y), point, (floor(sx), floor(sy)), (sx/sw, sy/sh),
                        f.source_id, f.epoch, f.frame_id, f.pts, self.revision, f.clip_id, self.side)
