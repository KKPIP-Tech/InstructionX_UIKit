# -*- coding: utf-8 -*-
"""稀疏体素。占用、零值和缺测单独处理，以格点为稳定身份。"""

from collections.abc import Mapping
from math import isfinite
from numbers import Real

import numpy as np

from ...theme import T
from ..field_data import finite_array
from ..frames import rows
from ..primitives import ink
from .geometry import Batch, colors_for, series_type
from .solids import CORNERS, FACES, boxes
from .volume_data import Calibration


_OFFSETS = np.repeat(np.eye(3, dtype=np.int64), 2, axis=0) * np.tile([-1, 1], 3)[:,None]


def _key(row):
    if len(row) != 3 or any(not isinstance(x, Real) or isinstance(x, bool) or not isfinite(x)
                            or int(x) != x or abs(x) > 2**50 for x in row):
        raise ValueError("体素索引需要三个精确整数")
    return tuple(map(int, row))


def _records(records):
    result = {}
    for row in rows(records):
        if len(row) != 4:
            raise ValueError("体素记录需要 i、j、k 和属性")
        key = _key(row[:3])
        if key in result:
            raise ValueError("体素索引不能重复")
        val = row[3]
        if not isinstance(val, str) and (not isinstance(val, Real) or not isfinite(val)):
            raise ValueError("体素值需要有限标量或类别")
        result[key] = val.item() if isinstance(val, np.generic) else val
    return result


def revise_voxels(data, patch):
    """同一版内按格点增删，格点属性可覆盖。非法删除和重复操作整批拒绝。"""
    mapped = isinstance(data, Mapping)
    current = _records(data["voxels"] if mapped else data)
    replace = _records(patch.get("voxels", []))
    remove = [_key(row) for row in rows(patch.get("remove", []))]
    if (not replace and not remove or len(set(remove)) != len(remove)
            or set(remove) & replace.keys() or not set(remove) <= current.keys()):
        raise ValueError("体素增删为空、冲突或试图删除空单元")
    for key in remove:
        del current[key]
    current.update(replace)
    result = [[*k,v] for k,v in current.items()]
    return dict(data, voxels=result) if mapped else result


def _inside(ijk, box):
    bounds = finite_array(box, "box", 2)
    if bounds.shape != (2,3) or (bounds[1]<bounds[0]).any():
        raise ValueError("裁切边界需要 [最小索引,最大索引]")
    return np.all((ijk >= bounds[0]) & (ijk <= bounds[1]), axis=1)


def _exposure(keys, old, gap):
    # 缓存只持有上一版的六面可见性，不持有上一组几何。
    if gap:
        return dict.fromkeys(keys,(True,)*6),len(keys)
    changed = old.keys() ^ keys
    altered = set(changed)
    for k in changed:
        altered.update(map(tuple, _OFFSETS+k))
    flags = dict.fromkeys(keys)
    count = 0
    for k in keys:
        if k in altered:
            flags[k] = tuple(tuple(n) not in keys for n in _OFFSETS+k)
            count += 1
        else:
            flags[k] = old[k]
    return flags, count


def _grid(obj, centers, corners, exposed, opt, gap):
    cell, side = np.nonzero(exposed)
    face = FACES[side]
    segments = np.stack([face,np.roll(face,-1,axis=1)],axis=2)
    edges = corners[cell[:,None,None],segments].reshape(-1,2,3)
    if not gap:
        code = centers[cell[:,None,None]]*2+(CORNERS[segments]*2-1).astype(np.int64)
        code = code.reshape(-1,2,3)
        reverse = np.any(code[:,0] > code[:,1],axis=1)
        code[reverse] = code[reverse,::-1]
        keep = np.unique(code.reshape(-1,6),axis=0,return_index=True)[1]
        edges = edges[keep]
    line = opt.get("lineStyle") or {}
    color = ink(line.get("color"),T("color.text.primary"),line.get("opacity",.45))
    obj.batches.append(Batch("line",edges,np.tile(color.getRgbF(),(len(edges),1)),
                             np.arange(len(edges)),line.get("width",1.),
                             meta={"pickable":False,"pattern":line.get("type","solid")}))


@series_type("voxel3D")
def voxels(obj,opt,data,palette):
    source = data if isinstance(data,dict) else {}
    cal = Calibration({**opt,**source})
    records = _records(source.get("voxels",data))
    previous = obj.meta.pop("_previous",{})
    if not records:
        return
    ijk = np.asarray(list(records),np.int64)
    raw = list(records.values())
    keep = np.ones(len(raw),bool)
    if "clipBox" in opt:
        keep &= _inside(ijk,opt["clipBox"])
    for hole in opt.get("excludeBoxes",()):
        keep &= ~_inside(ijk,hole)
    gap = float(opt.get("gap",0.))
    if not 0. <= gap < 1.:
        raise ValueError("体素间隙应在 [0,1) 范围")
    categories = opt.get("categories")
    if categories is not None:
        if not isinstance(categories,Mapping) or any(x not in categories for x in raw):
            raise ValueError("每种体素类别都需要一个颜色")
        show = set(opt.get("showCategories",categories))
        if not show <= categories.keys():
            raise ValueError("筛选列表含未知类别")
        keep &= np.asarray([v in show for v in raw])
        if "threshold" in opt:
            raise ValueError("类别体素应按类别筛选")
        values = np.asarray(raw,dtype=object)
        colors = np.array([ink(categories[v],opacity=opt.get("opacity",1.)).getRgbF() for v in raw])
    else:
        values = finite_array(raw,"values",1)
        if "threshold" in opt:
            lo,hi = finite_array(opt["threshold"],"threshold",1)
            if lo>hi:
                raise ValueError("体素阈值上下界倒置")
            keep &= (values>=lo) & (values<=hi)
        style = dict({"unit":cal.unit},**opt)
        colors,obj.scale = colors_for(style,values,len(raw),palette,obj.index)
    keep &= colors[:,3]>0
    active = ijk[keep]
    ids = list(map(tuple,active.tolist()))
    old = previous.get("exposed",{}) if not previous.get("gap") else {}
    exposed, count = _exposure(set(ids),old,gap)
    obj.meta.update(exposed=exposed,gap=gap,rebuilt=count,occupied=len(records),
                    visible=len(ids),calibration=cal)
    if not ids:
        return
    from .geometry import check_triangles
    flags = np.asarray([exposed[k] for k in ids])
    check_triangles(opt,2*int(np.count_nonzero(flags)))
    corners = cal.world(active[:,None,:]+(CORNERS-.5)*(1.-gap))
    keys = np.empty(len(ids),object)
    keys[:] = ids
    boxes(obj,corners,colors[keep],keys,np.flatnonzero(keep),values[keep],exposed=flags,
          shade=opt.get("shading",True))
    body = obj.batches[-1]
    body.meta["attributes"]["voxel"] = ijk[body.meta["rows"]]
    if opt.get("showEdges"):
        _grid(obj,active,corners,flags,opt,gap)
