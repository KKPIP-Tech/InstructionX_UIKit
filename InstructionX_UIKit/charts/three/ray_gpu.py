# -*- coding: utf-8 -*-
"""双通道体绘制。先记录不透明表面深度，再以物理步长积分到最近遮挡点。"""

import numpy as np
from PySide6.QtGui import (
    QRhiColorAttachment, QRhiGraphicsPipeline as Pipeline, QRhiShaderResourceBinding as Binding,
    QRhiShaderStage as Stage, QRhiTexture as Texture, QRhiTextureRenderTargetDescription,
    QRhiVertexInputAttribute as Attr, QRhiVertexInputBinding, QRhiVertexInputLayout,
)

from .buffers import shader
from .device import _buffer, _release
from .field_gpu import _copy, _sampler, _table, _texture, _upload, Entry, Upload


class OpaquePass:
    """使用与最终目标一致的物理尺寸。场景深度始终以硬件深度测试为准。"""

    def __init__(self):
        self.target = self.depth = self.color = self.descriptor = None

    def ensure(self, device, size):
        if self.target is not None and self.target.pixelSize() == size:
            return
        self.clear()
        self.color = device.newTexture(Texture.Format.RGBA8,size,1,Texture.Flag.RenderTarget)
        fmt = (Texture.Format.D32F if device.isTextureFormatSupported(
            Texture.Format.D32F,Texture.Flag.RenderTarget) else Texture.Format.D16)
        self.depth = device.newTexture(fmt,size,1,Texture.Flag.RenderTarget)
        if not self.color.create() or not self.depth.create():
            raise RuntimeError("设备不能创建体绘制深度目标")
        desc = QRhiTextureRenderTargetDescription(QRhiColorAttachment(self.color),self.depth)
        self.target = device.newTextureRenderTarget(desc)
        self.descriptor = self.target.newCompatibleRenderPassDescriptor()
        self.target.setRenderPassDescriptor(self.descriptor)
        if not self.target.create():
            raise RuntimeError("体绘制无法创建不透明通道")

    def clear(self):
        for item in (self.target,self.descriptor,self.color,self.depth):
            _release(item)
        self.__init__()


def _ray_pipeline(device, target, bindings):
    pipeline = device.newGraphicsPipeline()
    pipeline.setShaderStages([Stage(Stage.Type.Vertex,shader("volume","vert")),
                              Stage(Stage.Type.Fragment,shader("volume","frag"))])
    layout = QRhiVertexInputLayout()
    layout.setBindings([QRhiVertexInputBinding(8)])
    layout.setAttributes([Attr(0,0,Attr.Format.Float2,0)])
    pipeline.setVertexInputLayout(layout)
    pipeline.setTopology(Pipeline.Topology.Triangles)
    pipeline.setFlags(Pipeline.Flag.UsesScissor)
    pipeline.setDepthTest(False)
    pipeline.setDepthWrite(False)
    blend = Pipeline.TargetBlend()
    blend.enable = True
    pipeline.setTargetBlends([blend])
    pipeline.setShaderResourceBindings(bindings)
    pipeline.setRenderPassDescriptor(target.renderPassDescriptor())
    pipeline.setSampleCount(target.sampleCount())
    if not pipeline.create():
        raise RuntimeError("无法创建体绘制管线")
    return pipeline


def _parameters(q, matrix, origin, texture, rays, first, zero_one):
    v = rays.volume
    ijk = np.eye(4)
    ijk[:3,:3] = v.inverse
    ijk[:3,3] = v.index(origin)
    near_d = min(q.span,.75/q.p) if q.p else q.span
    points = (q.unproject(*q.center,near_d), q.unproject(*q.center,-q.span))
    ndc = matrix @ np.column_stack([np.r_[pt-origin,1.] for pt in points])
    front,back = ndc[2]/ndc[3]
    p = np.r_[np.linalg.inv(matrix).T.ravel(),ijk.T.ravel(),v.size,texture.gain,
              rays.clip[0],0.,rays.clip[1],0.,rays.step,rays.stop,rays.max_steps,
              float(rays.mode=="mip"),rays.scale.domain,float(rays.scale.mode=="log"),
              float(rays.occupancy.size>1),front,back,0. if zero_one else -1.,rays.brick,
              float(rays.method=="nearest"),float(not v.full),float(first),len(rays.transfer)]
    params = np.zeros((15+256,4),np.float32)
    params[:15] = p.reshape(15,4)
    params[15:15+len(rays.transfer),:2] = rays.transfer
    if not np.isfinite(params).all() or not np.all(np.diff(params[15:15+len(rays.transfer),0])>0):
        raise ValueError("体传递函数或标定超出设备单精度范围")
    return params


class VolumeMaterial:
    def __init__(self):
        self.uniform = self.bindings = self.signature = self.lut = None
        self.table = self.linear = self.nearest = None
        self.occupancy = self.occupied = self.pipeline = None

    def clear(self):
        for item in (self.pipeline,self.bindings,self.uniform,self.occupancy,
                     self.table,self.linear,self.nearest):
            _release(item)
        self.__init__()

    def prepare(self, r, update, texture, rays, stats, q, matrix, target, first):
        params = _parameters(q,matrix,r.origin,texture,rays,first,r.device.isClipDepthZeroToOne())
        if self.uniform is None:
            self.uniform = _buffer(r.device, params.nbytes, uniform=True)
            self.linear = _sampler(r.device,True)
            self.nearest = _sampler(r.device,False)
            self.table = _texture(r.device,Texture.Format.RGBA8,(1,1027))
        if self.occupied is None or rays.occupancy.shape != self.occupied.shape:
            _release(self.occupancy)
            self.occupancy = _texture(r.device,Texture.Format.R8,rays.occupancy.shape)
            self.occupied = None
        _upload(update,self.occupancy,self.occupied,rays.occupancy,stats,"occupancy")
        self.occupied = rays.occupancy
        signature = texture.tex,texture.mask,self.occupancy,r.opaque.depth,r.opaque.color
        if self.signature != signature:
            _release(self.bindings)
            self.bindings = r.device.newShaderResourceBindings()
            frag = Binding.StageFlag.FragmentStage
            self.bindings.setBindings([
                Binding.uniformBuffer(0,frag,self.uniform),
                Binding.sampledTexture(1,frag,texture.tex,self.linear),
                Binding.sampledTexture(2,frag,texture.mask,self.linear),
                Binding.sampledTexture(3,frag,self.table,self.nearest),
                Binding.sampledTexture(4,frag,r.opaque.depth,self.nearest),
                Binding.sampledTexture(5,frag,self.occupancy,self.nearest),
                Binding.sampledTexture(6,frag,r.opaque.color,self.nearest)])
            if not self.bindings.create():
                raise RuntimeError("体绘制资源绑定失败")
            self.signature = signature
        update.updateDynamicBuffer(self.uniform,0,params.tobytes())
        lut = _table(rays.scale)
        if self.lut is None or not np.array_equal(lut,self.lut):
            _copy(update,self.table,[Entry(0,0,Upload(lut.tobytes()))])
            stats["tableBytes"] += lut.nbytes
            self.lut = lut
        if self.pipeline is None:
            self.pipeline = _ray_pipeline(r.device,target,self.bindings)
