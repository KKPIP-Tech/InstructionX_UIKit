# -*- coding: utf-8 -*-
"""在原始三角面和顶点上计算路径、角度和剖面，独立于显示变换。"""

from hashlib import sha256
from heapq import heappop, heappush
from math import atan2, degrees

import numpy as np

from ._render.mesh_geometry import section_lines, source_point
from .models import readonly
from .source import CancelToken, MedicalError


def fingerprint(mesh):
    """同时绑定面序、顶点序及坐标，拒绝同名同修订却实质重排的模型。"""
    digest = sha256()
    for data, fmt in ((mesh.vertices, "<f8"), (mesh.faces, "<u8")):
        if data is None:
            digest.update(b"-")
        else:
            digest.update(len(data).to_bytes(8, "little"))
            for start in range(0, len(data), 65536):
                digest.update(np.ascontiguousarray(data[start:start+65536], dtype=fmt))
    if mesh.source_vertices is not None:
        digest.update(b"source")
        digest.update(np.ascontiguousarray(mesh.source_vertices, dtype="<u8"))
    return digest.hexdigest()


def position(mesh, anchor):
    """只接受面号加重心，或一个有效顶点。外部传来的屏幕或缓存坐标一律不采用。"""
    if set(anchor) == {"partition", "face", "barycentric"}:
        return source_point(mesh, anchor["face"], anchor["barycentric"])
    if set(anchor) == {"partition", "vertex"}:
        i = anchor["vertex"]
        if type(i) is int and 0 <= i < len(mesh.vertices):
            return mesh.vertices[i]
    raise MedicalError("surface.anchor")


def angle(points):
    """三点以第二点为顶点，返回 0 至 180 度的夹角。"""
    a, b, c = np.asarray(points, float)
    u, v = a-b, c-b
    if not np.any(u) or not np.any(v):
        raise MedicalError("surface.zero")
    return degrees(atan2(np.linalg.norm(np.cross(u, v)), u @ v))


def section(mesh, points):
    """三点定义剖面。只返回网格内的交段，绝不连接不同轮廓的端点。"""
    a, b, c = np.asarray(points, float)
    normal = np.cross(b-a, c-a)
    size = np.linalg.norm(normal)
    if size == 0. or size <= 1.e-10*np.linalg.norm(b-a)*np.linalg.norm(c-a):
        raise MedicalError("surface.plane")
    normal /= size
    return readonly(section_lines(mesh, (*normal, -normal @ a)))


class SurfaceIndex:
    """用共享顶点编号构造有向邻接表。空间相近但拓扑分离的面不焊接。"""

    def __init__(self, mesh, *, cancel=None, max_bytes=768 << 20):
        cancel = cancel or CancelToken()
        cancel.check()
        v, f = mesh.vertices, mesh.faces
        if f is None or not len(f):
            raise MedicalError("surface.faces")
        n = len(v)
        if len(f)*168+n*88 > max_bytes or n >= 2**32:
            raise MedicalError("surface.limit")
        # 只合并由同一源顶点拆出的接缝，不按浮点坐标焊接相邻曲面。
        canonical = np.arange(n, dtype=np.uint32)
        if mesh.source_vertices is not None:
            _, first, inverse = np.unique(mesh.source_vertices, return_index=True, return_inverse=True)
            canonical = first[inverse].astype(np.uint32)
        canonical.setflags(write=False)
        self._canonical = canonical
        blocks = []
        for start in range(0, len(f), 65536):
            cancel.check()
            indices = f[start:start+65536]
            a, b, c = np.moveaxis(v[indices], 1, 0)
            good = np.any(np.cross(b-a, c-a), axis=1)
            x = canonical[indices[good]].astype(np.uint64)
            y = np.roll(x, -1, axis=1)
            blocks.append(np.concatenate(((x << 32) | y, (y << 32) | x), axis=0).ravel())
        cancel.check()
        edges = np.unique(np.concatenate(blocks))
        blocks.clear()
        cancel.check()
        self.mesh = mesh
        self._heap_limit = max(3, (max_bytes-self.mesh.vertices.shape[0]*32-len(edges)*12)//224)
        self.offset = np.zeros(n+1, dtype=np.int64)
        counts = np.bincount((edges >> 32).astype(np.int64), minlength=n)
        np.cumsum(counts, out=self.offset[1:])
        self.target = edges.astype(np.uint32)
        self.weight = np.empty(len(edges), float)
        for start in range(0, len(edges), 65536):
            cancel.check()
            part = slice(start, start+65536)
            delta = v[edges[part] >> 32]-v[self.target[part]]
            self.weight[part] = np.linalg.norm(delta, axis=1)
        for data in (self.offset, self.target, self.weight):
            data.setflags(write=False)

    def path(self, first, last, *, cancel=None):
        """A* 搜索三角边图。面内端点直连所在面三个顶点，同面走直线。"""
        cancel = cancel or CancelToken()
        cancel.check()
        mesh, v = self.mesh, self.mesh.vertices
        if any(a.get("partition") != mesh.partition or "face" not in a for a in (first, last)):
            raise MedicalError("surface.faces")
        p, q = position(mesh, first), position(mesh, last)
        if first["face"] == last["face"]:
            return readonly([p, q])
        priority = np.empty(len(v), float)
        for i in range(0, len(v), 65536):
            cancel.check()
            priority[i:i+65536] = np.linalg.norm(v[i:i+65536]-q, axis=1)
        ends = set(map(int, self._canonical[mesh.faces[last["face"]]]))
        costs = np.full(len(v), np.inf)
        parent = np.full(len(v), -1, np.int64)
        heap = []
        for node in map(int, self._canonical[mesh.faces[first["face"]]]):
            start = float(np.linalg.norm(v[node]-p))
            costs[node] = start
            heappush(heap, (start+priority[node], start, node))
        count = 0
        while heap:
            _, cost, node = heappop(heap)
            if count % 512 == 0:
                cancel.check()
                if len(heap) > self._heap_limit:
                    raise MedicalError("surface.limit")
            count += 1
            if cost > costs[node]:
                continue
            if node in ends:
                indices = []
                while node != -1:
                    indices.append(node)
                    node = parent[node]
                return readonly(np.vstack((p, v[indices[::-1]], q)))
            for edge in range(self.offset[node], self.offset[node+1]):
                other = self.target[edge]
                new = cost+self.weight[edge]
                if new < costs[other]:
                    parent[other] = node
                    costs[other] = new
                    heappush(heap, (new+priority[other], new, int(other)))
        raise MedicalError("surface.disconnected")
