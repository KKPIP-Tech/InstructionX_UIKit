# -*- coding: utf-8 -*-
"""逐样本 JPEG 无损模式。只解码显式验证过的非层次 Huffman 扫描。"""

from re import compile as pattern
from struct import unpack_from

import numpy as np

from ..source import MedicalError

_MARK = pattern(b"\xff([^\x00\xff])")
_LS_MARK = pattern(b"\xff([\x80-\xfe])")


def segments(blob, cancel, limit, *, ls=False):
    """依次产出长度标记和扫描段。两种编码的填充规则不同。"""
    if blob[:2] != b"\xff\xd8":
        raise MedicalError("dicom.jpeg_header")
    pos, count = 2, 0
    while pos < len(blob):
        cancel.check()
        count += 1
        if count > limit:
            raise MedicalError("limit")
        if blob[pos] != 255:
            raise MedicalError("dicom.jpeg_marker")
        while pos < len(blob) and blob[pos] == 255:
            pos += 1
        if pos >= len(blob):
            break
        tag = blob[pos]
        pos += 1
        if tag == 217 and pos == len(blob):
            return
        if pos+2 > len(blob):
            break
        size = unpack_from(">H", blob, pos)[0]
        if size < 2 or pos+size > len(blob):
            raise MedicalError("dicom.jpeg_marker")
        payload = blob[pos+2:pos+size]
        pos += size
        scans = []
        if tag == 218:
            restart = 208
            while True:
                end = (_LS_MARK if ls else _MARK).search(blob, pos)
                if end is None:
                    raise MedicalError("dicom.jpeg_truncated")
                marker = end[1][0]
                scans.append(blob[pos:end.start()].rstrip(b"\xff"))
                if not 208 <= marker <= 215:
                    pos = end.start()
                    break
                cancel.check()
                count += 1
                if count > limit or restart != marker:
                    raise MedicalError("dicom.jpeg_restart")
                restart = 208 + (restart-207) % 8
                pos = end.end()
        yield tag, payload, scans
    raise MedicalError("dicom.jpeg_truncated")


def components(header, doc, h, w, bits, samples):
    if len(header) != 6+3*samples:
        raise MedicalError("dicom.jpeg_header")
    depth, rows, cols, count = unpack_from(">BHHB", header)
    if (not 2 <= depth <= bits <= 16 or (rows, cols, count) != (h, w, samples)
            or doc.number(0x00280101) != depth or doc.number(0x00280102) != depth-1
            or samples == 3 and (doc.value(0x00280004) != "RGB" or doc.number(0x00280006))):
        raise MedicalError("dicom.jpeg_header")
    ids = header[6::3]
    if len(set(ids)) != count or any(header[i:i+2] != b"\x11\0" for i in range(7, len(header), 3)):
        raise MedicalError("dicom.jpeg_sampling")
    return ids, depth


def scan_header(header, ids, seen):
    if not header or not ids or not 1 <= header[0] <= len(ids) or len(header) != 4+2*header[0]:
        raise MedicalError("dicom.jpeg_scan")
    numbers = []
    for uid in header[1:-3:2]:
        if uid not in ids or uid in seen:
            raise MedicalError("dicom.jpeg_component")
        seen.add(uid)
        numbers.append(ids.index(uid))
    return numbers, header[2:-3:2], header[-3:]


def _huffman(data, tables):
    pos = 0
    while pos < len(data):
        if pos+17 > len(data) or data[pos] > 3:
            raise MedicalError("dicom.jpeg_table")
        ident = data[pos]
        counts = data[pos+1:pos+17]
        pos += 17
        if not 1 <= sum(counts) <= 17 or pos+sum(counts) > len(data):
            raise MedicalError("dicom.jpeg_table")
        table, code = {}, 1
        for length, count in enumerate(counts, 1):
            code <<= 1
            if code+count >= 2 << length:
                raise MedicalError("dicom.jpeg_table")
            for _ in range(count):
                if data[pos] > 16:
                    raise MedicalError("dicom.jpeg_table")
                table[code] = data[pos]
                code += 1
                pos += 1
        tables[ident] = table


class _Bits:
    def __init__(self, data):
        self.data = data.replace(b"\xff\x00", b"\xff")
        self.pos = self.available = self.buffer = 0

    def take(self, n):
        while self.available < n:
            if self.pos >= len(self.data):
                raise MedicalError("dicom.jpeg_truncated")
            self.buffer = self.buffer << 8 | self.data[self.pos]
            self.available += 8
            self.pos += 1
        self.available -= n
        bit = self.buffer >> self.available
        self.buffer &= (1 << self.available)-1
        return bit

    def difference(self, table):
        code = 1
        for _ in range(16):
            code = code << 1 | self.take(1)
            n = table.get(code)
            if n is not None:
                if n == 16:
                    return 32768
                if n == 0:
                    return 0
                value = self.take(n)
                return value if value >= 1 << (n-1) else value+1-(1 << n)
        raise MedicalError("dicom.jpeg_code")


def _read_scan(out, data, first_row, stop_row, columns, tables, mode, depth, cancel):
    bits = _Bits(data)
    for y in range(first_row, stop_row):
        cancel.check()
        for x in range(out.shape[1]):
            for channel, table in zip(columns, tables):
                if y == first_row and not x:
                    p = 1 << (depth-1)
                elif not x:
                    p = int(out[y-1, x, channel])
                elif y == first_row or mode == 1:
                    p = int(out[y, x-1, channel])
                else:
                    a = int(out[y, x-1, channel])
                    b = int(out[y-1, x, channel])
                    c = int(out[y-1, x-1, channel])
                    p = (b, c, a+b-c, a+((b-c) >> 1), b+((a-c) >> 1), (a+b) >> 1)[mode-2]
                result = (p+bits.difference(table)) & 65535
                if result >= 1 << depth:
                    raise MedicalError("dicom.jpeg_range")
                out[y, x, channel] = result
    if bits.pos != len(bits.data) or bits.buffer != (1 << bits.available)-1:
        raise MedicalError("dicom.jpeg_trailing")


def lossless(blob, doc, h, w, bits, samples, cancel):
    tables, seen = {}, set()
    ids = None
    restart = 0
    out = np.empty((h, w, samples), dtype=f"<u{bits//8}")
    for marker, data, scans in segments(blob, cancel, doc.source.limits.max_elements):
        if marker == 195 and ids is None:
            ids, depth = components(data, doc, h, w, bits, samples)
        elif marker == 196:
            _huffman(data, tables)
        elif marker == 221 and len(data) == 2:
            restart = int.from_bytes(data, "big")
        elif marker == 218:
            cols, selectors, (mode, end, point) = scan_header(data, ids, seen)
            if (not 1 <= mode <= 7 or end or point or doc.syntax.endswith(".70") and mode != 1
                    or any(t & 15 or t >> 4 not in tables for t in selectors)):
                raise MedicalError("dicom.jpeg_prediction")
            step = (restart or h*w)//w
            if restart % w or len(scans) != (h+step-1)//step:
                raise MedicalError("dicom.jpeg_restart")
            for i, raw in enumerate(scans):
                _read_scan(out, raw, i*step, min(h, (i+1)*step), cols,
                           [tables[t >> 4] for t in selectors], mode, depth, cancel)
        elif marker != 254 and not 224 <= marker <= 239:
            raise MedicalError("dicom.jpeg_marker")
    if len(seen) != samples:
        raise MedicalError("dicom.jpeg_component")
    return out.tobytes()
