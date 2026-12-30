# -*- coding: utf-8 -*-
"""原声实例与样本投影。工程帧、原始采样序号和同步偏移分别保存。"""

from dataclasses import dataclass, replace
from fractions import Fraction
from math import ceil, floor, isfinite

from .edits import identity
from .sequence import EditConflict, MediaClip
from .timing import rational


@dataclass(frozen=True, slots=True)
class SourceAudio:
    """lo 和 hi 是相对画面的项目帧边界；offset_samples 只移动播放时刻。"""

    id: str
    stream_id: str
    channels: tuple
    sample_rate: int
    lo: Fraction
    hi: Fraction
    source_sample: Fraction = Fraction(0)
    sample_count: int | None = None
    offset_samples: int = 0
    gain_db: float = 0
    muted: bool = False
    locked: bool = False
    route: str = ""
    original_clip: str | None = None
    linked: bool = True

    def __post_init__(self):
        object.__setattr__(self, "channels", tuple(self.channels))
        for key in ("lo", "hi", "source_sample"):
            object.__setattr__(self, key, rational(getattr(self, key)))
        if (not self.id or not self.stream_id or not self.channels or len(set(self.channels)) != len(self.channels)
                or self.hi <= self.lo or type(self.sample_rate) is not int or self.sample_rate <= 0
                or type(self.offset_samples) is not int or not isfinite(self.gain_db)
                or (self.sample_count is not None and (type(self.sample_count) is not int or self.sample_count < 1))):
            raise EditConflict("audio", self.id)

    @property
    def detached(self):
        return self.original_clip is not None

    def project_span(self, clip, frame_rate):
        shift = Fraction(self.offset_samples, self.sample_rate)*rational(frame_rate)
        return clip.start+self.lo+shift, clip.start+self.hi+shift

    def samples(self, frame_rate):
        step = self.sample_rate/rational(frame_rate)
        return floor(self.source_sample), floor(self.source_sample+(self.hi-self.lo)*step)

    def trim(self, lo, hi, rate):
        shift = (rational(lo)-self.lo)*self.sample_rate/rate
        return replace(self, lo=lo, hi=hi, source_sample=self.source_sample+shift)


@dataclass(frozen=True, slots=True)
class AudioChange:
    """明确区分分离、链接、解除链接、收回与重置同步。"""

    action: str
    instance_id: str
    value: object = None
    track_id: str | None = None
    new_id: str | None = None
    linked: bool = True


def validate_audio(sequence):
    seen = set()
    last = sequence.visible_end
    for c in sequence.clips:
        for part in c.audio:
            if not isinstance(part, SourceAudio) or part.id in seen:
                raise EditConflict("audio", getattr(part, "id", None))
            seen.add(part.id)
            if part.detached and (part.original_clip == c.id or
                                  (part.linked and part.original_clip not in sequence.clip_map)):
                raise EditConflict("anchor", part.id)
            start, stop = part.samples(sequence.frame_rate)
            if start < 0 or stop <= start or (part.sample_count is not None and stop > part.sample_count):
                raise EditConflict("source", part.id)
            a, b = part.project_span(c, sequence.frame_rate)
            if a < sequence.start:
                raise EditConflict("bounds", part.id)
            last = max(last, ceil(b))
    return last


def split_audio(c, cut, rate):
    """一次分割沿用未取整的采样相位，只在计算最终区间端点时向下取整。"""
    left, right = [], []
    for part in c.audio:
        if part.offset_samples:
            raise EditConflict("sync", part.id)
        if part.hi <= cut:
            left.append(part)
            continue
        if part.locked:
            raise EditConflict("locked", part.id)
        if part.lo >= cut:
            right.append(replace(part, lo=part.lo-cut, hi=part.hi-cut))
        else:
            left.append(replace(part, hi=cut))
            actual = part.source_sample+(cut-part.lo)*part.sample_rate/rate
            right.append(replace(part, id=identity(), lo=0, hi=part.hi-cut, source_sample=actual))
    return tuple(left), tuple(right)


def _linked_range(part, start, rate):
    """分离时外层片段覆盖真实可听区间，余数保留在声道对象中。"""
    shift = Fraction(part.offset_samples, part.sample_rate)*rate
    a, b = start+part.lo+shift, start+part.hi+shift
    first = floor(a)
    return first, ceil(b)-first, replace(part, lo=part.lo+start-first, hi=part.hi+start-first)


def edit_audio(base, clips, c, change):
    if not isinstance(change, AudioChange):
        raise EditConflict("audio", c.id)
    rate = base.frame_rate
    part = next((p for p in c.audio if p.id == change.instance_id), None)
    if not part or part.locked:
        raise EditConflict("locked" if part else "missing", change.instance_id)
    name, v = change.action, change.value
    if name == "detach":
        if part.detached or change.track_id not in base.track_map or base.track_map[change.track_id].kind != "audio":
            raise EditConflict("track", change.track_id)
        key = change.new_id or identity()
        if key in clips:
            raise EditConflict("duplicate", key)
        start, duration, moved = _linked_range(part, c.start, rate)
        moved = replace(moved, original_clip=c.id, linked=change.linked)
        clips[key] = MediaClip(key, change.track_id, start, duration, title=c.title,
                               source_id=c.source_id, audio=(moved,), online=c.online)
        clips[c.id] = replace(c, audio=tuple(p for p in c.audio if p.id != part.id))
        return key
    if name == "collect":
        parent = clips.get(part.original_clip)
        if not part.detached or not parent or parent.source_id != c.source_id or len(c.audio) != 1:
            raise EditConflict("sync", part.id)
        d = c.start-parent.start
        sub = replace(part, lo=part.lo+d, hi=part.hi+d, original_clip=None, linked=True)
        if sub.lo >= parent.duration or sub.hi <= 0:
            raise EditConflict("sync", part.id)
        clips[parent.id] = replace(parent, audio=parent.audio+(sub,))
        del clips[c.id]
        return parent.id
    if name == "range":
        part = part.trim(*v, rate)
    elif name == "resync":
        if part.detached:
            parent = clips.get(part.original_clip)
            if not parent or parent.source_id != c.source_id or not parent.speed:
                raise EditConflict("sync", part.id)
            lo = (part.source_sample*rate/part.sample_rate-parent.source_in)/parent.speed
            part = replace(part, lo=lo, hi=lo+part.hi-part.lo, offset_samples=0)
            c = replace(c, start=parent.start)
        else:
            part = replace(part, offset_samples=0)
    elif name == "link":
        if not part.detached or (v and part.original_clip not in clips):
            raise EditConflict("sync", part.id)
        part = replace(part, linked=bool(v))
    elif name == "offset":
        part = replace(part, offset_samples=v)
    elif name == "gain":
        part = replace(part, gain_db=float(v))
    elif name == "mute":
        part = replace(part, muted=bool(v))
    elif name == "route":
        part = replace(part, route=str(v))
    else:
        raise EditConflict("audio", part.id)
    if part.detached:
        start, n, part = _linked_range(part, c.start, rate)
        c = replace(c, start=start, duration=n)
    clips[c.id] = replace(c, audio=tuple(part if p.id == part.id else p for p in c.audio))
    return c.id


def project_audio(base, clips, action, target, selected, policy):
    """跟随已确认的画面差值，独立原声固定。不会因折叠、滚动或隐藏更改发声路径。"""
    rate = base.frame_rate
    for old in base.clips:
        if not old.audio:
            continue
        new = clips.get(old.id)
        for part in old.audio:
            if part.locked and (not new or part not in new.audio or old.start != new.start):
                raise EditConflict("locked", part.id)
        if action == "audio" or new is None:
            continue
        if old.audio[0].detached:
            part = old.audio[0]
            if not part.linked:
                continue
            prev, parent = base.clip_map[part.original_clip], clips.get(part.original_clip)
            if not parent:
                if part.locked:
                    raise EditConflict("locked", part.id)
                if policy.remove == "cascade":
                    del clips[old.id]
                else:
                    clips[old.id] = replace(old, audio=(replace(part, linked=False),))
            elif action == "split" and prev.id == target:
                cut = clips[selected].start
                if old.end <= cut:
                    continue
                if part.locked or part.offset_samples:
                    raise EditConflict("locked" if part.locked else "sync", part.id)
                if old.start >= cut:
                    clips[old.id] = replace(old, audio=(replace(part, original_clip=selected),))
                else:
                    left, right = split_audio(old, cut-old.start, rate)
                    key = identity()
                    clips[old.id] = replace(old, audio=left, duration=cut-old.start)
                    clips[key] = replace(old, id=key, start=cut, duration=old.end-cut,
                                         audio=tuple(replace(p, original_clip=selected) for p in right))
            elif parent.start != prev.start:
                if part.locked:
                    raise EditConflict("locked", part.id)
                clips[old.id] = replace(new, start=new.start+parent.start-prev.start)
            continue
        if action not in ("trim_in", "trim_out", "roll", "slip") or old == new:
            continue
        parts = []
        for p in old.audio:
            if p.locked:
                raise EditConflict("locked", p.id)
            delta = new.source_in-old.source_in
            source = p.source_sample+delta*p.sample_rate/rate
            parts.append(replace(p, source_sample=source, hi=p.hi+new.duration-old.duration))
        clips[old.id] = replace(new, audio=tuple(parts))
