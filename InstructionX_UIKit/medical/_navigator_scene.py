# -*- coding: utf-8 -*-
"""帧号与时间轴的原生绘制和键盘、拖动响应。"""

from bisect import bisect_right

from PySide6.QtCore import QRectF, Qt

from ._render.controls import box, triangle
from ._render.view import ink, label, pen
from ._wave_scene import line

_LEFT = Qt.AlignLeft | Qt.AlignVCenter
_RIGHT = Qt.AlignRight | Qt.AlignVCenter


class NavigatorScene:
    def _stamp(self, offset, short=False):
        if not self._view_track.timed:
            return str(self._view_track.origin+offset)
        ms = round(offset/1e6)
        if short:
            return self._text("navSecs", value=f"{ms/1000:g}")
        return f"{ms//60000:02d}:{ms//1000%60:02d}.{ms%1000:03d}"

    def _x(self, offset):
        return self._lane.x()+offset*self._lane.width()/self._view_track.extent

    def _where(self, point):
        t = self._view_track
        value = (point.x()-self._lane.left())/self._lane.width()
        return min(t.extent-1, max(0, int(t.extent*value)))

    def _paint(self, p):
        w, h = self.width(), self.height()
        self._buttons.clear()
        self._markers.clear()
        p.fillRect(QRectF(self.rect()), ink("bg.base"))
        if not self._view_track:
            label(p, QRectF(self.rect()), self._text("emptySeries"), "medical.muted")
            return
        margin = 16 if w >= 500 else 8
        self._lane = QRectF(margin, 46, max(1, w-2*margin), max(36, h-148))
        self._header(p, margin)
        self._film(p)
        self._scale(p)
        self._footer(p, margin)
        if self.hasFocus() and not self._focus:
            box(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), None, "primary")

    def _header(self, p, margin):
        t, w = self._view_track, self.width()
        x = margin
        if w >= 480:
            label(p, QRectF(x, 8, 82, 30), self._text("navTitle"), "medical.ink", "md",
                  align=_LEFT, weight="semibold")
            x += 80
        value = self._stamp(self._offset) if t.timed else self._text("frameIndex", number=t.number_at(self._offset))
        label(p, QRectF(x, 8, 100, 30), value, "primary", "lg", align=_LEFT, weight="semibold")
        x += 100
        edge = w-margin
        if self._live:
            edge -= 100
            self._button(p, QRectF(edge, 8, 100, 30), "live",
                         self._text("freeze" if self._follow else "navLive"), True, solid=True)
        elif w >= 412 and t.timed:
            edge -= 104
            self._button(p, QRectF(edge, 8, 104, 30), "loop", self._text("navLoop"), self._loop, solid=True)
            if edge-x >= 162:
                for rate in (2., 1., .5):
                    edge -= 48
                    self._button(p, QRectF(edge-4, 8, 46, 30), ("speed", rate),
                                 self._text("navSpeed", scale=f"{rate:g}"), self._speed == rate, compact=True)
                edge -= 10
        if t.timed and edge-x >= 232:
            label(p, QRectF(x, 8, 98, 30), "/ "+self._stamp(t.extent), "medical.muted", "sm", align=_LEFT)
            x += 100
        message = ""
        if self._hint:
            message = self._text(self._hint)
            number = t.number_at(self._offset)
            if self._hint == "navGap" and number is not None:
                message = self._text("navGapAt", number=number)
        elif self._pending:
            message = self._text("reading")
        elif t.gaps:
            _, _, a, b = t.gaps[0]
            message = (self._text("navGaps", count=len(t.gaps)) if len(t.gaps) > 1 else
                       self._text("navRange", first=a, last=b) if b > a else
                       self._text("navGapAt", number=a) if b == a else self._text("navGap"))
        if message and edge-x > 52:
            width = min(edge-x-4, 148)
            rect = QRectF(x+(edge-x-width)*.5, 10, width, 26)
            box(p, rect, "warning.subtle")
            label(p, rect.adjusted(4, 0, -4, 0), message, "warning.hover", "sm", weight="medium")
        elif not t.timed and not message:
            label(p, QRectF(x, 8, edge-x, 30), self._text("navOrdinal"), "medical.muted", "sm", align=_RIGHT)

    def _thumb(self, p, r, point):
        box(p, r, "medical.image", radius=2)
        if record := self._images.get(point.ref):
            _, key, image = record
            factor = min(r.width()/image.width(), r.height()/image.height())
            dst = QRectF(0, 0, image.width()*factor, image.height()*factor)
            dst.moveCenter(r.center())
            if getattr(p, "_instrument_canvas", False):
                self._surface.draw_thumb(p, key, image, dst)
            else:
                p.drawImage(dst, image)
        if r.width() >= 22:
            text = str(point.number)
            text_rect = QRectF(r.x()+2, r.bottom()-19, min(r.width()-4, 14+8*len(text)), 18)
            box(p, text_rect, "medical.image", radius=2, alpha=.76)
            label(p, text_rect, text, "medical.bright", "xs", weight="medium")
        if point == self._actual:
            box(p, r.adjusted(1, 1, -1, -1), None, "medical.teal", 2)

    def _film(self, p):
        t, r = self._view_track, self._lane
        box(p, r, "bg.muted", radius=2)
        columns = min(len(t.points), max(1, round(r.width()/82)))
        edges = {0, t.extent}
        for i in range(1, columns):
            offset = t.extent*i//columns
            k = bisect_right(t.starts, offset)-1
            edges.add(t.starts[k])
        gaps = t.gaps
        # 仅合并落在同一显示列的缺口绘图，命中仍按全部原始区间计算。
        runs = []
        for lo, hi, *_ in gaps:
            if runs and int(self._x(lo)) == int(self._x(runs[-1][1])):
                runs[-1] = runs[-1][0], hi
            else:
                runs.append((lo, hi))
        for lo, hi in runs:
            edges.update((lo, hi))
        edges = sorted(edges)
        previews = sorted((t.starts[t.find(record[0])], record[0]) for record in self._images.values())
        for start, end in zip(edges, edges[1:]):
            x = self._x(start)
            width = self._x(end)-x
            if width < 3:
                continue
            i = t.at(start)
            if i is not None:
                if t.points[i].ref not in self._images and previews:
                    k = bisect_right(previews, (start, -1))
                    if k < len(previews) and previews[k][0] < end:
                        i = t.find(previews[k][1])
                self._thumb(p, QRectF(x+1, r.top(), width-2, r.height()), t.points[i])
        base = r.bottom()+14
        box(p, QRectF(r.x(), base, r.width(), 10), "bg.muted")
        left, right = self._x(self._start), self._x(self._stop)
        box(p, QRectF(left, base, right-left, 10), "primary", radius=2, alpha=.48 if self._loop else .18)
        for lo, hi in runs:
            x = self._x(lo)
            width = max(1., self._x(hi)-x)
            blank = QRectF(x, r.top(), width, r.height())
            box(p, blank, "warning.subtle", radius=0)
            if width > 28:
                label(p, blank, self._text("navGap"), "warning.hover", "xs", weight="medium")
            box(p, QRectF(x, base, width, 10), "warning.subtle", radius=0)
            p.setPen(pen("warning", 1))
            for i in range(1, int(width), 5):
                line(p, x+i, base+10, min(x+i+5, x+width), base)
        if not self._live:
            for name, x in (("first", left), ("last", right)):
                self._markers[name] = QRectF(x-8, base-7, 16, 24)
                box(p, QRectF(x-3, base-6, 6, 22), "primary", radius=2)
        if self._actual and (i := t.find(self._actual.number)) is not None:
            x = self._x(t.starts[i])
            box(p, QRectF(x-1, r.top(), 2, r.height()), "medical.mint", radius=0)
        x = self._x(self._offset)
        p.setPen(pen("medical.teal", 2))
        line(p, x, r.top(), x, base+17)
        triangle(p, x, r.top()-3, 5, "medical.teal")

    def _scale(self, p):
        t, r = self._view_track, self._lane
        y = r.bottom()+30
        step = max(1, t.extent//max(1, int(r.width()//82)))
        base = 10**(len(str(step))-1)
        step = next(n*base for n in (1, 2, 5, 10) if n*base >= step)
        for offset in range(0, t.extent, step):
            x = self._x(offset)
            p.setPen(pen("border.strong"))
            line(p, x, y-2, x, y+3)
            label(p, QRectF(max(1, x-36), y+3, min(72, self.width()-x+12), 18),
                  self._stamp(offset, True), "medical.muted", "xs", align=_LEFT if offset == 0 else Qt.AlignCenter)

    def _footer(self, p, margin):
        w, h, t = self.width(), self.height(), self._view_track
        y = h-40
        p.setPen(pen("border.subtle"))
        line(p, margin, y-6, w-margin, y-6)
        each = min(86, (w-2*margin-12)/3)
        center = w/2
        fields = [("prev", "navPrev"), ("toggle", "navPause" if self._playing else "navPlay"), ("next", "navNext")]
        if self._live:
            fields[1] = ("live2", "freeze" if self._follow else "navLive")
        if not t.timed and not self._live:
            fields[1] = ("ordinal", "navOrdinal")
        for n, (key, text) in enumerate(fields):
            r = QRectF(center-each*.5+(n-1)*(each+6), y+3, each, 30)
            if key == "ordinal":
                label(p, r, self._text(text), "medical.muted", "xs")
            else:
                self._button(p, r, key, self._text(text), n == 1, solid=True)
        width = center-each*1.5-margin-14
        if width > 66:
            if self._live:
                title = self._text("navNewest", number=self._track.numbers[-1])
            elif self._loop:
                title = self._text("navRangeLabel", a=self._stamp(self._start, True),
                                   b=self._stamp(self._stop if t.timed else self._stop-1, True))
            else:
                title = self._text("frames", count=len(t.points))
            label(p, QRectF(margin, y, width, 36), title, "medical.muted", "sm", align=_LEFT)
            text = self._text("navDisplay", number=self._actual.number) if self._actual else self._text("reading")
            label(p, QRectF(w-margin-width, y, width, 36), text, "medical.muted", "sm", align=_RIGHT)

    def _loop_edge(self, key, i):
        t = self._view_track
        a = t.at(self._start)
        b = t.at(self._stop-1)
        if key == "first":
            a = min(b, i)
        else:
            b = max(a, i)
        self.set_loop(t.numbers[a], t.numbers[b])

    def _action(self, key):
        if not self._view_track or self._readonly:
            return
        t = self._view_track
        if key in ("prev", "next"):
            self.step(-1 if key == "prev" else 1)
        elif key == "loop":
            self.set_loop(t.numbers[t.at(self._start)], t.numbers[t.at(self._stop-1)], enabled=not self._loop)
        elif key == "toggle":
            self.freeze() if self._playing else self.play()
        elif key in ("live", "live2"):
            self.freeze() if self._follow else self.follow_latest()
        elif isinstance(key, tuple) and key[0] == "speed":
            self.set_speed(key[1])

    def keyPressEvent(self, event):
        if self._readonly or not self._view_track:
            return super().keyPressEvent(event)
        k, t = event.key(), self._view_track
        n = 10 if event.modifiers() & Qt.ShiftModifier else 1
        if k in (Qt.Key_Left, Qt.Key_Right):
            self.step(n if k == Qt.Key_Right else -n)
        elif k in (Qt.Key_Home, Qt.Key_End):
            self.seek(t.numbers[0 if k == Qt.Key_Home else -1])
        elif k == Qt.Key_Space:
            self._action("live" if self._live else "toggle")
        elif k in (Qt.Key_I, Qt.Key_O, Qt.Key_L) and not self._live:
            if k == Qt.Key_L:
                self._action("loop")
            elif (i := t.at(self._offset)) is not None:
                self._loop_edge("first" if k == Qt.Key_I else "last", i)
        else:
            return super().keyPressEvent(event)
        event.accept()

    def _point(self, point):
        t = self._view_track
        where = self._where(point)
        if self._drag == "seek":
            self._move(where, "drag")
        elif self._drag in self._markers:
            i = bisect_right(t.starts, where)-1
            if self._drag == "last" and i and abs(t.starts[i]-where) < abs(t.ends[i]-where):
                i -= 1
            self._loop_edge(self._drag, i)

    def mousePressEvent(self, event):
        if self._readonly:
            return
        pos = event.position()
        if event.button() == Qt.LeftButton and self._lane:
            for key, rect in self._markers.items():
                if rect.contains(pos):
                    self._drag = key
                    event.accept()
                    return
            if self._lane.adjusted(0, -4, 0, 38).contains(pos):
                # 在已绘制的窗口上命中，不能先回退到上一次确认的索引再解释本次坐标。
                self._drag = "seek"
                self._seek_on(self._view_track, self._where(pos), "drag")
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not self._readonly and self._drag and self._lane:
            self._point(event.position())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag and event.button() == Qt.LeftButton:
            if self._lane and not self._readonly:
                self._point(event.position())
            self._drag = None
            event.accept()
            return
        super().mouseReleaseEvent(event)
