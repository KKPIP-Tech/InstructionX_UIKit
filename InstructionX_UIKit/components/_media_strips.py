# -*- coding: utf-8 -*-
"""多轨视图中的可见胶片与原声波形。只缓存宿主交付的源内容。"""

from math import ceil, floor

from PySide6.QtCore import QRectF

from ..i18n import tr
from ..media.assets import ThumbnailRequest, Thumbnails
from ..media.source_audio import AudioChange
from .media_waveform import _envelope


class TrackContent:
    def __init__(self, view):
        self.view = view
        self.assets, self.waves = {}, {}
        self.images = Thumbnails(view)
        self.images.requested.connect(view.owner.thumbnail_requested)
        self.images.cancelled.connect(view.owner.request_cancelled)
        self.images.ready.connect(view.invalidate_layer)
        self.wanted, self.grips = [], []
        self.cached = {}

    def set_sources(self, assets, waves):
        self.images.clear(reset=True)
        self.assets = {a.id: a for a in assets}
        self.waves = dict(waves)
        self.cached.clear()
        self.view.invalidate_layer()

    def begin(self):
        self.wanted.clear()
        self.grips.clear()
        self.used = set()

    def finish(self):
        self.images.update(self.wanted)
        self.cached = {k: v for k, v in self.cached.items() if k in self.used}

    def _film(self, p, asset, clip, rect, lanes, dpr):
        count = max(1, ceil(rect.width()/max(36, rect.height()*1.65)))
        cell = rect.width()/count
        size = max(1, round(cell*dpr)), max(1, round(rect.height()*dpr))
        for i in range(count):
            x = rect.left()+i*cell
            t = self.view.at(x+cell*.5)*lanes.tools.sequence.frame_rate
            frame = max(asset.start, min(asset.end-1, floor(clip.source_at(t))))
            req = ThumbnailRequest.for_asset(asset, frame, size)
            self.wanted.append(req)
            image = self.images.get(req)
            r = QRectF(x, rect.top(), cell, rect.height())
            if image is not None:
                p.image(r, image)
            else:
                p.box(r, "bg.muted")
                p.text(r, str(frame), "text.secondary", "center", "xs")

    def _peaks(self, p, r, key, a, b, dpr, color):
        block = self.waves.get(key)
        if block is None or r.isEmpty() or b <= a:
            return
        width = max(1, round(dpr*r.width()))
        cache = key, a, b, width
        self.used.add(cache)
        if cache not in self.cached:
            self.cached[cache] = block.columns(a, b, width)
        _envelope(p, r, self.cached[cache], dpr, 1., color)

    def draw(self, p, clip, track, rect, lanes):
        if rect.isEmpty():
            return
        dpr = self.view.devicePixelRatioF()
        asset = self.assets.get(clip.source_id)
        audio = bool(clip.audio)
        film = asset and track.kind == "video" and clip.online
        if film:
            r = QRectF(rect)
            if audio:
                r.setHeight(min(32, rect.height()*.58))
            self._film(p, asset, clip, r, lanes, dpr)
            rect = rect.adjusted(0, r.height()+2, 0, 0)
        if not audio and track.kind == "audio":
            block = self.waves.get(clip.source_id)
            if block is not None:
                span = lanes.x(clip.end)-lanes.x(clip.start)
                start = lanes.x(clip.start)
                a = floor((rect.left()-start)/span*(block.end-block.start))+block.start
                b = ceil((rect.right()-start)/span*(block.end-block.start))+block.start
                self._peaks(p, rect, clip.source_id, a, b, dpr, "success" if not track.muted else "text.disabled")
        if not audio:
            return
        expanded = track.id in lanes.expanded
        seq = lanes.tools.sequence
        pairs = [(part, channel) for part in clip.audio
                 for channel in (part.channels if expanded else part.channels[:1])]
        height = max(1, rect.height()/max(1, len(pairs)))
        for i, (part, channel) in enumerate(pairs):
            a, b = part.project_span(clip, seq.frame_rate)
            x, y = lanes.x(a), lanes.x(b)
            outer = QRectF(x, rect.top()+i*height, max(1, y-x), height)
            area = outer.intersected(QRectF(self.view.left(), rect.top(), self.view.span(), rect.height()))
            if area.isEmpty():
                continue
            color = "text.disabled" if part.muted or track.muted else "success"
            p.box(area, "success.subtle", 2)
            lo, hi = part.samples(seq.frame_rate)
            start = lo+floor((area.left()-x)/outer.width()*(hi-lo))
            stop = lo+ceil((area.right()-x)/outer.width()*(hi-lo))
            k = (clip.source_id, part.stream_id, channel)
            if k not in self.waves:
                k = clip.source_id
            self._peaks(p, area, k, start, stop, dpr, color)
            if expanded and height >= 18:
                p.text(area.adjusted(4, 0, -4, 0), str(channel), scale="xs", bold=True)
            if part.detached and area.width() > 100:
                p.text(area.adjusted(4, 0, -4, 0), tr(self.view, "media.audioLinked" if part.linked
                                                     else "media.audioFixed"), align="right", scale="xs")
            for edge, kind in ((x, "audio_in"), (y, "audio_out")):
                if self.view.left() <= edge <= self.view.left()+self.view.span():
                    p.line(edge, area.top(), edge, area.bottom(), color, 2)
                    self.grips.append((QRectF(edge-5, area.y(), 10, area.height()), clip, part, kind))

    def change(self, part, kind, delta):
        bounds = (part.lo+delta, part.hi) if kind == "audio_in" else (part.lo, part.hi+delta)
        return AudioChange("range", part.id, bounds)
