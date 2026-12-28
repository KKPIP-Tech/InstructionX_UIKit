# -*- coding: utf-8 -*-
"""三维向量图与有向路径共用的箭头几何。读取值始终是原始三分量。"""

from math import isfinite

import numpy as np

from .geometry import Batch, colors_for, series_type, xyz
from .heads import Heads
from .surfaces import unit


def arrows(obj, start, delta, colors, ids, rows, values, opt, *, attributes=None, shafts=True):
    if not len(start):
        return
    tips = start+delta
    length = np.linalg.norm(delta,axis=-1)
    width = (opt.get("lineStyle") or {}).get("width", opt.get("width",2.))
    if shafts:
        obj.batches.append(Batch("line", np.stack((start,tips),axis=1), colors, ids, width,
                                 values,{"rows":rows,"constant":True,"attributes":attributes or {}}))
    if not opt.get("showHead",True):
        return
    if obj.kind=="vectorField3D":
        from .geometry import check_triangles
        check_triangles(opt,len(start)*6)
    direction = unit(delta)
    helper = np.eye(3)[np.argmin(abs(direction),axis=1)]
    left = unit(np.cross(direction,helper))
    up = np.cross(direction,left)
    ratio = opt.get("headRatio",.28)
    slope = opt.get("headSlope",.44)
    if not 0 < ratio <= 1 or not 0 < slope <= 2:
        raise ValueError("headRatio 或 headSlope 超出范围")
    if obj.kind == "vectorField3D" and len(tips) >= 1024:
        radius = (length*ratio*slope)[:,None]
        obj.batches.append(Heads(tips, ratio*delta, left*radius, up*radius, colors, ids, rows,
                                 values, attributes))
        return
    steps = 6
    theta = np.arange(steps)*np.pi*2/steps
    ring = left[:,None]*np.cos(theta)[None,:,None]+up[:,None]*np.sin(theta)[None,:,None]
    rim = tips[:,None]-ratio*delta[:,None]+(length*ratio*slope)[:,None,None]*ring
    facets = np.stack([rim,np.roll(rim,-1,axis=1),np.broadcast_to(tips[:,None],rim.shape)],axis=2)
    group = np.repeat(np.arange(len(delta)),steps)
    obj.batches.append(Batch("triangle",facets.reshape(-1,3,3),colors[group],ids[group],
                     values=values[group] if values is not None else None,
                     meta={"rows":rows[group],"constant":True,
                           "attributes":{k:v[group] for k,v in (attributes or {}).items()}}))


def identities(data,count):
    if "ids" not in data:
        return np.arange(count)
    ids = np.asarray(data["ids"],dtype=object)
    if ids.shape!=(count,) or len(set(ids.tolist()))!=count:
        raise ValueError("ids 需要与位置一一对应且唯一")
    return ids


@series_type("vectorField3D")
def vectors(obj,opt,data,palette):
    if not isinstance(data,dict):
        raise ValueError("需要位置 P 和三分量 U")
    p = xyz(data.get("P",data.get("positions")),"P")
    u = xyz(data.get("U",data.get("vectors")),"U")
    if p.shape!=u.shape:
        raise ValueError("P 和 U 形状不同")
    n = len(p)
    ids = identities(data,n)
    valid = np.asarray(data.get("valid",np.ones(n,bool)),bool)
    if valid.shape!=(n,):
        raise ValueError("valid 需要与位置一一对应")
    if "layers" in opt:
        layer = np.asarray(data.get("layers",p[:,2]))
        if layer.shape!=(n,):
            raise ValueError("layers 需要每个采样点一个层号")
        valid = valid & np.isin(layer,opt["layers"])
    if not np.any(valid):
        return
    size = opt.get("length",1.)
    anchor = opt.get("anchor","base")
    if anchor not in ("base","center","tip") or not isfinite(size) or size<=0:
        raise ValueError("锚点或箭长无效")
    magnitude = np.linalg.norm(u,axis=1)
    rows = np.flatnonzero(valid)
    reference = opt.get("reference",float(magnitude[valid].max()) or 1.)
    if not isfinite(reference) or reference <= 0:
        raise ValueError("reference 需要为正")
    colors,obj.scale = colors_for(opt,magnitude[rows],len(rows),palette,obj.index)
    equal = opt.get("equalLength",False)
    lengths = (unit(u) if equal else u/reference)*size
    starts = p-lengths*{"base":0., "center":.5, "tip":1.}[anchor]
    active = magnitude[rows]>0.
    which = rows[active]
    obj.meta.update(positions=p,vectors=u,magnitudes=magnitude,zeroRows=rows[~active],
                    legend=opt.get("legend", "‖u‖ → 1" if equal else f"{reference:g} → {size:g}"))
    if opt.get("showZero",True) and (~active).any():
        zero = rows[~active]
        obj.batches.append(Batch("point",p[zero,None],colors[~active],ids[zero],
                                 opt.get("zeroSize",4.),u[zero],{"rows":zero,"constant":True,
                                 "attributes":{"position":p[zero],"magnitude":magnitude[zero]}}))
    arrows(obj,starts[which],lengths[which],colors[active],ids[which],which,u[which],opt,
           attributes={"position":p[which],"magnitude":magnitude[which]})
