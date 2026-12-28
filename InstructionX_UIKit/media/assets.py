# -*- coding: utf-8 -*-
"""素材身份、帧缩略图订阅和源范围的拖放协议。图片缓存同时限制条目与字节。"""

from collections import OrderedDict
from dataclasses import dataclass, field, replace
from fractions import Fraction
import json

from PySide6.QtCore import QMimeData, QObject, QTimer, Signal
from PySide6.QtGui import QImage

from .edits import identity
from .peaks import SourceRange
from .timing import FrameClock, rational


@dataclass(frozen=True, slots=True)
class MediaAsset:
    """素材实例与显示路径分离。end_pts 是末帧结束时刻，变帧率时显式提供。"""

    id: str
    title: str
    length: int
    frame_rate: Fraction
    start: int = 0
    revision: int = 0
    kind: str = "video"
    folder: str = ""
    dimensions: tuple = ()
    groups: tuple = ()
    online: bool = True
    proxy: str = ""
    proxy_mapped: bool = False
    color_version: int = 0
    pts: tuple = ()
    end_pts: Fraction | None = None
    references: int = 0
    clock: FrameClock = field(init=False, repr=False)

    def __post_init__(self):
        if (not isinstance(self.id, str) or not self.id or type(self.length) is not int or self.length < 1
                or type(self.start) is not int or self.references < 0 or self.revision < 0):
            raise ValueError("素材标识或范围无效")
        clock = FrameClock(self.frame_rate, self.pts)
        object.__setattr__(self, "clock", clock)
        object.__setattr__(self, "frame_rate", clock.rate)
        object.__setattr__(self, "pts", clock.pts)
        object.__setattr__(self, "groups", tuple(self.groups))
        object.__setattr__(self, "dimensions", tuple(self.dimensions))
        if self.end_pts is not None:
            object.__setattr__(self, "end_pts", rational(self.end_pts))
        if clock.pts and (len(clock.pts) != self.length or self.end_pts is None or self.end_pts <= clock.pts[-1]):
            raise ValueError("变帧率素材需逐帧时间戳和末帧结束时刻")

    @property
    def end(self):
        return self.start+self.length

    @property
    def editable(self):
        return self.online or bool(self.proxy and self.proxy_mapped)

    def at(self, frame):
        """源帧时刻。允许查询排除端时间，不为它请求图片。"""
        if not self.start <= frame <= self.end:
            raise IndexError("帧号越界")
        if self.pts:
            return self.end_pts if frame == self.end else self.pts[frame-self.start]
        return self.clock.at(frame)

    def frame_at(self, seconds):
        """按呈现时刻返回正在显示的源帧，包含非零起点。末端及之后返回排除端。"""
        seconds = rational(seconds)
        if seconds >= self.at(self.end):
            return self.end
        index = self.clock.frame_at(seconds)
        return max(self.start, index+self.start if self.pts else index)

    def source_range(self, start=None, end=None):
        a = self.start if start is None else start
        b = self.end if end is None else end
        if not self.start <= a < b <= self.end:
            raise ValueError("选段超出素材范围")
        return SourceRange(self.id, self.revision, a, b, channels=self.groups)

    def relink_issues(self, replacement, mapping=None):
        """返回有差异的字段和未映射声道组，交给宿主确认。"""
        mapping = mapping or {}
        issues = []
        if (self.start, self.length) != (replacement.start, replacement.length):
            issues.append(("range", replacement.length))
        if (self.frame_rate, self.pts, self.end_pts) != (replacement.frame_rate, replacement.pts, replacement.end_pts):
            issues.append(("timebase", replacement.frame_rate))
        for group in self.groups:
            if mapping.get(group, group) not in replacement.groups:
                issues.append(("group", group))
        return tuple(issues)


@dataclass(frozen=True, slots=True)
class ThumbnailRequest:
    source_id: str
    revision: int
    frame: int
    pts: Fraction
    size: tuple
    color_version: int
    proxy: str
    priority: int = 0
    request_id: str = field(default_factory=identity)

    @classmethod
    def for_asset(cls, asset, frame, size, priority=0):
        if not asset.start <= frame < asset.end:
            raise IndexError("缩略图帧号越界")
        return cls(asset.id, asset.revision, frame, asset.at(frame), tuple(size),
                   asset.color_version, asset.proxy, priority)

    @property
    def key(self):
        return self.source_id, self.revision, self.frame, self.pts, self.size, self.color_version, self.proxy


class Thumbnails(QObject):
    """延后一轮发布，避免绘制入口重入。换窗口或源版本时取消不再需要的订阅。"""

    requested = Signal(object)
    cancelled = Signal(object)
    ready = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.wanted, self.pending, self.cache, self.failed = {}, {}, OrderedDict(), set()
        self.bytes = 0
        self._dispatching = self._redispatch = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._dispatch)

    def update(self, requests):
        visible = {}
        for cmd in requests:
            visible.setdefault(cmd.key, cmd)
        self.wanted = visible
        self.failed.intersection_update(visible)
        if not self.timer.isActive():
            self.timer.start(0)

    def _dispatch(self):
        # 宿主可能在收到请求或取消时同步切页、回填、换源或要求重试。
        if self._dispatching:
            self._redispatch = True
            return
        self._dispatching = True
        try:
            for key, old in tuple(self.pending.items()):
                if key not in self.wanted and self.pending.get(key) is old:
                    del self.pending[key]
                    self.cancelled.emit(old)
            for key, req in sorted(self.wanted.items(), key=lambda kv: kv[1].priority):
                if (self.wanted.get(key) is not req or key in self.cache
                        or key in self.pending or key in self.failed):
                    continue
                req = replace(req, request_id=identity())
                self.pending[key] = req
                self.requested.emit(req)
        finally:
            self._dispatching = False
            if self._redispatch:
                self._redispatch = False
                self.timer.start(0)

    def get(self, cmd):
        entry = self.cache.get(cmd.key)
        if entry:
            self.cache.move_to_end(cmd.key)
            return entry[0]
        return None

    def put(self, cmd, image, *, actual_pts=None):
        if not isinstance(cmd, ThumbnailRequest):
            return False
        k = cmd.key
        if self.pending.get(k) != cmd or k not in self.wanted:
            return False
        if image is not None:
            if (not isinstance(image, QImage) or image.isNull()
                    or image.size().toTuple() != cmd.size or image.sizeInBytes() > 32*1024*1024):
                return False
            try:
                pts = cmd.pts if actual_pts is None else rational(actual_pts)
            except (TypeError, ValueError, OverflowError, ZeroDivisionError):
                return False
        del self.pending[k]
        if image is None:
            self.failed.add(k)
        else:
            size = image.sizeInBytes()
            self.cache[k] = (QImage(image), pts, size)
            self.bytes += size
            while len(self.cache) > 512 or self.bytes > 48*1024*1024:
                self.bytes -= self.cache.popitem(last=False)[1][2]
        self.ready.emit()
        return True

    def clear(self, *, reset=False):
        self.timer.stop()
        self.wanted.clear()
        pending = tuple(self.pending.values())
        self.pending.clear()
        self._redispatch = False
        if reset:
            self.cache.clear()
            self.failed.clear()
            self.bytes = 0
        for req in pending:
            self.cancelled.emit(req)

    def retry(self, key=None):
        if key is None:
            self.failed.clear()
        elif key in self.failed and key in self.wanted:
            self.failed.remove(key)
        else:
            return False
        self._dispatch()
        return True


_MIME = "application/x-instructionx-media-range"


def range_mime(span):
    """传稳定 ID 与源范围，不在拖放负载里携带文件或媒体内容。"""
    data = QMimeData()
    data.setData(_MIME, json.dumps([span.source_id, span.revision, span.start, span.end, span.unit,
                                  span.stream_id, span.channels, span.gesture_id]).encode())
    return data


def read_range(data):
    if not data.hasFormat(_MIME):
        return None
    raw = data.data(_MIME)
    if raw.size() > 65536:
        return None
    try:
        fields = json.loads(bytes(raw))
        if not isinstance(fields, list) or len(fields) != 8:
            return None
        key, version, a, b, unit, stream, channels, token = fields
        if (not all(isinstance(v, str) for v in (key, stream, token)) or not key or not token
                or type(version) is not int or not isinstance(channels, list)
                or not all(isinstance(v, str) for v in channels)):
            return None
        return SourceRange(*fields)
    except (ValueError, TypeError, RecursionError):
        return None


@dataclass(frozen=True, slots=True)
class MediaImport:
    """一批路由到同一分箱的用户文件。只由宿主打开。"""

    paths: tuple
    folder: str
    batch_id: str = field(default_factory=identity)


@dataclass(frozen=True, slots=True)
class MediaDrop:
    """插入请求携带源区间和目标版本，由宿主验证和建立新实例。"""

    span: SourceRange
    frame: int
    track_id: str
    revision: int
    target: str = "insert"
    owner: str | None = None
