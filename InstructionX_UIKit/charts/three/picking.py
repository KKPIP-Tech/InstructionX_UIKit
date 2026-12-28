# -*- coding: utf-8 -*-
"""按显示相机进行可见对象精确反查，顶点权重使用齐次校正。"""

import numpy as np

from . import candidates
from .geometry import IndexedFaces, GridEdges
from .heads import Heads


def _weights(batch, projected, point, tolerance, *, subset=None):
    def widths():
        w = np.asarray(batch.width)
        return w if subset is None or w.ndim==0 else w[subset]

    x, y = point
    delta = projected[:, :, :2] - (x, y)
    if batch.kind == "point":
        radius = widths() * .5
        symbol = batch.meta.get("symbol")
        if symbol=="square":
            inside = np.max(np.abs(delta[:,0]),axis=1) <= radius+tolerance
        elif symbol=="diamond":
            inside = np.abs(delta[:,0]).sum(axis=1) <= radius+np.sqrt(2.)*tolerance
        else:
            inside = np.sum(delta[:,0]**2,axis=1) <= (radius+tolerance)**2
        return np.flatnonzero((radius>0) & inside), None
    if batch.kind == "line":
        d = delta[:, 1] - delta[:, 0]
        ll = np.sum(d*d, axis=1)
        t = np.clip(-np.sum(delta[:, 0]*d, axis=1) / np.where(ll > 0, ll, 1.), 0., 1.)
        d2 = np.sum((delta[:, 0] + d*t[:, None])**2, axis=1)
        width = widths()
        keep = (width > 0) & (d2 <= (width*.5+tolerance)**2)
        if batch.meta.get("pattern") in ("dashed", "dotted"):
            dash = width * (4 if batch.meta["pattern"] == "dashed" else 1)
            keep &= (np.sqrt(ll)*t) % np.maximum(.001, dash + width*2) <= dash
        indices = np.flatnonzero(keep)
        return indices, np.stack((1-t[indices], t[indices]), axis=1)
    a, b, c = np.moveaxis(delta, 1, 0)
    def cross(u, v):
        return u[:, 0]*v[:, 1] - u[:, 1]*v[:, 0]
    denominator = cross(b-a, c-a)
    valid = np.abs(denominator) > 1.e-10
    first = cross(b, c) / np.where(valid, denominator, 1)
    second = cross(c, a) / np.where(valid, denominator, 1)
    third = 1 - first - second
    indices = np.flatnonzero(valid & (first >= -1.e-9) & (second >= -1.e-9) & (third >= -1.e-9))
    return indices, np.stack((first[indices], second[indices], third[indices]), axis=1)


def pick_batch(batch, projection, pos, tolerance=0., *, with_color=False):
    """面用重心权重，轨迹用段内比例，散点返回原始位置而非球壳位置。"""
    if not isinstance(batch, Heads) and not batch.meta.get("pickable", True):
        return None
    selected = candidates.subset(batch, projection, pos, tolerance)
    if selected is not None and not len(selected):
        return None
    if isinstance(batch, Heads) and selected is not None:
        batch = batch.select(selected)
        selected = None
    return _pick(batch, projection, pos, tolerance, selected, with_color)


def _pick(batch, projection, pos, tolerance, selected, with_color=False):
    if selected is None:
        vertices = batch.vertices
    elif isinstance(batch, IndexedFaces):
        vertices = batch.points[batch.indices[selected]]
    elif isinstance(batch, GridEdges):
        vertices = batch.points[batch.pairs[selected]]
    else:
        vertices = batch.vertices[selected]
    if not len(vertices):
        return None
    projected = projection.project(vertices)
    indices, weights = _weights(batch, projected, (pos.x(), pos.y()), tolerance, subset=selected)
    if not len(indices):
        return None
    depths = projected[indices, :, 2]
    if weights is None:
        weights = np.ones_like(depths)
    else:
        weights = weights / (1 - projection.p*depths)
        weights /= weights.sum(axis=1)[:, None]
    depth = np.sum(depths * weights, axis=1)
    rows = indices if selected is None else selected[indices]
    rgba = batch.rgba[batch.indices[rows]] if isinstance(batch, IndexedFaces) else batch.colors[rows]
    solid = rgba[:, 3] if rgba.ndim == 2 else np.sum(rgba[:, :, 3]*weights, axis=1)
    keep = np.isfinite(depth) & (solid > 0) & (np.abs(depth) <= projection.span)
    if not np.any(keep):
        return None
    best = np.argmax(np.where(keep, depth, -np.inf))
    i, factors = rows[best], weights[best]
    world = np.sum(vertices[indices[best]]*factors[:, None], axis=0)
    if "slice" in batch.meta:
        s = batch.meta["slice"]
        probe = s.volume.probe(world, s.method)
        if probe is None or s.scale.color(probe["value"]).alpha() == 0:
            return None
        if with_color:
            probe = dict(probe, color=s.scale.color(probe["value"]))
        return dict(probe, primitive="slice", plane=s.label, depth=float(depth[best]),
                    id=probe["dataIndex"], weights=factors.tolist())
    if isinstance(batch, IndexedFaces):
        raw = batch.scalars[batch.indices[i]]
    elif isinstance(batch, GridEdges):
        raw = batch.scalars[batch.pairs[i]]
    else:
        raw = None if batch.values is None else batch.values[i]
    value = None
    if raw is not None:
        value = np.asarray(raw)
        if (value.ndim and value.shape[0] == len(factors) and batch.kind != "point"
                and not batch.meta.get("constant")):
            value = np.tensordot(factors, value, axes=1)
        value = np.asarray(value).tolist()
    item_id = batch.ids[i]
    source = batch.meta.get("rows")
    result = dict(primitive=batch.kind, world=world.tolist(), depth=float(depth[best]),
                  id=item_id.item() if isinstance(item_id, np.generic) else item_id,
                  dataIndex=int(source[i]) if source is not None else int(i),
                  weights=factors.tolist(), interpolated=len(factors) > 1, value=value)
    for field, values in batch.meta.get("attributes", {}).items():
        result[field] = np.asarray(values[i]).tolist()
    if batch.meta.get("constant"):
        result["interpolated"] = False
    for field, values in batch.meta.get("interpolate",{}).items():
        result[field] = np.asarray(np.tensordot(factors,values[i],axes=1)).tolist()
    if "vertexFields" in batch.meta:
        corners = batch.meta["attributes"]["vertices"][i]
        for field,values in batch.meta["vertexFields"].items():
            result[field] = np.asarray(np.tensordot(factors,values[corners],axes=1)).tolist()
    if with_color:
        from PySide6.QtGui import QColor
        tint = rgba[best] if rgba.ndim == 2 else factors @ rgba[best]
        result["color"] = QColor.fromRgbF(*np.clip(tint, 0., 1.))
    if "source" in batch.meta:
        raw = batch.meta["source"][i]
        result["original"] = (np.asarray(raw) * factors[:, None]).sum(axis=0).tolist()
    return result


def pick(objects, projection, pos, revisions, *, tolerance=1.5, with_color=False):
    if not projection.plot.contains(pos):
        return None
    winner = None
    for item in objects:
        for batch in item.batches:
            hit = pick_batch(batch, projection, pos, tolerance, with_color=with_color)
            if hit is not None and (winner is None or hit["depth"] >= winner["depth"]):
                if item.meta.get("axisTransform") and "original" not in hit:
                    # 等值线、线框等装饰图元不一定随批次携带未缩放顶点。
                    raw = list(hit["world"])
                    for axis,(base,factor) in item.meta["axisTransform"].items():
                        raw[axis] = base + (raw[axis]-base)/factor
                    hit["original"] = raw
                winner = dict(hit, series=item.name, seriesIndex=item.index,
                              revision=revisions.get(item.meta.get("sourceIndex", item.index), 0))
    # 没有贡献的空块不能挡住后面的对象，实体则限制体射线的有效距离。
    limit = None if winner is None else winner["depth"]
    for item in objects:
        if "rays" in item.meta:
            hit = item.meta["rays"].pick(projection, pos, limit)
            if hit is not None and (winner is None or hit["depth"]>=winner["depth"]):
                if with_color:
                    from PySide6.QtGui import QColor
                    rgb = np.asarray(hit["premultiplied"])/hit["opacity"]
                    hit["color"] = QColor.fromRgbF(*np.clip(rgb,0.,1.))
                winner = dict(hit,series=item.name,seriesIndex=item.index,
                              revision=revisions.get(item.meta.get("sourceIndex",item.index),0))
    return winner


def tracked_point(item, previous):
    """沿用宿主显式提供的点 ID。行号和原来的投影位置都不能标识下一时刻的点。"""
    if (item.kind != "scatter3D" or previous.get("primitive")!="point"
            or not item.meta.get("stableIds") or not item.batches):
        return None
    batch = item.batches[0]
    indices = np.flatnonzero(batch.ids==previous["id"])
    if len(indices)!=1:
        return None
    i = int(indices[0])
    if batch.width[i]<=0 or batch.colors[i,3]<=0:
        return None
    return dict(previous, dataIndex=int(batch.meta["rows"][i]),
                world=batch.vertices[i,0].tolist(),
                value=None if batch.values is None else float(batch.values[i]))
