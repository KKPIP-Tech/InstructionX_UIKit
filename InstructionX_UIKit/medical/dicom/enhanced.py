# -*- coding: utf-8 -*-
"""增强型多帧对象。按逐帧维度与空间约束提取独立体，不沿文件序号拼层。"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

import numpy as np

from ..dimensions import DimensionAxis, DimensionIndex
from ..documents import Geometry, Volume
from ..models import DocumentRef
from ..source import CancelToken, MedicalError
from .images import _functional, frame_geometry, read_dicom_frame


def _many(value):
    return value if isinstance(value, tuple) else () if value is None else (value,)


def _values(doc, n, pointers):
    content = _functional(doc, n, 0x00209111)
    fields = {}
    for key, tag in (("time", 0x00209128), ("layer", 0x00209057)):
        number = content.number(tag, integer=True)
        if number is not None:
            if number < 1:
                raise MedicalError("dicom.dimension")
            fields[key] = number
    stack = content.value(0x00209056)
    if stack is not None:
        fields["stack"] = stack
    for key, macro, tag in (("echo", 0x00189114, 0x00189082), ("b", 0x00189117, 0x00189087),
                            ("cardiac", 0x00189118, 0x00209241)):
        value = _functional(doc, n, macro).number(tag)
        if value is not None:
            fields[key] = value
    diffusion = _functional(doc, n, 0x00189117)
    gradient = diffusion.items(0x00189076)
    if gradient:
        direction = _many(gradient[0].value(0x00189089))
        if len(gradient) != 1 or len(direction) != 3 or not all(map(isfinite, direction)):
            raise MedicalError("dicom.gradient")
        fields["gradient"] = direction
    values = _many(content.value(0x00209157))
    if pointers and len(values) != len(pointers):
        raise MedicalError("dicom.dimension")
    if values and not pointers:
        raise MedicalError("dicom.dimension")
    known = {0x00209057:"layer", 0x00209128:"time", 0x00209056:"stack", 0x00189082:"echo",
             0x00189087:"b", 0x00209241:"cardiac", 0x00189089:"gradient"}
    for tag, value in zip(pointers, values):
        if type(value) is not int or value <= 0:
            raise MedicalError("dicom.dimension")
        key = known.get(tag)
        if key and key in fields:
            continue
        if tag == 0x00200032 and "layer" in fields:
            continue
        # 维度序号不具有 TE、扩散权重或心动相原始值的量纲。
        key = "layer" if tag in (0x00200032, 0x00209057) else f"tag-{tag:08X}"
        fields[key] = value
    if "layer" not in fields:
        geo = frame_geometry(doc, n)
        if geo.space != "LPS":
            raise MedicalError("dicom.geometry")
        fields["layer"] = round(float(geo.affine[:3, 2] @ geo.affine[:3, 3]), 6)
    return fields


def _label(value):
    if isinstance(value, tuple):
        return " / ".join(map(_label, value))
    return str(value) if not isinstance(value, float) else f"{value:.10g}"


@dataclass(frozen=True, slots=True)
class EnhancedSeries:
    """增强型 CT、MR 或颅颌面影像。仅以完整且无冲突的组合生成体。"""

    dataset: object
    index: DimensionIndex
    positions: tuple
    conflicts: tuple

    def _find(self, coordinate):
        items = self.index.candidates(coordinate)
        if not items:
            raise MedicalError("dicom.missing_frame")
        if len(items) != 1:
            raise MedicalError("dicom.duplicate")
        return items[0].fields[0]-1

    def frame(self, indices, *, cancel=None, codecs=None):
        """按完整下标读取唯一源帧，返回对象保留文件内原始帧编号。"""
        return read_dicom_frame(self.dataset, self.index.token, index=self._find(indices),
                                revision=self.index.revision, cancel=cancel, codecs=codecs)

    def volume(self, fixed, *, cancel=None, codecs=None):
        """指定除空间层外的所有轴，按实际世界坐标排序并逐层核对可信空间。"""
        doc = self.dataset
        cancel = cancel or CancelToken(doc.source.limits.timeout_ms)
        if set(fixed) != {a.key for a in self.index.axes if not a.spatial}:
            raise MedicalError("dimension.keys")
        count = len(self.index.axes[-1].labels)
        if count < 2 or not doc.value(0x00200052):
            raise MedicalError("dicom.geometry")
        numbers = [self._find(dict(fixed, layer=k)) for k in range(count)]
        geometries = [frame_geometry(doc, n) for n in numbers]
        if any(g.space != "LPS" or not np.allclose(g.affine[:3, :2], geometries[0].affine[:3, :2],
                                                 rtol=1.e-5, atol=1.e-5) for g in geometries):
            raise MedicalError("dicom.geometry")
        normal = geometries[0].affine[:3, 2]
        xyz = np.stack([g.affine[:3, 3] for g in geometries])
        offsets = xyz @ normal
        order = np.argsort(offsets)
        delta = np.diff(xyz[order], axis=0)
        if min(np.diff(offsets[order])) < 1.e-5 or not np.allclose(delta, delta[0], rtol=1.e-4, atol=1.e-4):
            raise MedicalError("dicom.irregular")
        head = geometries[order[0]].affine.copy()
        head[:3, 2] = delta[0]
        geometry = Geometry(head, "LPS", "mm", "DICOM")
        bits = doc.number(0x00280100, 0, integer=True)
        doc.source.limits.product(count, doc.number(0x00280010, integer=True), doc.number(0x00280011, integer=True),
                                  itemsize=bits//8)
        frames = []
        for i in order:
            frame = read_dicom_frame(doc, self.index.token, index=numbers[i], revision=self.index.revision,
                                     cancel=cancel, codecs=codecs)
            if (frame.pixels.ndim != 2 or frame.valid is not None or
                    frame.dimensions.get("lossy") or frame.dimensions.get("quantitative") is False):
                raise MedicalError("dicom.volume_mapping")
            frames.append(frame)
        first = frames[0]
        if any(f.unit != first.unit for f in frames):
            raise MedicalError("dicom.volume_mapping")
        common = all(f.slope == first.slope and f.intercept == first.intercept for f in frames)
        if not common:
            doc.source.limits.product(count, *first.pixels.shape, itemsize=8)
        voxels = np.stack([f.pixels if common else f.pixels.astype(float)*f.slope+f.intercept for f in frames])
        ref = DocumentRef(self.index.token, first.ref.key, self.index.revision, "DICOM", mapping=first.ref.mapping,
                          fields=tuple(fixed[a.key] for a in self.index.axes[:-1]))
        dims = dict(first.dimensions, indices=dict(fixed), window=first.window, photometric=first.photometric,
                    rescaled=not common)
        cancel.check()
        return Volume(ref, voxels, geometry, first.unit, dims, tuple(f.ref for f in frames),
                      first.slope if common else 1., first.intercept if common else 0.)


def enhanced_series(doc, token, *, revision=0, titles=None, cancel=None):
    """为逐帧功能组建立多维索引，titles 可传入维度键到本地化名称的映射。"""
    cancel = cancel or CancelToken(doc.source.limits.timeout_ms)
    count = doc.number(0x00280008, 1, integer=True)
    shared, groups = doc.items(0x52009229), doc.items(0x52009230)
    instance = doc.value(0x00080018)
    if not instance or not 1 <= count <= doc.source.limits.max_frames or len(groups) != count or len(shared) > 1:
        raise MedicalError("dicom.functional_group")
    pointers = tuple(d.value(0x00209165) for d in doc.items(0x00209222))
    if not all(type(tag) is int for tag in pointers) or len(set(pointers)) != len(pointers):
        raise MedicalError("dicom.dimension")
    rows = []
    for i in range(count):
        cancel.check()
        if shared and shared[0].elements.keys() & groups[i].elements.keys():
            raise MedicalError("dicom.functional_group")
        row = _values(doc, i, pointers)
        if rows and row.keys() != rows[0].keys():
            raise MedicalError("dicom.dimension")
        rows.append(row)
    keys = [k for k in rows[0] if k != "layer"]+["layer"]
    units = {"echo":"ms", "b":"s/mm²", "cardiac":"%"}
    axes, ordinals = [], {}
    for key in keys:
        values = sorted({row[key] for row in rows})
        if key == "layer" and all(type(v) is int for v in values):
            if max(values) > doc.source.limits.max_frames:
                raise MedicalError("limit")
            values = range(1, max(values)+1)
        ordinals[key] = {v: i for i, v in enumerate(values)}
        axes.append(DimensionAxis(key, tuple(map(_label, values)), (titles or {}).get(key, ""),
                                  units.get(key, ""), key == "layer"))
    coords = tuple(tuple(ordinals[k][r[k]] for k in keys) for r in rows)
    refs = [DocumentRef(token, instance, revision, "DICOM", fields=(i+1,)) for i in range(count)]
    index = DimensionIndex(axes, zip(coords, refs), revision=revision)
    duplicates = tuple(k for k, v in index.records.items() if len(v) > 1)
    return EnhancedSeries(doc, index, coords, duplicates)
