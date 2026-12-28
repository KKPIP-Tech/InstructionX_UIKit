# -*- coding: utf-8 -*-
"""原生三维系列注册、不可变绘制批次与物理读数。"""

from dataclasses import dataclass, field
from functools import cached_property
from math import isfinite

import numpy as np

from ..core import default_palette
from ..field_data import finite_array
from ..frames import rows
from ..intensity import Scale
from ..primitives import ink

REGISTRY = {}


def series_type(*names):
    def add(function):
        for key in names:
            REGISTRY[key] = function
        return function
    return add


def check_triangles(option, count):
    """按当前系列实际准备的面数检查预算，先于三角形、法向和逐面属性分配。"""
    from ..frames import ordinal
    limit = ordinal(option.get("maxTriangles",4_000_000),"maxTriangles",1)
    if count > limit:
        raise ValueError(f"需要 {count} 个三角形，超过 maxTriangles={limit}")


def empty(data):
    return data is None or (hasattr(data, "__len__") and len(data) == 0)


def xyz(array, label="position"):
    a = finite_array(array, label, 2)
    if a.shape[1] != 3:
        raise ValueError(f"{label} 需要三列")
    return a.astype(np.float64, copy=False)


def colors_for(option, values, count, palette, index=0):
    color = option.get("color", (option.get("itemStyle") or {}).get("color"))
    opacity = float(option.get("opacity", 1.))
    if not isfinite(opacity) or not 0. <= opacity <= 1.:
        raise ValueError("opacity 需要在 0 至 1 之间")
    if values is None or color is not None and "colorScale" not in option:
        base = ink(color, palette[index % len(palette)], opacity)
        return np.broadcast_to(np.array(base.getRgbF(), np.float32), (count, 4)), None
    a = finite_array(values, "values", 1)
    if len(a) != count:
        raise ValueError("标量数量不符")
    valid = np.ones(count, dtype=bool)
    scale = Scale(option, a, valid, palette)
    return scale.rgba(a, valid).astype(np.float32) / 255., scale


@dataclass(slots=True)
class Batch:
    kind: str
    vertices: np.ndarray
    colors: np.ndarray
    ids: np.ndarray
    width: object = 1.
    values: object = None
    meta: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.kind not in ("point", "line", "triangle"):
            raise ValueError("未知三维图元")
        n = len(self.vertices)
        count = {"point": 1, "line": 2, "triangle": 3}[self.kind]
        if self.vertices.shape != (n, count, 3) or len(self.ids) != n:
            raise ValueError("图元顶点、索引数不一致")
        if not np.isfinite(self.vertices).all() or not np.isfinite(self.colors).all():
            raise ValueError("三维图元含无效坐标或颜色")
        if self.colors.shape not in ((n, 4), (n, count, 4)):
            raise ValueError("图元颜色数量不符")
        width = np.asarray(self.width)
        if not np.isfinite(width).all() or (width < 0).any():
            raise ValueError("图元尺寸必须非负且有限")

    def extent(self):
        if not len(self.vertices):
            return None
        vertices = self.vertices.reshape(-1, 3)
        return np.asarray((vertices.min(axis=0), vertices.max(axis=0)))


class GridEdges:
    """曲面网格线与面共用顶点。仅在软件绘制和命中时按边取点。"""

    kind = "line"

    def __init__(self, points, pairs, rgba, width, scalars, meta, used):
        self.used = used
        if not np.isfinite(width) or width < 0:
            raise ValueError("图元尺寸必须非负且有限")
        self.points = points
        self.pairs = pairs
        self.rgba = tuple(rgba)
        self.width = width
        self.scalars = scalars
        self.meta = meta
        self.ids = np.arange(len(pairs))

    @cached_property
    def vertices(self):
        return self.points[self.pairs]

    @cached_property
    def values(self):
        return self.scalars[self.pairs]

    @cached_property
    def colors(self):
        return np.broadcast_to(np.array(self.rgba), (len(self.ids),4))

    @cached_property
    def _bounds(self):
        points = self.points if self.used is None else self.points[self.used]
        return np.array([[c.min() for c in points.T],[c.max() for c in points.T]])

    def extent(self):
        return self._bounds


class IndexedFaces:
    """光滑曲面共享节点流。仅软件导出或按面查询时展开，随这一批图元释放。"""

    kind = "triangle"
    width = 1.

    def __init__(self, points, rgba, scalars, indices, ids, meta):
        if (points.shape != (len(rgba), 3) or rgba.shape != (len(points), 4)
                or len(scalars) != len(points) or indices.shape != (len(ids), 3)):
            raise ValueError("曲面坐标、着色与面索引数量不符")
        if not np.isfinite(points).all() or not np.isfinite(rgba).all():
            raise ValueError("曲面坐标或颜色无效")
        self.points = points
        self.rgba = rgba
        self.scalars = scalars
        self.indices = indices
        self.ids = ids
        self.meta = meta

    @cached_property
    def vertices(self):
        return self.points[self.indices]

    @cached_property
    def colors(self):
        return self.rgba[self.indices]

    @cached_property
    def values(self):
        return self.scalars[self.indices]

    @cached_property
    def _bounds(self):
        used = np.zeros(len(self.points), bool)
        used[self.indices] = True
        points = self.points if used.all() else self.points[used]
        return np.array([[c.min() for c in points.T], [c.max() for c in points.T]])

    def extent(self):
        return self._bounds


@dataclass(slots=True)
class Object3D:
    index: int
    name: str
    kind: str
    batches: list = field(default_factory=list)
    scale: object = None
    meta: dict = field(default_factory=dict)

    def bounds(self):
        if "bounds" in self.meta:
            return self.meta["bounds"]
        return union(b.extent() for b in self.batches)


def union(boxes):
    keep = [box for box in boxes if box is not None]
    if not keep:
        return None
    return np.asarray((np.min(np.asarray(keep)[:, 0], axis=0), np.max(np.asarray(keep)[:, 1], axis=0)))


def point_ids(row_ids, n):
    """保留整型精度和混合类型编号。单调递增或递减的数值列无需构建哈希表。"""
    if row_ids is None:
        return np.arange(n)
    numeric = isinstance(row_ids, np.ndarray) and row_ids.dtype.kind in "iuf"
    ids = np.asarray(row_ids) if numeric else np.asarray(row_ids, dtype=object)
    if ids.shape != (n,):
        raise ValueError("点 ID 必须唯一且与位置一一对应")
    if numeric:
        if ids.dtype.kind == "f" and not np.isfinite(ids).all():
            raise ValueError("点 ID 需要有效的标识")
        if np.all(ids[1:] > ids[:-1]) or np.all(ids[1:] < ids[:-1]):
            return ids
        distinct = len(np.unique(ids))
    else:
        if any(k is None or (isinstance(k,(float,np.floating)) and not np.isfinite(k)) for k in ids):
            raise ValueError("点 ID 需要有效的标识")
        distinct = len(set(ids.tolist()))
    if distinct != n:
        raise ValueError("点 ID 必须唯一且与位置一一对应")
    return ids


def positions(data, *, line=False):
    source = data if isinstance(data, dict) else {}
    a = source.get("vertices", source.get("points", data))
    row_ids = source.get("ids")
    if row_ids is not None and len(row_ids)!=len(a):
        raise ValueError("点 ID 必须与位置一一对应")
    fields = None
    if not isinstance(a, np.ndarray) and any(isinstance(x, dict) or x is None for x in rows(a)):
        parts, row_ids = [], []
        for i, p in enumerate(a):
            if isinstance(p, dict):
                row_ids.append(p.get("id", i))
                parts.append(p.get("value", p.get("position", [p.get(k) for k in "xyz"])))
            else:
                row_ids.append(i)
                parts.append(p)
        n = next((len(row) for row in parts if row is not None), 3)
        a = [row if row is not None else [np.nan]*n for row in parts]
        if source.get("ids") is not None:
            row_ids = source["ids"]
    a = finite_array(a, "vertices", 2, allow_missing=True).astype(np.float64, copy=False)
    n = len(a)
    if not 3 <= a.shape[1] <= (4 if line else 6):
        raise ValueError("轨迹需要 xyz 或 txyz，散点需要 xyz 和可选标量、直径、编号")
    if line and a.shape[1] == 4:
        values, fields = a[:, 1:], a[:, 0]
    else:
        values = a[:, :3]
        if a.shape[1] >= 4:
            fields = a[:, 3]
        if a.shape[1] >= 6 and row_ids is None:
            row_ids = a[:, 5]
    if "values" in source:
        fields = finite_array(source["values"], "values", 1, allow_missing=True)
        if len(fields) != n:
            raise ValueError("values 长度不符")
    ids = point_ids(row_ids, n)
    valid = np.isfinite(values[:,0]) & np.isfinite(values[:,1]) & np.isfinite(values[:,2])
    if fields is not None:
        valid &= np.isfinite(fields)
    size = source.get("sizes", a[:, 4] if a.shape[1] >= 5 else None)
    return values, fields, ids, valid, size


@series_type("scatter3D")
def scatter(obj, opt, data, palette):
    vertices, values, ids, valid, sizes = positions(data)
    source = data if isinstance(data,dict) else {}
    rows = source.get("vertices",source.get("points",data))
    first = rows[0] if len(rows) else None
    explicit = source.get("ids") is not None
    if not explicit and isinstance(first,dict):
        explicit = all(isinstance(row,dict) and "id" in row for row in rows)
    elif not explicit and isinstance(first,(list,tuple,np.ndarray)):
        explicit = len(first)>=6
    obj.meta["stableIds"] = explicit
    if not valid.any():
        return
    symbol = opt.get("symbol", "sphere" if opt.get("sphere", True) else "circle")
    if symbol not in ("sphere","circle","square","diamond"):
        raise ValueError("symbol 需要 sphere、circle、square 或 diamond")
    size = opt.get("symbolSize", 7.) if sizes is None else sizes
    keep = slice(None) if valid.all() else valid
    size = np.broadcast_to(np.asarray(size, dtype=float), (len(ids),))[keep]
    if values is not None:
        values = values[keep]
    if opt.get("sizeMapping") == "area":
        weights = values if sizes is None else size
        if weights is None or (weights < 0).any():
            raise ValueError("面积映射需要非负数量")
        lo, hi = opt.get("sizeRange", (0., float(np.max(weights)) or 1.))
        low, high = opt.get("minSize", 0.), opt.get("maxSize", 40.)
        if not np.isfinite([lo, hi, low, high]).all() or not (0 <= lo < hi and 0 <= low <= high):
            raise ValueError("面积或直径范围无效")
        part = np.clip((weights-lo)/(hi-lo), 0., 1.)
        size = np.sqrt(low**2+part*(high**2-low**2))
        obj.meta["sizeRange"] = (lo, hi)
        obj.meta["areaLegend"] = dict(range=tuple(map(float,(lo,hi))),
                                      diameters=tuple(map(float,(low,high))),symbol=symbol,
                                      unit=str(opt.get("sizeUnit","")))
        obj.meta["legend"] = f"○ {lo:g} – {hi:g} {opt.get('sizeUnit', '')}".strip()
    colors, obj.scale = colors_for(opt, values, int(valid.sum()), palette, obj.index)
    meta = {"rows": np.flatnonzero(valid), "sphere": symbol=="sphere", "symbol": symbol}
    label = opt.get("label")
    if isinstance(label,dict) and label.get("show"):
        limit = label.get("maxCount",32)
        if type(limit) is not int or not 0<=limit<=1024:
            raise ValueError("label.maxCount 需要 0 至 1024 的整数")
        text = source.get("labels",ids)
        if len(text)!=len(ids):
            raise ValueError("labels 应逐点提供")
        chosen = np.flatnonzero((size>0) & (colors[:,3]>0))[:limit]
        obj.meta["labels"] = [(vertices[i],str(text[i])) for i in meta["rows"][chosen] if text[i] is not None]
        obj.meta["labelRadii"] = [size[j]*.5 for j in chosen if text[meta["rows"][j]] is not None]
    obj.batches.append(Batch("point", vertices[keep, None], colors, ids[keep], size, values, meta))


@series_type("line3D")
def line(obj, opt, data, palette):
    if opt.get("mode") in ("ribbon", "waterfall"):
        from .paths import ribbon, waterfall
        return (ribbon if opt["mode"] == "ribbon" else waterfall)(obj, opt, data, palette)
    vertices, values, ids, valid, _ = positions(data, line=True)
    parts = data.get("offsets", ()) if isinstance(data, dict) else opt.get("offsets", ())
    offsets = list(parts)
    if (any(not isinstance(k, (int, np.integer)) or not 0 <= k <= len(vertices) for k in offsets)
            or any(a >= b for a, b in zip(offsets, offsets[1:]))):
        raise ValueError("offsets 必须在范围内严格递增")
    keep = valid[1:] & valid[:-1]
    for k in offsets:
        if 0 < k < len(vertices):
            keep[k-1] = False
    from .trajectory import timeline
    cursor = timeline(obj,opt,values,valid,keep,vertices,ids)
    index = np.flatnonzero(keep)
    distance = np.linalg.norm(vertices[index + 1] - vertices[index], axis=1)
    obj.meta.update(length=float(distance.sum()), segments=distance)
    tail = opt.get("tail", len(index))
    if not isinstance(tail,(int,np.integer)) or tail < 0:
        raise ValueError("tail 需要非负整数")
    index = index[-tail:] if tail else index[:0]
    if not valid.any():
        return
    colors, obj.scale = colors_for(opt, values[valid] if values is not None else None,
                                  int(valid.sum()), palette, obj.index)
    full = np.zeros((len(valid), 4), np.float32)
    full[valid] = colors
    if len(index):
        style = opt.get("lineStyle") or {}
        pairs = np.stack([index, index+1], axis=1)
        obj.batches.append(Batch("line", vertices[pairs], full[pairs], ids[index],
                                 style.get("width", opt.get("width", 2.5)),
                                 values[pairs] if values is not None else None,
                                 {"rows": index, "pattern": style.get("type", "solid")}))
    if opt.get("showSymbol", False) or valid.sum() == 1:
        displayed = valid
        if "tail" in opt and valid.sum()>1:
            displayed = np.zeros_like(valid)
            displayed[index] = displayed[index+1] = True
        samples = np.flatnonzero(displayed)[::max(1, int(opt.get("symbolInterval", 1)))]
        obj.batches.append(Batch("point", vertices[samples, None], full[samples], ids[samples],
                                 opt.get("symbolSize", 6.), None if values is None else values[samples],
                                 {"rows": samples}))
    if cursor is not None:
        obj.batches.append(cursor)


def build_object(index, option, palette, data=None, *, previous=None, volume=None, prepared=None):
    kind = option.get("type")
    if kind not in REGISTRY:
        raise ValueError(f"series[{index}] 未登记的三维系列 {kind}")
    obj = Object3D(index, str(option.get("name") or f"series{index}"), kind)
    if data is None:
        data = option.get("data")
    if not empty(data):
        if volume is not None:
            obj.meta['volume'] = volume
        if prepared is not None:
            obj.meta["_prepared"] = prepared
        if previous is not None and previous.kind == kind == "surface3D":
            obj.meta["_gridLayout"] = previous.meta.get("_gridLayout")
        if previous is not None and previous.kind == kind == "mesh3D":
            obj.meta["_topology"] = previous.meta.get("_topology")
            obj.meta["_heightGrid"] = previous.meta.get("_heightGrid")
        if previous is not None and previous.kind == kind and kind == "tensor3D":
            obj.meta["_axes"] = previous.meta.get("axes")
        if previous is not None and previous.kind == kind and kind in ("isosurface3D", "voxel3D", "volume3D"):
            obj.meta["_previous"] = previous.meta
        try:
            REGISTRY[kind](obj, option, data, palette)
        except (ValueError, TypeError, IndexError, KeyError, OverflowError) as exc:
            raise ValueError(f"series[{index}].{kind} {exc}") from exc
    return obj
