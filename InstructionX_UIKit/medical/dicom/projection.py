# -*- coding: utf-8 -*-
"""投照影像的显示用途、患者平面标定和探测器间距。"""

from dataclasses import dataclass
from math import isfinite

from ..source import MedicalError

_BASE = "1.2.840.10008.5.1.4.1.1.1"
_TYPES = {_BASE: "cr", _BASE+".1": "dx", _BASE+".3": "intraoral",
          _BASE+".1.1": "dx", _BASE+".3.1": "intraoral"}
# 三维重建对象也可能声明 DX。已知三维存储类不得套用投照片的二维标尺限制。
_CRANIOFACIAL = "1.2.840.10008.5.1.4.1.1.13.1.2"
_PROCESSING = {_BASE+".1.1", _BASE+".3.1"}


def _spacing(doc, tag):
    v = doc.value(tag)
    if v is None:
        return None
    try:
        if isinstance(v, tuple) and len(v) == 2:
            pair = tuple(map(float, v))
            if all(isfinite(x) and x > 0 for x in pair):
                return pair
    except (ValueError, TypeError):
        pass
    raise MedicalError("projection.spacing")


@dataclass(frozen=True, slots=True)
class Projection:
    """候选像素间距按行、列排列。单独具备探测器间距不会获得患者平面标定。"""

    kind: str
    intent: str
    patient: tuple | None
    detector: tuple | None
    calibration: str
    side: str
    orientation: tuple
    view: str

    @property
    def displayable(self):
        """处理用途图像必须先由宿主提供已验证的显示变换。"""
        return self.intent == "FOR PRESENTATION"


def projection_info(doc, *, kind=None):
    """保留 CR、DX、口内片及宿主确认的全景片元数据。资料不足不启用患者毫米标尺。"""
    storage = doc.value(0x00080016)
    if storage == _CRANIOFACIAL:
        if kind is not None:
            raise MedicalError("projection.type")
        return None
    group = _TYPES.get(storage)
    modality = doc.value(0x00080060, "")
    if not group:
        if modality in ("CR", "DX", "IO", "PX"):
            group = {"CR": "cr", "DX": "dx", "IO": "intraoral", "PX": "panoramic"}[modality]
        else:
            if kind is not None:
                raise MedicalError("projection.type")
            return None
    if kind is not None:
        if kind not in ("cr", "dx", "panoramic", "intraoral"):
            raise MedicalError("projection.type")
        group = kind
    elif modality == "PX":
        group = "panoramic"
    default = "FOR PROCESSING" if storage in _PROCESSING else "FOR PRESENTATION"
    intent = doc.value(0x00080068, default)
    if intent not in ("FOR PRESENTATION", "FOR PROCESSING") or (
            storage in _TYPES and storage != _BASE and intent != default):
        raise MedicalError("projection.intent")
    detector = _spacing(doc, 0x00181164) or _spacing(doc, 0x00182010)
    spacing = _spacing(doc, 0x00280030)
    method = doc.value(0x00280A02, "")
    patient = spacing if method in ("GEOMETRY", "FIDUCIAL") and intent == "FOR PRESENTATION" else None
    orientation = doc.value(0x00200020, ())
    return Projection(group, intent, patient, detector, method, doc.value(0x00200062, ""),
                      orientation if isinstance(orientation, tuple) else (orientation,),
                      doc.value(0x00185101, ""))


def read_projection(doc, token, *, kind=None, revision=0, cancel=None, codecs=None):
    """读取可显示的单帧投照。宿主可声明片种，不能因此更改显示用途或解锁标定。"""
    from .images import read_dicom_frame
    if doc.number(0x00280008, 1, integer=True) != 1:
        raise MedicalError("projection.frames")
    info = projection_info(doc, kind=kind)
    if info is None or doc.value(0x00080016) not in _TYPES:
        raise MedicalError("projection.type")
    return read_dicom_frame(doc, token, revision=revision, cancel=cancel, codecs=codecs, projection_kind=kind)
