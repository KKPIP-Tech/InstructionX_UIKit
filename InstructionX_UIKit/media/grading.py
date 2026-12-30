# -*- coding: utf-8 -*-
"""调色层、曲线及 LUT 的不可变快照。接口使用线性工作域，显示变换独立处理。"""

from dataclasses import dataclass, field, replace
from math import atan2, cos, degrees, hypot, isfinite, pi, sin

import numpy as np
from PySide6.QtGui import QImage

from .comparison import linear_rgb
from .edits import identity
from .planes import NV12, cpu_image
from .sequence import EditConflict


@dataclass(frozen=True, slots=True)
class ColorContext:
    """内置预览支持共同原色的 linear、srgb、bt709，其他工作空间由宿主转换。"""

    input_space: str = ""
    working_space: str = ""
    display_space: str = ""
    transfer: str = ""
    display_transfer: str = ""
    signal_range: str = ""
    version: int = 0
    calibrated: bool = False

    @property
    def supported(self):
        return bool(self.input_space and self.input_space == self.working_space == self.display_space
                    and all(v in ("linear", "srgb", "bt709") for v in (self.transfer, self.display_transfer)))


@dataclass(frozen=True, slots=True)
class ColorWheel:
    """单位盘色向和独立亮度，X 向右，Y 向上。"""

    x: float = 0
    y: float = 0
    lift: float = 0

    def __post_init__(self):
        if not all(map(isfinite, (self.x, self.y, self.lift))):
            raise EditConflict("wheel")
        distance = hypot(self.x, self.y)
        if distance > 1:
            object.__setattr__(self, "x", self.x/distance)
            object.__setattr__(self, "y", self.y/distance)

    @property
    def direction(self):
        return degrees(atan2(self.y, self.x)) % 360

    @property
    def amount(self):
        return hypot(self.x, self.y)

    @classmethod
    def polar(cls, hue, amount, lift=0):
        a = hue*pi/180
        return cls(cos(a)*max(0, amount), sin(a)*max(0, amount), lift)

    def offsets(self):
        return tuple(self.lift+.25*(self.x*cos(a)+self.y*sin(a)) for a in (0., 2*pi/3, 4*pi/3))


@dataclass(frozen=True, slots=True)
class TonePoint:
    id: str
    x: float
    y: float

    def __post_init__(self):
        if not self.id or not (0 <= self.x <= 1 and 0 <= self.y <= 1):
            raise EditConflict("curve", self.id)


@dataclass(frozen=True, slots=True)
class LutPreset:
    id: str
    title: str
    input_space: str
    output_space: str
    size: int
    dimension: int = 3
    version: int = 0

    def __post_init__(self):
        if (not self.id or not self.title or type(self.size) is not int or self.size < 2
                or self.dimension not in (1, 3) or not self.input_space or not self.output_space):
            raise EditConflict("lut", self.id)


@dataclass(frozen=True, slots=True, eq=False)
class ColorLut:
    """一维形状 [N,3]，三维形状 [蓝,绿,红,3]，各通道坐标取 [0,1]。"""

    preset: LutPreset
    values: object = field(repr=False)

    def __post_init__(self):
        a = np.asarray(self.values, np.float32)
        n, d = self.preset.size, self.preset.dimension
        if a.shape != (n,)*d+(3,) or not np.all(np.isfinite(a)):
            raise EditConflict("lut", self.preset.id)
        object.__setattr__(self, "values", np.frombuffer(a.tobytes(), np.float32).reshape(a.shape))

    def sample(self, rgb):
        xyz = np.clip(np.asarray(rgb, float), 0, 1)*(self.preset.size-1)
        if self.preset.dimension == 1:
            x = np.arange(self.preset.size)
            return np.stack([np.interp(xyz[..., i], x, self.values[:, i]) for i in range(3)], -1)
        base = np.minimum(xyz.astype(np.int32), self.preset.size-2)
        x, y, z = np.moveaxis(base, -1, 0)
        a, b, c = [v[..., None] for v in np.moveaxis(xyz-base, -1, 0)]

        def plane(k):
            def row(j):
                return self.values[k, j, x]*(1-a)+self.values[k, j, x+1]*a
            return row(y)*(1-b)+row(y+1)*b
        return plane(z)*(1-c)+plane(z+1)*c


@dataclass(frozen=True, slots=True)
class LutRequest:
    preset: LutPreset
    layer_id: str
    context: ColorContext
    revision: int
    id: str = field(default_factory=identity)


@dataclass(frozen=True, slots=True)
class GradeLayer:
    """单个色彩校正层。亮度曲线分段线性，域外保留端点的亮度增量。"""

    id: str
    label: str = ""
    enabled: bool = True
    mix: float = 1.
    exposure_ev: float = 0.
    contrast: float = 1.
    saturation: float = 1.
    wheels: tuple = (ColorWheel(),)*3
    points: tuple = (TonePoint("low", 0, 0), TonePoint("high", 1, 1))
    lut: ColorLut | None = None
    lut_id: str = ""
    lut_mix: float = 1.
    locked: bool = False

    def __post_init__(self):
        if (not self.id or not all(map(isfinite, (self.exposure_ev, self.contrast, self.saturation)))
                or self.contrast < 0 or self.saturation < 0 or not 0 <= self.lut_mix <= 1 or not 0 <= self.mix <= 1):
            raise EditConflict("grade", self.id)
        points = tuple(self.points)
        if (len(points) < 2 or points[0].x != 0 or points[-1].x != 1
                or len(set(p.id for p in points)) != len(points)):
            raise EditConflict("curve", self.id)
        for a, b in zip(points, points[1:]):
            if a.x >= b.x:
                raise EditConflict("curve", b.id)
        if len(self.wheels) != 3 or not all(isinstance(w, ColorWheel) for w in self.wheels):
            raise EditConflict("wheel", self.id)
        if self.lut:
            if self.lut_id and self.lut_id != self.lut.preset.id:
                raise EditConflict("lut", self.id)
            object.__setattr__(self, "lut_id", self.lut.preset.id)
        object.__setattr__(self, "wheels", tuple(self.wheels))
        object.__setattr__(self, "points", points)

    def point(self, point_id, x, y):
        index = next((i for i, p in enumerate(self.points) if p.id == point_id), None)
        if index is None:
            raise EditConflict("missing", point_id)
        if ((index > 0 and x <= self.points[index-1].x) or
                (index+1 < len(self.points) and x >= self.points[index+1].x) or
                (index in (0, len(self.points)-1) and x != self.points[index].x)):
            raise EditConflict("curve", point_id)
        pts = list(self.points)
        pts[index] = TonePoint(point_id, x, y)
        return replace(self, points=tuple(pts))

    def curve(self, x):
        p, q = zip(*((v.x, v.y) for v in self.points))
        return np.interp(x, p, q)+np.asarray(x)-np.clip(x, 0, 1)

    def wheel(self, index, wheel):
        wheels = list(self.wheels)
        wheels[index] = wheel
        return replace(self, wheels=tuple(wheels))

    def resource_ok(self, context):
        if not self.lut_id:
            return True
        return bool(self.lut and self.lut.preset.input_space == context.working_space
                    and self.lut.preset.output_space == context.working_space)

    def correct(self, rgb):
        """对线性浮点输入取值，不对最终通道削顶。"""
        before = np.asarray(rgb, dtype=float)
        if not self.enabled or self.mix == 0:
            return before
        v = (before*(2.**self.exposure_ev)-.18)*self.contrast+.18
        weights = np.asarray((.2126, .7152, .0722))
        luma = (v @ weights)[..., None]
        v = (v-luma)*self.saturation+luma
        t = np.clip(luma, 0, 1)
        for wheel, strength in zip(self.wheels, ((1-t)**2, 2*t*(1-t), t**2)):
            if wheel.amount or wheel.lift:
                v += strength*np.asarray(wheel.offsets())
        y = v @ weights
        v += (self.curve(y)-y)[..., None]
        if self.lut is not None:
            v += (self.lut.sample(v)-v)*self.lut_mix
        return before+(v-before)*self.mix


@dataclass(frozen=True, slots=True)
class GradeStack:
    layers: tuple[GradeLayer, ...] = ()
    version: int = 0

    def __post_init__(self):
        layers = tuple(self.layers)
        if type(self.version) is not int or self.version < 0 or len({g.id for g in layers}) != len(layers):
            raise EditConflict("grade")
        object.__setattr__(self, "layers", layers)

    def update(self, layer):
        old = next((g for g in self.layers if g.id == layer.id), None)
        if not old or old.locked:
            raise EditConflict("missing" if not old else "locked", layer.id)
        return replace(self, layers=tuple(layer if g.id == layer.id else g for g in self.layers))

    def unresolved(self, context):
        return tuple(g.id for g in self.layers if g.enabled and not g.resource_ok(context))

    def sample(self, rgb, *, bypass=False):
        value = np.asarray(rgb, dtype=float)
        if not bypass:
            for layer in self.layers:
                value = layer.correct(value)
        return value


def _output(linear, transfer):
    x = np.maximum(linear, 0.)
    if transfer == "srgb":
        return np.where(x <= .0031308, x*12.92, 1.055*x**(1/2.4)-.055)
    if transfer == "bt709":
        return np.where(x < .018, x*4.5, 1.099*x**.45-.099)
    return x


@dataclass(frozen=True, slots=True)
class GradePreview:
    stack: GradeStack
    context: ColorContext
    bypass: bool = False
    split: float = 0.

    @property
    def enabled(self):
        return self.context.supported and not self.stack.unresolved(self.context)

    def raster(self, image):
        """离屏或设备回退时的可核对参考路径，按行块限制中间数组。"""
        image = cpu_image(image)
        if image is None:
            raise ValueError("纹理没有可用于软件调色的备用画面")
        if isinstance(image, NV12):
            image = image.to_image()
        if not self.enabled:
            return image
        out = image.convertToFormat(QImage.Format_RGBA8888)
        h, w = out.height(), out.width()
        pixels = np.frombuffer(out.bits(), np.uint8).reshape(h, w, 4)
        c = self.context
        for row in range(0, h, 64):
            block = pixels[row:row+64, :, :3]
            src = linear_rgb(block/255, c.transfer)
            corrected = self.stack.sample(src, bypass=self.bypass)
            if self.split:
                end = int(self.split*w)
                corrected[:, :end] = src[:, :end]
            block[:] = np.rint(np.clip(_output(corrected, c.display_transfer), 0, 1)*255)
        return out
