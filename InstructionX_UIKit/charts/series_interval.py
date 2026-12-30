# -*- coding: utf-8 -*-
"""区间系列。缺测切断连续段，带的上下边界始终引用相同的原始行。"""

from bisect import bisect_left
from math import isfinite
from numbers import Real

import numpy as np
from PySide6.QtCore import QPointF

from .extensions import Layer, builtin
from .frames import rows
from .primitives import Geometry, ink, paint_fill, path_of


def _triples(opt):
    data = rows(opt.get("data", []))
    for i, row in enumerate(data):
        if isinstance(row, dict):
            row = row.get("value", (row.get("x", i), row.get("low"), row.get("high")))
        if row is None:
            yield i, i, None, None
            continue
        if not isinstance(row, (tuple, list, np.ndarray)) or len(row) != 3:
            raise ValueError(f"data[{i}] 需要三列")
        x, low, high = row
        if not isinstance(x, (Real, str)) and x is not None:
            raise ValueError(f"data[{i}].x 不是数值或类目")
        try:
            low, high = (float(v) if v is not None else np.nan for v in (low, high))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"data[{i}] 界限必须为数值") from exc
        if not (isfinite(low) and isfinite(high)):
            low = high = None
        elif low > high:
            raise ValueError(f"data[{i}] 下界高于上界")
        yield i, x, low, high


def _paired(columns, indices, low, high):
    """同列首尾与上下界各自的两个极值取并集，保留原始顺序。"""
    if len(indices) < 3:
        return indices
    boundaries = np.flatnonzero(np.diff(columns)) + 1
    if len(boundaries) * 6 >= len(indices):
        return indices
    edges = [0, *boundaries.tolist(), len(indices)]
    chosen = []
    for a, b in zip(edges, edges[1:]):
        if b - a < 7:
            chosen.extend(indices[a:b])
            continue
        ids = indices[a:b]
        lo, hi = low[ids], high[ids]
        chosen.extend(ids[k] for k in sorted({0, len(ids) - 1, lo.argmin(), hi.argmin(),
                                             lo.argmax(), hi.argmax()}))
    return chosen


def _columns(opt):
    """只对数值矩阵使用整列运算。字典、混合类型与文字类目仍走兼容路径。"""
    data = opt.get("data")
    if (not isinstance(data, np.ndarray) or data.ndim != 2
            or data.shape[1] != 3 or data.dtype.kind not in "iuf"):
        return None
    return data.T


def _paired_span(px, start, end, low, high, scale):
    """在每个物理像素列保留首尾，以及每条边最早出现的最小和最大值。"""
    size = end-start
    columns = np.trunc(px[start:end]*scale)
    boundaries = np.flatnonzero(columns[1:] != columns[:-1])+1
    if size < 3 or len(boundaries)*6 >= size:
        return tuple(range(start,end))
    edges = np.r_[0,boundaries,size]
    starts = edges[:-1]
    lengths = np.diff(edges)
    keep = np.repeat(lengths < 7,lengths)
    keep[starts] = keep[edges[1:]-1] = True
    indices = np.arange(size)
    for y in (low[start:end],high[start:end]):
        for op in (np.minimum,np.maximum):
            target = op.reduceat(y,starts)
            matches = np.where(y==np.repeat(target,lengths),indices,size)
            keep[np.minimum.reduceat(matches,starts)] = True
    return tuple((np.flatnonzero(keep)+start).tolist())


class NumericBand:
    """输入、屏幕列按行号共享索引。只为命中或提示请求的行构建元组。"""

    def __init__(self, columns, coord, scale):
        x, self.low, self.high = columns
        self.x = x
        finite = np.isfinite(x)
        self.valid = finite & np.isfinite(self.low) & np.isfinite(self.high)
        self.lookups = np.flatnonzero(finite)
        self.keys = x[self.lookups].astype(float,copy=False)
        a,b = coord.x_axis,coord.y_axis
        plot = coord.plot

        def mapped(data, axis, start, end):
            if axis.type == "category":
                # 与 AxisModel.local_index 一致，数字为全量位置，同名类目互不影响。
                indices = np.trunc(data.astype(float,copy=False)) - axis.window_offset()
                n = axis._band_count()
                return start + (end-start)/n*(indices+.5) if n else start+indices
            span = axis.vmax-axis.vmin
            if span == 0:
                return np.full(len(data),start,dtype=float)
            return start+(end-start)*((data.astype(float,copy=False)-axis.vmin)/span)

        self.px = mapped(x,a,plot.left(),plot.right())
        self.bottom = mapped(self.low,b,plot.bottom(),plot.top())
        self.top = mapped(self.high,b,plot.bottom(),plot.top())
        limits = np.flatnonzero(np.diff(self.valid,prepend=False,append=False))
        self.runs = [_paired_span(self.px,int(i),int(j),self.low,self.high,scale)
                     for i,j in limits.reshape(-1,2)]

    def __len__(self):
        return len(self.x)

    def __getitem__(self, i):
        if self.valid[i]:
            return int(i),self.x[i].item(),float(self.low[i]),float(self.high[i])
        return int(i),self.x[i].item(),None,None

    def pixel(self,i):
        return self.px[i],self.bottom[i],self.top[i]

    def draw(self, geom, t, opt, base, fill, line):
        from PySide6.QtGui import QPainterPath
        from .canvas_paths import array_painter_path

        for run in self.runs:
            contiguous = run[-1]-run[0]+1==len(run)
            ids = slice(run[0],run[-1]+1) if contiguous else np.asarray(run,dtype=np.intp)
            x = self.px[ids]
            lo, hi = self.bottom[ids], self.top[ids]
            if t != 1.:
                shift = (lo-hi)*(.5*(1.-t))
                hi = hi+shift
                lo = lo-shift
            if len(run)==1:
                geom.line([QPointF(x[0],hi[0]), QPointF(x[0],lo[0])],base,line.get("width",1.5))
                continue
            upper = array_painter_path(x,hi)
            lower = array_painter_path(x,lo)
            # 已有上下边的路径，直接在 Qt 中首尾相接。边界同点时保留原始重复顶点。
            if hi[-1]==lo[-1]:
                area = array_painter_path(np.concatenate((x,x[::-1])),np.concatenate((hi,lo[::-1])))
            else:
                area = QPainterPath(upper)
                area.connectPath(lower.toReversed())
            area.closeSubpath()
            geom.shape(area,fill)
            for y, name, path in ((hi,"upperLineStyle",upper),(lo,"lowerLineStyle",lower)):
                style = {**line, **(opt.get(name) or {})}
                width = float(style.get("width",1.5))
                if not style.get("show",True) or width<=0:
                    continue
                if style.get("type") in ("dashed","dotted"):
                    geom.polyline([QPointF(i,j) for i,j in zip(x,y)],style,base)
                else:
                    stroke = ink(style.get("color"),base,style.get("opacity",1.))
                    geom.shape(path,stroke=stroke,width=width,
                               cap=style.get("cap","round"),join=style.get("join","round"))


class _Intervals(Layer):
    @classmethod
    def validate(cls, opt, option):
        columns = _columns(opt)
        if columns is not None:
            x,low,high = columns
            invalid = np.isfinite(low) & np.isfinite(high) & (low>high)
            bad = int(np.argmax(invalid)) if invalid.any() else len(x)
            if not getattr(cls,"horizontal",False):
                rows = np.flatnonzero(np.isfinite(x))
                inversions = x[rows[1:]] < x[rows[:-1]]
                if inversions.any():
                    i = int(rows[np.argmax(inversions)+1])
                    if i < bad:
                        raise ValueError(f"data[{i}].x 逆序")
            if bad!=len(x):
                raise ValueError(f"data[{bad}] 下界高于上界")
            return
        previous = None
        for i, x, low, high in _triples(opt):
            if not isinstance(x, Real) or not isfinite(x):
                continue
            if previous is not None and x < previous and not getattr(cls, "horizontal", False):
                raise ValueError(f"data[{i}].x 逆序")
            previous = x

    @staticmethod
    def bounds(opt):
        columns = _columns(opt)
        if columns is not None:
            x,low,high = columns
            keep = np.isfinite(x)
            if not keep.any():
                return []
            valid = keep & np.isfinite(low) & np.isfinite(high)
            lo = float(low[valid].min()) if valid.any() else None
            hi = float(high[valid].max()) if valid.any() else None
            return [[x[keep].min().item(),lo],[x[keep].max().item(),hi]]
        xs, ys = [], []
        for i, x, low, high in _triples(opt):
            if x is None or isinstance(x, Real) and not isfinite(x):
                continue
            xs.append(x if isinstance(x, Real) else i)
            if low is not None:
                ys.extend((low, high))
        if not xs:
            return []
        return [[min(xs), min(ys, default=None)], [max(xs), max(ys, default=None)]]


@builtin("rangeArea")
class RangeArea(_Intervals):
    """同一 x 的上下限组成一条带。支持单调数值和类目横轴。"""

    def build(self, geom):
        coord = self._coord
        from .axes import AxisModel
        columns = _columns(self.opt)
        self._numeric = (columns is not None and
                         coord.y_axis.type != "category" and
                         all(type(axis).map is AxisModel.map
                             for axis in (coord.x_axis,coord.y_axis)))
        if self._numeric:
            data = self._rows = NumericBand(columns,coord,self.chart.devicePixelRatioF())
            self._x_keys, self._lookups, self._runs = data.keys,data.lookups,data.runs
            self._pixels = {}
            self._draw(geom,1.)
            return
        self._rows = list(_triples(self.opt))
        self._x_keys, self._lookups, self._runs = [], [], []
        low, high = np.full(len(self._rows), np.nan), np.full(len(self._rows), np.nan)
        run = []
        scale = self.chart.devicePixelRatioF()
        self._pixels = {}

        def finish():
            if not run:
                return
            columns = [int(self._pixels[j][0] * scale) for j in run]
            self._runs.append(tuple(map(int, _paired(columns, run, low, high))))
            run.clear()

        for i, x, lo, hi in self._rows:
            if x is None or isinstance(x, Real) and not isfinite(x):
                finish()
                continue
            if isinstance(x, Real):
                self._x_keys.append(float(x))
                self._lookups.append(i)
            if lo is None:
                finish()
                continue
            low[i], high[i] = lo, hi
            p = coord.map_point(x, lo)
            self._pixels[i] = p.x(), p.y(), coord.map_point(x, hi).y()
            run.append(i)
        finish()
        self._draw(geom, 1.)

    def _draw(self, geom, t):
        area = self.opt.get("areaStyle") or {}
        fill = paint_fill(area, self.color(), .22)
        line = self.opt.get("lineStyle") or {}
        if self._numeric:
            if t==1. and geom is self._geometry:
                from .band_rhi import apply
                if apply(self,geom,fill,line):
                    return
            self._rows.draw(geom,t,self.opt,self.color(),fill,line)
            return
        for run in self._runs:
            upper, lower = [], []
            for i in run:
                px, lo, hi = self._pixels[i]
                d = (lo - hi) * (1 - t) * .5
                upper.append(QPointF(px, hi + d))
                lower.append(QPointF(px, lo - d))
            if len(run) == 1:
                geom.line(upper + lower, self.color(), line.get("width", 1.5))
                continue
            geom.shape(path_of(upper + lower[::-1], True), fill)
            for points, name in ((upper, "upperLineStyle"), (lower, "lowerLineStyle")):
                style = {**line, **(self.opt.get(name) or {})}
                if style.get("show", True):
                    geom.polyline(points, style, self.color())

    def geometry(self, progress):
        if progress >= 1 or not hasattr(self, "_runs"):
            return self._geometry
        result = Geometry(self._geometry.plot)
        self._draw(result, progress)
        return result

    def _valid(self, i):
        if self._numeric:
            return 0 <= i < len(self._rows) and self._rows.valid[i]
        return i in self._pixels

    def _pixel(self, i):
        return self._rows.pixel(i) if self._numeric else self._pixels[i]

    def _info(self, i):
        i = int(i)
        if not self._valid(i):
            return None
        _, x, low, high = self._rows[i]
        px, bottom, top = self._pixel(i)
        return dict(series=self.name, dataIndex=i, index=i, value=(low, high), x=x,
                    low=low, high=high, pos=QPointF(px, (bottom + top) / 2))

    def value_at_index(self, index):
        return self._info(index + self._coord.x_axis.window_offset())

    def _nearest_value(self, coord, anchor):
        if not len(self._x_keys):
            return None
        j = bisect_left(self._x_keys, anchor)
        if j and (j == len(self._x_keys) or anchor - self._x_keys[j-1] <= self._x_keys[j] - anchor):
            j -= 1
        return self._info(self._lookups[j])

    def hit_test(self, pos):
        if not self._geometry.plot.contains(pos):
            return None
        x = self._coord.invert_x(pos)
        info = (self.value_at_index(x) if self._coord.x_axis.type == "category"
                else self._nearest_value(self._coord, x))
        if info is not None:
            i = info["index"]
            px, lo, hi = self._pixel(i)
            if abs(pos.x() - px) > 3:
                axis = self._coord.x_axis
                decreasing = axis.type == "value" and axis.vmax < axis.vmin
                j = i + (1 if (pos.x() > px) != decreasing else -1)
                if not self._valid(j) or self._pixel(j)[0] == px:
                    return None
                end, lo2, hi2 = self._pixel(j)
                ratio = (pos.x() - px) / (end - px)
                if not 0 <= ratio <= 1:
                    return None
                lo += (lo2 - lo) * ratio
                hi += (hi2 - hi) * ratio
            if min(hi, lo) - 3 <= pos.y() <= max(hi, lo) + 3:
                return info
        return None


@builtin("rangeBar")
class RangeBar(_Intervals):
    """同名任务或同一类目下的多个区间分道绘制。零跨度使用端点。"""

    horizontal = True

    @staticmethod
    def category_count(opt):
        return max((int(k) + 1 if isinstance(k, Real) and isfinite(k) else i + 1
                    for i, k, *_ in _triples(opt)), default=0)

    @classmethod
    def validate(cls, opt, option):
        super().validate(opt, option)
        if _columns(opt) is not None:
            return
        ids = [row["id"] for row in rows(opt.get("data", [])) if isinstance(row, dict) and "id" in row]
        if len(ids) != len(set(ids)):
            raise ValueError("区间 ID 重复")

    def build(self, geom):
        from collections import defaultdict
        from .primitives import rectangle, ellipse
        from PySide6.QtCore import QRectF
        coord = self._coord
        p = geom.plot
        horizontal = coord._horizontal_bars
        cat = coord.y_axis if horizontal else coord.x_axis
        start, stop = (p.top(), p.bottom()) if horizontal else (p.left(), p.right())
        lanes = defaultdict(list)
        items = [r for r in self.chart.series_renderers if type(r) is type(self) and r.visible
                 and self.chart.coord_for(r.opt) is coord]
        from .bar_groups import draw
        if draw(self,items,geom,horizontal):
            return
        for r in items:
            for i, name, lo, hi in _triples(r.opt):
                if lo is None or name is None:
                    continue
                lanes[name].append((r, i, lo, hi))
        if not lanes:
            return
        band = cat.band_width(start, stop) or (stop-start)/max(1, len(lanes))
        data = self.opt.get("data", [])
        for key, entries in lanes.items():
            center = cat.map(key, start, stop)
            gap = max(0., min(.95, float(self.opt.get("groupGap", .2))))
            step = (1 - gap)*band/len(entries)
            height = step * .88
            for k, (r, i, lo, hi) in enumerate(entries):
                if r is not self:
                    continue
                m = center + (k - (len(entries)-1)*.5)*step
                row = data[i]
                meta = row if isinstance(row, dict) else {}
                style = {**(self.opt.get("itemStyle") or {}), **(meta.get("itemStyle") or {})}
                if horizontal:
                    a, b = [coord.x_axis.map(v, p.left(), p.right()) for v in (lo, hi)]
                    rect = QRectF(a, m-height*.5, b-a, height)
                else:
                    b, a = [coord.y_axis.map(v, p.bottom(), p.top()) for v in (lo, hi)]
                    rect = QRectF(m-height*.5, a, height, b-a)
                shape = (ellipse(rect.center(), min(5, height/2)) if lo == hi
                         else rectangle(rect, min(style.get("radius", 3), height/2, abs(b-a)/2)))
                if not shape.boundingRect().intersects(p):
                    continue
                fill = paint_fill(style, self.color())
                edge = ink(style.get("borderColor"), self.color())
                geom.shape(shape, fill, edge, style.get("borderWidth", 0))
                anchor = shape.boundingRect().intersected(p).center()
                self.hit(shape, i, (lo, hi), anchor, id=meta.get("id", i), low=lo, high=hi,
                         duration=hi-lo, category=key, lane=k, name=str(key))

    def hit_test(self,pos):
        from .bar_groups import BarHits
        if isinstance(self._hits,BarHits):
            if self._geometry.plot.contains(pos):
                return self._hits.at(pos)
            return None
        return super().hit_test(pos)
