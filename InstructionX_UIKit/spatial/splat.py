# -*- coding: utf-8 -*-
"""高斯离屏参照。物理像素正交投影，16×16 区块跨空间块排序与前向透明合成。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .gaussian import GaussianPolicy

TILE = 16


@dataclass(frozen=True, slots=True, eq=False)
class TileLists:
    # 每行中心 xy、深度、透明度、逆协方差 xx xy yy、占位、颜色 rgb、占位。
    ellipses: np.ndarray
    offsets: np.ndarray
    indices: np.ndarray
    records: int
    size: tuple
    peak_bytes: int
    overflow: bool

    def stats(self):
        sizes = np.diff(self.offsets)
        histogram = None if self.overflow else tuple(map(int, np.bincount(np.frexp(sizes)[1], minlength=33)))
        return dict(V=len(self.ellipses), K=self.records, tile_histogram=histogram,
                    longest=int(sizes.max(initial=0)), overflow=self.overflow,
                    temporary_bytes=self.peak_bytes, contributions=None, path="reference")


def _project(camera, block, size, far, policy, middle):
    w, h = size
    axes = np.asarray(camera.basis)
    projection = axes.copy()
    projection *= np.array((camera.scale*w/camera.width, -camera.scale*h/camera.height, -1./far))[:, None]
    delta = projection @ (np.asarray(block.origin)-camera.center) + (w*.5, h*.5, middle/far)
    for start in range(0, len(block.centers), 65536):
        sub = slice(start, start+65536)
        centers = block.centers[sub] @ projection.T+delta
        covariance = projection[:2] @ block.covariance(sub) @ projection[:2].T
        a = covariance[:, 0, 0]+policy.min_variance
        b = covariance[:, 0, 1]
        c = covariance[:, 1, 1]+policy.min_variance
        det = a*c-b*b
        sigma = np.sqrt(np.column_stack((a, c)))
        reach = policy.support*sigma
        start_pixel, end_pixel = centers[:, :2]-reach, centers[:, :2]+reach
        alpha = block.opacity[sub]*policy.opacity
        ok = ((det > 0) & (alpha >= policy.min_alpha) & (np.abs(centers[:, 2]) <= 1.)
              & (start_pixel < size).all(axis=1) & (end_pixel >= 0).all(axis=1))
        rows = np.flatnonzero(ok)
        if not len(rows):
            continue
        lo = np.maximum(start_pixel[rows], 0).astype(np.int32)//TILE
        hi = np.minimum(np.floor(end_pixel[rows]), (w-1, h-1)).astype(np.int32)//TILE
        result = np.zeros((len(rows), 12), np.float32)
        result[:, :3] = centers[rows]
        result[:, 3] = alpha[rows]
        result[:, 4:7] = np.column_stack((c[rows], -b[rows], a[rows]))/det[rows, None]
        result[:, 8:11] = block.colors(-axes[2], start+rows)
        if not np.isfinite(result).all():
            raise ValueError("projection")
        yield result, lo, hi-lo+1


def build_tiles(camera, blocks, size, far=1., policy=GaussianPolicy(), *, middle=0.):
    """在分配逐区块记录前核对总量。透明度为零、退化和出界高斯不参与排序。"""
    w, h = map(int, size)
    if not 0 < w <= 65536 or not 0 < h <= 65536 or not np.isfinite(far) or far <= 0:
        raise ValueError("size/far")
    width = (w+TILE-1)//TILE
    count = width*((h+TILE-1)//TILE)
    layers = [row for block in sorted(blocks, key=lambda b: b.block_id)
              for row in _project(camera, block, (w, h), far, policy, middle)]
    if not layers:
        return TileLists(np.zeros((0, 12), np.float32), np.zeros(count+1, np.uint32),
                         np.empty(0, np.uint32), 0, (w, h), 4*(count+1), False)
    ellipses, lo, span = (np.concatenate(parts, axis=0) for parts in zip(*layers))
    del layers
    amounts = np.prod(span, axis=1, dtype=np.int64)
    ends = np.cumsum(amounts, dtype=np.int64)
    total = int(ends[-1])
    offsets = np.zeros(count+1, dtype=np.uint32)
    storage = sum(a.nbytes for a in (ellipses, lo, span, amounts, ends, offsets))
    if total > policy.record_limit:
        return TileLists(ellipses, offsets, np.empty(0, np.uint32), total, (w, h), storage, True)
    # 前缀和后展开每个椭圆覆盖的屏幕区块，按区块、深度、稳定数据行排序。
    keys = np.empty(total, np.uint32)
    rows = np.empty(total, np.uint32)
    for start in range(0, total, 262144):
        offset = slice(start, min(total, start+262144))
        record = np.arange(offset.start, offset.stop, dtype=np.int64)
        ids = np.searchsorted(ends, record, side="right")
        local = record-ends[ids]+amounts[ids]
        u = lo[ids, 0]+local%span[ids, 0]
        v = lo[ids, 1]+local//span[ids, 0]
        keys[offset] = v*width+u
        rows[offset] = ids
    offsets[1:] = np.cumsum(np.bincount(keys, minlength=count), dtype=np.uint64)
    order = np.lexsort((ellipses[rows, 2], keys))
    storage += total*(4+4+4+8+4)
    return TileLists(ellipses, offsets, rows[order], total, (w, h), storage, False)


def compose(lists, depth, pixels, policy):
    """按排序分批计算。各批传递剩余透射率，保留真实不透明深度和提前终止条件。"""
    stats = lists.stats()
    if lists.overflow:
        return stats
    w, h = lists.size
    width = (w+TILE-1)//TILE
    tile_pixels = np.arange(TILE*TILE)
    tx, ty = tile_pixels%TILE, tile_pixels//TILE
    counts = np.diff(lists.offsets)
    contributions = 0
    for first in range(0, len(counts), 128):
        tiles = np.flatnonzero(counts[first:first+128])+first
        if not len(tiles):
            continue
        px = (tiles%width*TILE)[:, None]+tx
        py = (tiles//width*TILE)[:, None]+ty
        valid = (px < w) & (py < h)
        pixel = np.where(valid, py*w+px, 0)
        opaque = np.where(valid, depth[pixel], -np.inf)
        light = np.zeros((*pixel.shape, 3), dtype=float)
        remaining = np.ones(pixel.shape, dtype=float)
        # 各块单独跟踪已完成的像素。触发早停时不用横跨整个资产的片段矩阵。
        for start in range(0, int(counts[tiles].max()), 32):
            active = np.flatnonzero((counts[tiles] > start) & (remaining > policy.min_transmittance).any(axis=1))
            if not len(active):
                break
            tile = tiles[active]
            step = min(32, int(counts[tile].max())-start)
            slots = start+np.arange(step)
            pos = lists.offsets[tile, None] + slots
            data = lists.ellipses[lists.indices[np.minimum(pos, lists.records-1)]]
            x, y, z, alpha, a, b, c = data[:, :, :7].transpose(2, 0, 1)[:, :, :, None]
            dx = px[active, None, :]+.5-x
            dy = py[active, None, :]+.5-y
            power = a*dx*dx+2*b*dx*dy+c*dy*dy
            mask = ((z < opaque[active, None, :]) & (power <= policy.support**2)
                    & (slots[None, :, None] < counts[tile, None, None]))
            value = np.minimum(.99, alpha*np.exp(-.5*np.maximum(power, 0)))
            value[~mask | (value < policy.min_alpha)] = 0
            trans = np.cumprod(1.-value, axis=1)
            before = np.concatenate((np.ones_like(trans[:, :1]), trans[:, :-1]), axis=1)
            before *= remaining[active, None, :]
            value[before <= policy.min_transmittance] = 0
            contributions += int(np.count_nonzero(value))
            light[active] += np.einsum("ijk,ijc->ikc", value*before, data[:, :, 8:11])
            remaining[active] *= np.prod(1.-value, axis=1)
        hits = pixel[valid]
        result = light[valid]*255 + pixels[hits, :3]*remaining[valid, None]
        pixels[hits, :3] = np.clip(np.rint(result), 0, 255).astype(np.uint8)
    stats["contributions"] = contributions
    return stats
