# -*- coding: utf-8 -*-
"""按时间和轨序裁剪的多轨绘制层。拖动始终读取按下时的项目快照。"""

from math import ceil, floor

from PySide6.QtCanvasPainter import QCanvasPath
from PySide6.QtCore import QRectF, Qt, QTimer

from ..i18n import tr
from ..theme import T
from ._surface import ink
from ._targets import hit_size
from .edits import identity
from .sequence import EditConflict


class Lanes:
    """轨道和标记同屏绘制，不给每个片段建子窗口。"""

    def __init__(self, view, tools):
        self.view, self.tools = view, tools
        self.owner = view.owner
        self.offset = self.maximum = 0
        self.reveal = None
        self.row_top = None
        self._centers = {}
        self.hits, self.rows, self.handles, self.marks = [], [], [], []
        self.press_state = self.ghost = self.error = self.last = None
        self.timer = QTimer(view)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._preview)
        self.effect_drop = None
        self.audio_part = None
        self.expanded = set()
        self.content = self.review = self.curves = None

    def gutter(self):
        return T("layout.control.h.md")*(4 if self.view.width() >= 620 else 2)

    def window(self):
        w, rate = self.owner.time_window(), self.tools.sequence.frame_rate
        return floor(w.start*rate), ceil(w.end*rate)

    def x(self, frame):
        v = self.view
        w, rate = self.owner.time_window(), self.tools.sequence.frame_rate
        return v.left()+(frame-float(w.start*rate))*(v.span()/float(w.duration*rate))

    def _row_height(self, track):
        if track.id in self.tools.collapsed:
            return 26
        if track.id in self.expanded:
            return 112
        if track.story:
            return 72
        if track.kind in ("caption", "title"):
            return 32
        return 48 if track.kind == "video" else 40

    def draw(self, p, v, top, height):
        self.hits, self.rows, self.handles, self.marks = [], [], [], []
        seq = self.tools.sequence
        if seq is None:
            return
        window = self.owner.time_window()
        start = window.start*seq.frame_rate
        a, b = floor(start), ceil(window.end*seq.frame_rate)
        left, width = v.left(), v.span()
        origin, scale = float(start), width/float(window.duration*seq.frame_rate)
        idx = self.tools.index
        if self.review:
            top = self.review.draw(p, self, a, b, top)
        else:
            height_mark = hit_size(v)
            mid = top+height_mark/2
            for mark in idx.markers(a, b):
                t, _ = seq.marker_at(mark)
                px = left+(t-origin)*scale
                fg = "success" if mark.done else "primary"
                p.polygon(((px-6, mid-6), (px+6, mid-6), (px, mid+4)), fg)
                self.marks.append((QRectF(px-height_mark/2, top, height_mark, height_mark), mark.id))
            top += height_mark
        if not idx.lanes:
            self.offset = self.maximum = 0
            self.reveal = self.row_top = None
            p.text(QRectF(left, top, width, height-top), tr(v, "media.emptySequence"),
                   "text.secondary", "center")
            return
        if self.content:
            self.content.begin()
        rows = [(lane, self._row_height(seq.track_map[lane[0]])) for lane in idx.lanes
                if not seq.track_map[lane[0]].hidden and (not lane[1] or lane[0] not in self.tools.collapsed)]
        self.row_top = top
        available = max(1, height-top)
        self.maximum = max(0, sum(h for _, h in rows)-available)
        if self.reveal:
            lane = idx.row_for.get(self.reveal)
            self.reveal = None
            before = 0
            for current, span in rows:
                if current == lane:
                    if before < self.offset or before+span > self.offset+available:
                        self.offset = before-max(0, available-span)//2
                    break
                before += span
        self.offset = min(self.maximum, max(0, self.offset))
        y = top-self.offset
        row_y = self._centers = {}
        conns = []
        with p.clip(QRectF(0, top, v.width(), max(0, height-top))):
            for lane, h in rows:
                key, row = lane
                track = seq.track_map[key]
                row_y[lane] = y+h/2
                gutter = QRectF(0, y, left-4, h)
                self.rows.append((QRectF(0, y, left+width, h), lane))
                y += h
                if y <= top or y-h >= height:
                    continue
                p.box(gutter.adjusted(0, 2, 0, -2),
                      "primary.subtle" if key == self.tools.track else "bg.subtle", T("radius.sm"))
                name = track.title or key
                if row:
                    name += f" {row+1}"
                p.text(gutter.adjusted(6, 0, -4, -14 if h >= 38 else 0), name,
                       "primary" if key == self.tools.track else "text.primary", bold=not row)
                if h >= 38:
                    flags = []
                    if track.locked:
                        flags.append(tr(v, "media.locked"))
                    if track.muted:
                        flags.append(tr(v, "media.mute"))
                    if track.solo:
                        flags.append(tr(v, "media.soloTrack"))
                    p.text(QRectF(6, gutter.center().y(), left-12, 18), " · ".join(flags),
                           "warning", scale="xs")
                p.line(left, y, left+width, y, "border.subtle")
                if track.id in self.tools.collapsed:
                    continue
                with p.clip(QRectF(left, y-h, width, h)):
                    items = idx.visible(lane, a, b)
                    if track.overlap:
                        items = sorted(items, key=lambda c: c.z_order)
                    entries = []
                    for c in items:
                        x = left+(c.start-origin)*scale
                        r = QRectF(x, y-h+2, max(1, c.duration*scale), h-4)
                        entries.append((r, c))
                        if c.owner:
                            conns.append((c, r))
                    self.hits.extend(entries)
                    if p.gpu and not track.overlap and len(entries) > 1 and all(r.width() >= 6 for r, _ in entries):
                        self._batch(p, entries, track, left, width)
                    else:
                        for r, c in entries:
                            self._clip(p, c, r, track, left, width)
            with p.clip(QRectF(left, top, width, max(0, height-top))):
                if self.tools.links:
                    for c, rect in conns:
                        dest = row_y.get(idx.row_for[c.owner])
                        if dest is None:
                            continue
                        src = rect.bottom() if dest > rect.center().y() else rect.top()
                        x = left+(c.pin-origin)*scale
                        if left <= x <= left+width:
                            col = "primary" if c.id == self.tools.selected else ink("primary", .55)
                            p.line(x, src, x, dest, col)
                            p.dot(x, src, 3, "bg.base", border=col, width=2)
                            self.handles.append((QRectF(x-6, src-6, 12, 12), c))
        if self.content:
            self.content.finish()
        if self.maximum:
            h = height-top
            knob = max(16, h*h/(h+self.maximum))
            p.box(QRectF(v.width()-6, top+(h-knob)*self.offset/self.maximum, 4, knob), "border.strong", 2)

    def _batch(self, p, entries, track, left, width):
        """固定轨互不重叠，按样式合并圆角和色条。小于色条的片段仍按原有层序绘制。"""
        groups, accent = {}, {}
        radius = T("radius.sm")
        for r, c in entries:
            fg = self._color(c, track)
            key = fg, c.id == self.tools.selected
            if key not in groups:
                groups[key] = QCanvasPath(4*len(entries))
            groups[key].roundRect(r, min(radius, r.width()*.5, r.height()*.5))
            if fg not in accent:
                accent[fg] = QCanvasPath(4*len(entries))
            accent[fg].roundRect(QRectF(r.left(), r.top()+2, 3, max(1, r.height()-4)), 1)
        for (fg, selected), path in groups.items():
            p.path(path, fg+".subtle", border=fg if selected else "border", width=2 if selected else 1)
        for fg, path in accent.items():
            p.path(path, fg)
        for r, c in entries:
            self._label(p, c, r, track, left, width)

    @staticmethod
    def _color(c, track):
        return ("danger" if not c.online else "warning" if track.kind == "title" else
                "success" if track.kind == "audio" else "primary")

    def _clip(self, p, c, r, track, left, width):
        selection = c.id == self.tools.selected
        fg = self._color(c, track)
        p.box(r, fg+".subtle", T("radius.sm"), border=fg if selection else "border",
              width=2 if selection else 1)
        p.box(QRectF(r.left(), r.top()+2, 3, max(1, r.height()-4)), fg, 1)
        self._label(p, c, r, track, left, width)

    def _label(self, p, c, r, track, left, width):
        selection = c.id == self.tools.selected
        clipped = r.intersected(QRectF(left, r.y(), width, r.height()))
        if clipped.width() < 14:
            return
        name = c.title or c.id
        if not c.online:
            name = tr(self.view, "media.offline")+" · "+name
        if c.locked or track.locked:
            name = tr(self.view, "media.locked")+" · "+name
        if c.owner:
            name = "↳ "+name
        text_height = 20 if self.content and r.height() >= 36 else r.height()
        p.text(QRectF(clipped.left()+6, r.top(), clipped.width()-12, text_height),
               name, "text.primary", scale="sm", bold=selection)
        if self.content and r.height() >= 36:
            self.content.draw(p, c, track, clipped.adjusted(2, 20, -2, -2), self)
        if selection and r.width() >= 32:
            for edge in (r.left()+3, r.right()-6):
                p.box(QRectF(edge, r.center().y()-6, 3, 12), "primary", 1)

    def draw_feedback(self, p, height):
        """播放中拖动和效果落点只更新前景，不改变轨道命中或缩略图订阅。"""
        if self.row_top is None or not (self.ghost or self.effect_drop):
            return
        area = QRectF(self.view.left(), self.row_top, self.view.span(), max(0, height-self.row_top))
        with p.clip(area):
            if self.ghost:
                self._draw_preview(p, self._centers)
            if self.effect_drop:
                rect, target, span = self.effect_drop
                if span:
                    a, b = map(self.x, span)
                    rect = QRectF(a, rect.y(), max(4, b-a), rect.height())
                    cut = self.x(target.cut)
                    p.line(cut, rect.top()-2, cut, rect.bottom()+2, "primary", 2)
                p.box(rect, ink("primary", .16), 4, border="primary", width=2)

    def _draw_preview(self, p, centers):
        for key in self.ghost.targets:
            c = self.ghost.after.clip_map.get(key)
            if c is None:
                continue
            row = self.tools.index.row_for.get(key, (c.track_id, 0))
            y = centers.get((c.track_id, row[1]), centers.get((c.track_id, 0)))
            if y is not None:
                if self.ghost.kind == "audio" and c.audio:
                    a, b = c.audio[0].project_span(c, self.ghost.after.frame_rate)
                else:
                    a, b = c.start, c.end
                x = self.x(a)
                p.box(QRectF(x, y-12, max(1, self.x(b)-x), 24),
                      ink("primary", .25), T("radius.sm"), border="primary", width=2)
        if "snap_edge" in self.ghost.context:
            x = self.x(self.ghost.context["snap_edge"])
            p.line(x, 0, x, self.view.height(), "success", 2)

    def _row_at(self, pos):
        if self.row_top is None or pos.y() < self.row_top:
            return None
        return next((lane for rect, lane in self.rows if rect.contains(pos)), None)

    def press(self, event):
        if event.button() != Qt.LeftButton:
            return False
        pos = event.position()
        tools = self.tools
        if self.review and self.review.press(event, self):
            self.press_state = ("mark",)
            return True
        if self.marks:
            nearest = min(((abs(box.center().x()-pos.x()), key)
                           for box, key in self.marks if box.contains(pos)), default=None)
            if nearest:
                self.owner.select_marker(nearest[1])
                return True
        if self.row_top is None or pos.y() < self.row_top:
            return False
        if pos.x() < self.view.left():
            lane = self._row_at(pos)
            if lane:
                tools.select(None, lane[0])
                if pos.x() < T("layout.gutter"):
                    self.owner.set_track_collapsed(lane[0], lane[0] not in tools.collapsed)
            return True
        if self.content:
            for box, c, part, kind in self.content.grips[::-1]:
                if box.contains(pos):
                    self.audio_part = part
                    return self._begin(kind, c, pos)
        for box, c in self.handles[::-1]:
            if box.contains(pos):
                return self._begin("connect", c, pos)
        for r, c in self.hits[::-1]:
            if r.contains(pos):
                kind = "move"
                if abs(pos.x()-r.left()) < min(7, r.width()/3):
                    kind = "trim_in"
                elif abs(pos.x()-r.right()) < min(7, r.width()/3):
                    kind = "trim_out"
                return self._begin(kind, c, pos)
        return False

    def _begin(self, kind, clip, pos):
        self.tools.select(clip.id)
        if not self.tools.readonly and not self.tools.session.pending:
            self.press_state = kind, clip, pos, identity()
        return True

    def move(self, event):
        if self.press_state:
            if self.press_state[0] == "mark":
                self.review.move(event, self)
                return
            self.last = event.position()
            if not self.timer.isActive():
                self.timer.start(16)

    def _plan(self, pos):
        kind, c, start, operation = self.press_state
        if (pos-start).manhattanLength() < 3:
            return None
        delta = self.view.frame_at(pos.x(), endpoint=True)-self.view.frame_at(start.x(), endpoint=True)
        kwargs = {}
        if kind in ("audio_in", "audio_out"):
            return self.tools.compute("audio", c.id, operation_id=operation,
                                      value=self.content.change(self.audio_part, kind, delta))
        if kind == "connect":
            parent = next((clip for box, clip in reversed(self.hits) if box.contains(pos) and clip.id != c.id), None)
            if parent is None:
                raise EditConflict("anchor", c.id)
            kwargs = dict(owner=parent.id, pin=self.view.frame_at(pos.x()))
        elif kind == "move":
            lane = self._row_at(pos)
            if lane:
                kwargs["track_id"] = lane[0]
        return self.tools.compute(kind, c.id, delta=delta, operation_id=operation, **kwargs)

    def _preview(self):
        if not self.press_state or self.last is None:
            return
        try:
            edit = self.ghost = self._plan(self.last)
            if edit:
                self.tools.session.preview(edit)
            else:
                self.tools.session.cancel()
            self.tools.describe(edit)
        except EditConflict as error:
            self.tools.session.cancel()
            self.ghost = None
            self.tools.conflict(error, notify=False)
        self.view.redraw()

    def release(self, event):
        self.timer.stop()
        if not self.press_state:
            return
        if self.press_state[0] == "mark":
            self.press_state = None
            self.review.release(event, self)
            return
        try:
            edit = self._plan(event.position())
        except EditConflict as error:
            self.cancel()
            self.tools.conflict(error)
            return
        self.press_state = self.ghost = self.last = None
        if edit:
            self.tools.session.submit(edit)
        else:
            self.tools.session.cancel()
            self.tools.describe()
        self.view.redraw()

    def cancel(self):
        self.timer.stop()
        if self.review:
            self.review.cancel()
        self.press_state = self.ghost = self.last = self.audio_part = None
        self.tools.session.cancel()
        self.tools.describe()

    def hover(self, event):
        pos = event.position()
        for r, clip in reversed(self.hits):
            if self.row_top is not None and pos.y() >= self.row_top and r.contains(pos):
                edges = min(abs(pos.x()-r.left()), abs(pos.x()-r.right()))
                self.view.setCursor(Qt.SizeHorCursor if edges < 7 else Qt.OpenHandCursor)
                self.view.setToolTip(clip.title or clip.id)
                return
        self.view.unsetCursor()
        self.view.setToolTip("")

    def wheel(self, event):
        if event.position().y() >= self.view.top() and self.maximum > 0 and not event.modifiers():
            self.offset = min(self.maximum, max(0, self.offset-(event.pixelDelta().y()
                              or int(event.angleDelta().y()/120*48))))
            self.view.redraw()
            event.accept()
            return True
        return False
