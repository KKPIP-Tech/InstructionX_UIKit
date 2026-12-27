# -*- coding: utf-8 -*-
"""按帧解码原生灰阶、源位域和空间几何。不依赖文件后缀、实例号或层厚排序。"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

import numpy as np

from ..documents import FrameRef, Geometry, Volume
from ..models import DocumentRef
from ..source import CancelToken, MedicalError
from .dataset import Dataset, _NATIVE, is_dicom, read_dicom
from ._encapsulated import JPEG2000, RLE, decode
from .private_decoder import PrivatePixelDecoder
from .cine import regions, timing
from .projection import projection_info


def _vector(data, tag, length):
    fields = data.value(tag)
    if fields is None:
        return None
    try:
        a = np.asarray(fields, dtype=float)
    except (TypeError, ValueError):
        raise MedicalError("dicom.geometry") from None
    if a.shape != (length,) or not np.isfinite(a).all():
        raise MedicalError("dicom.geometry")
    return a


def _functional(doc, index, tag):
    for key, n in ((0x52009230, index), (0x52009229, 0)):
        groups = doc.items(key)
        if not groups:
            continue
        if n >= len(groups):
            raise MedicalError("dicom.functional_group")
        items = groups[n].items(tag)
        if items:
            if len(items) != 1:
                raise MedicalError("dicom.functional_group")
            return items[0]
    return doc


def frame_geometry(doc: Dataset, index=0):
    """以零基列、行中心映射到 LPS。缺少方向时只保留局部标尺。"""
    projection = projection_info(doc)
    if 0x00186011 in doc.elements or projection and not projection.patient:
        return Geometry()
    spacing = _vector(_functional(doc, index, 0x00289110), 0x00280030, 2)
    direction = _vector(_functional(doc, index, 0x00209116), 0x00200037, 6)
    position = _vector(_functional(doc, index, 0x00209113), 0x00200032, 3)
    if spacing is None or min(spacing) <= 0:
        return Geometry()
    local = np.eye(4)
    local[0, 0], local[1, 1] = spacing[::-1]
    if direction is None or position is None:
        return Geometry(local, "frame", "mm", "0028,0030")
    x, y = direction[:3], direction[3:]
    if not np.allclose([np.linalg.norm(x), np.linalg.norm(y), x @ y], [1, 1, 0], atol=1.e-5):
        raise MedicalError("dicom.orientation")
    local[:3, 0] = x*spacing[1]
    local[:3, 1] = y*spacing[0]
    local[:3, 2] = np.cross(x, y)
    local[:3, 3] = position
    return Geometry(local, "LPS", "mm", "0028,0030;0020,0032;0020,0037")


def _first_float(doc, tag):
    value = doc.value(tag)
    if value is None:
        return None
    try:
        out = float(value[0] if isinstance(value, tuple) else value)
        if isfinite(out):
            return out
    except (TypeError, ValueError):
        pass
    raise MedicalError("dicom.number")


def _stored(array, allocated, bits, high, signed):
    if not (0 < bits <= allocated and bits-1 <= high < allocated):
        raise MedicalError("dicom.bits")
    if bits == allocated:
        return array.view(f"<i{allocated//8}") if signed else array
    reduced = (array >> (high-bits+1)) & ((1 << bits)-1)
    if signed:
        half = 1 << (bits-1)
        return ((reduced.astype(np.int64) ^ half) - half).astype(f"<i{allocated//8}")
    return reduced


def _rgb(planes):
    """YBR_FULL 到全量程 RGB。采样已按像素展开。"""
    y, cb, cr = np.moveaxis(planes.astype(np.float32), -1, 0)
    cb -= 128.
    cr -= 128.
    rgb = np.stack((y+1.402*cr, y-.344136*cb-.714136*cr, y+1.772*cb), axis=-1)
    return np.clip(np.rint(rgb), 0, 255).astype(np.uint8)


def _color(blob, h, w, planar, photo):
    a = np.frombuffer(blob, np.uint8)
    if photo == "YBR_FULL_422":
        pairs = a.reshape(h, w//2, 4)
        pixels = np.empty((h, w, 3), np.uint8)
        pixels[:, :, 0] = pairs[..., :2].reshape(h, w)
        pixels[:, 0::2, 1:] = pixels[:, 1::2, 1:] = pairs[..., 2:]
        return _rgb(pixels)
    pixels = a.reshape(3, h, w).transpose(1, 2, 0) if planar else a.reshape(h, w, 3)
    return pixels if photo == "RGB" else _rgb(pixels)


def _unverified(doc):
    code = doc.value(0x00282110, "00")
    if code not in ("00", "01"):
        raise MedicalError("dicom.lossy_flag")
    return code == "01" or doc.syntax in {
        "1.2.840.10008.1.2.4."+uid for uid in ("50", "51", "81", "91", "93", "203")}


def read_dicom_frame(doc: Dataset, token, *, index=0, revision=0, cancel=None, codecs=None, projection_kind=None):
    """按实际字节范围加载一帧，校准和原始像素保持分离。"""
    cancel = cancel or CancelToken(doc.source.limits.timeout_ms)
    cancel.check()
    projection = projection_info(doc, kind=projection_kind)
    if projection is not None and not projection.displayable:
        raise MedicalError("projection.processing")
    n = doc.number(0x00280008, 1, integer=True)
    if type(index) is not int or not 0 <= index < n or n > doc.source.limits.max_frames:
        raise MedicalError("dicom.frame")
    h, w = (doc.number(key, integer=True) for key in (0x00280010, 0x00280011))
    bits, stored, high, signed = (doc.number(0x00280100+i, integer=True) for i in range(4))
    samples = doc.number(0x00280002, integer=True)
    photo = doc.value(0x00280004)
    color = samples == 3 and photo in ("RGB", "YBR_FULL", "YBR_FULL_422")
    if doc.syntax in JPEG2000:
        color = samples == 3 and photo in ("RGB", "YBR_RCT", "YBR_ICT")
    planar = doc.number(0x00280006, integer=True) if color else None
    if (not h or not w or bits not in (8, 16, 32) or signed not in (0, 1) or stored is None or high is None
            or not 0 < stored <= bits or not stored-1 <= high < bits):
        raise MedicalError("dicom.pixel_format")
    if color:
        if (planar not in (0, 1) or (bits, stored, signed) != (8, 8, 0)
                or photo == "YBR_FULL_422" and (planar or w % 2 and doc.syntax in _NATIVE)
                or any(t in doc.elements for t in (0x00280120, 0x00280121, 0x00281052, 0x00281053))):
            raise MedicalError("dicom.color")
    elif samples != 1 or photo not in ("MONOCHROME1", "MONOCHROME2"):
        raise MedicalError("dicom.pixel_format")
    size = doc.source.limits.product(h, w, itemsize=bits//8*samples)
    if photo == "YBR_FULL_422" and doc.syntax in _NATIVE:
        size = h*w*2
    e = doc.elements.get(0x7FE00010)
    if not e:
        raise MedicalError("dicom.pixels")
    codec, verified = None, ()
    if doc.syntax in _NATIVE:
        if e.fragments or e.length != size*n+(size*n)%2:
            raise MedicalError("truncated" if e.length < size*n else "dicom.length")
        blob = doc.source.read(doc.name, offset=e.offset+index*size, length=size, cancel=cancel)
    else:
        if codecs is not None and doc.syntax in codecs:
            codec = codecs[doc.syntax]
            if isinstance(codec, PrivatePixelDecoder):
                blob, verified = codec._decode(doc, token, index, n, size, cancel)
            elif callable(codec):
                blob = codec(doc, index, cancel)
            else:
                raise MedicalError("dicom.no_decoder")
        else:
            blob = decode(doc, index, n, h, w, bits, samples, cancel)
        if not isinstance(blob, bytes) or len(blob) != size:
            raise MedicalError("dicom.decoder_size")
    if color:
        coding = photo if doc.syntax in _NATIVE or doc.syntax == RLE else "RGB"
        if coding == "YBR_FULL_422" and doc.syntax == RLE:
            raise MedicalError("dicom.color")
        pixels = _color(blob, h, w, planar if doc.syntax in _NATIVE else 0, coding)
    else:
        a = np.frombuffer(blob, dtype=f"<u{bits//8}").reshape(h, w)
        pixels = _stored(a, bits, stored, high, signed)
    valid = None
    if 0x00280120 in doc.elements:
        first = doc.value(0x00280120, vr="SS" if signed else "US")
        last = doc.value(0x00280121, first, vr="SS" if signed else "US")
        valid = (pixels < min(first, last)) | (pixels > max(first, last))
    scale = _functional(doc, index, 0x00289145)
    slope, intercept = scale.number(0x00281053), scale.number(0x00281052)
    if (slope is None) != (intercept is None) or slope == 0:
        raise MedicalError("dicom.rescale")
    unit = scale.value(0x00281054, "") if slope is not None else ""
    storage = doc.value(0x00080016, "")
    if (not unit and slope is not None and storage == "1.2.840.10008.5.1.4.1.1.2"
            and doc.value(0x00080060) == "CT" and doc.value(0x00189361, "NO") == "NO"):
        kind = doc.value(0x00080008, ())
        if isinstance(kind, tuple) and len(kind) >= 3 and kind[0] == "ORIGINAL" and kind[2] == "AXIAL":
            unit = "HU"
    transform = _functional(doc, index, 0x00289132)
    center, width = (_first_float(transform, tag) for tag in (0x00281050, 0x00281051))
    window = (center, width) if None not in (center, width) and width > 0 else None
    instance = doc.value(0x00080018)
    if not instance:
        raise MedicalError("dicom.instance")
    metadata = codec._metadata() if isinstance(codec,PrivatePixelDecoder) else {}
    ref = DocumentRef(token, instance, revision, "DICOM", mapping=metadata.get("mapping",""),
                      fields=(index+1,))
    lossy = _unverified(doc)
    times = timing(doc, n)
    timestamp, duration = times[index] if times else (None, None)
    dims = dict(storage=storage, transfer=doc.syntax, lossy=lossy, quantitative=not lossy,
                duration_ns=duration, regions=regions(doc, w, h),
                original_photometric=photo, frame=index+1, frames=n, modality=doc.value(0x00080060, ""),
                reference=doc.value(0x00200052, ""), series=doc.value(0x0020000E, ""),
                study=doc.value(0x0020000D, ""),
                voi=transform.value(0x00281056, "LINEAR"))
    if codec is not None:
        dims.update(metadata, quantitative=not lossy and len(verified)==3, verified_uses=verified)
    cancel.check()
    geo = frame_geometry(doc, index)
    if projection:
        dims.update(projection=projection.kind, intent=projection.intent, detector_spacing=projection.detector,
                    patient_spacing=projection.patient, projection_calibration=projection.calibration,
                    side=projection.side, orientation=projection.orientation, view=projection.view)
        if lossy or not projection.patient or codec is not None and "geometry" not in verified:
            geo = Geometry()
        elif geo.calibrated:
            geo = Geometry(geo.affine, geo.space, geo.unit, geo.calibration+";"+projection.calibration)
    return FrameRef(ref, pixels, geo, dims, stored, "RGB" if color else photo, slope or 1.,
                    intercept or 0., unit, timestamp_ns=timestamp, valid=valid, window=window)


@dataclass(frozen=True, slots=True)
class DicomSeries:
    """几何一致的候选组。非规则位置仍允许逐帧浏览。"""

    key: tuple
    datasets: tuple
    distances: tuple
    reasons: tuple

    def volume(self, token, *, cancel=None, codecs=None):
        """只对可信的规则层序生成体数据，使用真实层间平移向量。"""
        if self.reasons or len(self.datasets) < 2:
            raise MedicalError("dicom.irregular")
        head = self.datasets[0]
        limits = head.source.limits
        shape = (len(self.datasets), head.number(0x00280010, integer=True),
                 head.number(0x00280011, integer=True))
        limits.product(*shape, itemsize=head.number(0x00280100, integer=True)//8)
        frames = [read_dicom_frame(d, token, cancel=cancel,
                                   codecs=codecs(d) if callable(codecs) else codecs)
                  for d in self.datasets]
        first = frames[0]
        if any(f.pixels.ndim != 2 or f.dimensions.get("projection")
               or not f.dimensions.get("quantitative", True) for f in frames):
            raise MedicalError("dicom.volume_mapping")
        if any((f.slope, f.intercept, f.unit, f.photometric, f.pixels.dtype, f.valid is not None)
               != (first.slope, first.intercept, first.unit, first.photometric, first.pixels.dtype, False)
               for f in frames):
            raise MedicalError("dicom.volume_mapping")
        matrix = first.geometry.affine.copy()
        matrix[:3, 2] = frames[1].geometry.affine[:3, 3]-matrix[:3, 3]
        space = Geometry(matrix, "LPS", "mm", "DICOM")
        if any(f.ref.mapping != first.ref.mapping or
               any(f.dimensions.get(k)!=first.dimensions.get(k)
                   for k in ("device","decoder","plugin","plugin_version")) for f in frames):
            raise MedicalError("dicom.volume_mapping")
        ref = DocumentRef(token, self.key[1], parser="DICOM", mapping=first.ref.mapping)
        return Volume(ref, np.stack([f.pixels for f in frames]), space, first.unit,
                      dimensions={"storage": first.dimensions["storage"], "reference": first.dimensions["reference"],
                                  "photometric": first.photometric, "window": first.window,
                                  "modality": first.dimensions["modality"],
                                  **{k:first.dimensions[k] for k in ("device","decoder","plugin","plugin_version")
                                     if k in first.dimensions}},
                      frame_keys=tuple(f.ref.key for f in frames), slope=first.slope, intercept=first.intercept)


@dataclass(frozen=True, slots=True)
class DicomIndex:
    """可读序列和逐资源问题分别返回，标签页可直接使用 datasets。"""

    series: tuple
    datasets: tuple
    failures: tuple


def _sort_group(key, rows):
    issues = set()
    if not key[2] or not key[1] or any(g.space != "LPS" for _, g in rows):
        issues.add("geometry")
    if any(d.number(0x00280008, 1, integer=True) != 1 for d, _ in rows):
        issues.add("multiframe")
    if "geometry" in issues:
        return DicomSeries(key, tuple(d for d, _ in rows), (), tuple(sorted(issues)))
    normal = rows[0][1].affine[:3, 2]
    rows.sort(key=lambda row: float(normal @ row[1].affine[:3, 3]))
    positions = np.array([g.affine[:3, 3] for _, g in rows])
    projection = positions @ normal
    if len(rows) > 1:
        steps = np.diff(positions, axis=0)
        if min(np.diff(projection)) <= 1.e-5:
            issues.add("duplicate")
        if not np.allclose(steps, steps[0], atol=1.e-4, rtol=1.e-4):
            issues.add("spacing")
    return DicomSeries(key, tuple(d for d, _ in rows), tuple(map(float, projection)), tuple(sorted(issues)))


def dicom_index(source, *, cancel=None, extra_syntaxes=()):
    """读取无后缀目录或媒体目录。只追随授权根内的显式引用。"""
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    failures, datasets, groups = [], [], {}
    refs = {}
    directory = next((k for k in source.names if k.rsplit("/", 1)[-1].upper() == "DICOMDIR"), None)
    if directory is not None:
        media = read_dicom(source, name=directory, cancel=cancel)
        for item in media.items(0x00041220):
            if item.number(0x00041410, 65535) == 0:
                continue
            parts = item.value(0x00041500)
            if not parts:
                continue
            key = parts if isinstance(parts, str) else "/".join(parts)
            try:
                name = source.related(key, relative_to=directory)
                refs[name] = item.value(0x00041511)
            except MedicalError as error:
                failures.append((item.offset, error.code))
        names = tuple(refs)
    else:
        names = source.names
    for name in names:
        cancel.check()
        try:
            if not is_dicom(source.read(name, length=min(132, source.size(name)), cancel=cancel)):
                if directory is not None:
                    raise MedicalError("dicom.prefix")
                continue
            doc = read_dicom(source, name=name, cancel=cancel, extra_syntaxes=extra_syntaxes)
            if refs.get(name) and refs[name] != doc.value(0x00080018):
                raise MedicalError("dicom.reference")
            datasets.append(doc)
            if 0x7FE00010 not in doc.elements:
                continue
            geo = frame_geometry(doc)
            basis = tuple(np.round(geo.affine[:3, :2].ravel(), 6)) if geo.calibrated else ()
            key = tuple(doc.value(tag, "") for tag in (0x0020000D, 0x0020000E, 0x00200052,
                                                         0x00080060, 0x00280010, 0x00280011,
                                                         0x00200100, 0x00180086)) + (basis,)
            doc.number(0x00280008, 1, integer=True)
            groups.setdefault(key, []).append((doc, geo))
        except MedicalError as error:
            if error.code in ("cancelled", "timeout"):
                raise
            failures.append((name, error.code))
    return DicomIndex(tuple(_sort_group(k, rows) for k, rows in groups.items()), tuple(datasets), tuple(failures))
