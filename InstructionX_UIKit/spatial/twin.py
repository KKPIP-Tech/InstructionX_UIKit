# -*- coding: utf-8 -*-
"""可复用三角网格、刚体部件树和传感器范围。所有资产由调用方提供。"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import cos, hypot, isfinite, pi, sin

import numpy as np

from .._instruments.model import freeze
from .camera import _vector
from .transform import Pose


def _identifier(key):
    if not isinstance(key, str) or not key.strip():
        raise ValueError("id")


@dataclass(frozen=True, slots=True, eq=False)
class MeshAsset:
    """共用顶点和索引的三角网格。顶点单位为米，颜色为 [0,1] 线性属性。"""

    mesh_id: str
    vertices: np.ndarray
    faces: np.ndarray
    revision: int = 0
    colors: np.ndarray | None = None
    normals: np.ndarray | None = None
    bounds: tuple = field(init=False)

    def __post_init__(self):
        _identifier(self.mesh_id)
        if type(self.revision) is not int or self.revision < 0:
            raise ValueError("revision")
        v = np.asarray(self.vertices, np.float32)
        f = np.asarray(self.faces)
        if v.ndim != 2 or v.shape[1] != 3 or not len(v) or not np.isfinite(v).all():
            raise ValueError("vertices")
        if (f.ndim != 2 or f.shape[1] != 3 or not len(f) or f.dtype.kind not in "iu"
                or f.min() < 0 or f.max() >= len(v)):
            raise ValueError("indices")
        f = f.astype(np.uint32, copy=False)
        if self.colors is not None:
            colors = np.asarray(self.colors, np.float32)
            if colors.shape != v.shape or not np.isfinite(colors).all() or colors.min() < 0 or colors.max() > 1:
                raise ValueError("colors")
            object.__setattr__(self, "colors", freeze(colors))
        if self.normals is None:
            normals = np.zeros_like(v)
            for start in range(0, len(f), 65536):
                indices = f[start:start+65536].T
                a, b, c = v[indices]
                n = np.cross(b-a, c-a)
                for rows in indices:
                    np.add.at(normals, rows, n)
        else:
            normals = np.asarray(self.normals, np.float32)
        if normals.shape != v.shape or not np.isfinite(normals).all():
            raise ValueError("normals")
        lengths = np.linalg.norm(normals, axis=1, keepdims=True)
        normals = np.divide(normals, lengths, out=np.zeros_like(v), where=lengths > 0)
        object.__setattr__(self, "normals", freeze(normals))
        object.__setattr__(self, "vertices", freeze(v))
        object.__setattr__(self, "faces", freeze(f))
        object.__setattr__(self, "bounds", (tuple(v.min(axis=0)), tuple(v.max(axis=0))))


@dataclass(frozen=True, slots=True)
class Joint:
    """角度单位为弧度，伸缩量为米。轴为部件局部轴。"""

    kind: str
    axis: tuple[float, float, float]
    limits: tuple[float, float] | None = None

    def __post_init__(self):
        a = _vector(self.axis)
        length = hypot(*a)
        if length < 1.e-12 or self.kind not in ("revolute", "prismatic"):
            raise ValueError("joint")
        object.__setattr__(self, "axis", tuple(v/length for v in a))
        if self.limits is not None:
            lo, hi = _vector(self.limits, 2)
            if hi < lo:
                raise ValueError("limits")
            object.__setattr__(self, "limits", (lo, hi))

    def matrix(self, value):
        if not isfinite(value) or self.limits is not None and not self.limits[0] <= value <= self.limits[1]:
            raise ValueError("joint_value")
        if self.kind == "prismatic":
            return Pose(tuple(v*value for v in self.axis)).matrix()
        return Pose(rotation=(*[v*sin(value*.5) for v in self.axis], cos(value*.5))).matrix()


@dataclass(frozen=True, slots=True)
class Sensor:
    """传感器扇形范围。角度为弧度，局部 X 轴为前向。"""

    distance: float
    aperture: float
    offset: Pose = Pose()
    channel: str = "scan"

    def __post_init__(self):
        if (not isfinite(self.distance) or self.distance <= 0 or not 0 < self.aperture <= 2*pi
                or self.channel not in ("pose", "scan") or not isinstance(self.offset, Pose)):
            raise ValueError("sensor")


@dataclass(frozen=True, slots=True)
class Entity:
    """部件相对父级定位。根部件可挂接最新观测位姿，或独立使用固定参考系。"""

    entity_id: str
    mesh_id: str | None = None
    pose: Pose = Pose()
    parent: str | None = None
    frame_id: str | None = None
    joint: Joint | None = None
    sensor: Sensor | None = None
    tracked: bool = False
    role: str = "instrument.actual"
    layer: str = "entities"
    label: str = ""
    fallback_size: tuple[float, float, float] = (1., 1., 1.)
    scale: float = 1.

    def __post_init__(self):
        for key in (self.entity_id, self.layer, self.role):
            _identifier(key)
        for key in (self.parent, self.frame_id, self.mesh_id):
            if key is not None:
                _identifier(key)
        if (self.parent and (self.tracked or self.frame_id) or self.tracked and self.frame_id
                or not isinstance(self.pose, Pose) or not isinstance(self.label, str)
                or self.joint is not None and not isinstance(self.joint, Joint)
                or self.sensor is not None and not isinstance(self.sensor, Sensor)):
            raise ValueError("entity")
        size = _vector(self.fallback_size)
        if min(size) <= 0 or not isfinite(self.scale) or self.scale <= 0:
            raise ValueError("size")
        object.__setattr__(self, "fallback_size", size)


@dataclass(frozen=True, slots=True, eq=False)
class Part:
    entity: Entity
    mesh: MeshAsset | None
    transform: np.ndarray
    bounds: tuple
    stamp_ns: int
    channel: str

    @property
    def missing(self):
        return self.entity.mesh_id is not None and self.mesh is None


def ordered(entities):
    """稳定拓扑遍历。拒绝重复 ID、丢失父级、部件环和多重定位。"""
    todo = {}
    for e in entities:
        if not isinstance(e, Entity) or e.entity_id in todo:
            raise ValueError("entity")
        todo[e.entity_id] = e
    result = {}
    for e in todo.values():
        chain = {}
        while e.entity_id not in result:
            if e.entity_id in chain:
                raise ValueError("cycle")
            chain[e.entity_id] = e
            if not e.parent:
                break
            if e.parent not in todo:
                raise ValueError("parent")
            e = todo[e.parent]
        result.update(reversed(chain.items()))
    return tuple(result.values())


def _transform_parts(scene, pose, tree, stamp, positions, joints, fixed=None, pose_stamp=None):
    """逐件保留实际定位来源。世界位姿覆盖本件及子树的整机定位依赖。"""
    assets = {asset.mesh_id: asset for asset in scene.meshes}
    world = {}
    parts = []
    known = {entity.entity_id: entity for entity in scene.entities}
    if (set(positions) - known.keys() or set(joints) - known.keys()
            or positions and joints or any(not known[k].joint for k in joints)):
        raise ValueError("part_pose")
    for e in scene.entities:
        if fixed and not positions and e.entity_id in fixed:
            part = fixed[e.entity_id]
            world[e.entity_id] = part
            parts.append(part)
            continue
        sample, channel = scene.stamp_ns, ""
        if e.entity_id in positions:
            matrix = positions[e.entity_id].matrix()
            sample, channel = stamp, "parts"
        else:
            if e.parent:
                if e.parent not in world:
                    continue
                parent = world[e.parent]
                base, sample, channel = parent.transform, parent.stamp_ns, parent.channel
            elif e.tracked:
                if pose is None:
                    continue
                base = pose.matrix()
                sample, channel = stamp if pose_stamp is None else pose_stamp, "pose"
            elif e.frame_id:
                base = tree.matrix(e.frame_id, stamp)
                sample = stamp
            else:
                base = np.eye(4)
            matrix = base @ e.pose.matrix()
            if e.joint and e.entity_id in joints:
                matrix = matrix @ e.joint.matrix(joints[e.entity_id])
                if not channel:
                    sample, channel = stamp, "parts"
        matrix[:3, :3] *= e.scale
        mesh = assets.get(e.mesh_id)
        if mesh:
            low, high = np.asarray(mesh.bounds, float)
        else:
            high = np.asarray(e.fallback_size)*.5
            low = -high
        a = matrix[:3, :3]
        mid = a @ ((low+high)*.5) + matrix[:3, 3]
        pad = np.abs(a) @ ((high-low)*.5)
        part = Part(e, mesh, matrix, (mid-pad, mid+pad), sample, channel)
        world[e.entity_id] = part
        parts.append(part)
    return tuple(parts)
