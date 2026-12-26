# -*- coding: utf-8 -*-
"""遥测只保留最新完整帧，地图修订和可靠事件各有独立的有界队列。"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic_ns
from types import MappingProxyType
from typing import Mapping

import numpy as np

from .._instruments.model import FrameMeta, freeze
from .model import CloudBlock, SceneDelta, _integer, _key, _points, _unique
from .transform import Pose, TransformSample


@dataclass(frozen=True, slots=True)
class RuntimePolicy:
    """年龄上限由应用定义。只有显式声明时钟已对齐才计算采样到显示年龄。"""

    mode: str = "live"
    pose_age_ns: int | None = None
    scan_age_ns: int | None = None
    max_gap_ns: int = 100_000_000
    synchronized: bool = False
    uncertainty_ns: int | None = None
    quality: str = "fixed"
    history: int = 4096
    show_status: bool = True

    def __post_init__(self):
        if self.mode not in ("live", "simulation", "playback") or self.quality not in ("fixed", "realtime"):
            raise ValueError("mode")
        for limit in (self.pose_age_ns, self.scan_age_ns, self.uncertainty_ns):
            if limit is not None:
                _integer(limit, "age")
        if _integer(self.max_gap_ns) <= 0 or not 2 <= _integer(self.history) <= 1_000_000:
            raise ValueError("history")


@dataclass(frozen=True, slots=True, eq=False)
class Route:
    """时间与点一一对应的实测、规划或仿真路径，断点按段分别提交。"""

    route_id: str
    xyz: np.ndarray
    kind: str = "actual"
    stamps_ns: np.ndarray | None = None
    frame_id: str = "map"

    def __post_init__(self):
        _key(self.route_id)
        _key(self.frame_id)
        if self.kind not in ("actual", "planned", "simulation"):
            raise ValueError("route")
        object.__setattr__(self, "xyz", _points(self.xyz))
        if self.stamps_ns is not None:
            t = np.asarray(self.stamps_ns)
            if (t.shape != (len(self.xyz),) or t.dtype.kind not in "iu"
                    or (t < 0).any() or (t[1:] <= t[:-1]).any()):
                raise ValueError("stamps")
            object.__setattr__(self, "stamps_ns", freeze(t))

    def at(self, stamp_ns):
        if self.stamps_ns is None or not len(self.xyz):
            return None
        i = int(np.searchsorted(self.stamps_ns, stamp_ns))
        if i == len(self.xyz) or stamp_ns < self.stamps_ns[0]:
            return None
        if self.stamps_ns[i] == stamp_ns:
            return self.xyz[i]
        start, end = int(self.stamps_ns[i-1]), int(self.stamps_ns[i])
        ratio = (stamp_ns-start)/(end-start)
        return self.xyz[i-1] + (self.xyz[i]-self.xyz[i-1])*ratio


@dataclass(frozen=True, slots=True, eq=False)
class SpatialFrame:
    """完整动态快照。位姿和扫描各自携带采样时间，未提交的动态层清空。"""

    meta: FrameMeta
    stamp_ns: int
    revision: int
    epoch: int = 0
    clock_id: str = "monotonic"
    pose: Pose | None = None
    pose_stamp_ns: int | None = None
    pose_frame: str | None = None
    scans: tuple[CloudBlock, ...] = ()
    scan_stamp_ns: int | None = None
    transforms: tuple[TransformSample, ...] = ()
    routes: tuple[Route, ...] = ()
    scan_meta: FrameMeta | None = None
    track: bool = True
    joint_values: Mapping[str, float] = field(default_factory=dict)
    part_poses: Mapping[str, Pose] = field(default_factory=dict)
    observed_request: str | None = None
    observed_object: str | None = None

    def __post_init__(self):
        if not isinstance(self.meta, FrameMeta):
            raise TypeError("meta")
        if self.observed_request is not None or self.observed_object is not None:
            _key(self.observed_request)
            _key(self.observed_object)
        if self.pose is not None and not isinstance(self.pose, Pose):
            raise TypeError("pose")
        if self.scan_meta is not None and (not isinstance(self.scan_meta, FrameMeta) or
                (self.scan_meta.source, self.scan_meta.session) != self.scope[:2]):
            raise ValueError("scan_meta")
        if self.pose_frame is not None:
            _key(self.pose_frame)
        _key(self.clock_id)
        poses = {_key(k): v for k, v in self.part_poses.items()}
        joints = {_key(k): float(v) for k, v in self.joint_values.items()}
        if (poses and joints or not all(isinstance(v, Pose) for v in poses.values())
                or not all(np.isfinite(v) for v in joints.values())):
            raise ValueError("part_pose")
        object.__setattr__(self, "part_poses", MappingProxyType(poses))
        object.__setattr__(self, "joint_values", MappingProxyType(joints))
        for x in (self.stamp_ns, self.revision, self.epoch):
            _integer(x)
        for stamp in (self.pose_stamp_ns, self.scan_stamp_ns):
            if stamp is not None and _integer(stamp, "stamp_ns") > self.stamp_ns:
                raise ValueError("stamp_ns")
        object.__setattr__(self, "scans", _unique(self.scans, CloudBlock, "block_id"))
        object.__setattr__(self, "routes", _unique(self.routes, Route, "route_id"))
        object.__setattr__(self, "transforms", tuple(self.transforms))
        if not all(isinstance(s, TransformSample) for s in self.transforms):
            raise TypeError("transforms")

    @property
    def scope(self):
        return self.meta.source, self.meta.session, self.epoch, self.clock_id

    def sample(self, channel):
        if channel == "pose":
            return (self.stamp_ns if self.pose_stamp_ns is None else self.pose_stamp_ns) if self.pose else None
        if channel == "parts":
            return self.stamp_ns if self.part_poses or self.joint_values else None
        if channel != "scan":
            raise ValueError("channel")
        return (self.stamp_ns if self.scan_stamp_ns is None else self.scan_stamp_ns) if self.scans else None


@dataclass(frozen=True, slots=True)
class SourceState:
    channel: str
    source: str
    quality: str
    sample_ns: int | None
    age_ns: int | None
    received_age_ns: int | None
    uncertainty_ns: int | None
    reason: str = ""

    @property
    def current(self):
        return self.quality in ("valid", "suspect")


def source_state(frame, channel, policy, received_ns, now_ns, sample_now_ns):
    meta = (frame.scan_meta or frame.meta) if channel == "scan" else frame.meta
    stamp = frame.sample(channel)
    limit = policy.scan_age_ns if channel == "scan" else policy.pose_age_ns
    received = round(meta.received_at*1e9) if meta.received_at is not None else received_ns
    rx_age = None if received is None else now_ns-received
    quality, reason = meta.quality, meta.reason
    age = None if stamp is None or not policy.synchronized else sample_now_ns-stamp
    if stamp is None:
        quality, reason = "missing", "missing"
    elif rx_age is not None and rx_age < 0 or age is not None and age < -(policy.uncertainty_ns or 0):
        quality, reason = "invalid", "clock"
    elif quality in ("valid", "suspect"):
        if meta.ttl_s is not None and rx_age is not None and rx_age >= round(meta.ttl_s*1e9):
            quality, reason = "stale", "ttl"
        elif limit is not None and age is not None and age > limit:
            quality, reason = "stale", "age"
    return SourceState(channel, meta.source, quality, stamp, age, rx_age, policy.uncertainty_ns, reason)


@dataclass(frozen=True, slots=True)
class SpatialEvent:
    """告警、模式和回执走独立通道。事件的序号在当前会话内严格递增。"""

    source: str
    session: str
    epoch: int
    sequence: int
    kind: str
    payload: Mapping = field(default_factory=dict)
    clock_id: str = "monotonic"

    def __post_init__(self):
        _integer(self.sequence)
        _integer(self.epoch)
        _key(self.kind)
        if not isinstance(self.payload, Mapping):
            raise TypeError("payload")
        object.__setattr__(self, "payload", freeze(self.payload))

    @property
    def scope(self):
        return self.source, self.session, self.epoch, self.clock_id


class SpatialInbox:
    """工作线程可发布快照，只有 GUI 调用 drain。过载显式拒收，非阻塞。"""

    def __init__(self, scope, *, capacity=128):
        if not 1 <= _integer(capacity) <= 65536:
            raise ValueError("capacity")
        self.scope = tuple(scope)
        self._lock = Lock()
        self._capacity = capacity
        self._deltas, self._events = deque(), deque()
        self._frame = self._last_event = self._last_order = None
        self._last_revision = None
        self._closed = False
        self._overflow = set()
        self.superseded = 0
        self._notify = None
        self._scheduled = False
        self._received = {}

    def _bind(self, notify):
        # 仅由 GUI 在把收件箱交给工作线程前设置。通知对象不持有控件。
        self._notify = notify

    def _enqueue(self, item):
        """调用方已持锁。保持地图与可靠事件独立保序。"""
        reliable = isinstance(item, SpatialEvent)
        queue = self._events if reliable else self._deltas
        channel = "event" if reliable else "map"
        if channel in self._overflow:
            return False
        if reliable and self._last_event is not None and item.sequence <= self._last_event:
            return False
        if (len(queue) >= self._capacity or
                reliable and self._last_event is not None and item.sequence != self._last_event+1 or
                not reliable and self._last_revision is not None and item.base_revision != self._last_revision):
            self._overflow.add(channel)
            return False
        if reliable:
            self._last_event = item.sequence
        else:
            self._last_revision = item.revision
        queue.append(item)
        return True

    def publish(self, item, *, delta=None):
        """可将同一次更新的地图增量与动态帧一起入队。返回 False 时由宿主处理拒收。"""
        if not isinstance(item, (SpatialFrame, SpatialEvent, SceneDelta)):
            raise TypeError("item")
        if delta is not None:
            if not isinstance(delta, SceneDelta) or not isinstance(item, SpatialFrame):
                raise TypeError("delta")
            if (delta.scope != item.scope or delta.revision != item.revision
                    or delta.revision <= delta.base_revision or delta.stamp_ns > item.stamp_ns):
                return False
        if item.scope != self.scope or not self._lock.acquire(blocking=False):
            return False
        notify = None
        try:
            if self._closed:
                return False
            if isinstance(item, SpatialFrame):
                order = item.revision, item.stamp_ns, item.meta.sequence or 0
                if self._last_order is not None and order <= self._last_order:
                    return False
                # 所有帧条件先于入队检查。入队成功后只进行不可失败的赋值，
                # GUI 无法在地图和它的首份动态帧之间取走半次更新。
                if delta is not None and not self._enqueue(delta):
                    return False
                self._last_order = order
                self.superseded += int(self._frame is not None)
                self._frame = item
                stamp = monotonic_ns()
                for key in ("pose", "scan", "parts"):
                    sample = item.sample(key)
                    previous = self._received.get(key)
                    if previous is None or previous[0] != sample:
                        self._received[key] = (sample, stamp)
                return True
            return self._enqueue(item)
        finally:
            if (self._notify is not None and not self._scheduled
                    and (self._frame is not None or self._deltas or self._events or self._overflow)):
                self._scheduled = True
                notify = self._notify
            self._lock.release()
            if notify is not None:
                notify()

    def drain(self):
        return self._take()[:4]

    def _take(self):
        with self._lock:
            self._scheduled = False
            received = {k: v[1] for k, v in self._received.items()}
            result = (self._frame, tuple(self._deltas), tuple(self._events),
                      tuple(sorted(self._overflow)), received)
            self._frame = None
            self._deltas.clear()
            self._events.clear()
            return result

    def close(self):
        with self._lock:
            self._closed = True
            self._notify = None
            self._received.clear()
            self._frame = None
            self._deltas.clear()
            self._events.clear()

    def status(self):
        with self._lock:
            return dict(events=len(self._events), deltas=len(self._deltas), frames=int(self._frame is not None),
                        superseded=self.superseded, overflow=tuple(sorted(self._overflow)), closed=self._closed)
