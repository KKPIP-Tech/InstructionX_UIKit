# -*- coding: utf-8 -*-
"""字幕预览、虚拟表格和帧精度的双语字幕轨。"""

from bisect import bisect_left
from math import ceil, floor

from PySide6.QtCore import QAbstractTableModel, QEvent, QModelIndex, QRectF, Qt, Signal
from PySide6.QtGui import QImage

from ..i18n import tr
from ..media._surface import Surface, ink
from ..media._ruler import _steps
from ..media.edits import identity
from ..media.sequence import EditConflict
from ..theme import T
from .text_area import TextArea


class CueText(TextArea):
    composing_changed = Signal(bool)

    def __init__(self, parent):
        super().__init__(parent=parent, min_rows=2)
        self.setAcceptRichText(False)
        self.composing = False

    def inputMethodEvent(self, event):
        # 先锁住提交，Qt 消化最终的 commitString 后才放开。
        if event.preeditString() and not self.composing:
            self.composing = True
            self.composing_changed.emit(True)
        super().inputMethodEvent(event)
        if self.composing and not event.preeditString():
            self.composing = False
            self.composing_changed.emit(False)

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride and getattr(self, "composing", False):
            event.accept()
            return True
        return super().event(event)

    def offset(self):
        units = self.textCursor().position()
        return len(self.toPlainText().encode("utf-16-le")[:units*2].decode("utf-16-le"))


class CueModel(QAbstractTableModel):
    headings = ("startAt", "cueEnd", "cueEditor", "cueIssue")

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.rows, self.indexes = (), {}

    def refresh(self, rows):
        self.beginResetModel()
        self.rows = tuple(rows)
        self.indexes = {c.id: i for i, c in enumerate(self.rows)}
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.headings)

    def headerData(self, i, orientation, role):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal and 0 <= i < len(self.headings):
            return tr(self.view, "media."+self.headings[i])
        return None

    def data(self, index, role):
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        c, v = self.rows[index.row()], self.view
        issues = v._track.issues.get(c.id)
        if role == Qt.UserRole:
            return c.id
        if role == Qt.ToolTipRole:
            return c.text+"\n"+v.problem_text(issues[0]) if issues else c.text
        if role == Qt.BackgroundRole and c.id in v._active:
            return ink("primary", .14)
        if role == Qt.ForegroundRole and issues and index.column() != 2:
            return ink("danger")
        if role != Qt.DisplayRole:
            return None
        state = "locked" if c.locked else "cue"+issues[0].rule.title() if issues else "cueReady"
        tc = v._track.clock.timecode
        return (tc(c.start), tc(c.end), c.text, tr(v, "media."+state))[index.column()]


class CaptionPicture(Surface):
    def __init__(self, view, backend):
        super().__init__(view, backend=backend)
        self.view, self.image = view, QImage()
        self.safe = (.06, .08, .88, .84)
        self.setMinimumHeight(116)

    def _draw(self, p):
        w, h = self.width(), self.height()
        frame = QRectF(self.rect())
        p.box(frame, "bg.subtle", T("radius.sm"))
        if not self.image.isNull():
            a = min(w/self.image.width(), h/self.image.height())
            iw, ih = self.image.width()*a, self.image.height()*a
            frame = QRectF((w-iw)/2, (h-ih)/2, iw, ih)
            p.image(frame, self.image)
        x, y, rw, rh = self.safe
        safe = QRectF(frame.x()+x*frame.width(), frame.y()+y*frame.height(), rw*frame.width(), rh*frame.height())
        v = self.view
        rows = []
        for c in v._current():
            s = v._body.toPlainText() if c.id == v._selected and v._dirty else c.text
            rows.extend(s.splitlines())
        if not rows:
            return
        height = min(26, safe.height()/len(rows))
        for i, s in enumerate(reversed(rows)):
            if not s:
                continue
            width = min(safe.width(), self.fontMetrics().horizontalAdvance(s)+34)
            box = QRectF(safe.center().x()-width/2, safe.bottom()-(i+1)*height, width, height)
            p.box(box, ink("text.primary", .86), 4)
            p.text(box.adjusted(6, 0, -6, 0), s, "bg.base", "center", "md", True)


class CueLane(Surface):
    def __init__(self, view, backend):
        super().__init__(view, backend=backend)
        self.view, self.drag, self.candidate = view, None, None
        self.hits = []
        self.source_revision = None
        self.edges = ()
        self.tolerance = 0
        self.wave = ()
        self.setFixedHeight(104)

    def x(self, frame):
        return 6+float(self.view._window.x(frame, max(1, self.width()-12)))

    def at(self, point):
        return round(self.view._window.at(point.x()-6, max(1, self.width()-12)))

    def _draw(self, p):
        v = self.view
        w, clock = v._window, v._track.clock
        pixels = max(1, self.width()-12)
        major, minor = _steps(w.duration/clock.rate, pixels, clock.rate, 116)
        step = major*clock.rate/minor
        p.line(6, 28, pixels+6, 28, "border.strong")
        for i in range(ceil(w.start/step), floor(w.end/step)+1):
            frame = i*step
            x = self.x(frame)
            p.line(x, 20 if not i % minor else 24, x, 28, "border.strong")
            if not i % minor:
                label = clock.timecode(round(frame))
                p.text(QRectF(max(1, min(pixels-92, x-48)), 0, 96, 20),
                       label, "text.secondary", "center", "xs")
        if self.wave:
            start, end, peaks = self.wave
            lo, hi = max(0, int(self.x(start))), min(self.width(), ceil(self.x(end)))
            scale = len(peaks)/(self.x(end)-self.x(start))
            left = self.x(start)
            spans = []
            for x in range(lo, hi, 2):
                a = max(0, int((x-left)*scale))
                b = min(len(peaks), ceil((x+2-left)*scale))
                dy = 14*max(peaks[a:b], default=0)
                spans.append((x, 46-dy, x, 46+dy))
            p.lines(spans, "text.secondary")
        self.hits.clear()
        langs = v.languages()
        cues = v._track.visible(w.start, w.end)
        rows = {}
        for i, language in enumerate(langs):
            row = [c for c in cues if c.language == language]
            if i and langs:
                pairs = {c.pair for c in row if c.pair}
                for c in cues:
                    if c.language == langs[0] and c.pair and c.pair not in pairs:
                        left, right = self.x(c.start), self.x(c.end)
                        p.text(QRectF(left+6, 66+36*i, right-left-12, 28),
                               tr(v, "media.cueMissing"), "text.secondary", "center")
            depth = {}
            for c in row:
                level = 0
                if v._track.policy.allow_overlap:
                    while depth.get(level, c.start) > c.start:
                        level += 1
                depth[level] = c.end
                rows[c.id] = (c, i, level)
            levels = max(1, len(depth))
            for c in row:
                _, _, level = rows[c.id]
                l, r = self.x(c.start), self.x(c.end)
                top = 64+36*i+32*level/levels
                rect = QRectF(l+1, top, max(2, r-l-2), 32/levels)
                selected = c.id == v._selected
                p.box(rect, "primary.subtle" if selected or c.id in v._active else "bg.subtle",
                      4, border="primary" if selected else "border")
                visible = rect.intersected(QRectF(self.rect()))
                p.text(visible.adjusted(8, 0, -8, 0), c.text.replace("\n", " "), "primary" if selected else "text.primary")
                if c.pin is not None:
                    p.dot(self.x(c.pin), top+3, 3, "primary")
                self.hits.append((rect, c))
        problems = v._problems if self.candidate else v._track.problems
        for problem in problems:
            if problem.rule == "overlap" and problem.ids[0] in rows:
                top = 64+36*rows[problem.ids[0]][1]
                x, end = max(0, self.x(problem.start)), min(self.width(), self.x(problem.end))
                if x < end:
                    p.box(QRectF(x, top, end-x, 32), ink("danger", .16))
                    p.lines(((a, top+32, min(end, a+6), top) for a in range(int(x), ceil(end), 4)), "danger")
        if self.candidate:
            c, i = self.candidate
            left = self.x(c.start)
            p.box(QRectF(left, 64+36*i, self.x(c.end)-left, 32),
                  ink("primary", .22), 4, border="primary", width=2)
            if c.pin is not None:
                a = self.x(c.pin)
                p.line(a, 52, a, 64+36*i, "primary", 2)
        head = self.x(v._position)
        if 0 <= head <= self.width():
            p.line(head, 30, head, self.height(), "primary", 1.5)
            p.polygon(((head-6, 20), (head+6, 20), (head+6, 26), (head, 32), (head-6, 26)), "primary")

    def mousePressEvent(self, event):
        v = self.view
        if event.button() != Qt.LeftButton or v._body.composing:
            return
        pos = event.position()
        for rect, c in reversed(self.hits):
            if rect.contains(pos):
                if not v.select_cue(c.id, notify=True, origin="track") or c.locked or v._blocked():
                    return
                side = "start" if pos.x()-rect.left() < 8 else "end" if rect.right()-pos.x() < 8 else "move"
                self.setFocus(Qt.MouseFocusReason)
                self.drag = (c, side, pos.x(), identity())
                return
        v.seek_requested.emit("", self.at(pos), "ruler")

    def _trial(self, point, final):
        c, side, origin, op = self.drag
        v = self.view
        delta = round((point.x()-origin)*float(v._window.duration)/max(1, self.width()-12))
        ref = (c.end if side == "end" else c.start)+delta
        target = None
        if self.edges and self.tolerance and delta:
            i = bisect_left(self.edges, ref)
            near = min(self.edges[max(0, i-1):i+1], key=lambda f: abs(f-ref))
            if abs(near-ref) <= self.tolerance:
                delta += near-ref
                target = near
        a, b = c.start+(0 if side == "end" else delta), c.end+(0 if side == "start" else delta)
        context = {"snap": target, "offset": 0 if target is None else target-ref, "side": side,
                   "source_revision": self.source_revision}
        try:
            edit = v._track.trim(c.id, a, b, linked=v._link.isChecked(), preview=not final,
                                 context=context, operation_id=op)
            if final:
                v._validate_anchors(edit)
        except EditConflict as exc:
            self.candidate = None
            v._session.cancel()
            v._error(exc)
            return
        if final:
            v._submit(edit)
        else:
            self.candidate = next(x for x in edit.after if x.id == c.id), v.languages().index(c.language)
            v._session.preview(edit)
            v._conflicts(edit.context["problems"])
            status = tr(v, "media.cueMotion", start=a, end=b, count=b-a)
            if target is not None:
                status += "  ·  "+tr(v, "media.cueSnap", frame=target, delta=target-ref)
            v._report(status)

    def mouseMoveEvent(self, event):
        if self.drag:
            self._trial(event.position(), False)
            self.redraw()
        else:
            x = event.position().x()
            edge = any(rect.contains(event.position()) and min(x-rect.left(), rect.right()-x) < 8
                       for rect, _ in self.hits)
            self.setCursor(Qt.SizeHorCursor if edge else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if self.drag and event.button() == Qt.LeftButton:
            self._trial(event.position(), True)
            self.drag = self.candidate = None
            self.redraw()

    def wheelEvent(self, event):
        if not self.drag:
            v = self.view
            size = max(1, self.width()-12)
            f = min(v._window.duration, 1.25 if event.angleDelta().y() > 0 else .8)
            v._window = v._window.zoom(f, event.position().x()-6, size)
            v.window_changed.emit(v._window)
            self.redraw()

    def cancel(self):
        self.drag = self.candidate = None
        self.view._session.cancel()
        self.redraw()

    def event(self, event):
        if event.type() in (QEvent.FocusOut, QEvent.Hide) and getattr(self, "drag", None):
            self.cancel()
            self.view._conflicts(self.view._track.problems)
            self.view._report()
        return super().event(event)
