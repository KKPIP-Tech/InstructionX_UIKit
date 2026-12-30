# -*- coding: utf-8 -*-
"""从不可变序列生成整笔候选编辑。此模块只推导几何与归属，不保存项目或历史。"""

from bisect import bisect_left
from dataclasses import dataclass, replace
from operator import attrgetter

from .edits import MediaEdit, identity
from .sequence import EditConflict, MediaClip, MediaMarker, MediaSequence, MediaTrack
from .source_audio import edit_audio, project_audio, split_audio


@dataclass(frozen=True, slots=True)
class EditPolicy:
    """三个开关各自独立。tolerance 为换算后的项目帧数，界面层从逻辑像素换算。"""

    magnetic: bool = False
    follow: bool = False
    snap: bool = False
    tolerance: int = 0
    anchor: str = "reject"
    remove: str = "keep"
    snap_targets: tuple = ("edge", "marker", "start")

    def __post_init__(self):
        if type(self.tolerance) is not int or self.tolerance < 0:
            raise ValueError("吸附帧数无效")
        if self.anchor not in ("nearest", "fix", "reject"):
            raise ValueError("锚点策略无效")
        if self.remove not in ("keep", "cascade", "gap"):
            raise ValueError("删除策略无效")
        object.__setattr__(self, "snap_targets", tuple(self.snap_targets))


def _pin(clip, parent, frame, policy):
    if parent is None:
        return replace(clip, owner=None, pin=None)
    if not parent.contains(frame) or not clip.contains(frame):
        if policy == "fix":
            return replace(clip, owner=None, pin=None)
        a, b = max(clip.start, parent.start), min(clip.end, parent.end)
        if policy != "nearest" or a >= b:
            raise EditConflict("anchor", clip.id)
        frame = min(b-1, max(a, frame))
    return replace(clip, owner=parent.id, pin=frame)


def _snap_positions(base, c, target, policy, playhead):
    """按目标优先级去重。位置是片段新起点，引导线是实际对齐的边。"""
    track = base.track_map[c.track_id]
    candidates = {}
    priorities = {k: i for i, k in enumerate(policy.snap_targets)}

    def offer(kind, edge, key=""):
        if kind not in priorities:
            return
        for pos in (edge, edge-c.duration):
            distance = abs(pos-target)
            if distance <= policy.tolerance and pos >= base.start:
                score = distance, priorities[kind], key, pos, edge
                if pos not in candidates or score < candidates[pos]:
                    candidates[pos] = score

    offer("start", base.start)
    if playhead is not None:
        offer("head", playhead)
    if "marker" in priorities:
        for mark in base.markers:
            frame, visible = base.marker_at(mark)
            if visible and mark.owner != c.id:
                offer("marker", frame, mark.id)
    if "edge" in priorities:
        for other in base.clips:
            if other.id != c.id and other.owner != c.id:
                offer("edge", other.start, other.id)
                offer("edge", other.end, other.id)
    row = base.ordered[track.id]
    for _, _, _, pos, edge in sorted(candidates.values()):
        if not track.dynamic and not track.overlap:
            # 目标轨不允许重叠，去掉当前片段后只需检查插入点两侧。
            i = bisect_left(row, pos, key=attrgetter("start"))
            left = i-1
            if left >= 0 and row[left].id == c.id:
                left -= 1
            if i < len(row) and row[i].id == c.id:
                i += 1
            if (left >= 0 and row[left].end > pos) or (i < len(row) and row[i].start < pos+c.duration):
                continue
        yield pos, edge


def _diff(before, after):
    for key, item in before.items():
        other = after.get(key)
        if item != other:
            yield key, item, other
    for key, item in after.items():
        if key not in before:
            yield key, None, item


def _result(base, kind, tracks, clips, markers, operation_id, selected, details):
    changed, fixed, reattached, shifts = [], [], [], {}
    for key, old, new in _diff(base.clip_map, clips):
        if ((old and old.locked) or any(base.track_map[v.track_id].locked for v in (old, new)
                                     if v and v.track_id in base.track_map)):
            raise EditConflict("locked", key)
        changed.append(key)
        if old and new:
            if new.start != old.start:
                shifts[key] = new.start-old.start
            if old.owner != new.owner:
                (reattached if new.owner is not None else fixed).append(key)
    for key, old, new in _diff(base.marker_map, markers):
        if old and old.locked:
            raise EditConflict("locked", key)
        for m in (old, new):
            if m and m.owner:
                parent = base.clip_map.get(m.owner) or clips.get(m.owner)
                if parent and (parent.locked or base.track_map[parent.track_id].locked):
                    raise EditConflict("locked", key)
        changed.append(key)
    changed.extend(k for k, _, _ in _diff(base.track_map, tracks))
    if not changed and tuple(tracks) == tuple(base.track_map):
        return None
    after = MediaSequence(base.frame_rate, tuple(tracks.values()), tuple(clips.values()),
                          tuple(markers.values()), base.revision+1, base.start, base.end)
    for mark in base.markers:
        if (markers.get(mark.id) == mark and mark.owner in changed
                and base.marker_at(mark) != after.marker_at(mark)):
            if mark.locked:
                raise EditConflict("locked", mark.id)
            changed.append(mark.id)
    details.update(selected=selected, fixed=tuple(fixed), reattached=tuple(reattached),
                   shifts=tuple(shifts.items()))
    return MediaEdit(kind, base.revision, tuple(dict.fromkeys(changed)), base, after,
                     operation_id or identity(), details)


def _project(base, clips, policy, excluded):
    """按依赖顺序把所有受影响子项投影一次。锁检查发生在生成候选序列之前。"""
    finished = set(excluded)
    for item in base.clips:
        stack = []
        while item.id not in finished and item.owner and item.id in clips:
            stack.append(item)
            item = base.clip_map[item.owner]
        while stack:
            child = stack.pop()
            finished.add(child.id)
            if not clips[child.id].owner:
                continue
            prev = base.clip_map[child.owner]
            parent = clips.get(child.owner)
            if not parent:
                continue
            pin = parent.project_at(prev.source_at(child.pin), offset=child.pin-prev.start)
            if pin == child.pin and parent.contains(pin):
                continue
            if not policy.follow or (policy.anchor == "fix" and (pin is None or not parent.contains(pin))):
                clips[child.id] = _pin(child, None, None, "fix")
                continue
            if pin is None:
                raise EditConflict("anchor", child.id)
            moved = replace(child, start=child.start+pin-child.pin)
            clips[child.id] = _pin(moved, parent, pin, policy.anchor)


def _magnetic(row, index, delta, nudge):
    """跨过相邻片段的中心才换位。间隙跟随位置，只修改跨过的区间。"""
    to, clip = index, row[index]
    if nudge:
        to = min(len(row)-1, max(0, index+(delta > 0)-(delta < 0)))
    else:
        mid = 2*(clip.start+delta)+clip.duration
        while to > 0 and mid < 2*row[to-1].start+row[to-1].duration:
            to -= 1
        while to+1 < len(row) and mid > 2*row[to+1].start+row[to+1].duration:
            to += 1
    if to == index:
        return index, ()
    lo, hi = sorted((index, to))
    part = list(row[lo:hi+1])
    part.insert(to-lo, part.pop(index-lo))
    start, changed = row[lo].start, []
    for i, item in enumerate(part, lo):
        changed.append(replace(item, start=start))
        if i < hi:
            start += item.duration+row[i+1].start-row[i].end
    return lo, tuple(changed)


def _local_move(base, action, c, policy, delta, track_id, operation_id):
    """不改变行分配、项目终点或关联数据的移动可以局部求解。否则交给完整规划器。"""
    track = base.track_map[c.track_id]
    if track_id not in (None, track.id) or track.dynamic or track.overlap:
        return NotImplemented
    row = base.ordered[track.id]
    index = bisect_left(row, c.start, key=attrgetter("start"))
    if policy.magnetic and track.story:
        lo, changes = _magnetic(row, index, delta, action == "nudge")
    elif policy.snap:
        return NotImplemented
    elif not delta:
        return None
    else:
        if c.owner is not None or c.audio or c.id in base._dependencies:
            return NotImplemented
        if track.locked or c.locked:
            raise EditConflict("locked", c.id)
        start = c.start+delta
        if start < base.start:
            raise EditConflict("bounds", c.id)
        if ((index and start < row[index-1].end)
                or (index+1 < len(row) and start+c.duration > row[index+1].start)
                or start+c.duration > base.visible_end or c.end == base.visible_end):
            return NotImplemented
        lo, changes = index, (replace(c, start=start),)
    if not changes:
        return None
    if any(item.owner is not None or item.audio or item.id in base._dependencies for item in changes):
        return NotImplemented
    positions = base._pages.positions
    changed = sorted(changes, key=lambda item: positions[item.id])
    shifts = []
    for item in changed:
        if track.locked or item.locked:
            raise EditConflict("locked", item.id)
        shifts.append((item.id, item.start-base.clip_map[item.id].start))
    result = base._replace_span(track.id, lo, changes)
    details = dict(selected=c.id, fixed=(), reattached=(), shifts=tuple(shifts))
    return MediaEdit(action, base.revision, tuple(item.id for item in changed), base, result,
                     operation_id or identity(), details)


def plan_edit(base, action, target=None, *, policy=EditPolicy(), delta=0, frame=None, value=None,
              new_id=None, track_id=None, owner=None, pin=None, playhead=None, operation_id=None,
              ripple=None):
    """计算可撤销编辑候选。无可见改动返回 None，冲突抛出 EditConflict，原序列永远不变。"""
    if type(delta) is not int or any(x is not None and type(x) is not int for x in (frame, pin, playhead)):
        raise EditConflict("frame", target)
    if action in ("move", "nudge") and (c := base.clip_map.get(target)):
        track = base.track_map[c.track_id]
        magnetic = policy.magnetic and track.story and track_id in (None, track.id)
        if policy.snap and delta and not magnetic:
            if track_id is not None and track_id not in base.track_map:
                raise EditConflict("track", track_id)
            moved = c if track_id is None else replace(c, track_id=track_id)
            free = replace(policy, snap=False)
            for pos, edge in _snap_positions(base, moved, c.start+delta, policy, playhead):
                try:
                    # 目标轨合法仍可能令子项越界、断开锁定连接或改变原声归属。
                    event = plan_edit(base, action, target, policy=free, delta=pos-c.start,
                                      track_id=track_id, operation_id=operation_id)
                except EditConflict:
                    continue
                if event is None:
                    return None
                details = dict(event.context, snap_edge=edge)
                if pos != c.start+delta:
                    details["snapped"] = pos
                return replace(event, context=details)
            policy = free
        edit = _local_move(base, action, c, policy, delta, track_id, operation_id)
        if edit is not NotImplemented:
            return edit
    clips, tracks, marks = base.clip_map.copy(), dict(base.track_map), dict(base.marker_map)
    selected, details = target, {}
    excluded = set()
    c = clips.get(target)
    if c:
        track = tracks[c.track_id]
        row = list(base.ordered[c.track_id])
        index = row.index(c)
        after = row[index+1:]

    def shift(items, n):
        for item in items:
            clips[item.id] = replace(item, start=item.start+n)

    def add(item):
        if not isinstance(item, MediaClip) or item.id in clips:
            raise EditConflict("duplicate", getattr(item, "id", None))
        if item.track_id not in tracks:
            raise EditConflict("track", item.track_id)
        clips[item.id] = item

    if action == "track":
        if not isinstance(value, MediaTrack) or target != value.id:
            raise EditConflict("track", target)
        tracks[target] = value
    elif action == "track_remove":
        if target not in tracks or tracks[target].locked or base.ordered[target]:
            raise EditConflict("track", target)
        del tracks[target]
    elif action == "track_order":
        if len(value) != len(tracks) or set(value) != set(tracks):
            raise EditConflict("track", target)
        tracks = {k: tracks[k] for k in value}
    elif action == "marker":
        if not isinstance(value, MediaMarker):
            raise EditConflict("marker", target)
        if target is None and value.id in marks:
            raise EditConflict("duplicate", value.id)
        if target is not None and (target != value.id or target not in marks):
            raise EditConflict("marker", target)
        marks[value.id] = value
        selected = value.id
    elif action == "marker_remove":
        if target not in marks:
            raise EditConflict("marker", target)
        del marks[target]
        selected = None
    elif action == "insert":
        add(value)
        selected = value.id
        if policy.magnetic and tracks[value.track_id].story:
            shift((i for i in base.ordered[value.track_id] if i.start >= value.start), value.duration)
    elif action == "pack":
        if target not in tracks:
            raise EditConflict("track", target)
        x = base.start
        for item in base.ordered[target]:
            clips[item.id] = replace(item, start=x)
            x += item.duration
    elif not c:
        raise EditConflict("missing", target)
    elif action == "split":
        if frame is None or not c.start < frame < c.end:
            raise EditConflict("cut", target)
        selected = new_id or identity()
        left = replace(c, duration=frame-c.start)
        right = replace(c, id=selected, start=frame, duration=c.end-frame,
                        source_in=c.source_at(frame))
        if c.owner:
            if c.pin < frame:
                right = _pin(right, None, None, "fix")
            else:
                left = _pin(left, None, None, "fix")
        if c.audio:
            left_audio, right_audio = split_audio(c, frame-c.start, base.frame_rate)
            left, right = replace(left, audio=left_audio), replace(right, audio=right_audio)
        clips[c.id] = left
        add(right)
        for child in base.clips:
            if child.owner == target and child.pin >= frame:
                clips[child.id] = replace(child, owner=selected)
                excluded.add(child.id)
        for m in base.markers:
            if m.owner == target:
                t, _ = base.marker_at(m)
                if t is not None and t >= frame:
                    marks[m.id] = replace(m, owner=selected, offset=t-frame)
                elif t is not None and m.duration and t < frame < t+m.duration:
                    if value != "split":
                        raise EditConflict("span", m.id)
                    marks[m.id] = replace(m, duration=frame-t)
                    k = identity()
                    marks[k] = replace(m, id=k, owner=selected, position=right.source_in,
                                       duration=t+m.duration-frame, offset=0)
    elif action in ("move", "nudge"):
        if policy.magnetic and track.story and track_id in (None, track.id):
            _, changed = _magnetic(row, index, delta, action == "nudge")
            clips.update((item.id, item) for item in changed)
        else:
            if track_id is not None:
                if track_id not in tracks:
                    raise EditConflict("track", track_id)
                c = replace(c, track_id=track_id)
            pos = c.start+delta
            moved = replace(c, start=pos)
            if c.owner:
                moved = _pin(moved, clips[c.owner], c.pin+pos-c.start, policy.anchor)
                excluded.add(c.id)
            clips[c.id] = moved
    elif action in ("trim_in", "trim_out", "roll", "slip"):
        ripple = (policy.magnetic and track.story) if ripple is None else bool(ripple)
        if action == "slip":
            clips[c.id] = replace(c, source_in=c.source_in+delta)
        elif action == "trim_in":
            clips[c.id] = replace(c, source_in=c.source_at(c.start+delta),
                                  duration=c.duration-delta, start=c.start if ripple else c.start+delta)
            if ripple:
                shift(after, -delta)
        else:
            clips[c.id] = replace(c, duration=c.duration+delta)
            if action == "roll":
                if not after or c.end != after[0].start:
                    raise EditConflict("edge", c.id)
                nxt = after[0]
                clips[nxt.id] = replace(nxt, start=nxt.start+delta, duration=nxt.duration-delta,
                                        source_in=nxt.source_at(nxt.start+delta))
            elif ripple:
                shift(after, delta)
        if c.owner:
            clips[c.id] = _pin(clips[c.id], clips[c.owner], c.pin, policy.anchor)
            excluded.add(c.id)
    elif action == "delete":
        removed = {target}
        if policy.remove == "cascade":
            while True:
                extra = {v.id for v in base.clips if v.owner in removed and v.id not in removed}
                if not extra:
                    break
                removed.update(extra)
        else:
            for child in base.clips:
                if child.owner == target:
                    if owner is not None and owner not in clips:
                        raise EditConflict("missing", owner)
                    clips[child.id] = _pin(child, clips.get(owner), child.pin, policy.anchor)
                    excluded.add(child.id)
        for key in removed:
            del clips[key]
        marks = {k: v for k, v in marks.items() if v.owner not in removed}
        if policy.magnetic and track.story and policy.remove != "gap":
            shift((i for i in after if i.id not in removed), -c.duration)
        selected = next((i.id for i in after+row[:index][::-1] if i.id in clips), None)
    elif action == "connect":
        if owner is not None and owner not in clips:
            raise EditConflict("missing", owner)
        clips[c.id] = _pin(c, clips.get(owner), c.start if pin is None else pin, policy.anchor)
        excluded.add(c.id)
    elif action == "audio":
        selected = edit_audio(base, clips, c, value)
    elif action == "update":
        if not isinstance(value, MediaClip) or value.id != target:
            raise EditConflict("missing", target)
        clips[target] = value
        excluded.add(c.id)
    else:
        raise EditConflict("operation", action)
    _project(base, clips, policy, excluded)
    project_audio(base, clips, action, target, selected, policy)
    return _result(base, action, tracks, clips, marks, operation_id, selected, details)
