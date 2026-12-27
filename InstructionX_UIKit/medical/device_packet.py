# -*- coding: utf-8 -*-
"""由宿主明确指定的波形包记录布局。设备解包与授权由外部读取器处理。"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import re

import numpy as np

from ._device_read import check, request
from .models import Channel, DocumentRef, SignalBlock
from .source import MedicalError


@dataclass(frozen=True, slots=True)
class SampleField:
    """记录内的字节偏移、带端序的 NumPy 数值类型及可选质量位字段。"""

    channel: Channel
    offset: int
    dtype: str
    quality_offset: int | None = None
    quality_dtype: str = ""

    def __post_init__(self):
        if (not isinstance(self.channel,Channel) or type(self.offset) is not int or self.offset<0
                or not isinstance(self.dtype,str) or not re.fullmatch(r"[<>](?:[iu][1248]|f[48])", self.dtype)
                or not isinstance(self.quality_dtype,str) or (
                    self.quality_dtype!="" if self.quality_offset is None else
                    type(self.quality_offset) is not int or self.quality_offset<0
                    or not re.fullmatch(r"[<>]u[12]",self.quality_dtype))):
            raise MedicalError("vendor.sample")


@dataclass(frozen=True, slots=True)
class PacketLayout:
    """单段等间隔记录。异频通道、时钟跳变与分段数据由宿主拆成多次读取。"""

    stride: int
    fields: tuple
    rate: Fraction
    mapping: str

    def __post_init__(self):
        if (type(self.stride) is not int or self.stride<1 or not self.mapping
                or not isinstance(self.fields,(tuple,list)) or not self.fields
                or not all(isinstance(x,SampleField) for x in self.fields)
                or len({x.channel.key for x in self.fields})!=len(self.fields)):
            raise MedicalError("vendor.sample")
        try:
            rate = Fraction(str(self.rate))
        except (TypeError,ZeroDivisionError,ValueError):
            raise MedicalError("timebase") from None
        if not 0<rate<=1_000_000_000:
            raise MedicalError("timebase")
        spans = []
        for f in self.fields:
            spans.append((f.offset,f.offset+np.dtype(f.dtype).itemsize))
            if f.quality_offset is not None:
                spans.append((f.quality_offset,f.quality_offset+np.dtype(f.quality_dtype).itemsize))
        spans.sort()
        if spans[-1][1]>self.stride or any(x[1]>y[0] for x,y in zip(spans,spans[1:])):
            raise MedicalError("vendor.sample")
        object.__setattr__(self,"fields",tuple(self.fields))
        object.__setattr__(self,"rate",rate)


@dataclass(frozen=True, slots=True)
class DevicePacket:
    """波形、映射与源包记录之间的只读定位。"""

    ref: DocumentRef
    block: SignalBlock
    layout: PacketLayout

    def location(self, channel, sequence):
        """返回解包后样本在适配器本次输出中的半开字节范围。"""
        field = next((x for x in self.layout.fields if x.channel.key==channel),None)
        if not field or type(sequence) is not int or not self.block.first_seq<=sequence<self.block.end_seq:
            raise MedicalError("vendor.sample")
        start = (sequence-self.block.first_seq)*self.layout.stride+field.offset
        return start,start+np.dtype(field.dtype).itemsize


def read_signal_packet(access, ref, layout, *, count, first_seq, first_ns, segment="", cancel=None):
    """在分配前核对记录数和布局，保留原始数据、原序号、质量及校准。"""
    cancel = check(access,ref,"signals",cancel,"decode")
    if (not isinstance(layout,PacketLayout) or layout.mapping!=ref.mapping
            or type(count) is not int or count<1 or type(first_seq) is not int or first_seq<0
            or type(first_ns) is not int or not isinstance(segment,str)):
        raise MedicalError("vendor.sample")
    fields = layout.fields
    channels = tuple(f.channel for f in fields)
    if any(ch.scale is not None for ch in channels):
        access.require("probe")
    dtype = np.result_type(*(np.dtype(f.dtype) for f in fields))
    if any(np.dtype(f.dtype).kind in "ui" and dtype.kind=="f"
           and np.dtype(f.dtype).itemsize*8>np.finfo(dtype).nmant+1 for f in fields):
        raise MedicalError("vendor.precision")
    size = layout.stride*count
    if (len(fields)>access.session.source.limits.max_elements
            or max(size,count*len(fields)*(dtype.itemsize+2))>access.session.decoded_limit):
        raise MedicalError("limit")
    data = request(access,ref,cancel,"signals",count=count,first_seq=first_seq,first_ns=first_ns,
                   size=size,segment=segment)
    if not isinstance(data,bytes) or len(data)!=size:
        raise MedicalError("vendor.packet_size")

    def column(offset,kind):
        return np.ndarray((count,),dtype=kind,buffer=data,offset=offset,strides=(layout.stride,))

    raw = np.empty((count,len(fields)),dtype=dtype)
    quality = np.zeros(raw.shape,dtype=np.uint16)
    for i,f in enumerate(fields):
        cancel.check()
        raw[:,i] = column(f.offset,f.dtype)
        if f.quality_offset is not None:
            quality[:,i] = column(f.quality_offset,f.quality_dtype)
    block = SignalBlock(ref.token,channels,raw,layout.rate,first_seq,first_ns,quality,
                        segment=segment,revision=ref.revision)
    access.session.check()
    cancel.check()
    return DevicePacket(ref,block,layout)
