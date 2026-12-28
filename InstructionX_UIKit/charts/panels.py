# -*- coding: utf-8 -*-
"""单控件中的直角面板与左右纵轴。外部选项保持字典或列表原形。"""

from dataclasses import dataclass
from math import isfinite
from numbers import Integral

from PySide6.QtCore import QLineF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPen

from ..theme import T
from .axes import GridCoord, _margin_px, _parse_margin
from .scales import label


def indexed(option):
    return any(isinstance(option.get(k), (list, tuple)) for k in ("grid", "xAxis", "yAxis"))


def _entries(option, key):
    value = option.get(key)
    if value is None:
        return [{}]
    items = list(value) if isinstance(value, (list, tuple)) else [value]
    if not items or any(not isinstance(row, dict) for row in items):
        raise ValueError(f"{key} 需要非空坐标配置列表")
    return items


def _index(value, size, path):
    if not isinstance(value, Integral) or isinstance(value, bool) or not 0 <= value < size:
        raise ValueError(f"{path} 索引 {value!r} 越界")
    return int(value)


@dataclass(frozen=True)
class Pair:
    panel: int
    x: int
    y: int


class Panels:
    """一个面板使用一条横轴，多个面板可共用横轴。每条纵轴独立求量程。"""

    def __init__(self, option):
        self.option = option
        self.grids = _entries(option, "grid")
        self.xs = _entries(option, "xAxis")
        self.ys = _entries(option, "yAxis")
        self.coords = {}
        self.pairs = {}
        self.sides = {}
        self.count = len(self.grids)
        for i, grid in enumerate(self.grids):
            for name in ("top", "height", "bottom", "left", "right"):
                if name in grid:
                    value = _parse_margin(grid[name], None)[1]
                    if value is None or not isfinite(value) or value < 0 or name=="height" and not value:
                        raise ValueError(f"grid[{i}].{name} 尺寸无效")
        for axis, rows in (("xAxis", self.xs), ("yAxis", self.ys)):
            for i, row in enumerate(rows):
                if "gridIndex" in row:
                    _index(row["gridIndex"], self.count, f"{axis}[{i}].gridIndex")
        for i, item in enumerate(option.get("series") or ()):
            if not self.belongs(item):
                continue
            pair = self.resolve(item, f"series[{i}].")
            bucket = self.pairs.setdefault(pair.panel, [])
            if pair not in bucket:
                bucket.append(pair)
        for g in range(self.count):
            bucket = self.pairs.setdefault(g, [])
            if not bucket:
                bucket.append(self.resolve(dict(gridIndex=g), f"grid[{g}]."))
            if len({p.x for p in bucket}) != 1:
                raise ValueError(f"grid[{g}] 的各系列需要同一横轴")
            if len(bucket) > 2:
                raise ValueError(f"grid[{g}] 最多两条纵轴")
            bucket.sort(key=lambda p: (self.ys[p.y].get("position") == "right", p.y))
            if len(bucket)==2:
                if any(self.ys[p.y].get("type")=="category" for p in bucket):
                    raise ValueError(f"grid[{g}] 双纵轴不支持横向类目")
                if (self.ys[bucket[0].y].get("position")=="right"
                        or self.ys[bucket[1].y].get("position")=="left"):
                    raise ValueError(f"grid[{g}] 双纵轴位置冲突")
            for n, pair in enumerate(bucket):
                self.sides[pair] = n == 1
        zoom = option.get("dataZoom")
        specs = zoom if isinstance(zoom, list) else [zoom]
        for spec in specs:
            if isinstance(spec, dict) and "xAxisIndex" in spec:
                raw = spec["xAxisIndex"]
                for index in raw if isinstance(raw, (list, tuple)) else (raw,):
                    _index(index, len(self.xs), "dataZoom.xAxisIndex")

    @staticmethod
    def belongs(item):
        return isinstance(item, dict) and item.get("coordinateSystem") in (None, "grid", "cartesian2d")

    def resolve(self, item, prefix=""):
        indices = {}
        grid = item.get("gridIndex")
        for key, rows in (("xAxisIndex", self.xs), ("yAxisIndex", self.ys)):
            if key in item:
                idx = _index(item[key], len(rows), prefix+key)
                indices[key] = idx
                owner = rows[idx].get("gridIndex")
                if grid is not None and owner is not None and grid != owner:
                    raise ValueError(f"{prefix}{key} 指向另一面板")
                if owner is not None:
                    grid = owner
        panel = _index(0 if grid is None else grid, self.count, prefix+"gridIndex")
        for key, rows in (("xAxisIndex", self.xs), ("yAxisIndex", self.ys)):
            if key not in indices:
                fallback = next((i for i, row in enumerate(rows) if "gridIndex" not in row), None)
                idx = next((i for i, row in enumerate(rows) if row.get("gridIndex")==panel), fallback)
                if idx is None:
                    raise ValueError(f"{prefix}{key} 未找到面板对应轴")
                indices[key] = idx
        return Pair(panel, indices["xAxisIndex"], indices["yAxisIndex"])

    def spec(self, pair, series):
        grid = dict(self.grids[pair.panel])
        if self.count > 1:
            for k in ("height", "top", "bottom"):
                grid.pop(k, None)
            grid["top"] = 36 if any(self.ys[p.y].get("name") for p in self.pairs[pair.panel]) else 12
            grid["bottom"] = 44 if self.xs[pair.x].get("name") else 28
        if len(self.pairs[pair.panel]) == 2:
            grid.setdefault("right", 56)
        return dict(self.option, grid=grid, xAxis=self.xs[pair.x], yAxis=self.ys[pair.y], series=series)

    def selections(self, series):
        selected = {pair: [] for pair in self.sides}
        shared = {}
        for item in series:
            if self.belongs(item):
                pair = self.resolve(item)
                selected[pair].append(item)
                shared.setdefault(pair.x, []).append(item)
        return selected, shared

    def validate(self):
        from .extensions import validate
        selected, _ = self.selections(self.option.get("series") or ())
        for pair, group in selected.items():
            try:
                validate(self.spec(pair, group))
            except (TypeError, ValueError) as exc:
                raise type(exc)(f"grid[{pair.panel}] xAxis[{pair.x}] yAxis[{pair.y}] {exc}") from exc

    def build(self, chart):
        for g in range(self.count):
            for pair in self.pairs[g]:
                coord = GridCoord(chart, self.spec(pair, []))
                coord._panel = pair
                coord._right_axis = self.sides[pair]
                self.coords[pair] = coord
        return list(self.coords.values())

    def set_series(self, series):
        selected, shared = self.selections(series)
        for pair, coord in self.coords.items():
            coord._shared_x_series = shared.get(pair.x)
            coord.set_series(selected[pair])
        owners = {}
        for pair, coord in self.coords.items():
            axis = owners.setdefault(pair.x, coord.x_axis)
            if axis is not coord.x_axis:
                coord.x_axis = axis
                coord._full_x_range = (axis.vmin, axis.vmax)

    def for_item(self, item):
        if self.belongs(item):
            return self.coords.get(self.resolve(item))
        return None

    def at(self, point):
        for pair, coord in self.coords.items():
            if not self.sides[pair] and coord.plot.contains(point):
                return coord
        return None

    def _rect(self, outer, panel):
        if self.count == 1:
            return QRectF(outer)
        grid = self.grids[panel]
        height = outer.height()
        gap = min(12., height / self.count * .08)
        auto = (height - gap*(self.count-1)) / self.count
        def length(key, default):
            return _margin_px(_parse_margin(grid.get(key), default), height)
        top = length("top", panel * (auto + gap))
        h = length("height", height - top - length("bottom", 0.) if "bottom" in grid else auto)
        if "bottom" in grid and "height" in grid and "top" not in grid:
            top = height - length("bottom", 0.) - h
        top = max(0., min(height-1., top))
        return QRectF(outer.left(), outer.top()+top, outer.width(), max(1., min(height-top, h)))

    def layout(self, outer):
        boundaries = {}
        for pair, coord in self.coords.items():
            coord.layout(self._rect(outer, pair.panel))
            box = coord.plot
            fm = QFontMetricsF(coord.y_axis.label_font())
            required = 10 + max((fm.horizontalAdvance(label(coord.y_axis, v))
                                 for v in coord.y_axis.ticks()), default=0)
            if self.sides[pair]:
                box.setRight(min(box.right(), coord.rect.right() - required))
            else:
                box.setLeft(max(box.left(), coord.rect.left() + required))
            lo, hi = boundaries.get(pair.x, (outer.left(), outer.right()))
            boundaries[pair.x] = max(lo, box.left()), min(hi, box.right())
        for pair, coord in self.coords.items():
            lo, hi = boundaries[pair.x]
            coord.plot.setLeft(lo)
            coord.plot.setRight(max(lo+1, hi))
            if self.sides[pair]:
                coord.plot = QRectF(self.coords[self.pairs[pair.panel][0]].plot)

    def heights(self, toolbar):
        return sum(max(self.coords[p]._reserve_labels(toolbar) for p in pairs)
                   for pairs in self.pairs.values()) + 12 * (self.count - 1)


def same_panel(a, b):
    if a is b:
        return True
    left = getattr(a, "_panel", None)
    right = getattr(b, "_panel", None)
    return left is not None and right is not None and left.panel == right.panel


def right_labels(coord, fm):
    """右轴只生成独立刻度和轴名，不重复绘制横轴或主网格。"""
    x = coord.plot.right()
    for tick, y in coord._y_ticks(fm):
        yield label(coord.y_axis,tick), QRectF(x+6, y-fm.height()/2,
                                              max(1.,coord.rect.right()-x-6),fm.height()), y
    if coord.y_axis.name:
        yield coord.y_axis.name, QRectF(coord.rect.right()-120, coord.plot.top()-fm.height()-4,
                                       120, fm.height()), None


def paint_right(p, coord):
    p.save()
    font = coord.y_axis.label_font()
    p.setFont(font)
    pen = QPen(QColor(T("color.border.strong")), 1.)
    p.setPen(pen)
    p.drawLine(coord.plot.bottomRight(), coord.plot.topRight())
    for text, box, y in right_labels(coord,QFontMetricsF(font)):
        if y is not None:
            p.setPen(pen)
            p.drawLine(QLineF(coord.plot.right(),y,coord.plot.right()+4,y))
        p.setPen(QColor(T("color.text.tertiary" if y is None else "color.text.secondary")))
        p.drawText(box, (Qt.AlignRight if y is None else Qt.AlignLeft) | Qt.AlignVCenter, text)
    p.restore()
