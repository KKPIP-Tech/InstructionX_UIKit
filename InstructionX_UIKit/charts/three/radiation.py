# -*- coding: utf-8 -*-
"""角度网格到方向曲面的映射，保留原始增益、缝合关系与缺测扇区。"""

from math import isfinite

import numpy as np

from ...theme import T
from ..field_data import ordered
from ..primitives import ink
from .geometry import Batch
from .surfaces import faces,grid_indices,_edges


def _segments(obj, xyz, valid, color, width, *, closed=False):
    index = np.arange(len(xyz))
    pairs = np.column_stack((index,np.roll(index,-1)))
    if not closed:
        pairs = pairs[:-1]
    pairs = pairs[np.all(valid[pairs],axis=1)]
    if len(pairs):
        obj.batches.append(Batch("line",xyz[pairs],np.tile(ink(color).getRgbF(),(len(pairs),1)),
                          np.arange(len(pairs)),width,meta={"pickable":False}))


def radiation(obj,opt,data,palette):
    if not isinstance(data,dict):
        raise ValueError("方向图需要 azimuth、elevation 和 gain")
    az = ordered(data["azimuth"],"azimuth")
    el = ordered(data["elevation"],"elevation")
    values = np.asarray(data.get("gain"),float)
    if (len(az)<2 or len(el)<2 or values.shape!=(len(el),len(az))
            or el[0]<-90 or el[-1]>90 or az[-1]-az[0]>360+1.e-9):
        raise ValueError("增益形状或角度范围不正确")
    valid = np.isfinite(values)
    for key in ("valid","mask"):
        if key in data:
            bits = np.asarray(data[key],bool)
            if bits.shape!=values.shape:
                raise ValueError("掩码形状与增益不同")
            valid &= bits if key=="valid" else ~bits
    repeats = abs(az[-1]-az[0]-360.)<=1.e-9
    closed = opt.get("closed",repeats)
    if repeats and closed:
        if not np.array_equal(valid[:,0],valid[:,-1]) or not np.allclose(
                values[valid[:,0],0],values[valid[:,0],-1]):
            raise ValueError("首尾方位重复时增益与有效域必须一致")
        az,values,valid = az[:-1],values[:,:-1],valid[:,:-1]
    if closed and len(az)<3:
        raise ValueError("闭合网格至少需要三个不同方向")
    if not valid.any():
        return
    from .geometry import check_triangles
    check_triangles(opt,2*(len(el)-1)*(len(az)-1+int(bool(closed))))
    mode = opt.get("mapping","linear")
    if mode not in ("linear","dB"):
        raise ValueError("mapping 需要 linear 或 dB")
    maximum = values[valid].max()
    lo = opt.get("floor",0. if mode=="linear" else maximum-40.)
    hi = opt.get("ceiling",max(maximum,lo+1.e-12))
    if not isfinite(lo) or not isfinite(hi) or lo>=hi:
        raise ValueError("增益量程无效")
    if mode=="linear" and (lo<0 or (values[valid]<0).any()):
        raise ValueError("线性增益需要非负量，负分贝请用 dB")
    # 按声明的 dB 量程映射半径，负增益不会翻转方向。
    radii = np.where(valid,np.clip((values-lo)/(hi-lo),0.,1.),0.)
    azimuth,elevation = np.meshgrid(np.radians(az),np.radians(el))
    vec = np.stack((np.cos(azimuth)*np.cos(elevation),np.sin(azimuth)*np.cos(elevation),
                    np.sin(elevation)),axis=2)
    for j in (0,-1):
        if abs(abs(el[j])-90)<1.e-9:
            pole = values[j,valid[j]]
            if len(pole) and not np.allclose(pole,pole[0]):
                raise ValueError("同一极点的有效增益必须一致")
            vec[j,:,:2]=0.
    xyz = vec*radii[...,None]
    triangles,cells = grid_indices(valid.shape,valid,closed=(closed,False))
    coords = xyz.reshape(-1,3)
    at_pole = np.isclose(abs(el),90.,rtol=0,atol=1.e-9)
    for j in np.flatnonzero(at_pole):
        if valid[j].any():
            source = j*len(az)+np.flatnonzero(valid[j])[0]
            triangles[triangles//len(az)==j] = source
    a,b,c = coords[triangles].transpose(1,0,2)
    keep = np.linalg.norm(np.cross(b-a,c-a),axis=1)>1.e-14
    tris,rows = triangles[keep],cells[keep]
    settings = dict(opt, colorScale={"min":lo,"max":hi,"unit":data.get("unit",""),
                                     **(opt.get("colorScale") or {})})
    angles = np.stack((np.degrees(azimuth),np.degrees(elevation)),axis=-1).reshape(-1,2)
    faces(obj,settings,palette,coords,tris,values.ravel(),valid.ravel(),rows,
          attributes={"angles":angles[tris],"gain":values.ravel()[tris]})
    if opt.get("showEdges") and len(tris):
        edges = np.column_stack((tris.ravel(),np.roll(tris,-1,axis=1).ravel()))
        _edges(obj,coords,np.unique(np.sort(edges,axis=1),axis=0),opt)
    peak = int(np.argmax(np.where(valid,values,-np.inf)))
    obj.meta.update(gain=values,radius=radii,valid=valid,angles=angles,peak=peak,
                    legend=opt.get("legend",f"{mode}  [{lo:.4g}, {hi:.4g}] {data.get('unit','')}"))
    if opt.get("showPeak",True):
        obj.batches.append(Batch("point",coords[peak][None,None],np.array([ink(T("color.danger")).getRgbF()]),
                           np.array([peak]),8.,np.array([maximum]),{"rows":np.array([peak]),
                           "attributes":{"angles":angles[peak:peak+1]}}))
    if "azimuthCut" in opt:
        angle = float(opt["azimuthCut"])
        if not isfinite(angle):
            raise ValueError("切面角度无效")
        i = int(np.argmin(abs((az-angle+180)%360-180)))
        _segments(obj,xyz[:,i],valid[:,i],T("color.text.primary"),2.5)
        obj.meta.update(cut=xyz[:,i],cutAzimuth=az[i],cutValid=valid[:,i])
    if opt.get("referenceSphere"):
        t = np.linspace(0.,2.*np.pi,97)
        for shift in range(3):
            trace = np.column_stack((np.cos(t),np.sin(t),np.zeros_like(t)))
            _segments(obj,np.roll(trace,shift,axis=1),np.ones(len(t),bool),T("color.border.strong"),1.)
