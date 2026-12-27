# -*- coding: utf-8 -*-
"""同一条长时间线的缩放、鼠标重排、撤销和锁冲突轨迹。冷热区别只在预热时访问的位置。"""

from fractions import Fraction
from math import cos, tau
from time import perf_counter_ns as now

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent

from InstructionX_UIKit.components import MediaTimeline
from InstructionX_UIKit.media import MediaClip, MediaMarker, MediaSequence, MediaTrack
from tests.perf.media_video import Pace
from tests.perf.medical_display import NS
from tests.perf.qt_frame_probe import device_info


RATE = 60
LENGTH = 7200*RATE
TRACKS, PER_TRACK = 32, 3125
INTERVAL = LENGTH//PER_TRACK
MIDDLE = PER_TRACK//2
CENTER = MIDDLE*INTERVAL + INTERVAL//2
CYCLE = 300


def project():
    rows = [MediaTrack(f"t{i}", f"V{i+1}", story=i == 0, locked=i == 2) for i in range(TRACKS)]
    clips = [MediaClip(f"c{i}-{j}", track.id, j*INTERVAL, INTERVAL if not i else INTERVAL-10-i,
                       title=f"V{i+1} / {j:04}", source_id=str(j))
             for i, track in enumerate(rows) for j in range(PER_TRACK)]
    marks = [MediaMarker(f"m{i}", LENGTH*i//10000) for i in range(10000)]
    return MediaSequence(RATE, tuple(rows), tuple(clips), tuple(marks), end=LENGTH)


class Timeline:
    target = "timeline"

    def __init__(self, app, cold):
        self.app, self.cold = app, cold
        self.window = self.editor = MediaTimeline(controls=False)
        self.area = self.editor.viewport()
        a = now()
        self.base = project()
        self.built = now()-a
        t = now()
        self.editor.set_sequence(self.base)
        self.indexed = now()-t
        self.editor.set_magnetic_enabled(True)
        self.editor.set_follow_connections(True)
        self.editor.set_snap_policy(False)
        self.editor.set_overview([.25+.52*(i % 11)/11 for i in range(PER_TRACK)])
        self.set_span(CENTER//3 if cold else CENTER, 600)
        self.area.drawn.connect(self.drawn)
        self.editor.edit_rejected.connect(self.rejected)
        self.editor.edit_requested.connect(self.applied)
        self.timer = Pace(self.window, lambda n: n, self.advance)
        self.samples, self.actions = [], []
        self.origin = self.seq = self.drag = self.saved = None
        self.max_clips = self.max_marks = self.previews = 0
        self.phase = -1

    def devices(self):
        if not self.area._canvas:
            raise RuntimeError(self.area.render_stats())
        return {self.target: device_info(self.area._canvas)}

    def launch(self, origin, start, stop):
        self.origin, self.start, self.stop = origin, start, stop
        self.offset = (start-origin)*RATE//NS
        self.timer.start(origin, RATE)

    def set_span(self, center, span):
        self.editor.set_window(Fraction(center-span//2, RATE), Fraction(center+span//2, RATE))

    def mouse(self, kind, pos):
        button = Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton
        held = Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton
        self.app.sendEvent(self.area, QMouseEvent(kind, pos, self.area.mapToGlobal(pos), button, held, Qt.NoModifier))

    def gesture(self, step):
        if self.drag is None:
            item = next((r.center() for r, c in self.area.lanes.hits if c.id == f"c0-{MIDDLE}"), None)
            if item is None:
                self.app.errors.append("当前视窗没有主线目标")
                return
            self.drag = item
            self.mouse(QEvent.MouseButtonPress, item)
        # 必须越过第二个相邻片段的中点，恰好打平仍保留先前的相对顺序。
        distance = (INTERVAL*2+10)*self.area.span()/600
        dest = self.drag + QPointF(distance*min(1, max(.02, (step-128)/58)), 0)
        if step < 186:
            self.mouse(QEvent.MouseMove, dest)
        else:
            self.mouse(QEvent.MouseButtonRelease, dest)
            self.drag = None

    def applied(self, event):
        t = now()
        if (event.kind != "move" or event.after.ordered["t0"][MIDDLE+2].id != f"c0-{MIDDLE}" or
                event.after.ordered["t2"] != self.base.ordered["t2"]):
            self.app.errors.append("重排或锁定轨发生异常")
        self.saved = event.before
        if not self.editor.set_sequence(event.after, operation_id=event.operation_id):
            self.app.errors.append("重排回执失败")
        self.actions.append(("move", self.seq, t, now(), len(event.targets)))

    def rejected(self, value, reason):
        if getattr(value, "code", None) != "locked":
            self.app.errors.append(str(reason))
        self.actions.append(("locked", self.seq, now(), getattr(value, "code", "")))

    def undo(self):
        t = now()
        if not self.saved:
            self.app.errors.append("缺少重排事务")
            return
        restored = self.saved.restored(self.editor.sequence().revision+1)
        if not self.editor.set_sequence(restored) or restored.ordered["t0"][MIDDLE].id != f"c0-{MIDDLE}":
            self.app.errors.append("撤销未生效")
        self.actions.append(("undo", self.seq, t, now()))
        self.saved = None

    def advance(self, n, _, arrival):
        self.seq, self.arrival = n, arrival
        t = now()
        index = n-self.offset
        center = CENTER//3 if self.cold and index < 0 else CENTER
        step = index % CYCLE
        if index < 0:
            step = n % 120
        span = 600+round(355*(1-cos(tau*step/120))) if step < 120 else 600
        self.set_span(center, span)
        if index >= 0:
            phase = index//CYCLE*CYCLE
            if 128 <= step < 186:
                self.gesture(step)
            if self.phase < phase+186 <= index:
                self.gesture(186)
            if self.phase < phase+218 <= index:
                self.undo()
            if self.phase < phase+256 <= index:
                old = self.editor.sequence()
                before = len(self.actions)
                value = self.editor.request_edit("move", f"c2-{MIDDLE}", delta=2)
                if value or self.editor.sequence() is not old or len(self.actions) != before+1:
                    self.app.errors.append("锁定的编辑没有被明确拒绝")
            self.phase = index
        self.editor.set_position(center-150+step)
        self.samples.append((n, arrival, t, now(), step, span, self.editor.sequence().revision))

    def drawn(self):
        if self.seq is None or self.origin is None:
            return
        lanes = self.area.lanes
        self.max_clips = max(len(lanes.hits), self.max_clips)
        self.max_marks = max(len(lanes.marks), self.max_marks)
        self.previews += bool(lanes.ghost)
        self.app.submit(self.target, self.seq, arrival=self.arrival, count=len(lanes.hits),
                        markers=len(lanes.marks), preview=bool(lanes.ghost), frame=self.editor.position(),
                        pts_ns=self.origin+self.seq*NS//RATE, revision=self.editor.sequence().revision)

    def conclude(self):
        self.timer.stop()
        self.origin = None
        required = (self.stop-self.start)//(5*NS)
        for name in ("move", "locked", "undo"):
            if sum(row[0] == name for row in self.actions) < required:
                self.app.errors.append("操作数量不足 "+name)
        if required and not self.previews:
            self.app.errors.append("未绘制任何拖动预览")

    def result(self):
        return dict(rate=RATE, tracks=len(self.base.tracks), clips=len(self.base.clips), marks=len(self.base.markers),
                    duration_s=LENGTH//RATE, max_visible=self.max_clips, max_marks=self.max_marks,
                    cache="unseen region" if self.cold else "previsited region", previews=self.previews,
                    project_ns=self.built, initial_index_ns=self.indexed, actions=self.actions,
                    arrivals=len(self.samples), replaced=self.timer.replaced,
                    stats=self.area.render_stats(), device=self.devices())
