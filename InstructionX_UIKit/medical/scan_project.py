# -*- coding: utf-8 -*-
"""获准口扫工程的分区清单、资源定位与刚体位姿。"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from types import MappingProxyType

import numpy as np

from ._device_read import check, request
from ._mesh_feed import storage
from ._render.mesh_geometry import validate_pose
from .documents import Mesh
from .models import DocumentRef
from .source import MedicalError, resource_key


@dataclass(frozen=True, slots=True, eq=False)
class ScanMember:
    """由宿主确认的工程条目。资源名限于当前来源，范围采用半开字节区间。"""

    partition: str
    resource: str
    span: tuple
    pose: object = field(default_factory=lambda:np.eye(4))
    space: str = ""
    unit: str = ""
    scale: float = 1.
    calibration: str = ""
    registered: bool = False

    def __post_init__(self):
        if (not all(isinstance(x,str) and len(x)<=1024 for x in (
                self.partition, self.resource, self.space, self.unit, self.calibration))
                or not self.partition.strip() or type(self.registered) is not bool
                or not isinstance(self.span,(tuple,list)) or len(self.span)!=2
                or any(type(x) is not int for x in self.span) or not 0<=self.span[0]<self.span[1]
                or not isinstance(self.scale,(float,int)) or not isfinite(self.scale) or self.scale<=0
                or bool(self.unit)!=bool(self.calibration) or self.scale!=1. and not self.unit
                or self.registered and not (self.space and self.unit)):
            raise MedicalError("mesh.partition")
        object.__setattr__(self,"resource",resource_key(self.resource))
        object.__setattr__(self,"span",tuple(self.span))
        object.__setattr__(self,"pose",validate_pose(self.pose))


@dataclass(frozen=True, slots=True, eq=False)
class ScanProject:
    """一次性核对完毕的同源工程，位姿与分区键可直接传入 MeshView。"""

    ref: DocumentRef
    members: tuple
    meshes: tuple

    @property
    def poses(self):
        return MappingProxyType({m.partition:m.pose for m in self.members})

    @property
    def registered(self):
        return tuple(m.partition for m in self.members if m.registered)


def read_scan_project(access, ref, members, *, cancel=None):
    """逐项请求规范 Mesh，拒绝部分交付及未经确认的单位、位姿、来源或分区。"""
    cancel = check(access,ref,"mesh",cancel,"decode")
    source = access.session.source
    if (not isinstance(members,(tuple,list)) or not 0<len(members)<=source.limits.max_elements
            or not all(isinstance(m, ScanMember) for m in members)):
        raise MedicalError("mesh.partition")
    members = tuple(members)
    if (len({m.partition for m in members})!=len(members)
            or len({(m.space,m.unit) for m in members if m.registered})>1):
        raise MedicalError("mesh.partition")
    for member in members:
        if member.span[1]>source.size(member.resource):
            raise MedicalError("truncated")
        if member.unit:
            access.require("geometry")
    meshes = []
    remaining = access.session.decoded_limit
    for member in members:
        cancel.check()
        mesh = request(access,ref,cancel,"mesh",partition=member.partition,resource=member.resource,
                       span=member.span,remaining=remaining)
        if (not isinstance(mesh,Mesh) or mesh.ref!=ref or mesh.partition!=member.partition
                or (mesh.space,mesh.unit,mesh.scale,mesh.calibration) != (
                    member.space,member.unit,member.scale,member.calibration)):
            raise MedicalError("vendor.reference")
        remaining -= storage(mesh)
        if remaining<0:
            raise MedicalError("limit")
        meshes.append(mesh)
    access.session.check()
    cancel.check()
    return ScanProject(ref,members,tuple(meshes))
