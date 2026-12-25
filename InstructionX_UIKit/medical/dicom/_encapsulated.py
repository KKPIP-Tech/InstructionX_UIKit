# -*- coding: utf-8 -*-
"""封装像素的分帧与 RLE 解码。分片内偏移只信任经验证的索引。"""

from struct import unpack_from

import numpy as np

from ..source import MedicalError

RLE = "1.2.840.10008.1.2.5"
_JPEG = "1.2.840.10008.1.2.4."
ENCAPSULATED = frozenset({RLE, *(_JPEG+str(i) for i in (
    50, 51, 57, 70, 80, 81, 90, 91, 92, 93, 100, 101, 102, 103, 104, 105, 106, 107, 201, 202, 203))})


def _parts(doc, index, count, cancel):
    items = doc.elements[0x7FE00010].fragments
    if len(items) < count+1:
        raise MedicalError("dicom.fragment")
    (where, length), parts = items[0], items[1:]
    first = parts[0][0]
    ext = (0x7FE00001, 0x7FE00002)
    if any(k in doc.elements for k in ext):
        if (length or len(parts) != count or any(k not in doc.elements or
                doc.elements[k].length != 8*count for k in ext)):
            raise MedicalError("dicom.offsets")
        offsets, lengths = (np.frombuffer(doc.bytes(tag, cancel=cancel), "<u8") for tag in ext)
        for (pos, size), off, n in zip(parts, offsets, lengths):
            if pos-first != int(off) or size != int(n)+(int(n) % 2):
                raise MedicalError("dicom.offsets")
        return parts[index:index+1]
    if not length:
        if count == 1:
            return parts
        if len(parts) == count:
            return parts[index:index+1]
        raise MedicalError("dicom.ambiguous_fragments")
    if length != count*4:
        raise MedicalError("dicom.offsets")
    raw = doc.source.read(doc.name, offset=where, length=length, cancel=cancel)
    offsets = np.frombuffer(raw, "<u4")
    if offsets[0] or np.any(offsets[1:] <= offsets[:-1]):
        raise MedicalError("dicom.offsets")
    starts, i = [], 0
    for j, (pos, _) in enumerate(parts):
        if i == count:
            break
        if pos-first == int(offsets[i]):
            starts.append(j)
            i += 1
    if i != count:
        raise MedicalError("dicom.offsets")
    starts.append(len(parts))
    return parts[starts[index]:starts[index+1]]


def _encoded(doc, index, count, cancel):
    parts = _parts(doc, index, count, cancel)
    if doc.syntax == RLE and len(parts) != 1:
        raise MedicalError("dicom.fragment")
    if not parts or any(n < 2 for _, n in parts):
        raise MedicalError("dicom.fragment")
    if sum(n for _, n in parts) > doc.source.limits.decoded_bytes:
        raise MedicalError("limit")
    return b"".join(doc.source.read(doc.name, offset=pos, length=n, cancel=cancel) for pos, n in parts)


def _unpack_segment(encoded, target, cancel):
    """按 PS3.5 附录 G 逐行恢复一个字节平面，不让游程跨行或越过平面末尾。"""
    pos = 0
    for row in target:
        cancel.check()
        x = 0
        while x < len(row):
            if pos >= len(encoded):
                raise MedicalError("dicom.rle_run")
            flag = encoded[pos]
            pos += 1
            if flag == 128:
                if pos % 4096 == 0:
                    cancel.check()
                continue
            length = flag+1 if flag < 128 else 257-flag
            used = length if flag < 128 else 1
            if x+length > len(row) or pos+used > len(encoded):
                raise MedicalError("dicom.rle_run")
            if flag < 128:
                row[x:x+length] = np.frombuffer(encoded, "u1", length, pos)
            else:
                row[x:x+length] = encoded[pos]
            pos += used
            x += length
    if pos != len(encoded) and not (pos+1 == len(encoded) and encoded[pos] == 0):
        raise MedicalError("dicom.rle_trailing")


def _rle(blob, h, w, bits, samples, cancel):
    if len(blob) < 64:
        raise MedicalError("dicom.rle_header")
    num, *offsets = unpack_from("<16I", blob)
    step = bits//8
    if (bits not in (8, 16) or num != samples*step or offsets[0] != 64 or
            any(offsets[num:]) or num > 15):
        raise MedicalError("dicom.rle_header")
    pos = offsets[:num]+[len(blob)]
    if any(a % 2 or b <= a for a, b in zip(pos, pos[1:])):
        raise MedicalError("dicom.rle_header")
    planes = np.empty((h, w, samples, step), np.uint8)
    view = memoryview(blob)
    for i, (start, end) in enumerate(zip(pos, pos[1:])):
        _unpack_segment(view[start:end], planes[:, :, i//step, step-1-i%step], cancel)
    return planes.tobytes()


def _jpeg_stream(blob):
    if blob.endswith((b"\xff\xd9\0", b"\xff\xd9\xff")):
        blob = blob[:-1]
    if not blob.endswith(b"\xff\xd9"):
        raise MedicalError("dicom.jpeg_truncated")
    return blob


def _baseline(blob, doc, h, w, bits, samples, cancel):
    from ..photos import _jpeg_header, _pixels

    blob = _jpeg_stream(blob)
    width, height, channels, marker, _ = _jpeg_header(blob, doc.source.limits, embedded=True)
    if ((height, width, channels, marker, bits) != (h, w, samples, 192, 8)
            or doc.number(0x00280101) != 8 or doc.number(0x00280103) != 0):
        raise MedicalError("dicom.jpeg_header")
    if samples == 3:
        if doc.number(0x00280006) != 0:
            raise MedicalError("dicom.color")
        # 无颜色变换的 DICOM RGB 若缺少颜色提示，常被 JPEG 解码器误认成 YCbCr。
        pos, transform, jfif = 2, None, False
        while pos+3 < len(blob):
            while pos < len(blob) and blob[pos] == 255:
                pos += 1
            marker, n = unpack_from(">BH", blob, pos)
            if marker == 218:
                break
            app = blob[pos+3:pos+1+n]
            if marker == 238 and app.startswith(b"Adobe") and len(app) >= 12:
                transform = app[11]
            if marker == 224 and app.startswith(b"JFIF\0"):
                jfif = True
            pos += n+1
        photo = doc.value(0x00280004)
        if photo not in ("RGB", "YBR_FULL", "YBR_FULL_422"):
            raise MedicalError("dicom.color")
        if transform is not None and transform != int(photo != "RGB"):
            raise MedicalError("dicom.color")
        if photo == "RGB" and transform is None:
            if jfif:
                raise MedicalError("dicom.color")
            app14 = b"\xff\xee\0\x0eAdobe\0\x64\0\0\0\0\0"
            blob = blob[:2]+app14+blob[2:]
    values = _pixels(blob, b"jpeg", width, height, 0, cancel, doc.source.limits, channels=channels)
    return values.tobytes()


def decode(doc, index, count, h, w, bits, samples, cancel):
    if doc.syntax == _JPEG+"50":
        blob = _encoded(doc, index, count, cancel)
        return _baseline(blob, doc, h, w, bits, samples, cancel)
    if doc.syntax != RLE:
        raise MedicalError("dicom.no_decoder")
    blob = _encoded(doc, index, count, cancel)
    return _rle(blob, h, w, bits, samples, cancel)
