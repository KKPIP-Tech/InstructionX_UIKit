# -*- coding: utf-8 -*-
"""显式的本地图像、分割及报告索引，不访问路径、网络或当前窗口。"""

from dataclasses import dataclass

import numpy as np

from .dicom.seg import SegDocument
from .documents import FrameRef
from .masks import Segmentation
from .models import DocumentRef
from .registration import SpatialMapping
from .reports import MeasurementReport, ReportTarget
from .source import MedicalError


@dataclass(frozen=True, slots=True)
class ReportLocation:
    """原帧、可选 SEG 原始帧号和段号，以及按像素中心计的图形。"""

    frame: FrameRef
    segmentation: DocumentRef | None = None
    number: int | None = None
    segment: int | None = None
    mask: Segmentation | None = None
    graphic: str = ""
    points: tuple = ()

    def mapping(self):
        """仅允许同参考系、已核对切面的分割显示。"""
        if self.mask is not None:
            grid = self.mask.grid
            origin = self.frame.dimensions.get("reference")
            if (not origin or origin != grid.dimensions.get("reference")
                    or self.frame.geometry.space != "LPS" or grid.geometry.space != "LPS"):
                raise MedicalError("report.space")
            return SpatialMapping(self.frame.ref, grid.ref, np.eye(4), grid.ref.revision, True)


class ReportReferences:
    """限定在宿主明确提交的一批帧和分割内，拒绝冲突的实例号及不完整的范围。"""

    def __init__(self, frames=(), segments=(), *, capacity=8192):
        if type(capacity) is not int or not 0 < capacity <= 100_000:
            raise MedicalError("report.limit")
        self._limit = capacity
        self._images, self._segs, self._back = {}, {}, {}
        count = 0
        for frame in frames:
            count += 1
            if count > capacity or not isinstance(frame, FrameRef):
                raise MedicalError("report.frames")
            uid = frame.ref.key
            d = frame.dimensions
            idx = d.get("frame", frame.ref.fields[0] if frame.ref.fields and frame.ref.parser == "DICOM" else 1)
            total = d.get("frames", 1)
            rows = self._images.setdefault(uid, {})
            if (type(total) is not int or type(idx) is not int or not 1 <= idx <= total
                    or idx in rows or frame.ref.parser == "DICOM" and frame.ref.fields != (idx,)):
                raise MedicalError("report.range")
            if rows:
                first = next(iter(rows.values()))
                if ((first.ref.token, first.ref.revision) != (frame.ref.token, frame.ref.revision)
                        or any(first.dimensions.get(k) != d.get(k) for k in ("frames", "storage", "series"))):
                    raise MedicalError("report.conflict")
            rows[idx] = frame
        for doc in segments:
            if (not isinstance(doc, SegDocument) or doc.ref.key in self._images
                    or doc.ref.key in self._segs or not doc.masks):
                raise MedicalError("report.segment")
            count += len(doc.frames)
            if count > capacity:
                raise MedicalError("report.limit")
            self._segs[doc.ref.key] = doc
            for item in doc.frames:
                for uid, numbers in item.sources:
                    self._back.setdefault(uid, []).append((numbers, doc.ref, item))

    def segments_for(self, frame):
        """从精确的源帧引用反查分割对象和分割帧。"""
        if not isinstance(frame, FrameRef):
            raise MedicalError("report.frames")
        uid = frame.ref.key
        n = frame.dimensions.get("frame", 1)
        row = self._images.get(uid, {}).get(n)
        if row is None or row.ref != frame.ref:
            return ()
        return tuple((ref, item) for ids, ref, item in self._back.get(uid, ())
                     if n in ids or not ids and frame.dimensions.get("frames", 1) == 1)

    def referring_items(self, report, ref, *, segment=None):
        """按目标标识、源修订和范围反查显式引用项，返回原始路径。"""
        found = []
        if not isinstance(ref, DocumentRef):
            raise MedicalError("report.target")
        ids = [n for n, f in self._images.get(ref.key, {}).items() if f.ref == ref]
        seg = self._segs.get(ref.key)
        if not ids and (not seg or seg.ref != ref):
            return ()
        for p, item in report.items.items():
            for target in item.targets:
                if target.key != ref.key:
                    continue
                if ids and target.frames and not set(target.frames).intersection(ids):
                    continue
                if segment is not None and target.segments and segment not in target.segments:
                    continue
                found.append(p)
        return tuple(found)

    def _get(self, target, *, selected=False):
        rows = self._images.get(target.key)
        if not rows or target.segments:
            raise MedicalError("report.missing")
        first = next(iter(rows.values()))
        total = first.dimensions.get("frames", 1)
        if target.storage and first.dimensions.get("storage") != target.storage:
            raise MedicalError("report.class")
        if not target.frames and (len(rows) != total or selected and total > 1):
            raise MedicalError("report.range")
        for n in target.frames or sorted(rows):
            if n not in rows:
                raise MedicalError("report.missing")
            yield rows[n]

    def _from_seg(self, target):
        doc = self._segs.get(target.key)
        if not doc:
            raise MedicalError("report.missing")
        label = doc.masks[0].kind == "label"
        storage = "1.2.840.10008.5.1.4.1.1.66."+("7" if label else "4")
        if target.storage and target.storage != storage:
            raise MedicalError("report.class")
        remaining = set(target.frames)
        ids = set(target.segments)
        for number in ids:
            doc.for_segment(number)
        for row in doc.frames:
            if target.frames and row.number not in remaining:
                continue
            if not label and ids and row.segment not in ids:
                continue
            remaining.discard(row.number)
            if not row.sources:
                raise MedicalError("report.missing")
            for uid, scope in row.sources:
                for frame in self._get(ReportTarget(uid, frames=scope), selected=True):
                    if frame.dimensions.get("reference") != doc.reference:
                        raise MedicalError("report.space")
                    for number in (target.segments or (None,)) if label else (row.segment,):
                        mask = doc.masks[0] if label else doc.for_segment(number)
                        if frame.geometry.space != "LPS" or mask.grid.geometry.space != "LPS":
                            raise MedicalError("report.space")
                        loc = ReportLocation(frame, doc.ref, row.number, number, mask)
                        matrix = loc.mapping().index_matrix(frame, mask.grid)
                        h, w = frame.pixels.shape[:2]
                        if any(abs(matrix[2] @ (x, y, 0, 1)-row.layer) > .001
                               for x in (0, w-1) for y in (0, h-1)):
                            raise MedicalError("report.plane")
                        yield loc
        if remaining:
            raise MedicalError("report.range")

    @staticmethod
    def _geometry(frame, graphic):
        if graphic is None:
            return "", ()
        if graphic.issue or not graphic.points:
            raise MedicalError("report.graphic")
        if graphic.kind == "SCOORD":
            points = np.asarray(graphic.points, float)-.5
        else:
            if (not graphic.space or graphic.space != frame.dimensions.get("reference")
                    or not frame.geometry.calibrated or frame.geometry.unit != 'mm' or frame.geometry.space != 'LPS'
                    or not frame.allows('geometry')):
                raise MedicalError("report.space")
            xyz = frame.geometry.to_index(graphic.points)
            if np.any(abs(xyz[:, 2]) > .001):
                raise MedicalError("report.plane")
            points = xyz[:, :2]
        if (points.ndim != 2 or points.shape[1] != 2 or not np.all(np.isfinite(points))
                or np.any(points < -.5) or np.any(points > np.array(frame.pixels.shape[:2][::-1])-.5)):
            raise MedicalError("report.graphic")
        return graphic.graphic, tuple(map(tuple, points.tolist()))

    def _direct(self, report, item):
        if item.issue:
            raise MedicalError("report.unsupported")
        graphic = item if item.kind in ("SCOORD", "SCOORD3D") else None
        if graphic:
            links = [report.resolve(p) for p in report.children(graphic.path)
                     if report.items[p].relation == "SELECTED FROM"]
            if not links:
                raise MedicalError("report.missing")
        else:
            links = [item]
        for obj in links:
            if not obj.targets or obj.issue:
                raise MedicalError("report.missing")
            for target in obj.targets:
                if target.key in self._segs or target.segments:
                    if graphic:
                        raise MedicalError("report.unsupported")
                    yield from self._from_seg(target)
                else:
                    for frame in self._get(target, selected=graphic is not None):
                        kind, points = self._geometry(frame, graphic)
                        yield ReportLocation(frame, graphic=kind, points=points)

    def locations(self, report, path):
        """解析自身、直接测量子项和所属组的明示引用。无法证明范围时整项禁用。"""
        if not isinstance(report, MeasurementReport):
            raise MedicalError("report.type")
        item = report.resolve(path)
        if item.issue:
            raise MedicalError('report.unsupported')
        if item.targets or item.kind in ("SCOORD", "SCOORD3D", "IMAGE", "COMPOSITE"):
            nodes = [item]
        else:
            nodes = []
            paths = [item.path] if item.kind == "NUM" else []
            group = report.group_of(item.path)
            if group:
                paths.append(group)
            for p in paths:
                for key in report.children(p):
                    if report.items[key].kind == 'REF' and report.items[key].relation not in (
                            'SELECTED FROM', 'CONTAINS', 'INFERRED FROM'):
                        continue
                    child = report.resolve(key)
                    if child.kind in ("IMAGE", "SCOORD", "SCOORD3D", "COMPOSITE"):
                        nodes.append(child)
        out = []
        for node in nodes:
            before = len(out)
            for loc in self._direct(report, node):
                if len(out) >= self._limit:
                    raise MedicalError("report.limit")
                out.append(loc)
            if len(out) == before:
                raise MedicalError("report.missing")
        if not out:
            raise MedicalError("report.unlinked")
        return tuple(out)
