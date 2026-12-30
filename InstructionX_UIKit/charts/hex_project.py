# -*- coding: utf-8 -*-
"""批量投影大散点集。工作线程只读数值列，桶内原始顺序由行号确定。"""

import math
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .hex_cells import buckets, hex_grid


_WORKERS = min(6,os.cpu_count() or 1)
_POOL = ThreadPoolExecutor(_WORKERS,thread_name_prefix="UIKitHex")


def domain(axis):
    return axis.vmin,axis.vmax,getattr(axis,"logarithmic",False)


def position(v, axis):
    lo,hi,logarithmic = axis
    if logarithmic:
        return (np.log(v)-math.log(lo))/(math.log(hi)-math.log(lo))
    return (v-lo)/(hi-lo or 1)


def visible(data, x_axis, y_axis):
    x,y = data[:,0],data[:,1]
    # 裁剪按数值上下界，投影仍取原有端点顺序，保留每条轴的方向。
    left, right = sorted(x_axis[:2])
    bottom, top = sorted(y_axis[:2])
    mask = (x>=left) & (x<=right) & (y>=bottom) & (y<=top)
    return None if mask.all() else np.flatnonzero(mask)


def project(data, axes, width, height):
    return position(data[:,0],axes[0])*width, (1.-position(data[:,1],axes[1]))*height


def _part(data, start, stop, axes, width, height, size, cols, pad, entries, output):
    block = data[start:stop]
    on = visible(block,*axes)
    if on is not None:
        block = block[on]
        on += start
    codes = output[start:start+len(block)]
    for i in range(0,len(block),49152):
        part = slice(i,i+49152)
        px,py = project(block[part],axes,width,height)
        q,r = hex_grid(px,py,size)
        codes[part] = r*cols+q+pad
    counts = np.bincount(codes,minlength=entries)
    totals = np.bincount(codes,block[:,2],minlength=entries) if block.shape[1]==3 else None
    return on,codes,counts,totals


def group(data, axes, width, height, size):
    """每线程最多分配两张有界统计表。大幅面稀疏分布走稀疏索引。"""
    count = len(data)
    pad = math.ceil(height/(3*size))+2
    cols = pad+math.ceil(width/(math.sqrt(3)*size))+3
    entries = cols*(math.ceil(height/(1.5*size))+3)
    n = min(_WORKERS,count//131072)
    if n<2 or entries>131072 or data.dtype.hasobject:
        on = visible(data,*axes)
        a = data if on is None else data[on]
        px,py = project(a,axes,width,height)
        weights = a[:,2] if a.shape[1]==3 else None
        return on,buckets(px,py,size,width,height,weights)
    limits = [i*count//n for i in range(n+1)]
    output = np.empty(count,np.intp)
    jobs = [_POOL.submit(_part,data,a,b,axes,width,height,size,cols,pad,entries,output)
            for a,b in zip(limits,limits[1:])]
    selected,codes,histograms,sums = zip(*(f.result() for f in jobs))
    on = None
    if any(x is not None for x in selected):
        on = np.concatenate([np.arange(a,b,dtype=np.intp) if ids is None else ids
                             for a,b,ids in zip(limits,limits[1:],selected)])
        output = np.concatenate(codes)
    counts = np.sum(histograms,axis=0)
    keys = np.flatnonzero(counts)
    totals = np.sum(sums,axis=0)[keys] if sums[0] is not None else counts[keys].astype(float)
    return on,(keys%cols-pad,keys//cols,output,keys,counts[keys],totals)
