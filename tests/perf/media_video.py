# -*- coding: utf-8 -*-
"""动态 4K 测试帧。只由测试宿主产生，源内容按时间戳滚动，绝不调用 readback 生产下一帧。"""

from fractions import Fraction
from math import cos, sin
from threading import Event, Lock, Thread
from time import perf_counter_ns as now, sleep

import numpy as np
from PySide6.QtCore import QObject, Qt, Signal, Slot
from PySide6.QtGui import QImage

from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaFrame, NV12
from tests.perf.medical_display import NS, UHD
from tests.perf.qt_frame_probe import device_info


class Scroll:
    """静态测试卡之外有持续运动的明度、色度条纹。使用按帧偏移的完整独立像素数组。"""

    def __init__(self, nv12):
        self.nv12 = nv12
        w, h = UHD
        x = np.arange(w, dtype=np.float32)/w
        if nv12:
            y = np.empty((h+960, w), np.uint8)
            uv = np.empty(((h+960)//2, w//2, 2), np.uint8)
            for i in range(960):
                y[i] = 120+60*np.sin(19*x+i*.006545)+36*sin(i*.02618)
                if not i % 2:
                    uv[i//2, :, 0] = 128+46*np.sin(8*x[::2]+i*.01309)
                    uv[i//2, :, 1] = 128+54*np.cos(8*x[::2]-i*.006545)
            for r in (y, uv):
                n = 960 if r is y else 480
                for i in range(n, len(r), n):
                    r[i:i+n] = r[:min(n, len(r)-i)]
            self.base, self.chroma = y.tobytes(), uv.tobytes()
        else:
            data = QImage(w, h+960, QImage.Format_RGBA8888)
            p = np.frombuffer(data.bits(), np.uint8).reshape(h+960, w, 4)
            for i in range(960):
                p[i, :, 0] = 124+90*np.sin(12*x+i*.01309)
                p[i, :, 1] = 129+60*np.cos(17*x+i*.006545)+24*sin(i*.02618)
                p[i, :, 2] = 121+67*np.sin(16*x-i*.006545)+45*cos(i*.01309)
                p[i, :, 3] = 255
            for i in range(960, len(p), 960):
                p[i:i+960] = p[:min(960, len(p)-i)]
            self.base = data

    def frame(self, index):
        w, h = UHD
        offset = (index*14) % 960
        if self.nv12:
            a, b = w*offset, w*(offset+h)
            # 与 RGBA8 使用相同的只读行窗口。Y 和 UV 在每一帧均发送完整分辨率。
            y = QImage(memoryview(self.base)[a:b], w, h, w, QImage.Format_Grayscale8)
            uv = QImage(memoryview(self.chroma)[a//2:b//2], w//2, h//2, w, QImage.Format_Grayscale16)
            return NV12.from_images(y, uv)
        # 持有只读的连续像素，不复用被宿主改写的缓冲。每帧仍上传完整 3840×2160。
        pixels = self.base.constBits()[offset*w*4:(offset+h)*w*4]
        return QImage(pixels, w, h, w*4, QImage.Format_RGBA8888)


class Pace(QObject):
    """宿主时钟运行在独立线程。只允许一个在途通知，消息内的帧不会无限堆积。"""

    pulse = Signal()

    def __init__(self, parent, produce, consume, *, publish=None, seal=None):
        super().__init__(parent)
        self.produce = produce
        self.publish, self.seal = publish, seal
        self.consume = consume
        self.pulse.connect(self.deliver, Qt.QueuedConnection)
        self.lock = Lock()
        self.pending = None
        self.stopped = Event()
        self.replaced = 0
        self.failure = None
        self.work = []

    def start(self, origin, rate):
        self.origin, self.rate = origin, rate
        self.thread = Thread(target=self.run, name="media-source")
        self.thread.start()

    def run(self):
        seq = 0
        try:
            while not self.stopped.is_set():
                begin = now()
                data = self.produce(seq)
                ready = now()
                due = self.origin+seq*NS//self.rate
                remaining = due-now()
                if remaining > 0:
                    sleep(remaining/NS)
                if self.stopped.is_set():
                    break
                with self.lock:
                    # 音频与画面同一事务发布。耗时的解码和分析已在锁外完成。
                    if self.publish:
                        self.publish(seq, data)
                    published = now()
                    post = self.pending is None
                    self.pending = (seq, data, published)
                    self.replaced += not post
                if post:
                    self.pulse.emit()
                self.work.append((seq, begin, ready, due, published))
                seq += 1
        except Exception as exc:
            self.failure = repr(exc)

    @Slot()
    def deliver(self):
        with self.lock:
            item, self.pending = self.pending, None
            if item and self.seal and not self.seal():
                self.failure = "上批音频尚未被消费"
                self.stopped.set()
        if item and not self.stopped.is_set():
            self.consume(*item)

    def stop(self):
        self.stopped.set()
        self.thread.join(timeout=4)
        if self.thread.is_alive() or self.failure:
            raise RuntimeError(self.failure or "供帧线程未退出")
        self.pending = None


class Video:
    target = "video"

    def __init__(self, app, scene, rate):
        self.app = app
        self.scene = scene
        self.rate = rate
        self.source = Scroll(scene == "A1")
        self.window = self.viewer = VideoViewer(controls=False)
        self.viewer.set_frame(self.source.frame(0), source_id=scene, frame_id=0)
        self.timer = Pace(self.window, self.source.frame, self.advance)
        self.viewer.frame_drawn.connect(self.painted)
        self.samples = []
        self.origin = None
        self.arrival = 0

    def devices(self):
        if self.viewer.render_stats()["backend"] != "rhi":
            raise RuntimeError(self.viewer.render_stats())
        gpu = device_info(self.viewer._picture.surface)
        if gpu["target_pixels"] != UHD:
            raise ValueError("视频目标不是物理 4K")
        return {"video": gpu}

    def launch(self, origin, start, stop):
        self.origin = origin
        self.view_timer = self.gesture = None
        self.timer.start(origin, self.rate)
        if self.rate < 60:
            self.view_timer = Pace(self.window, self.pose, self.move)
            self.view_timer.start(origin, 60)

    @staticmethod
    def pose(n):
        """持续平移和缩放，视图与低速视频使用两个独立时钟。"""
        return 1.18+.08*sin(n*.042), (56*cos(n*.021), 32*sin(n*.042))

    def move(self, n, pose, arrival):
        self.gesture = (n, arrival, pose)
        self.viewer.set_view(zoom=pose[0], pan=pose[1])

    def advance(self, n, image, arrival):
        self.arrival = arrival
        t = now()
        pts = Fraction(n, self.rate)
        frame = MediaFrame(image, self.scene, n, pts, duration=Fraction(1, self.rate))
        if not self.viewer.set_frame(frame):
            self.app.errors.append("同源帧被拒绝")
        self.samples.append((n, self.arrival, t, now()))

    def painted(self, frame):
        if self.origin is not None:
            self.app.submit(self.target, frame.frame_id, arrival=self.arrival,
                            pts_ns=self.origin+int(frame.pts*NS), frame_pts=str(frame.pts),
                            uploaded=self.viewer._picture.surface.stats["upload_bytes"])

            if self.gesture is not None:
                n, target, pose = self.gesture
                actual = self.viewer._shown.view
                if (actual.zoom, actual.pan) != pose:
                    self.app.errors.append("交互版本与绘制映射不一致")
                self.app.submit("view", n, arrival=target, zoom=actual.zoom, pan=actual.pan)

    def conclude(self):
        if self.view_timer:
            self.view_timer.stop()
        self.timer.stop()
        self.origin = None

    def result(self):
        return dict(rate=self.rate, motion_rate=60 if self.view_timer else None,
                    motion_replaced=self.view_timer.replaced if self.view_timer else None,
                    source="synthetic", arrivals=len(self.samples), replaced=self.timer.replaced,
                    stats=self.viewer.render_stats(), device=self.devices())
