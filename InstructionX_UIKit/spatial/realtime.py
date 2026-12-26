# -*- coding: utf-8 -*-
"""空间视图实时数据状态机。GUI 只消费有界的最新快照和保序事件。"""

from collections import deque
from dataclasses import replace
from itertools import chain
from time import monotonic_ns

import numpy as np
from PySide6.QtCore import QObject, QThread, QTimer, Qt, Signal

from .model import _integer
from .render import CloudDraw
from .stream import RuntimePolicy, SpatialFrame, SpatialInbox, source_state
from .transform import Pose, TransformTree
from .twin import _transform_parts


class _Trajectory:
    """保留原始纳秒与双精度坐标。按需扩容，回绕时只拼接跨边界的连续轨迹。"""

    def __init__(self, limit, rows=()):
        self.limit = limit
        self.samples = deque(maxlen=limit)
        self.breaks = deque()
        self.xyz = np.empty((min(limit, 256), 3), np.float64)
        self.serial = 0
        for row in rows:
            self.append(row)

    def __len__(self):
        return len(self.samples)

    def __iter__(self):
        return iter(self.samples)

    def clear(self):
        self.samples.clear()
        self.breaks.clear()
        self.serial = 0

    def append(self, row):
        if self.samples and self.samples[-1][:2] == row[:2]:
            # 同一观测在后续快照中可能校正坐标，不能额外画一段零时间的轨迹。
            if self.samples[-1][2] != row[2]:
                self.samples[-1] = row
                self.xyz[(self.serial-1) % len(self.xyz)] = row[2]
            return
        if self.serial == len(self.xyz) < self.limit:
            expanded = np.empty((min(2*len(self.xyz), self.limit), 3), np.float64)
            expanded[:self.serial] = self.xyz
            self.xyz = expanded
        if self.samples and self.samples[-1][0] != row[0]:
            self.breaks.append(self.serial)
        self.samples.append(row)
        self.xyz[self.serial % len(self.xyz)] = row[2]
        self.serial += 1
        if self.breaks and self.breaks[0] <= self.serial-len(self.samples):
            self.breaks.popleft()

    def lines(self):
        """按最旧到最新返回连续折线。断流、回环或新会话均不跨段连线。"""
        n = len(self.xyz)
        start = self.serial-len(self.samples)
        for end in chain(self.breaks, (self.serial,)):
            length = end-start
            if length > 1:
                first = start % n
                if first+length <= n:
                    yield self.xyz[first:first+length]
                else:
                    yield np.concatenate((self.xyz[first:], self.xyz[:first+length-n]))
            start = end


class _Wakeup(QObject):
    """每次从空到非空至多排入一条通知，不把控件传给生产者。"""

    ready = Signal()

    def post(self):
        self.ready.emit()


class Realtime:
    """只在 GUI 线程发布。工作线程从 open_inbox 获取不持有控件的入口。"""

    def _init_realtime(self):
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._tick)
        self._wakeup = None
        self._policy = RuntimePolicy()
        self._inbox = self._stream_connection = None
        self._history = _Trajectory(self._policy.history)
        self._segment = 0
        self._rejected = 0
        self._clear_dynamic()

    def _check_thread(self):
        if self.thread() != QThread.currentThread():
            raise RuntimeError("gui_thread")

    @property
    def frame(self):
        return self._frame

    @property
    def pose(self):
        """返回最近可信的观测，状态和时间由 source_states 另行报告。"""
        return self._pose

    @property
    def runtime_policy(self):
        return self._policy

    def source_states(self):
        return dict(self._states)

    def _clear_dynamic(self, *, reset_history=True):
        self._frame = self._pose = self._pose_stamp_ns = None
        self._scans = self._routes = ()
        self._states = {}
        self._was_present = set()
        self._received = {}
        self._external_time = self._source_time = None
        self._last_signal = 0
        self._timer.stop()
        if reset_history:
            self._history.clear()
            self._segment = 0
        self._sync_timer()

    def set_runtime_policy(self, policy):
        if not isinstance(policy, RuntimePolicy):
            raise TypeError("policy")
        if policy == self._policy:
            return
        self.revoke_intents()
        mode_changed = self._policy.mode != policy.mode
        self._policy = policy
        if policy.quality == "fixed":
            self._set_pressure(0)
        self._schedule_pages()
        if mode_changed:
            self._close_inbox()
            self._clear_dynamic()
            self._measurement = self._anchor = None
            self._hide_preview()
            self._parts = self._prepare_scene(self.scene)[1]
            self.clear_selection()
        if self._history.limit != policy.history:
            self._history = _Trajectory(policy.history, self._history)
        self.refresh_sources()
        self._status_transition()
        self._update_feedback()
        self._refresh()

    def _close_inbox(self):
        if self._inbox is not None:
            self.destroyed.disconnect(self._stream_connection)
            self._inbox.close()
            self._wakeup = None
            self._inbox = self._stream_connection = None

    def open_inbox(self, *, capacity=128):
        """每个会话一条独立通道。关闭旧入口后，旧工作线程无法向新会话写入。"""
        self._check_thread()
        if self._session is None:
            raise ValueError("session")
        self._close_inbox()
        inbox = self._inbox = SpatialInbox(self._session, capacity=capacity)
        self._stream_connection = self.destroyed.connect(inbox.close)
        self._wakeup = _Wakeup()
        self._wakeup.ready.connect(self._available, Qt.QueuedConnection)
        inbox._bind(self._wakeup.post)
        self._sync_timer()
        return inbox

    def _require_resync(self, reason):
        """冻结可信画面，取消未完成请求。重同步前不再接受增量或迟到分页。"""
        self._resync = True
        self._sync_reason = reason
        self._anchor = self._measurement = None
        self._hide_preview()
        self.revoke_intents()
        if not self._resync:
            return
        self._hide_pages()
        if not self._resync:
            return
        self._update_feedback()
        self._refresh()
        self.resync_requested.emit(reason)

    def drain_inbox(self):
        self._check_thread()
        current = self._inbox
        if current is None:
            return
        frame, deltas, events, faults, received = current._take()
        for event in events:
            if self._inbox is not current:
                return
            self.event_received.emit(event)
        for delta in deltas:
            if self._inbox is not current or not self.apply_delta(delta):
                break
        if self._inbox is not current:
            return
        if faults:
            self._close_inbox()
            self._require_resync("overflow." + ".".join(faults))
        elif frame is not None and not self._resync:
            self._apply_frame(frame, None, received)

    def _sync_timer(self):
        if not self._active or self._frame is None:
            self._timer.stop()
            return
        wall = monotonic_ns()
        deadlines = []
        timed = self._external_time is None and self._policy.synchronized
        for key, state in self._states.items():
            if not state.current:
                continue
            if timed and state.sample_ns is not None:
                limit = self._policy.scan_age_ns if key == "scan" else self._policy.pose_age_ns
                if limit is not None:
                    deadlines.append(state.sample_ns+limit+1)
                if self._policy.show_status:
                    deadlines.append(self._last_signal+100_000_000)
            meta = (self._frame.scan_meta or self._frame.meta) if key == "scan" else self._frame.meta
            if meta.ttl_s is not None:
                received = self._received[key] if meta.received_at is None else round(meta.received_at*1e9)
                deadlines.append(received+round(meta.ttl_s*1e9))
        if not deadlines:
            self._timer.stop()
            return
        delay = max(1, min(2147483647, (min(deadlines)-wall+999999)//1000000))
        if self._timer.remainingTime() != delay:
            self._timer.start(delay)

    def _tick(self):
        if self._active:
            self.refresh_sources()

    def _notify(self, states, now):
        changed = tuple((k, v.quality, v.reason) for k, v in states.items()) != tuple(
            (k, v.quality, v.reason) for k, v in self._states.items())
        self._states = states
        self._status_transition()
        if changed:
            self._was_present.update(k for k, state in states.items() if state.sample_ns is not None)
            self._update_feedback()
        if (self.selection and self.selection.dynamic) or any(s and s.dynamic for s in self._endpoints()):
            def expired(hit):
                return hit and hit.dynamic and (not states["scan"].current or not any(
                    c.block.block_id == hit.object_id and c.block.revision == hit.block_revision
                    and c.stamp_ns == hit.stamp_ns for c in self._scans))
            if expired(self.selection):
                self.clear_selection()
            if any(expired(s) for s in self._endpoints()):
                self._anchor = self._measurement = None
                self._hide_preview()
                self._update_feedback()
        self._guard_intent()
        if self._states is not states:
            return
        if changed or now-self._last_signal >= 100_000_000:
            self._last_signal = now
            for state in states.values():
                if self._states is not states:
                    return
                self.source_state_changed.emit(state)
            if changed or self._policy.show_status:
                self._refresh()

    def refresh_sources(self, now_ns=None):
        """宿主可推进仿真时间。未提供外部时间时使用单调时钟，绝不混减不同时间域。"""
        if self._frame is None:
            return
        wall = monotonic_ns()
        if now_ns is not None:
            self._external_time = _integer(now_ns, "clock")
        now = wall if self._external_time is None else self._external_time
        states = {channel: source_state(self._frame, channel, self._policy,
                                        self._received[channel], wall, now)
                  for channel in self._received}
        if self._source_time is not None and now < self._source_time:
            states = {k: replace(v, quality="invalid", reason="clock") for k, v in states.items()}
            if not self._resync:
                previous = self.frame
                self._require_resync("clock")
                if self.frame is not previous or not self._resync:
                    return
        self._source_time = now
        if (self._states.get("pose") and self._states["pose"].current
                and not states["pose"].current):
            self._segment += 1
        self._notify(states, wall)
        self._sync_timer()

    def _prepare_dynamic(self, frame):
        edges = (*self.scene.transforms, *frame.transforms)
        tree = TransformTree(edges, root=self._fixed, gap_ns=self._policy.max_gap_ns)
        pose = frame.pose
        if pose is not None and frame.pose_frame is not None:
            pose = Pose.from_matrix(tree.matrix(frame.pose_frame, frame.sample("pose")) @ pose.matrix())
        scans = []
        for block in frame.scans:
            if not block.deskewed:
                raise ValueError("deskew")
            m = tree.matrix(block.frame_id, frame.sample("scan"))
            if len(block.xyz):
                scans.append(CloudDraw.make(block, m, dynamic=True, stamp_ns=frame.sample("scan")))
        routes = []
        for route in frame.routes:
            if route.frame_id == self._fixed:
                routes.append(route)
            else:
                m = tree.matrix(route.frame_id, frame.stamp_ns)
                routes.append(replace(route, frame_id=self._fixed, xyz=route.xyz @ m[:3, :3].T+m[:3, 3]))
        parts = _transform_parts(self.scene, pose, tree, frame.stamp_ns, frame.part_poses, frame.joint_values,
                                 self._fixed_parts, frame.sample("pose"))
        return pose, tuple(scans), tuple(routes), parts

    def set_frame(self, frame, *, now_ns=None):
        """替换动态层。返回 False 表示会话、修订、时钟、顺序或坐标链不匹配。"""
        return self._apply_frame(frame, now_ns, {})

    def _apply_frame(self, frame, now_ns, received):
        self._check_thread()
        if not isinstance(frame, SpatialFrame):
            raise TypeError("frame")
        if now_ns is not None:
            _integer(now_ns, "clock")
        old = self._frame
        if (self._resync or frame.scope != self._session or frame.revision != self.scene.revision
                or frame.stamp_ns < self.scene.stamp_ns or old is not None and
                (frame.stamp_ns < old.stamp_ns or
                 frame.meta.sequence is not None and old.meta.sequence is not None
                 and frame.meta.sequence <= old.meta.sequence or
                 frame.stamp_ns == old.stamp_ns and frame.meta.sequence is None or any(
                    old.sample(k) is not None and frame.sample(k) is not None and frame.sample(k) < old.sample(k)
                    for k in ("pose", "scan")))):
            self._rejected += 1
            return False
        try:
            pose, scans, routes, parts = self._prepare_dynamic(frame)
        except ValueError as error:
            self._rejected += 1
            self._rejection_reason = str(error)
            self.revoke_intents(self._rejection_reason)
            self._update_feedback()
            self._refresh()
            self.frame_rejected.emit(self._rejection_reason)
            return False
        wall = monotonic_ns()
        if now_ns is None and self._external_time is not None:
            now_ns = self._external_time
        now = wall if now_ns is None else now_ns
        if self._source_time is not None and now < self._source_time:
            self._rejected += 1
            self.refresh_sources(now)
            return False
        channels = ("pose", "scan", "parts") if (
            frame.part_poses or frame.joint_values or "parts" in self._received) else ("pose", "scan")
        for k in channels:
            if k not in self._received or old is None or old.sample(k) != frame.sample(k):
                self._received[k] = received.get(k, wall)
        self._frame, self._external_time, self._source_time = frame, now_ns, now
        if self._rejection_reason:
            self._rejection_reason = ""
            self._update_feedback()
        states = {k: source_state(frame, k, self._policy, self._received[k], wall, now) for k in channels}
        if (old is not None and old.sample("scan") == frame.sample("scan")
                and (old.scans != frame.scans or old.transforms != frame.transforms)
                and any(hit and hit.dynamic for hit in (self.selection, *self._endpoints()))):
            previous = {c.block.block_id: c for c in self._scans}

            def replaced(hit):
                return hit and hit.dynamic and not any(
                    c.same_geometry(previous.get(hit.object_id)) for c in scans)

            if replaced(self.selection):
                self.clear_selection()
            if any(replaced(s) for s in self._endpoints()):
                self._anchor = self._measurement = None
                self._hide_preview()
                self._update_feedback()
        self._scans, self._routes = scans, routes
        # 提供世界位姿的子树不依赖整机定位。仅冻结本次缺失或过期的子树，
        # 同时保留其原始时间，不能把旧观测的时间戳换成本帧时刻。
        if self.scene.entities and (not states["pose"].current or
                                    "parts" in states and not states["parts"].current):
            ready = {p.entity.entity_id: p for p in parts if not p.channel or states[p.channel].current}
            for previous in self._parts:
                ready.setdefault(previous.entity.entity_id, previous)
            parts = tuple(ready[e.entity_id] for e in self.scene.entities if e.entity_id in ready)
        if self._anchor is not None or self._measurement is not None:
            # 测量记录一次空间关系，部件移动后不把旧端点画在原处。
            if any(s is not None and s.snap == "triangle" and not self._same_surface(s, self._parts, parts)
                   for s in self._endpoints()):
                self._measurement = self._anchor = None
                self._hide_preview()
                self._update_feedback()
                self._schedule_pages()
        self._parts = parts
        if self.selection is not None and self.selection.snap in ("triangle", "object"):
            self._update_part_selection(parts)
        if pose is not None and states["pose"].current:
            self._pose = pose
            self._pose_stamp_ns = frame.sample("pose")
            if self._index is not None and self._paging.near_distance:
                self._schedule_pages()
            if frame.track:
                self._history.append((self._segment, frame.sample("pose"), pose.translation))
        elif self._states.get("pose") and self._states["pose"].current:
            self._segment += 1
        self._notify(states, wall)
        if self._frame is frame:
            self._track_camera()
        self._sync_timer()
        self._refresh()
        return True

    @staticmethod
    def _same_surface(hit, previous, parts):
        old = next((p for p in previous if p.entity.entity_id == hit.object_id), None)
        current = next((p for p in parts if p.entity.entity_id == hit.object_id), None)
        return (old is not None and current is not None and old.mesh is current.mesh
                and old.entity.layer == current.entity.layer
                and (old is current or np.array_equal(old.transform, current.transform)))

    def _update_part_selection(self, parts):
        selection = self.selection
        part = next((p for p in parts if p.entity.entity_id == selection.object_id), None)
        if part is not None and selection.snap == "object":
            point = tuple(float((a+b)*.5) for a, b in zip(*part.bounds))
            self._selection = replace(selection, point=point, stamp_ns=part.stamp_ns)
            return
        if part is None or part.mesh is None or part.mesh.revision != selection.block_revision:
            self.clear_selection()
            return
        weights = dict(selection.attributes)["barycentric"]
        local = np.asarray(weights) @ part.mesh.vertices[part.mesh.faces[selection.source_id]]
        world = part.transform[:3, :3] @ local + part.transform[:3, 3]
        self._selection = replace(selection, point=tuple(world), stamp_ns=part.stamp_ns)

    def trajectory(self):
        """按回环或断流分段，返回不可变的时间和位置。"""
        return tuple(self._history)

    def path_deviation(self):
        """仅比较同一时刻且同一固定坐标系的计划位置和实际位置。"""
        if self._pose is None or not self._states["pose"].current:
            return None
        for route in self._routes:
            if route.kind == "planned":
                expected = route.at(self._frame.sample("pose"))
                if expected is not None:
                    return float(np.linalg.norm(expected - self._pose.translation))
        return None
