# -*- coding: utf-8 -*-
"""屏幕查询的保守初筛。在透视除法前按光标两侧的平面分类，最后仍做逐图元命中。"""

import numpy as np

from .geometry import IndexedFaces, GridEdges
from .heads import Heads


def _sides(points, q, pos):
    # 先减双精度局部原点。巨量坐标加很小间距时，平面常数与原点分开。
    x,y,z = (points[...,i]-q.pivot[i] for i in range(3))
    def component(row):
        a,b,c = q.scale * row
        return a*x + b*y + c*z
    w = 1.-q.p*component(q.basis[2]) if q.p else 1.
    for axis, target in enumerate((pos.x(),pos.y())):
        offset = target-q.center[axis]
        delta = component(q.basis[axis])*q.factor-offset*w
        yield delta, w, (q.basis[axis]*q.factor+offset*q.p*q.basis[2])*q.scale


def _margin(delta,w):
    # 命中判定允许极小的负重心权重。边界附近的点需留给最终双精度查询。
    error = 1.e-8*(1.+np.max(np.abs(delta)))
    if not np.isscalar(w):
        positive = w[w>0.]
        if not positive.size:
            return np.inf
        error *= positive.max()/positive.min()
    return error


def _heads(batch, q, pos):
    base = batch.tips-batch.axis
    keep = np.ones(len(base),bool)
    for delta,w,normal in _sides(base, q, pos):
        def component(a):
            return a[:,0]*normal[0]+a[:,1]*normal[1]+a[:,2]*normal[2]
        tip = delta+component(batch.axis)
        radius = np.abs(component(batch.left))+np.abs(component(batch.up))
        eps = _margin(delta,w)
        keep &= ((delta-radius<=eps)|(tip<=eps)) & ((delta+radius>=-eps)|(tip>=-eps))
    return np.flatnonzero(keep)


def _shared(points, links, width, q, pos):
    flags = np.zeros(len(points),np.uint8)
    for shift,(delta,w,_) in enumerate(_sides(points,q,pos)):
        margin = _margin(delta,w)+np.abs(w)*width
        flags |= (delta < -margin).astype(np.uint8) << (shift*2)
        flags |= (delta > margin).astype(np.uint8) << (shift*2+1)
    # 只有同侧越界的整条边、整面可以丢弃。原序仍决定重叠等深图元的选择。
    common = flags[links[:,0]]
    for i in range(1,links.shape[1]):
        common &= flags[links[:,i]]
    return np.flatnonzero(common==0)


def subset(batch, q, pos, tolerance):
    """返回候选行号，None 表示小批次直接使用原查询。"""
    if isinstance(batch,Heads):
        return _heads(batch,q,pos)
    if len(batch.ids)<1024:
        return None
    if isinstance(batch,IndexedFaces):
        return _shared(batch.points, batch.indices, 0., q, pos)
    if isinstance(batch,GridEdges):
        return _shared(batch.points, batch.pairs, batch.width*.5+abs(tolerance), q, pos)
    if batch.kind not in ("point","line"):
        return None
    width = np.asarray(batch.width)*.5+np.sqrt(2.)*abs(tolerance)
    points = batch.vertices
    if batch.kind=="point":
        points = points[:,0]
    elif width.ndim:
        width = width[:,None]
    keep = np.ones(len(points),bool)
    for delta,w,_ in _sides(points,q,pos):
        margin = _margin(delta,w)+np.abs(w)*width
        if batch.kind=="point":
            keep &= np.abs(delta)<=margin
        else:
            margin = np.broadcast_to(margin,delta.shape)
            keep &= ((delta[:,0]>=-margin[...,0])|(delta[:,1]>=-margin[...,1])) & (
                    (delta[:,0]<=margin[...,0])|(delta[:,1]<=margin[...,1]))
    return np.flatnonzero(keep)
