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
    # 八角编码以 x 为最低位。相邻格点沿三个维度依次组成边、面和体。
    bits = inside.astype(np.uint8)
    edge = bits[:,:,:-1] | (bits[:,:,1:]<<1)
    face = edge[:,:-1] | (edge[:,1:]<<2)
    code = face[:-1] | (face[1:]<<4)
    if not volume.full:
        good = volume.valid[sz:ez+1,sy:ey+1,sx:ex+1]
        valid = good[:,:,:-1] & good[:,:,1:]
        valid = valid[:,:-1] & valid[:,1:]
        code[~(valid[:-1] & valid[1:])] = 0
    z,y,x = np.nonzero((code!=0)&(code!=255))
    if len(x)>limit:
        raise ValueError("候选单元数超过 maxTriangles 预算")
    nx,ny,_ = volume.size
    origin = (x+sx+nx*(y+sy+ny*(z+sz)))*8
    states = code[z,y,x]
    groups = []
    for counts,table in _lookup(int(nx),int(ny)):
        rows = counts[states]
        limit -= int(rows.sum())
        if limit < 0:
            raise ValueError("提取结果超过 maxTriangles 预算")
        row,col = np.nonzero(np.arange(6)<rows[:,None])
        groups.append(origin[row,None]+table[states[row],col])
    return np.concatenate(groups),None


def _distinct(edges):
    """小集合与超大格点编号走通用路径。可无损压缩的整数键按稳定序号回填。"""
    if len(edges)<16000 or len(edges)>=2**31 or edges.max()>=2**32:
        return np.unique(edges,return_inverse=True)
    keys = edges.astype(np.uint32)
    order = keys.argsort(kind="stable")
    sorted_keys = keys[order]
    unique = np.empty(len(keys),bool)
    unique[0] = True
    unique[1:] = sorted_keys[1:]!=sorted_keys[:-1]
    mapping = np.empty(len(keys),np.int32)
    mapping[order] = unique.cumsum(dtype=np.int32)-1
    return sorted_keys[unique].astype(np.intp), mapping


def _coordinate_order(points):
    """用高位优先的近似整数键排出候选顺序，按原始浮点数复核并修复冲突区间。"""
    if points.shape[1] < 1024:
        return np.lexsort(points[::-1])
    x,y,z = points
    extent = max(1., float(points.max()))
    # 格点内插结果均非负。为前两轴保留更多位，第三轴只用于区分同列点。
    high = (x*((2**29-1)/extent)).astype(np.uint64)
    key = (high<<35) | ((y*((2**23-1)/extent)).astype(np.uint64)<<12)
    key |= (z*(4095./extent)).astype(np.uint64)
    order = key.argsort()
    a,b,c = x[order],y[order],z[order]
    bad = ((a[1:] < a[:-1]) |
           ((a[1:]==a[:-1]) & ((b[1:] < b[:-1]) |
            ((b[1:]==b[:-1]) & (c[1:] <= c[:-1])))))
    if bad.any():
        # 首轴分桶单调，次序冲突只可能发生在同一桶内。相同坐标保留原顺序。
        buckets = high[order]
        conflict = np.unique(buckets[1:][bad])
        change = np.zeros(len(order)+1, np.int32)
        change[buckets.searchsorted(conflict)] = 1
        change[buckets.searchsorted(conflict, side="right")] -= 1
        slots = np.flatnonzero(change.cumsum(dtype=np.int32))
        rows = np.sort(order[slots])
        order[slots] = rows[np.lexsort((z[rows],y[rows],x[rows]))]
    return order


def indexed(volume, keys, level, sign):
    """阈值穿过格点时会有若干不同边落在同一点，统一交给通用路径处理。"""
    ids, mapping = _distinct(keys.ravel())
    a, direction = ids>>3, ids&7
    nx,ny,_ = volume.size
    z,rest = np.divmod(a,nx*ny)
    y,x = np.divmod(rest,nx)
    if volume.values.flags.c_contiguous:
        offsets = CORNERS.astype(np.intp) @ [1,nx,nx*ny]
        flat = volume.values.ravel()
        va, vb = flat[a], flat[a+offsets[direction]]
    else:
        dx,dy,dz = CORNERS[direction].astype(np.intp).T
        va, vb = volume.values[z,y,x], volume.values[z+dz,y+dy,x+dx]
    fa = sign*(va.astype(float)-level)
    fb = sign*(vb.astype(float)-level)
    if not (np.isfinite(fa).all() and np.isfinite(fb).all() and
            ((fa<0)!=(fb<0)).all()):
        return None
    frac = fa/(fa-fb)
    if frac.min()<1.e-6 or frac.max()>1.-1.e-6:
        return None
    # 浮点运算顺序也按内部点到外部点排列，匹配裁切路径的取整规则。
    inside = fa>=0
    t = fb/(fb-fa)
    ijk = np.empty((3,len(ids)),float)
    for i,base in enumerate((x,y,z)):
        cross = (direction>>i)&1
        ijk[i] = np.where(inside,base+cross*frac,(base+cross)-cross*t)
    np.round(ijk,11,out=ijk)
    order = _coordinate_order(ijk)
    ijk = ijk.T
    reverse = np.empty_like(order)
    reverse[order] = np.arange(len(order))
    indices = reverse[mapping].reshape(-1,3)
    return ijk[order],indices,np.full(len(order),level),np.zeros(len(keys),np.int8),np.zeros(len(keys),np.int32)
