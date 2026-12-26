# -*- coding: utf-8 -*-
"""基于原生 Qt Multimedia 的逐帧读取。只交付与源索引及当前请求匹配的完整帧。"""

import numpy as np
from PySide6.QtCore import QBuffer, QIODevice, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import (
    QMediaFormat, QMediaMetaData, QMediaPlayer, QVideoFrame, QVideoFrameFormat, QVideoSink,
)

from .documents import FrameRef
from .source import CancelToken, MedicalError
from .video import VideoTrack


def _frame(track, i, image):
    fmt = image.surfaceFormat()
    if (image.width(), image.height()) != (track.width, track.height):
        raise MedicalError("video.dimensions")
    crop = fmt.viewport()
    if (image.mirrored() or fmt.isMirrored() or fmt.rotation().value or image.rotation().value
            or (crop.x(),crop.y(),crop.width(),crop.height()) != (0,0,track.width,track.height)):
        raise MedicalError("video.orientation")
    transfer = QVideoFrameFormat.ColorTransfer
    if fmt.colorTransfer() in (transfer.ColorTransfer_ST2084,transfer.ColorTransfer_STD_B67):
        raise MedicalError("video.hdr")
    if (track._metadata.get("original_photometric") == "YBR_PARTIAL_420"
            and fmt.colorRange() == QVideoFrameFormat.ColorRange.ColorRange_Full):
        raise MedicalError("video.color")
    picture = image.toImage().convertToFormat(QImage.Format_RGB888)
    if picture.isNull() or (picture.width(),picture.height()) != (track.width,track.height):
        raise MedicalError("video.decode")
    row = np.frombuffer(picture.constBits(),np.uint8).reshape(track.height,picture.bytesPerLine())
    rgb = row[:,:track.width*3].reshape(track.height,track.width,3)
    point = track.points[i]
    dims = dict(track._metadata, codec=track.codec, frame=point.number, frames=len(track.points),
                duration_ns=point.duration_ns, lossy=True, quantitative=False,
                color_range=fmt.colorRange().name, color_space=fmt.colorSpace().name,
                color_transfer=fmt.colorTransfer().name, source_format=image.pixelFormat().name)
    return FrameRef(point.ref,rgb,dimensions=dims,photometric="RGB",timestamp_ns=point.timestamp_ns)


class VideoFrameReader(QObject):
    """每个来源一个读取器。接收帧导航器请求，返回票号和精确的帧引用。"""

    frame_ready = Signal(object, object)
    failed = Signal(object, str)

    def __init__(self, track: VideoTrack, parent=None):
        super().__init__(parent)
        if not isinstance(track, VideoTrack):
            raise MedicalError("video.track")
        self._track = track
        self._current = None
        self._loaded = self._closing = self._started = False
        self._reader = QMediaPlayer(self)
        self._input = QBuffer(self._reader)
        self._sink = QVideoSink(self._reader)
        self._reader.setVideoSink(self._sink)
        self._sink.videoFrameChanged.connect(self._receive)
        self._reader.mediaStatusChanged.connect(self._status)
        self._reader.errorOccurred.connect(self._error)
        self._watch = QTimer(self)
        self._watch.setInterval(40)
        self._watch.timeout.connect(self._check)
        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.timeout.connect(self._seek)
        self._codec = getattr(QMediaFormat.VideoCodec, track.codec, None)
        self._available = self._codec in QMediaFormat().supportedVideoCodecs(QMediaFormat.Decode)

    @Slot(object)
    def request(self, request, *, cancel=None):
        """一次只保留最后一项，禁止使用另一来源或旧修订的票据。"""
        index = request.get("index") if isinstance(request,dict) else None
        if (self._closing or type(index) is not int or not 0 <= index < len(self._track.points)
                or self._track.points[index].ref != request.get("ref") or "ticket" not in request):
            raise MedicalError("video.request")
        self.cancel()
        self._attempt = 0
        self._current = (request["ticket"], index, cancel or CancelToken(self._track._timeout_ms))
        self._deadline = CancelToken(self._track._timeout_ms)
        if not self._check():
            return
        if not self._available:
            self._fail("video.no_decoder")
            return
        self._watch.start()
        if self._loaded:
            self._seek()
        elif not self._started:
            self._started = True
            self._input.setData(self._track._stream)
            if not self._input.open(QIODevice.ReadOnly):
                self._fail("video.source")
                return
            self._reader.setSourceDevice(self._input, QUrl())

    def _check(self):
        if self._current is None:
            return False
        try:
            self._current[2].check()
            self._deadline.check()
        except MedicalError as exc:
            self._fail(exc.code)
            return False
        return True

    def _seek(self):
        if not self._loaded or not self._check():
            return
        self._attempt += 1
        if self._attempt > 4:
            self._fail("video.missing_frame")
            return
        ns = self._track._pts[self._current[1]]
        # 解码器可以先返回关键帧。重试向前少量预取，仍然逐帧核实时间戳。
        lead = (0, 60, 180, 400)[self._attempt-1]
        request = self._current
        self._reader.setPosition(max(0,ns//1_000_000-lead))
        if self._current is request:
            self._reader.play()

    def _status(self, state):
        if self._closing:
            return
        if state == QMediaPlayer.LoadedMedia and not self._loaded:
            tracks = self._reader.videoTracks()
            codec = tracks[0].value(QMediaMetaData.Key.VideoCodec) if len(tracks) == 1 else None
            if codec != self._codec or not self._reader.isSeekable():
                self._available = False
                self._fail("video.codec")
                return
            self._loaded = True
            self._seek()
        elif state == QMediaPlayer.EndOfMedia and self._current:
            self._retry.start(35)
        elif state == QMediaPlayer.InvalidMedia:
            self._error()

    def _error(self, *_):
        if self._closing:
            return
        self._available = False
        self._fail("video.decode")

    @Slot(QVideoFrame)
    def _receive(self, image):
        if not image.isValid() or not self._check() or not self._loaded:
            return
        ticket, i, _ = self._current
        pos = image.startTime()
        if pos < 0:
            self._fail("video.timestamp")
            return
        drift = pos*1000-self._track._pts[i]
        if abs(drift) > 1000 or (i and abs(pos*1000-self._track._pts[i-1]) <= abs(drift)) or (
                i+1 < len(self._track.points) and abs(pos*1000-self._track._pts[i+1]) <= abs(drift)):
            if drift > 0 and not self._retry.isActive():
                self._retry.start(20)
            return
        try:
            frame = _frame(self._track,i,image)
        except MedicalError as exc:
            self._fail(exc.code)
            return
        if self._check():
            self.cancel()
            self.frame_ready.emit(ticket,frame)

    def _fail(self, code):
        if self._current:
            ticket = self._current[0]
            self.cancel()
            self.failed.emit(ticket,code)

    @Slot()
    def cancel(self):
        """撤销当前请求，不再发布该帧。"""
        self._current = None
        self._watch.stop()
        self._retry.stop()
        if self._loaded and self._reader.isPlaying():
            self._reader.pause()

    @Slot()
    def close(self):
        """停止解码，释放压缩载荷。换源应创建新的读取器。"""
        if not self._closing:
            self._closing = True
            self.cancel()
            self._reader.stop()
            self._reader.setSource(QUrl())
            self._reader.setVideoSink(None)
            self._input.close()
            self._input.setData(b"")
            self._track = None
