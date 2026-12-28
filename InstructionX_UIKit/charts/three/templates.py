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
