# -*- coding: utf-8 -*-
"""视频显示时间基索引、边界和来源限制。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from struct import pack
from InstructionX_UIKit.medical import (
    CancelToken, Limits, MedicalError, SourceSet, SourceToken, open_video,
)
from InstructionX_UIKit.medical._frame_track import FrameTrack


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


def box(tag, data):
    return pack(">I4s",8+len(data),tag) + data


def movie(*, key=b"avc1", profile=100, level=41, references=1, layout=1, shift=None,
          deltas=None, rotation=False, count=25, width=128, height=96):
    # 人工样本表仅用于结构检查。实际像素由单独的 Qt 解码回归核对。
    head = box(b"ftyp", b"isom"+bytes(4)+b"isom")
    payload = box(b"mdat", bytes(count*2))
    f = bytes(4)
    one = pack(">I",1)
    matrix = pack(">9i", 65536, int(rotation), 0, 0, 65536, 0, 0, 0, 1 << 30)
    tkhd = box(b"tkhd", bytes(40)+matrix+bytes(8))
    refs = box(b"dinf",box(b"dref",f+one+box(b"url ",pack(">I",references))))
    mdhd = box(b"mdhd",bytes(12)+pack(">2I",1000,40*count)+bytes(4))
    desc = bytes(6)+pack(">H",1)+bytes(16)+pack(">HH",width,height)+bytes(50)
    config = box(b"avcC",bytes((1,profile,0,level,255,225,0))) if key == b"avc1" else (
        box(b"hvcC",bytes((1,profile))+bytes(10)+bytes([level])+bytes(10)))
    stsd = box(b"stsd",f+one+box(key,desc+config))
    stsz = box(b"stsz",f+pack(">II",2,count))
    stsc = box(b"stsc",f+one+pack(">III",1,count,layout))
    stco = box(b"stco",f+one+pack(">I",len(head)+8))
    stts = box(b"stts",f+one+pack(">II",count,40)) if deltas is None else box(
        b"stts", f+pack(">I",len(deltas))+b"".join(pack(">II",1,n) for n in deltas))
    ctts = b"" if shift is None else box(b"ctts",b"\1"+bytes(3)+pack(">I",count)
                              +b"".join(pack(">Ii",1,v) for v in shift))
    table = box(b"stbl",stsd+stsz+stsc+stco+stts+ctts)
    media = box(b"mdia",mdhd+box(b"hdlr",bytes(8)+b"vide")+box(b"minf",refs+table))
    return head+payload+box(b"moov",box(b"trak",tkhd+media))

token = SourceToken("local",2)

def track(raw=None, *, limits=None, **kwargs):
    return open_video(SourceSet({"local.mp4":raw or movie()},limits=limits),token,key="track",**kwargs)


v = track()
assert (v.codec,v.width,v.height,v.level) == ("H264",128,96,41)
assert v.points[15].timestamp_ns-v.points[9].timestamp_ns == 240_000_000
assert v.points[9].ref.fields == (10,) and v.points[15].ref.fields == (16,)
assert not FrameTrack(track(timed=False).points).timed
assert track(movie(key=b"hvc1",profile=1,level=153)).codec == "H265"
gap = FrameTrack(track(movie(count=3,deltas=[40,80,40]),numbers=[1,2,4]).points)
assert gap.starts == (0,40_000_000,120_000_000)
assert gap.at(80_000_000) is None and gap.number_at(80_000_000) == 3
pts = track(movie(count=3,shift=(0,40,-40))).points
assert [p.timestamp_ns for p in pts] == [0,40_000_000,80_000_000]
for args,error in ((dict(key=b"zzzz"),"codec"),(dict(references=0),"external"),
                   (dict(layout=2),"table"),(dict(rotation=True),"orientation"),
                   (dict(count=3,shift=[0,40,0]),"timebase")):
    rejects(lambda: track(movie(**args)), "video."+error)
rejects(lambda: track(movie()[:-10]),"video.container")
rejects(lambda: track(limits=Limits(max_frames=24)),"video.limit")
rejects(lambda: track(limits=Limits(decoded_bytes=100)),"limit")
rejects(lambda: track(numbers=[1]*25),"video.numbers")
c = CancelToken()
c.cancel()
rejects(lambda: track(cancel=c),"cancelled")
print("通过视频单轨、显示顺序、时钟、缺帧空段、外部引用封锁和输入预算")
