# -*- coding: utf-8 -*-
"""演示端的修订策略。原始行、同组结果、网格块与按键对象分别校正。"""

import numpy as np


def _rows(values, start, stop):
    return dict(start=start,end=stop,rows=values[start:stop])


def _block(name, values, span):
    lower = [a for a,b in span]
    region = tuple(slice(a,b) for a,b in span)
    return dict(field=name,start=lower,values=np.asarray(values)[region])


def _matrix(key, data):
    if key in ("sankey","chord","graph","network3D"):
        field = {"network3D":"edges","graph":"nodes"}.get(key,"links")
        records = data[field]
        return {field:{row["id"]:row for row in records[:max(1,len(records)//3)]}}
    if key=="voxel3D":
        cells = data["voxels"]
        return dict(voxels=cells[cells[:,2]>=3])
    if key=="uncertainty3D":
        # 修改第一组原始观测时同步修订其均值和无偏协方差。
        blocks = [_block("means",data["means"],[(0,1),(0,3)]),
                  _block("covariance",data["covariance"],[(0,1),(0,3),(0,3)])]
        if "observations" in data:
            blocks.insert(0, _block("observations",data["observations"],[(0,data["counts"][0]),(0,3)]))
        return dict(blocks=blocks)
    columns = {
        "scatter3D":("vertices",), "mesh3D":("vertices","values"), "parametric3D":("V","values"),
        "vectorField3D":("U",), "streamline3D":("vertices","values"),
        "streamtube3D":("vertices","values","radii"), "deformation3D":("U","values"),
        "tensor3D":("tensors",), "radiation3D":("gain",),
    }.get(key,("values",))
    blocks = []
    for name in columns:
        values = np.asarray(data[name])
        shape = values.shape
        end = shape[0]
        span = [(end//3,(end*2+2)//3)]+[(0,n) for n in shape[1:]]
        if key in ("streamline3D","streamtube3D"):
            span[0] = (0, data["offsets"][1] if len(data["offsets"]) > 1 else end)
        elif key=="parametric3D":
            span[0] = (0,end//4)
        elif key not in ("scatter3D","mesh3D","deformation3D","vectorField3D","tensor3D",
                          "radiation3D","meshField"):
            for i,n in enumerate(shape[1:],1):
                if n>4:
                    span[i] = (n//4,3*n//4)
        blocks.append(_block(name,values,span))
    return dict(blocks=blocks)


def revision(key, series):
    """按数据语义选择最小一致单元。统计派生值变化时更新所有受影响的行。"""
    data = series["data"]
    if isinstance(data,dict):
        return _matrix(key,data)
    n = len(data)
    if key in ("tree","sunburst","treemap"):
        node = data[0]
        path = [node.get("id",node["name"])]
        while node.get("children"):
            node = node["children"][0]
            path.append(node.get("id",node["name"]))
        return dict(paths=[dict(path=path,set=dict(node))])
    if key in ("bullet","gantt","bubble3D","streamline","beeswarm"):
        return dict(items={row["id"]:row for row in data[:max(1,n//3)]})
    if key in ("line3D","waterfall3D","sparkline","priceVolume","bode","ohlcBar","candlestick"):
        return _rows(data,n-max(1,n//4),n)
    if key=="particleTrace":
        return _rows(data,0,21*10)
    if key=="statusTimeline":
        return _rows(data,5,10)
    if key=="raincloud":
        return _rows(data,0,n//2)
    if key=="controlChart":
        return _rows(data,0,1 if series["type"]=="scatter" else 16)
    if key=="waterfall":
        return _rows(data,n-2,n-1)
    if key in ("polar","windRose","ecdf","correlation","progressRing","pareto","depthBook",
               "blandAltman","slopeField","nyquist","funnel","graphic","lines","radar","pie",
               "qqPlot","dendrogram","phasePortrait"):
        return _rows(data,0,n)
    start = n//3
    return _rows(data,start,min(n,start+max(1,n//4)))
