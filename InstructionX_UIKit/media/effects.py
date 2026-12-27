# -*- coding: utf-8 -*-
"""效果预设、项目剪辑点和可取消的试用凭证。没有插件加载、渲染或项目写入逻辑。"""

from dataclasses import dataclass, field
from math import ceil, floor
from types import MappingProxyType

from PySide6.QtCore import QMimeData

from .edits import MediaEdit, identity
from .sequence import EditConflict


@dataclass(frozen=True, slots=True)
class EffectPreset:
    """插件与预设相互独立。media 为空时只允许浏览。parameters 是 ClipParameter 序列。"""

    id: str
    title: str
    kind: str
    category: str = ""
    version: int = 0
    plugin: str = ""
    media: tuple = ()
    parameters: tuple = ()
    cover: str = ""
    available: bool = True
    progress: float | None = None
    formats: tuple = ()
    layouts: tuple = ()

    def __post_init__(self):
        if (not self.id or not self.title or self.kind not in ("video", "transition", "audio")
                or type(self.version) is not int or self.version < 0):
            raise EditConflict("effect", self.id)
        if self.progress is not None and not 0 <= self.progress <= 1:
            raise EditConflict("range", self.id)
        for key in ("media", "parameters", "formats", "layouts"):
            object.__setattr__(self, key, tuple(getattr(self, key)))
        if len({p.path for p in self.parameters}) != len(self.parameters):
            raise EditConflict("duplicate", self.id)

    @property
    def key(self):
        return self.id, self.version, self.cover


@dataclass(frozen=True, slots=True)
class EffectCapabilities:
    plugins: tuple = ()
    formats: tuple = ()
    layouts: tuple = ()
    quality: str = ""
    color_version: int = 0

    def __post_init__(self):
        for name in ("plugins", "formats", "layouts"):
            object.__setattr__(self, name, tuple(getattr(self, name)))

    def check(self, preset):
        if not preset.available:
            raise EditConflict("resource", preset.id)
        if preset.plugin not in self.plugins or not preset.plugin or not preset.media:
            raise EditConflict("plugin", preset.id)
        if ((preset.formats and not set(self.formats).intersection(preset.formats))
                or (preset.layouts and not set(self.layouts).intersection(preset.layouts))):
            raise EditConflict("incompatible", preset.id)


@dataclass(frozen=True, slots=True)
class EffectInstance:
    """已应用的效果实例。插件失效时仍保留版本、参数和旁路状态。"""

    id: str
    preset_id: str
    version: int
    parameters: object = field(default_factory=dict)
    bypass: bool = False
    duration: int = 0
    align: str = "center"

    def __post_init__(self):
        if not self.id or not self.preset_id or type(self.duration) is not int or self.duration < 0:
            raise EditConflict("effect")
        object.__setattr__(self, "parameters", MappingProxyType(dict(self.parameters)))


@dataclass(frozen=True, slots=True)
class EffectTarget:
    """clips 为片段集合，cut 非空表示按顺序排列的左、右片段。"""

    clips: tuple
    revision: int
    cut: int | None = None
    handles: tuple | None = None
    handle_version: int = 0
    existing: EffectInstance | None = None
    index: int | None = None
    label: str = ""

    def __post_init__(self):
        clips = tuple(self.clips)
        if (not clips or len(set(clips)) != len(clips) or type(self.revision) is not int or self.revision < 0
                or (self.cut is not None and (type(self.cut) is not int or len(clips) != 2))
                or (self.index is not None and (type(self.index) is not int or self.index < 0))):
            raise EditConflict("target")
        object.__setattr__(self, "clips", clips)
        if self.handles is not None:
            if self.cut is None or len(self.handles) != 2 or any(type(i) is not int or i < 0 for i in self.handles):
                raise EditConflict("handles")
            object.__setattr__(self, "handles", tuple(self.handles))

    def validate(self, sequence, preset):
        if not sequence or sequence.revision != self.revision:
            raise EditConflict("stale")
        if (self.cut is None) == (preset.kind == "transition"):
            raise EditConflict("target")
        bad = {}
        for key in self.clips:
            c = sequence.clip_map.get(key)
            if not c:
                bad[key] = "missing"
                continue
            track = sequence.track_map[c.track_id]
            if not c.online:
                bad[key] = "offline"
            elif c.locked or track.locked:
                bad[key] = "locked"
            elif track.kind not in preset.media or (self.index is not None and self.index > len(c.effects)):
                bad[key] = "incompatible"
        if bad:
            raise EditConflict("incompatible", bad)
        if self.cut is not None:
            a, b = (sequence.clip_map[k] for k in self.clips)
            if a.end != b.start or b.start != self.cut or a.track_id != b.track_id:
                raise EditConflict("target", self.clips)

    def available(self, sequence):
        """按速率和实际可用源区间折算项目帧。未知源上限不假定有额外余量。"""
        if self.cut is None:
            raise EditConflict("target")
        if self.handles is not None:
            return self.handles
        left, right = (sequence.clip_map[k] for k in self.clips)

        def margins(c):
            if c.speed == 0:
                return 0, 0
            low = floor(c.source_in/abs(c.speed))
            high = ceil((c.source_length-c.source_in)/abs(c.speed))-1 if c.source_length is not None else 0
            head, tail = (low, high) if c.speed > 0 else (high, low)
            return max(0, head), max(0, tail+1-c.duration)

        return margins(left)[1], margins(right)[0]

    def max_duration(self, sequence, align):
        tail, head = self.available(sequence)
        a, b = (sequence.clip_map[k] for k in self.clips)
        tail, head = min(tail, b.duration), min(head, a.duration)
        if align == "start":
            return tail
        if align == "end":
            return head
        if align != "center":
            raise EditConflict("align")
        return min(2*tail, 2*head+1)

    def interval(self, sequence, duration, align="center"):
        if type(duration) is not int or duration < 1:
            raise EditConflict("duration")
        limit = self.max_duration(sequence, align)
        if duration > limit:
            raise EditConflict("handles", limit)
        pre = duration//2 if align == "center" else duration if align == "end" else 0
        return self.cut-pre, self.cut-pre+duration


@dataclass(frozen=True, slots=True)
class EffectPlan:
    preset: EffectPreset
    target: EffectTarget
    parameters: object
    span: tuple = ()
    align: str = "center"
    dropped: tuple = ()
    positions: tuple = ()

    def __post_init__(self):
        object.__setattr__(self, "parameters", MappingProxyType(dict(self.parameters)))


def plan_effect(sequence, target, preset, capabilities, *, duration=1, align="center", parameters=None):
    """试算本次请求。提交时须复核宿主的项目版本与余量版本。"""
    capabilities.check(preset)
    if target is None:
        raise EditConflict("target")
    target.validate(sequence, preset)
    old = target.existing
    supplied = dict(parameters or {})
    previous = old.parameters if old else {}
    params, supported = {}, set()
    for p in preset.parameters:
        candidate = supplied.pop(p.path, previous.get(p.path, p.default))
        if p.path in previous and p.validate(previous[p.path]):
            supported.add(p.path)
        if not p.validate(candidate):
            if p.path in (parameters or {}) or not p.validate(p.default):
                raise EditConflict("parameter", p.path)
            candidate = p.default
        params[p.path] = candidate
    if supplied:
        raise EditConflict("parameter", tuple(supplied))
    span = target.interval(sequence, duration, align) if target.cut is not None else ()
    positions = tuple(len(sequence.clip_map[k].effects) if target.index is None else target.index for k in target.clips)
    plan = EffectPlan(preset, target, params, span, align, tuple(k for k in previous if k not in supported), positions)
    return MediaEdit("transition" if span else "effect", sequence.revision, target.clips, old, plan,
                     context={"handles": target.handle_version, "capabilities": capabilities})


@dataclass(frozen=True, slots=True)
class EffectPreview:
    plan: EffectPlan
    quality: str
    color_version: int
    frame: int
    id: str = field(default_factory=identity)


class _EffectMime(QMimeData):
    """仅在同一进程传递身份，外部负载不能冒充应用内的预设和版本。"""

    def __init__(self, preset, duration, align):
        super().__init__()
        self.preset, self.duration, self.align = preset, duration, align
        self.setData("application/x-instructionx-effect", preset.id.encode("utf8"))


def effect_mime(preset, duration=1, align="center"):
    return _EffectMime(preset, duration, align)


def read_effect(data):
    return data if isinstance(data, _EffectMime) else None
