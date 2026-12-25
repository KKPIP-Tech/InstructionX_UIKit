# -*- coding: utf-8 -*-
"""原生编解码器的逐帧显示、标注、时间和取消。"""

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


def drive(v):
    loop = QEventLoop()
    guard = QTimer()
    guard.setSingleShot(True)
    guard.timeout.connect(loop.quit)
    events, errors = [], []
    nav, view = FrameNavigator(), ImageViewport()
    layer = AnnotationLayer(view)
    reader = VideoFrameReader(v,nav)
    def ready(ticket, frame):
        if nav.present_frame(ticket,frame.ref):
            view.set_document(frame)
            events.append(frame)
        loop.quit()
    reader.frame_ready.connect(ready)
    reader.failed.connect(lambda ticket,code: (errors.append((ticket,code)),loop.quit()))
    nav.frame_requested.connect(reader.request)
    nav.set_document(v.points)
    nav.seek(10)
    def wait(n):
        guard.start(6200)
        if not events or events[-1].ref != v.points[n-1].ref:
            loop.exec()
        assert not errors and guard.isActive() and events, (v.codec, errors, n)
        current = events[-1]
        assert current.ref == v.points[n-1].ref and current.timestamp_ns == v.points[n-1].timestamp_ns
        assert current.pixels.shape == (96,128,3) and not current.allows("probe")
        assert max(abs(current.pixels[12,12].astype(int)-[210,35,51])) < 12
        assert max(abs(current.pixels[51,86].astype(int)-[28+7*(n-1),70,130])) < 12
        assert current.dimensions["codec"] == v.codec and not current.pixels.flags.writeable
        return current
    try:
        frozen = wait(10)
        nav.freeze()
        line = image_annotation(frozen,"mark","arrow",[(10,10),(80,60)])
        layer.set_annotations([line])
        assert layer.items() == (line,)
        nav.step(6)
        second = wait(16)
        assert not layer.items() and layer.unresolved()["mark"] == "annotation.source"
        if frozen.timestamp_ns is not None:
            assert second.timestamp_ns-frozen.timestamp_ns == 240_000_000
        else:
            assert not nav.state()["timed"] and second.timestamp_ns is None
        for n in (3,21,1,10):
            nav.seek(n)
        wait(10)
        assert layer.items() == (line,)
        nav.seek(25)
        wait(25)
        nav.seek(1)
        wait(1)
        rejects(lambda: reader.request(dict(ticket=101,ref=frozen.ref,index=8)), "video.request")
        cancel = CancelToken()
        cancel.cancel()
        reader.request(dict(ticket=102,ref=frozen.ref,index=9),cancel=cancel)
        assert errors.pop() == (102,"cancelled")
        reader.request(dict(ticket=103,ref=frozen.ref,index=9))
        reader.close()
        rejects(lambda: reader.request(dict(ticket=104,ref=frozen.ref,index=9)), "video.request")
        settle(70)
        assert not errors and events[-1].ref == v.points[0].ref
    finally:
        reader.close()
        dispose(view)
        dispose(nav)


with TemporaryDirectory() as folder:
    keys = []
    for key in ("H264","MPEG4","MotionJPEG"):
        codec = getattr(QMediaFormat.VideoCodec,key)
        if not all(codec in QMediaFormat().supportedVideoCodecs(mode)
                   for mode in (QMediaFormat.Decode,QMediaFormat.Encode)):
            print("平台缺少编码或解码能力，未核验",key)
            continue
        path = encode(Path(folder),key)
        if path is None:
            print("平台未能生成当前编码样本",key)
            continue
        original = path.read_bytes()
        tagged = original.replace(b"VideoHandler",b"PRIVATE_USER").replace(b"Lavf61",b"HIDDEN")
        movie = open_video(SourceSet({"v.mp4":tagged}), SourceToken(key,2), key="cine", timed=key!="MotionJPEG")
        assert b"PRIVATE_USER" not in movie._stream and b"HIDDEN" not in movie._stream
        assert original == path.read_bytes()
        assert movie.codec == key
        drive(movie)
        keys.append(key)
        print("通过逐帧色块、精确定位、取消与冻结标注",key)
    if os.getenv("UIKIT_VIDEO_REQUIRED"):
        assert len(keys)==3,keys
