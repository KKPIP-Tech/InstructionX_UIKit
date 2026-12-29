# -*- coding: utf-8 -*-
"""封装视频单片、时序、颜色和局部标定。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import Qt, QEvent, QPointF, QRectF
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shiboken6 import delete
from InstructionX_UIKit import ThemeManager
app = QApplication.instance() or QApplication([])
theme = ThemeManager.instance()
theme.apply(app)
theme.set_mode('light')


def settle(ms=40):
    QTest.qWait(ms)
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def expose(w, width=860, height=472):
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    w.setWindowFlag(Qt.WindowTransparentForInput)
    w.resize(width, height)
    w.show()
    settle(120)


def dispose(w):
    w.close()
    delete(w)
    settle()

from struct import pack

import numpy as np

from InstructionX_UIKit.medical import (
    CancelToken, Limits, MedicalError, SourceSet, SourceToken, read_dicom, read_dicom_frame,
)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

def element(tag, vr, data, *, implicit=False):
    if vr in ("US", "SS", "UL") and type(data) is int:
        data = pack({"US": "<H", "SS": "<h", "UL": "<I"}[vr], data)
    if isinstance(data, str):
        data = data.encode()
    if len(data) % 2:
        data += b"\x00" if vr in ("UI", "OB") else b" "
    prefix = pack("<HH", tag >> 16, tag & 65535)
    if implicit:
        return prefix+pack("<I", len(data))+data
    size = (b"\0\0"+pack("<I", len(data)) if vr in ("SQ", "OW", "OB", "OV", "UN", "UT")
            else pack("<H", len(data)))
    return prefix+vr.encode()+size+data


def item(data):
    return pack("<HHI", 0xfffe, 0xe000, len(data)) + data


def part10(body, syntax="1.2.840.10008.1.2.1"):
    return bytes(128)+b"DICM"+element(0x00020010, "UI", syntax)+body



rle = "1.2.840.10008.1.2.5"
jpeg = "1.2.840.10008.1.2.4."
token = SourceToken("codec", 1)


def document(parts, *, bot=b"", frames=1, syntax=rle, extra=b"", rows=2, cols=3, bits=16, depth=12,
             signed=1, photo="MONOCHROME2", planar=0, limits=None, plain=None):
    color = not photo.startswith("MONOCHROME")
    body = (element(0x00080018, "UI", "1.2.3")+element(0x00280008, "IS", str(frames))
            +element(0x00280002, "US", 3 if color else 1)+element(0x00280004, "CS", photo)
            +element(0x00280010, "US", rows)+element(0x00280011, "US", cols)
            +element(0x00280100, "US", bits)+element(0x00280101, "US", depth)
            +element(0x00280102, "US", depth-1)+element(0x00280103, "US", signed)+extra)
    if color:
        body += element(0x00280006, "US", planar)
    if plain is None:
        body += pack("<HH4sI", 0x7fe0, 0x10, b"OB\0\0", 0xffffffff)+item(bot)
        body += b"".join(item(s+b"\0"*(len(s)%2)) for s in parts)
        body += pack("<HHI", 0xfffe, 0xe0dd, 0)
    else:
        body += element(0x7fe00010, "OB", plain)
        syntax = "1.2.840.10008.1.2.1"
    return read_dicom(SourceSet({"scan":part10(body, syntax)}, limits=limits))


def pixels(doc, n=0, **opts):
    return read_dicom_frame(doc, token, index=n, **opts).pixels

def region(x=1, last=8, unit=3, scale=.02):
    return item(element(0x00186012, "US", 1)+element(0x00186024, "US", 3)
                +element(0x00186026, "US", unit)
                +element(0x00186018, "UL", x)+element(0x0018601a, "UL", 2)
                +element(0x0018601c, "UL", last)+element(0x0018601e, "UL", 10)
                +element(0x0018602c, "FD", pack("<d", scale))+element(0x0018602e, "FD", pack("<d", -.05)))


def timing(t, value):
    return element(0x00280009, "AT", pack("<HH", 0x18, t))+element(0x00180000+t, "DS", value)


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


from InstructionX_UIKit.medical import (
    open_dicom_video, VideoFrameReader, cine_points, image_annotation, measure_image,
)
from PySide6.QtCore import QEventLoop, QTimer


def video(raw, *, syntax="102", photo="YBR_PARTIAL_420", mod="US", stamp="40", count=25,
          wide=128, storage=None, split=False, extra=b""):
    uid = storage or "1.2.840.10008.5.1.4.1.1."+("3.1" if mod == "US" else "77.1.1.1")
    return document([raw[:64],raw[64:]] if split else [raw],syntax=jpeg+syntax,
                    photo=photo,frames=count,rows=96,cols=wide,bits=8,depth=8,signed=0,
                    extra=element(0x00080016,"UI",uid)+element(0x00080060,"CS",mod)
                    +(timing(0x1063,stamp) if stamp else b"")
                    +(element(0x00186011,"SQ",region()) if mod == "US" else b"")+extra)


def load(data, **options):
    return open_dicom_video(video(data,**options),token)

h264 = movie()
assert load(h264).points == cine_points(video(h264),token)
for uid,key,profile,level in (("102",b"avc1",100,41),("104",b"avc1",100,42),("107",b"hvc1",1,153)):
    track = load(movie(key=key,profile=profile,level=level),syntax=uid,mod="ES",stamp=None)
    assert track._metadata["time_source"] == "MP4"
    assert track.points[15].timestamp_ns-track.points[9].timestamp_ns == 240_000_000
    assert track.points[15].ref.fields == (16,)
for args,code in ((dict(photo="RGB"),"video.color"), (dict(count=26),"video.dimensions"),
                  (dict(wide=126),"video.dimensions"),(dict(stamp="42"),"video.timebase"),
                  (dict(syntax="107"),"video.codec"),(dict(syntax="106"),"dicom.no_decoder"),
                  (dict(extra=element(0x00282110,"CS","00")),"video.color"),
                  (dict(mod="CT"),"dicom.modality"),(dict(split=True),"dicom.fragment")):
    rejects(lambda:load(h264,**args),code)
rejects(lambda:load(h264[:-10]),"video.container")
rejects(lambda:open_dicom_video(video(h264,mod="ES"),token,verified_geometry=True),"video.geometry")
rejects(lambda:open_dicom_video(video(h264),token,verified_geometry=1),"video.geometry")
print("通过视频传输语法、时间、颜色、片段、尺度授权和禁止跨用途")
folder = os.environ.get("UIKIT_VIDEO_REFERENCES")
if not folder:
    print("[跳过] 未配置独立视频样本，未核对外部影片像素")
    raise SystemExit(0)
for uid,level,mod in (("102","4.1","US"),("104","4.2","ES"),("107","5.1","US")):
    raw = (Path(folder)/("clip"+level+".mp4")).read_bytes()
    doc = video(raw,syntax=uid,mod=mod)
    track = open_dicom_video(doc,token,verified_geometry=mod=="US")
    reader = VideoFrameReader(track)
    loop = QEventLoop()
    guard = QTimer()
    guard.setSingleShot(True)
    guard.timeout.connect(loop.quit)
    ready,failed = [],[]
    reader.frame_ready.connect(lambda i,f: (ready.append(f),loop.quit()))
    reader.failed.connect(lambda i,e: (failed.append(e),loop.quit()))
    for i in (9,15):
        guard.start(6000)
        reader.request(dict(index=i,ticket=i,ref=track.points[i].ref))
        loop.exec()
        assert guard.isActive() and not failed, (uid,failed)
        current=ready[-1]
        assert current.ref == cine_points(doc,token)[i].ref
        assert not current.allows("probe") and current.dimensions["modality"]==mod
        assert max(abs(current.pixels[14,10].astype(int)-[210,35,51])) < 10
        assert max(abs(current.pixels[66,95].astype(int)-[28+7*i,70,130])) < 10
    assert ready[1].timestamp_ns-ready[0].timestamp_ns == 240_000_000
    if mod=="US":
        line = image_annotation(ready[0],"line","line",[(1,2),(4,6)])
        assert measure_image(ready[0],line)["unit"]=="mm"
        rejects(lambda:measure_image(ready[1],line),"annotation.source")
        other = image_annotation(ready[0],"out","line",[(1,2),(9,6)])
        assert measure_image(ready[0],other)["unit"]=="px"
    else:
        assert not current.allows("geometry") and not current.dimensions["regions"]
    reader.close()
    delete(reader)
    settle(20)
    print("通过独立影片色块、时基、逐帧引用和区域标定",uid)
