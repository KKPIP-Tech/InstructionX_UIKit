# -*- coding: utf-8 -*-
"""只接收已重建的规则体，验证设备、来源、版次、坐标与独立参考体素。"""

from __future__ import annotations

from dataclasses import dataclass
from math import isclose, isfinite

import numpy as np

from ._device_read import check, request
from .documents import Geometry, Volume
from .models import DocumentRef
from .source import MedicalError
from .vendor import VendorIdentity


@dataclass(frozen=True, slots=True)
class VoxelReference:
    """独立参考点。列、行、层为零基中心索引，value 为标定后的体素值。"""

    index: tuple
    world: tuple
    value: float

    def __post_init__(self):
        if (not isinstance(self.index,(tuple,list)) or len(self.index)!=3
                or not all(type(x) is int and x>=0 for x in self.index)
                or not isinstance(self.world,(tuple,list)) or len(self.world)!=3
                or not all(isinstance(x,(float,int)) and isfinite(x) for x in (*self.world,self.value))):
            raise MedicalError("vendor.voxel")
        object.__setattr__(self,"index",tuple(self.index))
        object.__setattr__(self,"world",tuple(self.world))


@dataclass(frozen=True, slots=True, eq=False)
class ReconstructionReference:
    """宿主依据独立参考建立的单份重建约束。两个误差均为相应单位下的绝对值。"""

    source: DocumentRef
    identity: VendorIdentity
    kind: str
    version: str
    purpose: str
    shape: tuple
    geometry: Geometry
    unit: str
    points: tuple
    coordinate_tolerance: float
    value_tolerance: float

    def __post_init__(self):
        if (not isinstance(self.source,DocumentRef) or not isinstance(self.identity,VendorIdentity)
                or not all(isinstance(s,str) and s.strip() and len(s)<=1024
                           for s in (self.kind,self.version,self.purpose,self.unit))
                or not isinstance(self.geometry,Geometry) or not self.geometry.calibrated
                or not self.geometry.space or not isinstance(self.shape,(tuple,list)) or len(self.shape)!=3
                or not all(type(x) is int and x>0 for x in self.shape)
                or not all(isinstance(x,(int,float)) and isfinite(x) and x>=0
                           for x in (self.coordinate_tolerance,self.value_tolerance))
                or not isinstance(self.points,(list,tuple)) or not self.points or len(self.points)>1_000_000):
            raise MedicalError("vendor.reference")
        for sample in self.points:
            if (not isinstance(sample,VoxelReference)
                    or any(i>=size for i,size in zip(sample.index,reversed(self.shape)))
                    or not _near(self.geometry.to_world(sample.index),sample.world,self.coordinate_tolerance)):
                raise MedicalError("vendor.voxel")
        object.__setattr__(self,"shape",tuple(self.shape))
        object.__setattr__(self,"points",tuple(self.points))


def _near(actual, expected, tolerance):
    return np.isfinite(actual).all() and np.allclose(actual,expected,rtol=0,atol=tolerance)


def _authorize(access, reference, cancel):
    if not isinstance(reference,ReconstructionReference):
        raise MedicalError("vendor.reference")
    cancel = check(access,reference.source,"acquisition",cancel,"volume","geometry","probe","statistics")
    if access.identity!=reference.identity or access.expected.syntax!=reference.kind:
        raise MedicalError("unsupported_version")
    return cancel


def verify_reconstruction(access, reference, volume, *, cancel=None):
    """核对获授权主机提供的既有体。任一锚点不符或来源不明时不交付。"""
    cancel = _authorize(access,reference,cancel)
    ref = reference.source
    if (not isinstance(volume,Volume) or not isinstance(volume.ref,DocumentRef)
            or volume.ref.token!=ref.token or volume.ref.key==ref.key
            or volume.ref.revision!=ref.revision or volume.ref.parser!=ref.parser
            or volume.ref.mapping!=ref.mapping):
        raise MedicalError("vendor.reference")
    expected = dict(acquisition=reference.kind, source_key=ref.key, reconstruction=reference.version,
                    purpose=reference.purpose, plugin_version=access.expected.version,
                    device=(access.identity.namespace,access.identity.model,
                            access.identity.firmware,access.identity.edition))
    meta = volume.dimensions
    if (any(meta.get(k)!=v for k,v in expected.items()) or meta.get("quantitative") is not True
            or any(meta.get(k) for k in ("preview","irregular","conflict","lossy","raw"))):
        raise MedicalError("vendor.reference")
    geo, checked = volume.geometry, reference.geometry
    if (volume.voxels.shape!=reference.shape or volume.voxels.dtype.kind not in "iuf"
            or volume.frame_keys and len(volume.frame_keys)!=reference.shape[0]
            or volume.unit!=reference.unit or not isinstance(geo,Geometry) or not geo.calibrated
            or (geo.space,geo.unit,geo.calibration)!=(checked.space,checked.unit,checked.calibration)):
        raise MedicalError("volume.geometry")
    if volume.voxels.nbytes>access.session.decoded_limit:
        raise MedicalError("limit")
    # 核对整个网格边缘，避免方向小误差在远端累计成明显错位。
    corners = np.indices((2,2,2)).reshape(3,-1).T*np.array(reference.shape[::-1])-.5
    if not _near(geo.to_world(corners),checked.to_world(corners),reference.coordinate_tolerance):
        raise MedicalError("volume.geometry")
    for sample in reference.points:
        cancel.check()
        value = float(volume.voxels[sample.index[::-1]])*volume.slope+volume.intercept
        if (not isclose(value,sample.value,rel_tol=0,abs_tol=reference.value_tolerance)
                or not _near(geo.to_world(sample.index),sample.world,reference.coordinate_tolerance)):
            raise MedicalError("vendor.voxel")
    access.session.check()
    cancel.check()
    return volume


def read_reconstructed_volume(access, reference, *, cancel=None):
    """在工作线程通过隔离 SDK 读取已重建结果，参考体素不传给适配器。"""
    cancel = _authorize(access,reference,cancel)
    if not access.expected.isolated:
        raise MedicalError("isolation_required")
    if np.prod(reference.shape,dtype=object)>access.session.decoded_limit:
        raise MedicalError("limit")
    volume = request(access,reference.source,cancel,"volume",isolated=True,kind=reference.kind,
                     version=reference.version,purpose=reference.purpose)
    return verify_reconstruction(access,reference,volume,cancel=cancel)
