# -*- coding: utf-8 -*-
"""三维柱与体素共用的单位立方体面。保留输入记录编号和有符号高度。"""

import numpy as np

from ...theme import T
from ..primitives import ink
from .geometry import Batch, colors_for, series_type


# 八个角点沿 x、y、z 三位递增。每组两个三角形，法向朝外。
CORNERS = ((np.arange(8)[:, None] >> np.arange(3)) & 1).astype(float)
FACES = np.array([[0, 4, 6, 2], [1, 3, 7, 5], [0, 1, 5, 4],
                  [2, 6, 7, 3], [0, 2, 3, 1], [4, 5, 7, 6]])
TRIANGLES = FACES[:, [[0, 1, 2], [0, 2, 3]]]


def boxes(obj, corners, colors, ids, rows, values, *, exposed=None, shade=True):
    if exposed is None:
        exposed = np.ones((len(corners), 6), bool)
    which, side = np.nonzero(exposed)
    source = np.repeat(which, 2)
    normals = np.repeat(side, 2)
    vertices = corners[source[:, None], TRIANGLES[side].reshape(-1, 3)]
    rgba = colors[source]
    if shade:
        rgba[:, :3] *= np.take([.75, .87, .8, .95, .68, 1.], normals)[:, None]
    obj.batches.append(Batch("triangle", vertices, rgba, ids[source], values=values[source],
                       meta={"rows": rows[source], "attributes": {"side": normals}, "constant": True}))


@series_type("bar3D")
def bar(obj, opt, data, palette):
    if isinstance(data, dict):
        data = data["bars"]
    sizes = np.broadcast_to(np.asarray(opt.get("barWidth", .8), float), (2,)).copy()
    gap = float(opt.get("gap", 0.))
    if not 0 <= gap < 1 or not np.isfinite(sizes).all() or np.any(sizes <= 0):
        raise ValueError("barWidth 应为正数，gap 需要在零至一之间")
    sizes *= 1.-gap
    records, ids = [], []
    for i, row in enumerate(data):
        if isinstance(row, dict):
            ids.append(row.get("id", i))
            row = row.get("value", [row.get(key) for key in ("x", "y", "base", "top")])
        else:
            ids.append(i)
        records.append(row)
    if len(set(ids)) != len(ids):
        raise ValueError("柱 ID 不能重复")
    a = np.asarray(records, float)
    if a.ndim != 2 or a.shape[1] != 4 or not np.isfinite(a[:, :2]).all():
        raise ValueError("柱需要有效的 [x,y,base,top]")
    keep = np.isfinite(a).all(axis=1)
    if not np.any(keep):
        return
    a = a[keep]
    ids = np.asarray(ids, object)[keep]
    x, y, lo, hi = a.T
    values = hi-lo
    from .geometry import check_triangles
    faces = 2*len(values) + 10*int(np.count_nonzero(values))
    check_triangles(opt,faces+(2 if opt.get("zeroPlane",False) else 0))
    colors, obj.scale = colors_for(opt, values, len(values), palette, obj.index)
    if "negativeColor" in opt:
        colors = colors.copy()
        colors[values < 0] = ink(opt["negativeColor"], opacity=opt.get("opacity", 1.)).getRgbF()
    bottom = np.column_stack((a[:, :2]-sizes*.5, np.minimum(lo, hi)))
    top = np.column_stack((a[:, :2]+sizes*.5, np.maximum(lo, hi)))
    corners = bottom[:, None]+(top-bottom)[:, None]*CORNERS
    exposed = np.ones((len(a), 6), bool)
    exposed[values == 0, :5] = False
    boxes(obj, corners, colors, ids, np.flatnonzero(keep), a[:, 2:], exposed=exposed,
          shade=opt.get("shading", True))
    if opt.get("zeroPlane", False):
        z = float(opt.get("baseline", 0))
        mn, mx = bottom.min(axis=0), top.max(axis=0)
        corners = mn+(mx-mn)*CORNERS[:4]
        corners[:, 2] = z
        c = ink(opt.get("planeColor"), T("color.text.secondary"), .15)
        obj.batches.append(Batch("triangle", corners[TRIANGLES[4]],
                                 np.tile(c.getRgbF(), (2, 1)), np.arange(2),
                                 meta={"pickable": False}))
