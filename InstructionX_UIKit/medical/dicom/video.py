# -*- coding: utf-8 -*-
"""DICOM 单片 MP4 读取，检查传输语法、色彩标签和标定作用域。"""

from .._frame_track import FramePoint
from ..models import DocumentRef, frozen
from ..source import CancelToken, MedicalError
from ..video import VideoTrack, _index
from .cine import regions, timing
from .dataset import Dataset
from .manufacturing import _identity

_SYNTAX = "1.2.840.10008.1.2.4."
_PROFILES = {
    _SYNTAX+"102": ("H264",100,41),
    _SYNTAX+"104": ("H264",100,42),
    _SYNTAX+"107": ("H265",1,153),
}
_MODALITIES = {
    "1.2.840.10008.5.1.4.1.1.3.1": "US",
    "1.2.840.10008.5.1.4.1.1.77.1.1.1": "ES",
}


def _payload(doc, cancel):
    element = doc.elements.get(0x7FE00010)
    if (not element or element.vr != "OB" or len(element.fragments) != 2
            or element.fragments[0][1] or any(t in doc.elements for t in (0x7FE00001,0x7FE00002))):
        raise MedicalError("dicom.fragment")
    start,length = element.fragments[1]
    if not length or length % 2:
        raise MedicalError("dicom.fragment")
    data = doc.source.read(doc.name,offset=start,length=length,cancel=cancel)
    # 仅移除完整 MP4 末尾恰好多出的一字节 DICOM 填充，保留盒内末尾的零值。
    offset = 0
    for _ in range(doc.source.limits.max_elements):
        cancel.check()
        if offset+8 > len(data):
            break
        size = int.from_bytes(data[offset:offset+4],"big")
        if size == 1:
            size = int.from_bytes(data[offset+8:offset+16],"big")
        if size < 8 or offset+size > len(data):
            raise MedicalError("video.container")
        offset += size
    if offset == length-1 and data[-1] == 0:
        return data[:-1]
    if offset != length:
        raise MedicalError("video.container")
    return data


def open_dicom_video(doc: Dataset, token, *, revision=0, verified_geometry=False, cancel=None):
    """读取超声多帧或视频内镜的单片 MP4。可选确认仅放行超声区域几何。"""
    if not isinstance(doc,Dataset) or doc.syntax not in _PROFILES:
        raise MedicalError("dicom.no_decoder")
    limits = doc.source.limits
    cancel = cancel or CancelToken(limits.timeout_ms)
    cancel.check()
    storage = doc.value(0x00080016)
    if not isinstance(storage,str) or storage not in _MODALITIES:
        raise MedicalError("dicom.storage")
    modality = _MODALITIES[storage]
    _, key = _identity(doc, _MODALITIES, modality)
    count = doc.number(0x00280008,integer=True)
    width = doc.number(0x00280011,integer=True)
    height = doc.number(0x00280010,integer=True)
    if count is None or not 1 <= count <= limits.max_frames:
        raise MedicalError("dicom.frame")
    limits.product(width,height,itemsize=8)
    tags = (0x00280002,0x00280006,0x00280100,0x00280101,0x00280102,0x00280103)
    if (tuple(doc.number(t,integer=True) for t in tags) != (3,0,8,8,7,0)
            or doc.value(0x00280004) != "YBR_PARTIAL_420" or 0x00280034 in doc.elements
            or height%2 or width%2 or doc.value(0x00282110,"01") != "01"):
        raise MedicalError("video.color")
    description, pts, durations, raw = _index(_payload(doc,cancel),limits,cancel)
    codec, w, h, profile, level = description
    if (codec,profile,level) != _PROFILES[doc.syntax]:
        raise MedicalError("video.codec")
    if (width,height,count) != (w,h,len(pts)):
        raise MedicalError("video.dimensions")
    times = timing(doc,count)
    if times:
        origin = times[0][0]
        # 对整数微秒量化让出一微秒。超过误差时禁止拼接两条矛盾的时钟。
        if any(abs(stamp-origin-shown) > 1000 for (stamp,_),shown in zip(times,pts)):
            raise MedicalError("video.timebase")
    elif 0x00280009 in doc.elements and count > 1:
        raise MedicalError("video.timebase")
    else:
        origin = 0
    zones = regions(doc,w,h) if modality == "US" else ()
    if (type(verified_geometry) is not bool
            or verified_geometry and not any(z["mm"] for z in zones)):
        raise MedicalError("video.geometry")
    metadata = frozen(dict(storage=storage, transfer=doc.syntax, modality=modality, regions=zones,
                           original_photometric="YBR_PARTIAL_420", series=doc.value(0x0020000E,""),
                           reference=doc.value(0x00200052,""), time_source="DICOM+MP4" if times else "MP4",
                           verified_uses=("geometry",) if verified_geometry else ()))
    points = tuple(FramePoint(DocumentRef(token,key,revision,"DICOM",fields=(i+1,)),i+1,
                              origin+pts[i],durations[i]) for i in range(count))
    cancel.check()
    return VideoTrack(*description,points,raw,pts,metadata,limits.timeout_ms)
