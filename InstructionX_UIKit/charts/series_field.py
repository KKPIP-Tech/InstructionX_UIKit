# -*- coding: utf-8 -*-
"""同一坐标系中的物理场图层，共用坐标、探针、掩码和版本边界。"""

import numpy as np
from PySide6.QtCore import QPointF, QRectF

from ..theme import T
from .extensions import Layer, builtin
from .field_data import Field
from .intensity import Scale, image_of
from .primitives import ink


def _empty(data):
    return data is None or isinstance(data, (tuple, list, dict)) and not len(data)


def _axes(coord, pos):
    p = coord.plot
    return coord.invert_x(pos), coord.y_axis.invert(pos.y(), p.bottom(), p.top())


def _region(field, coord):
    (a, b), (c, d) = field.bounds()
    return QRectF(coord.map_point(a, d), coord.map_point(c, b)).normalized()


def _regular(axis):
    return np.allclose(np.diff(axis), (axis[-1] - axis[0]) / (len(axis) - 1))


def _source(item, series):
    target = item
    seen = set()
    while "fieldRef" in target:
        if not _empty(target.get("data")):
            raise ValueError("fieldRef 不能同时提供独立 data")
        name = target["fieldRef"]
        if not isinstance(name, str) or not name or name in seen:
            raise ValueError("fieldRef 无效或循环")
        seen.add(name)
        matches = [s for s in series if isinstance(s, dict) and s.get("name") == name]
        if len(matches) != 1:
            raise ValueError(f"fieldRef {name} 缺失或重名")
        target = matches[0]
    return target


class FieldLayer(Layer):
    components = 1

    @classmethod
    def read(cls, data):
        return None if _empty(data) else Field.read(data, cls.components)

    @classmethod
    def validate(cls, opt, option):
        src = _source(opt, option["series"])
        if "fieldRef" in opt:
            from .extensions import adapter
            if getattr(adapter(src), "components", None) != cls.components:
                raise ValueError("fieldRef 分量数不一致")
        if opt.get("interpolation", "bilinear") not in ("nearest", "bilinear"):
            raise ValueError("不支持的插值方式")
        field = cls.read(src.get("data"))
        if field is not None:
            val = field.values if cls.components == 1 else np.linalg.norm(field.values, axis=-1)
            from .core import default_palette
            Scale(opt, val, field.valid, default_palette())

    @classmethod
    def bounds(cls, opt):
        f = cls.read(opt.get("data"))
        return f.bounds() if f is not None else []

    def field(self):
        source = _source(self.opt, self.chart._option["series"])
        self._field = self.read(source.get("data"))
        self._source_index = self._series_index
        if self.opt.get("fieldRef"):
            self._source_index = next(i for i, s in enumerate(self.chart._option["series"]) if s is source)
        return self._field

    def scale(self, f, values=None):
        if values is None:
            values = f.values if self.components == 1 else np.linalg.norm(f.values, axis=-1)
        result = Scale(self.opt, values, f.valid, self.chart.palette(), getattr(self, "_domain", None))
        if np.any(f.valid):
            self._domain = result.domain
        return result

    def probe(self, x, y):
        if getattr(self, "_field", None) is None:
            return None
        info = self._field.probe(x, y, self.opt.get("interpolation", "bilinear"),
                                 renormalize=self.opt.get("renormalize", False))
        if info:
            key = self._source_index
            info.update(series=self.name, pos=self._coord.map_point(x, y),
                        fieldRevision=self.chart._frames.revisions.get(key, 0),
                        unit=self.opt.get("unit") or (self.opt.get("colorScale") or {}).get("unit")
                        or info["unit"])
        return info

    def hit_test(self, pos):
        if self._geometry.plot.contains(pos):
            return self.probe(*_axes(self._coord, pos))
        return None

    def color_bar(self, geom, scale):
        if not (self.opt.get("colorScale") or {}).get("show"):
            return
        bar = geom.plot.adjusted(geom.plot.width() - 20, 32, -10, -32)
        if bar.isEmpty():
            return
        ramp = scale.lut[::-1, None, :]
        geom.texture(bar, image_of(ramp), smooth=True)
        lo, hi = scale.domain
        for value, y in ((lo, bar.bottom() + 2), (hi, bar.top() - 22)):
            box = QRectF(bar.right() - 78, y, 78, 20)
            geom.box(box, ink(T("color.bg.elevated"), opacity=.86), radius=3)
            geom.label(box, f"{value:.4g} {scale.unit}".rstrip())


@builtin("scalarField")
class ScalarField(FieldLayer):
    """连续场或单元场，规则等距数据使用原始网格大小的颜色纹理。"""

    def build(self, geom):
        f = self.field()
        if f is not None:
            scale = self.scale(f)
            self.paint_field(geom, f, scale)
            self.color_bar(geom, scale)

    def paint_field(self, geom, f, scale):
        rect = _region(f, self._coord)
        smooth = self.opt.get("interpolation", "bilinear") == "bilinear"
        if (_regular(f.x) and _regular(f.y) and np.array_equal(f.direction, np.eye(2))
                and (not smooth or f.valid.all() and scale.mode == "linear")):
            pixels = scale.rgba(f.values, f.valid)
            if not f.center:
                dx = rect.width() / (len(f.x) - 1) / 2
                dy = rect.height() / (len(f.y) - 1) / 2
                rect.adjust(-dx, -dy, dx, dy)
            geom.texture(rect, image_of(pixels[::-1]), smooth=smooth)
            return
        # 非等距或有旋转时按真实像素逆映射。掩码随数值一同处理，不能跨洞着色。
        rect = rect.intersected(geom.plot)
        if rect.isEmpty():
            return
        ratio = self.chart.devicePixelRatioF()
        width, height = max(1, round(rect.width() * ratio)), max(1, round(rect.height() * ratio))
        rgba = np.empty((height, width, 4), np.uint8)
        x0, y0 = _axes(self._coord, rect.topLeft())
        x1, y1 = _axes(self._coord, rect.bottomRight())
        x = x0 + (np.arange(width) + .5) * (x1 - x0) / width
        for j in range(0, height, 128):
            y = y0 + (np.arange(j, min(j + 128, height)) + .5) * (y1 - y0) / height
            z, valid, _ = f.sample(x, y[:, None], "bilinear" if smooth else "nearest",
                                   renormalize=self.opt.get("renormalize", False))
            rgba[j:j+len(y)] = scale.rgba(z, valid)
        geom.texture(rect, image_of(rgba))
