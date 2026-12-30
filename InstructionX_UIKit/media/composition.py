# -*- coding: utf-8 -*-
"""源像素上的构图变换。显示倍率独立于宿主保存的构图矩阵。"""

from dataclasses import dataclass, replace
from fractions import Fraction
from math import ceil, gcd, isfinite, lcm

from PySide6.QtCore import QPointF
from PySide6.QtGui import QTransform

from .sequence import EditConflict
from .timing import rational


def _pair(value):
    if len(value) != 2 or any(type(n) is not int or n <= 0 for n in value):
        raise EditConflict("size")
    return tuple(value)


def _coefficients(matrix):
    if not isinstance(matrix, QTransform):
        if len(matrix) == 3 and all(len(row) == 3 for row in matrix):
            # 公共二维数组按列向量书写，Qt 使用行向量。
            matrix = tuple(x for col in zip(*matrix) for x in col)
        if len(matrix) not in (6, 9):
            raise EditConflict("matrix")
        matrix = QTransform(*matrix)
    fields = matrix.m11(), matrix.m12(), matrix.m21(), matrix.m22(), matrix.dx(), matrix.dy()
    if (not matrix.isAffine() or not matrix.isInvertible() or matrix.m33() != 1 or
            not all(map(isfinite, fields))):
        raise EditConflict("matrix")
    return tuple(0.0 if abs(v) < 1e-12 else v for v in fields)


def _snap(value, unit, low, high):
    lo, hi = ceil(low/unit), high//unit
    if lo > hi:
        raise EditConflict("alignment")
    return int(max(lo, min(hi, round(value/unit))))*unit


def _modulus(first, unit, scale, anchor, stride):
    # 固定角点时同时满足尺寸的步长与起点的余数。合并两个线性同余条件。
    if anchor is None:
        return first, unit
    g = gcd(unit*scale, stride)
    gap = anchor-first*scale
    if gap % g:
        raise EditConflict("alignment")
    mod = stride//g
    i = ((gap//g)*pow(unit*scale//g, -1, mod)) % mod
    return first+unit*i, unit*mod


def _nearest(value, low, high, first, step):
    return first+_snap(value-first, step, low-first, high-first)


@dataclass(frozen=True, slots=True)
class CropConstraints:
    """比例为源像素宽高比，可传分数或 (宽, 高)。尺寸与左上角的对齐独立设置。"""

    minimum: tuple = (1, 1)
    size_step: tuple = (1, 1)
    start_step: tuple = (1, 1)
    ratio: Fraction | tuple | None = None
    limit_pivot: bool = True
    clip_to_source: bool = True

    def __post_init__(self):
        for name in ("minimum", "size_step", "start_step"):
            object.__setattr__(self, name, _pair(getattr(self, name)))
        if self.ratio is not None:
            ratio = Fraction(*self.ratio) if isinstance(self.ratio, tuple) else rational(self.ratio)
            if ratio <= 0:
                raise EditConflict("ratio")
            object.__setattr__(self, "ratio", ratio)

    def resolve(self, bounds, size, *, fixed=(None, None), strict=True, axis=None):
        """角点按正交投影选最近可用尺寸。fixed 中非空的坐标是固定的右或下边。"""
        sw, sh = _pair(size)
        x, y, w, h = bounds
        if not all(map(isfinite, bounds)):
            raise EditConflict("bounds")
        mw, mh = self.minimum
        if strict and (w < mw or h < mh):
            raise EditConflict("minimum", (w < mw, h < mh))
        sx, sy = self.start_step
        ax, ay = self.size_step
        right, bottom = fixed
        if self.clip_to_source:
            if right is None:
                x = _snap(x, sx, 0, sw-mw)
            if bottom is None:
                y = _snap(y, sy, 0, sh-mh)
            maxw = right if right is not None else sw-x
            maxh = bottom if bottom is not None else sh-y
        else:
            x, y = round(x/sx)*sx, round(y/sy)*sy
            maxw, maxh = max(sw, w, mw)*4096, max(sh, h, mh)*4096
        if self.ratio:
            a, b = self.ratio.numerator, self.ratio.denominator
            step = lcm(ax//gcd(ax, a), ay//gcd(ay, b))
            first, step = _modulus(0, step, a, right, sx)
            first, step = _modulus(first, step, b, bottom, sy)
            f = w/a if axis == "x" else h/b if axis == "y" else (a*w+b*h)/(a*a+b*b)
            k = _nearest(f, max(mw/a, mh/b), min(maxw//a, maxh//b), first, step)
            w, h = k*a, k*b
        else:
            w = _nearest(w, mw, maxw, *_modulus(0, ax, 1, right, sx))
            h = _nearest(h, mh, maxh, *_modulus(0, ay, 1, bottom, sy))
        if right is not None:
            x = right-w
        if bottom is not None:
            y = bottom-h
        result = int(x), int(y), int(w), int(h)
        self.check(result, size)
        return result

    def check(self, bounds, size):
        x, y, w, h = bounds
        if any(type(i) is not int for i in bounds) or min(w, h) < 1:
            raise EditConflict("bounds")
        if w < self.minimum[0] or h < self.minimum[1]:
            raise EditConflict("minimum", (w < self.minimum[0], h < self.minimum[1]))
        if self.clip_to_source and not (0 <= x <= size[0]-w and 0 <= y <= size[1]-h):
            raise EditConflict("bounds")
        if (any(n % step for n, step in zip(bounds, self.start_step+self.size_step))
                or (self.ratio and self.ratio != Fraction(w, h))):
            raise EditConflict("alignment")
        return True


@dataclass(frozen=True, slots=True)
class MediaTransform:
    """源到项目的仿射矩阵。转轴移动保持矩阵不动，下次变换围绕新轴复合。"""

    bounds: tuple
    matrix: tuple = (1., 0., 0., 1., 0., 0.)
    pivot_uv: tuple = (.5, .5)
    rotation_deg: float = 0.
    mirror_x: bool = False
    mirror_y: bool = False

    def __post_init__(self):
        x, y, w, h = self.bounds
        if (any(type(i) is not int for i in self.bounds) or w < 1 or h < 1 or
                len(self.pivot_uv) != 2 or not all(map(isfinite, (*self.pivot_uv, self.rotation_deg)))):
            raise EditConflict("bounds")
        object.__setattr__(self, "bounds", tuple(self.bounds))
        object.__setattr__(self, "matrix", _coefficients(self.matrix))
        object.__setattr__(self, "pivot_uv", tuple(self.pivot_uv))

    @property
    def pivot(self):
        x, y, w, h = self.bounds
        return x+self.pivot_uv[0]*w, y+self.pivot_uv[1]*h

    def project(self, xy):
        return QTransform(*self.matrix).map(QPointF(*xy)).toTuple()

    def around(self, *, rotate=0., scale=(1., 1.), flip_x=False, flip_y=False):
        """顺时针角度增量，在当前构图的项目平面变换。"""
        a, b = scale
        if not all(map(isfinite, (a, b, rotate))) or min(a, b) <= 0:
            raise EditConflict("matrix")
        x, y = self.project(self.pivot)
        op = QTransform().translate(x, y).rotate(rotate)
        op.scale(-a if flip_x else a, -b if flip_y else b)
        op.translate(-x, -y)
        matrix = QTransform(*self.matrix) * op
        return replace(self, matrix=_coefficients(matrix), rotation_deg=(self.rotation_deg+rotate+180) % 360-180,
                       mirror_x=self.mirror_x != flip_x, mirror_y=self.mirror_y != flip_y)

    def reposition(self, dx, dy, size, constraints=CropConstraints()):
        x, y, w, h = self.bounds
        sx, sy = constraints.start_step
        if constraints.clip_to_source:
            x, y = _snap(x+dx, sx, 0, size[0]-w), _snap(y+dy, sy, 0, size[1]-h)
        else:
            x, y = round((x+dx)/sx)*sx, round((y+dy)/sy)*sy
        return replace(self, bounds=(x, y, w, h))

    def resize(self, handle, point, size, constraints=CropConstraints()):
        x, y, w, h = self.bounds
        u, v = point
        right = x+w if "w" in handle else None
        bottom = y+h if "n" in handle else None
        if "w" in handle:
            x, w = u, right-u
        if "n" in handle:
            y, h = v, bottom-v
        if "e" in handle:
            w = u-x
        if "s" in handle:
            h = v-y
        axis = ("x" if handle in ("w", "e") else "y") if len(handle) == 1 else None
        bounds = constraints.resolve((x, y, w, h), size, fixed=(right, bottom), strict=False, axis=axis)
        return replace(self, bounds=bounds)

    def equivalent(self, other):
        return self.bounds == other.bounds and self.pivot_uv == other.pivot_uv and all(
            abs(a-b) < 1e-9 for a, b in zip(self.matrix, other.matrix))
