# -*- coding: utf-8 -*-
"""医疗视频读取器与手册测试共用的本地色块样片。"""

from pathlib import Path

from PySide6.QtCore import QEventLoop, QSize, QTimer, QUrl
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtMultimedia import (
    QMediaCaptureSession, QMediaFormat, QMediaRecorder, QVideoFrame, QVideoFrameFormat, QVideoFrameInput,
)
from shiboken6 import delete


FRAME_COUNT = 25
FRAME_US = 40_000


def encode(folder: Path, key: str) -> Path | None:
    """录制一秒视频。平台不具备编码能力时返回空，已开始的录制必须完整结束。"""
    path = folder / (key + ".mp4")
    session = QMediaCaptureSession()
    rec = QMediaRecorder(session)
    session.setRecorder(rec)
    fmt = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
    fmt.setVideoCodec(getattr(QMediaFormat.VideoCodec, key))
    rec.setMediaFormat(fmt)
    rec.setVideoFrameRate(25.0)
    rec.setVideoResolution(128, 96)
    rec.setQuality(QMediaRecorder.Quality.VeryHighQuality)
    rec.setAutoStop(True)
    rec.setOutputLocation(QUrl.fromLocalFile(str(path)))
    form = QVideoFrameFormat(QSize(128, 96), QVideoFrameFormat.PixelFormat.Format_BGRA8888)
    form.setStreamFrameRate(25)
    inp = QVideoFrameInput(form, session)
    session.setVideoFrameInput(inp)

    loop = QEventLoop()
    guard = QTimer(session)
    guard.setSingleShot(True)
    guard.timeout.connect(loop.quit)
    pace = QTimer(session)
    sent = 0

    def send():
        nonlocal sent
        # 一次只投递一帧。批量塞满队列后立即送结束标记，部分编码器会只写入前 10 帧。
        if sent == FRAME_COUNT:
            if inp.sendVideoFrame(QVideoFrame()):
                pace.stop()
            return
        image = QImage(128, 96, QImage.Format_ARGB32)
        image.fill(QColor(28 + sent * 7, 70, 130))
        painter = QPainter(image)
        painter.fillRect(0, 0, 32, 32, QColor(210, 35, 51))
        painter.end()
        frame = QVideoFrame(image)
        frame.setStartTime(sent * FRAME_US)
        frame.setEndTime((sent + 1) * FRAME_US)
        # 遇到背压，下一次仍提交相同帧号和时间戳。
        if inp.sendVideoFrame(frame):
            sent += 1

    pace.timeout.connect(send)
    rec.recorderStateChanged.connect(lambda state: loop.quit() if state == QMediaRecorder.StoppedState else None)
    rec.errorOccurred.connect(lambda *_: loop.quit())
    try:
        guard.start(9000)
        rec.record()
        if rec.error() == QMediaRecorder.NoError and rec.recorderState() != QMediaRecorder.StoppedState:
            pace.start(FRAME_US // 1000)
            loop.exec()
        if not sent and rec.error() != QMediaRecorder.NoError:
            return None
        assert guard.isActive() and not pace.isActive() and sent == FRAME_COUNT, (
            key, "样片未完整送达", sent, rec.errorString(),
        )
        assert rec.error() == QMediaRecorder.NoError and rec.recorderState() == QMediaRecorder.StoppedState, (
            key, "样片封装失败", rec.errorString(),
        )
        assert path.is_file() and path.stat().st_size, (key, "未写入视频文件")
        return path
    finally:
        pace.stop()
        guard.stop()
        if rec.recorderState() != QMediaRecorder.StoppedState:
            rec.stop()
            if rec.recorderState() != QMediaRecorder.StoppedState:
                guard.start(2200)
                loop.exec()
        delete(session)
