# -*- coding: utf-8 -*-
"""在切面逻辑像素中定义笔刷，按原掩膜中面内的两个主轴枚举相交网格。"""

import numpy as np

from .source import MedicalError


def stroke_indices(plane, stroke, radius, shape, capacity):
    """保留切面相交柱的最近层。圆形足迹不依赖光栅输出的 DPR。"""
    r = plane.rect
    sizes = np.asarray(shape[::-1])
    u = plane.du*sizes/r.width()
    v = plane.dv*sizes/r.height()
    origin = plane.start*sizes-.5
    skip = int(np.argmax(np.abs(np.cross(u, v))))
    axes = tuple(i for i in range(3) if i != skip)
    proj = np.stack((u, v), axis=1)[list(axes)]
    inverse = np.linalg.inv(proj)
    offsets = origin[list(axes)]
    maximum = sizes[list(axes)]-1
    footprint = radius*np.linalg.norm(proj, axis=1)
    points = np.array([(pt.x()-r.x(), pt.y()-r.y()) for pt in stroke])
    result = []
    total = work = 0
    for first, last in zip(points, np.vstack((points[1:], points[-1:]))):
        ends = np.array([first, last]) @ proj.T+offsets
        low = np.maximum(0., np.ceil(ends.min(axis=0)-footprint))
        high = np.minimum(maximum, np.floor(ends.max(axis=0)+footprint))
        if np.any(high < low):
            continue
        count = int(high[0]-low[0]+1)*int(high[1]-low[1]+1)
        work += count
        if work > max(16384, capacity*4) or count > 4_194_304:
            raise MedicalError("mask.history")
        a, b = np.mgrid[int(low[0]):int(high[0])+1, int(low[1]):int(high[1])+1]
        columns = np.stack((a.ravel(), b.ravel()), axis=1)
        xy = (columns-offsets) @ inverse.T
        delta = last-first
        t = np.clip((xy-first) @ delta/max(1.e-20, float(delta @ delta)), 0., 1.)
        inside = np.square(xy-first-t[:, None]*delta).sum(axis=1) <= radius**2
        inside &= np.all((xy >= 0.) & (xy < (r.width(), r.height())), axis=1)
        xyz = np.empty((int(inside.sum()), 3), np.intp)
        xyz[:, axes] = columns[inside]
        depth = origin[skip]+xy[inside] @ np.array((u[skip], v[skip]))
        ok = (depth >= -.5) & (depth < sizes[skip]-.5)
        xyz[ok, skip] = np.floor(depth[ok]+.5).astype(int)
        indices = np.ravel_multi_index(xyz[ok].T[::-1], shape)
        if indices.size:
            result.append(indices)
            total += len(indices)
            if total > capacity:
                raise MedicalError("mask.history")
    return np.concatenate(result) if result else np.empty(0, np.intp)
