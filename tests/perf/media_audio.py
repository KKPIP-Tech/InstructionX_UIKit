# -*- coding: utf-8 -*-
"""48 kHz 观测宿主。测试信号只做分析和计数，绝不改变声卡或系统音量。"""

from math import cos, sin, tau
from time import monotonic, perf_counter_ns as now

import numpy as np
from PySide6.QtWidgets import QWidget, QGridLayout

from InstructionX_UIKit import T
from InstructionX_UIKit.components import AudioLevelMeter, AudioWaveform, SpatialAudioPanner, SpectrumAnalyzer
from InstructionX_UIKit.media import (Channel, ChannelLayout, MeterBlock, PeakBlock, SoundObject,
                                       SpectrumFormat)
from tests.perf.media_video import Pace
from tests.perf.medical_display import NS
from tests.perf.qt_frame_probe import device_info

RATE, STEP, POINTS = 48000, 800, 4096


def channels():
    points = (("L", -.65, .75, 0.), ("R", .65, .75, 0.), ("C", 0., .94, 0.), ("LFE", 0., 0., 0.),
              ("Ls", -1., -.14, 0.), ("Rs", 1., -.14, 0.), ("Lrs", -.68, -.73, 0.), ("Rrs", .68, -.73, 0.),
              ("Ltf", -.85, .44, 1.), ("Rtf", .85, .44, 1.), ("Ltr", -.85, -.44, 1.), ("Rtr", .85, -.44, 1.))
    rows = (Channel(i, n, n, None if n == "LFE" else (x, y, z)) for i, (n, x, y, z) in enumerate(points))
    return ChannelLayout(1, tuple(rows), "7.1.4", RATE)


def objects(n):
    for i in range(64):
        r = .22+.2*(i % 4)
        a = i//4*tau/16+n*(.006 if i % 2 else -.004)+.07*(i % 4)
        yield SoundObject(str(i), (r*cos(a), r*sin(a), .5+.45*sin(a+i)), version=n)


class Mix:
    """固定种子的宽带噪声、单采样过载与实际 FFT 运算，12 路独立计算每块峰值和能量。"""

    def __init__(self):
        self.rng = np.random.default_rng(8400)
        self.window = np.hanning(POINTS)
        self.signal = np.zeros(POINTS)
        self.overs = []
        self.length = 8*RATE
        self.traces = self.rng.standard_normal((2, self.length), dtype=np.float32)
        self.traces *= (.11+.10*np.cos(np.arange(self.length)*tau/RATE*np.array([[.75], [1.]])))

    def produce(self, n):
        first = n*STEP
        a = self.rng.standard_normal((12, STEP), dtype=np.float32)
        a *= .11+.06*np.sin(.046*n+np.arange(12)*1.21)[:, None]
        pos = first % self.length
        a[:2] = self.traces[:, pos:pos+STEP]
        np.clip(a, -.96, .96, out=a)
        over = n % 30 == 0
        k = n//30 % 12
        if over:
            a[k, 377] = 1.04
            self.overs.append((k, first+377))
        clips = tuple(over and i == k for i in range(12))
        event = tuple(first+377 if c else None for c in clips)
        block = MeterBlock(1, first, STEP, tuple(np.abs(a).max(axis=1).tolist()),
                           tuple((a*a).sum(axis=1).tolist()), clips, event)
        self.signal[:-STEP] = self.signal[STEP:]
        self.signal[-STEP:] = a[0]
        bins = np.abs(np.fft.rfft(self.signal*self.window))*2/self.window.sum()
        return block, bins, tuple(objects(n))


class Audio:
    target = "panner"

    def __init__(self, app):
        self.app = app
        self.window = window = QWidget()
        layout = QGridLayout(window)
        layout.setSpacing(T("layout.inline.gap"))
        self.mix = Mix()
        self.panner = SpatialAudioPanner(window)
        self.meter = AudioLevelMeter(window)
        self.spectrum = SpectrumAnalyzer(window, history_rows=256)
        self.waves = AudioWaveform(window)
        self.views = dict(panner=self.panner, meter=self.meter, waves=self.waves, spectrum=self.spectrum)
        for i, (key, view) in enumerate(self.views.items()):
            layout.addWidget(view, i//2, i % 2)
            view.viewport().drawn.connect(lambda name=key: self.drawn(name))
        layout.setRowStretch(0, 3)
        layout.setRowStretch(1, 2)
        for i in range(2):
            layout.setColumnStretch(i, 1)
        bus = channels()
        self.panner.set_layout(bus)
        self.panner.set_objects(tuple(objects(0)), 0)
        self.panner.select(("0",))
        self.meter.set_auto_refresh(False)
        self.meter.set_channels(bus, running=True)
        self.meter_in = self.meter.inbox()
        self.waves.set_source("test", sample_rate=RATE, channels=("L", "R"), length=self.mix.length)
        for key, raw in zip(("L", "R"), self.mix.traces):
            self.waves.put_peaks(key, PeakBlock(0, raw))
        self.spectrum.set_format(SpectrumFormat(1, RATE, POINTS, "Hann", STEP, reference=1., corrected=True))
        self.spectrum.set_mode("overlay")
        self.origin = self.seq = None
        self.samples, self.readings, self.accepted = [], set(), []
        self.timer = Pace(self.window, self.mix.produce, self.advance,
                          publish=self.publish, seal=self.meter_in.seal)

    def devices(self):
        result = {}
        for name, control in self.views.items():
            view = control.viewport()
            if not view._canvas:
                raise RuntimeError(view.render_stats())
            result[name] = device_info(view._canvas)
        return result

    def launch(self, origin, start, stop):
        self.origin, self.start, self.stop = origin, start, stop
        self.timer.start(origin, 60)

    def publish(self, seq, data):
        # 每个音频块先进入固定容量的表头缓冲，合并导航通知不会漏掉短峰。
        if not self.meter_in.push(data[0], monotonic()):
            raise ValueError("音频采样被拒绝")
        if any(data[0].clips):
            self.accepted.append(self.mix.overs[-1])

    def advance(self, n, data, arrival):
        self.seq, self.arrival = n, arrival
        block, bins, positions = data
        t = now()
        self.meter.refresh()
        p = now()
        if not self.panner.set_objects(positions, n+1):
            self.app.errors.append("声对象提交被拒绝")
        if self.panner.objects() != positions:
            self.app.errors.append("空间坐标回填不符")
        q = now()
        self.waves.set_position(block.first % self.mix.length)
        r = now()
        if not self.spectrum.push_bins(bins, version=1, serial=n, sample=block.first):
            self.app.errors.append("频谱未接受输入")
        self.samples.append((n, arrival, t, now(), p, q, r, block.first))

    def drawn(self, name):
        if self.seq is None or self.origin is None:
            return
        n = self.seq
        details = {}
        if name == "meter":
            row = self.meter.reading(0)
            if not row:
                return
            n = row.last_sample//STEP
            clips = tuple(self.meter.reading(i).last_clip for i in range(12))
            details["clips"] = clips
            for i, last in enumerate(clips):
                if last is not None:
                    self.readings.add((i, last))
        elif name == "spectrum":
            row = self.spectrum.history.at()
            if not row:
                return
            n = row.serial
        elif name == "panner":
            n = self.panner.objects()[0].version
        self.app.submit(name, n, arrival=self.arrival if n == self.seq else None, sample=n*STEP,
                        pts_ns=self.origin+n*NS//60, **details)

    def conclude(self):
        self.timer.stop()
        self.origin = None
        self.meter.refresh()

    def result(self):
        accepted = {(i, sample) for i, sample in self.accepted
                    if self.start <= self.timer.origin+sample*NS//RATE < self.stop}
        return dict(rate=60, sample_rate=RATE, channels=12, objects=64, points=POINTS, waveforms=2,
                    source="silent-analysis", hardware_underflows=None, overloads=len(accepted),
                    expected_overloads=sorted(accepted),
                    missed_overloads=sorted(accepted-self.readings), signal_blocks=len(self.timer.work),
                    audio_buffers=2, clocked=True, notifications=1, replaced=self.timer.replaced, arrivals=len(self.samples),
                    stats={n: w.viewport().render_stats() for n, w in self.views.items()}, device=self.devices())
