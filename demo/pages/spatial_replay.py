# -*- coding: utf-8 -*-
"""公开测站的回放时钟。对齐测站编号，明确将站间插值和故障注入留在 Demo。"""

from __future__ import annotations

from dataclasses import replace
from time import monotonic

import numpy as np
from PySide6.QtCore import QObject, QTimer, Qt, Signal

from InstructionX_UIKit.spatial import FrameMeta, PagingPolicy, Pose, Route, RuntimePolicy, SpatialFrame, SpatialScene

from . import spatial_data


class StationReplay(QObject):
    """按原始时间线归一到演示时长。前进、后退和跳转均落到真实测站。"""

    changed = Signal()
    warning = Signal(str)

    def __init__(self, view, executor):
        super().__init__(view)
        self.view = view
        self.executor = executor
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)
        self.sequence = self._scan_future = None
        self.speed = 1.
        self.seconds = 0.
        self.station = self.fault = 0
        self.duration = 32.
        self.playing = self.visible = self.scanning = False
        self._loaded = self._pending = None
        self._scan = ()
        self._epoch = self._counter = 0
        self._freeze = self._last = None
        view.playback_requested.connect(self.action)

    def clear(self):
        self.timer.stop()
        if self._scan_future is not None:
            self._scan_future.cancel()
        self.sequence = self._scan_future = None
        self._scan = ()
        self._loaded = self._pending = self._freeze = None
        self.seconds = 0.
        self._epoch = self._counter = self.station = self.fault = 0
        self.playing = False
        self.changed.emit()

    def load(self, path, sequence, serial):
        self.clear()
        self.path, self.sequence = path, sequence
        self._poses = tuple(Pose.from_matrix(m) for m in sequence.positions)
        last = float(sequence.times[-1])
        self._marks = sequence.times * (self.duration / last) if last > 0 else np.zeros(len(self._poses))
        self._meta = FrameMeta(source=sequence.name, session=str(serial))
        self._publish_map()
        self.seconds = self.duration*.35 if len(self._poses) > 1 else 0.
        self.playing = len(self._poses) > 1
        self._emit()
        self._sync()

    def _publish_map(self):
        self.view.set_runtime_policy(RuntimePolicy(mode="simulation", synchronized=True,
                                     pose_age_ns=80_000_000, scan_age_ns=200_000_000))
        self.view.activate_session(self._meta.source, self._meta.session, epoch=self._epoch, clock_id="demo")
        self.view.set_scene(SpatialScene(self._meta, revision=1, clouds=self.sequence.clouds,
                                        clock_id="demo", epoch=self._epoch))
        if hasattr(self.sequence, "index"):
            self.view.set_scene_index(self.sequence.index, policy=PagingPolicy(near_distance=1.))

    def _sync(self):
        self._last = monotonic()
        if self.visible and self.sequence and (self.playing or self._scan_future is not None):
            self.timer.start()
        else:
            self.timer.stop()

    def activate(self, visible):
        self.visible = visible
        self._sync()

    def _tick(self):
        now = monotonic()
        if self.playing:
            self.seconds += (now-self._last)*self.speed
            if self.seconds > self.duration:
                self.seek(0.)
                return
        self._last = now
        self._emit()
        if not self.playing:
            self._sync()

    def action(self, name):
        if not self.sequence:
            return
        if name == "toggle":
            self.playing = not self.playing
            self._sync()
            self.changed.emit()
        elif name in ("next", "previous"):
            self.playing = False
            if name == "next":
                index = min(len(self._marks)-1, int(np.searchsorted(self._marks, self.seconds+1.e-6, "right")))
            else:
                index = max(0, int(np.searchsorted(self._marks, self.seconds-1.e-6))-1)
            self.seek(float(self._marks[index]))

    def seek(self, seconds):
        if not self.sequence:
            return
        self.seconds = min(self.duration, max(0., seconds))
        self._epoch += 1
        self._freeze = None
        self._publish_map()
        self._emit()
        self._sync()

    def set_fault(self, index):
        if self.fault != index:
            self.fault = index
            self._freeze = None
            if self.sequence:
                self.seek(self.seconds)

    def set_scan(self, visible):
        self.scanning = visible
        if self.sequence:
            self._emit()
            self._sync()

    def _scan_at(self, station):
        if self._scan_future is not None and self._scan_future.done():
            try:
                self._scan = self._scan_future.result()
            except (OSError, ValueError, EOFError, RuntimeError, spatial_data.BadZipFile) as error:
                self._scan = ()
                self.warning.emit(str(error))
            self._loaded = self._pending
            self._scan_future = None
        if not self.scanning:
            return ()
        if self._loaded == station:
            return self._scan
        if self._scan_future is None:
            self._pending = station
            self._scan_future = self.executor.submit(spatial_data.scan_blocks, self.path, station)
        return ()

    def _emit(self):
        seq = self.sequence
        if not seq:
            return
        now_ns = 1_000_000_000 + round(self.seconds*1.e9)
        if self.fault == 2 and self._freeze is not None:
            self.view.refresh_sources(now_ns)
            self.changed.emit()
            return
        lag = 250_000_000 if self.fault == 1 else 0
        pose_ns = ((now_ns-20_000_000-lag)//10_000_000)*10_000_000
        scan_ns = ((now_ns-30_000_000-lag)//100_000_000)*100_000_000
        # 正常模式步进时使用精确的原始站点，模拟延时只影响演示通道的时间戳。
        target = max(0., self.seconds-lag/1.e9)
        i = max(0, int(np.searchsorted(self._marks, target, side="right"))-1)
        self.station = i
        j = min(i+1, len(self._poses)-1)
        fraction = (target-self._marks[i])/max(1.e-9, self._marks[j]-self._marks[i])
        pose = self._poses[i].interpolate(self._poses[j], min(1., max(0., fraction)))
        points = seq.positions[:, :3, 3]
        observed = Route("recorded", np.vstack((points[:i+1], pose.translation)))
        plan = Route("remaining", np.vstack((pose.translation, points[i+1:])), "planned")
        self._counter += 1
        scan = self._scan_at(seq.scans[i])
        frame = SpatialFrame(replace(self._meta, sequence=self._counter), now_ns, 1, self._epoch, "demo",
                             pose=pose, pose_stamp_ns=pose_ns, scans=scan, scan_stamp_ns=scan_ns,
                             routes=(observed, plan), track=False)
        self.view.set_frame(frame, now_ns=now_ns)
        if self.fault == 2:
            self._freeze = self.seconds
        self.changed.emit()
