# -*- coding: utf-8 -*-
"""只在本地为指定论文的灰阶轴位视频生成可随机读取的完整亮度平面。"""

from hashlib import sha256
from pathlib import Path
import shutil
import sys
from tempfile import NamedTemporaryFile

import numpy as np
from PySide6.QtCore import QObject, QTimer, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtMultimedia import QMediaPlayer, QVideoFrame, QVideoFrameFormat, QVideoSink

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from demo.manual.examples.medical import _edlow_movie


class Reader(QObject):
    """仅处理校验过的无声单轨视频。按展示时间放置，缺失帧再次按时间定位。"""

    def __init__(self, sample, out):
        super().__init__()
        self.stream = out
        self.sample = sample
        self.digests = [None]*sample["count"]
        self.sink = QVideoSink(self)
        self.player = QMediaPlayer(self)
        self.player.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self.receive)
        self.player.errorOccurred.connect(self.fail)
        self.player.mediaStatusChanged.connect(self.status)
        self.retry = QTimer(self)
        self.retry.setSingleShot(True)
        self.retry.timeout.connect(self.recover)
        self.attempts = 0
        self.ended = False

    def start(self):
        self.player.setSource(QUrl.fromLocalFile(str(self.sample["movie"])))
        self.player.play()

    def fail(self, *_):
        if not self.ended:
            self.ended = True
            print("原始视频无法完整解码，未发布缓存。", file=sys.stderr)
            QGuiApplication.exit(1)

    def status(self, state):
        if state == QMediaPlayer.EndOfMedia and not self.ended:
            self.retry.start(200)

    def recover(self):
        if self.ended:
            return
        if None not in self.digests:
            self.complete()
            return
        if self.attempts >= 12:
            self.fail()
            return
        self.attempts += 1
        first = self.digests.index(None)
        self.player.setPosition(max(0, first-1)*1000//15)
        self.player.play()

    def receive(self, frame):
        if self.ended or not frame.isValid():
            return
        number = round(frame.startTime()*15/1_000_000)
        if (not 0 <= number < len(self.digests)
                or abs(frame.startTime()-round(number*1_000_000/15)) > 1
                or (frame.width(), frame.height()) != (1760, 1760)):
            self.fail()
            return
        if self.digests[number] is not None:
            return
        if not frame.map(QVideoFrame.ReadOnly):
            self.fail()
            return
        try:
            fmt = QVideoFrameFormat.PixelFormat
            if frame.pixelFormat() not in (fmt.Format_NV12, fmt.Format_YUV420P):
                raise ValueError("未验证的像素格式")
            for n in range(1, frame.planeCount()):
                width = 1760 if frame.planeCount() == 2 else 880
                if not np.all(self.plane(frame, n, 880, width) == 128):
                    raise ValueError("仅允许无彩色分量的原始影片")
            data = self.plane(frame, 0, 1760, 1760).tobytes()
            self.stream.seek(number*len(data))
            if self.stream.write(data) != len(data):
                raise OSError
            self.digests[number] = sha256(data).digest()
            if number % 150 == 0:
                print(f"已核验 {len(self.digests)-self.digests.count(None)} / {len(self.digests)}", flush=True)
        except (ValueError, TypeError, OSError, BufferError):
            self.fail()
        finally:
            frame.unmap()
        if not self.ended and None not in self.digests:
            self.complete()

    @staticmethod
    def plane(frame, i, height, width):
        pitch = frame.bytesPerLine(i)
        if pitch < width or len(frame.bits(i)) < pitch*height:
            raise ValueError("尺寸")
        return np.frombuffer(frame.bits(i), np.uint8, count=pitch*height).reshape(height, pitch)[:, :width]

    def complete(self):
        hashes = b"".join(self.digests)
        if sha256(hashes).hexdigest() != self.sample["index_sha"]:
            self.fail()
            return
        try:
            self.stream.seek(0, 2)
            if self.stream.write(hashes) != len(hashes):
                raise OSError
            self.stream.flush()
        except OSError:
            self.fail()
            return
        self.ended = True
        QGuiApplication.exit(0)


def main():
    app = QGuiApplication([])
    sample = _edlow_movie(ROOT)
    sample["verify"]()
    output = sample["path"]
    if output.parent.resolve() != output.parent or output.is_symlink():
        raise ValueError("缓存路径异常")
    output.parent.mkdir(exist_ok=True)
    if output.exists():
        sample["load"](None)
        print("已存在经过校验的索引。")
        return 0
    if shutil.disk_usage(output.parent).free < sample["count"]*(1760*1760+32):
        raise OSError("磁盘剩余空间不足")
    part = NamedTemporaryFile(dir=output.parent, suffix=".partial", delete=False)
    try:
        with part:
            reader = Reader(sample, part)
            guard = QTimer(reader)
            guard.setSingleShot(True)
            guard.timeout.connect(reader.fail)
            guard.start(240000)
            QTimer.singleShot(0, reader, reader.start)
            result = app.exec()
            reader.player.stop()
            reader.player.setSource(QUrl())
            if result or not reader.ended or None in reader.digests:
                return 1
        Path(part.name).replace(output)
        print("已完成 1170 帧与索引核验，数据仅保存在本地。")
        return 0
    finally:
        Path(part.name).unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError):
        sys.exit("请检查原件、缓存目录、可用空间和文件权限。")
