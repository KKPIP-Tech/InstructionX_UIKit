# -*- coding: utf-8 -*-
"""三维源数据读数与独立导出。表格只持有指定版本的数据，逐行解释，不抓屏。"""

from copy import deepcopy
from numbers import Real
from math import isfinite

import numpy as np

from ...i18n import tr
from .. import frames
from ..field_data import Field
from ..table import DataTable, _Rows
from .geometry import empty
from .volume_data import Calibration, Volume


def _sources(view, scope, series):
    if scope != "raw":
        raise ValueError("三维表格只支持原始数据 raw")
    index = None if series is None else frames._index(view, series)
    if series is not None and index is None:
        raise KeyError(series)
    for obj in view._objects:
        if index is not None and index != obj.index:
            continue
        opt = view._option["series"][obj.index]
        source = obj.meta.get("sourceIndex", obj.index)
        data = view._option["series"][source].get("data")
        item = dict(seriesIndex=obj.index, sourceSeriesIndex=source, type=obj.kind, name=obj.name,
                    visible=opt.get("visible", True), selection="raw",
                    sourceGeneration=view._frames.source_generation(source),
                    revision=view._frames.version(source), sourceOffset=view._frames.offset(source))
        yield item, opt, data, obj.meta


def snapshot(view, scope, series):
    result, memo = [], {}
    for item, opt, data, _ in _sources(view, scope, series):
        item["data"] = deepcopy(data, memo)
        item["config"] = deepcopy({k:v for k,v in opt.items() if k!="data"}, memo)
        result.append(item)
    return dict(scope=scope, generation=view._frames.display_generation(), lastFrame=view._frames.display_frame(),
                series=result, cameraRevision=view.camera.revision, camera=view.camera.snapshot(),
                grid3D=deepcopy(view._option.get("grid3D", {})))


def _matrix(data, key, i, j):
    if "valid" in data and not data["valid"][j][i] or "mask" in data and data["mask"][j][i]:
        return None
    return data[key][j][i]


def _samples(item, opt, raw, meta):
    """生成小型描述和索引函数。长数组来自已接收的不可变快照。"""
    if empty(raw):
        return
    kind, mode = item["type"], opt.get("mode")
    d = raw if isinstance(raw,dict) else {}
    offset = item["sourceOffset"]

    def at(i, key="ids"):
        return d[key][i] if key in d else i+offset

    if kind=="surface3D":
        f = meta.get("field") or Field.read(raw)
        def surface(row):
            j,i = divmod(row,len(f.x))
            x,y = f.source(i,j)
            return (i,j), f.world(f.x[x],f.y[y]), f.values[y,x] if f.valid[y,x] else None
        yield f.valid.size, surface
    elif kind in ("slice3D","isosurface3D","volume3D"):
        v = meta.get("volume") or Volume(raw)
        def volume(row):
            kj,i = divmod(row,int(v.size[0]))
            k,j = divmod(kj,int(v.size[1]))
            return (i,j,k), v.world((i,j,k)), v.values[k,j,i] if v.valid[k,j,i] else None
        yield v.valid.size, volume
    elif kind=="voxel3D":
        cal = Calibration({**opt,**d})
        voxels = d.get("voxels",raw)
        def voxel(row):
            a = voxels[row]
            return a[:3], cal.world(a[:3]), a[3]
        yield len(voxels), voxel
    elif kind=="line3D" and mode=="waterfall":
        freq = d["f"] if d else opt["frequency"]
        def waterfall(row):
            j,i = divmod(row,len(freq))
            time = d["t"][j] if d else raw[j][0]
            return (j+offset,i), (time,freq[i]), d["A"][j][i] if d else raw[j][i+1]
        yield (len(d["t"]) if d else len(raw))*len(freq), waterfall
    elif kind=="line3D" and mode=="ribbon":
        def ribbon(i):
            left,right = (d["L"][i],d["R"][i]) if d else np.asarray(raw[i]).reshape(2,3)
            return i+offset, left, right
        yield len(d["L"]) if d else len(raw), ribbon
    elif kind in ("scatter3D","line3D","streamline3D"):
        points = d.get("vertices",d.get("points",raw))
        def point(i):
            p = points[i]
            ix = at(i)
            if p is None:
                return ix,None,None
            if isinstance(p,dict):
                ix = p.get("id",i+offset)
                p = p.get("value",p.get("position",[p.get(k) for k in "xyz"]))
            if p is None:
                return ix,None,None
            if kind!="scatter3D" and len(p)==4:
                xyz, value = p[1:],p[0]
            else:
                xyz, value = p[:3], p[3] if len(p)>3 else None
                if len(p)>=6:
                    ix = p[5]
            if "values" in d:
                value = d["values"][i]
            elif value is None and "radii" in d and np.ndim(d["radii"]):
                value = d["radii"][i]
            return ix, xyz, value
        yield len(points), point
    elif kind=="bar3D":
        bars = d.get("bars",raw)
        def bar(i):
            a = bars[i]
            if isinstance(a,dict):
                ix = a.get("id",i+offset)
                a = a.get("value",[a.get(k) for k in ("x","y","base","top")])
            else:
                ix = i+offset
            return ix, a[:2], a[2:]
        yield len(bars), bar
    elif kind=="mesh3D" and mode=="radiation":
        az,el = d["azimuth"],d["elevation"]
        def radiation(row):
            j,i = divmod(row,len(az))
            return (i,j), (az[i],el[j]), _matrix(d,"gain",i,j)
        yield len(az)*len(el), radiation
    elif kind in ("mesh3D","deformation3D"):
        deform = kind=="deformation3D"
        points = d.get("nodes",d.get("vertices",d.get("P",d.get("V"))))
        faces = d.get("elements",d.get("faces",d.get("triangles",d.get("F"))))
        values = d.get("values",d.get("stress"))
        cells = d.get("location") in ("cell","element","face")
        def vertex(i):
            pos = points[i]
            value = None if cells or values is None else values[i]
            if deform:
                u = d.get("U",d.get("displacement"))[i]
                value = u if value is None else (*u,value)
            return i, pos, value
        def face(i):
            return at(i), faces[i], values[i] if cells and values is not None else None
        yield len(points), vertex
        yield len(faces), face
    elif kind=="vectorField3D":
        p,u = d.get("P",d.get("positions")),d.get("U",d.get("vectors"))
        def vector(i):
            return at(i), p[i], u[i] if "valid" not in d or d["valid"][i] else None
        yield len(p), vector
    elif kind=="tensor3D":
        p = d.get("P",d.get("means"))
        values = d.get("covariance",d.get("tensors",d.get("values")))
        yield len(p), lambda i: (i,p[i],np.ravel(values[i]))
        if "observations" in d:
            yield len(d["observations"]), lambda i: (i,d["observations"][i],None)
    elif kind=="network3D":
        def node(i):
            a = d["nodes"][i]
            pos = a.get("position",a.get("xyz",[a.get(k) for k in "xyz"]))
            return a["id"], pos, a.get("value",a.get("group"))
        def edge(i):
            a = d["edges"][i]
            return a.get("id",i), (a["source"],a["target"]), a.get("weight")
        yield len(d.get("nodes",())), node
        yield len(d.get("edges",())), edge


def _format(value, unit=""):
    if isinstance(value, (tuple,list,np.ndarray)):
        parts = [_format(v,unit[i] if isinstance(unit,(tuple,list)) and i<len(unit) else "")
                 for i,v in enumerate(value)]
        text = ", ".join(parts)
    elif value is None or isinstance(value,Real) and not isfinite(value):
        return "—"
    elif isinstance(value,(float,np.floating)):
        text = f"{value:.9g}" if value else "0"
    else:
        text = str(value)
    return text+" "+unit if isinstance(unit,str) and unit else text


class _SpatialRows(_Rows):
    def load(self, chart, scope, series):
        groups, ends = [], []
        for item,opt,raw,meta in _sources(chart,scope,series):
            unit = raw.get("unit", "") if isinstance(raw,dict) else ""
            axes = raw.get("axisUnits",()) if isinstance(raw,dict) else ()
            if not axes and item["type"] != "network3D":
                axes = chart._option.get("grid3D", {}).get("axisUnits", ())
            if opt.get("mode")=="radiation":
                axes = ("°","°")
            labels = {"mesh3D":("vertices","faces"), "deformation3D":("vertices","faces"),
                      "network3D":("nodes","edges"), "tensor3D":("tensors","samples")}
            parts = labels.get(item["type"],()) if opt.get("mode")!="radiation" else ()
            for n,(count,read) in enumerate(_samples(item,opt,raw,meta)):
                group = parts[n] if parts else ""
                config = (read, axes if group!="faces" else (), unit or opt.get("unit") or opt.get("sizeUnit",""))
                groups.append((dict(item, group=group),config))
                ends.append(int(count)+(ends[-1] if ends else 0))
        state = chart._frames
        self.replace(groups,ends,(state.display_generation(),state.display_frame(),chart.camera.revision))

    def _series_label(self, item):
        suffix = " · "+tr(self.parent(),"chart.table_"+item["group"]) if item["group"] else ""
        return item["name"]+suffix

    @staticmethod
    def _entry(item,row,config):
        read, axes, unit = config
        index,pos,value = read(row)
        source = ", ".join(map(str,index)) if isinstance(index,(list,tuple,np.ndarray)) else str(index)
        return source, _format(pos,axes), _format(value,unit)


class SpatialTable(DataTable):
    _model_type = _SpatialRows

    @staticmethod
    def _caption(chart):
        return chart.accessibleName()
