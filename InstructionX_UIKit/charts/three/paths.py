# -*- coding: utf-8 -*-
"""有向路径的成对边界和谱线阵列。时间、频率和幅值由宿主给定。"""

import numpy as np

from ..field_data import finite_array, ordered
from .geometry import Batch, colors_for
from .surfaces import faces, _edges


def ribbon(obj, opt, data, palette):
    if isinstance(data, dict):
        a = np.stack([data["L"], data["R"]], axis=1).astype(float)
    else:
        a = np.asarray(data, float)
    if a.ndim == 2 and a.shape[1] == 6:
        a = a.reshape(-1, 2, 3)
    if a.ndim != 3 or a.shape[1:] != (2, 3):
        raise ValueError("带状图需要两侧等长的三维轨迹")
    valid = np.isfinite(a).all(axis=(1, 2))
    span = np.linalg.norm(a[:, 0]-a[:, 1], axis=1)
    valid &= span > 0
    keep = np.flatnonzero(valid[:-1] & valid[1:])
    if not len(keep):
        return
    corners = keep[:, None]*2 + [0, 1, 3, 2]
    ids = corners[:, [[0, 1, 2], [0, 2, 3]]].reshape(-1, 3)
    p = a.reshape(-1, 3)
    faces(obj, dict({"doubleSided": False}, **opt), palette, p, ids,
          np.repeat(span, 2), np.repeat(valid, 2), np.repeat(keep, 2),
          attributes={"pair": np.repeat(keep, 2)})
    if opt.get("showEdges", True):
        _edges(obj, p, corners[:, [[0, 3], [1, 2]]].reshape(-1, 2), opt)
    obj.meta["length"] = float(np.linalg.norm(a[keep+1].mean(axis=1)-a[keep].mean(axis=1), axis=1).sum())


def waterfall(obj, opt, data, palette):
    f = ordered(opt.get("frequency") if not isinstance(data, dict) else data["f"], "frequency")
    if isinstance(data, dict):
        t = ordered(data["t"], "time")
        a = finite_array(data["A"], "A", 2, allow_missing=True)
    else:
        rows = finite_array(data, "data", 2, allow_missing=True)
        t = ordered(rows[:, 0], "time")
        a = rows[:, 1:]
    if a.shape != (len(t), len(f)):
        raise ValueError("幅值矩阵须与时间和频率轴一致")
    if not len(f) or not len(t):
        return
    spacing = float(opt.get("spacing", 1.))
    if not np.isfinite(spacing) or spacing <= 0:
        raise ValueError("spacing 需要有限正数")
    ok = np.isfinite(a)
    selected = opt.get("selectedTime")
    if selected is not None and selected not in t:
        raise ValueError("selectedTime 已离开数据窗口")
    x, y = np.meshgrid(f, t)
    p = np.stack([x, y, a], axis=-1)
    positions = p.copy()
    positions[:, :, 1] = (y-t[0])*spacing + t[0]
    j, i = np.nonzero(ok[:, :-1] & ok[:, 1:])
    if not len(j):
        return
    colors, obj.scale = colors_for(opt, a[ok], int(ok.sum()), palette, obj.index)
    rgba = np.zeros((*a.shape, 4), np.float32)
    rgba[ok] = colors
    ids = j*len(f)+i
    pairs = j[:, None], np.column_stack((i, i+1))
    style = opt.get("lineStyle") or {}
    width = style.get("width", 1.6)*np.where(t[j] == selected, 2., 1.)
    obj.batches.append(Batch("line", positions[pairs], rgba[pairs], ids, width, a[pairs],
        {"rows": j, "source": p[pairs], "attributes": {"time": t[j], "bin": i}}))
    if opt.get("showPeaks", False):
        j = np.flatnonzero(ok.any(axis=1))
        i = np.argmax(np.where(ok[j], a[j], -np.inf), axis=1)
        obj.batches.append(Batch("point", positions[j, i, None], rgba[j, i],
                                 j, opt.get("symbolSize", 5), a[j, i],
                                 {"rows": j, "source": p[j, i, None],
                                  "attributes": {"time": t[j], "bin": i}}))
    obj.meta["spectra"] = f, t, a
    if spacing != 1.:
        obj.meta["legend"] = f"Δt × {spacing:g}"
        obj.meta["axisTransform"] = {1: (float(t[0]), spacing)}
