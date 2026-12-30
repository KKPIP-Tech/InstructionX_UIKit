# -*- coding: utf-8 -*-
"""图表诊断专用。按源行、当前视窗和布局几何分别统计，不构造绘制命令或导出副本。"""

from collections.abc import Mapping
from math import ceil, floor

import numpy as np

from .axes import GridCoord
from .data import NumericBuffer
from .data_export import _bounds, _input, _row_inside
from .extensions import direct, _NATIVE
from .field_data import Field
from .field_plane import FieldPlane
from .primitives import Label, Shape, Texture


def _count(value):
    try:
        return len(value)
    except TypeError:
        return 0


def _raw(kind, data):
    """矩阵以采样点为一行，关系数据以节点和边为行，嵌套树计入子节点。"""
    if isinstance(data, Mapping):
        if "nodes" in data:
            return _count(data["nodes"])+_count(data.get("links",data.get("edges")))
        if "stations" in data:
            return _count(data["stations"])
        if kind=="meshField":
            return _count(data.get("values"))
        if kind in {"scalarField","vectorField","tensorField","contour","streamline","spectrogram"}:
            data = next((data[k] for k in ("values","Z","A","U","Txx") if k in data), ())
            return _count(data)*(_count(data[0]) if _count(data) else 0)
        return int(bool(data))
    if kind in ("tree","treemap","sunburst","icicle") and isinstance(data,(list,tuple)):
        # 只记录当前祖先。多处引用的同一子树各自计数，循环引用不进入无限遍历。
        todo = [(id(data), iter(data))]
        path, count = {id(data)}, 0
        while todo:
            for row in todo[-1][1]:
                count += 1
                children = row.get("children") if isinstance(row, Mapping) else None
                if not isinstance(children, (list, tuple)) or not children:
                    continue
                key = id(children)
                if key in path:
                    raise ValueError("树数据包含循环引用")
                path.add(key)
                todo.append((key, iter(children)))
                break
            else:
                path.remove(todo.pop()[0])
        return count
    if kind in ("scalarField","contour") or (kind in ("vectorField","tensorField") and
                                               getattr(data,"ndim",0)==3):
        return _count(data)*(_count(data[0]) if _count(data) else 0)
    if kind=="spectrogram" and _count(data):
        return len(data)*max(0,_count(data[0])-1)
    return _count(data)


def _inside(values,axis):
    lo,hi = _bounds(axis)
    if axis.type=="category":
        values = np.trunc(values)
    return (values>=lo) & (values<=hi)


def _samples(field, coord):
    """按世界坐标筛选样本中心，包含缺失样本。旋转场按小片读取。"""
    a,b = coord.x_axis,coord.y_axis
    if not isinstance(field,Field):
        return int(np.count_nonzero(_inside(field.t,a))*np.count_nonzero(_inside(field.f,b)))
    if field.direction[0,1]==0 and field.direction[1,0]==0:
        x,y = field.world(field.x,0.)[0],field.world(0.,field.y)[1]
        return int(np.count_nonzero(_inside(x,a))*np.count_nonzero(_inside(y,b)))
    step = max(1,65536//len(field.x))
    total = 0
    for i in range(0,len(field.y),step):
        x,y = field.world(field.x[None,:],field.y[i:i+step,None])
        total += int(np.count_nonzero(_inside(x,a)&_inside(y,b)))
    return total


def _numeric(data,coord):
    a,b = coord.x_axis,coord.y_axis
    if data.ndim==1 or data.shape[1]==1:
        lo,hi = _bounds(a)
        left,right = max(0,ceil(lo)), min(len(data),floor(hi)+1)
        if right<=left:
            return 0
        values = data[left:right].reshape(-1)
        total = 0
        for i in range(0,len(values),65536):
            y = values[i:i+65536]
            total += int(np.count_nonzero(_inside(y,b)|~np.isfinite(y)))
        return total
    total = 0
    for i in range(0,len(data),65536):
        x,y = data[i:i+65536,:2].T
        total += int(np.count_nonzero(_inside(x,a)&(_inside(y,b)|~np.isfinite(y))))
    return total


def _window(renderer, kind, data, raw, layer):
    if not renderer.visible or not raw:
        return 0
    if kind in ("heatmap","map") and hasattr(renderer,"_cell_rows"):
        return len(renderer._cell_rows)
    coord = renderer.chart.coord_for(renderer.opt)
    if not isinstance(coord,GridCoord) or layer and not renderer.grid:
        return raw
    field = getattr(renderer,"_field",None)
    if kind=="spectrogram":
        field = getattr(renderer,"_spectrum",None)
    if isinstance(field,Field) or kind=="spectrogram" and field is not None:
        return _samples(field,coord)
    if kind=="hexbin":
        source = getattr(renderer,"_source",None)
        return 0 if not source else len(source[1] if source[2] is None else source[2])
    if kind=="statusTimeline":
        return len(renderer._hits)
    if kind in ("eventRaster","gantt","footprint","volumeProfile","beeswarm","renko"):
        from .data_export import _hits
        return len({int(i) for hit in _hits(renderer) for i in hit.get("sourceIndices",[hit["index"]])
                    if 0<=i<raw})
    if hasattr(renderer,"_quote_groups"):
        from .financial import _window as quote_window
        begin,end,_ = quote_window(coord,raw)
        return max(0,end-begin)
    if renderer.opt.get("chartMode") in ("rose","correlation","smith","ternary"):
        return raw
    if isinstance(data,Mapping):
        if kind!="vectorField" or "stations" not in data:
            return raw
        data = data["stations"]
    if isinstance(data,NumericBuffer):
        data = np.asarray(data.raw)
    if (kind in ("line","scatter","effectScatter") and isinstance(data,np.ndarray)
            and data.ndim in (1,2) and data.dtype.kind in "iuf" and data.size):
        return _numeric(data,coord)
    if kind in {"line","scatter","effectScatter","bar","pictorialBar","candlestick","boxplot",
                "heatmap","rangeArea","rangeBar","errorBar","histogram","vectorField"}:
        return sum(bool(_row_inside(renderer,coord,i,row)) for i,row in enumerate(data))
    return raw


def _geometry(items):
    """顶点为路径元素或实际实例绘制的顶点。纹理只数本层输出，未把源数组当作像素。"""
    primitives = paths = vertices = pixels = 0
    for item in items:
        if isinstance(item,Shape):
            vertices += item.path.elementCount()
            paths += 1
            primitives += 1
        elif isinstance(item,Label):
            primitives += 1
        elif isinstance(item,Texture):
            pixels += item.image.width()*item.image.height()
            vertices += 4
            primitives += 1
        elif isinstance(item,FieldPlane):
            pixels += item.size.width()*item.size.height()
            if hasattr(item,"arrows"):
                arrows = item.arrows
                if hasattr(arrows,"buffer"):
                    n = len(arrows.buffer)
                else:
                    keep = ~arrows.zero if not arrows.show_zero else np.ones(len(arrows.ids),bool)
                    if arrows.head:
                        keep &= arrows.zero | (np.hypot(*arrows.delta.T)>=1.e-6)
                    n = int(np.count_nonzero(keep))
                primitives += n
                vertices += 6*n
            elif hasattr(item.field,"faces"):
                count = len(item.field.faces)
                primitives += count
                vertices += 3*count
            else:
                primitives += 1
                vertices += 6
    return primitives, vertices, paths, pixels


def _line(r):
    if r._gpu_geometry is not None:
        n = len(r._gpu_geometry[0])
        return n,n,int(n>1),0
    if r._segmented_geometry is not None:
        valid = np.isfinite(r._segmented_geometry[1])
    else:
        valid = np.fromiter((pt is not None for pt in r._points), bool, len(r._points))
    n = int(np.count_nonzero(valid))
    if n<=1:
        return n,n,0,0
    connected = valid[1:] & valid[:-1]
    runs = int(connected[0])+int(np.count_nonzero(connected[1:] & ~connected[:-1]))
    return n,n,runs,0


def _legacy(r,kind):
    """原生布局按已保存的控制点计数，圆和扇形不推测后端细分数。"""
    from .core import _screen_point_count
    if kind=="line":
        return _line(r)
    n = _screen_point_count(r)
    vertices,paths = n,0
    if kind in ("bar","pictorialBar","heatmap","treemap","funnel"):
        vertices,paths = 4*n,n
    elif kind in ("candlestick","boxplot"):
        vertices,paths = (6*n,2*n) if kind=="candlestick" else (12*n,5*n)
    elif kind in ("pie","sunburst","gauge"):
        paths = n
    elif kind=="lines":
        paths = n
        vertices = sum(s["path"].elementCount() if "path" in s else 2 for s in r._segments)
    elif kind=="themeRiver":
        paths = n
        vertices = sum(len(s["top"])+len(s["bot"]) for s in r._streams)
    elif kind=="parallel":
        paths = n
        vertices = sum(len(a["pts"]) for a in r._rows)
    elif kind=="radar":
        paths = n
        vertices = sum(len(a["points"]) for a in r._polys)
    elif kind=="map":
        paths = n
        vertices = sum(len(poly) for _,poly in r._polys)
    elif kind in ("tree","graph"):
        paths = len(r._edges)
        vertices = len(r._nodes)+paths*2
    elif kind=="sankey":
        paths = n
        vertices = 4*len(r._nodes)+sum(b["path"].elementCount() for b in r._bands)
    return n,vertices,paths,0


def measure(r):
    """只检查当前已布局对象，不主动布局。插件与无法确认的几何保持未知。"""
    kind = r.opt.get("type") or "line"
    result = dict(type=kind,known=False,series_index=r._series_index,
                  source_index=r._series_index,raw_rows=_count(r.opt.get("data")),
                  visible_rows=None,primitives=None,vertices=None,paths=None,texture_pixels=None)
    layer = direct(r)
    if not layer and type(r) is not _NATIVE.get(kind):
        return result
    try:
        source,data = _input(r)
        raw = _raw(kind,data)
    except (TypeError,ValueError,IndexError,KeyError):
        return result
    if kind in ("graph","sankey") and not isinstance(data,Mapping):
        raw += _count(r.opt.get("links",r.opt.get("edges")))
    result.update(source_index=source,raw_rows=raw)
    try:
        visible = int(_window(r,kind,data,raw,layer))
        if not r.visible:
            counts = (0,0,0,0)
        elif layer:
            counts = _geometry(r._geometry.items)
        else:
            counts = _legacy(r,kind)
    except (TypeError,AttributeError,ValueError,IndexError,KeyError,OverflowError):
        # 旧配置允许缺字段、非法行或尚未布局。诊断不改变容错路径。
        return result
    n,vertices,paths,pixels = counts
    result.update(known=True,visible_rows=visible,primitives=n,
                  vertices=vertices,paths=paths,texture_pixels=pixels)
    return result
