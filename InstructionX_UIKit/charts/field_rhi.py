# -*- coding: utf-8 -*-
"""在图表本身的 QRhi 命令缓冲中采样标量场，结果以外部纹理交给同一个 Canvas。"""

from pathlib import Path

import numpy as np
from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import (
    QColor, QRhi, QRhiBuffer, QRhiColorAttachment, QRhiDepthStencilClearValue,
    QRhiGraphicsPipeline as Pipeline, QRhiSampler as Sampler, QRhiShaderResourceBinding as Binding,
    QRhiShaderStage as Stage, QRhiTexture as Texture, QRhiTextureRenderTargetDescription,
    QRhiTextureSubresourceUploadDescription as Upload, QRhiTextureUploadDescription as Description,
    QRhiTextureUploadEntry as Entry, QRhiVertexInputAttribute as Attr, QRhiVertexInputBinding,
    QRhiVertexInputLayout, QRhiViewport, QShader,
)
from shiboken6 import isValid

from ..theme import T
from .primitives import ink
from .field_plane import MAX_CUTS

_PARAM_BYTES = 128+MAX_CUTS*4

_QUAD = np.array([[-1,-1],[1,-1],[1,1],[1,1],[-1,1],[-1,-1]],np.float32)


def _shader(stage,program="field"):
    src = Path(__file__).with_name("shaders") / f"{program}.{stage}.qsb"
    value = QShader.fromSerialized(src.read_bytes())
    if not value.isValid():
        raise RuntimeError(f"场图着色器无法读取 {src.name}")
    return value


def _create(item):
    if not item.create():
        raise RuntimeError(f"场图设备资源创建失败 {type(item).__name__}")
    return item


def _release(resource):
    if resource is not None and isValid(resource):
        resource.deleteLater()


def _dirty(before,after,step=64):
    """按源格比较并合并相邻横条。密集全量变化只提交一次。"""
    h,w = after.shape
    if before is None:
        yield 0,0,after
        return
    changed = before != after
    if not changed.any():
        return
    if np.count_nonzero(changed) > h*w//2:
        yield 0,0,after
        return
    cols = np.arange(0,w,step)
    for y in range(0,h,step):
        touched = np.logical_or.reduceat(changed[y:y+step].any(axis=0),cols)
        breaks = np.flatnonzero(np.diff(touched,prepend=False,append=False))*step
        for left,right in breaks.reshape(-1,2):
            yield y,int(left),after[y:y+step,left:right]


def _upload(update,texture,old,new,stats,key):
    _regions(update,texture,_dirty(old,new),stats,key)


def _regions(update,texture,blocks,stats,key):
    entries = []
    for j,i,block in blocks:
        msg = Upload(block.tobytes())
        msg.setDestinationTopLeft(QPoint(i,j))
        msg.setSourceSize(QSize(block.shape[1],block.shape[0]))
        entries.append(Entry(0,0,msg))
        stats[key] += block.nbytes
        stats["regions"] += 1
    if entries:
        desc = Description()
        desc.setEntries(entries)
        update.uploadTexture(texture,desc)


def _color_params(device,scale,origin=0.):
    """规则网格和三角形复用同一设备色标，分段数为负表示连续模式。"""
    def rgba(key,default=None):
        arg = scale.opt.get(key)
        if arg is None and default is None:
            return [0.,0.,0.,-1.]
        return ink(arg,default).getRgbF()
    params = np.zeros((_PARAM_BYTES//16,4),np.float32)
    # QRhi 的纹理原点与图像原点不一定相同，D3D / Metal / Vulkan 使用各自的裁剪空间。
    sign = -1 if device.isYUpInNDC()!=device.isYUpInFramebuffer() else 1
    lo,hi = scale.domain
    params[1] = lo-origin,hi-origin,scale.mode=="log",sign
    params[2,2:] = scale.opacity,-1.
    if scale.mode=="piecewise":
        cuts = scale.thresholds()
        params[2,3] = len(cuts)
        params[8:].flat[:len(cuts)] = cuts-origin
    params[3] = rgba("missingColor",QColor(Qt.transparent))
    params[4] = rgba("under")
    params[5] = rgba("over")
    params[6] = rgba("nonPositive",T("color.border"))
    return params


def _params(device,plane):
    params = _color_params(device,plane.scale,plane.origin)
    params[0] = plane.region()
    params[2,:2] = plane.smooth,plane.renormalize
    params[7] = len(plane.field.x)-1,len(plane.field.y)-1,0.,0.
    return params.tobytes()


class _Pass:
    """每个视口内的一个标量层持有一套资源。缩放仅替换物理输出，源网格保持独立。"""

    def __init__(self):
        self.output = self.target = self.desc = self.pipeline = None
        self.numeric = self.validity = self.ramp = None
        self.old = self.bits = self.lut = self.uniform = self.vertex = None
        self.sampler = self.bindings = self.image = self.painter = None
        self.frame = None
        self.params = None

    def _drop_output(self):
        if self.image is not None and self.painter is not None and isValid(self.painter):
            self.painter.removeImage(self.image)
        self.painter = self.image = None
        for obj in (self.pipeline,self.target,self.desc,self.output):
            _release(obj)
        self.output = self.target = self.desc = self.pipeline = None
        self.frame = None

    def clear(self):
        self._drop_output()
        for obj in (self.bindings,self.sampler,self.numeric,self.validity,self.ramp,self.uniform,self.vertex):
            _release(obj)
        self.__init__()

    def _inputs(self,device,shape):
        size = QSize(shape[1],shape[0])
        if self.numeric is not None and self.numeric.pixelSize()==size:
            return
        self.clear()
        self.numeric = _create(device.newTexture(self.numeric_format,size))
        self.validity = _create(device.newTexture(Texture.Format.R8,size))
        self.ramp = _create(device.newTexture(Texture.Format.RGBA8,QSize(1024,1)))
        nearest,clamp = Sampler.Filter.Nearest,Sampler.AddressMode.ClampToEdge
        self.sampler = _create(device.newSampler(nearest,nearest,Sampler.Filter.None_,clamp,clamp,clamp))
        self.vertex = _create(device.newBuffer(QRhiBuffer.Type.Dynamic,QRhiBuffer.UsageFlag.VertexBuffer,_QUAD.nbytes))
        self.uniform = _create(device.newBuffer(QRhiBuffer.Type.Dynamic,QRhiBuffer.UsageFlag.UniformBuffer,_PARAM_BYTES))
        frag = Binding.StageFlag.FragmentStage
        self.bindings = device.newShaderResourceBindings()
        self.bindings.setBindings([Binding.uniformBuffer(0,frag,self.uniform),
            Binding.sampledTexture(1,frag,self.numeric,self.sampler),
            Binding.sampledTexture(2,frag,self.validity,self.sampler),
            Binding.sampledTexture(3,frag,self.ramp,self.sampler),*self._extra_inputs(device)])
        _create(self.bindings)

    def _output(self,device,size):
        if self.target is not None and self.output.pixelSize()==size:
            return
        self._drop_output()
        self.output = _create(device.newTexture(Texture.Format.RGBA8,size,1,Texture.Flag.RenderTarget))
        self.target = device.newTextureRenderTarget(QRhiTextureRenderTargetDescription(QRhiColorAttachment(self.output)))
        self.desc = self.target.newCompatibleRenderPassDescriptor()
        self.target.setRenderPassDescriptor(self.desc)
        _create(self.target)
        pipe = self.pipeline = device.newGraphicsPipeline()
        self._stages(pipe)
        pipe.setTopology(Pipeline.Topology.Triangles)
        pipe.setShaderResourceBindings(self.bindings)
        pipe.setRenderPassDescriptor(self.desc)
        _create(pipe)

    fragment = "field"
    numeric_format = Texture.Format.R32F

    def _extra_inputs(self,device):
        return ()

    def _stages(self,pipe):
        pipe.setShaderStages([Stage(Stage.Type.Vertex,_shader("vert")),Stage(Stage.Type.Fragment,_shader("frag",self.fragment))])
        layout = QRhiVertexInputLayout()
        layout.setBindings([QRhiVertexInputBinding(8)])
        layout.setAttributes([Attr(0,0,Attr.Format.Float2,0)])
        pipe.setVertexInputLayout(layout)

    _parameters = staticmethod(_params)

    @staticmethod
    def _values(plane):
        # 无效样点独立置零，掩码决定是否允许内插。
        field = plane.field
        z = field.values
        if getattr(plane,"origin",0.):
            z = z.astype(float,copy=False)-plane.origin
        return np.where(field.valid,z,0.).astype(np.float32,copy=False)

    def _texture_updates(self,updates,plane,values,mask,stats):
        _upload(updates,self.numeric,self.old,values,stats,"values")
        _upload(updates,self.validity,self.bits,mask,stats,"mask")

    def prepare(self,device,cb,plane,stats):
        if self.frame is plane:
            return
        field = plane.field
        size = plane.size
        max_size = device.resourceLimit(QRhi.ResourceLimit.TextureSizeMax)
        if max(*size.toTuple(),*field.values.shape,1024)>max_size:
            raise ValueError("场数据或输出超过设备纹理上限")
        self._inputs(device,field.values.shape)
        if self.image is not None and self._filtered!=getattr(plane,"filter_image",False):
            # Canvas 延后清理借用纹理的绑定，不能在同一帧以不同过滤方式重绑同一输出。
            self._drop_output()
        self._output(device,size)
        params = self._parameters(device,plane)
        values = self._values(plane)
        mask = field.valid.astype(np.uint8)*255
        lut = plane.scale.lut.view(np.uint32).reshape(1,-1)
        updates = device.nextResourceUpdateBatch()
        try:
            old_regions = stats["regions"]
            self._texture_updates(updates,plane,values,mask,stats)
            _upload(updates,self.ramp,self.lut,lut,stats,"table")
            if old_regions==stats["regions"] and self.params==params and self.frame is not None:
                self.frame = plane
                updates.release()
                return
            if self.params is None:
                updates.updateDynamicBuffer(self.vertex,0,_QUAD.tobytes())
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
            cb.draw(6)
        finally:
            cb.endPass()
        stats["draws"] += 1
        self.frame,self.params = plane,params
        self.old,self.bits,self.lut = values,mask,lut

    def draw(self,painter,rect):
        smooth = getattr(self.frame,"filter_image",False)
        if self.painter is not painter or self.image is None:
            from PySide6.QtCanvasPainter import QCanvasPainter
            self._filtered = smooth
            flags = QCanvasPainter.ImageFlag(0) if smooth else QCanvasPainter.ImageFlag.Nearest
            if getattr(self,"premultiplied",False):
                flags |= QCanvasPainter.ImageFlag.Premultiplied
            self.image = painter.addImage(self.output,flags)
            if self.image.isNull():
                raise RuntimeError("场图输出无法绑定到 Canvas")
            self.painter = painter
        painter.drawImage(self.image,rect)


class FieldPasses:
    def __init__(self):
        self.device = None
        self.layers = {}
        self.error = None
        self.generation = 0
        self.stats = {}
        self.last = {}

    def clear(self):
        for layer in self.layers.values():
            layer.clear()
        self.layers.clear()
        self.device = self.error = None

    def prepare(self,device,cb,frames):
        if self.device is not device:
            self.clear()
            self.device = device
            self.generation += 1
        for k in self.layers.keys()-frames.keys():
            self.layers.pop(k).clear()
        if not frames or self.error:
            return
        counters = dict(values=0,mask=0,table=0,regions=0,draws=0)
        try:
            from .vector_rhi import ArrowPlane,ArrowPass
            from .trail_rhi import TrailPlane,TrailPass
            from .tile_rhi import TilePlane,TilePass
            from .band_rhi import BandPlane,BandPass
            from .mesh_rhi import MeshPlane,MeshPass
            from .spectrum_rhi import SpectrumPlane,SpectrumPass
            from .lic_rhi import ConvolutionPlane,ConvolutionPass
            for k,plane in frames.items():
                if isinstance(plane,ArrowPlane):
                    if not device.isFeatureSupported(QRhi.Feature.Instancing):
                        raise RuntimeError("当前设备不支持实例绘制")
                    kind = (BandPass if isinstance(plane,BandPlane) else
                            TilePass if isinstance(plane,TilePlane) else
                            TrailPass if isinstance(plane,TrailPlane) else ArrowPass)
                elif isinstance(plane,MeshPlane):
                    kind = MeshPass
                else:
                    kind = (SpectrumPass if isinstance(plane,SpectrumPlane) else
                            ConvolutionPass if isinstance(plane,ConvolutionPlane) else _Pass)
                    if not device.isTextureFormatSupported(kind.numeric_format):
                        raise RuntimeError("当前设备不支持所需精度的数值纹理")
                if k in self.layers and type(self.layers[k]) is not kind:
                    self.layers.pop(k).clear()
                if k not in self.layers:
                    self.layers[k] = kind()
                self.layers[k].prepare(device,cb,plane,counters)
            if counters["draws"]:
                self.last = counters
                for k,v in counters.items():
                    self.stats[k] = self.stats.get(k,0)+v
        except Exception as exc:
            self.failed(exc)

    def failed(self,exc):
        from ._utils import warn_once
        self.error = str(exc)
        warn_once("chart:field-device",f"场图改由数值参考路径采样 {exc}")

    def draw(self,painter,plane):
        layer = self.layers.get(plane.key)
        if self.error is None and layer is not None and layer.frame is plane:
            try:
                layer.draw(painter,plane.rect)
                return
            except Exception as exc:
                self.failed(exc)
        from .primitives import Texture
        smooth = getattr(plane,"filter_image",False)
        painter._chart_images.draw(painter,Texture(plane.rect,plane.reference(),smooth))
