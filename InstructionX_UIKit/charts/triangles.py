# -*- coding: utf-8 -*-
"""非结构网格拓扑与数值标定。面索引保持宿主原序，不对孔洞自动三角化。"""

from dataclasses import dataclass
import numpy as np

from .field_data import finite_array


def _validate_topology(faces, n):
    """有向边编码可逆。同一顶点三元组即使绕序反转也仍是重复面。"""
    # n**3 保证不溢出时以单个整数比较行。超大稀疏编号留给严格的逐列比较。
    ids = faces.astype(np.int64,copy=False)
    if n**3<=1<<63:
        a,b,c = np.sort(ids,axis=1).T
        unique = len(np.unique((a*n+b)*n+c))
    else:
        unique = len(np.unique(np.sort(ids,axis=1),axis=0))
    if unique!=len(faces):
        raise ValueError("faces 存在重复面")
    if n**2<=1<<63:
        edges = ids*n+np.roll(ids,-1,axis=1)
        count = len(np.unique(edges))
    else:
        edges = np.column_stack((ids.ravel(),ids[:,[1,2,0]].ravel()))
        count = len(np.unique(edges,axis=0))
    if count!=3*len(faces):
        raise ValueError("faces 共边绕序不一致")


def area_vectors(points, indices, *, check=False):
    """三维三角形的有向二倍面积。校验后直接供平滑法向累加，保留双精度。"""
    # 分量连续便于矢量化，无需先展开 [面, 角, xyz] 再重复计算叉积。
    i, j, k = indices.T
    def sides(c):
        root = c[i]
        return c[j] - root, c[k] - root
    ux, vx = sides(points[:, 0])
    uy, vy = sides(points[:, 1])
    uz, vz = sides(points[:, 2])
    x, y, z = uy*vz - uz*vy, uz*vx - ux*vz, ux*vy - uy*vx
    if check:
        area = np.sqrt(x*x + y*y + z*z)
        limit = np.finfo(float).eps * np.sqrt(ux*ux + uy*uy + uz*uz) * np.sqrt(vx*vx + vy*vy + vz*vz)
        if np.any(area <= limit):
            raise ValueError("faces 含退化面")
    return np.array([x,y,z]).T


@dataclass
class Triangles:
    points: np.ndarray
    faces: np.ndarray
    values: np.ndarray
    valid: np.ndarray
    cells: bool
    vectors: np.ndarray | None = None

    @classmethod
    def read(cls, data, dimension=2, *, _topology=None, _geometry=None):
        if not isinstance(data, dict):
            raise ValueError("网格需要 vertices、faces 和 values")
        p = finite_array(data.get("vertices", data.get("P", data.get("V"))), "vertices", 2).astype(float)
        f = np.asarray(data.get("faces", data.get("triangles", data.get("F"))))
        if f.dtype.kind not in "iu" or f.ndim != 2 or f.shape[1] != 3 or p.shape[1] != dimension:
            raise ValueError(f"需要顶点 [n,{dimension}] 与整数面 [m,3]")
        if dimension==2:
            from .core import _MAX_GEOMETRY_POINTS
            if len(f)*3 > _MAX_GEOMETRY_POINTS:
                raise ValueError("网格三角形超出屏幕几何预算")
        if np.any(f < 0) or np.any(f >= len(p)):
            raise ValueError("faces 含越界顶点")
        # 只复用内部留存且逐项相同的连接关系。宿主可在相同 ndarray 上改写下一帧。
        if (_topology is not None and not _topology.flags.writeable
                and _topology.dtype == f.dtype and np.array_equal(_topology, f)):
            f = _topology
        else:
            f = np.array(f, copy=True, order="C")
            _validate_topology(f, len(p))
            f.flags.writeable = False
        vectors = None
        if dimension == 3:
            if _geometry is not None:
                vectors = _geometry(p, f)
            else:
                vectors = area_vectors(p, f, check=True)
        else:
            a, b, c = p[f].transpose(1, 0, 2)
            u, v = b-a, c-a
            area = abs(u[:, 0]*v[:, 1]-u[:, 1]*v[:, 0])
            if np.any(area <= np.finfo(float).eps*np.linalg.norm(u, axis=1)*np.linalg.norm(v, axis=1)):
                raise ValueError("faces 含退化面")
        location = data.get("location", "node")
        if location not in ("node", "vertex", "cell", "face"):
            raise ValueError("location 应选择节点或单元")
        cells = location in ("cell", "face")
        default = p[:, -1] if dimension == 3 and not cells else None
        z = finite_array(data.get("values", default), "values", 1, allow_missing=True)
        if len(z) != (len(f) if cells else len(p)):
            raise ValueError("values 长度不符合 location")
        valid = np.isfinite(z)
        for key in ("valid", "mask"):
            if key in data:
                m = np.asarray(data[key])
                if m.shape != z.shape or m.dtype.kind not in "iub":
                    raise ValueError(f"{key} 与 values 形状不一致")
                valid &= m.astype(bool) if key == "valid" else ~m.astype(bool)
        return cls(p, f, z, valid, cells, vectors)

    def active(self):
        return self.valid if self.cells else np.all(self.valid[self.faces], axis=1)

    def value(self, i, weights):
        return self.values[i] if self.cells else weights @ self.values[self.faces[i]]


def barycentric(triangle, x, y):
    a, b, c = triangle
    u, v = b-a, c-a
    d = u[0]*v[1]-u[1]*v[0]
    s = ((x-a[0])*v[1]-(y-a[1])*v[0])/d
    t = ((y-a[1])*u[0]-(x-a[0])*u[1])/d
    return np.stack((1.-s-t, s, t), axis=-1)


class MeshIndex:
    """数据域均匀格索引。量程、数值或色表变化不影响面归属。"""

    def __init__(self, mesh):
        self.points, self.faces = mesh.points, mesh.faces
        self.low = self.points.min(axis=0)
        self.step = np.ptp(self.points, axis=0)/(max(1, round(np.sqrt(len(self.faces)))))
        self.step[self.step == 0] = 1
        self.bins = {}
        for i, v in enumerate(self.points[self.faces]):
            a, b = self.cell(v.min(axis=0))
            c, d = self.cell(v.max(axis=0))
            for y in range(b, d+1):
                for x in range(a, c+1):
                    self.bins.setdefault((x, y), []).append(i)

    def matches(self, mesh):
        return np.array_equal(self.faces, mesh.faces) and np.array_equal(self.points, mesh.points)

    def cell(self, xy):
        return tuple(np.floor((xy-self.low)/self.step).astype(np.int64))

    def pick(self, x, y):
        for i in reversed(self.bins.get(self.cell((x, y)), ())):
            w = barycentric(self.points[self.faces[i]], x, y)
            if w.min() >= -1.e-10:
                return i, w
        return None
