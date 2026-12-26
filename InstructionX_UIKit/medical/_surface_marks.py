# -*- coding: utf-8 -*-
"""曲面标注的绑定和导入核对。持久化只记录源几何和依据，不缓存测量结果。"""

from collections.abc import Mapping
from dataclasses import asdict
from itertools import combinations
from uuid import uuid4

import numpy as np

from ._render.mesh_geometry import apply
from ._surface_geometry import angle, fingerprint, position
from .documents import Annotation
from .models import frozen
from .source import MedicalError


COUNTS = {"distance": 2, "path": 2, "angle": 3, "section": 3, "point": 1}


def from_pick(hit):
    p = {"partition": hit["partition"]}
    if hit.get("face") is None:
        return {**p, "vertex": hit["vertex"]}
    return {**p, "face": hit["face"], "barycentric": tuple(map(float, hit["barycentric"]))}


class SurfaceBinding:
    """绑定一个视口。摘要按分区对象复用，相机、分层显示偏移和样式均不参与。"""

    def __init__(self, view):
        self.view = view
        self._cache = {}

    def purge(self):
        current = self.view.partitions()
        self._cache = {k: pair for k, pair in self._cache.items() if current.get(k) is pair[0]}

    def _context(self, key):
        item = self.view._need(key)
        mesh = item.mesh
        if not self.view.can_measure_between(key, key):
            raise MedicalError("surface.stale")
        if self._cache.get(key, (None,))[0] is not mesh:
            self._cache[key] = mesh, fingerprint(mesh)
        return dict(ref=asdict(mesh.ref), digest=self._cache[key][1], unit=mesh.unit, scale=mesh.scale,
                    calibration=mesh.calibration, space=mesh.space, pose=item.pose.tolist())

    def inspect(self, mode, anchors, *, partial=False):
        if mode not in COUNTS or not (0 < len(anchors) <= COUNTS[mode]):
            raise MedicalError("surface.count")
        if not partial and len(anchors) != COUNTS[mode]:
            raise MedicalError("surface.count")
        if not all(isinstance(a, Mapping) and isinstance(a.get("partition"), str) for a in anchors):
            raise MedicalError("surface.anchor")
        keys = list(dict.fromkeys(a["partition"] for a in anchors))
        entries = {k: self._context(k) for k in keys}
        if mode in ("path", "section") and (len(keys) > 1 or any("face" not in a for a in anchors)):
            raise MedicalError("surface.faces")
        if any(not self.view.can_measure_between(a, b) for a, b in combinations(keys, 2)):
            raise MedicalError("surface.registration")
        coordinates = []
        for a in anchors:
            key = a["partition"]
            try:
                xyz = position(self.view._need(key).mesh, a)
            except MedicalError:
                raise
            except (ValueError, TypeError, OverflowError):
                raise MedicalError("surface.anchor") from None
            coordinates.append(tuple(map(float, xyz)))
        return frozen(entries), tuple(coordinates)

    def create(self, mode, anchors, *, previous=None, key=None):
        anchors = tuple(anchors)
        entries, _ = self.inspect(mode, anchors)
        first = self.view._need(anchors[0]["partition"]).mesh
        return Annotation(first.ref, previous.key if previous else key or uuid4().hex,
                          "surface."+mode, anchors, first.space,
                          previous.revision+1 if previous else 0, dict(bindings=entries))

    def verify(self, item, *, new_calibration=False):
        if not isinstance(item, Annotation) or not isinstance(item.kind, str) or not item.kind.startswith("surface."):
            raise MedicalError("surface.kind")
        mode = item.kind[8:]
        bindings, local = self.inspect(mode, item.anchors)
        first = self.view._need(item.anchors[0]["partition"]).mesh
        if item.ref != first.ref or item.space != first.space:
            raise MedicalError("surface.reference")
        if set(item.metadata) != {"bindings"} or not isinstance(item.metadata["bindings"], Mapping):
            raise MedicalError("surface.binding")
        previous = item.metadata["bindings"]
        if previous.keys() != bindings.keys():
            raise MedicalError("surface.binding")
        for key, expected in bindings.items():
            actual = previous[key]
            if not isinstance(actual, Mapping) or actual.keys() != expected.keys():
                raise MedicalError("surface.binding")
            for field in ("ref", "digest", "space", "pose", "unit", "scale", "calibration"):
                if new_calibration and field in ("unit", "calibration", "scale"):
                    continue
                if actual[field] != expected[field]:
                    raise MedicalError("surface."+field)
        return local

    def calibrated(self, item):
        """只有显式动作可以接纳新标尺。拓扑、空间、来源或配准的变化仍然拒绝。"""
        self.verify(item, new_calibration=True)
        for a in item.anchors:
            mesh = self.view._need(a["partition"]).mesh
            if not mesh.calibration or not mesh.unit:
                raise MedicalError("surface.calibration")
        return self.create(item.kind[8:], item.anchors, previous=item)

    def read(self, item):
        local = self.verify(item)
        mode = item.kind[8:]
        keys = tuple(a["partition"] for a in item.anchors)
        first = self.view._need(keys[0]).mesh
        known = bool(first.calibration and first.unit)
        points = tuple(tuple(map(float, apply(self.view._model(k), pt))) for k, pt in zip(keys, local))
        result = dict(key=item.key, mode=mode, revision=item.revision, ref=item.ref,
                      anchors=item.anchors, local=local, world=points, unit=first.unit if known else "",
                      scale=first.scale if known else 1., calibration=first.calibration if known else "",
                      method="spatial", reason="", direct=None, value=None, path=None, segments=None)
        if mode in ("distance", "path"):
            result["direct"] = float(np.linalg.norm(np.subtract(*points)))
            if mode == "distance":
                result["value"] = result["direct"]
            else:
                result.update(method="mesh_edges", reason="surface.pending")
        elif mode == "angle":
            result.update(method="angle", value=angle(points))
        elif mode == "section":
            result.update(method="intersection", reason="surface.pending")
        else:
            result.update(method="point", value=points[0])
        return result
