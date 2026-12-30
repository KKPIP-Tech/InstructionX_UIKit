# -*- coding: utf-8 -*-
"""三维张量和协方差椭球。保留各自的符号、分量顺序、基底和样本数。"""

from copy import deepcopy
from math import isfinite
import numpy as np

from ...theme import T
from ..frames import ordinal
from ..primitives import ink
from ..tensors import Axes, symmetric
from .geometry import Batch, colors_for, series_type, xyz
from .vectors import identities
from .surfaces import grid_indices, unit


ORDER = ("xx","xy","xz","yy","yz","zz")


def matrices(data, count, cov):
    if cov:
        m = np.asarray(data.get("covariance"),float)
        if (m.shape!=(count,3,3) or not np.isfinite(m).all()
                or not np.allclose(m,m.transpose(0,2,1),atol=1.e-12,rtol=1.e-10)):
            raise ValueError("协方差矩阵需要有限且对称")
        return (m+m.transpose(0,2,1))*.5
    order = tuple(data.get("order",()))
    if len(order)!=6 or set(order)!=set(ORDER):
        raise ValueError("order 需要声明 xx、xy、xz、yy、yz、zz 六个分量顺序")
    raw = np.asarray(data.get("tensors",data.get("values")),float)
    if raw.shape!=(count,6):
        raise ValueError("每个位置需要六个独立分量")
    m = symmetric(raw[:,[order.index(k) for k in ORDER]],3)
    basis = data.get("basis")
    if isinstance(basis,str) and basis=="world":
        return m
    transform = np.asarray(basis,float)
    if transform.shape not in ((3,3),(count,3,3)) or not np.allclose(
            transform @ transform.swapaxes(-1,-2),np.eye(3),atol=1.e-8,rtol=1.e-8):
        raise ValueError("basis 需要 world 或正交坐标基")
    return transform @ m @ transform.swapaxes(-1,-2)


def sphere(detail):
    longitude = np.arange(detail)*2*np.pi/detail
    latitude = np.linspace(-np.pi/2,np.pi/2,detail//2+1)
    u,v = np.meshgrid(longitude,latitude)
    p = np.stack((np.cos(v)*np.cos(u),np.cos(v)*np.sin(u),np.sin(v)),axis=-1)
    p[[0,-1],:,:2] = 0.
    tris,_ = grid_indices(u.shape,np.ones_like(u,bool),closed=(True,False))
    tris = tris[(tris[:,0]>=detail) | (tris[:,1]>=detail)]
    tris = tris[(tris[:,1]<u.size-detail) | (tris[:,2]<u.size-detail)]
    return p.reshape(-1,3),tris


@series_type("tensor3D")
def tensor(obj,opt,data,palette):
    if not isinstance(data,dict):
        raise ValueError("需要位置和张量数据")
    cov = opt.get("mode")=="covariance"
    pos = xyz(data.get("P",data.get("means")))
    n = len(pos)
    if not n:
        return
    from .geometry import check_triangles
    detail = ordinal(opt.get("detail",16),"detail",6)
    if detail>128:
        raise ValueError("椭球几何超过细分上限")
    check_triangles(opt,2*detail*(detail//2-1)*n)
    ids = identities(data,n)
    mats = matrices(data,n,cov)
    factor = opt.get("factor",1.)
    if not isfinite(factor) or factor<=0:
        raise ValueError("factor 需要正数")
    counts = np.asarray(data.get("counts",np.zeros(n,int)))
    if counts.shape!=(n,) or counts.dtype.kind not in "iu" or (counts<0).any():
        raise ValueError("样本数需要逐组非负整数")
    state = deepcopy(obj.meta.pop("_axes",None)) or Axes()
    dec = state.update(ids,mats,tolerance=opt.get("anisotropy",.025))
    values,axes,defined = dec.values,dec.directions,dec.defined
    if cov and np.any(values < -1.e-10*np.maximum(np.abs(values).max(axis=1,keepdims=True),1.)):
        raise ValueError("协方差矩阵必须半正定")
    lengths = np.sqrt(np.maximum(0.,values)) if cov else abs(values)
    lengths *= factor
    if opt.get("normalize"):
        lengths /= np.where(lengths[:,0:1]>0,lengths[:,0:1]/factor,1.)
    obj.meta.update(axes=dec,lengths=lengths,centers=pos,ids=ids,
                    legend=opt.get("legend",f"{'σ' if cov else 'λ'} × {factor:g}"))
    unit_sphere,faces = sphere(detail)
    colors,obj.scale = colors_for(opt,values[:,0],n,palette,obj.index)
    shape = np.einsum("nij,kj->nki",axes*lengths[:,None,:],unit_sphere)+pos[:,None]
    local = np.broadcast_to(faces,(n,)+faces.shape).reshape(-1,3)
    group = np.repeat(np.arange(n),len(faces))
    triangles = shape[group[:,None],local]
    cross = np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
    keep = np.any(cross!=0,axis=1)
    group, triangles = group[keep],triangles[keep]
    attrs = {"position":pos,"directions":np.where(defined[:,:,None],axes.transpose(0,2,1),0.),
             "defined":defined,"count":counts,"matrix":mats}

    def batch(kind,vertices,color,origins,width=1.,**extra):
        meta = dict(rows=origins,constant=True,
                    attributes={k:v[origins] for k,v in attrs.items()} | extra)
        obj.batches.append(Batch(kind,vertices,color,ids[origins],width,values[origins],meta))

    if len(group) and opt.get("showSurface",True):
        rgba = colors[group]
        if opt.get("shading",True):
            bright = abs(unit(cross[keep]) @ unit(np.array([-.4,-.5,.8])))
            rgba[:,:3] *= (.58+.42*bright)[:,None]
        batch("triangle",triangles,rgba,group)
    if opt.get("showAxes",True):
        group,index = np.nonzero(defined & (lengths>0))
        vectors = axes[group,:,index]*lengths[group,index,None]*1.12
        colors_by_sign = np.array([ink(opt.get(k),T(token)).getRgbF() for k,token in
                                  (("positiveColor","color.success"),("negativeColor","color.danger"))])
        rgba = colors_by_sign[(values[group,index]<0).astype(int)]
        if len(group):
            batch("line",np.stack((pos[group]-vectors,pos[group]+vectors),axis=1),rgba,group,
                  opt.get("axisWidth",2.),axis=index)
    flat = np.flatnonzero(np.count_nonzero(lengths,axis=1)<2)
    if len(flat):
        batch("point",pos[flat,None],colors[flat],flat,opt.get("zeroSize",5.))
    if "section" in opt:
        cut = opt["section"]
        which = np.flatnonzero(ids==cut["id"])
        dim = cut.get("axis",2)
        if len(which)!=1 or dim not in (0,1,2):
            raise ValueError("截面对象或主轴序号无效")
        i = which[0]
        u,v = (dim+1)%3,(dim+2)%3
        t = np.arange(96)*2*np.pi/96
        ring = pos[i] + np.outer(np.cos(t),axes[i,:,u])*lengths[i,u]+np.outer(
                            np.sin(t),axes[i,:,v])*lengths[i,v]
        obj.meta["section"] = ring
        batch("line",np.stack((ring,np.roll(ring,-1,axis=0)),axis=1),
              np.tile(ink(T("color.primary")).getRgbF(),(len(t),1)),np.full(len(t),i),2.)
    if "observations" in data:
        observations = xyz(data["observations"],"observations")
        obj.batches.append(Batch("point",observations[:,None],
                                 np.tile(ink(T("color.text.primary")).getRgbF(),(len(observations),1)),
                                 np.arange(len(observations)),opt.get("pointSize",4.),
                                 meta={"attributes":{"observation":np.arange(len(observations))}}))
