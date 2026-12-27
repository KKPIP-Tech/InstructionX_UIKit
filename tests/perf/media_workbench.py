# -*- coding: utf-8 -*-
"""完整窗口的媒体并发场景。主帧、字幕、播放头和峰值样本记录在同一时间轴上。"""

from dataclasses import replace
from fractions import Fraction
from math import sin
from time import perf_counter_ns as now

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGridLayout, QWidget

from InstructionX_UIKit import T
from InstructionX_UIKit.components import (
    AudioLevelMeter, Filmstrip, MediaTimeline, SpatialAudioPanner, VideoViewer,
)
from InstructionX_UIKit.media import (
    CaptionCue, CaptionTrack, MediaAsset, MediaClip, MediaFrame, MediaSequence, MediaTrack, PeakBlock,
)
from tests.perf.media_audio import Audio, Mix, channels, objects, RATE
from tests.perf.media_masks import rings
from tests.perf.media_video import Pace, Scroll
from tests.perf.medical_display import NS, UHD
from tests.perf.qt_frame_probe import device_info


LENGTH = 480


def sequence():
    captions = CaptionTrack([CaptionCue(f"cc{i}", "zh", i*60, (i+1)*60, f"画面 {i+1:02d} · 字幕校对")
                             for i in range(8)], 60)
    rows = [MediaTrack("cc", "字幕", kind="caption"), MediaTrack("v", "画面", story=True),
            MediaTrack("a", "原声", kind="audio")]
    clips = [MediaClip(c.id, "cc", c.start, c.duration, c.text) for c in captions.cues]
    for key in ("v", "a"):
        for i in range(4):
            clips.append(MediaClip(f"{key}{i}", key, i*120, 120, f"{key.upper()}{i+1}", "source",
                                   source_in=i*120))
    return captions, MediaSequence(60, rows, clips)


class Workbench:
    """使用与 Demo 相同的原生挂载接口，分析信号静音，所有测试内容由此宿主供应。"""

    target = "video"
    publish = Audio.publish
    launch = Audio.launch
    conclude = Audio.conclude
    drawn = Audio.drawn

    def __init__(self, app):
        self.app = app
        self.window = w = QWidget()
        layout = QGridLayout(w)
        layout.setSpacing(T("layout.inline.gap"))
        self.viewer = VideoViewer(w, controls=False)
        self.panner = SpatialAudioPanner(w)
        self.meter = AudioLevelMeter(w)
        self.film = Filmstrip(w)
        self.time = MediaTimeline(w, controls=False, overview=False)
        self.views = dict(panner=self.panner, meter=self.meter, film=self.film, timeline=self.time)
        layout.addWidget(self.viewer, 0, 0, 2, 1)
        layout.addWidget(self.film, 2, 0)
        layout.addWidget(self.time, 3, 0)
        layout.addWidget(self.panner, 0, 1, 1, 1)
        layout.addWidget(self.meter, 1, 1, 3, 1)
        layout.setRowStretch(0, 8)
        layout.setRowStretch(1, 2)
        layout.setRowStretch(3, 4)
        layout.setColumnStretch(0, 7)
        layout.setColumnStretch(1, 3)
        self.seq = self.origin = None
        self.samples, self.readings, self.accepted = [], set(), []
        self.thumbs, self.last_caption = 0, None
        self.mix, self.source = Mix(), Scroll(False)
        self.paths = rings()[:2]
        self.captions, project = sequence()
        self.viewer.set_frame(self.source.frame(0), source_id="source")
        self.viewer.set_masks(self.paths)
        self.viewer.set_tool("mask")
        self.viewer.select_node("path1", "1-0")
        self.viewer.add_frame_layer(self.caption, bounds=self.caption_rect)
        self.viewer.frame_drawn.connect(self.painted)
        asset = MediaAsset("source", "测试片段", LENGTH, 60, dimensions=UHD)
        self.time.thumbnail_requested.connect(self.timeline_thumb)
        self.time.set_sequence(project)
        self.time.set_sources((asset,), waves={"source": PeakBlock(0, self.mix.traces[0])})
        self.time.viewport().drawn.connect(self.timeline)
        self.film.thumbnail_requested.connect(self.film_thumb)
        self.film.set_source(asset, cuts=(120, 240, 360))
        self.film.set_selection((0, 120))
        self.film.viewport().drawn.connect(self.strip)
        bus = channels()
        self.panner.set_layout(bus)
        self.panner.set_objects(tuple(objects(0)), 0)
        self.panner.select(("0",))
        self.meter.set_auto_refresh(False)
        self.meter.set_channels(bus, running=True)
        self.meter_in = self.meter.inbox()
        self.panner.viewport().drawn.connect(self.objects_drawn)
        self.meter.viewport().drawn.connect(self.meter_drawn)
        self.timer = Pace(w, self.produce, self.advance,
                          publish=self.publish, seal=self.meter_in.seal)

    def devices(self):
        result = Audio.devices(self)
        gpu = device_info(self.viewer._picture.surface)
        if self.viewer.render_stats()["backend"] != "rhi":
            raise RuntimeError(self.viewer.render_stats())
        for region in [self.viewer._picture.surface, *(v.viewport()._canvas for v in self.views.values())]:
            box = region.rect().translated(region.mapTo(self.window, region.rect().topLeft()))
            if (not region.isVisible() or box.isEmpty() or not self.window.rect().contains(box)
                    or region.visibleRegion().isEmpty()):
                raise RuntimeError(f"未显示或越界的视口 {region} {box}")
        return dict(video=gpu, **result)

    def produce(self, n):
        block, _, positions = self.mix.produce(n)
        a = self.paths[1]
        node = a.nodes[0]
        pos = node.point[0]+62*sin(n/26), node.point[1]+34*sin(n/15)
        path = a.with_node(0, replace(node, point=pos))
        return block, positions, self.source.frame(n), (self.paths[0], path)

    def caption_rect(self, mapping):
        bounds = mapping.bounds.intersected(QRectF(self.viewer.viewport().rect()))
        return QRectF(bounds.center().x()-152, bounds.bottom()-68, 304, 44)

    def caption(self, p, mapping):
        n = mapping.frame.frame_id
        cue, = self.captions.active(n % LENGTH)
        self.last_caption = n, cue.id
        r = self.caption_rect(mapping)
        color = QColor(T("color.bg.base"))
        color.setAlpha(215)
        p.setBrush(color)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(r, T("radius.sm"), T("radius.sm"))
        p.setPen(QColor(T("color.text.primary")))
        p.drawText(r, Qt.AlignCenter, cue.text)

    def thumb(self, request, view):
        image = self.source.frame(request.frame).scaled(*request.size)
        if view.put_thumbnail(request, image):
            self.thumbs += 1

    def film_thumb(self, request):
        self.thumb(request, self.film)

    def timeline_thumb(self, request):
        self.thumb(request, self.time)

    def advance(self, n, data, arrival):
        self.seq, self.arrival = n, arrival
        frame = n % LENGTH
        block, positions, image, paths = data
        t = now()
        if not self.viewer.set_frame(MediaFrame(image, "source", n, Fraction(n, 60), duration=Fraction(1, 60))):
            self.app.errors.append("预览拒收新帧")
        if not self.viewer.set_masks(paths, revision=n+1):
            self.app.errors.append("蒙版拒绝回填")
        a = now()
        self.time.set_position(frame)
        cut = frame//120*120
        if self.film.selection() != (cut, cut+120):
            self.film.set_selection((cut, cut+120))
        b = now()
        self.meter.refresh()
        if not self.panner.set_objects(positions, n+1) or self.panner.objects() != positions:
            self.app.errors.append("空间坐标不符")
        self.samples.append((n, arrival, t, now(), a, b, block.first))

    def objects_drawn(self):
        self.drawn("panner")

    def meter_drawn(self):
        self.drawn("meter")

    def painted(self, frame):
        if self.origin is not None and self.seq is not None:
            if self.last_caption != (frame.frame_id, f"cc{frame.frame_id % LENGTH//60}"):
                self.app.errors.append("字幕与当前视频帧不一致")
            self.app.submit("video", frame.frame_id, arrival=self.arrival,
                            pts_ns=self.origin+int(frame.pts*NS), cue=self.last_caption,
                            uploaded=self.viewer._picture.surface.stats["upload_bytes"],
                            mask=self.viewer.masks()[1].nodes[0].point)

    def timeline(self):
        if self.origin is not None and self.seq is not None:
            self.app.submit("timeline", self.seq, frame=self.time.position(), thumbs=self.thumbs)

    def strip(self):
        if self.origin is not None and self.seq is not None:
            self.app.submit("film", self.seq, interval=self.film.selection())

    def result(self):
        accepted = {(i, s) for i, s in self.accepted if self.start <= self.timer.origin+s*NS//RATE < self.stop}
        if not self.thumbs or not self.last_caption:
            raise RuntimeError("缺少胶片或字幕")
        return dict(rate=60, sample_rate=RATE, channels=12, objects=64, masks=[len(a.nodes) for a in self.paths],
                    source="synthetic RGBA8", source_pixels=UHD, hardware_underflows=None, overloads=len(accepted),
                    expected_overloads=sorted(accepted),
                    missed_overloads=sorted(accepted-self.readings), arrivals=len(self.samples), thumbnails=self.thumbs,
                    audio_buffers=2, clocked=True, replaced=self.timer.replaced, stats={n: w.viewport().render_stats() for n, w in self.views.items()},
                    preview=self.viewer.render_stats(), device=self.devices())
