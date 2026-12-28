# -*- coding: utf-8 -*-
"""未剖切的单阈值等值面。用全局格点编号和三位方向标识共享边，每条边只求交一次。"""

from functools import lru_cache

import numpy as np

from .solids import CORNERS


@lru_cache(maxsize=4)
def _lookup(nx, ny):
    from .isosurfaces import _BITS, _ENDS, _TETS, _TWO

    # 六个四面体绕序相同。不碰格点的交面朝向只由顶点符号决定。
    edge = _ENDS.copy()
    a,b = edge.transpose(2,0,1)
    p,q = CORNERS[_TETS[0,a]], CORNERS[_TETS[0,b]]
    middle = (p+q)*.5
    n = np.cross(middle[:,1]-middle[:,0], middle[:,2]-middle[:,0])
    reverse = ((q[:,0]-p[:,0])*n).sum(axis=1)<0
    for case in np.flatnonzero(reverse):
        count = 4 if _TWO[case] else 3
        edge[case,:count] = edge[case,:count][::-1]
    offsets = CORNERS.astype(np.intp) @ [1,nx,nx*ny]
    masks = np.arange(256)[:,None,None]
    cases = ((masks >> _TETS)&1) @ _BITS
    endpoints = _TETS[np.arange(6)[None,:,None,None],edge[cases]]
    lo = endpoints.min(axis=-1)
    hi = endpoints.max(axis=-1)
    # 边的两端在各轴上都单调。低三位标记沿哪些轴走一步。
    codes = offsets[lo]*8+(hi-lo)
    result = []
    for valid,cols in (((cases>0)&(cases<15)&~_TWO[cases],[0,1,2]),
                       (_TWO[cases],[0,1,2]),(_TWO[cases],[0,2,3])):
        counts = valid.sum(axis=1)
        table = np.empty((256,6,3),np.intp)
        rows,tets = np.nonzero(valid)
        table[rows,valid.cumsum(axis=1)[rows,tets]-1] = codes[rows,tets][:,cols]
        result.append((counts,table))
    return result


def cells(volume, start, end, level, sign, limit):
    sx,sy,sz = start
    ex,ey,ez = end
    raw = volume.values[sz:ez+1,sy:ey+1,sx:ex+1]
    inside = raw>=level if sign==1 else raw<=level
    if not inside.any() or inside.all():
        return np.empty((0,3),np.intp),None
    code = np.zeros(tuple(s-1 for s in raw.shape),np.uint8)
    valid = None
    if not volume.full:
        good = volume.valid[sz:ez+1,sy:ey+1,sx:ex+1]
        valid = np.ones_like(code,dtype=bool)
    for i,(x,y,z) in enumerate(CORNERS.astype(np.intp)):
        corner = (slice(z,z+code.shape[0]),slice(y,y+code.shape[1]),slice(x,x+code.shape[2]))
        code |= inside[corner].astype(np.uint8)<<i
        if valid is not None:
            valid &= good[corner]
    if valid is not None:
        code[~valid] = 0
    z,y,x = np.nonzero((code!=0)&(code!=255))
    if len(x)>limit:
        raise ValueError("候选单元数超过 maxTriangles 预算")
    nx,ny,_ = volume.size
    origin = (x+sx+nx*(y+sy+ny*(z+sz)))*8
    states = code[z,y,x]
    groups = []
    for counts,table in _lookup(int(nx),int(ny)):
        row,col = np.nonzero(np.arange(6)<counts[states,None])
        groups.append(origin[row,None]+table[states[row],col])
    return np.concatenate(groups),None


def indexed(volume, keys, level, sign):
    """阈值穿过格点时会有若干不同边落在同一点，统一交给通用路径处理。"""
    ids, mapping = np.unique(keys.ravel(),return_inverse=True)
    a = ids>>3
    delta = CORNERS[ids&7]
    nx,ny,_ = volume.size
    z,rest = np.divmod(a,nx*ny)
    y,x = np.divmod(rest,nx)
    lo = np.column_stack((x,y,z))
    hi = lo+delta.astype(np.intp)
    fa = sign*(volume.values[z,y,x].astype(float)-level)
    fb = sign*(volume.values[tuple(hi.T[::-1])].astype(float)-level)
    if not (np.isfinite(fa).all() and np.isfinite(fb).all() and
            ((fa<0)!=(fb<0)).all()):
        return None
    frac = fa/(fa-fb)
    if frac.min()<1.e-6 or frac.max()>1.-1.e-6:
        return None
    # 浮点运算顺序也按内部点到外部点排列，匹配裁切路径的取整规则。
    inside = fa>=0
    ijk = np.round(np.where(inside[:,None],lo+delta*frac[:,None],
                            hi-delta*(fb/(fb-fa))[:,None]),11)
    order = np.lexsort(ijk.T[::-1])
    reverse = np.empty_like(order)
    reverse[order] = np.arange(len(order))
    indices = reverse[mapping].reshape(-1,3)
    return ijk[order],indices,np.full(len(order),level),np.zeros(len(keys),np.int8),np.zeros(len(keys),np.int32)
