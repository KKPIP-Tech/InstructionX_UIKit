# -*- coding: utf-8 -*-
"""授权读取器提供的原始采集摘要和预览。此处不解释原始信号或投影。"""

from __future__ import annotations

from dataclasses import dataclass

from ._device_read import check, request
from .documents import FrameRef
from .models import DocumentRef
from .source import MedicalError
from .vendor import VendorDocument


@dataclass(frozen=True, slots=True)
class AcquisitionInspection:
    """仅有查看用途。没有授权时不保存任何厂商文档或图像。"""

    ref: DocumentRef
    kind: str
    summary: VendorDocument | None = None
    preview: FrameRef | None = None
    issue: str = ""

    def __post_init__(self):
        if (not isinstance(self.ref,DocumentRef) or not isinstance(self.kind,str) or not self.kind.strip()
                or self.issue not in ("","restricted","unsupported","unsupported_version","unverified","backend")
                or self.summary is None and (self.preview is not None or not self.issue)
                or self.summary is not None and (not isinstance(self.summary,VendorDocument)
                                                  or self.summary.ref!=self.ref)
                or self.preview is not None and (not isinstance(self.preview,FrameRef)
                                                  or self.preview.ref!=self.ref
                                                  or self.preview.geometry.calibrated
                                                  or any(self.preview.allows(op) for op in (
                                                      "probe","geometry","statistics")))):
            raise MedicalError("vendor.inspection")

    @classmethod
    def restricted(cls, ref, kind, *, reason="restricted"):
        """无读取器或无授权时，仅记录来源键、分区类型及限制码。"""
        return cls(ref,kind,issue=reason)


def inspect_acquisition(access, ref, kind, *, fields, preview=False, cancel=None):
    """仅请求明确获准的结构字段和可选浏览帧。不提供原始采集到空间体的转换。"""
    if access is None:
        return AcquisitionInspection.restricted(ref,kind)
    if not isinstance(kind,str) or not kind.strip() or len(kind)>256 or type(preview) is not bool:
        raise MedicalError("vendor.inspection")
    cancel = check(access,ref,"acquisition",cancel)
    if access.expected.syntax!=kind:
        raise MedicalError("unsupported_version")
    if issue:=access.reason("summary"):
        return AcquisitionInspection.restricted(ref,kind,reason=issue)
    session = access.session
    if (not isinstance(fields,(list,tuple)) or len(fields)>min(1_000_000,session.source.limits.max_elements)
            or not all(isinstance(k,str) and k and len(k)<=1024 for k in fields)
            or len(set(fields))!=len(fields)):
        raise MedicalError("vendor.fields")
    keys = tuple(fields)
    issue = access.reason("preview") if preview else ""
    allowed = preview and not issue
    result = request(access,ref,cancel,"summary",kind=kind,fields=keys,preview=allowed)
    if not isinstance(result,tuple) or len(result)!=2:
        raise MedicalError("vendor.inspection")
    doc, image = result
    if (not isinstance(doc,VendorDocument) or doc.ref!=ref or doc.identity!=access.identity
            or doc.revision!=access.expected.mapping or tuple(row.key for row in doc.rows)!=keys
            or not allowed and image is not None):
        raise MedicalError("vendor.reference")
    remaining = session.decoded_limit
    for row in doc.rows:
        cancel.check()
        if row.span and row.span[1]>session.source.size():
            raise MedicalError("vendor.reference")
        remaining -= sum(len(v.encode("utf8")) for v in (row.key,row.name,row.raw,row.unit,
                         row.target,row.value,row.output_unit,row.formula))
        if remaining<0:
            raise MedicalError("limit")
    frame = None
    if image is not None:
        if not isinstance(image,FrameRef) or image.ref!=ref:
            raise MedicalError("vendor.reference")
        if image.pixels.nbytes+(image.valid.nbytes if image.valid is not None else 0)>remaining:
            raise MedicalError("limit")
        frame = FrameRef(ref, image.pixels, bits=image.bits, photometric=image.photometric,
                         window=image.window,valid=image.valid,
                         dimensions=dict(quantitative=False,preview=True,acquisition=kind))
    elif allowed:
        issue = "unsupported"
    session.check()
    cancel.check()
    return AcquisitionInspection(ref,kind,doc,frame,issue)
