# -*- coding: utf-8 -*-
"""动态 4K 测试帧。只由测试宿主产生，源内容按时间戳滚动，绝不调用 readback 生产下一帧。"""

from fractions import Fraction
from math import cos, sin
from time import perf_counter_ns as now

import numpy as np
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QImage

from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaFrame, NV12
from tests.perf.medical_display import NS, UHD
from tests.perf.qt_frame_probe import device_info


class Scroll:
    """使用按帧偏移的全幅明度和色度条纹，每帧提交完整像素数组。"""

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
            return NV12(w, h, self.base[a:b], self.chroma[a//2:b//2])
        return self.base.copy(0, offset, w, h)


class Video:
    target = "video"

    def __init__(self, app, scene, rate):
        self.app = app
        self.scene = scene
        self.rate = rate
        self.source = Scroll(scene == "A1")
        self.window = self.viewer = VideoViewer(controls=False)
        self.viewer.set_frame(self.source.frame(0), source_id=scene, frame_id=0)
        self.timer = QTimer(self.window, interval=1)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.advance)
        self.viewer.frame_drawn.connect(self.painted)
        self.samples = []
        self.last = -1
        self.origin = None

    def devices(self):
        if self.viewer.render_stats()["backend"] != "rhi":
            raise RuntimeError(self.viewer.render_stats())
        gpu = device_info(self.viewer._picture.surface)
        if gpu["target_pixels"] != UHD:
            raise ValueError("视频目标不是物理 4K")
        return {"video": gpu}

    def launch(self, origin, start, stop):
        self.origin = origin
        self.timer.start()

    def advance(self):
        t = now()
        n = (t-self.origin)*self.rate//NS
        if self.last == n:
            return
        image = self.source.frame(n)
        self.last = n
        self.arrival = now()
        pts = Fraction(n, self.rate)
        frame = MediaFrame(image, self.scene, n, pts, duration=Fraction(1, self.rate))
        if not self.viewer.set_frame(frame):
            self.app.errors.append("同源帧被拒绝")
        self.samples.append((n, t, self.arrival, now()))

    def painted(self, frame):
        if self.origin is not None:
            self.app.submit(self.target, frame.frame_id, arrival=self.arrival,
                            pts_ns=self.origin+int(frame.pts*NS), frame_pts=str(frame.pts))

    def conclude(self):
        self.timer.stop()
        self.origin = None

    def result(self):
        return dict(rate=self.rate, source="synthetic", arrivals=len(self.samples),
                    stats=self.viewer.render_stats(), device=self.devices())
