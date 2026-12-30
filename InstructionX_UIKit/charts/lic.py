# -*- coding: utf-8 -*-
"""向量网格上的双向线积分卷积。可以在生产线程计算后与原场一起提交。"""

from dataclasses import replace
from numbers import Integral

import numpy as np

from .field_data import Field


def parameters(opt):
    config = opt.get("lic")
    if not isinstance(config, dict):
        raise ValueError("lic 需要参数字典")
    seed, radius = config.get("seed", 0), config.get("radius", 8)
    step, kernel = config.get("step", .8), config.get("kernel", "hann")
    if not isinstance(seed, Integral) or seed < 0:
        raise ValueError("lic.seed 需要非负整数")
    if not isinstance(radius, Integral) or not 1 <= radius <= 1024:
        raise ValueError("lic.radius 需要 1 到 1024")
    if kernel not in ("box", "hann"):
        raise ValueError("lic.kernel 需要 box 或 hann")
    if not 0 < step <= 1.:
        raise ValueError("lic.step 需要在 (0,1] 网格单位内")
    if not np.isfinite(config.get("contrast", 2.2)) or config.get("contrast", 2.2) < 0:
        raise ValueError("lic.contrast 需要非负有限值")
    return int(seed), int(radius), step, kernel


def _vectors(f, basis):
    uv = f.values
    if basis == "world":
        if not np.array_equal(f.direction,np.eye(2)):
            uv = uv @ f.direction
    elif basis != "grid":
        raise ValueError("basis 需要 grid 或 world")
    # 场已按坐标递增排序。物理向量转换到局部样点间距后再归一化。
    velocity = uv.astype(float,copy=True)
    velocity[...,0] /= np.gradient(f.x)[None,:]
    velocity[...,1] /= np.gradient(f.y)[:,None]
    return np.where(f.valid[...,None], velocity, 0.)


def _sample(a, x, y, valid):
    ny,nx = valid.shape
    i = x.clip(0,nx-1).astype(np.intp).clip(max=nx-2)
    j = y.clip(0,ny-1).astype(np.intp).clip(max=ny-2)
    u,v = x-i,y-j
    ok = (x>=0) & (x<=nx-1) & (y>=0) & (y<=ny-1)
    accum = np.zeros(x.shape+a.shape[2:])
    for dx,dy,w in ((0,0,(1-u)*(1-v)),(1,0,u*(1-v)),(0,1,(1-u)*v),(1,1,u*v)):
        ok &= valid[j+dy,i+dx] | (w <= 1.e-12)
        accum += a[j+dy,i+dx]*(w if a.ndim == 2 else w[...,None])
    return accum, ok


def _piece(noise, uv, valid, box, radius, step, kernel):
    y0,x0,y1,x1 = box
    gy,gx = np.mgrid[y0:y1,x0:x1]
    total = noise[gy,gx].copy()
    weight = np.ones_like(total)
    for sign in (-1,1):
        x,y = gx.astype(float),gy.astype(float)
        live = valid[gy,gx].copy()
        for k in range(1,radius+1):
            v, ok = _sample(uv,x,y,valid)
            speed = np.hypot(v[...,0],v[...,1])
            live &= ok & (speed > 1.e-14)
            if not live.any():
                break
            scale = np.where(live, step*sign/np.maximum(speed,1.e-14),0.)
            x += v[...,0]*scale
            y += v[...,1]*scale
            value, ok = _sample(noise,x,y,valid)
            live &= ok
            w = live*(1. if kernel == "box" else .5+.5*np.cos(k*np.pi/(radius+1)))
            total += w*value
            weight += w
    return total/weight


class Convolution:
    """保留上一版速度、掩码、白噪声和结果。每步不超过一个格，脏区保守外扩。"""

    def __init__(self):
        self._key = None

    def update(self, f, basis, config):
        seed, radius, step, kernel = key = parameters({"lic":config})
        ny,nx = f.valid.shape
        uv = _vectors(f,basis)
        changed = self._key != key or self.valid.shape != f.valid.shape
        if changed:
            self.noise = np.random.default_rng(seed).random((ny,nx))
            self.output = np.empty((ny,nx))
            box = 0,0,ny,nx
        else:
            j,i = np.nonzero((self.valid!=f.valid) | (self.uv!=uv).any(axis=-1))
            if len(j) == 0:
                self.dirty = None
                return self.output
            halo = int(np.ceil(radius*step))+2
            box = (max(0,int(j.min())-halo), max(0,int(i.min())-halo),
                   min(ny,int(j.max())+halo+1), min(nx,int(i.max())+halo+1))
        self._key, self.valid, self.uv, self.dirty = key, f.valid.copy(), uv, box
        y0,x0,y1,x1 = box
        for j in range(y0,y1,128):
            stop = min(y1,j+128)
            self.output[j:stop,x0:x1] = _piece(self.noise,uv,f.valid,(j,x0,stop,x1),radius,step,kernel)
        self.output[~f.valid] = np.nan
        return self.output


def convolve(data, *, seed=0, radius=8, step=.8, kernel="hann"):
    """按输入样点顺序返回纹理强度。失效格为 NaN，保持固定种子可重现。"""
    f = Field.read(data,2)
    basis = data.get("basis","world") if isinstance(data,dict) else "world"
    out = Convolution().update(f,basis,dict(seed=seed,radius=radius,step=step,kernel=kernel))
    if f.reversed_y:
        out = out[::-1]
    if f.reversed_x:
        out = out[:,::-1]
    return np.ascontiguousarray(out)


def validate(data, opt):
    parameters(opt)
    f = Field.read(data, 2)
    if isinstance(data,dict):
        if data.get("basis","world") not in ("world","grid"):
            raise ValueError("basis 需要 grid 或 world")
        if "licTexture" in data:
            texture = np.asarray(data["licTexture"],float)
            if texture.shape != f.valid.shape:
                raise ValueError("licTexture 需要与矢量网格一致的形状")
            if f.reversed_y:
                texture = texture[::-1]
            if f.reversed_x:
                texture = texture[:,::-1]
            if not np.isfinite(texture[f.valid]).all():
                raise ValueError("licTexture 有效域含非有限值")


def shaded(scale,contrast,speed,values,valid):
    arr = scale.rgba(speed,valid)
    light = np.clip(.86+contrast*(np.where(valid,values,.5)-.5),.18,1.45)
    arr[...,:3] = np.clip(arr[...,:3]*light[...,None],0,255).astype(np.uint8)
    return arr


def paint(layer, geom, data, scale):
    from .intensity import image_of
    from .series_field import _regular, _region, _axes
    f, config = layer._field, layer.opt["lic"]
    supplied = data.get("licTexture") if isinstance(data,dict) else None
    rect = _region(f,layer._coord)
    regular = _regular(f.x) and _regular(f.y) and np.array_equal(f.direction,np.eye(2))
    if regular and not f.center:
        dx,dy = rect.width()/(len(f.x)-1)/2,rect.height()/(len(f.y)-1)/2
        rect.adjust(-dx,-dy,dx,dy)
    if supplied is None:
        if regular and getattr(getattr(layer.chart,"_viewport",None),"field_passes",None) is not None:
            from .lic_rhi import make_plane
            plane = make_plane(layer,rect,scale,config)
            if plane is not None:
                geom.items.append(plane)
                return
        if not hasattr(layer, "_lic"):
            layer._lic = Convolution()
        texture = layer._lic.update(f,layer._basis or "world",config)
    else:
        texture = np.asarray(supplied,float)
        if f.reversed_y:
            texture = texture[::-1]
        if f.reversed_x:
            texture = texture[:,::-1]
    contrast = config.get("contrast",2.2)

    def rgba(speed, values, valid):
        return shaded(scale,contrast,speed,values,valid)

    if regular:
        pixels = rgba(np.linalg.norm(f.values,axis=-1),texture,f.valid)
        geom.texture(rect,image_of(pixels[::-1]),smooth=bool(f.valid.all()))
        return
    rect = rect.intersected(geom.plot)
    if rect.isEmpty():
        return
    tf = replace(f,values=texture)
    ratio = layer.chart.devicePixelRatioF()
    w,h = max(1,round(rect.width()*ratio)),max(1,round(rect.height()*ratio))
    x0,y0 = _axes(layer._coord,rect.topLeft())
    x1,y1 = _axes(layer._coord,rect.bottomRight())
    x = x0+(np.arange(w)+.5)*(x1-x0)/w
    pixels = np.empty((h,w,4),np.uint8)
    for j in range(0,h,128):
        y = y0+(np.arange(j,min(j+128,h))+.5)*(y1-y0)/h
        uv,valid,_ = f.sample(x,y[:,None])
        t,_,_ = tf.sample(x,y[:,None])
        pixels[j:j+len(y)] = rgba(np.linalg.norm(uv,axis=-1),t,valid)
    geom.texture(rect,image_of(pixels))
