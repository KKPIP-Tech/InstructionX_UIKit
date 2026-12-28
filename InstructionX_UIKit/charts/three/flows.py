# -*- coding: utf-8 -*-
"""宿主积分的流线及平行移动截面的流管。不跨路径边界、无效点和零长段。"""

from math import isfinite, sqrt
from numbers import Integral

import numpy as np

from .geometry import Batch, colors_for, positions, series_type
from .surfaces import unit
from .vectors import arrows
from ..frames import ordinal


def _runs(vertices, valid, offsets):
    n = len(vertices)
    if any(not isinstance(i, Integral) or not 0<=i<=n for i in offsets) or any(
            a>=b for a,b in zip(offsets,offsets[1:])):
        raise ValueError("offsets 必须在范围内严格递增")
    if n<2:
        return
    # 相邻点均有效、不同，且下一点没有开启新路径时，才允许连成一段。
    connected = valid[:-1] & valid[1:] & np.any(vertices[1:]!=vertices[:-1],axis=1)
    if offsets:
        split = np.asarray(offsets,dtype=np.intp)
        connected[split[(split>0)&(split<n)]-1] = False
    edges = np.flatnonzero(np.diff(np.r_[False,connected,False]))
    for start,stop in edges.reshape(-1,2):
        yield np.arange(start,stop+1)


def transport(points):
    """最小旋转平行移动截面。共线时复用原法向，折返处使用外向切线。"""
    steps = unit(np.diff(points,axis=0))
    tangent = np.vstack((steps[0],unit(steps[1:]+steps[:-1]),steps[-1]))
    singular = np.all(tangent==0,axis=1)
    tangent[singular] = np.vstack((steps,steps[-1]))[singular]
    normal = np.zeros_like(tangent)
    normal[0] = unit(np.cross(tangent[0],np.eye(3)[np.argmin(abs(tangent[0]))]))
    # 轴角只依赖相邻切向，批量求出后才按路径顺序推进法向。保留折返和投影校正。
    axes = np.cross(tangent[:-1],tangent[1:])
    cosines = np.clip(np.einsum("ij,ij->i",tangent[:-1],tangent[1:]),-1.,1.)
    x,y,z = normal[0].tolist()
    for i, ((a,b,c),(u,v,w),cosine) in enumerate(zip(
            axes.tolist(),tangent[1:].tolist(),cosines.tolist()),1):
        if cosine>-1+1.e-10:
            p,q,r = b*z-c*y,c*x-a*z,a*y-b*x
            scale = 1./(1.+cosine)
            x += p+(b*r-c*q)*scale
            y += q+(c*p-a*r)*scale
            z += r+(a*q-b*p)*scale
        along = x*u+y*v+z*w
        x,y,z = x-along*u,y-along*v,z-along*w
        length = sqrt(x*x+y*y+z*z)
        if length:
            x,y,z = x/length,y/length,z/length
        normal[i] = x,y,z
    return tangent,normal,np.cross(tangent,normal)


def rings(obj, opt, rows, p, rad, colors, values, ids):
    sides = ordinal(opt.get("sides",12),"sides",3)
    if sides>128:
        raise ValueError("截面边数过多")
    tangents,a,b = transport(p[rows])
    obj.meta["frames"].append((tangents,a,b))
    phases = np.arange(sides)*np.pi*2/sides
    rim = rad[rows,None,None]*(a[:,None]*np.cos(phases)[None,:,None]+b[:,None]*np.sin(phases)[None,:,None])
    ring = p[rows,None]+rim
    i,j = np.indices((len(rows)-1,sides))
    k = (j+1)%sides
    index = np.stack((i*sides+j,i*sides+k,(i+1)*sides+k,(i+1)*sides+j),axis=-1).reshape(-1,4)
    triangles = index[:,[[0,1,2],[0,2,3]]].reshape(-1,3)
    normals = unit(rim).reshape(-1,3)
    mesh = ring.reshape(-1,3)
    mapping = np.repeat(rows,sides)
    if opt.get("caps",True):
        j = np.arange(sides)
        k = (j+1)%sides
        head = np.column_stack((np.full(sides,len(mesh)),k,j))
        bottom = (len(rows)-1)*sides
        tail = np.column_stack((np.full(sides,len(mesh)+1),bottom+j,bottom+k))
        triangles = np.vstack((triangles,head,tail))
        mesh = np.vstack((mesh,p[rows[[0,-1]]]))
        mapping = np.r_[mapping,rows[0],rows[-1]]
        normals = np.vstack((normals,-tangents[0],tangents[-1]))
    group = mapping[triangles]
    rgba = colors[group]
    if opt.get("shading",True):
        light = unit(np.array([-.4,-.5,.8]))
        rgba[...,:3] *= (.58+.42*abs(normals[triangles]@light))[...,None]
    src = group[:,0]
    obj.batches.append(Batch("triangle",mesh[triangles],rgba,ids[src],values=values[group],
                             meta={"rows":src,"source":p[group],"attributes":{
                             "segment":group,"radius":rad[src]}}))


@series_type("streamline3D")
def flow(obj,opt,data,palette):
    config = data if isinstance(data,dict) else {}
    p, values, ids, valid, _ = positions(data,line=True)
    rad = np.asarray(config.get("radii",opt.get("radius",.04)),float)
    if rad.ndim==0:
        rad = np.full(len(p),float(rad))
    if rad.shape!=(len(p),) or not np.isfinite(rad).all() or np.any(rad<=0):
        raise ValueError("每个截面需要有限正半径")
    if values is None:
        values = rad if opt.get("mode")=="tube" else np.zeros(len(p))
    if "fieldRevision" in config:
        obj.meta["fieldRevision"] = ordinal(config["fieldRevision"],"fieldRevision")
    runs = list(_runs(p,valid,list(config.get("offsets",opt.get("offsets",())))))
    obj.meta.update(runs=runs,length=0.,frames=[])
    if not runs:
        return
    rgba = np.zeros((len(p),4),np.float32)
    rgba[valid],obj.scale = colors_for(opt,values[valid] if "values" in config or opt.get("mode")=="tube"
                                       or np.any(values) else None, int(valid.sum()),palette,obj.index)
    width = (opt.get("lineStyle") or {}).get("width",opt.get("width",2.))
    interval = ordinal(opt.get("arrowInterval",16),"arrowInterval",1)
    arrow_size = opt.get("arrowLength")
    if arrow_size is not None and (not isfinite(arrow_size) or arrow_size<=0):
        raise ValueError("箭长需要正数")
    from .geometry import check_triangles
    total = 0
    if opt.get("mode")=="tube":
        sides = ordinal(opt.get("sides",12),"sides",3)
        caps = int(bool(opt.get("caps",True)))
        total += sum((len(run)-1+caps)*2*sides for run in runs)
    if opt.get("direction",opt.get("mode")!="tube") and opt.get("showHead",True):
        for run in runs:
            size = len(run)-1
            total += 6*len(range(min(interval//2,size//2),size,interval))
    check_triangles(opt,total)
    seeds, vectors, markers = [],[],[]
    for run in runs:
        row = run[:-1]
        vec = np.diff(p[run],axis=0)
        obj.meta["length"] += float(np.linalg.norm(vec,axis=1).sum())
        if opt.get("mode")=="tube":
            rings(obj,opt,run,p,rad,rgba,values,ids)
        else:
            pairs = np.column_stack((row,row+1))
            obj.batches.append(Batch("line",p[pairs],rgba[pairs],ids[row],width,values[pairs],
                               {"rows":row,"attributes":{"segment":pairs}}))
        seeds.append(run[0])
        if opt.get("direction",opt.get("mode")!="tube"):
            sample = np.arange(min(interval//2,len(row)//2),len(row),interval)
            markers.extend(row[sample])
            vectors.extend(vec[sample])
    if markers:
        sl = np.array(markers)
        vec = np.asarray(vectors)
        if arrow_size is not None:
            vec = unit(vec)*arrow_size
        arrows(obj,p[sl],vec,rgba[sl],ids[sl],sl,values[sl],dict(opt,headRatio=.72),shafts=False)
    if opt.get("showSeed"):
        sl = np.asarray(seeds)
        obj.batches.append(Batch("point",p[sl,None],rgba[sl],ids[sl],opt.get("seedSize",6.),
                           values[sl],{"rows":sl}))
    if opt.get("mode")=="tube":
        obj.meta["legend"] = opt.get("legend",f"r ∈ [{rad.min():.4g}, {rad.max():.4g}]")
    if "fieldRevision" in obj.meta:
        for batch in obj.batches:
            batch.meta.setdefault("attributes",{})["fieldRevision"] = np.broadcast_to(
                obj.meta["fieldRevision"],(len(batch.ids),))
