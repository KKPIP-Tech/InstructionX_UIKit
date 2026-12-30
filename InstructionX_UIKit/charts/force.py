# -*- coding: utf-8 -*-
"""只处理无界面坐标的后台力导迭代。输入是单份只读快照，单批迭代有上限。"""

from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore

import numpy as np


# 所有图共用两个工作线程，最多两个已入队任务。拥塞时保留图上的最新需求。
_POOL = ThreadPoolExecutor(max_workers=2,thread_name_prefix="UIKitChart")
_SLOTS = BoundedSemaphore(4)


def _done(future):
    _SLOTS.release()


def dispatch(*args):
    if not _SLOTS.acquire(blocking=False):
        return
    try:
        future = _POOL.submit(relax,*args)
    except RuntimeError:
        _SLOTS.release()
        return
    future.add_done_callback(_done)
    return future


def relax(sequence,points,edges,frozen,seed,step,rounds,steps):
    """相斥项分块计算，大图每批轮换采样源。吸引项逐边累加，不修改传入的定位快照。"""
    p = np.array(points,dtype=np.float64).reshape((-1,2))
    n = len(p)
    if not n:
        return sequence,step,()
    src,dst = np.asarray(edges,dtype=np.int64).reshape((-1,2)).T
    locked = np.array(frozen,dtype=bool)
    target = .72/np.sqrt(n)
    end = min(step+rounds,steps)
    for i in range(step,end):
        if n>256:
            rng = np.random.default_rng([seed,i])
            others = p[rng.choice(n,128,replace=False)]
        else:
            others = p
        impulse = .24*(.5-p)
        for j in range(0,n,128):
            delta = p[j:j+128,None,:]-others[None,:,:]
            square = np.einsum("ijk,ijk->ij",delta,delta)+.00005
            impulse[j:j+128]+=np.sum(delta/square[:,:,None],axis=1)*(target**2*n/len(others))
        difference = p[src]-p[dst]
        force = difference*(np.linalg.norm(difference,axis=1)/target)[:,None]
        np.add.at(impulse,src,-force)
        np.add.at(impulse,dst,force)
        cap = .042*(1.-i/steps)+.0004
        speed = np.linalg.norm(impulse,axis=1)
        impulse*=np.minimum(1.,cap/np.maximum(speed,1e-6))[:,None]
        impulse[locked] = 0.
        p+=impulse
        np.clip(p,0.,1.,out=p)
    return sequence,end,tuple(map(tuple,p.tolist()))
