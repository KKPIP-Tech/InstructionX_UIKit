# -*- coding: utf-8 -*-
"""三维组合模板。生成只包含已注册基础类型的普通配置。"""

import numpy as np


def single(kind, data, name="", **option):
    return {"schema_version": 1, "series": [dict(type=kind, data=data, name=name, **option)]}


def bubble(data, *, name="", area_range=None, sizes=(0, 44), unit="", **style):
    """行序为 id、x、y、z、权重。固定面积标尺，改数不会自动重置。"""
    rows = [dict(id=identity, value=[x, y, z, weight]) for identity, x, y, z, weight in data]
    if area_range is None:
        top = max((row["value"][3] for row in rows), default=1)
        area_range = (0., top or 1.)
    return single("scatter3D", rows, name, sizeMapping="area", sizeRange=area_range,
                  minSize=sizes[0], maxSize=sizes[1], sizeUnit=unit, **style)


def wireframe(data, *, name="", interval=1, hidden_line=False, **style):
    return single("surface3D", data, name, wireframe=True, interval=interval, hiddenLine=hidden_line, **style)


def contour(data, levels, *, name="", project_base=True, **style):
    return single("surface3D", data, name, levels=levels, projectBase=project_base,
                  **{"showEdges": False, **style})


def terrain(data, *, name="", baseline=0., exaggeration=1., levels=(), **style):
    return single("surface3D", data, name, baseline=baseline, exaggeration=exaggeration,
                  levels=levels, **{"showEdges": False, **style})


def ribbon(left, right, *, name="", **style):
    """左右边界按行配对，含缺测的任一侧同时断带。可追加 [n,2,3] 批次。"""
    pairs = np.stack((left, right), axis=1).astype(float)
    return single("line3D", pairs, name, mode="ribbon", **style)


def waterfall(frequency, time, amplitude, *, name="", spacing=1., **style):
    """按采集时间保留间隔，后续可直接追加 [time, *amplitudes] 行。"""
    return single("line3D", np.column_stack((time, amplitude)).astype(float), name,
                  mode="waterfall", frequency=frequency, spacing=spacing, **style)


def parametric(points, *, values=None, name="", closed_u=False, closed_v=False,
               reverse=False, cap_ends=False, **style):
    """展开宿主采样的 [v,u,3] 参数面。周向闭合时末列不重复首列。"""
    from .surfaces import grid_indices, grid_edges
    p = np.asarray(points, float)
    if p.ndim != 3 or p.shape[-1] != 3 or min(p.shape[:2]) < 2:
        raise ValueError("参数位置需要 [v,u,3]")
    v, u = p.shape[:2]
    if (closed_u and u < 3) or (closed_v and v < 3):
        raise ValueError("闭合边需要至少三个样点")
    valid = np.ones((v, u), bool)
    triangles, _ = grid_indices((v, u), valid, closed=(closed_u, closed_v))
    edges = grid_edges((v, u), valid, style.get("interval", 1))
    ids = np.arange(v*u).reshape(v, u)
    if closed_u:
        edges = np.vstack((edges, ids[:, [0, -1]]))
    if closed_v:
        edges = np.vstack((edges, ids[[0, -1], :].T))
    z = np.asarray(values if values is not None else p[:, :, 2], float)
    if z.shape != p.shape[:2]:
        raise ValueError("参数属性形状与位置矩阵不一致")
    pts = p.reshape(-1, 3)
    z = z.ravel()
    if cap_ends:
        if not closed_u or closed_v:
            raise ValueError("端部封口要求 u 闭合且 v 开放")
        for ring in (ids[0, ::-1], ids[-1]):
            i = np.full(u, len(pts))
            triangles = np.vstack([triangles, np.column_stack((ring, np.roll(ring, -1), i))])
            pts = np.vstack((pts, pts[ring].mean(axis=0)))
            z = np.r_[z, z[ring].mean()]
    data = dict(V=pts, F=triangles[:, ::-1] if reverse else triangles, values=z, edges=edges)
    return single("mesh3D", data, name, **style)


def streamtube(vertices, radii, *, offsets=(), values=None, field_revision=None,
               name="", sides=12, caps=True, **style):
    """分段表为各路径在顶点表中的起止下标。半径为物理单位。"""
    data = {"vertices":vertices,"radii":radii,"offsets":list(offsets)}
    if values is not None:
        data["values"]=values
    if field_revision is not None:
        data["fieldRevision"]=field_revision
    return single("streamline3D",data,name,mode="tube",sides=sides,caps=caps,**style)


def uncertainty(means, covariance, *, counts, factor=1., ids=None, observations=None, name="", **style):
    """传入均值和协方差。椭球轴长为特征值的平方根乘宿主指定系数。"""
    data = dict(means=means,covariance=covariance,counts=counts)
    if observations is not None:
        data["observations"] = observations
    if ids is not None:
        data["ids"] = ids
    return single("tensor3D",data,name,mode="covariance",factor=factor,**style)


def radiation(azimuth, elevation, gain, *, unit, mapping="linear", mask=None, name="", **style):
    """角度单位为度，增益按 [仰角,方位] 存储，负分贝只作为量程输入。"""
    data = {"azimuth":azimuth,"elevation":elevation,"gain":gain,"unit":unit}
    if mask is not None:
        data["mask"]=mask
    return single("mesh3D",data,name,mode="radiation",mapping=mapping,**style)
