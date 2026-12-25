# -*- coding: utf-8 -*-
"""JPEG-LS 基线解码，按扫描重置上下文，区分逐行与逐样本分量交织。"""

from struct import unpack

import numpy as np

from ..source import MedicalError
from ._lossless import components, scan_header, segments


_J = (0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 5, 5, 6, 6,
      7, 7, 8, 9, 10, 11, 12, 13, 14, 15)


class _Bits:
    def __init__(self, data):
        self.data = data
        self.pos = self.word = self.n = 0
        self.stuff = False

    def get(self, n=1):
        while self.n < n:
            if self.pos >= len(self.data):
                raise MedicalError("dicom.ls_truncated")
            x = self.data[self.pos]
            self.pos += 1
            width = 7 if self.stuff else 8
            if x >= (1 << width):
                raise MedicalError("dicom.ls_stuff")
            self.word = self.word << width | x
            self.n += width
            self.stuff = x == 255
        self.n -= n
        out = self.word >> self.n
        self.word &= (1 << self.n)-1
        return out

    def golomb(self, k, limit, qbpp):
        q = 0
        escape = limit-qbpp-1
        if not 0 <= k <= 16 or escape < 0:
            raise MedicalError("dicom.ls_code")
        while self.get() == 0:
            q += 1
            if q > escape:
                raise MedicalError("dicom.ls_code")
        if q == escape:
            return self.get(qbpp)+1
        return (q << k) | self.get(k)

    def finish(self):
        if self.stuff:
            if self.get(7):
                raise MedicalError("dicom.ls_stuff")
        if self.pos != len(self.data) or self.word:
            raise MedicalError("dicom.ls_trailing")


def _defaults(maximum, near):
    if maximum >= 128:
        f = (min(maximum, 4095)+128)//256
        t = (f+2+3*near, 4*f+3+5*near, 17*f+4+7*near)
    else:
        f = 256//(maximum+1)
        t = (max(2, 3//f+3*near), max(3, 7//f+5*near), max(4, 21//f+7*near))
    thresholds = [near+1]
    for v in t:
        thresholds.append(v if thresholds[-1] <= v <= maximum else thresholds[-1])
    return (*thresholds[1:], 64)


class _Model:
    def __init__(self, data, depth, near, preset):
        self.bits = _Bits(data)
        self.near = near
        self.maximum = (1 << depth)-1
        if preset is not None and preset[0] not in (0, self.maximum):
            raise MedicalError("dicom.ls_maxval")
        if near > min(255, self.maximum//2):
            raise MedicalError("dicom.ls_near")
        defaults = _defaults(self.maximum, near)
        t1, t2, t3, self.reset = (tuple(v or d for v, d in zip(preset[1:], defaults)) if preset else defaults)
        if not (near < t1 <= t2 <= t3 <= self.maximum and 3 <= self.reset <= max(255, self.maximum)):
            raise MedicalError("dicom.ls_preset")
        self.scale = 2*near+1
        self.range = (self.maximum+2*near)//self.scale+1
        self.limit = 2*(depth+max(8, depth))
        self.qbpp = (self.range-1).bit_length()
        self.a = [max(2, (self.range+32)//64)]*367
        self.b = [0]*367
        self.c = [0]*365
        self.n = [1]*367
        pos = [0 if i <= near else 1 if i < t1 else 2 if i < t2 else 3 if i < t3 else 4
               for i in range(self.maximum+1)]
        self.quant = pos+[-v for v in pos[:0:-1]]

    def context(self, a, b, c, d):
        return (self.quant[d-b]*9+self.quant[b-c])*9+self.quant[c-a]

    def pixel(self, pred, error):
        value = pred+error*self.scale
        if value < -self.near:
            value += self.range*self.scale
        elif value > self.maximum+self.near:
            value -= self.range*self.scale
        return max(0, min(self.maximum, value))

    def regular(self, q, a, b, c):
        sign = -1 if q < 0 else 1
        q = abs(q)
        pred = min(a, b) if c >= max(a, b) else max(a, b) if c <= min(a, b) else a+b-c
        pred = max(0, min(self.maximum, pred+sign*self.c[q]))
        acc, n, bias = self.a[q], self.n[q], self.b[q]
        k = (max(0, acc-1)//n).bit_length()
        code = self.bits.golomb(k, self.limit, self.qbpp)
        err = (code >> 1) ^ -(code & 1)
        if not self.near and k == 0 and 2*bias <= -n:
            err = -1-err
        if abs(err) > self.range:
            raise MedicalError("dicom.ls_range")
        bias += err*self.scale
        acc += abs(err)
        if n == self.reset:
            acc >>= 1
            n >>= 1
            bias >>= 1
        n += 1
        if bias <= -n:
            bias = max(bias+n, 1-n)
            self.c[q] = max(-128, self.c[q]-1)
        elif bias > 0:
            bias = min(0, bias-n)
            self.c[q] = min(127, self.c[q]+1)
        self.a[q], self.n[q], self.b[q] = acc, n, bias
        return self.pixel(pred, sign*err)

    def run(self, remaining, idx):
        count = 0
        while self.bits.get():
            block = 1 << _J[idx]
            if count+block > remaining:
                return remaining, idx
            count += block
            idx = min(31, idx+1)
            if count == remaining:
                return remaining, idx
        count += self.bits.get(_J[idx])
        if count >= remaining:
            raise MedicalError("dicom.ls_run")
        return count, idx

    def interrupt(self, a, b, idx, *, vector=False):
        ri = int(not vector and abs(a-b) <= self.near)
        q = 365+ri
        n, acc, negative = self.n[q], self.a[q], self.b[q]
        k = (max(0, acc+(n >> 1)*ri-1)//n).bit_length()
        code = self.bits.golomb(k, self.limit-_J[idx]-1, self.qbpp)
        size = (code+ri+1) >> 1
        if size > self.range:
            raise MedicalError("dicom.ls_range")
        sign = -1 if bool((code+ri) & 1) == (k != 0 or 2*negative >= n) else 1
        err = sign*size
        if err < 0:
            negative += 1
        acc += (code+1-ri) >> 1
        if n == self.reset:
            n >>= 1
            acc >>= 1
            negative >>= 1
        self.n[q], self.a[q], self.b[q] = n+1, acc, negative
        return self.pixel(a if ri else b, -err if not ri and a > b else err)


def _single(model, previous, row, width, idx):
    x = 1
    while x <= width:
        a, b = row[x-1], previous[x]
        c, d = previous[x-1], previous[x+1]
        q = model.context(a, b, c, d)
        if q:
            row[x] = model.regular(q, a, b, c)
            x += 1
        else:
            length, idx = model.run(width+1-x, idx)
            row[x:x+length] = [a]*length
            x += length
            if x <= width:
                row[x] = model.interrupt(a, previous[x], idx)
                idx = max(0, idx-1)
                x += 1
    return idx


def _vector(model, previous, rows, width, idx):
    x = 1
    bands = range(len(rows))
    while x <= width:
        q = [model.context(rows[k][x-1], previous[k][x], previous[k][x-1], previous[k][x+1]) for k in bands]
        if any(q):
            for k in bands:
                rows[k][x] = model.regular(q[k], rows[k][x-1], previous[k][x], previous[k][x-1])
        else:
            length, idx = model.run(width+1-x, idx)
            for row in rows:
                row[x:x+length] = [row[x-1]]*length
            x += length
            if x <= width:
                for k in bands:
                    rows[k][x] = model.interrupt(rows[k][x-1], previous[k][x], idx, vector=True)
                idx = max(0, idx-1)
        x += 1
    return idx


def _read(model, out, first, last, channels, interleave, cancel):
    width = out.shape[1]
    prev = [[0]*(width+2) for _ in channels]
    run = [0]*len(channels)
    for y in range(first, last):
        cancel.check()
        rows = [[p[1]]+[0]*(width+1) for p in prev]
        if interleave == 2:
            run[0] = _vector(model, prev, rows, width, run[0])
        else:
            for k, row in enumerate(rows):
                run[k] = _single(model, prev[k], row, width, run[k])
        for i, row in zip(channels, rows):
            out[y, :, i] = row[1:-1]
            row[-1] = row[-2]
        prev = rows
    model.bits.finish()


def jpeg_ls(blob, doc, h, w, bits, samples, cancel):
    ids, preset = None, None
    seen = set()
    restart = 0
    out = np.empty((h, w, samples), dtype=f"<u{bits//8}")
    for marker, data, scans in segments(blob, cancel, doc.source.limits.max_elements, ls=True):
        if marker == 247 and ids is None:
            ids, depth = components(data, doc, h, w, bits, samples)
        elif marker == 248 and len(data) == 11 and data[0] == 1:
            preset = unpack(">5H", data[1:])
        elif marker == 221 and len(data) == 2:
            restart = int.from_bytes(data, "big")
        elif marker == 218:
            cols, selectors, (near, interleave, point) = scan_header(data, ids, seen)
            if (interleave not in (0, 1, 2) or (len(cols) == 1) != (interleave == 0)
                    or any(selectors) or point or near and doc.syntax.endswith(".80")):
                raise MedicalError("dicom.ls_mode")
            step = restart or h
            if len(scans) != (h+step-1)//step:
                raise MedicalError("dicom.jpeg_restart")
            for n, part in enumerate(scans):
                model = _Model(part, depth, near, preset)
                _read(model, out, n*step, min(h, (n+1)*step), cols, interleave, cancel)
        elif marker == 231 and data.startswith(b"mrfx") and data[4:] != b"\0":
            raise MedicalError("dicom.ls_transform")
        elif marker != 254 and not 224 <= marker <= 239:
            raise MedicalError("dicom.jpeg_marker")
    if len(seen) != samples:
        raise MedicalError("dicom.jpeg_component")
    return out.tobytes()
