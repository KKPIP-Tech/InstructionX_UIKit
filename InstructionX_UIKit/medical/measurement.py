# -*- coding: utf-8 -*-
"""二维图元的源坐标、几何测量、像素中心覆盖统计与显式迁移。"""

import json
from collections.abc import Mapping
from math import atan2, ceil, degrees, floor, isclose, pi

import numpy as np

from .annotations import _invalid, _unique
from .documents import Annotation
from .models import frozen
from .source import MedicalError


_COUNTS = {"point": 1, "text": 1, "line": 2, "arrow": 2, "ellipse": 2, "rectangle": 2,
           "angle": 3, "polygon": None, "polyline": None}
_ROI = {"ellipse", "rectangle", "polygon"}
_SPACE = "pixel-center-zero"


def _binding(frame):
    geo = frame.geometry
    return frozen(dict(shape=frame.pixels.shape, frame=frame.dimensions.get("frame"),
                       reference=frame.dimensions.get("reference"), space=geo.space,
                       unit=geo.unit, calibration=geo.calibration, value_unit=frame.unit,
                       affine=geo.affine.tolist() if geo.affine is not None else None,
                       slope=frame.slope, intercept=frame.intercept,
                       **({"regions": frame.dimensions["regions"]} if frame.dimensions.get("regions") else {})))


def _points(kind, anchors, shape=None):
    if kind not in _COUNTS:
        raise MedicalError("annotation.kind")
    try:
        data = np.asarray(anchors, dtype=float)
    except (ValueError, OverflowError, TypeError):
        raise MedicalError("annotation.points") from None
    count = _COUNTS[kind]
    if (data.ndim != 2 or data.shape[1] != 2 or len(data) > 16384 or
            (count and len(data) != count) or
            (not count and len(data) < (2 if kind == "polyline" else 3)) or
            not np.isfinite(data).all()):
        raise MedicalError("annotation.points")
    if shape is not None and (np.any(data < -.5) or np.any(data >= np.array(shape[:2][::-1])-.5)):
        raise MedicalError("annotation.bounds")
    if (len(data) > 1 and np.any(np.linalg.norm(np.diff(data, axis=0), axis=1) < 1.e-12)
            or kind in ("ellipse", "rectangle") and (data[0] == data[1]).any()):
        raise MedicalError("annotation.degenerate")
    if kind == "polygon":
        _simple(data)
    return data


def _simple(points):
    """拒绝自交、多次经过同一顶点或用末点重复首点的区域。"""
    if len(np.unique(points, axis=0)) != len(points):
        raise MedicalError("annotation.degenerate")
    pairs = np.roll(points, -1, 0)
    lo, hi = np.minimum(points, pairs), np.maximum(points, pairs)
    def cross(a, b):
        return a[..., 0]*b[..., 1]-a[..., 1]*b[..., 0]
    if abs(cross(points, pairs).sum()) < 1.e-12:
        raise MedicalError("annotation.degenerate")
    order = np.argsort(lo[:, 0])
    for i, j in enumerate(order[:-1]):
        end = np.searchsorted(lo[:, 0], hi[j, 0], side="right", sorter=order)
        others = order[i+1:end]
        dist = abs(others-j)
        hit = others[(dist > 1) & (dist < len(points)-1) &
                     (lo[others, 1] <= hi[j, 1]) & (hi[others, 1] >= lo[j, 1])]
        if not len(hit):
            continue
        a, b, c, d = points[j], pairs[j], points[hit], pairs[hit]
        if np.any((cross(b-a, c-a)*cross(b-a, d-a) <= 0) & (cross(d-c, a-c)*cross(d-c, b-c) <= 0)):
            raise MedicalError("annotation.crossing")


def image_annotation(frame, key, kind, anchors, *, text="", revision=0, locked=False):
    """创建绑定当前帧和标定的图元。区域以首尾不同的有序顶点表示。"""
    if (not isinstance(key, str) or not key or len(key) > 256 or not isinstance(text, str)
            or len(text) > 4096 or type(revision) is not int or revision < 0):
        raise MedicalError("annotation.fields")
    pts = _points(kind, anchors, frame.pixels.shape)
    return Annotation(frame.ref, key, kind, pts.tolist(), _SPACE, revision,
                      dict(binding=_binding(frame), text=text, locked=bool(locked)))


def mismatch(frame, item):
    if not frame:
        return "annotation.empty"
    if frame.ref != item.ref:
        return "annotation.source"
    if item.metadata.get("binding") != _binding(frame):
        return "annotation.calibration"
    return ""


def validate_image(item):
    if (item.space != _SPACE or type(item.revision) is not int or not isinstance(item.key, str)
            or not isinstance(item.metadata, Mapping) or not isinstance(item.kind, str)
            or len(item.key) > 256 or not isinstance(item.metadata.get("binding"), Mapping)
            or set(item.metadata) - {"binding", "text", "locked", "migration"}
            or not isinstance(item.metadata.get("text"), str) or len(item.metadata["text"]) > 4096
            or type(item.metadata.get("locked")) is not bool or not item.metadata.get("binding")):
        raise MedicalError("annotation.fields")
    _points(item.kind, item.anchors)


def _coverage(kind, points, x, y, cancel):
    if kind == "rectangle":
        return np.ones((len(y), x.size), dtype=bool)
    if kind == "ellipse":
        center, radius = points.mean(axis=0), abs(points[1]-points[0])*.5
        return ((x-center[0])/radius[0])**2+((y-center[1])/radius[1])**2 <= 1.+1.e-12
    inside = np.zeros((len(y), x.size), bool)
    boundary = inside.copy()
    a, b = points[-1]
    for i, (c, d) in enumerate(points):
        if cancel and not i % 32:
            cancel.check()
        if max(b, d) >= y[0, 0] and min(b, d) <= y[-1, 0]:
            if b != d:
                step = (y-b)*((c-a)/(d-b))+a
                inside ^= ((b > y) != (d > y)) & (x < step)
                boundary |= (abs(x-step) < 1.e-10) & (y >= min(b, d)) & (y <= max(b, d))
            else:
                boundary |= (y == b) & (x >= min(a, c)) & (x <= max(a, c))
        a, b = c, d
    return inside | boundary


def _stats(frame, kind, points, cancel):
    if not frame.allows("statistics"):
        return dict(count=0, reason="annotation.unverified")
    if frame.pixels.ndim != 2:
        return dict(count=0, reason="annotation.color")
    x0, y0 = (max(0, ceil(v)) for v in points.min(axis=0))
    x1, y1 = (floor(v)+1 for v in points.max(axis=0))
    count, mean, m2 = 0, 0., 0.
    low, high = float("inf"), float("-inf")
    x = np.arange(x0, x1, dtype=float)[None, :]
    step = max(1, 65536//max(1, x1-x0))
    for first in range(y0, y1, step):
        if cancel:
            cancel.check()
        last = min(y1, first+step)
        part = np.s_[first:last, x0:x1]
        y = np.arange(first, last, dtype=float)[:, None]
        valid = _coverage(kind, points, x, y, cancel)
        if frame.valid is not None:
            valid &= frame.valid[part]
        values = frame.pixels[part][valid].astype(float)*frame.slope+frame.intercept
        values = values[np.isfinite(values)]
        n = len(values)
        if n:
            delta = float(values.mean())-mean
            m2 += float(values.var())*n+delta*delta*count*n/(count+n)
            mean += delta*n/(count+n)
            count += n
            low, high = min(low, float(values.min())), max(high, float(values.max()))
    if not count:
        return dict(count=0, reason="annotation.empty")
    return dict(count=count, mean=mean, minimum=low, maximum=high, std=(m2/count)**.5,
                ddof=0, domain="rescaled", unit=frame.unit, boundary="center-inclusive")


def measure_image(frame, item, *, statistics=True, cancel=None):
    """在原帧上按仿射测量。ROI 统计含边界像素中心，排除填充，标准差采用总体定义。"""
    if reason := mismatch(frame, item):
        raise MedicalError(reason)
    if cancel:
        cancel.check()
    kind = item.kind
    if item.space != _SPACE:
        raise MedicalError("annotation.space")
    pts = _points(kind, item.anchors, frame.pixels.shape)
    geo = frame.measurement_geometry(pts)
    basis = geo.affine[:3, :2] if geo.calibrated else np.eye(3, 2)
    unit = geo.unit if geo.calibrated else "px"
    result = dict(key=item.key, ref=item.ref, revision=item.revision, method=kind+"/1",
                  calibration=geo.calibration if geo.calibrated else "", unit=unit, value=None)
    if kind in ("text", "arrow"):
        return result
    if kind == "point":
        x, y = np.floor(pts[0]+.5).astype(int)
        value = frame.probe(x, y)
        raw = frame.pixels[y, x].tolist() if value is not None else None
        return dict(result, value=value, raw=raw, unit=frame.unit)
    if not frame.allows("geometry"):
        if statistics and kind in _ROI:
            result["statistics"] = _stats(frame, kind, pts, cancel)
        return dict(result, reason="annotation.unverified", unit="", calibration="")
    edges = np.diff(pts, axis=0) @ basis.T
    if kind in ("line", "polyline"):
        result["value"] = float(np.linalg.norm(edges, axis=1).sum())
    elif kind == "angle":
        a, b = -edges[0], edges[1]
        result.update(value=degrees(atan2(np.linalg.norm(np.cross(a, b)), a @ b)), unit="°")
    elif kind in _ROI:
        area_scale = np.linalg.norm(np.cross(*basis.T))
        if kind == "polygon":
            x, y = pts.T
            area = abs(x @ np.roll(y, 1)-y @ np.roll(x, 1))*.5
            perimeter = np.linalg.norm(np.diff(np.vstack((pts, pts[0])), axis=0) @ basis.T, axis=1).sum()
        else:
            extent = np.abs(pts[1]-pts[0])
            area = extent.prod()
            perimeter = 2*np.linalg.norm(basis*extent, axis=0).sum()
            if kind == "ellipse":
                area *= pi/4
                t = np.arange(512)*2*pi/512
                tangent = np.stack((-np.sin(t), np.cos(t)), axis=1)*extent*.5
                perimeter = 2*pi*np.linalg.norm(tangent @ basis.T, axis=1).mean()
        result.update(value=float(area*area_scale), unit=unit+"²",
                      perimeter=float(perimeter), length_unit=unit)
        if statistics:
            result["statistics"] = _stats(frame, kind, pts, cancel)
    return result


def migrate_image_annotation(data, frame, *, asset_version, max_bytes=8 << 20):
    """显式迁移 instructionx.annotation/1 单线为共享标注。调用方须明确来源资产版次。"""
    if len(data) > max_bytes:
        raise MedicalError("limit")
    try:
        doc = json.loads(data, object_pairs_hook=_unique, parse_constant=_invalid)
        if doc.get("schema") != "instructionx.annotation/1":
            raise MedicalError("annotation.version")
        if set(doc) != {"schema", "id", "revision", "target", "geometry", "calibration", "result"}:
            raise MedicalError("annotation.fields")
        target = doc["target"]
        if (not asset_version or type(target.get("frameNumber")) is not int or
                target != dict(source=frame.ref.key, assetVersion=asset_version,
                               frameNumber=frame.dimensions.get("frame"))):
            raise MedicalError("annotation.source")
        geom = doc["geometry"]
        if (set(geom) != {"space", "axes", "kind", "points"} or geom["space"] != _SPACE
                or geom["axes"] != ["column", "row"] or geom["kind"] != "line"):
            raise MedicalError("annotation.geometry")
        cal = doc["calibration"]
        geo = frame.geometry
        if (not geo.calibrated or geo.unit != "mm" or set(cal) != {"source", "rowColMm"}
                or cal["source"] != "PixelSpacing" or len(cal["rowColMm"]) != 2
                or not np.allclose(cal["rowColMm"], np.linalg.norm(geo.affine[:3, :2], axis=0)[::-1],
                                   rtol=1.e-9, atol=1.e-10)):
            raise MedicalError("annotation.calibration")
        item = image_annotation(frame, doc["id"], "line", geom["points"], revision=doc["revision"])
        result = doc["result"]
        if (set(result) != {"method", "unit", "value"} or result["method"] != "plane-distance/1"
                or result["unit"] != "mm" or not isclose(result["value"], measure_image(frame, item)["value"])):
            raise MedicalError("annotation.result")
        details = dict(item.metadata, migration=dict(source_schema=doc["schema"], target=target,
                                                   calibration=cal, original_result=result))
        return Annotation(item.ref, item.key, item.kind, item.anchors, item.space, item.revision, details)
    except MedicalError:
        raise
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError, RecursionError):
        raise MedicalError("annotation.invalid") from None
