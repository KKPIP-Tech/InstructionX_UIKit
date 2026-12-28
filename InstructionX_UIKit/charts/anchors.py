# -*- coding: utf-8 -*-
"""读取系列的可聚焦项。点图从未采样的输入取值，几何图以各自的真实位置作锚点。"""

from math import isfinite
from numbers import Real

from PySide6.QtCore import QPointF

from .axes import GridCoord
from .core import parse_data_point
from .extensions import direct, native
from .field_data import Field


def _at(values, i):
    return values[i] if values is not None and 0 <= i < len(values) else None


def slots(r):
    """数据量可以很大，仅为当前访问的项构造描述。"""
    kind = r.opt.get("type","line")
    if direct(r):
        if r._hits:
            return len(r._hits)
        f = getattr(r,"_field",None)
        if isinstance(f,Field):
            return f.valid.size
        source = getattr(r,"_spectrum",None)
        if source is not None:
            return source.valid.size
        mesh = getattr(r,"_mesh",None)
        if mesh is not None:
            return len(mesh.faces)
        if kind=="vectorField" and getattr(r,"_entries",None):
            return len(r._entries[0])
        if kind in ("violin","ridgeline"):
            return len(getattr(r,"_shapes",()))
        if r.opt.get("chartMode")=="profile":
            return len(getattr(r,"_lookup",()))
        if kind in ("rangeArea","horizon"):
            return len(r.data_view())
        return 0
    if not native(kind):
        return 0
    if kind=="themeRiver":
        return len(r._streams)*len(r._times)
    if kind=="gauge":
        return int(bool(r._entries))
    name = {"pie":"_sectors", "radar":"_polys", "funnel":"_layers", "heatmap":"_cells",
            "bar":"_bars", "pictorialBar":"_bars", "parallel":"_rows", "tree":"_nodes",
            "sunburst":"_nodes", "treemap":"_nodes", "graph":"_nodes", "sankey":"_nodes",
            "lines":"_segments", "map":"_polys", "candlestick":"_items","boxplot":"_items"}.get(kind)
    return len(getattr(r,name)) if name else len(r.data_view())


def _layer(r, i):
    kind = r.opt.get("type")
    if r._hits:
        return dict(r._hits[i][1])
    if kind=="horizon":
        return r.value_at_index(i)
    if kind=="rangeArea":
        return r._info(i)
    if r.opt.get("chartMode")=="profile":
        return r._info(r._lookup[i])
    f = getattr(r,"_field",None)
    if isinstance(f,Field):
        j, k = divmod(i,len(f.x))
        x, y = f.source(k,j)
        if not f.valid[y,x]:
            return None
        u,v = f.world(f.x[x], f.y[y])
        return r.probe(float(u),float(v))
    if kind=="spectrogram":
        s = r._spectrum
        row,col = divmod(i,len(s.f))
        return r.probe(s.t[row],s.f[col])
    if kind=="meshField":
        m = r._mesh
        x,y = m.points[m.faces[i]].mean(axis=0)
        return r.probe(x,y)
    if kind=="vectorField":
        return r.probe(*r._entries[1][i,:2])
    if kind in ("violin","ridgeline"):
        shape = r._shapes[i][0]
        q = shape.boundingRect()
        for x,y in ((.5,.5),(.25,.75),(.75,.75),(.5,.88),(.5,.25),(.5,.75)):
            p = q.topLeft()+QPointF(x*q.width(),y*q.height())
            hit = r.hit_test(p) if shape.contains(p) else None
            if hit and hit["dataIndex"]==r._shapes[i][1]:
                return hit


def _named_row(r, i):
    """饼、漏斗和仪表可剔除无效行，漏斗还可以独立排序。"""
    from .series_hierarchy import _parse_named_values
    rows = [(idx,v) for idx,item in enumerate(r.data_view()) for _,v in _parse_named_values([item])]
    if r.opt.get("type")=="funnel":
        order = r.opt.get("sort") or "descending"
        if order in ("descending","ascending"):
            rows.sort(key=lambda pair:pair[1],reverse=order=="descending")
    return rows[i][0]


def _native(r, i):
    kind = r.opt.get("type","line")
    c = r.chart.coord_for(r.opt)
    if kind in ("line","scatter","effectScatter"):
        row = r.data_view()[i]
        x,y = parse_data_point(row,i)
        if c is None or y is None or x is None or isinstance(x,Real) and not isfinite(x):
            return None
        pos = c.map_point(y) if c.kind=="singleAxis" else c.map_point(x,y)
        return dict(pos=pos, value=y, x=x, dataIndex=i)
    if kind in ("bar","pictorialBar"):
        bar = r._bars[i]
        index = bar["index"]
        x, _ = parse_data_point(r.data_view()[index],index)
        return dict(pos=bar["rect"].center(), name=bar["label"], value=bar["y"], dataIndex=index, x=x)
    if kind in ("candlestick","boxplot"):
        node = r._items[i]
        if getattr(r,"_box_style",False):
            from .boxes import info
            return info(r,c,node)
        if hasattr(r,"_quote_groups"):
            from .financial import make_info
            return make_info(r,c,node)
        data = node.get("vals")
        if data is None:
            data = [node[k] for k in ("open","close","low","high")]
        pos = QPointF(node["cx"],c.y_axis.map(data[2 if kind=="boxplot" else 1],c.plot.bottom(),c.plot.top()))
        return dict(pos=pos,value=data,dataIndex=node["index"],x=node["x"])
    if kind=="heatmap":
        cell = r._cells[i]
        if hasattr(r,"_cell_rows"):
            from .cells import info
            return info(r,cell)
        return dict(pos=cell["rect"].center(), name=cell["label"], value=cell["value"], dataIndex=cell["index"])
    if kind=="parallel":
        row = r._rows[i]
        if row["pts"]:
            return dict(pos=row["pts"][0], value=row["values"], dataIndex=row["index"])
    if kind=="themeRiver":
        row, col = divmod(i,len(r._times))
        stream = r._streams[row]
        stamp = r._times[col]
        value = r._matrix.get((stream["name"],stamp))
        if value is not None:
            return dict(pos=(stream["top"][col]+stream["bot"][col])/2, value=value,
                        name=stream["name"], x=stamp)
    if kind=="pie":
        s = r._sectors[i]
        if s["a0"]!=s["a1"]:
            p = r._pt((s["a0"]+s["a1"])*.5,(s["r0"]+s["r1"])*.5)
            return dict(pos=p,name=s["name"],value=s["value"],color=s["color"],dataIndex=_named_row(r,i))
    if kind=="radar":
        row = r._polys[i]
        if row["points"]:
            return dict(pos=row["points"][0], name=row["name"], value=row["values"], dataIndex=i)
    if kind=="funnel":
        row = r._layers[i]
        return dict(pos=row["poly"].boundingRect().center(),name=row["name"],value=row["value"],
                    color=row["color"],dataIndex=_named_row(r,i))
    if kind=="gauge":
        return dict(pos=r._pt(r._value_angle(r._value),r._radius*.85),name=r._entries[0][0],
                    value=r._value,dataIndex=_named_row(r,0))
    if kind in ("sankey","graph"):
        row = r._nodes[i]
        pos = row["pos"] if kind=="graph" else row["rect"].center()
        return dict(pos=pos,name=row["name"],value=row.get("value",i),dataIndex=i)
    if kind in ("tree","treemap","sunburst"):
        node = r._nodes[i]
        if kind=="tree":
            node,pos = node
        elif kind=="treemap":
            pos = node.rect.center()
        else:
            pos = r._pt((node.a0+node.a1)*.5,sum(r._ring(node.level))*.5)
        return dict(pos=pos,name=node.name,value=node.value)
    if kind=="lines":
        row = r._segments[i]
        pos = row["p0"]
        if "path" in row:
            from .routes import at
            pos = at(row,.5)
        return dict(pos=pos,name=row["name"],value=row["value"],dataIndex=row["index"])
    if kind=="map":
        name,poly = r._polys[i]
        if hasattr(r,"_region_hits"):
            return dict(r._region_hits[name])
        return dict(pos=poly.boundingRect().center(),name=name,value=r._value_map().get(name))


def point(r, i):
    if not 0<=i<slots(r):
        return None
    info = _layer(r,i) if direct(r) else _native(r,i)
    if not info:
        return None
    pos = info.get("pos")
    if pos is None:
        return None
    c = r.chart.coord_for(r.opt)
    rect = c.plot if isinstance(c,GridCoord) and getattr(r,"grid",True) else r.chart.rect().toRectF()
    if not rect.adjusted(-1,-1,1,1).contains(pos):
        return None
    row = info.get("dataIndex")
    if isinstance(row,int):
        record = _at(r.data_view(),row)
        if isinstance(record,dict) and "id" in record:
            info.setdefault("id",record["id"])
    return info
