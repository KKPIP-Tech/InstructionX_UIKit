# -*- coding: utf-8 -*-
"""三角场的节点和单元采样。按原始面序绘制，设备与参考图共用屏幕投影。"""

import numpy as np
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import (
    QColor, QRhi, QRhiBuffer as Buffer, QRhiDepthStencilClearValue, QRhiSampler as Sampler,
    QRhiShaderResourceBinding as Binding, QRhiShaderStage as Stage, QRhiTexture as Texture,
    QRhiVertexInputAttribute as Attr, QRhiVertexInputBinding as Stream, QRhiVertexInputLayout,
    QRhiViewport,
)

from .field_plane import FieldPlane, numeric_range
from .field_rhi import _Pass, _PARAM_BYTES, _color_params, _create, _release, _shader, _upload
from .triangles import barycentric
from .intensity import image_of
from .vector_rhi import ranges


class MeshPlane(FieldPlane):
    """保留本帧的双精度参考几何。无设备、导出或设备重建失败时再生成原始像素。"""

    def __init__(self,key,field,scale,active,invalid,pixels,plot,size):
        self.key,self.field,self.scale = key,field,scale
        self.active,self.invalid = active,invalid
        self.pixels,self.rect = pixels,plot
        self.size = QSize(*size)
        self._image = None

    def supported(self):
        m = self.field
        # 超大视图外坐标在裁切空间中可能丢失子像素或产生非有限值。
        return (np.max(abs(self.pixels))<2**19 and numeric_range(m.values,m.valid,self.scale))

    def vertices(self,sign):
        m = self.field
        w,h = self.size.toTuple()
        xy = self.pixels*(2./w,2.*sign/h)-(1.,sign)
        v = np.empty((len(m.faces),3,4),np.float32)
        v[:,:,:2] = xy[m.faces]
        z = np.where(m.valid,m.values,0.)
        v[:,:,2] = z[:,None] if m.cells else z[m.faces]
        v[:,:,3] = self.active[:,None]
        return v.reshape(-1,4)

    def reference(self):
        if self._image is not None:
            return self._image
        m,scale = self.field,self.scale
        w,h = self.size.toTuple()
        rgba = np.zeros((h,w,4),np.uint8)
        for i,tri in enumerate(self.pixels[m.faces]):
            x,y = np.maximum(0,np.floor(tri.min(axis=0))).astype(int)
            r,b = np.minimum([w,h],np.ceil(tri.max(axis=0))).astype(int)
            if r<=x or b<=y:
                continue
            for top in range(y,b,128):
                stop = min(top+128,b)
                weights = barycentric(tri,np.arange(x,r)+.5,np.arange(top,stop)[:,None]+.5)
                inside = weights.min(axis=-1)>=-1.e-10
                if self.active[i]:
                    z = m.value(i,weights[inside])
                    color = scale.color(z).getRgb() if m.cells else scale.rgba(z,True)
                else:
                    color = self.invalid.getRgb()
                rgba[top:stop,x:r][inside] = color
        self._image = image_of(rgba)
        return self._image


class MeshPass(_Pass):
    """只在面数超出当前容量时更换顶点缓冲。重设色表不上传未变动的三角形。"""

    def __init__(self):
        super().__init__()
        self.capacity = 0

    def _inputs(self,device,count):
        if self.bindings is None:
            self.ramp = _create(device.newTexture(Texture.Format.RGBA8,QSize(1024,1)))
            near,clamp = Sampler.Filter.Nearest,Sampler.AddressMode.ClampToEdge
            self.sampler = _create(device.newSampler(near,near,Sampler.Filter.None_,clamp,clamp,clamp))
            self.uniform = _create(device.newBuffer(Buffer.Type.Dynamic,Buffer.UsageFlag.UniformBuffer,_PARAM_BYTES))
            frag = Binding.StageFlag.FragmentStage
            self.bindings = device.newShaderResourceBindings()
            self.bindings.setBindings([Binding.uniformBuffer(0,frag,self.uniform),
                                       Binding.sampledTexture(3,frag,self.ramp,self.sampler)])
            _create(self.bindings)
        if self.vertex is None or count>self.capacity:
            capacity = max(64,1<<(max(1,count)-1).bit_length())
            vertex = _create(device.newBuffer(Buffer.Type.Dynamic,Buffer.UsageFlag.VertexBuffer,capacity*16))
            _release(self.vertex)
            self.vertex,self.capacity = vertex,capacity
            self.old = None

    def _stages(self,pipe):
        pipe.setShaderStages([Stage(Stage.Type.Vertex,_shader("vert","mesh")),
                              Stage(Stage.Type.Fragment,_shader("frag","mesh"))])
        layout = QRhiVertexInputLayout()
        layout.setBindings([Stream(16)])
        layout.setAttributes([Attr(0,0,Attr.Format.Float4,0)])
        pipe.setVertexInputLayout(layout)

    def prepare(self,device,cb,plane,stats):
        if self.frame is plane:
            return
        size = plane.size
        if max(1024,*size.toTuple())>device.resourceLimit(QRhi.ResourceLimit.TextureSizeMax):
            raise ValueError("三角场超出纹理上限")
        params = _color_params(device,plane.scale)
        params[3] = plane.invalid.getRgbF()
        vertices = plane.vertices(float(params[1,3]))
        params = params.tobytes()
        self._inputs(device,len(vertices))
        self._output(device,size)
        lut = plane.scale.lut.view(np.uint32).reshape(1,-1)
        updates = device.nextResourceUpdateBatch()
        try:
            before = stats["regions"]
            _upload(updates,self.ramp,self.lut,lut,stats,"table")
            for start,end in ranges(self.old,vertices):
                block = vertices[start:end].tobytes()
                updates.updateDynamicBuffer(self.vertex,start*16,block)
                stats["mesh_bytes"] = stats.get("mesh_bytes",0)+len(block)
                stats["regions"] += 1
            if (before==stats["regions"] and self.params==params and self.frame is not None
                    and self.old is not None and len(self.old)==len(vertices)):
                updates.release()
                self.frame = plane
                return
            if self.params!=params:
                updates.updateDynamicBuffer(self.uniform,0,params)
        except Exception:
            updates.release()
            raise
        cb.beginPass(self.target,QColor(Qt.transparent),QRhiDepthStencilClearValue(1.,0),updates)
        try:
            cb.setGraphicsPipeline(self.pipeline)
            cb.setViewport(QRhiViewport(0.,0.,*size.toTuple()))
            cb.setShaderResources(self.bindings)
            cb.setVertexInput(0,[(self.vertex,0)])
            cb.draw(len(vertices))
        finally:
            cb.endPass()
        stats["draws"] += 1
        self.frame,self.params,self.old,self.lut = plane,params,vertices,lut
