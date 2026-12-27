# -*- coding: utf-8 -*-
"""时间轴控件。请求、鼠标位置、已确认影像与输入末端分别记录。"""

from bisect import bisect_right
from collections import OrderedDict
from math import isfinite
from time import monotonic_ns

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QImage
from shiboken6 import isValid

from ._frame_track import FrameTrack
from ._navigator_scene import NavigatorScene
from ._render.controls import ActionView
from .source import MedicalError


class FrameNavigator(NavigatorScene, ActionView):
    """支持帧号和时间戳的导航条。宿主通过事件负责解码、缓存与显示。"""

    frame_requested = Signal(object)
    cursor_changed = Signal(object)
    loop_changed = Signal(object)
    playback_changed = Signal(object)

    def __init__(self, parent=None, *, backend="auto", clock=monotonic_ns, thumbnail_limit=64):
        if type(thumbnail_limit) is not int or not 0 <= thumbnail_limit <= 512:
            raise ValueError("thumbnail_limit")
        self._retained = set()
        super().__init__(parent, backend=backend)
        self._clock = clock
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._limit = thumbnail_limit
        self._images = OrderedDict()
        self._serial = self._skipped = self._bytes = 0
        # 分开持有最新索引、浏览中的索引与已确认帧的索引，三者最多各保留一个有界窗口。
        self._track = self._view_track = self._shown_track = None
        self._actual = self._pending = self._drag = None
        self._lane = None
        self._markers = {}
        self._offset = self._start = self._stop = 0
        self._speed = 1.
        self._playing = self._loop = self._live = self._follow = False
        self._origin = self._base = self._capacity = 0
        self._hint = ""

    def _refresh(self):
        if hasattr(self, "_track"):
            if self.accessibleName() == getattr(self, "_generated_name", ""):
                self._generated_name = self._text("navTitle")
                self.setAccessibleName(self._generated_name)
            if self._actual and not self._focus:
                self.setAccessibleDescription(self._text("navDisplay", number=self._actual.number))
        super()._refresh()

    def _create_surface(self):
        from ._render.filmstrip import FilmSurface
        return FilmSurface(self)

    def sizeHint(self):
        return QSize(850, 208)

    def minimumSizeHint(self):
        return QSize(280, 188)

    def clear(self):
        """停止播放，失效所有请求并释放当前缩略图。"""
        self._timer.stop()
        self._serial += 1
        self._track = self._view_track = self._shown_track = None
        self._actual = self._pending = self._drag = self._lane = None
        self._playing = self._loop = self._live = self._follow = False
        self._bytes = self._skipped = self._offset = self._start = self._stop = 0
        self._images.clear()
        self._retained.clear()
        self._buttons.clear()
        self._markers.clear()
        self._press = self._focus = self._hover = None
        self._hint = ""
        self.setAccessibleDescription("")
        self._refresh()

    def set_document(self, points, *, current=None, live=False, capacity=512):
        """设置有序帧点。current 是已显示的源帧号，未指定时发出首次请求。"""
        points = tuple(points) if points is not None else ()
        if not points:
            self.clear()
            return
        track = FrameTrack(points)
        if type(capacity) is not int or not 1 <= capacity <= 100_000 or live and len(points) > capacity:
            raise ValueError("timeline.capacity")
        number = current if current is not None else (points[-1] if live else points[0]).number
        i = track.find(number)
        if i is None:
            raise MedicalError("timeline.range")
        self.clear()
        self._track, self._capacity = track, capacity
        self._view_track = track
        self._start, self._stop = 0, track.extent
        self._offset = track.starts[i]
        self._live = bool(live)
        self._follow = bool(live and i == len(points)-1)
        if current is not None:
            self._actual = track.points[i]
            self._shown_track = track
        self._move(self._offset, "source")

    def append_frames(self, points):
        """在界面线程交付一批同源有序的实时索引。超出容量淘汰最早的帧，冻结帧独立持有。"""
        points = tuple(points)
        track = self._track
        if not points:
            return False
        if not self._live or not track:
            raise MedicalError("timeline.live")
        if any(p.ref.token != track.points[0].ref.token for p in points):
            return False
        combined = FrameTrack(track.points[-1:]+points)
        incoming = FrameTrack((track.points+points)[-self._capacity:])
        self._track = incoming
        if self._follow:
            self._show_track(incoming)
            self._skipped += max(0, len(combined.points)-2)
            self._move(incoming.starts[-1], "live")
        else:
            # 只推进实时末端。游标、缩略图和相对时间仍属于正在查看的窗口。
            self._refresh()
        return True

    def _show_track(self, track):
        self._view_track = track
        self._start, self._stop = 0, track.extent
        for ref in list(self._images):
            if (point := track.by_ref.get(ref)) is None or point.number != self._images[ref][0]:
                self._evict(ref)

    def set_thumbnail(self, ref, image):
        """按源引用写入缩略图。上限同时受条数与 16 MiB 约束，迟到的图像不接收。"""
        if not self._track or not self._limit:
            return False
        point = self._view_track.by_ref.get(ref)
        if point is None:
            return False
        if not isinstance(image, QImage) or image.isNull():
            raise ValueError("thumbnail")
        copy = image.scaled(256, 192, Qt.KeepAspectRatio, Qt.SmoothTransformation) if (
            image.width() > 256 or image.height() > 192) else image.copy()
        copy = copy.convertToFormat(QImage.Format_RGBA8888_Premultiplied)
        key = copy.cacheKey()
        if ref in self._images:
            self._evict(ref)
        while len(self._images) >= self._limit or self._bytes+copy.sizeInBytes() > (16 << 20):
            self._evict(next(iter(self._images)))
        self._images[ref] = point.number, key, copy
        self._retained.add(key)
        self._bytes += copy.sizeInBytes()
        self._refresh()
        return True

    def _evict(self, ref):
        _, key, thumb = self._images.pop(ref)
        self._bytes -= thumb.sizeInBytes()
        self._retained.discard(key)

    def state(self):
        """分列游标、已确认帧、待完成请求、最新帧、跳过量与播放状态。"""
        t = self._view_track
        return dict(timed=bool(t and t.timed), offset=self._offset,
                    cursor=t.number_at(self._offset) if t else None, displayed=self._actual,
                    pending=dict(self._pending) if self._pending else None,
                    newest=self._track.points[-1] if self._track else None, skipped=self._skipped,
                    mode="playing" if self._playing else "live" if self._follow else "frozen" if self._live else "file",
                    loop=self._loop, interval=(self._start, self._stop), speed=self._speed)

    def present_frame(self, ticket, ref):
        """宿主确认完成显示。传 None 表示失败，过期或不匹配的引用不能替换实际帧。"""
        if not self._pending or self._pending["ticket"] != ticket:
            return False
        if ref is not None and self._pending["ref"] != ref:
            return False
        self._actual = self._pending["point"] if ref else None
        self._shown_track = self._view_track if ref else None
        self._pending = None
        self.setAccessibleDescription(self._text("navDisplay", number=self._actual.number) if ref else self._text("readFailed"))
        self._hint = "" if ref else "readFailed"
        self._refresh()
        return ref is not None

    def _discard(self):
        self._serial += 1
        if self._pending:
            self._skipped += 1
            self._pending = None

    def _move(self, offset, method):
        t = self._view_track
        if t is None:
            return
        self._offset = max(0, min(t.extent-1, int(offset)))
        i = t.at(self._offset)
        point = t.points[i] if i is not None else None
        previous = self._pending
        if previous and previous["point"] != point:
            self._discard()
        self._hint = "navGap" if point is None else ""
        req = None
        if point and self._actual != point and not self._pending:
            self._serial += 1
            req = self._pending = dict(ticket=self._serial, ref=point.ref, number=point.number,
                                       index=i, point=point, method=method)
        self._refresh()
        self.cursor_changed.emit(dict(number=t.number_at(self._offset), offset=self._offset,
                                      timed=t.timed, gap=point is None, method=method))
        if req and self._pending is req:
            self.frame_requested.emit(dict(req))

    def seek(self, number):
        """按源编号定位，缺失帧只移动游标。"""
        if not self._track:
            return
        track = self._view_track
        if not track.numbers[0] <= number <= track.numbers[-1]:
            track = self._track
        self._seek_on(track, track.position(number), "number")

    def seek_time(self, elapsed_ns):
        """按相对起点的纳秒数定位。没有完整时基时拒绝。"""
        if not self._view_track or not self._view_track.timed or type(elapsed_ns) is not int:
            raise MedicalError("timeline.time")
        self._seek_on(self._view_track, elapsed_ns, "time")

    def _seek_on(self, track, position, method):
        current = self._track
        self._pause(restore_frame=False)
        if self._track is not current:
            return
        if track is not self._view_track:
            self._show_track(track)
        self._move(position, method)

    def step(self, delta=1):
        """按编号前进或后退。支持停留在缺失的编号上。"""
        if not self._track or not delta:
            return
        t = self._view_track
        current = t.number_at(self._offset)
        if current is None:
            i = bisect_right(t.starts, self._offset)-1
            current = t.numbers[i if delta > 0 else i+1]
        target = current+int(delta)
        if target > t.numbers[-1] and self._track is not t:
            t = self._track
        self.seek(max(t.numbers[0], min(t.numbers[-1], target)))

    def set_loop(self, first, last, *, enabled=True):
        """设置包含两端的帧号区间，两端必须指向真实帧。"""
        t = self._track
        if not t or self._live:
            raise MedicalError("timeline.loop")
        a, b = t.find(first), t.find(last)
        if a is None or b is None or b < a:
            raise MedicalError("timeline.loop")
        self._start, self._stop = t.starts[a], t.ends[b]
        self._loop = bool(enabled)
        self._rebase()
        self.loop_changed.emit(dict(first=first, last=last, enabled=self._loop))
        self._refresh()

    def set_speed(self, speed):
        """设置回放速率。只有完整可信的时间轴支持自动播放。"""
        if not isfinite(speed) or not .05 <= speed <= 64:
            raise ValueError("timeline.speed")
        self._speed = float(speed)
        self._rebase()
        self._refresh()

    def _rebase(self):
        self._origin = self._clock()
        self._base = self._offset

    def play(self):
        """按源时间播放。没有时基时返回 False，保留手动逐帧。"""
        t = self._track
        if not t or not t.timed or self._live:
            return False
        if self._loop and not self._start <= self._offset < self._stop:
            self._move(self._start, "loop")
        elif not self._loop and self._offset >= t.extent-1:
            self._move(0, "play")
        self._playing = True
        self._rebase()
        if self._running():
            self._timer.start(12)
        self.playback_changed.emit(self.state())
        self._refresh()
        return True

    def freeze(self):
        """暂停播放或锁住已确认的实时帧，后台继续接收索引。"""
        self._pause(restore_frame=True)

    def _pause(self, *, restore_frame):
        self._timer.stop()
        if self._playing or self._live:
            self._discard()
        if restore_frame and self._live and self._actual and self._shown_track:
            # 最新请求可能尚未完成，已确认帧也可能已经退出实时窗口。
            if self._view_track.by_ref.get(self._actual.ref) != self._actual:
                self._show_track(self._shown_track)
            i = self._view_track.find(self._actual.number)
            self._offset = self._view_track.starts[i]
            self._hint = ""
        if self._playing or self._follow:
            self._playing = self._follow = False
            self.playback_changed.emit(self.state())
        self._refresh()

    def follow_latest(self):
        """直接请求最新完整帧，不快放积压。"""
        if self._live and self._track:
            self._follow = True
            self._show_track(self._track)
            self._move(self._track.starts[-1], "live")
            self.playback_changed.emit(self.state())

    def _tick(self):
        if not self._playing or not self._track:
            return
        t = self._track
        offset = self._base+round((self._clock()-self._origin)*self._speed)
        if self._loop:
            offset = self._start+(offset-self._start)%(self._stop-self._start)
        else:
            if offset >= t.extent:
                self.freeze()
                offset = t.extent-1
        if offset > self._offset:
            self._skipped += max(0, bisect_right(t.starts, offset)-bisect_right(t.starts, self._offset)-1)
        self._move(offset, "play")

    def on_ui_deactivated(self):
        super().on_ui_deactivated()
        if (timer := getattr(self, "_timer", None)) is not None and isValid(timer):
            timer.stop()

    def on_ui_activated(self):
        super().on_ui_activated()
        self._rebase()
        if self._playing:
            self._timer.start(12)
