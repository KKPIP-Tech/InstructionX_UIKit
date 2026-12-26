# -*- coding: utf-8 -*-
"""封装像素的分帧与 RLE 解码。分片内偏移只信任经验证的索引。"""

from struct import unpack_from

import numpy as np

from ..source import MedicalError

RLE = "1.2.840.10008.1.2.5"
_JPEG = "1.2.840.10008.1.2.4."
_HT = frozenset(_JPEG+str(i) for i in (201, 202, 203))
JPEG2000 = _HT | {_JPEG+"90", _JPEG+"91"}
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


def _tile_lengths(blob, pos, size, table, limit):
    """解析单段 TLM。保留块号及每个分块段的精确长度，拒绝未知布局。"""
    if size < 6 or table or blob[pos+4]:
        raise MedicalError("dicom.jp2_tile")
    flags = blob[pos+5]
    tile_bytes = (flags >> 4) & 3
    length_bytes = 4 if flags & 64 else 2
    step = tile_bytes+length_bytes
    if flags & 0x8f or tile_bytes == 3 or (size-4) % step or (size-4)//step > limit:
        raise MedicalError("dicom.jp2_tile")
    for i in range(pos+6, pos+size+2, step):
        number = int.from_bytes(blob[i:i+tile_bytes]) if tile_bytes else None
        table.append((number, int.from_bytes(blob[i+tile_bytes:i+step])))


def _core_header(blob, doc, h, w, bits, samples, cancel):
    """校验裸码流的网格、分量精度、符号、颜色变换及各分块编码方式。"""
    if len(blob) < 48 or blob[:4] != b"\xff\x4f\xff\x51":
        raise MedicalError("dicom.jp2_header")
    n, profile, x, y, x0, y0, tw, th, tx, ty, count = unpack_from(">HH8IH", blob, 4)
    depth = doc.number(0x00280101)
    signed = doc.number(0x00280103)
    if (n != 38+3*samples or (x-x0, y-y0, count) != (w, h, samples)
            or not 0 < tw <= 0x7fffffff or not 0 < th <= 0x7fffffff
            or not tx <= x0 < tx+tw or not ty <= y0 < ty+th or 4+n > len(blob)
            or bits not in (8, 16) or bits != depth or doc.number(0x00280102) != depth-1):
        raise MedicalError("dicom.jp2_header")
    for i in range(samples):
        if unpack_from(">BBB", blob, 42+3*i) != (depth-1+128*signed, 1, 1):
            raise MedicalError("dicom.jp2_component")
    photo = doc.value(0x00280004)
    if samples == 3 and (doc.number(0x00280006) or photo not in ("RGB", "YBR_RCT", "YBR_ICT")):
        raise MedicalError("dicom.color")
    ht = doc.syntax in _HT
    rpcl = doc.syntax == _JPEG+"202"
    if bool(profile & 0x4000) != ht:
        raise MedicalError("dicom.jp2_syntax")
    reversible = doc.syntax in (_JPEG+"90", _JPEG+"201", _JPEG+"202")
    capabilities = None
    parts, lengths = 0, []
    pos, end = n+4, None
    seen = 0
    cod = quant = False
    while pos < len(blob)-2:
        cancel.check()
        seen += 1
        if seen > doc.source.limits.max_elements or pos+4 > len(blob):
            raise MedicalError("dicom.jp2_header")
        marker, size = unpack_from(">HH", blob, pos)
        if marker == 0xff93:
            if end is None or not pos+2 < end <= len(blob)-2:
                raise MedicalError("dicom.jp2_tile")
            pos, end = end, None
            continue
        if size < 2 or pos+2+size > len(blob)-2:
            raise MedicalError("dicom.jp2_header")
        if marker == 0xff50:
            if not ht or capabilities is not None or size != 8 or cod or end is not None:
                raise MedicalError("dicom.jp2_syntax")
            pcap, capabilities = unpack_from(">IH", blob, pos+4)
            if pcap != 0x20000 or capabilities & 0xffc0:
                raise MedicalError("dicom.jp2_syntax")
        elif marker == 0xff55 and rpcl:
            if end is not None or parts:
                raise MedicalError("dicom.jp2_tile")
            _tile_lengths(blob, pos, size, lengths, doc.source.limits.max_elements)
        elif marker == 0xff90:
            if size != 10 or end is not None or not cod or not quant:
                raise MedicalError("dicom.jp2_tile")
            length = unpack_from(">I", blob, pos+6)[0]
            end = pos+length if length else len(blob)-2
            if rpcl:
                tile = unpack_from(">H", blob, pos+4)[0]
                if (parts >= len(lengths) or lengths[parts][0] not in (None, tile)
                        or lengths[parts][1] != end-pos):
                    raise MedicalError("dicom.jp2_tile")
            parts += 1
        elif marker == 0xff52:
            if size < 12:
                raise MedicalError("dicom.jp2_header")
            transform, wavelet = blob[pos+8], blob[pos+13]
            style = blob[pos+12]
            if ht:
                levels = blob[pos+9]
                if (capabilities is None or bool(capabilities & 32) == bool(wavelet)
                        or style != 0x40 or levels > 32 or cod or end is not None):
                    raise MedicalError("dicom.jp2_syntax")
                if rpcl and (blob[pos+5] != 2 or min(w, h) > (64 << levels)):
                    raise MedicalError("dicom.jp2_rpcl")
            elif style & 0xc0:
                raise MedicalError("dicom.jp2_syntax")
            if (transform != int(photo in ("YBR_RCT", "YBR_ICT")) or wavelet not in (0, 1)
                    or photo == "YBR_ICT" and wavelet == 1 or photo == "YBR_RCT" and wavelet == 0):
                raise MedicalError("dicom.color")
            if reversible and not wavelet:
                raise MedicalError("dicom.jp2_irreversible")
            cod = True
        elif marker == 0xff5c:
            if size < 4 or reversible and blob[pos+4] & 31:
                raise MedicalError("dicom.jp2_quantization")
            quant = True
        elif marker in (0xff53, 0xff5d) or ht and marker == 0xff5f:
            raise MedicalError("dicom.jp2_override")
        pos += 2+size
    if (pos != len(blob)-2 or end is not None or not cod or not quant or not parts
            or rpcl and parts != len(lengths)):
        raise MedicalError("dicom.jp2_tile")


def _jpeg2000(blob, doc, h, w, bits, samples, cancel):
    from io import BytesIO
    from PIL import Image, features

    if not features.check("jpg_2000"):
        raise MedicalError("dicom.no_decoder")
    if doc.syntax in _HT:
        version = features.version("jpg_2000") or ""
        try:
            supported = tuple(map(int, version.split(".")[:2])) >= (2, 5)
        except ValueError:
            supported = False
        if not supported:
            raise MedicalError("dicom.no_decoder")
    blob = _jpeg_stream(blob)
    _core_header(blob, doc, h, w, bits, samples, cancel)
    doc.source.limits.product(h, w, itemsize=samples*4)
    try:
        with Image.open(BytesIO(blob), formats=("JPEG2000",)) as image:
            mode = "RGB" if samples == 3 else "L" if bits == 8 else "I;16"
            if image.size != (w, h) or image.mode != mode:
                raise MedicalError("dicom.jp2_component")
            a = np.asarray(image, dtype=f"<u{bits//8}")
    except (OSError, SyntaxError, Image.DecompressionBombError, OverflowError):
        raise MedicalError("dicom.jp2_decode") from None
    cancel.check()
    if doc.number(0x00280103):
        # Pillow 输出无符号显示域。只撤销编码符号对应的半量程偏移。
        a = a ^ (1 << (bits-1))
    return a.tobytes()


def decode(doc, index, count, h, w, bits, samples, cancel):
    if doc.syntax == _JPEG+"50":
        blob = _encoded(doc, index, count, cancel)
        return _baseline(blob, doc, h, w, bits, samples, cancel)
    if doc.syntax in JPEG2000:
        if doc.syntax in _HT and len(doc.elements[0x7FE00010].fragments) != count+1:
            raise MedicalError("dicom.fragment")
        blob = _encoded(doc, index, count, cancel)
        return _jpeg2000(blob, doc, h, w, bits, samples, cancel)
    if doc.syntax in (_JPEG+"57", _JPEG+"70"):
        from ._lossless import lossless
        blob = _jpeg_stream(_encoded(doc, index, count, cancel))
        return lossless(blob, doc, h, w, bits, samples, cancel)
    if doc.syntax in (_JPEG+"80", _JPEG+"81"):
        from ._jpeg_ls import jpeg_ls
        blob = _jpeg_stream(_encoded(doc, index, count, cancel))
        return jpeg_ls(blob, doc, h, w, bits, samples, cancel)
    if doc.syntax != RLE:
        raise MedicalError("dicom.no_decoder")
    blob = _encoded(doc, index, count, cancel)
    return _rle(blob, h, w, bits, samples, cancel)
