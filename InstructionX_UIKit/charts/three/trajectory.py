# -*- coding: utf-8 -*-
"""带采样时刻的三维轨迹。时间游标沿有效段插值，不跨越断点或缺失区。"""

from math import isfinite
import numpy as np

from ...theme import T
from ..primitives import ink
from .geometry import Batch


def timeline(obj, opt, time, valid, keep, vertices, ids):
    max_gap = opt.get("maxTimeGap")
    cursor = opt.get("timeCursor")
    if time is None:
        if cursor is not None or max_gap is not None:
            raise ValueError("timeCursor 和 maxTimeGap 需要带采样时刻的轨迹")
        return None
    delta = np.diff(time)
    if max_gap is not None:
        if not isfinite(max_gap) or max_gap<=0:
            raise ValueError("maxTimeGap 需要有限正数")
        keep &= (delta<=max_gap) & (delta>0)
    obj.meta["timeline"] = (time,valid,keep,vertices,ids)
    if cursor is None or not valid.any():
        return None
    if cursor=="last":
        cursor = time[np.flatnonzero(valid)[-1]]
    hit = probe(obj,cursor)
    if hit is None:
        return None
    color = ink(opt.get("cursorColor"),T("color.primary"))
    index = hit["dataIndex"]
    tip = Batch("point",np.asarray(hit["world"]).reshape(1,1,3),
                np.asarray([color.getRgbF()]),ids[[index]],opt.get("cursorSize",12.),
                np.asarray([cursor]),dict(rows=np.asarray([index]),attributes={
                    "time":np.array([cursor]),"cursor":[True],"interpolated":[hit["interpolated"]],
                    "rowRange":[hit["rowRange"]],"sourceWeights":[hit["weights"]]}))
    return tip


def probe(obj, time):
    """精确样本优先。时间戳重复或分段重叠时返回最近接收的那一段。"""
    if not isinstance(time,(int,float,np.integer,np.floating)) or not isfinite(time):
        raise ValueError("轨迹采样时刻需要有限数值")
    source = obj.meta.get("timeline")
    if source is None:
        return None
    times,valid,keep,points,ids = source
    exact = np.flatnonzero(valid & (times==time))
    if len(exact):
        i = j = int(exact[-1])
        ratio = 0.
    else:
        between = ((times[:-1]<time)&(time<times[1:]))|((times[1:]<time)&(time<times[:-1]))
        found = np.flatnonzero(keep & between)
        if not len(found):
            return None
        i = int(found[-1])
        j = i+1
        ratio = float((time-times[i])/(times[j]-times[i]))
    key = ids[i]
    return dict(time=float(time),dataIndex=i,id=key.item() if isinstance(key,np.generic) else key,
                rowRange=[i,j],weights=[1.-ratio,ratio],interpolated=i!=j,
                world=(points[i]+ratio*(points[j]-points[i])).tolist())
