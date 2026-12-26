# -*- coding: utf-8 -*-
"""经宿主注册和授权的显式小端私有封装像素入口。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from re import fullmatch
from types import MappingProxyType

from ..device_access import DeviceAccess
from ..source import MedicalError
from .dataset import Dataset
from ._encapsulated import _parts

_USES = frozenset(("probe", "statistics", "geometry"))


@dataclass(frozen=True, slots=True)
class PixelLayout:
    """宿主验证过的封装帧布局。多片段仅在分帧偏移明确时可用。"""

    bits: int
    stored: int
    high: int
    signed: bool
    photometric: str
    planar: int | None = None
    multi_fragment: bool = False

    def __post_init__(self):
        if (not all(type(v) is int for v in (self.bits, self.stored, self.high))
                or self.bits not in (8,16,32) or not 0 < self.stored <= self.high+1 <= self.bits
                or type(self.signed) is not bool or type(self.multi_fragment) is not bool):
            raise MedicalError("dicom.pixel_format")
        if self.photometric in ("MONOCHROME1","MONOCHROME2") and self.planar is None:
            return
        if (self.photometric not in ("RGB","YBR_FULL","YBR_FULL_422") or self.signed
                or self.bits!=8 or self.stored!=8 or type(self.planar) is not int or self.planar not in (0,1)):
            raise MedicalError("dicom.pixel_format")


class PrivatePixelDecoder:
    """绑定一个数据集与会话。独立于私有字典，返回指定帧的规范小端字节。"""

    def __init__(self, doc, access, layout, *, frames, uses=None):
        if (not isinstance(access, DeviceAccess) or not isinstance(doc, Dataset)
                or not isinstance(layout, PixelLayout)):
            raise MedicalError("dicom.no_decoder")
        access.check_model("dicom.pixels")
        access.require("decode", "view")
        m = access.expected
        syntax = doc.syntax
        if (doc.source is not access.session.source or not m.decoder.strip() or syntax != m.syntax
                or len(syntax)>64 or not fullmatch(r"[012](?:\.(?:0|[1-9][0-9]*))+", syntax)
                or syntax.startswith("1.2.840.10008.")):
            raise MedicalError("dicom.syntax")
        n = doc.number(0x00280008, 1, integer=True)
        if not 0<n<=doc.source.limits.max_frames:
            raise MedicalError("dicom.frame")
        if not isinstance(frames,(range,list,tuple,set,frozenset)) or not 0<len(frames)<=n or any(
                type(i) is not int or not 0<=i<n for i in frames):
            raise MedicalError("dicom.frame")
        if uses is not None and not isinstance(uses,Mapping):
            raise MedicalError("dicom.frame")
        allowed = frozenset(frames)
        parts = {}
        for index, actions in ({} if uses is None else uses).items():
            if (type(index) is not int or index not in allowed or not isinstance(actions,(list,tuple,set,frozenset))
                    or not all(isinstance(action,str) and action in _USES for action in actions)):
                raise MedicalError("dicom.frame")
            access.require(*actions)
            parts[index] = tuple(sorted(set(actions)))
        self._access = access
        self._doc = doc
        self._layout = layout
        self._frames = allowed
        self._uses = MappingProxyType(parts)

    def _decode(self, doc, token, index, n, size, cancel):
        if doc is not self._doc or token != self._access.token or index not in self._frames:
            raise MedicalError("restricted")
        self._access.require("decode", "view")
        session = self._access.session
        if size>session.decoded_limit:
            raise MedicalError("limit")
        photo = doc.value(0x00280004)
        planar = doc.number(0x00280006,integer=True)
        fragments = _parts(doc, index, n, cancel)
        if not fragments or any(length<2 for _,length in fragments):
            raise MedicalError("dicom.fragment")
        if sum(x[1] for x in fragments)>doc.source.limits.decoded_bytes:
            raise MedicalError("limit")
        actual = PixelLayout(*(doc.number(0x00280100+i,integer=True) for i in range(3)),
                             bool(doc.number(0x00280103,integer=True)),photo,planar,
                             len(fragments)>1)
        if actual!=self._layout:
            raise MedicalError("dicom.pixel_format")
        data = session.read(dict(operation="decode", name=doc.name, index=index,
                                 fragments=fragments, size=size),cancel=cancel)
        if not isinstance(data,bytes) or len(data)!=size:
            raise MedicalError("dicom.decoder_size")
        return data, self._uses.get(index, ())

    def _metadata(self):
        self._access.session.check()
        m = self._access.expected
        v = self._access.identity
        return dict(plugin=m.plugin_id, plugin_version=m.version, decoder=m.decoder, mapping=m.mapping,
                    device=(v.namespace,v.model,v.firmware,v.edition))
