# -*- coding: utf-8 -*-
"""字幕的半开区间、字素、批次校验与锚点。所有变更先构造候选，宿主确认后才能生效。"""

from collections import defaultdict
from dataclasses import dataclass, replace
from functools import lru_cache
from math import isfinite
from types import MappingProxyType

from PySide6.QtCore import QTextBoundaryFinder

from .edits import MediaEdit, identity
from .sequence import EditConflict, _IntervalIndex
from .timing import FrameClock


@lru_cache(maxsize=2048)
def _breaks(text):
    # Qt 文档使用 UTF-16，Python 切片使用 Unicode 码点。
    finder = QTextBoundaryFinder(QTextBoundaryFinder.Grapheme, text)
    finder.toStart()
    result = [0]
    utf16 = 0
    stop = finder.toNextBoundary()
    for i, c in enumerate(text, 1):
        utf16 += 2 if ord(c) > 0xffff else 1
        if utf16 == stop:
            result.append(i)
            stop = finder.toNextBoundary()
    return tuple(result)


def grapheme_boundaries(text):
    """返回可拆分位置，含 0 和末尾。过长文稿不占用短句缓存。"""
    return (_breaks if len(text) <= 1024 else _breaks.__wrapped__)(text)


def _matches(text, query):
    if not query:
        return ()
    boundaries = set(grapheme_boundaries(text))
    at, hits = 0, []
    while (i := text.find(query, at)) >= 0:
        if i in boundaries and i+len(query) in boundaries:
            hits.append((i, i+len(query)))
            at = i+len(query)
        else:
            at = i+1
    return tuple(hits)


@dataclass(frozen=True, slots=True)
class CaptionCue:
    """项目帧区间。owner 为父镜头实例 ID，pin 为项目连接帧，pair 关联不同语言的句子。"""

    id: str
    language: str
    start: int
    end: int
    text: str
    style: str = ""
    pair: str = ""
    owner: str | None = None
    pin: int | None = None
    locked: bool = False
    version: int = 0
    layer: int = 0
    track: str = ""

    def __post_init__(self):
        if (not self.id or not self.language or not isinstance(self.text, str)
                or any(type(i) is not int for i in (self.start, self.end, self.version, self.layer))
                or self.end <= self.start or self.version < 0):
            raise EditConflict("cue", self.id)
        if (self.owner is None) != (self.pin is None) or (self.pin is not None and
                (type(self.pin) is not int or not self.start <= self.pin < self.end)):
            raise EditConflict("anchor", self.id)

    @property
    def duration(self):
        return self.end-self.start

    @property
    def count(self):
        return len(grapheme_boundaries(self.text))-1

    def shifted(self, frames):
        return replace(self, start=self.start+frames, end=self.end+frames,
                       pin=self.pin+frames if self.pin is not None else None)

    def follow(self, before, after, *, owner=None, on_missing="reject"):
        """固定项目句保持原位。镜头移动按连接帧偏移，分割时可显式传入新父 ID。"""
        if self.owner is None:
            return self
        old = before.clip_map.get(self.owner)
        new = after.clip_map.get(owner or self.owner)
        if old and new:
            offset = self.pin-old.start
            if owner and owner != self.owner:
                offset = self.pin-new.start
            if 0 <= offset < new.duration:
                moved = self.shifted(new.start+offset-self.pin)
                return replace(moved, owner=new.id)
            if on_missing == "nearest" and max(self.start, new.start) < min(self.end, new.end):
                return replace(self, owner=new.id, pin=min(max(self.pin, new.start), new.end-1))
        if on_missing == "fixed":
            return replace(self, owner=None, pin=None)
        raise EditConflict("anchor", self.id)


@dataclass(frozen=True, slots=True)
class CaptionPolicy:
    min_frames: int = 1
    allow_overlap: bool = False
    max_lines: int | None = None
    max_per_second: float | None = None
    max_columns: int | None = None
    blocking: tuple = ("short", "overlap")

    def __post_init__(self):
        object.__setattr__(self, "blocking", tuple(self.blocking))
        if any(x is not None and (not isfinite(x) or x <= 0)
               for x in (self.min_frames, self.max_lines, self.max_columns, self.max_per_second)):
            raise ValueError("字幕限制须为正数")


@dataclass(frozen=True, slots=True)
class CaptionProblem:
    rule: str
    ids: tuple
    start: int
    end: int
    actual: float
    limit: float
    blocking: bool


def _check(cue, rate, policy):
    lines = cue.text.split("\n")
    for key, value, limit in (
        ("short", cue.duration, policy.min_frames),
        ("lines", len(lines), policy.max_lines),
        ("columns", max(len(grapheme_boundaries(s))-1 for s in lines) if policy.max_columns else 0,
         policy.max_columns),
        ("fast", float(rate*cue.count/cue.duration) if policy.max_per_second else 0, policy.max_per_second),
    ):
        if limit is not None and (value < limit if key == "short" else value > limit):
            yield CaptionProblem(key, (cue.id,), cue.start, cue.end, value, limit, key in policy.blocking)


class CaptionTrack:
    """校对和字幕轨共用的有序索引。筛选结果不会影响邻句关系。"""

    def __init__(self, cues, frame_rate, *, revision=0, policy=None):
        self.clock = FrameClock(frame_rate)
        self.revision = revision
        self.policy = policy or CaptionPolicy()
        self.cues = tuple(sorted(cues, key=lambda c: (c.start, c.layer, c.id)))
        self.by_id = MappingProxyType({c.id: c for c in self.cues})
        if len(self.by_id) != len(self.cues):
            raise EditConflict("duplicate")
        self._index = _IntervalIndex((c.start, c.end, c) for c in self.cues)
        self._next = {}
        self.pairs = defaultdict(list)
        previous, active = {}, defaultdict(list)
        issues = []
        for cue in self.cues:
            key = cue.track, cue.language
            if cue.pair:
                self.pairs[cue.pair].append(cue)
            if key in previous:
                self._next[previous[key].id] = cue
            previous[key] = cue
            issues.extend(_check(cue, self.clock.rate, self.policy))
            if not self.policy.allow_overlap:
                row = active[key]
                row[:] = [c for c in row if c.end > cue.start]
                for c in row:
                    end = min(cue.end, c.end)
                    issues.append(CaptionProblem("overlap", (c.id, cue.id), cue.start, end,
                                                 end-cue.start, 0, "overlap" in self.policy.blocking))
                row.append(cue)
        self.problems = tuple(issues)
        by_cue = defaultdict(list)
        for issue in issues:
            for key in issue.ids:
                by_cue[key].append(issue)
        self.issues = {k: tuple(v) for k, v in by_cue.items()}

    def visible(self, start, end):
        return self._index.query(start, end)

    def active(self, frame):
        return tuple(sorted(self.visible(frame, frame+1), key=lambda c: (c.layer, c.id)))

    def next(self, key):
        return self._next.get(key)

    def _get(self, key):
        c = self.by_id.get(key)
        if not c:
            raise EditConflict("missing", key)
        if c.locked:
            raise EditConflict("locked", key)
        return c

    def change(self, kind, changed, *, remove=(), operation_id=None, context=None, preview=False):
        """批内任一冲突均阻止整个请求。未参与本次操作的存量问题留给下一次校对。"""
        changes = tuple(changed)
        updates = {c.id: c for c in changes}
        if len(updates) != len(changes) or set(remove).intersection(updates):
            raise EditConflict("duplicate")
        ids = tuple(updates)+tuple(remove)
        before = tuple(self._get(k) for k in ids if k in self.by_id)
        if any(k not in self.by_id for k in remove):
            raise EditConflict("missing")
        remaining = dict(self.by_id)
        for c in before:
            remaining.pop(c.id)
        for c in changes:
            old = self.by_id.get(c.id)
            if old and c.version != old.version:
                raise EditConflict("stale", c.id)
            remaining[c.id] = replace(c, version=c.version+1) if old and old != c else c
        candidate = CaptionTrack(remaining.values(), self.clock.rate, revision=self.revision+1, policy=self.policy)
        targets = set(ids)
        problems = tuple(p for p in candidate.problems if targets.intersection(p.ids))
        if not preview and (bad := next((p for p in problems if p.blocking), None)):
            raise EditConflict(bad.rule, bad)
        return MediaEdit(kind, self.revision, ids, self.cues, candidate.cues, operation_id or identity(),
                         {**(context or {}), "problems": problems, "versions": tuple((c.id, c.version) for c in before)})

    def trim(self, key, start, end, *, linked=False, anchor=None, **kwargs):
        c = self._get(key)
        group = self.pairs[c.pair] if linked and c.pair else [c]
        changed = []
        for item in group:
            a, b = item.start+start-c.start, item.end+end-c.end
            pin, owner = item.pin, item.owner
            if anchor is not None:
                owner, pin = anchor
            elif pin is not None and a-item.start == b-item.end:
                pin += a-item.start
            changed.append(replace(item, start=a, end=b, owner=owner, pin=pin))
        return self.change("trim", changed, **kwargs)

    def split(self, key, frame, at, *, text=None, right_id=None, **kwargs):
        c = self._get(key)
        text = c.text if text is None else text
        if at not in grapheme_boundaries(text) or at in (0, len(text)):
            raise EditConflict("grapheme", key)
        if (not c.start < frame < c.end or ("short" in self.policy.blocking and
                min(frame-c.start, c.end-frame) < self.policy.min_frames)):
            raise EditConflict("short", key)
        if right_id in self.by_id:
            raise EditConflict("duplicate", right_id)
        a = replace(c, end=frame, text=text[:at], pin=min(c.pin, frame-1) if c.owner else None)
        b = replace(c, id=right_id or identity(), start=frame, text=text[at:], pair="", version=0,
                    pin=max(c.pin, frame) if c.owner else None)
        return self.change("split", (a, b), **kwargs)

    def merge(self, key, *, separator="\n", inherit=None, **kwargs):
        left = self._get(key)
        right = self.next(key)
        if not right:
            raise EditConflict("missing")
        if (left.style, left.owner) != (right.style, right.owner) and inherit not in ("left", "right"):
            raise EditConflict("inherit")
        base = right if inherit == "right" else left
        cue = replace(left, text=left.text+separator+right.text, end=max(left.end, right.end),
                      owner=base.owner, pin=base.pin, style=base.style)
        return self.change("merge", (cue,), remove=(right.id,), context={"gap": right.start-left.end}, **kwargs)

    def align_next(self, key, **kwargs):
        cue, next_cue = self._get(key), self.next(key)
        if next_cue is None:
            raise EditConflict("missing", key)
        return self.change("align", (replace(cue, end=next_cue.start),), **kwargs)

    def substitute(self, query, replacement, language, *, ids=None, skip_locked=False, **kwargs):
        scope = set(ids) if ids is not None else self.by_id
        changes, offsets, locked = [], {}, []
        for c in self.cues:
            if c.id not in scope or c.language != language or not (hits := _matches(c.text, query)):
                continue
            if c.locked:
                locked.append(c.id)
                continue
            offsets[c.id] = hits
            parts, start = [], 0
            for i, j in hits:
                parts.append(c.text[start:i])
                start = j
            changes.append(replace(c, text=replacement.join((*parts, c.text[start:]))))
        if locked and not skip_locked and not kwargs.get("preview"):
            raise EditConflict("locked", tuple(locked))
        return self.change("replace", changes, context={"matches": MappingProxyType(offsets),
                                                       "locked": tuple(locked)}, **kwargs)


@dataclass(frozen=True, slots=True)
class CaptionSource:
    """配音实例、解码世代和项目映射修订。名称只用于宿主显示。"""

    id: str
    name: str
    generation: int
    mapping_revision: int

    def __post_init__(self):
        if not self.id or not self.name or any(type(n) is not int or n < 0 for n in
                                                (self.generation, self.mapping_revision)):
            raise ValueError("音轨实例或版本无效")


@dataclass(frozen=True, slots=True)
class CaptionTask:
    """转写和翻译都交给宿主。回执携带原请求快照以隔离重连和撤销。"""

    id: str
    kind: str
    source: CaptionSource
    revision: int
    start: int
    end: int
    language: str
