# -*- coding: utf-8 -*-
"""矢量场绘制快照和原分辨率设备实例缓冲。"""

import numpy as np
from PySide6.QtCore import Qt, QSize, QRectF
from PySide6.QtGui import (
    QImage, QPainter, QColor, QRhi, QRhiBuffer as Buffer, QRhiDepthStencilClearValue,
    QRhiGraphicsPipeline as Pipeline, QRhiShaderResourceBinding as Binding,
    QRhiShaderStage as Stage, QRhiVertexInputAttribute as Attr,
    QRhiVertexInputBinding as Stream, QRhiVertexInputLayout, QRhiViewport,
)

from .field_plane import FieldPlane
from .field_rhi import _Pass, _QUAD, _create, _release, _shader


class ArrowPlane(FieldPlane):
    """实例记录不保留图表、数据源或设备引用。"""

    def __init__(self,key,arrows,rect,ratio):
        self.key = key
        self.arrows = arrows
        # 与最终物理像素边界对齐，裁剪仍由图表的逻辑绘图区负责。
        left,top = np.floor([rect.left()*ratio,rect.top()*ratio])
        width,height = np.ceil([rect.right()*ratio-left,rect.bottom()*ratio-top])
        self.rect = QRectF(left/ratio,top/ratio,width/ratio,height/ratio)
        self.size = QSize(int(width),int(height))
        self.ratio = ratio
        self._image = None

    def instances(self):
        arrows = self.arrows
        data = np.empty((len(arrows.ids),5),dtype=np.float32)
        data[:,:2] = arrows.centers
        data[:,2:4] = arrows.delta
        data.view(np.uint8)[:,16:] = arrows.rgba
        keep = ~arrows.zero if not arrows.show_zero else np.ones(len(data),bool)
        if arrows.head:
            # 与软件画法相同，极短的非零线段不画箭头，真正零向量可显示圆点。
            keep &= arrows.zero | (np.hypot(*arrows.delta.T)>=1.e-6)
        return data if np.all(keep) else data[keep]

    def reference(self):
        if self._image is None:
            from .primitives import Geometry
            g = Geometry(self.rect)
            self.arrows.draw(g)
            image = QImage(self.size,QImage.Format_RGBA8888_Premultiplied)
            image.fill(Qt.transparent)
            with QPainter(image) as painter:
                painter.setRenderHint(QPainter.Antialiasing)
                painter.scale(self.ratio,self.ratio)
                painter.translate(-self.rect.topLeft())
                g.reference(painter)
            self._image = image
        return self._image


class ArrowPass(_Pass):
    premultiplied = True
    stride = 20
    program = "vector"
    fragment = "vector"
    extra_format = Attr.Format.UNormByte4

    def __init__(self):
        super().__init__()
        self.instances = None
        self.capacity = 0

    def clear(self):
        _release(self.instances)
        super().clear()

    def _inputs(self,device,count):
        if self.bindings is None:
            self.vertex = _create(device.newBuffer(Buffer.Type.Dynamic,Buffer.UsageFlag.VertexBuffer,_QUAD.nbytes))
            self.uniform = _create(device.newBuffer(Buffer.Type.Dynamic,Buffer.UsageFlag.UniformBuffer,32))
            self.bindings = device.newShaderResourceBindings()
            self.bindings.setBindings([Binding.uniformBuffer(0,Binding.StageFlag.VertexStage,self.uniform)])
            _create(self.bindings)
        if self.instances is None or count>self.capacity:
            capacity = max(64,1<<(max(1,count)-1).bit_length())
            obj = _create(device.newBuffer(Buffer.Type.Dynamic,Buffer.UsageFlag.VertexBuffer,capacity*self.stride))
            _release(self.instances)
            self.instances,self.capacity = obj,capacity
            self.old = None

    def _stages(self,pipe):
        pipe.setShaderStages([Stage(Stage.Type.Vertex,_shader("vert",self.program)),
                              Stage(Stage.Type.Fragment,_shader("frag",self.fragment))])
        layout = QRhiVertexInputLayout()
        layout.setBindings([Stream(8),Stream(self.stride,Stream.Classification.PerInstance)])
        attributes = [Attr(0,0,Attr.Format.Float2,0),Attr(1,1,Attr.Format.Float4,0),
                      Attr(1,2,Attr.Format.UNormByte4,16)]
        if self.stride>20:
            attributes.append(Attr(1,3,Attr.Format.Float2,20))
        if self.stride==32:
            attributes.append(Attr(1,4,self.extra_format,28))
        layout.setAttributes(attributes)
        pipe.setVertexInputLayout(layout)
        blend = Pipeline.TargetBlend()
        blend.enable = True
        pipe.setTargetBlends([blend])

    def prepare(self,device,cb,plane,stats):
        if self.frame is plane:
            return
        size = plane.size
        if max(size.toTuple())>device.resourceLimit(QRhi.ResourceLimit.TextureSizeMax):
            raise ValueError("矢量场超出纹理上限")
        instances = plane.instances()
        self._inputs(device,len(instances))
        self._output(device,size)
        sign = -1 if device.isYUpInNDC()!=device.isYUpInFramebuffer() else 1
        rect = plane.rect
        ax,ay = 2./rect.width(),2.*sign/rect.height()
        params = np.array([ax,ay,-1-rect.left()*ax,-sign-rect.top()*ay,plane.arrows.width,
                           plane.arrows.head,1./plane.ratio,0.],dtype=np.float32).tobytes()
        updates = device.nextResourceUpdateBatch()
        try:
            changed = False
            for start,end in ranges(self.old,instances):
                block = instances[start:end].tobytes()
                updates.updateDynamicBuffer(self.instances,start*self.stride,block)
                stats["instance_bytes"] = stats.get("instance_bytes",0)+len(block)
                stats["instance_regions"] = stats.get("instance_regions",0)+1
                changed = True
            if (not changed and self.frame is not None and self.params==params
                    and self.old is not None and len(self.old)==len(instances)):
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
            if len(instances):
                cb.setGraphicsPipeline(self.pipeline)
                cb.setViewport(QRhiViewport(0.,0.,*size.toTuple()))
                cb.setShaderResources(self.bindings)
                cb.setVertexInput(0,[(self.vertex,0),(self.instances,0)])
                cb.draw(6,len(instances))
                stats["draws"] += 1
        finally:
            cb.endPass()
        self.frame,self.params,self.old = plane,params,instances


def ranges(before,after):
    """按位比较打包颜色和几何。每次最多 32 次上传，尾部缩短只改变实例数。"""
    if not len(after):
        return
    if before is None or len(after)>len(before):
        yield 0,len(after)
        return
    changed = after.view(np.uint32) != before[:len(after)].view(np.uint32)
    # 区间带、蜡烛和状态条各占八个字。逐位压成一字节后仍能精确定位
    # 任意属性的变化，包括打包颜色、浮点负零与不同的 NaN 位模式。
    if changed.shape[1] == 8:
        dirty = np.packbits(changed) != 0
    else:
        dirty = np.any(changed, axis=1)
    run = np.flatnonzero(np.diff(dirty,prepend=False,append=False)).reshape(-1,2)
    if len(run)>32:
        yield int(run[0,0]),int(run[-1,1])
    else:
        yield from run.tolist()
