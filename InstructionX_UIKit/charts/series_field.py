# -*- coding: utf-8 -*-
"""同一坐标系中的物理场图层，共用坐标、探针、掩码和版本边界。"""

import numpy as np
from PySide6.QtCore import QPointF, QRectF

from ..theme import T
from .extensions import Layer, builtin
from .field_data import Field
from .intensity import Scale, image_of
from .primitives import ink, path_of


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
            overlay = getattr(self.chart, "_section_overlay", None)
            if callable(overlay):
                overlay(self, geom)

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


def vector_entries(data):
    """返回原始站点 ID、坐标和分量。离散站点没有隐式空间插值。"""
    if isinstance(data, dict) and "stations" in data:
        data = data["stations"]
    if isinstance(data, dict) or isinstance(data, np.ndarray) and data.ndim == 3:
        f = Field.read(data, 2)
        j, i = np.nonzero(f.valid)
        x, y = f.world(f.x[i], f.y[j])
        u, v = f.values[j, i].T
        if isinstance(data, dict) and data.get("basis", "world") == "grid":
            u, v = f.direction @ np.vstack((u, v))
        a, b = f.source(i, j)
        return f, np.asarray(b * len(f.x) + a), np.stack((x, y, u, v), axis=1)
    entries = []
    for idx, row in enumerate(data):
        if isinstance(row, dict):
            row = row.get("value", [row.get(k) for k in ("x", "y", "u", "v")])
        if not isinstance(row, (list, tuple, np.ndarray)) or len(row) != 4:
            raise ValueError(f"data[{idx}] 需要 [x, y, u, v]")
        entries.append(row)
    values = np.asarray(entries, dtype=float).reshape(-1, 4)
    valid = np.all(np.isfinite(values), axis=1)
    return None, np.flatnonzero(valid), values[valid]


def arrow(geom, base, tip, color, width=1.5, head=5.0):
    from .primitives import path_of
    delta = tip - base
    length = np.hypot(delta.x(), delta.y())
    if length < 1.e-6:
        return
    direction = delta / length
    head = min(head, length * .48)
    normal = QPointF(-direction.y(), direction.x()) * head * .5
    neck = tip - direction * head
    geom.line([base, neck], color, width)
    geom.shape(path_of([neck + normal, tip, neck - normal], True), color)


@builtin("vectorField")
class VectorField(FieldLayer):
    """按屏幕格保留最大模长，方向使用横纵坐标导数，箭头保持物理方向。"""

    components = 2

    @classmethod
    def validate(cls, opt, option):
        source = _source(opt, option["series"])
        if not _empty(source.get("data")):
            if "lic" in opt:
                from .lic import validate
                validate(source["data"], opt)
            f, ids, data = vector_entries(source["data"])
            if len(data):
                from .core import default_palette
                Scale(opt, np.hypot(data[:, 2], data[:, 3]), np.ones(len(ids), bool), default_palette())
        for name in ("density", "length", "width"):
            if name in opt and (not np.isfinite(opt[name]) or opt[name] <= 0):
                raise ValueError(f"{name} 需要有限正数")

    @classmethod
    def bounds(cls, opt):
        if _empty(opt.get("data")):
            return []
        field, _, data = vector_entries(opt["data"])
        if field is not None:
            return field.bounds()
        return [data[:, :2].min(axis=0).tolist(), data[:, :2].max(axis=0).tolist()] if len(data) else []

    def build(self, geom):
        source = _source(self.opt, self.chart._option["series"])
        self._field = None
        self._entries = []
        self._arrows = []
        if _empty(source.get("data")):
            return
        self._source_index = self._series_index
        if "fieldRef" in self.opt:
            self._source_index = next(i for i, s in enumerate(self.chart._option["series"]) if s is source)
        self._field, ids, values = vector_entries(source["data"])
        self._basis = source["data"].get("basis") if isinstance(source["data"], dict) else None
        if not len(values):
            return
        p = geom.plot
        x, y, u, v = values.T
        speed = np.hypot(u, v)
        xp, yp = self._coord.x_axis, self._coord.y_axis
        sx = p.width() / (xp.vmax - xp.vmin or 1.)
        sy = -p.height() / (yp.vmax - yp.vmin or 1.)
        px, py = p.left() + (x-xp.vmin)*sx, p.bottom() + (y-yp.vmin)*sy
        on = (px >= p.left()) & (px <= p.right()) & (py >= p.top()) & (py <= p.bottom())
        density = float(self.opt.get("density", 30))
        length = float(self.opt.get("length", .8*density))
        if self._field is None and len(ids) <= p.width()*p.height()/density**2:
            chosen = np.flatnonzero(on)
        else:
            cells = np.floor((px-p.left()) / density) + (int(p.width()/density)+1)*np.floor(
                (py-p.top())/density)
            candidates = np.flatnonzero(on)
            order = candidates[np.lexsort((ids[candidates], -speed[candidates], cells[candidates]))]
            chosen = order[np.r_[True, np.diff(cells[order]) != 0]] if len(order) else []
        self._entries = ids, values, px, py
        scale = Scale(self.opt, speed, np.ones(len(speed), bool), self.chart.palette(),
                      getattr(self, "_domain", None))
        self._domain = scale.domain
        if "lic" in self.opt:
            from .lic import paint
            paint(self, geom, source["data"], scale)
            if not self.opt["lic"].get("arrows", True):
                chosen = []
        for idx in chosen:
            center = QPointF(float(px[idx]), float(py[idx]))
            color = scale.color(speed[idx]) if self.opt.get("colorBy", "magnitude") == "magnitude" else self.color()
            dx, dy = sx*u[idx], sy*v[idx]
            step = np.hypot(dx, dy)
            if step <= np.finfo(float).eps:
                if self.opt.get("showZero", True):
                    geom.dot(center, 2., color)
                continue
            fraction = 1. if self.opt.get("equalLength", False) else min(
                1., speed[idx]/max(np.finfo(float).eps, scale.domain[1]))
            delta = QPointF(dx, dy) * (fraction*length / step)
            self._arrows.append((int(ids[idx]), center, delta))
            if self.opt.get("showHead", True):
                arrow(geom, center - delta*.5, center + delta*.5, color, self.opt.get("width", 1.5))
            else:
                geom.line([center-delta*.5, center+delta*.5], color, self.opt.get("width", 1.5))
        self.color_bar(geom, scale)

    def probe(self, x, y):
        if self._field is not None:
            info = super().probe(x, y)
            if info and self._basis == "grid":
                info["value"] = (self._field.direction @ info["value"]).tolist()
            return info
        if not self._entries:
            return None
        ids, values, px, py = self._entries
        point = self._coord.map_point(x, y)
        d = np.hypot(px - point.x(), py - point.y())
        i = d.argmin()
        if d[i] > float(self.opt.get("hitRadius", self.opt.get("length", 16))):
            return None
        return dict(dataIndex=int(ids[i]), series=self.name, x=values[i, 0], y=values[i, 1],
                    value=values[i, 2:].tolist(), pos=QPointF(px[i], py[i]), unit=self.opt.get("unit", ""))


@builtin("contour")
class Contour(ScalarField):
    """等值线或填色等值区。填色和轮廓始终用同一组阈值。"""

    @classmethod
    def validate(cls, opt, option):
        from .field_data import ordered
        levels = ordered(opt.get("levels", []), "levels")
        if not len(levels):
            raise ValueError("需要非空 levels")
        if opt.get("focusLevel") is not None and opt["focusLevel"] not in levels:
            raise ValueError("focusLevel 不在 levels 中")
        if not np.array_equal((opt.get("colorScale") or {}).get("levels", levels), levels):
            raise ValueError("填色与等值线必须使用相同的 levels")
        if not isinstance(opt.get("majorEvery", 2), int) or opt.get("majorEvery", 2) < 1:
            raise ValueError("majorEvery 必须为正整数")
        super().validate(opt, option)

    def build(self, geom):
        from .isolines import Contours
        f = self.field()
        self.paths, self.labels = {}, []
        if f is None:
            self._contours = None
            return
        levels = self.opt["levels"]
        if not getattr(self, "_contours", None):
            self._contours = Contours()
        self.paths = self._contours.extract(f, levels)
        filled = self.opt.get("filled", False)
        if filled:
            spec = dict(self.opt, colorScale={**(self.opt.get("colorScale") or {}), "type": "piecewise"})
            scale = Scale(spec, f.values, f.valid, self.chart.palette(), getattr(self, "_domain", None))
            self._domain = scale.domain
            self.paint_field(geom, f, scale)
        else:
            scale = self.scale(f)
        self.color_bar(geom, scale)
        if not self.opt.get("showLines", True):
            return
        focus = self.opt.get("focusLevel")
        label = self.opt.get("label") or {}
        every = self.opt.get("majorEvery", 2)
        for i, (level, lines) in enumerate(self.paths.items()):
            major = i % every == 0 or level == focus
            style = {"width": 1.8 if major else 1., **(self.opt.get("lineStyle") or {})}
            if major:
                style.update(self.opt.get("majorLineStyle") or {})
            if focus is not None and level != focus:
                style["opacity"] = style.get("opacity", 1.)*.25
            color = ink(T("color.text.primary"), opacity=.64) if filled else scale.color(level)
            for path in lines:
                points = [self._coord.map_point(x, y) for x, y in path]
                geom.polyline(points, style, color)
                if (not major or not label.get("show", True)
                        or (focus is not None and focus != level)):
                    continue
                text = f"{level:.5g}"
                formatter = label.get("formatter")
                if callable(formatter):
                    text = str(formatter(level))
                w = max(len(text)*8+12, 32)
                if path_of(points).length() <= w*1.4:
                    continue
                for part in (.52, .25, .76, .1):
                    point = points[int(part*len(points))]
                    rect = QRectF(point.x()-w/2, point.y()-9, w, 18)
                    if (geom.plot.contains(rect) and not any(
                            r.adjusted(-8, -4, 8, 4).intersects(rect) for r, _ in self.labels)):
                        self.labels.append((rect, text))
                        break
        for rect, text in self.labels:
            geom.box(rect, ink(T("color.bg.elevated"), opacity=.92), radius=4)
            geom.label(rect, text, ink(label.get("color")))

    def probe(self, x, y):
        result = super().probe(x, y)
        if result:
            levels = np.asarray(self.opt["levels"])
            value = result["value"]
            result["level"] = float(levels[np.argmin(np.abs(levels-value))])
            result["band"] = int(np.searchsorted(levels, value, side="right"))
        return result


@builtin("meshField")
class MeshField(Layer):
    """非结构三角网格。屏幕像素和探针使用同一重心权重。"""

    @staticmethod
    def validate(opt, option):
        from .triangles import Triangles
        if not _empty(opt.get("data")):
            from .core import default_palette
            mesh = Triangles.read(opt["data"])
            Scale(opt, mesh.values, mesh.valid, default_palette())

    @staticmethod
    def bounds(opt):
        from .triangles import Triangles
        if _empty(opt.get("data")):
            return []
        points = Triangles.read(opt["data"]).points
        return [points.min(axis=0).tolist(), points.max(axis=0).tolist()] if len(points) else []

    def build(self, geom):
        from .triangles import Triangles, MeshIndex, barycentric
        from .intensity import image_of
        self._mesh = None
        if _empty(self.opt.get("data")):
            self._index = None
            return
        m = Triangles.read(self.opt["data"])
        if not len(m.faces):
            self._index = None
            return
        self._mesh = m
        self._active = m.active()
        if not getattr(self, "_index", None) or not self._index.matches(m):
            self._index = MeshIndex(m)
        scale = Scale(self.opt, m.values, m.valid, self.chart.palette(), getattr(self, "_domain", None))
        self._domain = scale.domain
        p, ratio = geom.plot, self.chart.devicePixelRatioF()
        w, h = max(1, round(p.width()*ratio)), max(1, round(p.height()*ratio))
        rgba = np.zeros((h, w, 4), np.uint8)
        points = [self._coord.map_point(x, y) for x, y in m.points]
        pixels = np.array([[(pt.x()-p.left())*w/p.width(), (pt.y()-p.top())*h/p.height()]
                           for pt in points])
        invalid = ink(self.opt.get("invalidColor"), T("color.border")).getRgb()
        for i, tri in enumerate(pixels[m.faces]):
            x, y = np.maximum(0, np.floor(tri.min(axis=0))).astype(int)
            r, b = np.minimum([w, h], np.ceil(tri.max(axis=0))).astype(int)
            if r <= x or b <= y:
                continue
            for top in range(y, b, 128):
                stop = min(top+128, b)
                weights = barycentric(tri, np.arange(x, r)+.5, np.arange(top, stop)[:, None]+.5)
                inside = weights.min(axis=-1) >= -1.e-10
                if self._active[i]:
                    z = m.value(i, weights[inside])
                    color = scale.color(z).getRgb() if m.cells else scale.rgba(z, True)
                else:
                    color = invalid
                rgba[top:stop, x:r][inside] = color
        geom.texture(p, image_of(rgba))
        if self.opt.get("showEdges", True):
            style = {"width": .8, "opacity": .75, **(self.opt.get("lineStyle") or {})}
            for a, b, c in m.faces:
                geom.polyline([points[a], points[b], points[c], points[a]], style, ink(T("color.bg.elevated")))
        FieldLayer.color_bar(self, geom, scale)

    def probe(self, x, y):
        m = getattr(self, "_mesh", None)
        if m is None or not np.isfinite([x, y]).all():
            return None
        found = self._index.pick(x, y)
        if found is None:
            return None
        i, weights = found
        return dict(series=self.name, pos=self._coord.map_point(x, y), dataIndex=i, faceIndex=i,
                    vertices=m.faces[i].tolist(), barycentric=weights.tolist(), x=x, y=y,
                    location="cell" if m.cells else "node", valid=bool(self._active[i]),
                    value=float(m.value(i, weights)) if self._active[i] else None,
                    unit=self.opt.get("unit", self.opt["data"].get("unit", "")))

    def hit_test(self, pos):
        if self._geometry.plot.contains(pos):
            return self.probe(*_axes(self._coord, pos))
        return None


def validate_alignment(series, adapter):
    """只检查显式同域的源。既有独立系列可以使用不同采样网格。"""
    groups = {}
    for opt in series:
        cls = adapter(opt) if isinstance(opt, dict) else None
        if cls not in (ScalarField, VectorField) or not opt.get("alignedField"):
            continue
        key = opt.get("frameGroup")
        if not isinstance(key, str) or not key:
            raise ValueError("共用网格需要非空 frameGroup")
        source = opt.get("data")
        f = None if _empty(source) else Field.read(source, cls.components)
        stamp = source.get("timestamp_ns") if isinstance(source, dict) else None
        if key in groups:
            g, prev = groups[key]
            if (stamp != prev or (g is None) != (f is None)
                    or f is not None and (g.center != f.center or not np.array_equal(g.origin, f.origin) or
                    not all(np.array_equal(a, b) for a, b in (
                        (f.x, g.x), (f.y, g.y), (f.direction, g.direction))))):
                raise ValueError(f"frameGroup {key} 的时刻、位置或网格不一致")
        groups[key] = f, stamp
