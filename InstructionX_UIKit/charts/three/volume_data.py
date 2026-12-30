# -*- coding: utf-8 -*-
"""共享体数据标定和探针。数组按 k、j、i 存储，公开坐标依次为 i、j、k。"""

from itertools import product

import numpy as np

from ..field_data import finite_array


CORNERS = np.array(list(product((0, 1), repeat=3)), dtype=np.intp)


def triple(values, name):
    a = finite_array(values, name, 1).astype(np.float64, copy=False)
    if a.shape != (3,):
        raise ValueError(f"{name} 需要三个数")
    return a


class Calibration:
    def __init__(self, data):
        self.origin = triple(data.get("origin", [0]*3), "origin")
        self.spacing = triple(data.get("spacing", [1]*3), "spacing")
        direction = finite_array(data.get("direction", np.eye(3)), "direction", 2)
        if np.any(self.spacing <= 0.) or direction.shape != (3, 3):
            raise ValueError("间距必须为正，方向需要三行三列")
        self.linear = direction * self.spacing
        if not np.isfinite(self.linear).all() or np.linalg.cond(self.linear) >= 1.e12:
            raise ValueError("方向和间距组合不可逆或病态")
        self.inverse = np.linalg.inv(self.linear)
        self.handedness = -1 if np.linalg.det(self.linear) < 0 else 1
        self.units = data.get("axisUnits", [""]*3)
        if (not isinstance(self.units, (tuple, list)) or len(self.units) != 3
                or any(not isinstance(s, str) for s in self.units)):
            raise ValueError("axisUnits 需要三个轴单位")
        self.unit = data.get("unit", "")
        if not isinstance(self.unit, str):
            raise ValueError("unit 必须为字符串")

    def world(self, ijk):
        return self.origin + np.asarray(ijk) @ self.linear.T

    def index(self, world):
        return (np.asarray(world) - self.origin) @ self.inverse.T


class Volume(Calibration):
    """整帧与修订共用同一坐标系。有效域不以零值或最小值代替缺测。"""

    def __init__(self, data, *, previous=None, touched=None):
        source = data if isinstance(data, dict) else {"values": data}
        super().__init__(source)
        if source.get("order", "kji") != "kji":
            raise ValueError("体数据需要 kji 轴序")
        self.location = source.get("location", "center")
        if self.location not in ("center", "vertex"):
            raise ValueError("location 需要 center 或 vertex")
        if "values" in source and "V" in source:
            raise ValueError("不能同时提供 values 和 V")
        values = source.get("values", source.get("V"))
        self.values = finite_array(values, "values", 3, allow_missing=True)
        if min(self.values.shape) < 2:
            raise ValueError("三维标量体每一维至少需要两个采样点")
        self.size = np.array(self.values.shape[::-1])
        self.maximum = self.size - 1
        implicit = self.values.dtype.kind in "iu" and "mask" not in source and "valid" not in source
        self.valid = (np.broadcast_to(np.bool_(True), self.values.shape) if implicit
                      else np.isfinite(self.values))
        for key in ("valid", "mask"):
            if key not in source:
                continue
            bits = np.asarray(source[key])
            if (bits.shape != self.values.shape or bits.dtype.kind not in "bui"
                    or bits.max() > 1 or bits.min() < 0):
                raise ValueError(f"{key} 需要同形布尔数组")
            self.valid &= bits.astype(bool) if key == "valid" else ~bits.astype(bool)
        self.valid.setflags(write=False)
        self.full = implicit or bool(self.valid.all())
        self._version = object()
        self._base = None
        if (previous is not None and touched and touched.keys() <= {"values", "V", "valid", "mask"}
                and self.values.shape == previous.values.shape):
            self._base = previous._version
            self._spans = tuple(region for spans in touched.values() for region in spans)
        self.corners = self.world(CORNERS * self.maximum)
        if not np.isfinite(self.corners).all():
            raise ValueError("标定范围超出坐标精度")
        self.bounds = np.array((self.corners.min(axis=0), self.corners.max(axis=0)))
        self.source = data

    def dirty(self, previous, size, *, before=0, after=0, cells=False):
        """返回受影响块的 kji 编号。包含邻接样本，跳帧或未知基线时交由完整对照。"""
        if previous is self:
            return set()
        if previous is None or self._base is not previous._version:
            return None
        changed = set()
        for start, stop in self._spans:
            # 块读取 [b*size-before, (b+1)*size+after)，样本区间本身也是左闭右开。
            axes = (range(max(0, a-after)//size, (min(n-int(cells), b+before)+size-1)//size)
                    for a, b, n in zip(start, stop, self.values.shape))
            changed.update(product(*axes))
        return changed

    def clip(self, region):
        if region is None:
            return np.array((np.zeros(3), self.maximum))
        bounds = finite_array(region, "clipBox", 2).astype(float)
        if (bounds.shape != (2, 3) or np.any(bounds[0] < 0)
                or np.any(bounds[1] > self.maximum) or np.any(bounds[0] >= bounds[1])):
            raise ValueError("clipBox 需要体内递增的 ijk 边界")
        return bounds

    @staticmethod
    def nearest(ijk):
        # 变换往返可能把恰好半格的值移到分界两侧，统一取较大的下标。
        return np.floor(np.asarray(ijk)+.5+1.e-10).astype(np.intp)

    def sample(self, ijk, *, method="linear"):
        """在索引坐标上插值，零权重的缺测邻点不应让原始采样点失效。"""
        p = np.asarray(ijk, dtype=float)
        if not p.ndim or p.shape[-1] != 3 or not np.isfinite(p).all():
            raise ValueError("采样位置需要有限三维坐标")
        inside = np.all((p >= -1.e-10) & (p <= self.maximum+1.e-10), axis=-1)
        p = np.clip(p, 0., self.maximum)
        if method == "nearest":
            i, j, k = np.moveaxis(self.nearest(p), -1, 0)
            return np.where(inside & self.valid[k,j,i], self.values[k,j,i], np.nan)
        if method != "linear":
            raise ValueError("体采样支持 linear 和 nearest")
        r = np.rint(p)
        p = np.where(np.abs(p-r) < 1.e-10, r, p)
        lo = np.minimum(p.astype(np.intp), self.maximum-1)
        t = p-lo
        result = np.zeros(p.shape[:-1])
        for offset in CORNERS:
            weight = np.prod(np.where(offset, t, 1.-t), axis=-1)
            i, j, k = np.moveaxis(lo+offset, -1, 0)
            if not self.full:
                inside &= (weight == 0) | self.valid[k,j,i]
            raw = self.values[k,j,i]
            result += np.where(weight == 0, 0, raw)*weight
        return np.where(inside, result, np.nan)

    def probe(self, world, method="linear"):
        ijk = self.index(triple(world, "world"))
        value = float(self.sample(ijk, method=method))
        if not np.isfinite(value):
            return None
        cell = np.clip(self.nearest(ijk), 0, self.maximum)
        row = int(np.ravel_multi_index(tuple(cell[::-1]), self.values.shape))
        raw = self.values.ravel()[row].item()
        return dict(ijk=ijk.tolist(), voxel=cell.tolist(), voxelValue=raw, dataIndex=row,
                    world=np.asarray(world).tolist(), value=value, valueUnit=self.unit,
                    axisUnits=list(self.units), method=method, interpolated=method == "linear" and
                    bool(np.any(np.abs(ijk-cell) > 1.e-10)))
