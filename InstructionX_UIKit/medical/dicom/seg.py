# -*- coding: utf-8 -*-
"""原生二值、分数和标签 SEG，逐帧校验位置并保留源图像关系。"""

from dataclasses import dataclass, field

import numpy as np

from ..documents import Geometry, Volume
from ..masks import Segment, Segmentation
from ..models import DocumentRef
from ..source import CancelToken, MedicalError
from .dataset import _NATIVE
from .images import _functional, frame_geometry

_SEG = "1.2.840.10008.5.1.4.1.1.66."


@dataclass(frozen=True, slots=True)
class SegFrame:
    """原文件帧号从一开始，排序后层号从零开始。"""

    number: int
    layer: int
    segment: int | None
    sources: tuple


@dataclass(frozen=True, slots=True)
class SegDocument:
    """成组的独立段或一个多标签体。没有可验证逐帧几何时拒绝生成。"""

    ref: DocumentRef
    masks: tuple[Segmentation, ...]
    frames: tuple[SegFrame, ...]
    reference: str
    original: object = field(default=None,repr=False,compare=False)

    def for_segment(self, number):
        """返回原始标签网格或指定段的独立掩膜，绝不折叠重叠二值段。"""
        for mask in self.masks:
            if any(s.number == number for s in mask.segments):
                return mask
        raise MedicalError("seg.segment")


def _sources(item):
    result = []
    for record in (item, *item.items(0x00089124)):
        for src in record.items(0x00082112):
            uid = src.value(0x00081155)
            frames = src.value(0x00081160)
            if not uid or not isinstance(uid, str):
                raise MedicalError("seg.reference")
            try:
                ids = () if frames is None else tuple(int(n) for n in
                                                     (frames if isinstance(frames, tuple) else (frames,)))
            except (TypeError, ValueError):
                raise MedicalError("seg.reference") from None
            if any(n <= 0 for n in ids):
                raise MedicalError("seg.reference")
            result.append((uid, ids))
    return tuple(result)


def _volume(doc, ref, images, rows, ordinal, channel, kind, segments, reference, maximum, fraction, cancel):
    rows.sort(key=lambda row: row[0])
    first = rows[0]
    a = first[2].copy()
    if any(not np.allclose(m[:, :3], a[:, :3], atol=1.e-5, rtol=0.) for _, _, m, _ in rows):
        raise MedicalError("seg.geometry")
    measures = _functional(doc, first[1], 0x00289110)
    dz = measures.number(0x00180088)
    if dz is not None and dz <= 0:
        raise MedicalError("seg.spacing")
    depth_unknown = len(rows) == 1 and dz is None
    if len(rows) > 1:
        normal = a[:3, 2].copy()
        shift = rows[1][2][:3, 3]-a[:3, 3]
        step = float(shift @ normal)
        if step < 1.e-6 or (dz is not None and abs(step-dz) > .001):
            raise MedicalError("seg.spacing")
        a[:3, 2] = shift
    elif dz is not None:
        a[:3, 2] *= dz
    records = []
    for k, (_, index, matrix, refs) in enumerate(rows):
        cancel.check()
        if not np.allclose(matrix[:3, 3], a[:3, 3]+k*a[:3, 2], atol=.001, rtol=0.):
            raise MedicalError("seg.irregular")
        records.append(SegFrame(index+1, k, channel, refs))
    data = images[[row[1] for row in rows]]
    info = dict(reference=reference, unknown_depth=depth_unknown, segmentation=kind,
                source_frames=tuple(r.sources for r in records))
    grid = Volume(DocumentRef(ref.token, ref.key, ref.revision, ref.parser, fields=(ordinal,)),
                  data, Geometry(a, "LPS", "mm", "DICOM SEG"), dimensions=info,
                  frame_keys=tuple(r.number for r in records))
    if channel is None:
        defined = np.zeros(65536, dtype=bool)
        defined[list(segments)] = True
        for slab in Segmentation._slabs(data):
            cancel.check()
            if not defined[slab].all():
                raise MedicalError("seg.undefined")
        table = tuple(segments.values())
        background = doc.number(0x00280120, None, integer=True)
    else:
        table, background = (segments[channel],), 0
    return Segmentation(grid, table, kind, maximum, fraction, background), records


def read_seg(document, token, *, revision=0, cancel=None):
    """读取已解析的未封装 DICOM SEG，支持规则的单层或多层二值、分数和标签子集。"""
    doc = document
    limits = doc.source.limits
    cancel = cancel or CancelToken(limits.timeout_ms)
    cancel.check()
    kind = {"BINARY": "binary", "FRACTIONAL": "fractional", "LABELMAP": "label"}.get(doc.value(0x00620001))
    uid = doc.value(0x00080018)
    reference = doc.value(0x00200052)
    storage = doc.value(0x00080016)
    if (not kind or not uid or doc.syntax not in _NATIVE or doc.value(0x00282110, "00") != "00"
            or storage != _SEG+("7" if kind == "label" else "4")):
        raise MedicalError("seg.type")
    if not reference or not isinstance(reference, str):
        raise MedicalError("seg.reference")
    ref = DocumentRef(token, uid, revision, "DICOM SEG")
    n = doc.number(0x00280008, integer=True)
    h = doc.number(0x00280010, integer=True)
    w = doc.number(0x00280011, integer=True)
    bits = doc.number(0x00280100, integer=True)
    choices = {"binary": (1,), "fractional": (8,), "label": (8, 16)}
    if (bits not in choices[kind] or doc.value(0x00280101) != bits or doc.value(0x00280102) != bits-1
            or doc.value(0x00280103) != 0 or doc.value(0x00280002) != 1
            or doc.value(0x00280004) != "MONOCHROME2"
            or kind == "label" and doc.value(0x00620013, "NO") != "NO"):
        raise MedicalError("seg.encoding")
    limits.product(n, h, w, itemsize=max(1, bits//8))
    if n > limits.max_frames:
        raise MedicalError("limit")
    maximum, fraction = 1, ""
    if kind == "fractional":
        maximum = doc.number(0x0062000E, integer=True)
        fraction = doc.value(0x00620010)
        if not maximum or maximum > 255 or fraction not in ("PROBABILITY", "OCCUPANCY"):
            raise MedicalError("seg.fraction")
    segments = {}
    for entry in doc.items(0x00620002):
        cancel.check()
        number = entry.number(0x00620004, integer=True)
        if number in segments or not number and kind != "label":
            raise MedicalError("seg.segment")
        lab = entry.value(0x0062000D, ())
        if not isinstance(lab, tuple):
            raise MedicalError("mask.color")
        segments[number] = Segment(number, entry.value(0x00620005), entry.value(0x00620008, ""),
                                   entry.value(0x00620021, ""), lab)
    if not segments:
        raise MedicalError("seg.segment")
    groups, shared = doc.items(0x52009230), doc.items(0x52009229)
    if len(groups) != n or len(shared) > 1:
        raise MedicalError("seg.geometry")
    shared_refs = _sources(shared[0]) if shared else ()
    rows = {}
    for index, group in enumerate(groups):
        cancel.check()
        channel = None
        if kind != "label":
            channel = _functional(doc, index, 0x0062000A).number(0x0062000B, integer=True)
            if channel not in segments:
                raise MedicalError("seg.segment")
        if n > 1 and not group.items(0x00209113) and not (shared and shared[0].items(0x00209113)):
            raise MedicalError("seg.geometry")
        for tag in (0x00209113, 0x00209116, 0x00289110):
            if shared and shared[0].items(tag) and group.items(tag):
                raise MedicalError("seg.geometry")
        plane = frame_geometry(doc, index)
        if not plane.calibrated or plane.space != "LPS":
            raise MedicalError("seg.geometry")
        mat = plane.affine
        rows.setdefault(channel, []).append((float(mat[:3, 3] @ mat[:3, 2]), index, mat,
                                              _sources(group) or shared_refs))
    payload = doc.elements.get(0x7FE00010)
    expected = (n*h*w*bits+7)//8
    if not payload or payload.fragments or payload.length != expected+expected%2:
        raise MedicalError("seg.length")
    data = doc.bytes(0x7FE00010, cancel=cancel)
    if bits == 1:
        images = np.unpackbits(np.frombuffer(data, np.uint8), bitorder="little", count=n*h*w)
    else:
        images = np.frombuffer(data, dtype="<u2" if bits == 16 else "u1", count=n*h*w)
    images = images.reshape(n, h, w)
    masks, records = [], []
    for ordinal, (channel, planes) in enumerate(rows.items()):
        mask, links = _volume(doc, ref, images, planes, ordinal, channel, kind, segments,
                              reference, maximum, fraction, cancel)
        masks.append(mask)
        records.extend(links)
    cancel.check()
    return SegDocument(ref, tuple(masks), tuple(sorted(records, key=lambda r: r.number)), reference, doc)
