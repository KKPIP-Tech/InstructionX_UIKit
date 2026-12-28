# -*- coding: utf-8 -*-
"""按物理长度积分的标量体探针。光学参数、截断阈值、采样步长均由宿主控制。"""

from itertools import product
from math import ceil, isfinite

import numpy as np

from ..field_data import finite_array
from ..frames import ordinal
from ..intensity import Scale
from .volume_data import CORNERS
from .geometry import series_type
from .slices import source_volume


def _interval(start, direction, clip):
    """沿单位方向取与盒体相交的有符号距离，平行且落在面上的射线保留。"""
    parallel = np.abs(direction) <= 1.e-14
    outside = np.any(parallel & ((start < clip[0]-1.e-10) | (start > clip[1]+1.e-10)), axis=-1)
    divisor = np.where(parallel, 1., direction)
    left = (clip[0]-start)/divisor
    right = (clip[1]-start)/divisor
    near = np.max(np.where(parallel,-np.inf,np.minimum(left,right)),axis=-1)
    far = np.min(np.where(parallel,np.inf,np.maximum(left,right)),axis=-1)
    return near, np.where(outside,-np.inf,far)


def _occupancy(volume, transfer, size, previous=None):
    """把边界采样邻域计入砖块。仅当整个强度区间吸收为零时才允许跳过。"""
    shape = (volume.size+size-1)//size
    dirty = None
    if (previous is not None and previous.pruning and previous.brick == size
            and np.array_equal(previous.transfer, transfer)):
        dirty = volume.dirty(previous.volume, size, before=1, after=1)
    if dirty is None:
        flags = np.zeros(tuple(shape[::-1]),np.uint8)
        keys = product(*(range(s) for s in flags.shape))
    else:
        flags = previous.occupancy.copy()
        keys = dirty
    x, y = transfer.T
    for key in keys:
        flags[key] = 0
        span = tuple(slice(max(0,b*size-1),(b+1)*size+1) for b in key)
        cells = volume.values[span]
        if not volume.full:
            cells = cells[volume.valid[span]]
            if not cells.size:
                continue
        lo, hi = float(cells.min()),float(cells.max())
        if (np.interp([lo,hi],x,y).max() > 0 or np.any((x>=lo) & (x<=hi) & (y>0))):
            flags[key] = 255
    return flags


class Rays:
    def __init__(self, volume, opt, palette, previous=None):
        self.volume = volume
        self.clip = volume.clip(opt.get("clipBox"))
        self.scale = Scale(dict({"unit":volume.unit},**opt),volume.values,volume.valid,palette)
        self.method = opt.get("interpolation","linear")
        self.mode = opt.get("mode","absorption")
        if self.method not in ("linear","nearest") or self.mode not in ("absorption","mip"):
            raise ValueError("体绘制采样方式或投影模式无效")
        resolution = min(np.linalg.norm(volume.linear,axis=0))
        self.step = float(opt.get("step",resolution*.5))
        self.stop = float(opt.get("termination",.995))
        self.max_steps = ordinal(opt.get("maxSteps",4096),"maxSteps",1)
        if (not isfinite(self.step) or self.step <= 0 or not 0.<self.stop<=1.
                or self.max_steps>65536):
            raise ValueError("体采样步长、终止阈值或步数上限无效")
        corners = volume.world(np.where(CORNERS,self.clip[1],self.clip[0]))
        diameter = np.linalg.norm(corners-corners[::-1],axis=1).max()
        if ceil(diameter/self.step)>self.max_steps:
            raise ValueError("给定步长超出 maxSteps，请显式调整采样预算")
        lo,hi = self.scale.domain
        implicit_range = not any(k in self.scale.opt for k in ("min","max"))
        constant = (implicit_range and volume.valid.any()
                    and volume.values[volume.valid].max() == lo)
        default = [[lo,2./diameter if constant else 0.],[hi,5./diameter]]
        self.transfer = finite_array(opt.get("transfer",default),"transfer",2).astype(float)
        if (not 2<=len(self.transfer)<=256 or self.transfer.shape[1]!=2
                or (np.diff(self.transfer[:,0]) <= 0).any() or (self.transfer[:,1]<0).any()):
            raise ValueError("transfer 需要二至二百五十六个递增的 [原值,单位长度吸收率]")
        self.brick = ordinal(opt.get("brickSize",32),"brickSize",2)
        self.budget = ordinal(opt.get("textureBudget",256<<20),"textureBudget",1)
        texel = volume.values.dtype.itemsize if volume.values.dtype in (np.uint8,np.uint16,np.float16) else 4
        self.required = volume.values.size*(texel+int(not volume.full)) + int(volume.full)
        if self.required>self.budget:
            raise ValueError("完整原值与掩码超过 textureBudget，未降低精度或改按切片显示")
        self.pruning = self.mode != "mip" and bool(opt.get("skipEmpty", True))
        if not self.pruning:
            self.occupancy = np.full((1,1,1),255,np.uint8)
        else:
            self.occupancy = _occupancy(volume,self.transfer,self.brick,previous)

    def parameters(self):
        return dict(mode=self.mode,step=self.step,termination=self.stop,interpolation=self.method,
                    maxSteps=self.max_steps,clipBox=self.clip.tolist(),textureBudget=self.budget,
                    requiredBytes=self.required,emptyBricks=int(np.count_nonzero(self.occupancy==0)),
                    bricks=self.occupancy.size,transfer=self.transfer.tolist())

    def ray(self, start, direction, *, limit=np.inf):
        """沿射线查询实际贡献最大的点，最大值投影返回峰值最靠近观察者的位置。"""
        norm = float(np.linalg.norm(direction))
        if norm <= 0 or not isfinite(norm):
            raise ValueError("探针方向不可为零")
        forward = np.asarray(direction)/norm
        local = self.volume.index(start)
        d = forward @ self.volume.inverse.T
        near, far = _interval(local,d,self.clip)
        a, b = max(float(near),0.),min(float(far),float(limit))
        if b<=a:
            return None
        t = np.arange(ceil((b-a)/self.step))*self.step
        length = np.minimum(self.step,b-a-t)
        dist = a+t+.5*length
        ijk = local+dist[:,None]*d
        value = self.volume.sample(ijk,method=self.method)
        valid = np.isfinite(value) & (length > 0)
        if not valid.any():
            return None
        rgba = self.scale.rgba(value,valid)/255.
        if self.mode == "mip":
            index = int(np.argmax(np.where(valid,value,-np.inf)))
            color = rgba[index,:3]*rgba[index,3]
            alpha = rgba[index,3]
            steps = len(value)
            rule = "maximum"
        else:
            rate = np.interp(np.where(valid,value,0.),*self.transfer.T)
            trans = np.exp(-rate*length*np.where(valid,rgba[:,3],0.))
            remaining = np.cumprod(trans)
            weight = np.r_[1.,remaining[:-1]]*(1.-trans)
            end = np.flatnonzero(remaining <= 1.-self.stop)
            steps = int(end[0])+1 if len(end) else len(value)
            index = int(np.argmax(weight[:steps]))
            alpha = 1.-remaining[steps-1]
            color = weight[:steps] @ rgba[:steps,:3]
            rule = "maxContribution"
        if alpha<=0:
            return None
        point = np.asarray(start)+dist[index]*forward
        result = self.volume.probe(point,self.method)
        if result is None:
            return None
        return dict(result,primitive="volume",id=result["dataIndex"],rule=rule,
                    distance=float(dist[index]),steps=steps,opacity=float(alpha),
                    premultiplied=color.tolist(),entry=a,exit=b)

    def pick(self,projection,pos,limit_depth=None):
        start,end = projection.ray(pos)
        stop = end if limit_depth is None else projection.unproject(pos.x(),pos.y(),limit_depth)
        hit = self.ray(start,end-start,limit=np.linalg.norm(stop-start))
        if hit is not None:
            hit["depth"] = float(projection.project(hit["world"])[2])
        return hit


def integrate(rays, origin, direction, limit):
    """软件参考按行块执行，同步记录每条射线的最后一段实际物理长度。"""
    start = rays.volume.index(origin)
    vector = direction @ rays.volume.inverse.T
    near, far = _interval(start,vector,rays.clip)
    a = np.maximum(0.,near)
    b = np.minimum(limit,far)
    count = np.ceil(np.maximum(b-a,0.)/rays.step).astype(np.intp)
    result = np.zeros((*count.shape,4))
    rgb = result[...,:3]
    alpha = result[...,3]
    peak = np.full(a.shape,-np.inf)
    for n in range(int(count.max(initial=0))):
        mask = (count > n) & (alpha < rays.stop)
        if not mask.any():
            break
        length = np.minimum(rays.step,(b[mask]-a[mask])-n*rays.step)
        t = a[mask]+n*rays.step+.5*length
        samples = start[mask]+vector[mask]*t[:,None]
        values = rays.volume.sample(samples,method=rays.method)
        valid = np.isfinite(values)
        if rays.mode == "mip":
            peak[mask] = np.maximum(peak[mask],np.where(valid,values,-np.inf))
            continue
        rgba = rays.scale.rgba(values,valid)/255.
        rate = np.interp(np.where(valid,values,0.),*rays.transfer.T)
        absorbed = 1.-np.exp(-rate*length*np.where(valid,rgba[:,3],0.))
        weight = (1.-alpha[mask])*absorbed
        rgb[mask] += rgba[:,:3]*weight[:,None]
        alpha[mask] += weight
    if rays.mode == "mip":
        valid = np.isfinite(peak)
        if valid.any():
            result[valid] = rays.scale.rgba(peak[valid],np.ones(valid.sum(),bool))/255.
            rgb *= alpha[...,None]
    return result


@series_type("volume3D")
def volume_series(obj,opt,data,palette):
    previous = obj.meta.pop("_previous",{}).get("rays")
    rays = Rays(source_volume(obj,data),opt,palette,previous)
    obj.scale = rays.scale
    obj.meta.update(rays=rays,method=rays.method,legend=opt.get("legend",
                    f"{rays.mode}   Δ = {rays.step:.4g}"))
