# -*- coding: utf-8 -*-
"""QRhi 标量纹理与独立色表。每个数据源一份原值和掩码，上传时按砖块比较。"""

import numpy as np
from PySide6.QtCore import QPoint, QSize
from PySide6.QtGui import (
    QRhi, QRhiSampler as Sampler, QRhiShaderResourceBinding as Binding, QRhiTexture as Texture,
    QRhiTextureSubresourceUploadDescription as Upload, QRhiTextureUploadEntry as Entry,
    QRhiTextureUploadDescription as Description,
)

from .device import _buffer, _release


def _sampler(device, linear):
    kind = Sampler.Filter.Linear if linear else Sampler.Filter.Nearest
    clamp = Sampler.AddressMode.ClampToEdge
    result = device.newSampler(kind, kind, Sampler.Filter.None_, clamp, clamp, clamp)
    if not result.create():
        raise RuntimeError("设备不能创建三维采样器")
    return result


def _texture(device, fmt, shape):
    if len(shape) == 3:
        if not device.isFeatureSupported(QRhi.Feature.ThreeDimensionalTextures):
            raise RuntimeError("当前图形设备不支持体纹理")
        texture = device.newTexture(fmt, *map(int, shape[::-1]), 1, Texture.Flag.ThreeDimensional)
    else:
        texture = device.newTexture(fmt, QSize(*map(int, shape[::-1])))
    if not texture.create():
        raise RuntimeError(f"不能创建纹理 {fmt.name} {tuple(shape)}")
    return texture


def _boxes(changed):
    """按同一深度层内的相邻矩形合批，保留真实上传字节数。"""
    for z, y, x in sorted(changed):
        if (z,y,x) not in changed:
            continue
        end_x = x+1
        while (z,y,end_x) in changed:
            end_x += 1
        end_y = y+1
        while all((z,end_y,u) in changed for u in range(x,end_x)):
            end_y += 1
        changed.difference_update((z,v,u) for v in range(y,end_y) for u in range(x,end_x))
        yield z, y, x, end_y, end_x


def _regions(old, new, brick=32, dirty=None):
    if old is None or old.shape != new.shape or old.dtype != new.dtype:
        yield 0, 0, 0, new
        return
    if old is new:
        return
    depth, height, width = new.shape
    if dirty is None:
        from itertools import product
        dirty = product(*(range((s+brick-1)//brick) for s in (depth,height,width)))
    changed = set()
    for z, y, x in dirty:
        k, j, i = z*brick, y*brick, x*brick
        span = np.s_[k:k+brick, j:j+brick, i:i+brick]
        if not np.array_equal(old[span], new[span]):
            changed.add((z,y,x))
    for z, y, x, stop_y, stop_x in _boxes(changed):
        k, j, i = z*brick, y*brick, x*brick
        yield k, j, i, new[k:k+brick, j:stop_y*brick, i:stop_x*brick]


def _copy(update, texture, entries):
    if entries:
        desc = Description()
        desc.setEntries(entries)
        update.uploadTexture(texture, desc)


def _upload(update, texture, old, new, stats, label, dirty=None):
    entries = []
    for z, y, x, block in _regions(old, new, dirty=dirty):
        stats[label+"Bytes"] += block.nbytes
        stats["last"+label.title()+"Bytes"] += block.nbytes
        stats["textureRegions"] += 1
        for offset, row in enumerate(block):
            upload = Upload(row.tobytes())
            upload.setDestinationTopLeft(QPoint(x, y))
            upload.setSourceSize(QSize(row.shape[1], row.shape[0]))
            entries.append(Entry(z+offset, 0, upload))
            if len(entries) == 128:
                _copy(update, texture, entries)
                entries.clear()
    _copy(update, texture, entries)


def _data(volume):
    src = volume.values
    if src.dtype == np.uint16:
        color, gain, buffer = Texture.Format.R16, 65535., src
    elif src.dtype == np.uint8:
        color, gain, buffer = Texture.Format.R8, 255., src
    elif src.dtype == np.float16:
        color, gain, buffer = Texture.Format.R16F, 1., src
    else:
        color, gain, buffer = Texture.Format.R32F, 1., src.astype(np.float32, copy=False)
        if not np.isfinite(buffer if volume.full else buffer[volume.valid]).all():
            raise ValueError("体数据数值超出设备单精度表示范围")
    if volume.full:
        return color, gain, buffer, np.full((1,1,1), 255, np.uint8)
    return color, gain, np.where(volume.valid, buffer, 0), volume.valid.astype(np.uint8)*255


class GpuVolume:
    def __init__(self):
        self.volume = self.tex = self.mask = self.signature = None
        self.buffer = self.bits = None
        self.gain = 1.
        self.allocated = 0

    def clear(self):
        _release(self.tex)
        _release(self.mask)
        self.__init__()

    def upload(self, device, update, volume, stats):
        if self.volume is volume:
            return
        fmt, gain, src, mask = _data(volume)
        signature = fmt, src.shape, mask.shape
        if self.signature != signature:
            self.clear()
            self.tex = _texture(device, fmt, src.shape)
            self.mask = _texture(device, Texture.Format.R8, mask.shape)
            self.signature = signature
        # 对照真实驻留帧。GUI 连收多批、设备恢复或格式变更都可能使修订基线失效。
        dirty = volume.dirty(self.volume, 32)
        _upload(update, self.tex, self.buffer, src, stats, "volume", dirty)
        _upload(update, self.mask, self.bits, mask, stats, "mask", None if volume.full else dirty)
        self.buffer, self.bits, self.gain = src, mask, gain
        self.volume = volume
        self.allocated = src.nbytes + mask.nbytes


def _table(scale):
    lo, hi = scale.domain
    a = np.linspace(lo, hi, 1024)
    if scale.mode == "log":
        a = np.geomspace(lo, hi, 1024)
    values = np.r_[np.nextafter(lo, -np.inf), a, np.nextafter(hi, np.inf), 0.]
    return scale.rgba(values, np.ones(len(values), bool))


class SliceMaterial:
    def __init__(self):
        self.uniform = self.bindings = self.signature = self.lut = None
        self.table = self.linear = self.nearest = None

    def clear(self):
        for obj in (self.bindings, self.uniform, self.table, self.linear, self.nearest):
            _release(obj)
        self.__init__()

    def prepare(self, r, update, texture, section, stats):
        if self.uniform is None:
            self.uniform = _buffer(r.device, 112, uniform=True)
            self.linear = _sampler(r.device, True)
            self.nearest = _sampler(r.device, False)
            self.table = _texture(r.device, Texture.Format.RGBA8, (1, 1027))
        signature = texture.tex, texture.mask
        if self.signature != signature:
            _release(self.bindings)
            self.bindings = r.device.newShaderResourceBindings()
            stage = Binding.StageFlag.FragmentStage
            both = Binding.StageFlag.VertexStage | stage
            self.bindings.setBindings([
                Binding.uniformBuffer(0, both, r.uniform),
                Binding.uniformBuffer(1, both, self.uniform),
                Binding.sampledTexture(2, stage, texture.tex, self.linear),
                Binding.sampledTexture(3, stage, texture.mask, self.linear),
                Binding.sampledTexture(4, stage, self.table, self.nearest)])
            if not self.bindings.create():
                raise RuntimeError("体纹理绑定失败")
            self.signature = signature
        volume, scale = section.volume, section.scale
        ijk = np.eye(4)
        ijk[:3, :3] = volume.inverse
        ijk[:3, 3] = volume.index(r.origin)
        params = np.r_[ijk.T.ravel(), volume.size, texture.gain,
                       scale.domain, scale.opacity, float(scale.mode == "log"),
                       float(section.method == "nearest"), float(not volume.full), 0., 0.]
        update.updateDynamicBuffer(self.uniform, 0, params.astype(np.float32).tobytes())
        lut = _table(scale)
        if self.lut is None or not np.array_equal(lut, self.lut):
            _copy(update, self.table, [Entry(0, 0, Upload(lut.tobytes()))])
            stats["tableBytes"] += lut.nbytes
            self.lut = lut
        return self.bindings
