# -*- coding: utf-8 -*-
"""受限单轨 MP4 的样本索引。只读本地自包含视频，时间由媒体时钟给出。"""

from dataclasses import dataclass, field
from struct import error as StructError, unpack_from
from types import MappingProxyType

from ._frame_track import FramePoint, FrameTrack
from .models import DocumentRef
from .source import CancelToken, MedicalError, SourceSet


def _require(ok, code="container"):
    if not ok:
        raise MedicalError("video."+code)


def _uint(b, p, n=4, *, signed=False):
    _require(0 <= p <= len(b)-n)
    return int.from_bytes(b[p:p+n], "big", signed=signed)


class _Boxes:
    """先定位再读取。所有偏移均在给定上层范围内，未识别的附加元数据不展开。"""

    def __init__(self, limits, cancel):
        self.limits = limits
        self.cancel = cancel
        self.left = limits.max_elements

    def boxes(self, b, pos=0, *, root=False):
        out = {}
        while pos < len(b):
            self.cancel.check()
            self.left -= 1
            _require(self.left >= 0, "limit")
            size = _uint(b,pos)
            key = bytes(b[pos+4:pos+8])
            head = 8
            if size == 1:
                size, head = _uint(b,pos+8,8), 16
            elif not size:
                size = len(b)-pos
            _require(head <= size <= len(b)-pos)
            if key in (b"udta",b"meta",b"uuid",b"cprt",b"name",b"elng",b"loci",b"XMP_"):
                # 仅清理送给播放器的副本，保留盒长度，不挪动样本表。
                b[pos+4:pos+8] = b"free"
                key = b"free"
            if key in (b"free",b"skip"):
                for offset in range(pos+head,pos+size,65536):
                    self.cancel.check()
                    n = min(pos+size-offset,65536)
                    b[offset:offset+n] = bytes(n)
            else:
                _require(key not in out, "multiple")
                out[key] = b[pos+head:pos+size]
                if key == b"mdat" and root:
                    self.payload = (pos+head, pos+size)
            pos += size
        return out

    def table(self, b, width):
        count = _uint(b,4)
        _require(0 < count <= self.limits.max_frames and len(b) == 8+width*count, "table")
        return range(8,len(b),width)

    def series(self, b, count, *, composition=False):
        signed = _uint(b,0,1)
        _require(not signed or (composition and signed == 1), "timebase")
        values = []
        for p in self.table(b,8):
            n = _uint(b,p)
            delta = _uint(b,p+4,signed=bool(signed))
            _require(0 < n <= count-len(values) and (composition or delta > 0), "timebase")
            values.extend([delta]*n)
        _require(len(values) == count, "timebase")
        return values

    def samples(self, stbl):
        b = stbl[b"stsz"]
        n, count = _uint(b,4), _uint(b,8)
        _require(0 < count <= self.limits.max_frames, "limit")
        _require(len(b) == (12 if n else 12+count*4), "table")
        sizes = [n]*count if n else [_uint(b,i) for i in range(12,len(b),4)]
        _require(all(sizes), "table")
        _require((b"stco" in stbl) != (b"co64" in stbl))
        wide = b"co64" in stbl
        offsets = stbl[b"co64" if wide else b"stco"]
        step = 8 if wide else 4
        chunks = [_uint(offsets,i,step) for i in self.table(offsets,step)]
        layout = stbl[b"stsc"]
        rows = [unpack_from(">3I",layout,i) for i in self.table(layout,12)]
        _require(rows[0][0] == 1, "table")
        consumed = 0
        prev, limit = self.payload
        for j,(start,length,description) in enumerate(rows):
            self.cancel.check()
            stop = rows[j+1][0] if j+1<len(rows) else len(chunks)+1
            _require(description == 1 and 0 < start < stop <= len(chunks)+1 and length > 0, "table")
            for offset in chunks[start-1:stop-1]:
                _require(consumed+length <= count and prev <= offset < limit, "table")
                prev = offset+sum(sizes[consumed:consumed+length])
                consumed += length
                _require(prev <= limit, "truncated")
        _require(consumed == count, "table")
        return count

    def timeline(self, track, media, stbl, count):
        head = media[b"mdhd"]
        version = _uint(head,0,1)
        _require(version in (0,1), "timebase")
        scale = _uint(head,20 if version else 12)
        _require(scale > 0, "timebase")
        durations = self.series(stbl[b"stts"], count)
        offsets = (self.series(stbl[b"ctts"], count, composition=True)
                   if b"ctts" in stbl else [0]*count)
        start = 0
        if b"edts" in track:
            edit = self.boxes(track[b"edts"])[b"elst"]
            long = _uint(edit,0,1)
            _require(long in (0,1) and _uint(edit,4) == 1 and len(edit) == (28 if long else 20)
                     and _uint(edit,len(edit)-4) == 65536, "edit")
            start = _uint(edit,16 if long else 12,8 if long else 4,signed=True)
            _require(start >= 0, "edit")
        pts, clock = [], -start
        for delta, shift in zip(durations,offsets):
            pts.append((clock+shift,delta))
            clock += delta
        pts.sort()
        _require(pts[0][0] == 0 and all(x[0] < y[0] for x,y in zip(pts,pts[1:])), "timebase")

        def ns(t):
            return (t*1_000_000_000+scale//2)//scale

        timestamps = tuple(ns(t) for t,_ in pts)
        ends = (*timestamps[1:], ns(sum(durations)))
        _require(ends[-1] < 1 << 63 and all(e-s >= 1000 for s,e in zip(timestamps,ends)), "timebase")
        return timestamps, tuple(e-s for s,e in zip(timestamps,ends))

    def identify(self, stbl):
        table = stbl[b"stsd"]
        _require(_uint(table,4) == 1)
        boxes = self.boxes(table,8)
        _require(len(boxes) == 1)
        tag, body = next(iter(boxes.items()))
        _require(_uint(body,6,2) == 1, "external")
        width, height = _uint(body,24,2), _uint(body,26,2)
        self.limits.product(width,height,itemsize=8)
        _require(len(body) >= 78)
        body[42:74] = bytes(32)
        info = self.boxes(body,78)
        if b"pasp" in info:
            aspect = info[b"pasp"]
            _require(_uint(aspect,0) == _uint(aspect,4) > 0, "aspect")
        _require(not set(info).intersection({b"sinf",b"clap",b"sv3d",b"st3d"}), "unsupported")
        profile, level = 0, 0
        if tag in (b"avc1", b"avc3"):
            codec = "H264"
            params = info[b"avcC"]
            _require(len(params) >= 7 and params[0] == 1, "codec")
            profile, level = params[1], params[3]
        elif tag in (b"hvc1", b"hev1"):
            codec = "H265"
            params = info[b"hvcC"]
            _require(len(params) >= 23 and params[0] == 1, "codec")
            profile, level = params[1] & 31, params[12]
        elif tag == b"mp4v":
            codec = _es_codec(info[b"esds"])
        elif tag in (b"jpeg", b"mjpa"):
            codec = "MotionJPEG"
        else:
            raise MedicalError("video.codec")
        return codec, width, height, profile, level

    def index(self, raw):
        buffer = bytearray(raw)
        root = self.boxes(memoryview(buffer), root=True)
        _require(b"ftyp" in root and b"mdat" in root and b"moof" not in root)
        movie = self.boxes(root[b"moov"])
        _require(b"mvex" not in movie, "fragmented")
        track = self.boxes(movie[b"trak"])
        header = track[b"tkhd"]
        _require(len(header) >= 84 and header[0] in (0,1))
        matrix = unpack_from(">9i",header,52 if header[0] else 40)
        _require(matrix == (65536,0,0,0,65536,0,0,0,1<<30), "orientation")
        media = self.boxes(track[b"mdia"])
        _require(bytes(media[b"hdlr"][8:12]) == b"vide", "track")
        handler = media[b"hdlr"]
        _require(len(handler) <= 65536, "limit")
        handler[24:] = bytes(max(0,len(handler)-24))
        info = self.boxes(media[b"minf"])
        refs = self.boxes(info[b"dinf"])[b"dref"]
        _require(len(refs) == 20 and bytes(refs) == bytes.fromhex("00000000 00000001 0000000c 75726c20 00000001"), "external")
        stbl = self.boxes(info[b"stbl"])
        description = self.identify(stbl)
        count = self.samples(stbl)
        times, durations = self.timeline(track,media,stbl,count)
        self.cancel.check()
        return description, times, durations, bytes(buffer)


def _es_codec(desc):
    """仅读取单个视频 ES 的解码器类型，不跟随外部 URL。"""
    pos = 4
    for tag in (3,4):
        _require(_uint(desc,pos,1) == tag, "codec")
        size = 0
        for _ in range(4):
            pos += 1
            byte = _uint(desc,pos,1)
            size = size*128+(byte & 127)
            if not byte & 128:
                break
        else:
            raise MedicalError("video.codec")
        pos += 1
        _require(size >= 3 and pos+size <= len(desc), "codec")
        if tag == 3:
            _require(not desc[pos+2] & 0xe0, "external")
            pos += 3
    codec = {0x20:"MPEG4",0x6c:"MotionJPEG"}.get(desc[pos])
    _require(codec and desc[pos+1] >> 2 == 4, "codec")
    return codec


@dataclass(frozen=True, slots=True, eq=False)
class VideoTrack:
    """校验过的本地视频与显示时序。points 可直接交给 FrameNavigator。"""

    codec: str
    width: int
    height: int
    profile: int
    level: int
    points: tuple[FramePoint, ...]
    _stream: bytes = field(repr=False)
    _pts: tuple[int, ...] = field(repr=False)
    _metadata: object = field(repr=False)
    _timeout_ms: int = field(repr=False)


def _index(raw, limits, cancel):
    try:
        return _Boxes(limits,cancel).index(raw)
    except (KeyError, IndexError, StructError):
        raise MedicalError("video.container") from None


def open_video(source: SourceSet, token, *, key, name=None, revision=0, timed=True, numbers=None,
               cancel=None):
    """建立单轨视频索引。来源时间未经确认时传 timed=False，保留原帧编号。"""
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    raw = source.read(name,cancel=cancel)
    description, times, durations, raw = _index(raw,source.limits,cancel)
    if numbers is None:
        numbers = range(1,len(times)+1)
    _require(len(numbers) == len(times) and type(timed) is bool, "numbers")
    _require(all(type(n) is int and n >= 0 for n in numbers), "numbers")
    points = []
    for i,number in enumerate(numbers):
        step = numbers[i+1]-number if i+1 < len(numbers) else 1
        _require(step > 0, "numbers")
        # 只有宿主明确给出缺号时才按缺号保留空段，不从可变帧持续长度猜测丢帧。
        duration = durations[i]//step if timed else None
        points.append(FramePoint(DocumentRef(token,key,revision,"MP4",fields=(number,)), number,
                                 times[i] if timed else None, duration))
    points = tuple(points)
    FrameTrack(points)
    return VideoTrack(*description, points, raw, times, MappingProxyType({}), source.limits.timeout_ms)
