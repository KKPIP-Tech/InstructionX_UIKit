# -*- coding: utf-8 -*-
"""正交射线的保守屏幕分区。仅裁掉不会改变最终颜色的首尾区间。"""

from math import ceil, floor, isfinite

import numpy as np

from .block_index import edge_for


WIDTH, HEIGHT = 64, 48
SPAN_BYTES = WIDTH*HEIGHT*4
_MAX_CELLS = 32768
_MIDDLE = 2048
_BASE = 4096


def _centers(scene, ray, edge):
    volume = scene.source
    grid = ray.grid
    bounds = grid.bounds
    high = volume.slope > 0.
    if ray.mode == "composite":
        if ray.transparent < 0.:
            return None
        high = high != scene.invert
        factor = (ray.transparent-.5)*(-1. if scene.invert else 1.)
    else:
        high = high == (ray.mode == "mip")
        factor = -.5 if ray.mode == "mip" else .5
    # 浮点窗变换、传递曲线阈值、归一化纹理与量化误差全部向保留样本一侧扩展。
    scale = abs(volume.slope)
    floating = bounds.dtype.kind == 'f'
    peak = max(abs(float(bounds.min())), abs(float(bounds.max()))) if floating else 65536.
    magnitude = abs(scene.center)+scene.width+abs(volume.intercept)+peak*scale
    if not 1.e-30 <= scale or not 1.e-30 <= scene.width or not magnitude < 1.e30:
        return None
    limit = (scene.center+factor*scene.width-volume.intercept)/volume.slope
    pad = 32.*2.**-23*magnitude/scale
    if not isfinite(limit) or not isfinite(pad):
        return None
    if floating:
        # R32F 没有整数码值。向外保留舍入、纹理插值和设备冲零可能覆盖的区间。
        pad += 1.e-35/min(scale, 1.)
        threshold = limit-pad if high else limit+pad
        if abs(threshold) > np.finfo(np.float32).max:
            return None
    else:
        if pad > 65536.:
            return None
        threshold = floor(limit-pad-2.) if high else ceil(limit+pad+2.)
    # 只缓存当前源和阈值的一组坐标。旋转、平移及缩放无需再次遍历体块。
    key = (high, threshold)
    cached = grid._span_cells
    if cached is not None and cached[0] is bounds and cached[1] == key:
        return cached[2]
    field = bounds[..., int(high)]
    visible = field >= threshold if high else field <= threshold
    points = None
    if np.count_nonzero(visible) <= _MAX_CELLS:
        indices = np.stack(np.nonzero(visible)[::-1], axis=1)
        points = np.ascontiguousarray((indices+.5)*edge/grid.shape)
    grid._span_cells = bounds, key, points
    return points


def _spread(a, nx, ny, op):
    # 每个投影矩形只在左上格写一次。用重叠区间倍增做两次一维扩展。
    for view, n in ((a, ny), (a.T, nx)):
        step = 1
        while step < n:
            shift = min(step, n-step)
            op(view[shift:], view[:-shift], out=view[shift:])
            step += shift


def _spans(scene, ray):
    edge = edge_for(scene.samples)
    points = _centers(scene, ray, edge)
    if points is None:
        return None
    # 直接反演送入着色器的单精度射线基，允许倾斜仿射与非等距体素。
    axes = np.array([ray.u, ray.v, ray.direction], np.float32).astype(float)
    axes[2] *= float(np.float32(ray.step))
    origin = np.asarray(ray.origin, np.float32).astype(float)
    inverse = np.linalg.inv(axes.T)
    matrix = inverse*np.array([WIDTH, HEIGHT, 1.])[:, None]
    offset = np.asarray(ray.offset, np.float32).astype(float)
    anchor = np.array([(.5+offset[0])*WIDTH, (.5+offset[1])*HEIGHT,
                       _MIDDLE-float(np.float32(ray.focal))/float(np.float32(ray.step))])
    # 给着色器乘加、极端平移和近平行射线留出向外舍入的余量。
    error = np.abs(matrix) @ (np.abs(origin)+np.abs(axes[:2]).T @ (1.+np.abs(offset))
                              +np.abs(axes[2])*(_BASE*2)+1.)
    if error.max() > 1.e5 or np.abs(anchor).max() > 1.e5:
        return None
    half = .5*(np.abs(matrix) @ (edge/ray.grid.shape))+error*(24.*2.**-23)+.002
    centers = points @ matrix.T+(anchor-matrix @ origin)
    if (not np.isfinite(centers).all() or not np.isfinite(half).all()
            or max(half[:2]) > WIDTH or (centers.size and np.abs(centers).max() >= 1.e6)):
        return None
    nx, ny = np.ceil(2*half[:2]).astype(int)+1
    ix, iy = np.floor(centers[:, :2]-half[:2]).astype(np.int32).T
    ok = (ix >= 1-nx) & (ix < WIDTH) & (iy >= 1-ny) & (iy < HEIGHT)
    depth = centers[ok, 2]
    if depth.size and (depth.min() < half[2] or depth.max()+half[2] > _BASE-1):
        return None
    lo = np.full((HEIGHT+ny, WIDTH+nx), _BASE-1, np.int32)
    hi = np.zeros_like(lo)
    idx = iy[ok]+ny, ix[ok]+nx
    np.minimum.at(lo, idx, np.floor(depth-half[2]).astype(np.int32))
    np.maximum.at(hi, idx, np.ceil(depth+half[2]).astype(np.int32))
    _spread(lo, nx, ny, np.minimum)
    _spread(hi, nx, ny, np.maximum)
    # 两个十二位整数打包成可由单精度浮点数精确表示的二十四位整数。
    return (lo[ny:, nx:]+hi[ny:, nx:]*_BASE).astype(np.float32)


def screen_spans(scene):
    """无可证明的区间时返回空，保留原来的完整步进范围。"""
    rays = [p for p in scene.parts if p.name == "spaceView"]
    if len(rays) != 1 or rays[0].perspective or rays[0].grid.bounds is None:
        return None
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            return _spans(scene, rays[0])
    except (ArithmeticError, MemoryError, np.linalg.LinAlgError):
        return None
