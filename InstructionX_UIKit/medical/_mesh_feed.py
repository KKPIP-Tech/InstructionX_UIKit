# -*- coding: utf-8 -*-
"""口扫分区的连续修订、待提交与显式补快照。保留一个观看版本和一个接收版本。"""

from dataclasses import dataclass, replace
from time import monotonic_ns

import numpy as np

from ._render.mesh_geometry import validate_pose
from .documents import Mesh, MeshPatch
from .source import MedicalError


def storage(mesh):
    size = sum(a.nbytes for a in (mesh.vertices, mesh.faces, mesh.normals, mesh.colors, mesh.uv, mesh.source_vertices)
               if a is not None)
    if appearance := mesh.materials.get("appearance"):
        size += sum(len(image[2]) for image in appearance[2])
    return size


@dataclass(frozen=True, slots=True)
class Part:
    mesh: Mesh
    pose: np.ndarray
    state: str = "ready"
    reason: str = ""
    pending: Mesh | None = None
    arrived: int | None = None
    committed: int | None = None
    deadline: int | None = None
    awaiting: int = 0

    def invalid(self, reason, revision):
        return replace(self, state="expired", reason=reason, pending=None, deadline=None,
                       awaiting=max(self.awaiting, revision))


class MeshFeed:
    def __init__(self, *, max_bytes, max_parts):
        if any(type(x) is not int or x < 1 for x in (max_bytes, max_parts)):
            raise MedicalError("mesh.limit")
        self.max_bytes, self.max_parts = max_bytes, max_parts
        self.parts = {}
        self.frozen = None
        self.generation = 0

    @property
    def display(self):
        return self.parts if self.frozen is None else self.frozen

    def check(self, parts, frozen=None):
        if len(parts) > self.max_parts:
            raise MedicalError("mesh.limit")
        seen = set()
        size = 0
        for group in (parts, frozen or {}):
            for item in group.values():
                for mesh in (item.mesh, item.pending):
                    if mesh is not None and id(mesh) not in seen:
                        seen.add(id(mesh))
                        size += storage(mesh)
                        if size > self.max_bytes:
                            raise MedicalError("mesh.limit")

    def reset(self, meshes, poses=None):
        parts = {}
        for mesh in meshes:
            if (not isinstance(mesh, Mesh) or not isinstance(mesh.partition, str)
                    or mesh.partition in parts or len(parts) >= self.max_parts):
                raise MedicalError("mesh.partition")
            key = mesh.partition
            pose = validate_pose((poses or {}).get(key, np.eye(4)))
            parts[key] = Part(mesh, pose)
        self.check(parts)
        self.parts = parts
        self.frozen = None
        self.generation += 1

    def freeze(self):
        if self.frozen is None:
            self.frozen = {k: replace(v, pending=None) for k, v in self.parts.items()}

    def follow(self):
        self.frozen = None

    def mutate(self, key, part):
        self.check({**self.parts, key: part}, self.frozen)
        self.parts[key] = part

    @staticmethod
    def deadline(now, ttl_ms):
        if ttl_ms is None:
            return None
        if type(ttl_ms) is not int or ttl_ms <= 0:
            raise MedicalError("mesh.timeout")
        return now+ttl_ms*1_000_000

    def patch(self, patch, *, ready=True, pose=None, now=None, ttl_ms=None):
        if not isinstance(patch, MeshPatch):
            raise MedicalError("mesh.patch")
        now = monotonic_ns() if now is None else now
        deadline = self.deadline(now, ttl_ms)
        candidate = patch.mesh
        key = candidate.partition
        item = self.parts.get(key)
        target = candidate.ref
        if item is None or patch.base.token != item.mesh.ref.token or target.token != item.mesh.ref.token:
            return "stale"
        current = item.mesh.ref
        if (target.revision <= current.revision or patch.base.revision < current.revision
                or item.pending is not None and target.revision <= item.pending.ref.revision):
            return "stale"
        if item.state == "expired":
            return "snapshot"
        try:
            patch.apply(item.mesh)
            if (current.parser != target.parser or current.mapping != target.mapping or
                    current.fields != target.fields or item.mesh.calibration != candidate.calibration):
                raise ValueError("identity")
            if pose is not None and not np.allclose(validate_pose(pose), item.pose, atol=1.e-8, rtol=0.):
                raise ValueError("pose")
        except ValueError:
            self.parts[key] = item.invalid("discontinuity", target.revision)
            return "snapshot"
        if ready:
            self.mutate(key, Part(candidate, item.pose, "updated", arrived=now, committed=now, deadline=deadline))
            return "updated"
        self.mutate(key, replace(item, pending=candidate, arrived=now, state="pending",
                                 reason="pending", deadline=deadline))
        return "pending"

    def commit(self, key, reference, *, now=None):
        now = monotonic_ns() if now is None else now
        item = self.parts.get(key)
        if item is None or item.pending is None or item.pending.ref != reference:
            return "stale"
        if item.deadline is not None and now >= item.deadline:
            self.parts[key] = item.invalid("timeout", reference.revision)
            return "snapshot"
        self.parts[key] = Part(item.pending, item.pose, "updated", arrived=item.arrived,
                               committed=now, deadline=item.deadline)
        return "updated"

    def snapshot(self, mesh, *, pose=None, now=None, ttl_ms=None):
        item = self.parts.get(mesh.partition)
        now = monotonic_ns() if now is None else now
        if item is None:
            return False
        ref = item.mesh.ref
        minimum = max(ref.revision+1, item.awaiting, item.pending.ref.revision if item.pending else 0)
        if ((ref.key, ref.token) != (mesh.ref.key, mesh.ref.token) or mesh.ref.revision < minimum):
            return False
        if (item.mesh.space, item.mesh.unit, item.mesh.scale, item.mesh.calibration) != (
                mesh.space, mesh.unit, mesh.scale, mesh.calibration):
            raise MedicalError("mesh.calibration")
        pose = item.pose if pose is None else validate_pose(pose)
        self.mutate(mesh.partition, Part(mesh, pose, "updated", arrived=now, committed=now,
                                         deadline=self.deadline(now, ttl_ms)))
        return True

    def expire(self, now=None):
        now = monotonic_ns() if now is None else now
        expired = []
        for key, item in self.parts.items():
            if item.deadline is not None and now >= item.deadline:
                ref = (item.pending or item.mesh).ref
                self.parts[key] = item.invalid("timeout", ref.revision)
                expired.append(key)
        return expired

    def states(self):
        return {key: dict(ref=self.display[key].mesh.ref, latest=item.mesh.ref,
                          pending=item.pending.ref if item.pending else None,
                          state=item.state, reason=item.reason, frozen=self.frozen is not None,
                          arrived_ns=item.arrived, committed_ns=item.committed,
                          minimum_revision=item.awaiting, generation=self.generation)
                for key, item in self.parts.items()}
