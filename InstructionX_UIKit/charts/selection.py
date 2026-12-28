# -*- coding: utf-8 -*-
"""在坐标区间和刷选矩形间往返。保留全量类目位置，缩放只裁剪可见部分。"""

from PySide6.QtCore import QRectF

from .axes import GridCoord
from .links import _valid


def _range(axis,start,end,first,last):
    if axis.type=="category":
        n = axis._band_count()
        if not n or start==end:
            return None
        a,b = sorted(((first-start)/(end-start)*n,(last-start)/(end-start)*n))
        offset = axis.window_offset()
        return offset+a,offset+b
    return tuple(sorted(axis.invert(v,start,end) for v in (first,last)))


def _axes(c):
    p = c.plot
    yield c.x_axis, p.left(), p.right()
    yield (c.y_axis, p.top(), p.bottom()) if c._horizontal_bars else (c.y_axis,p.bottom(),p.top())


def bounds(coord, rect):
    if rect is None or not isinstance(coord,GridCoord):
        return None
    r = rect.intersected(coord.plot)
    if r.isEmpty():
        return None
    ax,ay = _axes(coord)
    return _range(*ax,r.left(),r.right()),_range(*ay,r.top(),r.bottom())


def _pixels(axis,start,end,span):
    if span is None:
        return sorted((start,end))
    if axis.type=="category":
        n = axis._band_count()
        if not n:
            return None
        off = axis.window_offset()
        a,b = sorted(start+(v-off)*(end-start)/n for v in span)
    else:
        if getattr(axis,"logarithmic",False) and span[1]<=0:
            return None
        a,b = sorted((axis.vmin,axis.vmax))
        lo,hi = max(a,span[0]),min(b,span[1])
        if lo>hi:
            return None
        a,b = sorted(axis.map(v,start,end) for v in (lo,hi))
    a,b = max(a-1e-7,min(start,end)),min(b+1e-7,max(start,end))
    return (a,b) if a<b else None


def project(coord, domain):
    ax, ay = _axes(coord)
    x,y = _pixels(*ax,domain[0]),_pixels(*ay,domain[1])
    if x and y:
        return QRectF(x[0],y[0],x[1]-x[0],y[1]-y[0])


def select(chart,x,y,origin,*,linked=False):
    from .interact import BrushComponent
    brush = next((b for b in chart.components if type(b) is BrushComponent),None)
    coord = chart.primary_coord()
    if (brush is None or not isinstance(coord, GridCoord) or brush._anchor is not None
            or "selection_changed" in chart._links._emitting):
        return False
    domain = []
    for (axis,_,_),a in zip(_axes(coord),(x,y)):
        if a is None:
            domain.append(None)
            continue
        cat = axis.type=="category"
        if (not isinstance(a,(tuple,list)) or len(a)!=2
                or not all(_valid(v,cat and not linked) for v in a) or a[0]>a[1]):
            return False
        # 类目的内部域按带宽边界保存，API 闭区间 [i,j] 覆盖第 i 至 j 整列。
        domain.append((a[0],a[1]+1 if cat and not linked else a[1]))
    domain = None if x is None and y is None else tuple(domain)
    chart._layout_all()
    rect = project(coord,domain) if domain is not None else None
    if domain is not None and rect is None and not linked:
        return False
    if (domain==brush._domain and getattr(brush,"_panel",None) is coord
            and rect==brush._rect):
        return True
    brush._panel,brush._domain,brush._rect = coord,domain,rect
    brush._follow = True
    brush._collect()
    brush._announce(origin)
    return True


def _samples(r, rect):
    """场刷选返回紧凑坐标、有效值和源行列。整块网格不逐点创建 Qt 图元。"""
    import numpy as np
    from .field_data import Field
    f = getattr(r,"_field",None)
    spec = getattr(r,"_spectrum",None)
    if not isinstance(f,Field) and spec is None:
        return None
    left,right = _range(r._coord.x_axis,r._coord.plot.left(),r._coord.plot.right(),rect.left(),rect.right())
    bottom,top = _range(r._coord.y_axis,r._coord.plot.bottom(),r._coord.plot.top(),rect.bottom(),rect.top())
    if isinstance(f,Field):
        u,v = f.world(f.x[None,:],f.y[:,None])
        j,i = np.nonzero(f.valid & (u>=left) & (u<=right) & (v>=bottom) & (v<=top))
        col,row = f.source(i,j)
        ij = np.column_stack((row,col))
        xy = np.column_stack((u[j,i],v[j,i]))
        values = f.values[j,i]
        shown = values @ f.direction.T if getattr(r,"_basis",None)=="grid" else values
        unit = f.unit
    else:
        t = spec.t
        freq = spec.f
        valid = ((t>=left)&(t<=right))[:,None] & ((freq>=bottom)&(freq<=top))[None,:]
        j,i = np.nonzero(spec.valid & valid)
        ij = np.column_stack((j,i))
        xy = np.column_stack((t[j],freq[i]))
        shown = values = spec.values[j,i]
        unit = ""
    if not len(values):
        return []
    source = getattr(r, "_source_index", r._series_index)
    return [dict(series=r.name, dataIndex=None, sourceIndices=ij, coordinates=xy,
                 count=len(values), value=shown, rawValue=values, sourceSeriesIndex=source,
                 fieldRevision=r.chart._frames.version(source),
                 sourceGeneration=r.chart._frames.source_generation(source),
                 unit=r.opt.get("unit") or (r.opt.get("colorScale") or {}).get("unit") or unit)]


def _intersections(r, rect):
    from .anchors import slots,point
    from .extensions import direct
    kind = r.opt.get("type","line")
    if direct(r) and r._hits:
        for area,info in r._hits:
            if rect.contains(info["pos"]) or area.intersects(rect):
                yield dict(info)
        return
    if kind in ("bar","pictorialBar","heatmap"):
        for i,entry in enumerate(r._cells if kind=="heatmap" else r._bars):
            if entry["rect"].adjusted(-1,-1,1,1).intersects(rect) and (hit:=point(r,i)):
                if kind!="heatmap":
                    axis = r.chart.coord_for(r.opt)
                    if axis._horizontal_bars:
                        hit["pos"].setX(axis.x_axis.map(entry["v0"]+entry["y"],axis.plot.left(),axis.plot.right()))
                    else:
                        hit["pos"].setY(axis.y_axis.map(entry["v0"]+entry["y"],axis.plot.bottom(),axis.plot.top()))
                if kind=="heatmap" or rect.contains(hit["pos"]):
                    yield dict(hit,series=r.name)
        return
    if kind in ("boxplot","candlestick"):
        c = r.chart.coord_for(r.opt)
        for i,entry in enumerate(r._items):
            low,high = (entry["vals"][0],entry["vals"][-1]) if kind=="boxplot" else (entry["low"],entry["high"])
            a,b = (c.y_axis.map(y,c.plot.bottom(),c.plot.top()) for y in (low,high))
            center = entry["cx"]
            if (rect.left()<=center<=rect.right() and min(a,b)<=rect.bottom() and max(a,b)>=rect.top()
                    and (hit:=point(r,i))):
                yield dict(hit,series=r.name)
        return
    if kind=="lines":
        curve = (r.opt.get("lineStyle") or {}).get("curveness",0.)
        for i,row in enumerate(r._segments):
            path = r._curve_path(row["p0"],row["p1"],float(curve or 0.))
            if path.intersects(rect) or rect.contains(row["p0"]) or rect.contains(row["p1"]):
                yield dict(series=r.name,name=row["name"],dataIndex=row["index"],
                           pos=path.pointAtPercent(.5),value=row["value"])
        return
    if kind in ("ridgeline","violin"):
        for i,(area,*_) in enumerate(r._shapes):
            if area.intersects(rect) and (hit:=point(r,i)):
                yield dict(hit,series=r.name)
        return
    if kind=="rangeArea":
        for i in range(slots(r)):
            hit = point(r,i)
            if not hit:
                continue
            x = hit["pos"].x()
            a,b = (r._coord.map_point(hit["x"],hit[key]).y() for key in ("low","high"))
            if rect.left()<=x<=rect.right() and min(a,b)<=rect.bottom() and max(a,b)>=rect.top():
                yield dict(hit,series=r.name)
        return
    for i in range(slots(r)):
        hit = point(r,i)
        if hit and rect.contains(hit["pos"]):
            yield dict(hit,series=r.name)


def _implicit_line(r, rect):
    """只检查选框覆盖的原始下标。显示用的降采样不能代替逐行刷选。"""
    import numpy as np
    from bisect import bisect_left, bisect_right
    from .axes import AxisModel
    from .data import NumericBuffer

    data = r.data_view()
    if not isinstance(data, NumericBuffer):
        return None
    coord = r.chart.coord_for(r.opt)
    if type(coord) is not GridCoord:
        return None
    x, y, plot = coord.x_axis, coord.y_axis, coord.plot
    if (type(x) is not AxisModel or type(y) is not AxisModel or y.type == "category"
            or plot.isEmpty()):
        return None
    start, stop = 0, len(data)
    if x.type == "category":
        base = x.window_offset()
        start, stop = max(start, base), min(stop, base+x._band_count())
    if start >= stop:
        return []

    # 用与实际绘制相同的像素判断左右边界，避免从小数反解下标时错过端点。
    rows = range(len(data))
    direction = -1 if x.type!="category" and x.vmax<x.vmin else 1
    def pixel(i):
        return direction*x.map(i, plot.left(), plot.right())
    left, right = (rect.left(), rect.right()) if direction>0 else (-rect.right(), -rect.left())
    first = bisect_left(rows, left, start, stop, key=pixel)
    last = bisect_right(rows, right, first, stop, key=pixel)
    if first == last:
        return []
    values = np.asarray(data.raw)[first:last].astype(np.float64, copy=False)
    finite = np.isfinite(values)
    span = y.vmax - y.vmin
    if span:
        with np.errstate(invalid="ignore", over="ignore"):
            pixels = plot.bottom() + (plot.top()-plot.bottom())*((values-y.vmin)/span)
        finite &= (pixels >= rect.top()) & (pixels <= rect.bottom())
    elif not rect.top() <= plot.bottom() <= rect.bottom():
        return []
    name = r.name
    return [dict(series=name, dataIndex=i, x=i, value=data[i])
            for i in (first+np.flatnonzero(finite)).tolist()]


def within(r, rect):
    from .extensions import direct,native
    if rect.isEmpty():
        return []
    if direct(r):
        if hasattr(r,"selected_in"):
            return r.selected_in(rect)
        hits = _samples(r,rect)
        if hits is not None:
            return hits
    else:
        kind = r.opt.get("type","line")
        if (kind in ("scatter","effectScatter") and getattr(r,"_dot_index",None)
                and not r._aggregated and native(kind)):
            return r._dot_index.within(r,rect)
        if kind=="line" and native(kind):
            return _implicit_line(r,rect)
        if not native(kind) or kind in ("scatter","effectScatter"):
            return None
    return list(_intersections(r,rect))
