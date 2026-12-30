# -*- coding: utf-8 -*-
"""海岸短片的宿主状态。工程、素材、历史和输出范围都留在 Demo。"""

from dataclasses import dataclass, replace
from types import MappingProxyType
from uuid import uuid4

from InstructionX_UIKit.media import (
    CaptionCue, EditConflict, ExportProject, ExportSource, MediaClip, MediaMask,
    MediaSequence, MediaTransform, SourceAudio,
)

from demo.manual.examples.media import _coastal_project


# 画面里的灯塔以 320 × 180 为设计坐标。可编辑路径始终用 4K 原片坐标。
_LIGHTHOUSE = (
    (187, 145), (187, 139), (195, 136), (202, 72), (196, 72), (196, 66), (202, 66),
    (202, 51), (198, 51), (211, 38), (224, 51), (220, 51), (220, 66), (226, 66),
    (226, 72), (220, 72), (227, 136), (235, 139), (235, 145),
)


@dataclass(frozen=True)
class _Shot:
    masks: tuple = ()
    transform: MediaTransform = MediaTransform((0, 0, 3840, 2160))


@dataclass(frozen=True)
class _State:
    sequence: MediaSequence
    shots: object
    selection: str | None
    frame: int

    @property
    def active(self):
        return self.sequence.clip_map.get(self.selection)

    def picture(self, frame):
        return next((c for c in self.sequence.ordered["v"] if c.contains(frame)), None)

    def captions(self):
        return tuple(CaptionCue(c.id, "简体中文", c.start, c.end, c.title, owner=c.owner,
                                pin=c.pin, locked=c.locked, version=self.sequence.revision)
                     for c in self.sequence.ordered["cc"])

    def output(self, marked=None):
        seq = self.sequence
        sources = tuple(ExportSource(c.id, seq.revision, (c.start, c.end), online=c.online)
                        for c in seq.clips if c.source_id and c.track_id not in ("title", "cc"))
        sel = self.active
        return ExportProject("coast", seq.revision, seq.frame_rate, (0, seq.visible_end), sources,
                             marked=marked, selection=(sel.start, sel.end) if sel else None,
                             languages=("简体中文",) if seq.ordered["cc"] else ())


class _Project:
    """组件提交候选。宿主把播放头、选区和各面板的变更一起记入有限历史。"""

    def __init__(self):
        self.state = None
        self.past, self.future = [], []
        self.reset()

    def reset(self):
        sequence, self.assets, self.waves = _coastal_project()
        if self.state:
            sequence = sequence.restored(self.state.sequence.revision+1)
        mask = MediaMask(tuple((x*12, y*12) for x, y in _LIGHTHOUSE), label="灯塔", feather_px=6)
        self.state = _State(sequence, MappingProxyType({"C2": _Shot((mask,))}), "C2", 480)
        self.past.clear()
        self.future.clear()

    def seek(self, frame):
        self.state = replace(self.state, frame=max(0, min(self.state.sequence.visible_end-1, frame)))

    def select(self, key):
        if key and key not in self.state.sequence.clip_map:
            raise EditConflict("missing", key)
        self.state = replace(self.state, selection=key)

    def locate(self, source):
        clip = next((c for c in self.state.sequence.ordered["v"] if c.source_id == source), None)
        if clip:
            self.state = replace(self.state, selection=clip.id, frame=clip.start)
        return clip

    def restore(self, *, redo=False):
        source, target = (self.future, self.past) if redo else (self.past, self.future)
        if not source:
            return False
        target.append(self.state)
        back = source.pop()
        self.state = replace(back, sequence=back.sequence.restored(self.state.sequence.revision+1))
        return True

    def accept(self, origin, edit):
        """所有编辑先校验来源版本。校验失败不写入任何区域。"""
        state, seq = self.state, self.state.sequence
        if edit.base_revision != seq.revision:
            raise EditConflict("revision")
        selected, frame, shots = state.selection, state.frame, dict(state.shots)
        if origin == "timeline":
            if edit.before != seq or edit.after.revision != seq.revision+1:
                raise EditConflict("revision")
            updated = edit.after
            choice = edit.context["selected"]
            if choice in updated.clip_map:
                selected = choice
            if selected not in updated.clip_map:
                selected = None
            if edit.kind == "split":
                right = updated.clip_map[selected]
                left = next(c for c in seq.ordered[right.track_id] if c.id in edit.targets
                            and c.source_id == right.source_id and c.start < right.start < c.end
                            and updated.clip_map[c.id].end == right.start)
                if left.id in shots:
                    shots[selected] = shots[left.id]
                frame = right.start
            elif edit.kind == "insert":
                frame = updated.clip_map[selected].start
            elif edit.kind in ("nudge", "move") and selected:
                old = seq.clip_map[selected]
                new = updated.clip_map[selected]
                frame = new.start+(frame-old.start if old.contains(frame) else 0)
            shots = {k: v for k, v in shots.items() if k in updated.clip_map}
        elif origin == "captions":
            if any(c.language != "简体中文" for c in edit.after):
                raise EditConflict("language")
            clips = [c for c in seq.clips if c.track_id != "cc"]
            for cue in edit.after:
                previous = seq.clip_map.get(cue.id)
                base = previous or MediaClip(cue.id, "cc", cue.start, cue.end-cue.start)
                clips.append(replace(base, start=cue.start, duration=cue.end-cue.start,
                                     title=cue.text, owner=cue.owner, pin=cue.pin, locked=cue.locked))
            updated = replace(seq, clips=clips, revision=seq.revision+1)
            selected = next((k for k in edit.targets if k in updated.clip_map), None)
        elif origin == "inspector":
            if not state.active or edit.targets != (selected,) or state.active.locked:
                raise EditConflict("locked")
            key = edit.context["path"]
            value, = edit.after
            item = state.active
            if key == "title":
                item = replace(item, title=value)
            elif key in ("gain_db", "muted") and item.audio:
                item = replace(item, audio=tuple(replace(p, **{key: value}) for p in item.audio))
            elif key == "rotation" and item.track_id == "v":
                current = shots.get(selected, _Shot())
                rot = current.transform.around(rotate=value-current.transform.rotation_deg)
                shots[selected] = replace(current, transform=rot)
            else:
                raise EditConflict("parameter")
            updated = replace(seq, clips=tuple(item if c.id == selected else c for c in seq.clips),
                              revision=seq.revision+1)
        elif origin in ("mask", "transform"):
            clip = state.picture(frame)
            if not clip or clip.locked or (clip.id, frame) != edit.context["frame"][2:4]:
                raise EditConflict("missing")
            current = shots.get(clip.id, _Shot())
            if origin == "transform":
                shots[clip.id] = replace(current, transform=edit.after)
            else:
                paths = {p.id: p for p in current.masks}
                if paths.get(edit.after.id) != edit.before:
                    raise EditConflict("revision")
                paths[edit.after.id] = edit.after
                shots[clip.id] = replace(current, masks=tuple(paths.values()))
            updated = seq.restored(seq.revision+1)
        else:
            raise EditConflict("operation")
        self.past.append(state)
        del self.past[:-64]
        self.future.clear()
        self.state = _State(updated, MappingProxyType(shots), selected, min(frame, updated.visible_end-1))

    def asset_for(self, key):
        return next((a for a in self.assets if a.id == key), None)

    def can_insert(self, request):
        seq = self.state.sequence
        r = request.span
        a = self.asset_for(r.source_id)
        track = seq.track_map.get(request.track_id)
        return bool(a and a.online and a.revision == r.revision and r.unit == "frame"
                    and 0 <= r.start < r.end <= a.length and seq.revision == request.revision
                    and request.target == "insert" and track and track.kind == "video" and not track.locked)

    def insertion(self, request, magnetic):
        if not self.can_insert(request):
            raise EditConflict("source")
        r = request.span
        asset = self.asset_for(r.source_id)
        start, seq = request.frame, self.state.sequence
        track = seq.track_map[request.track_id]
        if magnetic and track.story:
            boundaries = [0, *(c.end for c in seq.ordered[track.id])]
            start = min(boundaries, key=lambda x: abs(start-x))
        length = r.end-r.start
        key = uuid4().hex
        audio = SourceAudio("S"+key, "main", ("L", "R"), 48000, 0, length,
                            source_sample=r.start*800, sample_count=asset.length*800)
        return MediaClip(key, track.id, start, length, asset.title, asset.id,
                         r.start, asset.length, audio=(audio,))
