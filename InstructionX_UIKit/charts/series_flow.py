# -*- coding: utf-8 -*-
"""有向流线与气象风羽。流线方向来自有序路径，风羽方向表示来向。"""

import math
import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QPainterPathStroker

from ..theme import T
from .extensions import Layer, builtin
from .field_data import Field, finite_array
from .intensity import Scale
from .primitives import ink, path_of, ellipse
from .series_field import _empty, _source, vector_entries, arrow, FieldLayer


def _check_points(count):
    from .core import _MAX_GEOMETRY_POINTS
    if count > _MAX_GEOMETRY_POINTS:
        raise ValueError("流线点数超出屏幕几何预算")


def integrate_flow(data, seeds, *, step, max_steps=256, reverse=False):
    """可选中点积分。步长为数据域弧长，绝对速度用于色标。数值结果可由宿主预先计算。"""
    f = data if isinstance(data, Field) else Field.read(data, 2)
    seeds = finite_array(seeds, "seeds", 2).astype(float)
    if (seeds.shape[1] != 2 or not math.isfinite(step) or step <= 0
            or not isinstance(max_steps, int) or not 1 <= max_steps <= 100000):
        raise ValueError("需要二维种子、正步长与有限步数")
    _check_points(len(seeds)*(max_steps+1))
    grid_basis = isinstance(data, dict) and data.get("basis") == "grid"

    def motion(points):
        v, valid, _ = f.sample(*points.T)
        if grid_basis:
            v = v @ f.direction.T
        speed = np.linalg.norm(v, axis=1)
        valid &= speed > np.finfo(float).eps
        delta = v * ((-step if reverse else step)/np.where(valid, speed, 1))[:, None]
        return delta, valid, speed

    paths = [[] for _ in seeds]
    ids = np.arange(len(seeds))
    p = seeds.copy()
    for n in range(max_steps+1):
        if not len(p):
            break
        delta, valid, speed = motion(p)
        for i in np.flatnonzero(valid):
            paths[ids[i]].append([*p[i], speed[i]])
        if n > 2:
            valid &= np.linalg.norm(p-seeds[ids], axis=1) > step*.8
        delta, half, _ = motion(p+delta*.5)
        keep = valid & half
        ids, p = ids[keep], (p+delta)[keep]
    return [dict(id=i, seed=seeds[i].tolist(), points=a[::-1] if reverse else a)
            for i, a in enumerate(paths) if len(a) > 1]


def _paths(data):
    if _empty(data):
        return
    if isinstance(data, dict):
        if "paths" not in data:
            raise ValueError("需要有向路径集合 paths")
        data = data["paths"]
    total = 0
    for i, item in enumerate(data):
        row = item if isinstance(item, dict) else {"points": item}
        a = finite_array(row.get("points", row.get("path")), f"data[{i}].points", 2, allow_missing=True)
        total += len(a)
        _check_points(total)
        if a.shape[1] not in (2, 3):
            raise ValueError(f"data[{i}] 需要 [x,y] 或 [x,y,speed]")
        speeds = row.get("speed", a[:, 2] if a.shape[1] == 3 else 1.)
        speed = np.broadcast_to(np.asarray(speeds, float), (len(a),))
        if np.any(speed < 0):
            raise ValueError("速度大小不能为负")
        seed = row.get("seed")
        if seed is not None and finite_array(seed, "seed", 1).shape != (2,):
            raise ValueError("seed 需要二维位置")
        yield i, row.get("id", i), seed, a[:, :2], speed


@builtin("streamline")
class Streamline(Layer):
    supports_scale = True

    @staticmethod
    def validate(opt, option):
        from .core import default_palette
        source = _source(opt, option["series"])
        if "fieldRef" in opt:
            if source.get("type") != "vectorField":
                raise ValueError("流线应引用规则 vectorField")
            if not _empty(source.get("data")):
                Field.read(source["data"], 2)
            if not _empty(opt.get("seeds")):
                a = finite_array(opt["seeds"], "seeds", 2)
                if a.shape[1] != 2:
                    raise ValueError("种子必须是二维位置")
            if not isinstance(opt.get("maxSteps", 256), int) or not 1 <= opt.get("maxSteps", 256) <= 100000:
                raise ValueError("maxSteps 超出范围")
            if not _empty(opt.get("seeds")):
                _check_points(len(a)*(opt.get("maxSteps",256)+1))
        else:
            list(_paths(opt.get("data")))
        for key in ("step", "arrowInterval", "arrowSize"):
            if key in opt and (not math.isfinite(opt[key]) or opt[key] <= 0):
                raise ValueError(f"{key} 必须为正数")
        Scale(opt, np.array([]), np.array([], bool), default_palette())

    @staticmethod
    def bounds(opt):
        result = []
        for _, _, _, points, _ in _paths(opt.get("data")):
            xy = points[np.all(np.isfinite(points), axis=1)]
            if len(xy):
                result.extend([xy.min(axis=0).tolist(), xy.max(axis=0).tolist()])
        return result

    def build(self, geom):
        source = _source(self.opt, self.chart._option["series"])
        data = source.get("data")
        self.paths, self.directions = [], []
        if _empty(data):
            return
        if "fieldRef" in self.opt:
            if _empty(self.opt.get("seeds")):
                return
            f = Field.read(data, 2)
            step = self.opt.get("step", min(np.diff(f.x).min(), np.diff(f.y).min())*.5)
            data = integrate_flow(data, self.opt["seeds"], step=step,
                                  max_steps=self.opt.get("maxSteps", 256))
        self.paths = list(_paths(data))
        if not self.paths:
            return
        speeds = np.concatenate([row[-1] for row in self.paths])
        scale = Scale(self.opt, speeds, np.isfinite(speeds), self.chart.palette(), getattr(self, "_domain", None))
        self._domain = scale.domain
        style = self.opt.get("lineStyle") or {}
        if (sum(len(path[3]) for path in self.paths)>=64 and style.get("width",1.75)>0
                and getattr(getattr(self.chart,"_viewport",None),"field_passes",None) is not None):
            from .flow_segments import draw
            draw(self,geom,scale)
            FieldLayer.color_bar(self,geom,scale)
            return
        size = self.opt.get("arrowSize", 5.)
        spacing = self.opt.get("arrowInterval", 96.)
        width = style.get("width", 1.75)
        stroker = QPainterPathStroker()
        stroker.setWidth(max(8., width))
        for i, identity, seed, xy, speed in self.paths:
            valid = np.isfinite(xy).all(axis=1) & np.isfinite(speed)
            steps = np.flatnonzero(np.diff(np.r_[False, valid, False]))
            for start, end in steps.reshape(-1, 2):
                points = [self._coord.map_point(x, y) for x, y in xy[start:end]]
                if len(points) < 2:
                    continue
                interval = min(spacing*.5, path_of(points).length()*.55)
                distance = 0.
                for j, (a, b) in enumerate(zip(points, points[1:]), start=start):
                    d = b-a
                    length = math.hypot(d.x(), d.y())
                    if length <= 1.e-9:
                        continue
                    color = scale.color((speed[j]+speed[j+1])*.5)
                    color = ink(style.get("color"), color, style.get("opacity", 1.))
                    geom.line([a, b], color, width)
                    if self.opt.get("showDirection", True):
                        while interval <= distance+length:
                            mid = a+d*((interval-distance)/length)
                            if geom.plot.contains(mid):
                                direction = d*(size/length)
                                arrow(geom, mid-direction*1.2, mid+direction, color, width, size)
                                self.directions.append((mid, direction))
                            interval += max(2., spacing)
                    distance += length
                    self.hit(stroker.createStroke(path_of([a, b])), i, float(speed[j]), (a+b)*.5,
                             segment=int(j), id=identity, color=color, seed=seed, point=xy[j].tolist(),
                             unit=self.opt.get("unit", ""))
            if seed is not None and self.opt.get("showSeed", True):
                geom.dot(self._coord.map_point(*seed), 3, self.color(), ink(T("color.bg.elevated")))
        FieldLayer.color_bar(self, geom, scale)

    def hit_test(self,pos):
        if hasattr(self._hits,"at") and self._geometry.plot.contains(pos):
            return self._hits.at(pos)
        return super().hit_test(pos)


def wind_code(speed):
    """按最接近的 5 节编码，返回旗、整羽、半羽个数。"""
    if not math.isfinite(speed) or speed < 0:
        raise ValueError("风速必须为非负有限值")
    flags, rest = divmod(int(math.floor(speed/5+.5)), 10)
    full, half = divmod(rest, 2)
    return flags, full, half


@builtin("windBarb")
class WindBarb(Layer):
    @staticmethod
    def validate(opt, option):
        if opt.get("unit", "kt") not in ("kt", "kn", "m/s", "km/h"):
            raise ValueError("风速单位不受支持")
        for key in ("density", "length", "width", "maxAge"):
            if key in opt and (not math.isfinite(opt[key]) or opt[key] <= 0):
                raise ValueError(f"{key} 必须为正")
        if "now" in opt and not math.isfinite(opt["now"]):
            raise ValueError("now 必须为有限值")
        entries = opt.get("data")
        if _empty(entries):
            return
        f, ids, values = vector_entries(entries)
        if f is not None:
            raise ValueError("风羽需要离散站点")
        seen = set()
        for i, row in enumerate(entries["stations"] if isinstance(entries, dict) else entries):
            if isinstance(row, dict):
                key = row.get("id", i)
                if key in seen or not math.isfinite(row.get("time", 0)):
                    raise ValueError("站点 ID 重复或时刻无效")
                seen.add(key)

    @staticmethod
    def bounds(opt):
        if _empty(opt.get("data")):
            return []
        _, _, a = vector_entries(opt["data"])
        return [a[:, :2].min(axis=0).tolist(), a[:, :2].max(axis=0).tolist()] if len(a) else []

    def build(self, geom):
        data = self.opt.get("data")
        if _empty(data):
            return
        _, ids, rows = vector_entries(data)
        original = data["stations"] if isinstance(data, dict) else data
        unit = self.opt.get("unit", "kt")
        factor = {"m/s": 3600./1852, "km/h": 1./1.852}.get(unit, 1.)
        length = self.opt.get("length", 26)
        width = self.opt.get("width", 1.6)
        spacing = self.opt.get("density", 0)
        occupied = set()
        for i, (x, y, u, v) in zip(ids, rows):
            point = self._coord.map_point(x, y)
            if not geom.plot.contains(point):
                continue
            cell = (int(point.x()/spacing), int(point.y()/spacing)) if spacing else int(i)
            if cell in occupied:
                continue
            occupied.add(cell)
            meta = original[i] if isinstance(original[i], dict) else {}
            speed = math.hypot(u, v)*factor
            flags, full, half = wind_code(speed)
            calm = not (flags or full or half)
            stamp = meta.get("time")
            stale = bool(stamp is not None and "now" in self.opt and
                         self.opt["now"]-stamp > self.opt.get("maxAge", math.inf))
            color = ink(T("color.text.secondary")) if stale else self.color()
            angle = math.atan2(-u, -v)
            direction = QPointF(math.sin(angle), -math.cos(angle))
            side = QPointF(-direction.y(), direction.x())
            hit = ellipse(point, 7)
            if calm:
                geom.dot(point, 4., None, color, width)
            else:
                end = point+direction*length
                geom.line([point, end], color, width)
                count = min(flags, 24)
                pitch = length/max(7., count*1.6+full+half+1)
                q = end
                for _ in range(count):
                    geom.shape(path_of([q, q+side*length*.39, q-direction*pitch*1.3], True), color)
                    q -= direction*pitch*1.6
                if not (flags or full):
                    q -= direction*pitch
                for n in range(full+half):
                    geom.line([q, q+(side+direction*.4)*(length*(.38 if n < full else .19))], color, width)
                    q -= direction*pitch
                stroker = QPainterPathStroker()
                stroker.setWidth(12)
                hit = hit.united(stroker.createStroke(path_of([point, end])))
            if stale:
                geom.line([point-QPointF(4, 4), point+QPointF(4, 4)], color, width)
            self.hit(hit, int(i), [float(u), float(v)], point, speedKnots=speed, color=color,
                     code=(flags, full, half), direction=None if calm else math.degrees(angle) % 360.,
                     calm=calm, stale=stale, id=meta.get("id", int(i)), time=stamp, unit=unit)
