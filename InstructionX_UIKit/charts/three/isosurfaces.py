# -*- coding: utf-8 -*-
"""分块等值面。相邻立方体采用一致的四面体剖分，封口和主体共享求交规则。"""

from itertools import product

import numpy as np

from ..field_data import finite_array, ordered
from ..frames import ordinal
from .geometry import series_type
from .slices import source_volume
from .solids import CORNERS, FACES
from .surfaces import faces, _edges
from .volume_data import triple
from . import iso_edges


_TETS = np.array([[0,1,3,7], [0,3,2,7], [0,2,6,7],
                  [0,6,4,7], [0,4,5,7], [0,5,1,7]])
_BITS = np.array([1,2,4,8])
_EMPTY = np.empty((0,3,4))


def _mix(a, b, fa, fb):
    t = fa/(fa-fb)
    return a + (b-a)*t[...,None]


def _case_tables():
    # 一个、两个或三个顶点在内，对应三角形、四边形、三角形。
    edges = np.zeros((16, 4, 2), dtype=np.intp)
    two = np.zeros(16, bool)
    for case in range(1, 15):
        pos = np.flatnonzero(case & _BITS)
        neg = np.flatnonzero(~case & _BITS)
        if len(pos) == 2:
            edges[case] = [[pos[0],neg[0]], [pos[0],neg[1]], [pos[1],neg[1]], [pos[1],neg[0]]]
            two[case] = True
        else:
            pairs = list(product(pos,neg))
            edges[case] = pairs+[pairs[-1]]
    return edges, two


_ENDS, _TWO = _case_tables()


def _crossings(nodes, test):
    """test >= 0 表示实体内。每个求交顶点保留 ijk 和原字段值。"""
    signs = test >= 0
    code = signs @ _BITS
    which = np.flatnonzero((code != 0) & (code != 15))
    if not len(which):
        return []
    case = code[which]
    a, b = _ENDS[case].transpose(2,0,1)
    row = which[:,None]
    start, end = nodes[row,a], nodes[row,b]
    points = _mix(start, end, test[row,a], test[row,b])
    # 初始三角形法向朝值较小的一侧，保证闭合表面绕序一致。
    normal = np.cross(points[:,1,:3]-points[:,0,:3],points[:,2,:3]-points[:,0,:3])
    reverse = np.sum(normal*(end[:,0,:3]-start[:,0,:3]),axis=1) < 0
    keep = _TWO[case]
    result = []
    for mask, count in ((~keep,3),(keep,4)):
        if mask.any():
            polygon = points[mask,:count]
            polygon[reverse[mask]] = polygon[reverse[mask],::-1]
            result.append(polygon)
    return result


def _clip(tri, values):
    """先在凸多边形上裁切，再建三角扇。提前剖分四边形会在封口处留下悬挂点。"""
    values = np.where(abs(values) <= 1.e-12, 0., values)
    inside = values >= 0
    count = inside.sum(axis=1)
    m = tri.shape[1]
    parts = []
    if (count == m).any():
        parts.append(tri[count == m])
    for n in range(1,m):
        subset = np.flatnonzero(count == n)
        if not len(subset):
            continue
        # 沿原始绕序，从外部进入内部的第一条棱开始。
        flags = inside[subset]
        first = np.argmax(flags & ~np.roll(flags,1,axis=1),axis=1)
        rows = subset[:,None]
        seq = (first[:,None] + np.arange(-1,n+1)) % m
        p, f = tri[rows,seq],values[rows,seq]
        p[:,0] = _mix(p[:,0],p[:,1],f[:,0],f[:,1])
        p[:,-1] = _mix(p[:,-1],p[:,-2],f[:,-1],f[:,-2])
        parts.append(p)
    return parts


def _tile(volume, start, end, level, sign, caps, cuts, limit, remaining):
    slices = tuple(slice(a,b+1) for a,b in zip(start[::-1],end[::-1]))
    raw = volume.values[slices]
    valid = volume.valid[slices]
    if not valid.any():
        return _EMPTY, np.empty(0, np.int8)
    lo = np.array(start)
    hi = np.array(end)
    dims = hi-lo
    # 同一块读取正方向一圈共享点。只对有交点或落在封口边界的单元剖分。
    sample = np.lib.stride_tricks.sliding_window_view(raw,(2,2,2))
    ok = np.lib.stride_tricks.sliding_window_view(valid,(2,2,2)).all(axis=(-1,-2,-3))
    inner = (raw >= level) if sign == 1 else (raw <= level)
    flag = np.lib.stride_tricks.sliding_window_view(inner,(2,2,2))
    any_in = flag.any(axis=(-1,-2,-3))
    active = any_in & ~flag.all(axis=(-1,-2,-3))
    if caps:
        for axis, size in enumerate(volume.maximum):
            selector = [slice(None)]*3
            for side, take in ((0,lo[axis]==0),(-1,hi[axis]==size)):
                if take:
                    selector[2-axis] = side
                    active[tuple(selector)] = True
        if cuts:
            k,j,i = np.ogrid[lo[2]:hi[2],lo[1]:hi[1],lo[0]:hi[0]]
            for normal, offset in cuts:
                s = i*normal[0]+j*normal[1]+k*normal[2]+offset
                active |= ((s+np.minimum(normal,0).sum() < 0) &
                           (s+np.maximum(normal,0).sum() >= 0))
    z,y,x = np.nonzero(active & any_in & ok)
    if not len(x):
        return _EMPTY, np.empty(0, np.int8)
    if len(x) > limit:
        raise ValueError("候选单元数超过 maxTriangles 预算")
    ijk = np.column_stack((x,y,z))+lo
    p = np.empty((len(x),8,4))
    p[:,:,:3] = ijk[:,None,:]+CORNERS
    p[:,:,3] = sample[z,y,x].reshape(-1,8)
    nodes = p[:,_TETS].reshape(-1,4,4)
    parts, roles = [], []

    def collect(poly, role, skip=None):
        nonlocal remaining
        groups = _clip(poly,sign*(poly[:,:,3]-level)) if role else [poly]
        for k, (normal, offset) in enumerate(cuts):
            if skip != k:
                groups = [part for group in groups
                          for part in _clip(group,group[:,:,:3]@normal+offset)]
        for group in groups:
            remaining -= (group.shape[1]-2)*len(group)
            if remaining < 0:
                raise ValueError("提取结果超过 maxTriangles 预算")
            for j in range(1,group.shape[1]-1):
                parts.append(group[:,[0,j,j+1]])
                roles.append(np.full(len(group),role,np.int8))

    for body in _crossings(nodes,sign*(nodes[:,:,3]-level)):
        body[:,:,3] = level
        collect(body,0)
    if caps:
        for side, corners in enumerate(FACES):
            axis = side//2
            location = volume.maximum[axis]-1 if side%2 else 0
            near = ijk[:,axis] == location
            if near.any():
                # 选取和四面体相同的面内对角线。每张面的 0、2 号角点对角。
                face = p[near][:,corners]
                collect(face[:,[[0,1,2],[0,2,3]]].reshape(-1,3,4),side+1)
        for k,(normal,offset) in enumerate(cuts):
            for cross in _crossings(nodes,nodes[:,:,:3]@normal+offset):
                collect(cross,7+k,k)
    if not parts:
        return _EMPTY,np.empty(0,np.int8)
    return np.concatenate(parts),np.concatenate(roles)


def _cuts(volume,opt):
    out = []
    if "clipBox" in opt:
        clip = volume.clip(opt["clipBox"])
        for i, axis in enumerate(np.eye(3)):
            if clip[0,i] > 0:
                out.append((axis,-clip[0,i]))
            if clip[1,i] < volume.maximum[i]:
                out.append((-axis,clip[1,i]))
    if "clipPlane" in opt:
        plane = opt["clipPlane"]
        normal = triple(plane["normal"],"normal")
        if not np.any(normal):
            raise ValueError("剖切面法向不能为零")
        normal = normal/np.linalg.norm(normal)
        point = triple(plane["point"],"point")
        out.append((normal @ volume.linear,(volume.origin-point) @ normal))
    return out


def _geometry(volume, opt, levels, previous, *, shared=True):
    sign = {"above":1, "below":-1}[opt.get("inside","above")]
    caps = bool(opt.get("cap",False))
    tile = ordinal(opt.get("blockSize",24),"blockSize",2)
    if tile > 48:
        raise ValueError("提面分块边长不能超过 48")
    limit = ordinal(opt.get("maxTriangles",1500000),"maxTriangles",1)
    cuts = _cuts(volume,opt)
    shared = shared and not cuts and not caps and len(levels)==1
    key = (tuple(levels),sign,caps,tile,tuple(volume.maximum),shared,
           tuple((tuple(normal),offset) for normal,offset in cuts))
    cache = previous.get("tiles",{}) if previous.get("meshKey")==key else {}
    old = previous.get("volume")
    tiles, meshes, roles, level_ids = {}, [], [], []
    rebuilt = 0
    total = 0
    dirty = volume.dirty(old, tile, after=1, cells=True) if cache else None
    if dirty is None:
        starts = product(*(range(0,int(s),tile) for s in volume.maximum))
    else:
        # 复制索引保留完整重建时的确定顺序，包括最后一块不足 tile 的边界。
        tiles = cache.copy()
        starts = [(x*tile, y*tile, z*tile) for z, y, x in sorted(dirty)]
        # 未触及的块仍占用预算。先扣除它们，再分配需要替换的块，避免重复计数。
        changed = set(starts)
        total = sum(len(tri) for key, entries in tiles.items() if key not in changed
                    for tri, _ in entries)
        if total > limit:
            raise ValueError("提取结果超过 maxTriangles 预算")
    for start in starts:
        end = np.minimum(np.add(start,tile),volume.maximum)
        if start in cache:
            span = tuple(slice(a,b+1) for a,b in zip(start[::-1],end[::-1]))
            full = volume.full and old.full
            if (np.array_equal(volume.values[span],old.values[span],equal_nan=not full) and
                    (full or np.array_equal(volume.valid[span],old.valid[span]))):
                tiles[start] = cache[start]
                total += sum(len(tri) for tri, _ in tiles[start])
                if total > limit:
                    raise ValueError("提取结果超过 maxTriangles 预算")
                continue
        entries = []
        for level in levels:
            result = (iso_edges.cells(volume,start,end,level,sign,limit-total) if shared else
                      _tile(volume,start,end,level,sign,caps,cuts,limit,limit-total))
            total += len(result[0])
            entries.append(result)
        tiles[start] = entries
        rebuilt += 1
    for entries in tiles.values():
        for i, (tri, role) in enumerate(entries):
            if len(tri):
                meshes.append(tri)
                if not shared:
                    roles.append(role)
                    level_ids.append(np.full(len(tri),i,np.int32))
    state = dict(meshKey=key,tiles=tiles,rebuilt=rebuilt)
    if not meshes:
        return state,None
    if shared:
        result = iso_edges.indexed(volume,np.concatenate(meshes),levels[0],sign)
        if result is None:
            return _geometry(volume,opt,levels,previous,shared=False)
        return state,result
    return state,_join(meshes,roles,level_ids)


def _join(meshes, roles, level_ids):
    coords = np.concatenate(meshes)
    source = np.concatenate(roles)
    ids = np.concatenate(level_ids)
    a,b,c = coords[:,:,:3].transpose(1,0,2)
    keep = np.linalg.norm(np.cross(b-a,c-a),axis=1)>1.e-14
    if not keep.any():
        return
    coords,source,ids = coords[keep],source[keep],ids[keep]
    # 共享边时按索引空间去重，封口处只断开法向，物理位置相同。
    pos = np.round(coords[:,:,:3].reshape(-1,3),11)
    key = np.column_stack((pos,np.repeat(source,3),np.repeat(ids,3)))
    _,index,inverse = np.unique(key,axis=0,return_index=True,return_inverse=True)
    ijk = pos[index]
    return ijk,inverse.reshape(-1,3),coords[:,:,3].ravel()[index],source,ids


def _prepare(volume, opt, previous):
    """数值准备只接触自有输入和不可变的上轮块，不访问控件、主题或设备。"""
    from .surfaces import normals
    levels = ordered(opt.get("levels",[opt.get("threshold")]),"levels")
    if not 1 <= len(levels) <= 64:
        raise ValueError("需要一至六十四个阈值")
    state,result = _geometry(volume,opt,levels,previous)
    state.update(levels=levels,volume=volume)
    data = volume.source
    secondary = data.get("attribute") if isinstance(data,dict) else None
    if secondary is not None:
        secondary = finite_array(secondary,"attribute",3)
        if secondary.shape != volume.values.shape:
            raise ValueError("第二属性需要与标量体同形")
    if result is None:
        return state,None
    ijk,tri,level_values,source,ids = result
    xyz = volume.world(ijk)
    if volume.handedness < 0:
        tri = tri[:,::-1]
    values = level_values
    if secondary is not None:
        from .volume_data import Volume
        values = Volume({"values":secondary}).sample(ijk)
    # 三个顶点的重心决定所在原始单元。分列索引可避免物化 [面,3,3] 和多份逐角属性。
    raw = np.empty((3,len(tri)),np.intp)
    a,b,c = tri.T
    for out, x in zip(raw,ijk.T):
        out[:] = (x[a]+x[b]+x[c])/3.
    np.clip(raw,0,(volume.maximum-1)[:,None],out=raw)
    rows = np.ravel_multi_index(tuple(raw[::-1]),tuple(volume.maximum[::-1]))
    threshold = levels[ids]
    attrs = {"threshold":threshold,"cap":source,"cell":raw.T}
    state.update(vertices=xyz,ijk=ijk,triangleLevels=threshold,cap=source,
                 scalar=level_values,attribute=values)
    shading = normals(xyz,tri,flat=opt.get("flatShading"))
    return state,(tri,rows,attrs,shading)


@series_type("isosurface3D")
def isosurface(obj, opt, data, palette):
    volume = source_volume(obj,data)
    previous = obj.meta.pop("_previous",{})
    prepared = obj.meta.pop("_prepared",None)
    state,result = _prepare(volume,opt,previous) if prepared is None else prepared
    levels = state["levels"]
    obj.meta.update(state,legend=opt.get("legend",", ".join(f"{v:.5g}" for v in levels)+" "+volume.unit))
    if result is None:
        return
    tri,rows,attrs,shading = result
    xyz,values = state["vertices"],state["attribute"]
    style = dict(opt)
    if isinstance(data,dict) and data.get("attribute") is not None:
        style.setdefault("unit",data.get("attributeUnit",""))
    else:
        style.setdefault("unit",volume.unit)
    style.pop("levels",None)
    if "color" not in style:
        style.setdefault("colorScale",{})
    faces(obj,style,palette,xyz,tri,values,np.ones(len(xyz),bool),rows,
          attributes=attrs,prepared_normals=shading)
    if obj.batches:
        obj.batches[-1].meta["vertexFields"] = {"ijk":state["ijk"],"scalar":state["scalar"]}
    if style.get("showEdges") or style.get("wireframe"):
        pairs = np.stack([tri.ravel(),np.roll(tri,-1,axis=1).ravel()],axis=1)
        _edges(obj,xyz,np.unique(np.sort(pairs,axis=1),axis=0),style)
