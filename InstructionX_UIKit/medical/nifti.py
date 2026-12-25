# -*- coding: utf-8 -*-
"""NIfTI 单文件标量体。保留四维时间轴、两套空间定义以及原始存储值。"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from math import isfinite, prod, sqrt
from struct import unpack_from

import numpy as np

from ._inflate import inflate
from .documents import FrameRef, Geometry, Volume
from .models import DocumentRef, frozen
from .source import CancelToken, MedicalError, SourceSet

_TYPES = {2: "u1", 4: "i2", 8: "i4", 16: "f4", 64: "f8", 256: "i1",
          512: "u2", 768: "u4", 1024: "i8", 1280: "u8"}


def _quaternion(fields, pix):
    b, c, d, *xyz = fields
    size = b*b+c*c+d*d
    if (size > 1.00001 or not np.isfinite(fields).all() or pix[0] not in (-1., 0., 1.)
            or not all(isfinite(s) and s > 0 for s in pix[1:4])):
        raise MedicalError("nifti.quaternion")
    if 1.-size < 1.e-7:
        a = 0.
        b, c, d = (x/sqrt(size) for x in (b, c, d))
    else:
        a = sqrt(1.-size)
    result = np.eye(4)
    result[:3, :3] = np.array([
        [1-2*(c*c+d*d), 2*(b*c-a*d), 2*(b*d+a*c)],
        [2*(b*c+a*d), 1-2*(b*b+d*d), 2*(c*d-a*b)],
        [2*(b*d-a*c), 2*(c*d+a*b), 1-2*(b*b+c*c)],
    ]) * [pix[1], pix[2], -pix[3] if pix[0] < 0 else pix[3]]
    result[:3, 3] = xyz
    return result


def _select(forms, codes, unit, transform):
    matrices = {}
    for name, mat in forms.items():
        if unit is not None:
            mat[:3] *= unit
        try:
            matrices[name] = Geometry(mat, "RAS", "mm" if unit else "", name)
        except (ValueError, np.linalg.LinAlgError):
            raise MedicalError("nifti.transform") from None
    conflict = len(matrices) == 2 and (codes[0] != codes[1] or not np.allclose(
        forms["qform"], forms["sform"], atol=1.e-4, rtol=1.e-6))
    if transform is not None and transform not in matrices:
        raise MedicalError("nifti.transform")
    if transform is None and not conflict:
        transform = "sform" if "sform" in matrices else next(iter(matrices), None)
    return matrices.get(transform, Geometry()), dict(
        qform_code=codes[0], sform_code=codes[1], selected=transform, conflict=conflict,
        transforms={k: mat.tolist() for k, mat in forms.items()})


def read_nifti(source, token, *, transform=None, name=None, key=None, revision=0, cancel=None):
    """读取 .nii 或 .nii.gz，返回保留原始值的三维或四维 Volume。

    冲突时 dimensions["conflict"] 为真，未指定 transform 时不授予空间换算。
    显式选择 qform 或 sform 仅确定该对象的解释，跨对象叠加还须核对共同参考。
    """
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    name = name or source.primary
    if source.read(name, length=2, cancel=cancel) == b"\x1f\x8b":
        raw = inflate(source, name, cancel, gzip=True)
    else:
        raw = None
    size = len(raw) if raw is not None else source.size(name)
    header = raw[:544] if raw is not None else source.read(name, length=min(544, size), cancel=cancel)
    info = _header(header, size, source, name, token, key, revision, transform, raw is not None)
    offset = info._offset
    required = source.limits.product(*info.shape, itemsize=info._dtype.itemsize)
    if raw is None:
        raw = source.read(name, offset=offset, length=required, cancel=cancel)
        offset = 0
    cancel.check()
    voxels = info._array(raw, info.shape, offset)
    result = Volume(info.ref, voxels, info.geometry, dimensions=info.dimensions,
                    slope=info.slope, intercept=info.intercept)
    cancel.check()
    return result


@dataclass(frozen=True, slots=True, eq=False)
class NiftiSlices:
    """只保存头和来源，调用 frame 时独立读取指定层。由 open_nifti 建立。"""

    ref: DocumentRef
    shape: tuple[int, ...]
    geometry: Geometry
    dimensions: Mapping
    slope: float
    intercept: float
    _source: SourceSet
    _name: str
    _offset: int
    _dtype: np.dtype

    def _array(self, data, shape, offset=0):
        values = np.frombuffer(data, dtype=self._dtype, count=prod(shape), offset=offset)
        return values.reshape(shape).astype(self._dtype.newbyteorder("="), copy=False)

    def frame(self, layer, *, time=0, cancel=None):
        """读取零基层和可选时相。空间原点随层移动，时间为相对第一帧的纳秒数。"""
        cancel = cancel or CancelToken(self._source.limits.timeout_ms)
        cancel.check()
        depth, rows, columns = self.shape[-3:]
        timed = len(self.shape) == 4
        if type(layer) is not int or not 0 <= layer < depth:
            raise MedicalError("nifti.layer")
        if type(time) is not int or not 0 <= time < (self.shape[0] if timed else 1):
            raise MedicalError("volume.time")
        length = self._source.limits.product(rows, columns, itemsize=self._dtype.itemsize)
        pos = self._offset + (time*depth+layer)*length
        raw = self._source.read(self._name, offset=pos, length=length, cancel=cancel)
        plane = self.geometry
        if plane.affine is not None:
            mat = plane.affine.copy()
            mat[:3, 3] += mat[:3, 2]*layer
            plane = replace(plane, affine=mat)
        ref = replace(self.ref, fields=(time, layer) if timed else (layer,))
        dt = self.dimensions["interval_ns"]
        dims = dict(self.dimensions, layer=layer+1)
        if timed:
            dims["frame"] = time+1
        frame = FrameRef(ref, self._array(raw, (rows, columns)), plane, dims,
                         slope=self.slope, intercept=self.intercept,
                         timestamp_ns=time*dt if dt else None)
        cancel.check()
        return frame


def open_nifti(source, token, *, transform=None, name=None, key=None, revision=0, cancel=None):
    """只索引未压缩单文件 .nii。总文件受输入预算约束，单层受解码预算约束。"""
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    name = name or source.primary
    size = source.size(name)
    head = source.read(name, length=min(4, size), cancel=cancel)
    if head.startswith(b"\x1f\x8b"):
        raise MedicalError("nifti.compressed")
    need = 544 if len(head) == 4 and any(unpack_from(e+"i", head)[0] == 540 for e in "<>") else 352
    header = head + source.read(name, offset=len(head), length=min(size, need)-len(head), cancel=cancel)
    info = _header(header, size, source, name, token, key, revision, transform, False)
    cancel.check()
    return info


def _header(header, size, source, name, token, key, revision, transform, compressed):
    endian = next((e for e in ("<", ">") if len(header) >= 4 and
                   unpack_from(e+"i", header)[0] in (348, 540)), None)
    if not endian:
        raise MedicalError("nifti.header")
    length = unpack_from(endian+"i", header)[0]
    v1 = length == 348
    if size < length+4:
        raise MedicalError("truncated")
    if (v1 and header[344:348] != b"n+1\x00" or
            not v1 and header[4:12] != b"n+2\x00\r\n\x1a\n"):
        raise MedicalError("nifti.magic")

    def field(one, two):
        fmt, pos = one if v1 else two
        return unpack_from(endian+fmt, header, pos)

    dims = field(("8h", 40), ("8q", 16))
    kind, bits = field(("2h", 70), ("2h", 12))
    if dims[0] not in (3, 4) or kind not in _TYPES:
        raise MedicalError("nifti.type")
    dtype = np.dtype(endian+_TYPES[kind])
    if bits != dtype.itemsize*8:
        raise MedicalError("nifti.depth")
    shape = dims[dims[0]:0:-1]
    if any(n < 1 for n in shape):
        raise MedicalError("dimension")
    source.limits.product(*shape[-2:], itemsize=dtype.itemsize)
    required = prod(shape)*dtype.itemsize
    if dims[3]*(dims[4] if dims[0] == 4 else 1) > source.limits.max_frames:
        raise MedicalError("limit")
    offset, = field(("f", 108), ("q", 168))
    if not isfinite(offset) or offset < length+4 or offset % 16 != 0:
        raise MedicalError("nifti.offset")
    offset = int(offset)
    if required+offset > size:
        raise MedicalError("truncated")
    slope, intercept = field(("2f", 112), ("2d", 176))
    if not slope:
        slope, intercept = 1., 0.
    if not isfinite(slope) or not isfinite(intercept):
        raise MedicalError("nifti.scale")
    pix = field(("8f", 76), ("8d", 104))
    units, = field(("B", 123), ("i", 500))
    space_scale = {1: 1000., 2: 1., 3: .001}.get(units & 7)
    period = {8: 1.e9, 16: 1.e6, 24: 1.e3}.get(units & 56)
    dt = pix[4]*period if period and dims[0] == 4 else None
    codes = field(("2h", 252), ("2i", 344))
    if any(code < 0 or code > 5 for code in codes):
        raise MedicalError("nifti.transform")
    forms = {}
    if codes[0]:
        forms["qform"] = _quaternion(field(("6f", 256), ("6d", 352)), pix)
    if codes[1]:
        mat = np.eye(4)
        mat[:3] = np.reshape(field(("12f", 280), ("12d", 400)), (3, 4))
        forms["sform"] = mat
    geometry, metadata = _select(forms, codes, space_scale, transform)
    metadata.update(version=1 if v1 else 2, units=units, compressed=compressed,
                    interval_ns=round(dt) if dt and isfinite(dt) and dt >= 1 else None)
    ref = DocumentRef(token, key or "volume", revision, "NIfTI", metadata["selected"] or "")
    return NiftiSlices(ref, shape, geometry, frozen(metadata), slope, intercept,
                       source, name, offset, dtype)


def volume_at(volume, index):
    """仅从四维 Volume 提取指定时相，按来源、修订与时相区分引用。"""
    if volume.voxels.ndim != 4 or type(index) is not int or not 0 <= index < len(volume.voxels):
        raise MedicalError("volume.time")
    ref = volume.ref
    selected = DocumentRef(ref.token, ref.key, ref.revision, ref.parser, ref.mapping, (*ref.fields, index))
    return Volume(selected, volume.voxels[index], volume.geometry, volume.unit,
                  dict(volume.dimensions, time=index), slope=volume.slope, intercept=volume.intercept)
