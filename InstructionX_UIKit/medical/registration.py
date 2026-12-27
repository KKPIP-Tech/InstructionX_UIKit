# -*- coding: utf-8 -*-
"""有方向的来源绑定与空间映射。只应用宿主明确提供并确认的变换。"""

from dataclasses import dataclass

import numpy as np

from .documents import FrameRef, Mesh, Volume
from .models import DocumentRef, readonly
from .source import MedicalError


def _valid(obj):
    if isinstance(obj, Mesh):
        return bool(obj.unit == "mm" and obj.calibration and obj.space)
    return isinstance(obj, (FrameRef, Volume)) and (obj.geometry.calibrated
            and obj.geometry.unit == "mm" and obj.geometry.space
            and not obj.dimensions.get("conflict") and not obj.dimensions.get("lossy")
            and obj.dimensions.get("quantitative") is not False)


def _mapped(matrix, points):
    try:
        p = np.asarray(points, dtype=float)
    except (TypeError, ValueError):
        raise MedicalError("mapping.point") from None
    if p.ndim not in (1, 2) or p.shape[-1] != 3 or not p.size or not np.isfinite(p).all():
        raise MedicalError("mapping.point")
    return p @ matrix[:3, :3].T+matrix[:3, 3]


@dataclass(frozen=True, slots=True, eq=False)
class SpatialMapping:
    """从 source 的毫米世界坐标到 target 的毫米世界坐标，无隐式坐标系或单位转换。"""

    source: DocumentRef
    target: DocumentRef
    matrix: np.ndarray
    revision: int
    confirmed: bool = False

    def __post_init__(self):
        if (not isinstance(self.source, DocumentRef) or not isinstance(self.target, DocumentRef)
                or type(self.confirmed) is not bool or type(self.revision) is not int or self.revision < 0):
            raise MedicalError("mapping.binding")
        try:
            a = readonly(self.matrix, dtype=float)
            if (a.shape != (4, 4) or not np.isfinite(a).all() or
                    not np.allclose(a[3], (0, 0, 0, 1), atol=1.e-10, rtol=0.)
                    or np.linalg.cond(a[:3, :3]) > 1.e10):
                raise MedicalError("mapping.invalid")
        except (ValueError, TypeError, np.linalg.LinAlgError):
            raise MedicalError("mapping.invalid") from None
        object.__setattr__(self, "matrix", a)

    def accepts(self, source, target):
        """检查方向、来源代次、帧号、修订、空间标定和显式确认。"""
        return bool(self.confirmed and _valid(source) and _valid(target)
                    and self.source == source.ref and self.target == target.ref)

    def inverse(self):
        """显式反向，绑定对象同步互换。"""
        return SpatialMapping(self.target, self.source, np.linalg.inv(self.matrix), self.revision,
                              confirmed=self.confirmed)

    def map_world(self, source, target, points):
        """将一个或一组毫米坐标变换到已核对的另一对象。"""
        if not self.accepts(source, target):
            raise MedicalError("mapping.unconfirmed")
        return _mapped(self.matrix, points)

    def index_matrix(self, source, target):
        """组合来源索引到目标连续体素索引。网格局部点只应用一次源比例。"""
        if not self.accepts(source, target):
            raise MedicalError("mapping.unconfirmed")
        def basis(obj):
            if isinstance(obj, Mesh):
                return np.diag([obj.scale]*3+[1.])
            return obj.geometry.affine

        return readonly(np.linalg.solve(basis(target), self.matrix @ basis(source)))

    def map_index(self, source, target, points):
        """适用于网格原始局部点、零基像素中心和零基体素中心，不夹断越界。"""
        return _mapped(self.index_matrix(source, target), points)

    def locate_surface(self, mesh, volume, hit):
        """从原始分区命中定位到已注册体，忽略屏幕分离、视角和展示位姿。"""
        if (not isinstance(mesh, Mesh) or not isinstance(volume, Volume) or volume.voxels.ndim != 3
                or not isinstance(hit, dict) or hit.get("ref") != mesh.ref
                or hit.get("partition") != mesh.partition):
            raise MedicalError("mapping.pick")
        index = self.map_index(mesh, volume, hit.get("local"))
        if index.ndim != 1 or np.any(index < -1.e-7) or np.any(index > np.array(volume.voxels.shape[::-1])-1+1.e-7):
            raise MedicalError("mapping.bounds")
        nearest = np.floor(index+.5).astype(int)
        world = volume.geometry.to_world(index)
        return dict(source=mesh.ref, target=volume.ref, revision=self.revision,
                    index=tuple(map(float, index)), nearest=tuple(map(int, nearest)),
                    world=tuple(map(float, world)))
