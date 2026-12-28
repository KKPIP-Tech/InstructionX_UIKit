# -*- coding: utf-8 -*-
"""规则曲面和宿主三角网格。批次保留原始面号、重心插值与未变形坐标。"""

import math
import numpy as np

from ...theme import T
from ..field_data import Field, finite_array
from ..intensity import Scale
from ..primitives import ink
from ..triangles import Triangles, area_vectors
from .geometry import Batch, GridEdges, IndexedFaces, series_type


def unit(a):
    length = np.linalg.norm(a, axis=-1, keepdims=True)
    return np.divide(a, length, out=np.zeros_like(a, dtype=float), where=length > 0)


def normals(vertices, faces, *, vectors=None, flat=True):
    raw = area_vectors(vertices, faces) if vectors is None else vectors
    # 分别累加三个角的面积权重，避免循环散写。没有相邻面的顶点法向为零。
    corners = np.ascontiguousarray(faces.T, np.intp)
    count = len(vertices)
    result = np.zeros((3, count), dtype=float)
    for index in corners:
        for channel, weights in zip(result, raw.T):
            channel += np.bincount(index, weights, minlength=count)
    return unit(result.T), unit(raw) if flat else None


def _edges(obj, points, pairs, opt, *, pickable=False, values=None):
    if not len(pairs):
        return
    style = opt.get("lineStyle") or {}
    c = ink(style.get("color"), T("color.text.primary"), style.get("opacity", .46))
    width = style.get("width", 1.)
    if values is not None and np.isscalar(width) and obj.meta.get("_gridLayout") is not None:
        used = obj.meta["_gridLayout"].edge_vertices
        if not np.isfinite(points).all() and (used is None or not np.isfinite(points[used]).all()):
            raise ValueError("三维图元含无效坐标")
        meta = {"pattern":style.get("type","solid"), "pickable":pickable}
        obj.batches.append(GridEdges(points,pairs,c.getRgbF(),width,values,meta,used))
        return
    obj.batches.append(Batch("line", points[pairs], np.tile(c.getRgbF(), (len(pairs), 1)),
                             np.arange(len(pairs)), style.get("width", 1.),
                             None if values is None else values[pairs],
                             {"pattern": style.get("type", "solid"), "pickable": pickable}))


def faces(obj, opt, palette, vertices, indices, values, valid, rows, *, cells=False,
          original=None, normal=None, ids=None, attributes=None, vectors=None, prepared_normals=None):
    """默认双面着色。法向在物理坐标中计算，不受屏幕宽高影响。"""
    if not len(indices):
        return
    layout = obj.meta.get("_gridLayout")
    grid = obj.meta.get("_heightGrid")
    if prepared_normals is not None:
        vertex_n,face_n = prepared_normals
    elif (grid is not None and grid.indices is indices and not opt.get("flatShading")
            and valid.all() and normal is None):
        vertex_n,face_n = grid.smooth.for_heights(vertices[:,2]),None
    elif layout is not None and not opt.get("flatShading") and valid.all():
        if layout.smooth is None:
            layout.smooth = _RegularNormals(layout.xy, layout.axes[-1].shape)
        vertex_n,face_n = layout.smooth.for_heights(vertices[:,2]),None
    else:
        vertex_n, face_n = normals(vertices, indices, vectors=vectors, flat=opt.get("flatShading"))
    if normal is not None:
        supplied = finite_array(normal, "normals", 2)
        if supplied.shape != vertex_n.shape or not np.all(np.linalg.norm(supplied, axis=1) > 0):
            raise ValueError("法向必须与顶点对应且非零")
        vertex_n = unit(supplied)
    obj.meta.update(normals=vertex_n, indices=indices)
    if opt.get("wireframe") and not opt.get("hiddenLine"):
        return
    shared = (not cells and not opt.get("flatShading") and valid.all()
              and len(vertices) <= len(indices)*3 and len(vertices) < 2**32)
    if opt.get("wireframe") or "color" in opt and "colorScale" not in opt:
        c = ink(T("color.bg.elevated") if opt.get("wireframe") else opt["color"],
                opacity=opt.get("opacity", 1.))
        shape = (len(vertices),4) if shared else (len(indices),3,4)
        rgba = np.empty(shape, np.float32)
        rgba[...] = c.getRgbF()
    else:
        scale = Scale(opt, values, valid, palette)
        obj.scale = scale
        colors = scale.rgba(values, valid).astype(np.float32)/255
        rgba = colors if shared else (np.repeat(colors[rows, None], 3, axis=1) if cells else colors[indices])
    if opt.get("shading", True) and not opt.get("wireframe"):
        light = finite_array(opt.get("light", [-.4, -.5, .78]), "light", 1)
        if light.shape != (3,) or not np.any(light):
            raise ValueError("光照方向必须为非零三维向量")
        n = vertex_n if shared else (face_n[:, None] if opt.get("flatShading") else vertex_n[indices])
        intensity = np.einsum("...j,j->...",n,unit(light))
        diffuse = abs(intensity) if opt.get("doubleSided", True) else np.maximum(intensity, 0.)
        rgba[..., :3] *= (.62+.38*diffuse)[..., None]
    columns = {"faceIndex": rows, "vertices": indices, **(attributes or {})}
    meta = {"rows": rows, "constant": cells, "attributes": columns}
    if (opt.get("showEdges", obj.kind in ("surface3D","deformation3D") or opt.get("mode")=="ribbon")
            or opt.get("wireframe") or opt.get("levels") is not None):
        meta["overlayEdges"] = True
    if original is not None:
        meta["source"] = original[indices]
    keys = rows if ids is None else ids
    if shared:
        obj.batches.append(IndexedFaces(vertices, rgba, values, indices, keys, meta))
    else:
        attr = values[rows] if cells else values[indices]
        obj.batches.append(Batch("triangle", vertices[indices], rgba, keys, values=attr, meta=meta))


def grid_indices(shape, valid, *, closed=(False, False)):
    ny, nx = shape
    ids = np.arange(ny*nx, dtype=np.int32).reshape(shape)
    if closed[0]:
        ids = np.column_stack([ids, ids[:, 0]])
    if closed[1]:
        ids = np.vstack([ids, ids[0]])
    corners = np.stack((ids[:-1, :-1], ids[:-1, 1:], ids[1:, 1:], ids[1:, :-1]), axis=-1).reshape(-1, 4)
    rows = np.flatnonzero(valid.ravel()[corners].all(axis=1))
    return corners[rows][:, [[0, 1, 2], [0, 2, 3]]].reshape(-1, 3), np.repeat(rows, 2)


def grid_edges(shape, valid, every):
    if not isinstance(every, int) or every < 1:
        raise ValueError("interval 必须为正整数")
    ids = np.arange(np.prod(shape), dtype=np.int32).reshape(shape)
    pairs = []
    for a in (ids, ids.T):
        selected = a[np.unique(np.r_[np.arange(0, len(a), every), len(a)-1])]
        pairs.append(np.stack([selected[:, :-1], selected[:, 1:]], axis=-1).reshape(-1, 2))
    pairs = np.vstack(pairs)
    return pairs[valid.ravel()[pairs].all(axis=1)]


class _HeightGrid:
    """仅在面序和节点坐标都符合整张四边网格时复用平面分量。"""

    def __init__(self, p, f, shape):
        self.xy = p[:,:2].copy()
        self.indices = f
        self.smooth = _RegularNormals(self.xy, shape)
        x,y = self.smooth.x,self.smooth.y
        # 投影面积是空间面积下界，包围盒对角线是每条边的上界。
        self.minimum = min(np.abs(x[i]*y[i+1]-x[i+1]*y[i]).min() for i in (0,1))
        self.span = np.ptp(self.xy,axis=0)

    @classmethod
    def match(cls, previous, p, f):
        if len(f)<2048 or len(f)%2:
            return None
        if previous is not None and previous.indices is f and np.array_equal(previous.xy,p[:,:2]):
            return previous
        nx = int(f[0,2])-1
        if nx<2 or len(p)%nx or len(f)!=2*(nx-1)*(len(p)//nx-1):
            return None
        shape = len(p)//nx,nx
        roots = np.arange(len(p),dtype=np.intp).reshape(shape)[:-1,:-1].ravel()
        pairs = f.reshape(-1,6)
        for col, offset in enumerate((0,1,nx+1,0,nx+1,nx)):
            if not np.array_equal(pairs[:,col],roots+offset):
                return None
        return cls(p,f,shape)

    def nondegenerate(self,p):
        span = max(self.span.max(),np.ptp(p[:,2]))
        return self.minimum > (4.*np.finfo(float).eps*span)*span


@series_type("mesh3D")
def mesh(obj, opt, data, palette):
    if opt.get("mode") == "radiation":
        from .radiation import radiation
        return radiation(obj,opt,data,palette)
    from .geometry import check_triangles
    if isinstance(data,dict):
        raw = data.get("faces",data.get("triangles",data.get("F")))
        if raw is not None:
            check_triangles(opt,len(raw))
    previous = obj.meta.pop("_heightGrid", None)
    def geometry(p, f):
        grid = _HeightGrid.match(previous,p,f)
        if grid is not None:
            obj.meta["_heightGrid"] = grid
            if grid.nondegenerate(p):
                return None
        return area_vectors(p, f, check=True)
    m = Triangles.read(data, 3, _topology=obj.meta.pop("_topology", None), _geometry=geometry)
    obj.meta["_topology"] = m.faces
    count = len(m.faces)
    if m.valid.all():
        rows = np.arange(count)
        indices = m.faces
    else:
        rows = np.flatnonzero(m.active())
        indices = m.faces[rows]
    ids = None
    if "ids" in data:
        ids = np.asarray(data["ids"])
        if ids.shape != (count,) or len(set(ids.tolist())) != count:
            raise ValueError("面 ID 必须唯一且与拓扑一致")
    faces(obj, opt, palette, m.points, indices, m.values, m.valid, rows,
          cells=m.cells, normal=data.get("normals"), ids=None if ids is None else ids[rows],
          vectors=m.vectors if indices is m.faces or m.vectors is None else m.vectors[rows])
    if opt.get("showEdges") or opt.get("wireframe"):
        if "edges" in data:
            pairs = np.asarray(data["edges"])
            if (pairs.ndim != 2 or pairs.shape[1] != 2 or pairs.dtype.kind not in "iu"
                    or np.any(pairs < 0) or np.any(pairs >= len(m.points))):
                raise ValueError("edges 需要有效边索引")
        else:
            pairs = np.stack((indices.ravel(), np.roll(indices, -1, axis=1).ravel()), axis=1)
            pairs = np.unique(np.sort(pairs, axis=1), axis=0)
        _edges(obj, m.points, pairs, opt, pickable=bool(opt.get("wireframe")))


def height(z, factor, base):
    return base+(z-base)*factor


def _contours(obj, f, opt, factor, base):
    from ..isolines import Contours
    levels = opt.get("levels")
    if levels is None or not len(levels):
        return
    focus = opt.get("focusLevel")
    style = opt.get("contourStyle") or {}
    from ..field_data import ordered
    from ..isolines import check_size
    check_size(f,ordered(levels,"levels"))
    table = Contours().extract(f, levels)
    obj.meta["paths"] = table
    for level, paths in table.items():
        if not paths:
            continue
        color = obj.scale.color(level) if obj.scale and opt.get("colorByLevel") else ink(T("color.text.primary"))
        color = ink(style.get("color"), color, .25 if focus is not None and level != focus else 1.)
        z = height(level, factor, base)
        for target in ([z, base] if opt.get("projectBase", False) else [z]):
            chains = [np.column_stack([p, np.full(len(p), target)]) for p in paths]
            parts = np.concatenate([np.stack((p[:-1], p[1:]), axis=1) for p in chains])
            segment_count = len(parts)
            obj.batches.append(Batch("line", parts, np.tile(color.getRgbF(), (segment_count, 1)),
                                     np.arange(segment_count), style.get("width", 2 if z == target else 1.),
                                     np.full(segment_count, level), {"constant": True, "pickable": z == target}))
            if z == target and opt.get("showLabels", True) and focus in (None, level):
                path = max(chains, key=len)
                obj.meta.setdefault("labels", []).append((path[len(path)//2], f"{level:g}"))


class _RegularNormals:
    """每个四边形按左上到右下的对角线拆面，平面边向量和面积权重只算一次。"""

    def __init__(self, xy, shape):
        self.shape = shape
        self.x, self.y = self._sides(xy[:,0]), self._sides(xy[:,1])
        self.zsum = self._component(self.x,self.y)

    def _sides(self, a):
        p = a.reshape(self.shape)
        origin = p[:-1,:-1]
        return p[:-1,1:]-origin, p[1:,1:]-origin, p[1:,:-1]-origin

    def _component(self, u, v):
        a = u[0]*v[1]-u[1]*v[0]
        b = u[1]*v[2]-u[2]*v[1]
        # 与逐面累加一致。左上和右下收到两个面的贡献，其余角各收到一个。
        both = a+b
        s = np.zeros(self.shape,dtype=float)
        s[:-1,:-1] = both
        s[:-1,1:] += a
        s[1:,1:] += both
        s[1:,:-1] += b
        return s.ravel()

    def for_heights(self, z):
        sides = self._sides(z)
        return unit(np.array([self._component(self.y,sides),
                              self._component(sides,self.x),self.zsum]).T)


class _GridLayout:
    """每个系列仅随当前曲面持有一套投影前的平面坐标和拓扑。"""

    def __init__(self, field, interval):
        self.interval = interval
        self.reverse = (field.reversed_x, field.reversed_y)
        self.axes = tuple(a.copy() for a in self._arrays(field))
        x, y = field.world(*np.meshgrid(field.x, field.y))
        self.xy = np.column_stack((x.ravel(),y.ravel()))
        shape = field.valid.shape
        self.smooth = None
        self.faces, self.rows = grid_indices(shape, field.valid)
        row, col = np.divmod(self.rows, len(field.x)-1)
        self.cells = np.column_stack((len(field.y)-2-row if field.reversed_y else row,
                                      len(field.x)-2-col if field.reversed_x else col))
        self.pairs = grid_edges(shape, field.valid, interval) if interval is not None else None
        self.edge_vertices = None
        if self.pairs is not None:
            used = np.zeros(field.valid.size, bool)
            used[self.pairs] = True
            if not used.all():
                self.edge_vertices = np.flatnonzero(used)
        for a in (*self.axes,self.xy,self.faces,self.rows,self.cells,self.pairs,self.edge_vertices):
            if a is not None:
                a.flags.writeable = False

    @staticmethod
    def _arrays(f):
        return f.x, f.y, f.origin, f.direction, f.valid

    def matches(self, field, interval):
        return (self.interval == interval and self.reverse == (field.reversed_x,field.reversed_y)
                and all(np.array_equal(a,b) for a,b in zip(self.axes, self._arrays(field))))


@series_type("surface3D")
def surface(obj, opt, data, palette):
    f = Field.read(data)
    from .geometry import check_triangles
    check_triangles(opt,2*(len(f.y)-1)*(len(f.x)-1))
    z = f.values.astype(float, copy=False)
    factor, base = float(opt.get("exaggeration", 1.)), float(opt.get("baseline", 0.))
    if not math.isfinite(factor) or not math.isfinite(base) or factor <= 0:
        raise ValueError("基准面必须有限，垂向倍率需为有限正数")
    interval = None
    if opt.get("wireframe") or opt.get("showEdges", True):
        interval = opt.get("interval", 1)
        if not isinstance(interval, int) or interval < 1:
            raise ValueError("interval 必须为正整数")
    layout = obj.meta.get("_gridLayout")
    if layout is None or not layout.matches(f, interval):
        layout = obj.meta["_gridLayout"] = _GridLayout(f, interval)
    source = np.empty((z.size,3), dtype=float)
    source[:, :2] = layout.xy
    source[:, 2] = z.ravel()
    p = source
    if factor != 1 or base != 0.:
        p = source.copy()
        p[:, 2] = height(source[:, 2], factor, base)
    if factor != 1:
        obj.meta["legend"] = f"Z × {factor:g}"
        obj.meta["axisTransform"] = {2: (base, factor)}
    if f.valid.any():
        keep = p if f.valid.all() else p[f.valid.ravel()]
        obj.meta["bounds"] = np.array([[c.min() for c in keep.T],[c.max() for c in keep.T]])
        if opt.get("projectBase"):
            obj.meta["bounds"][0, 2] = min(obj.meta["bounds"][0, 2], base)
            obj.meta["bounds"][1, 2] = max(obj.meta["bounds"][1, 2], base)
    faces(obj, opt, palette, p, layout.faces, z.ravel(), f.valid.ravel(), layout.rows,
          original=source if factor != 1 else None, attributes={"cell":layout.cells})
    if layout.pairs is not None:
        _edges(obj, p, layout.pairs, opt, pickable=bool(opt.get("wireframe")), values=z.ravel())
    obj.meta["field"] = f
    _contours(obj, f, opt, factor, base)
