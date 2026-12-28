# -*- coding: utf-8 -*-
"""固定噪声的流线卷积在原始矢量网格上运行，箭头叠层继续单独拾取和绘制。"""

import numpy as np
from PySide6.QtCore import QSize
from PySide6.QtGui import QRhiTexture

from .field_plane import FieldPlane, numeric_range
from .field_rhi import _Pass, _color_params
from .intensity import image_of
from .lic import _vectors, Convolution, parameters, shaded


def make_plane(layer,rect,scale,config):
    f = layer._field
    seed,radius,step,kernel = parameters({"lic":config})
    # 很长的轨迹、过小步距和极端量级使用原高精度卷积，避免累积单精度的路径偏差。
    if radius>64 or step<.001 or config.get("contrast",2.2)>1.e6:
        return None
    basis = layer._basis or "world"
    v = _vectors(f,basis)
    speed = np.hypot(f.values[...,0],f.values[...,1])
    if not numeric_range(speed,f.valid,scale) or np.max(np.abs(v))>1.e17:
        return None
    key = (seed,f.valid.shape)
    cache = getattr(layer,"_lic_noise",None)
    if cache is None or cache[0]!=key:
        cache = layer._lic_noise = key,np.random.default_rng(seed).random(f.valid.shape)
    return ConvolutionPlane(layer._series_index,f,scale,rect,config,basis,speed,v,cache[1])


class ConvolutionPlane(FieldPlane):
    def __init__(self,key,field,scale,rect,config,basis,speed,v,noise):
        self.key = (key,"lic")
        self.rect,self.scale,self.field = rect,scale,field
        self.config,self.basis = dict(config),basis
        self.size = QSize(len(field.x),len(field.y))
        self.filter_image = bool(field.valid.all())
        self.speed,self.velocity,self.noise = speed,v,noise
        self._image = None

    def reference(self):
        if self._image is None:
            texture = Convolution().update(self.field,self.basis,self.config)
            pixels = shaded(self.scale,self.config.get("contrast",2.2),self.speed,texture,self.field.valid)
            self._image = image_of(pixels[::-1])
        return self._image


class ConvolutionPass(_Pass):
    fragment = "lic"
    numeric_format = QRhiTexture.Format.RGBA32F

    @staticmethod
    def _parameters(device,plane):
        params = _color_params(device,plane.scale)
        _,radius,step,kernel = parameters({"lic":plane.config})
        params[0] = radius,step,kernel=="hann",plane.config.get("contrast",2.2)
        params[7,:2] = plane.size.width()-1,plane.size.height()-1
        return params.tobytes()

    @staticmethod
    def _values(plane):
        values = np.empty((*plane.field.valid.shape,4),np.float32)
        values[:,:,:2] = plane.velocity
        values[:,:,2] = np.where(plane.field.valid,plane.speed,0.)
        values[:,:,3] = plane.noise
        # 四个通道一起判脏；每个纹素仍占 16 字节。
        return values.view("V16").reshape(plane.field.valid.shape)
