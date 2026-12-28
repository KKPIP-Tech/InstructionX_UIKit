# -*- coding: utf-8 -*-
"""胶片源监看、帧级选段及交给宿主的插入请求。"""

from bisect import bisect_left
from itertools import pairwise
from math import ceil, floor

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media._rows import ToolRow
from ..media._targets import edge_radius
from ..media._surface import Surface
from ..media.assets import MediaAsset, ThumbnailRequest, Thumbnails, range_mime
from ..media.timing import MediaWindow
from ..theme import T, set_font
from .button import Button
from .checkbox import CheckBox
from .dialog import overlay_color
from .line_edit import LineEdit
from .media_waveform import _envelope
from .segmented import SegmentedControl


class _Film(Surface):
    def __init__(self, owner, backend):
        super().__init__(owner, backend=backend)
        self.owner = owner
        self.gesture = self.preview = self.hover = self.cursor_pos = None
        self._failed = []
        self._skimming = False
        self.scroll = QTimer(self)
        self.scroll.setInterval(40)
        self.scroll.timeout.connect(self._pan)
        self.probe = QTimer(self)
        self.probe.setSingleShot(True)
        self.probe.timeout.connect(self._skim)

    def film(self):
        return QRectF(16, 52, max(1, self.width()-32), self.owner._height())

    def x(self, frame):
        return self._project(self.owner._source.at(frame))

    def _project(self, pts):
        r = self.film()
        return r.left()+float(self.owner._window.x(pts, r.width()))

    def at(self, x):
        r, v = self.film(), self.owner
        t = v._window.at(x-r.left(), r.width())
        return min(v._source.end-1, v._source.frame_at(t))

    def _cells(self, r):
        v = self.owner
        w, source = v._window, v._source
        if v._cuts:
            points = v._cuts
            start = max(0, bisect_left(points, w.start)-1)
            for i in range(start, len(points)-1):
                a, b = points[i], points[i+1]
                if a >= w.end:
                    break
                if b > w.start:
                    yield max(w.start, a), min(b, w.end), 0
            return
        last = source.frame_at(w.end)
        visible = last-source.frame_at(w.start)+int(source.at(last) < w.end)
        count = max(1, min(visible, round(r.width()/96)))
        step = w.duration/count
        for i in range(count):
            yield w.start+i*step, w.start+(i+1)*step, 0
        start = w.end if v._forward else w.start-step
        for i in range(ceil(count/2)):
            a = start+i*step*(1 if v._forward else -1)
            if source.at(source.start) <= a < source.at(source.end):
                yield a, min(source.at(source.end), a+step), 1

    def _ticks(self, p, r):
        # 保留等距刻线。首尾时码贴内边界排版，中间仅显示完整且不重复的标签。
        asset, window = self.owner._source, self.owner._window
        count = max(1, int(r.width()//112))
        gap = T("layout.inline.gap")
        end = asset.clock.timecode(asset.frame_at(window.end))
        reserve = r.right()-ceil(p.text_width(end))-2
        previous, edge = None, r.left()
        for i in range(count+1):
            x = r.left()+r.width()*i/count
            label = asset.clock.timecode(asset.frame_at(window.at(i, count)))
            width = min(r.width(), ceil(p.text_width(label))+2)
            px = max(r.left(), min(x-width/2, r.right()-width))
            if (px >= edge and previous != label and
                    (i in (0, count) or label != end and px+width+gap <= reserve)):
                p.text(QRectF(px, 4, width, 24), label, "text.secondary", "center")
                previous, edge = label, px+width+gap
            p.line(x, 30, x, 46, "border.strong")

    def _draw(self, p):
        v, r = self.owner, self.film()
        asset = v._source
        self._failed = []
        if not asset:
            p.box(r, "bg.subtle", T("radius.sm"))
            p.text(r, tr(v, "media.noSource"), "text.secondary", "center")
            return
        dpr = self.devicePixelRatioF()
        requested = []
        self._ticks(p, r)
        p.line(r.left(), 46, r.right(), 46, "border.strong")
        with p.clip(r):
            for a, b, priority in self._cells(r):
                frame = min(asset.end-1, asset.frame_at((a+b)/2))
                x = self._project(a)
                rect = QRectF(x, r.y(), max(1, self._project(b)-x), r.height())
                size = max(1, round(min(256, rect.width())*dpr)), round(r.height()*dpr)
                req = ThumbnailRequest.for_asset(asset, frame, size, priority)
                requested.append(req)
                if priority:
                    continue
                image = v._images.get(req)
                if image is not None:
                    p.image(rect, image)
                else:
                    p.box(rect, "bg.muted")
                    if req.key in v._images.failed:
                        self._failed.append((rect, req))
                        label = tr(v, "media.decodeError")
                    else:
                        label = asset.clock.timecode(frame)
                    p.text(rect.adjusted(4, 0, -4, 0), label, "text.secondary", "center")
                p.line(x, r.top(), x, r.bottom(), "border")
            span = self.preview or v._selection
            if span:
                a, b = map(self.x, span)
                for left, right in ((r.left(), min(r.right(), a)), (max(b, r.left()), r.right())):
                    if right > left:
                        p.box(QRectF(left, r.top(), right-left, r.height()), overlay_color())
                p.box(QRectF(a, r.top()+1, b-a, r.height()-2), None, 3, border="primary", width=2)
                for edge, dx in ((a, 0), (b, -12)):
                    px = edge+(dx if b-a >= 24 else -12-dx)
                    p.box(QRectF(px, r.top(), 12, r.height()), "primary", 3)
                    p.line(px+6, r.center().y()-10, px+6, r.center().y()+10, "on.primary", 2)
        v._images.update(requested)
        if asset.groups and v.waveform_visible():
            wave = QRectF(r.left(), r.bottom()+8, r.width(), 48)
            p.box(wave, "bg.subtle", T("radius.sm"))
            if v._wave:
                block = v._wave
                total = asset.at(asset.end)-asset.at(asset.start)
                low = (v._window.start-asset.at(asset.start))/total
                high = (v._window.end-asset.at(asset.start))/total
                a = floor(block.start+(block.end-block.start)*low)
                b = ceil(block.start+(block.end-block.start)*high)
                _envelope(p, wave, block.columns(a, b, int(r.width()*dpr)), dpr, 1., "primary")
            else:
                p.text(wave, tr(v, "media.loading"), "text.secondary", "center")
        if self.hover is not None:
            x = self.x(self.hover)
            p.line(x, 34, x, r.bottom()+4, "primary", 2)
            p.polygon(((x-6, 31), (x+6, 31), (x, 40)), "primary")
            rect = QRectF(max(0, min(x-55, self.width()-110)), 0, 110, 26)
            p.box(rect, "primary", T("radius.sm"))
            p.text(rect, asset.clock.timecode(self.hover), "on.primary", "center")

    def mousePressEvent(self, event):
        v = self.owner
        if not v._source or self.gesture:
            return
        if event.button() == Qt.RightButton:
            for rect, req in self._failed:
                if rect.contains(event.position()):
                    v.retry_thumbnail(req)
                    return
            return
        if not v._source.editable or event.button() != Qt.LeftButton:
            return
        self.setFocus(Qt.MouseFocusReason)
        x = event.position().x()
        span = v._selection
        kind = "new"
        if span:
            a, b = map(self.x, span)
            if min(abs(x-a), abs(x-b)) <= edge_radius(self, 12):
                kind = "left" if abs(x-a) <= abs(x-b) else "right"
            elif a < x < b:
                kind = "insert"
        self.probe.stop()
        self.gesture = kind, self.at(x), event.position(), span

    def mouseMoveEvent(self, event):
        if not self.owner._source:
            return
        self.cursor_pos = event.position()
        self.hover = self.at(self.cursor_pos.x())
        if self.gesture:
            kind, _, start, span = self.gesture
            if kind == "insert" and (self.cursor_pos-start).manhattanLength() >= 8:
                source_range = self.owner._source.source_range(*span)
                self.cancel()
                drag = QDrag(self)
                drag.setMimeData(range_mime(source_range))
                drag.exec(Qt.CopyAction)
                drag.deleteLater()
                return
            if self.cursor_pos.x() < 16 or self.cursor_pos.x() > self.width()-16:
                self.scroll.start()
            else:
                self.scroll.stop()
            self._preview()
        if self.hover is not None and not self.probe.isActive():
            self.probe.start(16)
        self.redraw()

    def _preview(self):
        if not self.gesture:
            return
        kind, anchor, start, span = self.gesture
        t = self.hover = self.at(self.cursor_pos.x())
        if kind == "left":
            self.hover = min(t, span[1]-1)
            self.preview = self.hover, span[1]
        elif kind == "right":
            self.hover = max(span[0], t)
            self.preview = span[0], self.hover+1
        elif kind == "new" and (self.preview or (start-self.cursor_pos).manhattanLength() > 2):
            self.preview = min(anchor, t), max(anchor, t)+1
        self.owner._refresh()

    def _pan(self):
        if not self.gesture:
            self.scroll.stop()
            return
        v, r = self.owner, self.film()
        direction = -1 if self.cursor_pos.x() < r.left() else 1
        w = v._window.moved(direction*max(v._step, v._window.duration/40))
        before = v._window
        v._set_times(w, dragging=True)
        if v._window == before:
            self.scroll.stop()
            return
        self._preview()
        if self.hover is not None and not self.probe.isActive():
            self.probe.start(16)

    def mouseReleaseEvent(self, event):
        if not self.gesture or event.button() != Qt.LeftButton:
            return
        v = self.owner
        serial = v._source_serial
        self.cursor_pos = event.position()
        self._preview()
        span, frame = self.preview, self.at(event.position().x())
        # 先结束临时监看，防止最后一次延迟回调盖住已确认定位。
        self.cancel()
        if serial != v._source_serial or self.gesture:
            return
        if span is None:
            v.seek_requested.emit(frame)
        elif span != v._selection:
            v.request_range(*span)

    def _skim(self):
        self._skimming = self.hover is not None
        self.owner.scrubbed.emit(self.hover)

    def cancel(self):
        active = self.gesture is not None or self.hover is not None or self._skimming
        restore = self.preview is not None
        self.gesture = self.preview = self.hover = self.cursor_pos = None
        self.scroll.stop()
        self.probe.stop()
        if restore:
            self.owner._refresh()
        elif active:
            self.redraw()
        if self._skimming:
            self._skim()
        return active

    def leaveEvent(self, event):
        if not self.gesture:
            self.cancel()
        super().leaveEvent(event)

    def wheelEvent(self, event):
        v = self.owner
        if not v._source or self.gesture:
            return
        r = self.film()
        factor = min(v._window.duration/v._step, 1.25 if event.angleDelta().y() > 0 else .8)
        w = v._window.zoom(factor, event.position().x()-r.left(), r.width())
        v._set_times(w)
        event.accept()

    def event(self, event):
        if (event.type() in (QEvent.FocusOut, QEvent.Hide, QEvent.WindowDeactivate, QEvent.UngrabMouse)
                and (getattr(self, "gesture", None) or getattr(self, "hover", None) is not None)):
            self.cancel()
        return super().event(event)


class Filmstrip(QWidget):
    """按素材身份和帧时间戳请求缩略图，不依赖文件、工程或播放时钟。"""

    thumbnail_requested = Signal(object)
    request_cancelled = Signal(object)
    scrubbed = Signal(object)
    seek_requested = Signal(object)
    range_requested = Signal(object)
    insert_requested = Signal(object)

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent)
        self._source = self._selection = self._window = self._wave = None
        self._cuts = ()
        self._source_serial = 0
        self._forward = True
        self._images = Thumbnails(self)
        self._images.requested.connect(self.thumbnail_requested)
        self._images.cancelled.connect(self.request_cancelled)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(T("layout.inline.gap"))
        top = ToolRow(self)
        title = QLabel(self)
        bind_text(title, "media.filmstrip")
        set_font(title, "title.sm", "semibold")
        self._name = QLabel(self)
        self._name.setTextFormat(Qt.PlainText)
        self._density = SegmentedControl(parent=self)
        bind_text(self._density, "media.filmstrip", "accessibleName")
        top.addWidget(title)
        top.addWidget(self._name)
        top.addStretch(1)
        self._show_wave = CheckBox(parent=self, checked=True)
        bind_text(self._show_wave, "media.waveform")
        top.addWidget(self._show_wave)
        top.addWidget(self._density)
        col.addWidget(top)
        self._view = _Film(self, backend)
        self._images.ready.connect(self._view.redraw)
        self._density.currentChanged.connect(self._refresh)
        self._show_wave.toggled.connect(self._refresh)
        bind_text(self._view, "media.filmstrip", "accessibleName")
        col.addWidget(self._view)
        row = ToolRow(self)
        self._fields = []
        for key in ("startAt", "outFrame"):
            field = LineEdit(parent=self)
            bind_text(field, "media."+key, "accessibleName")
            bind_text(field, "media."+key, "placeholderText")
            row.addWidget(field, 1)
            self._fields.append(field)
        for key, callback in (("apply", self._apply), ("retry", self._retry_all)):
            btn = Button(parent=self)
            bind_text(btn, "media."+key)
            btn.clicked.connect(callback)
            if key == "retry":
                bind_text(btn, "media.retryCell", "toolTip")
            row.addWidget(btn)
        self._insert = Button(variant="primary", parent=self)
        bind_text(self._insert, "media.insert")
        self._insert.clicked.connect(self._send)
        row.addWidget(self._insert)
        col.addWidget(row)
        self._status = QLabel(self)
        self._status.setTextFormat(Qt.PlainText)
        self._status.setWordWrap(True)
        set_font(self._status, "sm")
        col.addWidget(self._status)
        col.addStretch(1)
        watch(self)
        self._retranslate()

    def _retranslate(self):
        i = self._density.current()
        self._density.set_items([tr(self, "media."+k) for k in ("compact", "normal", "large")], emit=False)
        self._density.set_current(i if i >= 0 else 1, animate=False, emit=False)
        self._refresh()

    def _height(self):
        return (48, 90, 144)[self._density.current()]

    def viewport(self):
        return self._view

    def set_source(self, asset, *, cuts=(), waveform=None):
        if asset is not None and not isinstance(asset, MediaAsset):
            raise TypeError("需要 MediaAsset")
        if asset and self._source and asset.id == self._source.id and asset.revision < self._source.revision:
            return False
        self._source_serial += 1
        serial = self._source_serial
        self._view.cancel()
        if serial != self._source_serial:
            return False
        self._images.clear(reset=True)
        if serial != self._source_serial:
            return False
        self._view._failed.clear()
        self._source, self._selection, self._wave = asset, None, waveform
        self._cuts = ()
        if asset:
            self._window = MediaWindow(asset.at(asset.start), asset.at(asset.end))
            self._step = 1/asset.frame_rate
            if asset.pts:
                self._step = min(asset.end_pts-asset.pts[-1],
                                 min((b-a for a, b in pairwise(asset.pts)), default=self._window.duration))
            if cuts:
                boundaries = {asset.start, asset.end, *(i for i in cuts if asset.start < i < asset.end)}
                self._cuts = tuple(asset.at(i) for i in sorted(boundaries))
        self._refresh()
        return True

    def set_window(self, start, end):
        if not self._source:
            return False
        w = MediaWindow(start, end)
        if w.duration < 1:
            raise ValueError("视窗不能短于一帧")
        src = self._source
        w = w.bounded(MediaWindow(src.start, src.end))

        def presentation(t):
            frame = floor(t)
            a = src.at(frame)
            return a if frame == t else a+(t-frame)*(src.at(frame+1)-a)

        self._set_times(MediaWindow(presentation(w.start), presentation(w.end)))
        return True

    def _set_times(self, w, *, dragging=False):
        src = self._source
        window = w.bounded(MediaWindow(src.at(src.start), src.at(src.end)))
        if window == self._window:
            return
        self._forward = window.start >= self._window.start
        self._window = window
        self._view._failed.clear()
        if not dragging:
            self._view.cancel()
        self._view.redraw()

    def cancel_scrub(self):
        """撤销胶片掠览和正在进行的取段，保留已确认的范围与项目位置。"""
        return self._view.cancel()

    def set_selection(self, span):
        if span is not None:
            if not self._source:
                raise ValueError("尚未选择素材")
            self._source.source_range(*span)
        self._selection = tuple(span) if span else None
        self._refresh()

    def selection(self):
        return self._selection

    def request_range(self, start, end):
        if self._source and self._source.editable and (start, end) != self._selection:
            self.range_requested.emit(self._source.source_range(start, end))

    def put_thumbnail(self, request, image, *, actual_pts=None):
        return self._images.put(request, image, actual_pts=actual_pts)

    def retry_thumbnail(self, request):
        """只重试仍在当前视窗的失败格。也可在失败格上单击鼠标右键。"""
        return self._images.retry(request.key)

    def _retry_all(self):
        self._images.retry()

    def set_waveform_visible(self, visible=True):
        """切换波形，不改变音频流选择、选段和素材身份。"""
        self._show_wave.setChecked(bool(visible))

    def waveform_visible(self):
        return self._show_wave.isChecked()

    def _apply(self):
        try:
            self.request_range(*(int(f.text()) for f in self._fields))
        except ValueError:
            self._status.setText(tr(self, "media.invalid"))

    def _send(self):
        if self._selection and self._source.editable:
            self.insert_requested.emit(self._source.source_range(*self._selection))

    def _refresh(self):
        src = self._source
        self._show_wave.setEnabled(src is None or bool(src.groups))
        show = bool(src and src.groups and self.waveform_visible())
        self._view.setFixedHeight(self._height()+(112 if show else 56))
        self._name.setText(src.title if src else "")
        span = self._view.preview or self._selection
        for i, edit in enumerate(self._fields):
            if not edit.hasFocus():
                edit.setText(str(span[i]) if span else "")
            edit.setEnabled(bool(src and src.editable))
        self._insert.setEnabled(bool(src and src.editable and self._selection))
        notes = []
        if span:
            a, b = span
            duration = float(src.at(b)-src.at(a))
            notes.append(tr(self, "media.lastSelected", last=b-1, count=b-a, seconds=f"{duration:.3f}"))
        if src and not src.groups:
            notes.append(tr(self, "media.noAudio"))
        if src and not src.editable:
            notes.append(tr(self, "media.noMapping" if src.proxy else "media.offline"))
        self._status.setText("  ·  ".join(notes))
        self._view.redraw()

    def hideEvent(self, event):
        self._view.cancel()
        self._images.clear()
        super().hideEvent(event)
