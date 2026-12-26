# -*- coding: utf-8 -*-
"""三维高斯数据。局部坐标、线性尺度、xyzw 四元数、线性不透明度和实球谐色基。"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite, sqrt

import numpy as np

from .._instruments.model import freeze
from .camera import Vec3, _vector
from .model import _array, _integer, _key


# 实球谐按 l 递增、每阶 m 从 -l 到 l。观察方向从相机指向场景。
def sh_basis(direction, degree):
    x, y, z = _vector(direction)
    length = sqrt(x*x+y*y+z*z)
    if not length or degree not in (0, 1, 2, 3):
        raise ValueError("direction/degree")
    x, y, z = x/length, y/length, z/length
    basis = [.28209479177387814]
    if degree >= 1:
        c = .4886025119029199
        basis.extend((-c*y, c*z, -c*x))
    if degree >= 2:
        c = 1.0925484305920792
        basis.extend((c*x*y, -c*y*z, .31539156525252005*(3*z*z-1), -c*x*z, c*.5*(x*x-y*y)))
    if degree >= 3:
        basis.extend((-.5900435899266435*y*(3*x*x-y*y), 2.890611442640554*x*y*z,
                      -.4570457994644658*y*(5*z*z-1), .3731763325901154*z*(5*z*z-3),
                      -.4570457994644658*x*(5*z*z-1), 1.445305721320277*z*(x*x-y*y),
                      -.5900435899266435*x*(x*x-3*y*y)))
    return np.asarray(basis, dtype=np.float32)


@dataclass(frozen=True, slots=True)
class GaussianPolicy:
    """固定 16×16 物理像素区块。容量不足时报告，绝不隐藏截断。"""

    record_limit: int = 4_194_304
    min_alpha: float = 1./255.
    min_transmittance: float = 1.e-4
    min_variance: float = .3
    support: float = 3.
    opacity: float = 1.

    def __post_init__(self):
        if (not 1 <= _integer(self.record_limit) <= 0x3fffffff
                or not 0 < self.min_alpha < 1 or not 0 <= self.min_transmittance < 1
                or not isfinite(self.min_variance) or self.min_variance <= 0
                or not 0 < self.support <= 4 or not 0 <= self.opacity <= 1):
            raise ValueError("gaussian_policy")

    def _screen_pad(self, dpr):
        # 世界包围盒已覆盖三维尺度。投影后还要增加最小方差的屏幕支撑范围。
        # 目标尺寸按物理像素取整，向边缘保守扩展半个像素。
        return (self.support*sqrt(self.min_variance)+.5)/dpr


def _f32(values, cols, count):
    values = _array(values, cols, count=count).astype(np.float32, copy=False)
    if not np.isfinite(values).all():
        raise ValueError("finite")
    return freeze(values)


def axes3(q):
    """返回每个四元数对应的旋转矩阵，列为局部主轴。"""
    x, y, z, w = q.T
    return np.array(((1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)),
                     (2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)),
                     (2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)))).transpose(2, 0, 1)


@dataclass(frozen=True, slots=True, eq=False)
class GaussianBlock:
    """局部中心、三个正尺度、四元数、透明度和 [N,(阶数+1)²,3] 系数均按 float32 保存。"""

    block_id: str
    centers: np.ndarray
    scales: np.ndarray
    rotations: np.ndarray
    opacity: np.ndarray
    sh: np.ndarray
    frame_id: str = "map"
    revision: int = 0
    origin: Vec3 = (0., 0., 0.)
    layer: str = "gaussian"
    bounds: tuple[Vec3, Vec3] = field(init=False)

    def __post_init__(self):
        _key(self.block_id)
        _key(self.frame_id)
        _key(self.layer)
        _integer(self.revision)
        origin = _vector(self.origin)
        centers = _f32(self.centers, 3, None)
        n = len(centers)
        if not n:
            raise ValueError("empty")
        scales = _f32(self.scales, 3, n)
        q = _f32(self.rotations, 4, n)
        alpha = _f32(self.opacity, None, n)
        if (scales <= 0).any() or np.any((alpha < 0) | (alpha > 1)):
            raise ValueError("scale/opacity")
        norm = np.sqrt(np.einsum("ij,ij->i", q, q, dtype=float))
        if (norm <= 1.e-12).any():
            raise ValueError("rotation")
        q = freeze((q/norm[:, None]).astype(np.float32))
        sh = np.asarray(self.sh)
        if (sh.ndim != 3 or sh.shape[0] != n or sh.shape[1] not in (1, 4, 9, 16)
                or sh.shape[2] != 3 or sh.dtype.kind not in "fiu"):
            raise ValueError("sh")
        sh = freeze(sh.astype(np.float32, copy=False))
        if not np.isfinite(sh).all():
            raise ValueError("sh")
        for name, value in (("origin", origin), ("centers", centers), ("scales", scales),
                            ("rotations", q), ("opacity", alpha), ("sh", sh)):
            object.__setattr__(self, name, value)
        # 最大支撑半径取四倍标准差，覆盖允许的全部样式。分片避免大资产产生额外整图矩阵。
        lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
        for start in range(0, n, 65536):
            sub = slice(start, start+65536)
            matrix = axes3(q[sub].astype(float))*scales[sub, None, :]
            radius = 4.*np.sqrt(np.einsum("ijk,ijk->ij", matrix, matrix))
            lo = np.minimum(lo, (centers[sub]-radius).min(axis=0))
            hi = np.maximum(hi, (centers[sub]+radius).max(axis=0))
        object.__setattr__(self, "bounds", (_vector(lo+origin), _vector(hi+origin)))

    @classmethod
    def from_rgb(cls, block_id, centers, scales, rotations, opacity, rgb, **options):
        """将 [0,1] 的 RGB 转为零阶色基，不改变调用方的颜色空间。"""
        rgb = _array(rgb, 3, count=len(centers))
        if np.any((rgb < 0) | (rgb > 1)):
            raise ValueError("rgb")
        sh = (rgb.astype(np.float32)-.5)/np.float32(.28209479177387814)
        return cls(block_id, centers, scales, rotations, opacity, sh[:, None, :], **options)

    @property
    def degree(self):
        return (1, 4, 9, 16).index(self.sh.shape[1])

    @property
    def nbytes(self):
        return sum(v.nbytes for v in (self.centers, self.scales, self.rotations, self.opacity, self.sh))

    def colors(self, direction, rows=slice(None)):
        basis = sh_basis(direction, self.degree)
        return np.clip(.5+np.einsum("k,nkc->nc", basis, self.sh[rows]), 0., 1.)

    def covariance(self, rows=slice(None)):
        """生成 R diag(s²) Rᵀ。整数下标也保留首维。"""
        q = self.rotations[rows].reshape(-1, 4).astype(float)
        m = axes3(q)*self.scales[rows].reshape(-1, 1, 3)
        return m @ m.transpose(0, 2, 1)
