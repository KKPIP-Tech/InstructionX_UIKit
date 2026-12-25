# -*- coding: utf-8 -*-
"""封装 STL / OBJ 的外层实例、原始载荷身份与独立几何。"""

from dataclasses import dataclass, replace
from hashlib import sha256
from re import fullmatch
from struct import unpack_from

from .dataset import Dataset
from ..documents import Mesh
from ..mesh_io import read_mesh
from ..models import DocumentRef
from ..source import CancelToken, MedicalError, SourceSet


_BASE = "1.2.840.10008.5.1.4.1.1."
_FORMATS = {_BASE+"104.3": "stl", _BASE+"104.4": "obj"}


def _uid(value):
    return (isinstance(value, str) and len(value)<=64 and
            fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*))+",value))


def _identity(doc, allowed, modality):
    if not isinstance(doc, Dataset) or doc.value(0x00080060) != modality:
        raise MedicalError("dicom.modality")
    storage, uid = doc.value(0x00080016), doc.value(0x00080018)
    if not _uid(storage) or storage not in allowed:
        raise MedicalError("dicom.storage")
    if (not _uid(uid) or 0x00020002 in doc.elements and doc.value(0x00020002)!=storage
            or 0x00020003 in doc.elements and doc.value(0x00020003)!=uid):
        raise MedicalError("dicom.identity")
    return storage,uid


@dataclass(frozen=True, slots=True, eq=False)
class EncapsulatedModel:
    """保留只读原文件和几何，限制原因不自动解除。"""

    document: Dataset
    mesh: Mesh
    storage: str
    instance: str
    frame_uid: str
    mime: str
    units: tuple
    length: int
    digest: str
    restrictions: tuple

    def payload(self, *, cancel=None):
        """显式取回未加 DICOM 偶数填充的原始载荷，并重新核对摘要。"""
        data = self.document.bytes(0x00420011,cancel=cancel)[:self.length]
        if sha256(data).hexdigest()!=self.digest:
            raise MedicalError("model.changed")
        return data


def read_encapsulated_model(document, token, *, revision=0, partition="", expected_unit=None,
                            expected_instance=None, expected_sha256=None, cancel=None):
    """读取 M3D。外部标定或清单与内层证据冲突时只提供独立几何。"""
    storage, uid = _identity(document,_FORMATS,"M3D")
    cancel = cancel or CancelToken(document.source.limits.timeout_ms)
    cancel.check()
    kind = _FORMATS[storage]
    mime = document.value(0x00420012)
    if mime != "model/"+kind:
        raise MedicalError("model.mime")
    e = document.elements.get(0x00420011)
    if not e or e.vr != "OB" or not e.length or e.length>document.source.limits.decoded_bytes:
        raise MedicalError("model.payload")
    raw = document.bytes(0x00420011,cancel=cancel)
    n = document.value(0x00420015)
    if n is None:
        n = len(raw)-int(kind=="obj" and raw.endswith(b"\0"))
    if type(n) is not int or n<1 or len(raw) != n+(n%2) or n%2 and raw[-1]!=0:
        raise MedicalError("model.length")
    raw = raw[:n]
    if kind=="stl" and (n<134 or n!=84+50*unpack_from("<I",raw,80)[0]):
        raise MedicalError("model.binary_stl")
    if kind=="obj" and (not raw.isascii() or b"\0" in raw):
        raise MedicalError("model.ascii_obj")
    digest = sha256(raw).hexdigest()
    if (expected_instance is not None and uid!=expected_instance
            or expected_sha256 is not None and digest!=expected_sha256):
        raise MedicalError("model.identity")
    restrictions = []
    frame = document.value(0x00200052,"")
    if not _uid(frame):
        restrictions.append("model.frame")
        frame = ""
    items = document.items(0x004008EA)
    units = tuple((s.value(0x00080102,""),s.value(0x00080100,"")) for s in items)
    if len(units)!=1 or units[0][0]!="UCUM" or units[0][1]!="mm":
        restrictions.append("model.unit")
    if expected_unit is not None and units != (("UCUM",expected_unit),):
        restrictions.append("model.unit_conflict")
    calibration = "" if restrictions else "DICOM/UCUM"
    source = SourceSet({"data":raw},limits=document.source.limits)
    mesh = read_mesh(source,token,format=kind,key=uid,revision=revision,partition=partition or uid,
                     space=frame,unit="mm" if calibration else "",calibration=calibration,cancel=cancel)
    if mesh.faces is None:
        raise MedicalError("model.facets")
    if mesh.materials.get("libraries"):
        restrictions.append("model.external_material")
    ref = DocumentRef(token,uid,revision,"DICOM/"+kind.upper(),fields=(storage,frame,digest,units,calibration))
    return EncapsulatedModel(document,replace(mesh,ref=ref),storage,uid,frame,mime,units,n,
                             digest,tuple(restrictions))
