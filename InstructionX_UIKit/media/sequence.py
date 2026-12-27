# -*- coding: utf-8 -*-
"""不可变项目快照、剪辑点映射与可见区索引。所有帧号属于调用方指定的项目时基。"""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Mapping
from copy import copy
from dataclasses import dataclass, field
from fractions import Fraction
from heapq import heappop, heappush
from itertools import chain
from types import MappingProxyType

from .timing import rational


class EditConflict(ValueError):
    """可供宿主翻译的稳定错误码与冲突对象。"""

    def __init__(self, code, target=None):
        self.code, self.target = code, target
        super().__init__(code, target)


@dataclass(frozen=True, slots=True)
class MediaTrack:
    """固定轨保留空行。动态角色按区间分层，图层高度与合成顺序无关。"""

    id: str
    title: str = ""
    dynamic: bool = False
    story: bool = False
    locked: bool = False
    muted: bool = False
    solo: bool = False
    hidden: bool = False
    route: str = ""
    overlap: bool = False
    kind: str = "video"

    def __post_init__(self):
        if not self.id or (self.dynamic and self.story):
            raise EditConflict("track", self.id)


@dataclass(frozen=True, slots=True)
class MediaClip:
    """项目位置为整帧，源入点与速率保留分数。零速为定格，倒播使用负速率。"""

    id: str
    track_id: str
    start: int
    duration: int
    title: str = ""
    source_id: str = ""
    source_in: Fraction = Fraction(0)
    source_length: Fraction | None = None
    speed: Fraction = Fraction(1)
    owner: str | None = None
    pin: int | None = None
    locked: bool = False
    z_order: int = 0
    online: bool = True
    audio: tuple = ()
    effects: tuple = ()

    def __post_init__(self):
        if not self.id or type(self.start) is not int or type(self.duration) is not int or self.duration <= 0:
            raise EditConflict("duration", self.id)
        if (self.owner is None) != (self.pin is None) or (self.pin is not None and type(self.pin) is not int):
            raise EditConflict("anchor", self.id)
        for key in ("source_in", "speed", "source_length"):
            if (value := getattr(self, key)) is not None:
                object.__setattr__(self, key, rational(value))
        object.__setattr__(self, "audio", tuple(self.audio))
        object.__setattr__(self, "effects", tuple(self.effects))
        first, last = self.source_in, self.source_at(self.end-1)
        if min(first, last) < 0 or (self.source_length is not None and max(first, last) >= self.source_length):
            raise EditConflict("source", self.id)

    @property
    def end(self):
        return self.start+self.duration

    def contains(self, frame):
        return self.start <= frame < self.end

    def source_at(self, frame):
        """允许外推，供修剪、滑移与不可见标记的再投影使用。"""
        return self.source_in+(frame-self.start)*self.speed

    def project_at(self, source, *, offset=0):
        if not self.speed:
            return self.start+offset if source == self.source_in else None
        delta = (rational(source)-self.source_in)/self.speed
        return self.start + delta.__floor__()


@dataclass(frozen=True, slots=True)
class MediaMarker:
    """项目标记使用项目帧。片段标记使用源帧和稳定实例，区间时长使用项目帧。"""

    id: str
    position: Fraction
    title: str = ""
    owner: str | None = None
    duration: int | None = None
    kind: str = ""
    note: str = ""
    done: bool = False
    offset: int = 0
    locked: bool = False

    def __post_init__(self):
        object.__setattr__(self, "position", rational(self.position))
        if not self.id or (self.duration is not None and
                           (type(self.duration) is not int or self.duration < 1)):
            raise EditConflict("marker", self.id)
        if self.owner is None and self.position.denominator != 1:
            raise EditConflict("marker", self.id)


@dataclass(frozen=True, slots=True, eq=False)
class _ClipPages(Mapping):
    """ID 对应稳定槽位。固定轨重排只改少量片段值，页表不保留历史快照。"""

    size = 256

    positions: Mapping
    pages: tuple

    @classmethod
    def build(cls, clips):
        positions = {c.id: i for i, c in enumerate(clips)}
        pages = tuple(clips[i:i+cls.size] for i in range(0, len(clips), cls.size))
        return cls(MappingProxyType(positions), pages)

    def __getitem__(self, key):
        page, offset = divmod(self.positions[key], self.size)
        return self.pages[page][offset]

    def __len__(self):
        return len(self.positions)

    def __iter__(self):
        return iter(self.positions)

    def copy(self):
        return {c.id: c for c in chain.from_iterable(self.pages)}

    def changed(self, clips):
        pages, dirty = list(self.pages), {}
        for c in clips:
            page, offset = divmod(self.positions[c.id], self.size)
            if page not in dirty:
                dirty[page] = list(pages[page])
            dirty[page][offset] = c
        for i, entries in dirty.items():
            pages[i] = tuple(entries)
        return _ClipPages(self.positions, tuple(pages))


class _ClipTuple:
    """保留 clips 元组接口。只有宿主枚举整个项目时才需要把更新的页合成连续元组。"""

    def __get__(self, obj, owner=None):
        if obj is None:
            return ()
        if obj._clips is None:
            object.__setattr__(obj, "_clips", tuple(chain.from_iterable(obj._pages.pages)))
        return obj._clips

    def __set__(self, obj, value):
        object.__setattr__(obj, "_clips", tuple(value))


@dataclass(frozen=True)
class MediaSequence:
    """轨序由 tracks 给出。锁和区间冲突在快照生效前统一校验。"""

    frame_rate: Fraction
    tracks: tuple[MediaTrack, ...] = ()
    clips: tuple[MediaClip, ...] = _ClipTuple()
    markers: tuple[MediaMarker, ...] = ()
    revision: int = 0
    start: int = 0
    end: int | None = None
    track_map: object = field(init=False, compare=False, repr=False)
    clip_map: object = field(init=False, compare=False, repr=False)
    marker_map: object = field(init=False, compare=False, repr=False)
    ordered: object = field(init=False, compare=False, repr=False)
    visible_end: int = field(init=False, compare=False)

    def __post_init__(self):
        object.__setattr__(self, "frame_rate", rational(self.frame_rate))
        if (self.frame_rate <= 0 or type(self.revision) is not int or self.revision < 0
                or type(self.start) is not int or (self.end is not None and
                (type(self.end) is not int or self.end < self.start))):
            raise EditConflict("sequence")
        pages = _ClipPages.build(self.clips)
        if len(pages) != len(self.clips):
            raise EditConflict("duplicate", "clip")
        object.__setattr__(self, "_pages", pages)
        object.__setattr__(self, "clip_map", MappingProxyType(pages))
        for k in ("track", "marker"):
            values = tuple(getattr(self, k+"s"))
            indexed = {obj.id: obj for obj in values}
            if len(indexed) != len(values):
                raise EditConflict("duplicate", k)
            object.__setattr__(self, k+"s", values)
            object.__setattr__(self, k+"_map", MappingProxyType(indexed))
        by_track = defaultdict(list)
        dependencies = set()
        last = self.start if self.end is None else self.end
        for clip in self.clips:
            if clip.track_id not in self.track_map:
                raise EditConflict("track", clip.track_id)
            if clip.start < self.start:
                raise EditConflict("bounds", clip.id)
            if clip.owner is not None:
                dependencies.add(clip.owner)
                parent = self.clip_map.get(clip.owner)
                if not parent or not parent.contains(clip.pin) or not clip.contains(clip.pin):
                    raise EditConflict("anchor", clip.id)
            by_track[clip.track_id].append(clip)
            last = max(last, clip.end)
        checked = set()
        for clip in self.clips:
            chain = set()
            while clip.owner is not None and clip.id not in checked:
                if clip.id in chain:
                    raise EditConflict("cycle", clip.id)
                chain.add(clip.id)
                clip = self.clip_map[clip.owner]
            checked.update(chain)
        for mark in self.markers:
            if mark.owner is not None and mark.owner not in self.clip_map:
                raise EditConflict("marker", mark.id)
            if mark.owner is not None:
                dependencies.add(mark.owner)
        ordered = {}
        for track in self.tracks:
            items = tuple(sorted(by_track[track.id], key=lambda c: (c.start, c.id)))
            if not track.dynamic and not track.overlap:
                for a, b in zip(items, items[1:]):
                    if a.end > b.start:
                        raise EditConflict("overlap", b.id)
            ordered[track.id] = items
        object.__setattr__(self, "ordered", MappingProxyType(ordered))
        object.__setattr__(self, "visible_end", last)
        if any(c.audio for c in self.clips):
            from .source_audio import validate_audio
            object.__setattr__(self, "visible_end", validate_audio(self))
            dependencies.update(p.original_clip for c in self.clips for p in c.audio if p.detached and p.linked)
        object.__setattr__(self, "_dependencies", frozenset(dependencies))

    def audio_spans(self):
        """每条原声实例只出现一次，返回当前载体、项目帧区间和源样本区间。"""
        return {p.id: (clip.id, p.project_span(clip, self.frame_rate), p.samples(self.frame_rate))
                for clip in self.clips for p in clip.audio}

    def marker_at(self, mark):
        """返回投影后的帧号和可见状态。不可见标记仍保留在快照中。"""
        if isinstance(mark, str):
            mark = self.marker_map[mark]
        if mark.owner is None:
            frame = int(mark.position)
            return frame, self.start <= frame < self.visible_end
        owner = self.clip_map[mark.owner]
        frame = owner.project_at(mark.position, offset=mark.offset)
        return frame, frame is not None and owner.contains(frame)

    def marker_for(self, key, frame, *, owner=None, **fields):
        """在确认的项目位置落标。片段模式要求显式指定覆盖该帧的片段。"""
        if owner is None:
            return MediaMarker(key, frame, **fields)
        c = self.clip_map.get(owner)
        if c is None or not c.contains(frame):
            raise EditConflict("anchor", owner)
        return MediaMarker(key, c.source_at(frame), owner=owner, offset=frame-c.start, **fields)

    def connection(self, key):
        """返回父实例、父源时刻和子片段局部帧号。"""
        c = self.clip_map[key]
        if c.owner is not None:
            return c.owner, self.clip_map[c.owner].source_at(c.pin), c.pin-c.start
        return None

    def restored(self, revision):
        """宿主撤销时提升版本号，避免旧操作回执匹配恢复后的数据。"""
        if type(revision) is not int or revision < 0:
            raise EditConflict("sequence")
        result = copy(self)
        object.__setattr__(result, "revision", revision)
        return result

    def _replace_span(self, track, start, clips):
        """仅接收规划器校验过的等长、同轨且无外部依赖的替换段。"""
        result = self.restored(self.revision+1)
        pages = self._pages.changed(clips)
        rows = self.ordered.copy()
        row = rows[track]
        rows[track] = row[:start]+clips+row[start+len(clips):]
        object.__setattr__(result, "ordered", MappingProxyType(rows))
        object.__setattr__(result, "_pages", pages)
        object.__setattr__(result, "clip_map", MappingProxyType(pages))
        object.__setattr__(result, "_clips", None)
        return result


class _IntervalIndex:
    """起点二分加前缀最大终点。对于分层后的不相交区间，查询只触及可见项。"""

    def __init__(self, rows):
        self.items = tuple(rows)
        self.start = tuple(x[0] for x in self.items)
        high, ends = None, []
        for _, end, _ in self.items:
            high = end if high is None else max(high, end)
            ends.append(high)
        self.max_end = tuple(ends)

    def query(self, a, b):
        lo = bisect_right(self.max_end, a)
        hi = bisect_left(self.start, b)
        return tuple(item for _, end, item in self.items[lo:hi] if end > a)


class SequenceIndex:
    """可见区索引按快照构造一次。动态角色行按最早释放的最小空闲行分配。"""

    def __init__(self, sequence, *, previous=None):
        self.sequence = sequence
        if previous and sequence._pages.positions is previous.sequence._pages.positions:
            # 只有恢复版本或等长固定轨编辑会复用槽位，行分配与标记投影保持不变。
            self.lanes, self.row_for = previous.lanes, previous.row_for
            self._marks, self.rows = previous._marks, previous.rows.copy()
            for track, row in sequence.ordered.items():
                if row is not previous.sequence.ordered[track]:
                    self.rows[track, 0] = _IntervalIndex((c.start, c.end, c) for c in row)
            return
        self.lanes = []
        self.row_for = {}
        self.rows = {}
        for track in sequence.tracks:
            used, free, stacks = [], [], []
            if not track.dynamic:
                stacks.append([])
            for clip in sequence.ordered[track.id]:
                if track.dynamic:
                    while used and used[0][0] <= clip.start:
                        heappush(free, heappop(used)[1])
                    row = heappop(free) if free else len(stacks)
                    if row == len(stacks):
                        stacks.append([])
                    heappush(used, (clip.end, row))
                else:
                    row = 0
                stacks[row].append((clip.start, clip.end, clip))
                self.row_for[clip.id] = track.id, row
            for row, entries in enumerate(stacks):
                key = track.id, row
                self.lanes.append(key)
                self.rows[key] = _IntervalIndex(entries)
        self.lanes = tuple(self.lanes)
        self.row_for = MappingProxyType(self.row_for)
        marks = []
        for marker in sequence.markers:
            frame, visible = sequence.marker_at(marker)
            if visible:
                marks.append((frame, frame+(marker.duration or 1), marker))
        self._marks = _IntervalIndex(sorted(marks, key=lambda x: (x[0], x[2].id)))

    def visible(self, lane, start, end):
        return self.rows[lane].query(start, end)

    def markers(self, start, end):
        return self._marks.query(start, end)
