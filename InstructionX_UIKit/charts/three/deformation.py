# -*- coding: utf-8 -*-
"""有限元显示层。数据保持物理量，变形系数只参与屏幕几何。"""

from math import isfinite

import numpy as np

from .geometry import series_type, xyz
from .surfaces import _edges, faces
from ..triangles import Triangles
from ..frames import ordinal


def _topology(data):
    cells = np.asarray(data.get("elements",data.get("faces",data.get("F"))))
    if cells.ndim!=2 or cells.shape[1] not in (3,4) or cells.dtype.kind not in "iu":
        raise ValueError("elements 需要三角形或四边形节点下标")
    if cells.shape[1]==3:
        return cells, np.arange(len(cells))
    if np.any(np.diff(np.sort(cells,axis=1),axis=1)==0):
        raise ValueError("四边形不能重复顶点")
    return cells[:,[[0,1,2],[0,2,3]]].reshape(-1,3),np.repeat(np.arange(len(cells)),2)


@series_type("deformation3D")
def deformation(obj,opt,data,palette):
    if not isinstance(data,dict):
        raise ValueError("需要基准网格与位移 U")
    original = xyz(data.get("nodes",data.get("P",data.get("V"))))
    displacement = xyz(data.get("U",data.get("displacement")),"U")
    factor = opt.get("factor",1.)
    if not isfinite(factor) or original.shape!=displacement.shape:
        raise ValueError("系数无效或位移和节点形状不同")
    step = ordinal(data.get("step",0),"step")
    if any(key in data and data[key]!=step for key in ("stressStep","displacementStep")):
        raise ValueError("应力、位移与求解步号不同")
    tris, element = _topology(data)
    if data.get("location","node") not in ("node","vertex","cell","element","face"):
        raise ValueError("location 需要节点或单元")
    cells = data.get("location","node") in ("cell","element","face")
    raw = data.get("values",data.get("stress"))
    if raw is None:
        if cells:
            raise ValueError("单元着色需要单元值")
        raw = np.linalg.norm(displacement,axis=1)
    item = dict(data,vertices=original,faces=tris,values=raw,location="cell" if cells else "node")
    if cells:
        for k in ("values","valid","mask"):
            if k in item:
                field = np.asarray(item[k])
                if field.shape!=(len(np.unique(element)),):
                    raise ValueError(f"{k} 需要与单元数相等")
                item[k] = field[element]
    m = Triangles.read(item,3)
    selected = np.flatnonzero(m.active())
    draw = m.faces[selected]
    ids = np.asarray(data.get("ids",np.arange(len(np.unique(element)))),dtype=object)
    if ids.shape!=(len(np.unique(element)),) or len(set(ids.tolist()))!=len(ids):
        raise ValueError("单元标识需唯一且与拓扑对应")
    changed = original+factor*displacement
    if not np.isfinite(changed).all():
        raise ValueError("变形后位置非有限")
    before = len(obj.batches)
    faces(obj,opt,palette,changed,draw,m.values,m.valid,selected,cells=m.cells,original=original,
          ids=ids[element[selected]],attributes={"elementIndex":element[selected],
          "step":np.full(len(selected),step),"factor":np.full(len(selected),factor)})
    if len(obj.batches)>before:
        batch = obj.batches[-1]
        batch.meta.update(rows=element[selected],interpolate={"displacement":displacement[draw]})
    if opt.get("showEdges",True) or opt.get("showOriginal",True) or opt.get("wireframe"):
        outline = np.asarray(data.get("elements",data.get("faces",data.get("F"))))[np.unique(element[selected])]
        pairs = np.stack([outline.ravel(),np.roll(outline,-1,axis=1).ravel()],axis=1)
        pairs = np.unique(np.sort(pairs,axis=1),axis=0)
        if opt.get("showEdges",True) or opt.get("wireframe"):
            _edges(obj,changed,pairs,opt,pickable=bool(opt.get("wireframe")))
        if opt.get("showOriginal",True):
            _edges(obj,original,pairs,dict(lineStyle={"opacity":.35,"type":"dashed",
                                                    **(opt.get("originalStyle") or {})}))
    obj.meta.update(step=step,original=original,displacements=displacement,
                    legend=opt.get("legend",f"u × {factor:g}   ·   k = {step}"))
