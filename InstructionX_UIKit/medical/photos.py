# -*- coding: utf-8 -*-
"""有界静态照片与分页 TIFF 读取。像素方向由来源决定，不推断拍摄距离或物理标尺。"""

from struct import unpack_from
from zlib import crc32

import numpy as np
from PySide6.QtCore import QBuffer
from PySide6.QtGui import QImage, QImageReader

from .documents import FrameRef
from .models import DocumentRef
from .source import CancelToken, MedicalError

_PNG = b"\x89PNG\r\n\x1a\n"


def _directories(data, limits, *, metadata=False):
    if len(data) < 8 or data[:4] not in (b"II*\0", b"MM\0*"):
        raise MedicalError("photo.tiff")
    order = "<" if data[:2] == b"II" else ">"

    def read(fmt, offset):
        return unpack_from(order+fmt, data, offset)[0]

    pos = read("I", 4)
    pages, visited = [], set()
    elements = 0
    while pos:
        if pos in visited or not 8 <= pos <= len(data)-6:
            raise MedicalError("photo.tiff")
        visited.add(pos)
        count = read("H", pos)
        elements += count
        end = pos+2+12*count
        if elements > limits.max_elements or len(pages) >= limits.max_frames:
            raise MedicalError("limit")
        if end+4 > len(data):
            raise MedicalError("truncated")
        fields = {}
        for i in range(pos+2, end, 12):
            tag = read("H", i)
            if tag not in ((274,) if metadata else (256, 257, 259, 274)):
                continue
            kind = read("H", i+2)
            if tag in fields or kind not in (3, 4) or read("I", i+4) != 1:
                raise MedicalError("photo.tiff")
            fields[tag] = read("H" if kind == 3 else "I", i+8)
        rotation = fields.get(274, 1)
        if not 1 <= rotation <= 8:
            raise MedicalError("photo.orientation")
        if metadata:
            return rotation
        compression = fields.get(259, 1)
        if compression not in (1, 5, 7, 8, 32773, 32946):
            raise MedicalError("photo.compression")
        limits.product(fields.get(256), fields.get(257), itemsize=4)
        pages.append((fields[256], fields[257], rotation, compression == 7))
        pos = read("I", end)
    if not pages:
        raise MedicalError("photo.tiff")
    return pages


def _png(data, limits):
    pos = 8
    orientation = 1
    size = None
    count = 0
    view = memoryview(data)
    while pos+12 <= len(data):
        n, tag = unpack_from(">I4s", data, pos)
        end = pos+n+8
        count += 1
        if count > limits.max_elements:
            raise MedicalError("limit")
        if end+4 > len(data) or crc32(view[pos+4:end]) != unpack_from(">I", data, end)[0]:
            raise MedicalError("photo.png")
        if tag == b"IHDR" and n == 13 and pos == 8:
            size = unpack_from(">II", data, pos+8)
        elif tag == b"eXIf":
            orientation = _directories(view[pos+8:end], limits, metadata=True)
        elif tag == b"acTL":
            raise MedicalError("photo.animation")
        elif tag == b"IEND":
            if end+4 != len(data) or n or not size:
                raise MedicalError("photo.png")
            return (*size, orientation, False)
        pos = end+4
    raise MedicalError("truncated")


def _jpeg_header(data, limits, *, embedded=False):
    if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise MedicalError("photo.jpeg")
    pos = 2
    orientation = 1
    shape = None
    count = 0
    while pos+4 <= len(data):
        if data[pos] != 255:
            raise MedicalError("photo.jpeg")
        while pos < len(data) and data[pos] == 255:
            pos += 1
        if pos+3 > len(data):
            break
        code, n = unpack_from(">BH", data, pos)
        pos += 1
        end = pos+n
        count += 1
        if count > limits.max_elements:
            raise MedicalError("limit")
        if n < 2 or end > len(data):
            raise MedicalError("truncated")
        if code in (192, 193, 194):
            if shape or n < 8:
                raise MedicalError("photo.jpeg")
            bits, h, w, samples = unpack_from(">BHHB", data, pos+2)
            if samples not in (1, 3) or bits != 8 or n != 8+samples*3:
                raise MedicalError("photo.depth")
            shape = w, h, samples, code
        elif code == 225 and not embedded and data[pos+2:pos+8] == b"Exif\0\0":
            orientation = _directories(memoryview(data)[pos+8:end], limits, metadata=True)
        elif code == 218:
            if not shape or end >= len(data)-2:
                raise MedicalError("photo.jpeg")
            return (*shape, orientation)
        pos = end
    raise MedicalError("photo.jpeg")


def _turned(a, orientation):
    if orientation == 1:
        return a
    if orientation == 2:
        return a[:, ::-1]
    if orientation == 3:
        return a[::-1, ::-1]
    if orientation == 4:
        return a[::-1]
    if orientation == 5:
        return a.swapaxes(0, 1)
    if orientation == 6:
        return np.rot90(a, -1)
    if orientation == 7:
        return a[::-1, ::-1].swapaxes(0, 1)
    if orientation == 8:
        return np.rot90(a, 1)
    raise MedicalError("photo.orientation")


def _pixels(data, fmt, width, height, page, cancel, limits, *, channels=None):
    limits.product(width, height, itemsize=4)
    cancel.check()
    buffer = QBuffer()
    buffer.setData(data)
    buffer.open(QBuffer.ReadOnly)
    reader = QImageReader(buffer, fmt)
    reader.setAutoDetectImageFormat(False)
    reader.setAutoTransform(False)
    if page and not reader.jumpToImage(page):
        raise MedicalError("photo.page")
    if reader.size().toTuple() != (width, height):
        raise MedicalError("photo.size")
    if reader.imageFormat() in (QImage.Format_RGBA64, QImage.Format_RGBX64,
                                QImage.Format_RGBA64_Premultiplied):
        raise MedicalError("photo.depth")
    image = reader.read()
    cancel.check()
    if image.isNull() or image.size().toTuple() != (width, height):
        raise MedicalError("photo.decode")
    if channels == 1:
        image = image.convertToFormat(QImage.Format_Grayscale8)
    if image.format() in (QImage.Format_Grayscale8, QImage.Format_Grayscale16) and channels != 3:
        dtype = np.uint16 if image.depth() == 16 else np.uint8
        planes = 1
    else:
        if image.depth() > 32:
            raise MedicalError("photo.depth")
        planes = 4 if image.hasAlphaChannel() else 3
        image = image.convertToFormat(QImage.Format_RGBA8888 if planes == 4 else QImage.Format_RGB888)
        dtype = np.uint8
    rows = np.frombuffer(image.constBits(), dtype).reshape(height, -1)
    pixels = rows[:, :width*planes]
    if planes != 1:
        pixels = pixels.reshape(height, width, planes)
    return pixels.copy()


def read_photo(source, token, *, page=0, name=None, key=None, revision=0, cancel=None):
    """读取 JPEG、PNG 或经典 TIFF 的指定零基页。保留原始分辨率，按 EXIF 归正显示。"""
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    name = name or source.primary
    if type(page) is not int or not 0 <= page < source.limits.max_frames:
        raise MedicalError("photo.page")
    if source.size(name) > source.limits.decoded_bytes:
        raise MedicalError("limit")
    data = source.read(name, cancel=cancel)
    if data.startswith(_PNG):
        fmt, pages = b"png", [_png(data, source.limits)]
    elif data.startswith(b"\xff\xd8"):
        w, h, _, _, turn = _jpeg_header(data, source.limits)
        fmt, pages = b"jpeg", [(w, h, turn, True)]
    elif data[:2] in (b"II", b"MM"):
        fmt, pages = b"tiff", _directories(data, source.limits)
    else:
        raise MedicalError("photo.format")
    if page >= len(pages):
        raise MedicalError("photo.page")
    w, h, orientation, lossy = pages[page]
    pixels = _turned(_pixels(data, fmt, w, h, page, cancel, source.limits), orientation)
    ref = DocumentRef(token, key or "photo", revision, fmt.decode().upper(), fields=(page,))
    dims = dict(frame=page+1, frames=len(pages), orientation=orientation, stored_shape=(h, w),
                lossy=lossy, quantitative=not lossy)
    result = FrameRef(ref, pixels, dimensions=dims, photometric="RGB" if pixels.ndim == 3 else "MONOCHROME2")
    cancel.check()
    return result
