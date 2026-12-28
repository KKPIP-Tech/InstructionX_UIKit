# -*- coding: utf-8 -*-
"""时频轴的物理像素区间和按行更新的环形纹理。时间在纹理中沿行推进。"""

import numpy as np
from PySide6.QtCore import QSize
from PySide6.QtGui import QRhi, QRhiShaderResourceBinding as Binding, QRhiTexture as Texture

from .field_plane import FieldPlane
from .field_rhi import _Pass, _color_params, _create, _regions, _release, _upload
from .intensity import image_of


def ring_regions(old,current,old_offset,offset):
    """按物理行比较同一时间槽。保留环绕的两个区间，覆盖被同时修订的历史值。"""
    n = len(current)
    if old is None:
        yield 0,0,np.roll(current,offset,axis=0) if offset else current
        return
    # 两个窗口都是原始时间顺序，不为环形偏移另存一张完整的数值矩阵。
    split = (offset-old_offset)%n
    dirty = np.empty(n,bool)
    dirty[:n-split] = np.any(current[:n-split]!=old[split:],axis=1)
    if split:
        dirty[n-split:] = np.any(current[n-split:]!=old[:split],axis=1)
    if not dirty.any():
        return
    runs = np.flatnonzero(np.diff(dirty,prepend=False,append=False)).reshape(-1,2)
    if len(runs)>32:
        runs = [[int(runs[0,0]),int(runs[-1,1])]]
    for left,right in runs:
        start = int((offset+left)%n)
        end = min(right,left+n-start)
        yield start,0,current[left:end]
        if end<right:
            yield 0,0,current[end:right]


class SpectrumPlane(FieldPlane):
    def __init__(self,key,spectrum,scale,target,size,bounds,offset,whole):
        self.key,self.field,self.scale = key,spectrum,scale
        # 完整均匀网格保留源分辨率和像素边界，由 Canvas 就近放大。
        self.rect = target
        self.size = QSize(len(spectrum.t),len(spectrum.f)) if whole else QSize(*size)
        self.offset = int(offset%len(spectrum.t))
        self.bounds = bounds
        self.whole = whole
        self._image = None

    def spans(self):
        x,y = self.size.toTuple()
        a,b,c,d = self.bounds
        f = self.field
        out = np.zeros((4,max(x,y)),np.float32)
        if self.whole:
            # 整个均匀网格放大沿用最近邻。局部视口和缩小时依据覆盖区域取峰。
            out[0,:x] = np.arange(x)
            out[1,:x] = out[0,:x]+1
            out[2,:y] = np.arange(y)[::-1]
            out[3,:y] = out[2,:y]+1
        else:
            out[:2,:x] = f.spans(f.times,x,a,c)
            out[2:,:y] = np.asarray(f.spans(f.frequencies,y,b,d))[:,::-1]
        return out

    def reference(self):
        if self._image is None:
            f = self.field
            if self.whole:
                pixels = self.scale.rgba(f.values,f.valid).transpose(1,0,2)[::-1]
            else:
                z = f.raster(*self.size.toTuple(),self.bounds)
                pixels = self.scale.rgba(z,np.isfinite(z))
            self._image = image_of(pixels)
        return self._image


class SpectrumPass(_Pass):
    fragment = "spectrum"

    def __init__(self):
        super().__init__()
        self.index = self.mapping = None
        self.offset = 0

    def clear(self):
        index = self.index
        super().clear()
        _release(index)

    def _extra_inputs(self,device):
        self.index = _create(device.newTexture(Texture.Format.R32F,QSize(self.width,4)))
        return (Binding.sampledTexture(4,Binding.StageFlag.FragmentStage,self.index,self.sampler),)

    def prepare(self,device,cb,plane,stats):
        width = max(plane.size.toTuple())
        if self.index is not None and width>self.width:
            self.clear()
        if self.index is None:
            self.width = min(device.resourceLimit(QRhi.ResourceLimit.TextureSizeMax),
                             max(256,1<<(width-1).bit_length()))
        super().prepare(device,cb,plane,stats)
        self.offset = plane.offset

    @staticmethod
    def _parameters(device,plane):
        params = _color_params(device,plane.scale)
        params[0] = *plane.size.toTuple(),plane.offset,len(plane.field.t)
        return params.tobytes()

    def _texture_updates(self,updates,plane,values,mask,stats):
        current = plane.spans()
        stats.setdefault("mapping",0)
        old = self.mapping if self.mapping is not None and self.mapping.shape==current.shape else None
        _upload(updates,self.index,old,current,stats,"mapping")
        for texture,old,new,key in ((self.numeric,self.old,values,"values"),
                                    (self.validity,self.bits,mask,"mask")):
            blocks = ring_regions(old,new,self.offset,plane.offset)
            _regions(updates,texture,blocks,stats,key)
        self.mapping = current
