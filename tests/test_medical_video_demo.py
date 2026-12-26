# -*- coding: utf-8 -*-
"""帧导航手册用原生媒体读取本地视频，验证定位与切换。"""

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

from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from PySide6.QtCore import QEventLoop, QUrl, QTimer, QSize
from PySide6.QtGui import QImage, QColor, QPainter
from PySide6.QtMultimedia import (
    QMediaCaptureSession, QMediaRecorder, QVideoFrame, QVideoFrameFormat, QVideoFrameInput, QMediaFormat,
)
from InstructionX_UIKit.medical import (
    SourceSet, SourceToken, open_video, VideoFrameReader, CancelToken, MedicalError,
    AnnotationLayer, FrameNavigator, ImageViewport, image_annotation,
)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


def encode(folder, key):
    path = folder/(key+".mp4")
    session = QMediaCaptureSession()
    rec = QMediaRecorder(session)
    session.setRecorder(rec)
    fmt = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
    fmt.setVideoCodec(getattr(QMediaFormat.VideoCodec,key))
    rec.setMediaFormat(fmt)
    rec.setVideoFrameRate(25.0)
    rec.setVideoResolution(128,96)
    rec.setQuality(QMediaRecorder.Quality.VeryHighQuality)
    rec.setAutoStop(True)
    rec.setOutputLocation(QUrl.fromLocalFile(str(path)))
    form = QVideoFrameFormat(QSize(128,96),QVideoFrameFormat.PixelFormat.Format_BGRA8888)
    form.setStreamFrameRate(25)
    inp = QVideoFrameInput(form,session)
    session.setVideoFrameInput(inp)
    i = 0
    def send():
        nonlocal i
        while i<=25:
            if i == 25:
                if inp.sendVideoFrame(QVideoFrame()):
                    i += 1
                return
            image = QImage(128,96,QImage.Format_ARGB32)
            image.fill(QColor(28+i*7,70,130))
            painter = QPainter(image)
            painter.fillRect(0,0,32,32,QColor(210,35,51))
            painter.end()
            frame = QVideoFrame(image)
            frame.setStartTime(i*40000)
            frame.setEndTime((i+1)*40000)
            if not inp.sendVideoFrame(frame):
                return
            i += 1
    loop = QEventLoop()
    guard = QTimer()
    guard.setSingleShot(True)
    guard.timeout.connect(loop.quit)
    inp.readyToSendVideoFrame.connect(send)
    rec.recorderStateChanged.connect(lambda state: loop.quit() if state == QMediaRecorder.StoppedState else None)
    rec.errorOccurred.connect(lambda *_: loop.quit())
    guard.start(9000)
    rec.record()
    if rec.error() == QMediaRecorder.NoError and rec.recorderState() != QMediaRecorder.StoppedState:
        loop.exec()
    ok = i == 26 and guard.isActive() and rec.error() == QMediaRecorder.NoError
    rec.stop()
    if rec.recorderState() != QMediaRecorder.StoppedState:
        guard.start(2200)
        loop.exec()
    delete(session)
    settle(40)
    return path if ok and path.exists() else None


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


def video(raw, *, syntax="102", photo="YBR_PARTIAL_420", mod="US", stamp="40", count=25,
          wide=128, storage=None, split=False, extra=b""):
    uid = storage or "1.2.840.10008.5.1.4.1.1."+("3.1" if mod == "US" else "77.1.1.1")
    return document([raw[:64],raw[64:]] if split else [raw],syntax=jpeg+syntax,
                    photo=photo,frames=count,rows=96,cols=wide,bits=8,depth=8,signed=0,
                    extra=element(0x00080016,"UI",uid)+element(0x00080060,"CS",mod)
                    +(timing(0x1063,stamp) if stamp else b"")
                    +(element(0x00186011,"SQ",region()) if mod == "US" else b"")+extra)


from demo.manual.examples import lessons
from time import monotonic,sleep

key="medical_frame_navigator"
namespace={"__name__":"example"}
exec(compile(lessons()[key].source(runnable=True),key,"exec"),namespace)

with TemporaryDirectory() as directory:
    applet=namespace[key](root=directory)
    expose(applet,940,654)
    panel=applet.view
    nav=panel.nav

    def wait(n):
        end=monotonic()+7
        while monotonic()<end:
            pause()
            state=nav.state()
            if not applet.task and panel.image.frame is not None and state["displayed"] and not state["pending"]:
                if state["displayed"].number==n and state["cursor"]==n:
                    break
        assert state["displayed"] and state["displayed"].number==n,(n,state,applet.status.text())
        f=panel.image.frame
        assert f.ref==state["displayed"].ref and f.timestamp_ns==(n-1)*40000000
        assert f.pixels.shape==(96,128,3) and f.probe(1,2) is None
        assert max(abs(f.pixels[66,95].astype(int)-[28+7*(n-1),70,130]))<16

    def pause():
        sleep(.008)
        settle(12)

    def drive(path):
        applet.read(str(path))
        wait(1)
        assert panel.video and panel.image.frame.ref.token.source_id=="manual"
        nav.seek(23)
        nav.seek(9)
        nav.seek(13)
        wait(13)
        panel.image.set_frame_index(7)
        wait(8)
        nav.seek(12)
        applet.hide()
        pause()
        applet.show()
        wait(12)
        now=monotonic()
        logs=[]
        def capture(state):
            if state["ref"]:
                logs.append(state["index"])
        panel.image.frame_changed.connect(capture)
        nav.play()
        while monotonic()-now<.7:
            pause()
        nav.freeze()
        pause()
        panel.image.frame_changed.disconnect(capture)
        assert len(logs)>=2,(logs,nav.state())
        assert panel.image.frame.ref==nav.state()["displayed"].ref
        nav.seek(15)
        wait(15)
        nav.seek(25)
        applet.read(str(Path(directory)/"absent"))
        end=monotonic()+2
        while applet.task and monotonic()<end:
            pause()
        assert panel.video is None and panel.image.frame is None and not nav.state()["newest"]
        print("逐帧、快速切换、恢复、播放、旧画面清空通过",path.suffix,len(logs))

    done=0
    for name in ("H264","MPEG4","MotionJPEG"):
        codec=getattr(QMediaFormat.VideoCodec,name)
        if not all(codec in QMediaFormat().supportedVideoCodecs(m)
                   for m in (QMediaFormat.Decode,QMediaFormat.Encode)):
            continue
        path=encode(Path(directory),name)
        if path:
            drive(path)
            done+=1
            break
    if folder:=os.getenv("UIKIT_VIDEO_REFERENCES"):
        doc=video((Path(folder)/"clip4.1.mp4").read_bytes())
        path=Path(directory)/"local.dcm"
        path.write_bytes(doc.source.read())
        drive(path)
    if not done:
        print("本平台未提供自编码样本")
        assert not os.getenv("UIKIT_VIDEO_REQUIRED")
    dispose(applet)
from tests.medical_inputs import complete, sample_root
from unittest.mock import patch
base = sample_root()
movie = namespace["_edlow_movie"](base)
if complete(movie["movie"]):
    # 保留本机索引，直接走只有 MP4 的实际入口，与外部解码器对照组无关。
    print("本机原件 轴位视频")
    with patch.dict(namespace, {"_edlow_movie": lambda root: dict(movie, path=movie["path"].with_suffix(".absent"))}):
        w = namespace[key](root=base)
        expose(w, 946, 590)
        end = monotonic()+20
        while monotonic()<end and (w.task or w.view.image.frame is None):
            pause()
        assert w.view.image.frame is not None, w.status.text()
        assert w.view.image.frame.pixels.shape == (1760, 1760, 3)
        assert w.view.nav.state()["displayed"].number == 1
        w.view.nav.seek(586)
        while monotonic()<end and w.view.nav.state()["pending"]:
            pause()
        assert w.view.nav.state()["displayed"].number == 586
        assert w.view.image.frame.timestamp_ns == 39000000000
        w.view.close_video()
        dispose(w)
        print("无缓存直接读取原始高清轴位视频通过")
else:
    print("未提供轴位视频。导航、换帧与时基由独立生成的测试帧覆盖。")
