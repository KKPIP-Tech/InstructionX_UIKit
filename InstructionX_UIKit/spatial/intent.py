# -*- coding: utf-8 -*-
"""宿主授权的单次意图。草稿不写入观测，超期、断流和失焦不重发。"""

from collections import deque
from dataclasses import dataclass, replace
from math import atan2, cos, sin
from time import monotonic_ns
from uuid import uuid4

from PySide6.QtCore import QTimer, Qt

from .camera import _vector
from .model import _integer, _key
from .stream import SpatialFrame, source_state
from .transform import Pose


@dataclass(frozen=True, slots=True)
class SpatialIntent:
    """携带一次宿主授权上下文和单调时钟期限。组件没有设备执行入口。"""

    request_id: str
    source: str
    session: str
    epoch: int
    clock_id: str
    object_id: str
    revision: int
    generation: int
    sample_ns: int
    issued_ns: int
    deadline_ns: int
    context: str
    mode: str
    frame_id: str
    kind: str
    target: Pose | None
    continuous: bool = False

    @property
    def scope(self):
        return self.source, self.session, self.epoch, self.clock_id


@dataclass(frozen=True, slots=True)
class IntentState:
    """最近一次本地编辑、收件或独立观测状态。"""

    phase: str = "idle"
    reason: str = ""
    request_id: str = ""
    changed_ns: int = 0


@dataclass(frozen=True, slots=True)
class _Grant:
    context: str
    object_id: str
    scope: tuple
    revision: int
    valid_until_ns: int
    timeout_ns: int
    footprint: tuple


class Intents:
    def _init_intents(self):
        self._grant = self._draft = self._pending = None
        self._intent_state = IntentState()
        self._undo = deque(maxlen=32)
        self._expiry = QTimer(self)
        self._expiry.setSingleShot(True)
        self._expiry.setTimerType(Qt.PreciseTimer)
        self._expiry.timeout.connect(self._expire_intent)
        self._read_only = True

    @property
    def draft(self):
        return self._draft

    @property
    def pending_intent(self):
        return self._pending

    @property
    def intent_state(self):
        return self._intent_state

    def _phase(self, name, reason="", request=None):
        self._intent_state = IntentState(name, str(reason), request.request_id if request else "", monotonic_ns())
        self._update_feedback()
        self._refresh()
        self.intent_changed.emit(self._intent_state)

    def _arm_expiry(self):
        if self._grant is None:
            self._expiry.stop()
            return
        end = self._pending.deadline_ns if self._pending else self._grant.valid_until_ns
        self._expiry.start(max(1, min(2147483647, (end-monotonic_ns()+999999)//1000000)))

    def _expire_intent(self):
        self.refresh_sources()
        self._guard_intent()
        self._arm_expiry()

    def _can_propose(self):
        pose = self._states.get("pose")
        return (self._active and self.isEnabled() and not self._read_only and not self._resync
                and not self._rejection_reason
                and self._policy.mode != "playback" and pose is not None and pose.quality == "valid"
                and self._frame is not None and self._pose is not None
                and (self._policy.mode != "live" or self._frame.meta.ttl_s is not None
                     or self._policy.synchronized and self._policy.pose_age_ns is not None))

    def authorize_intents(self, context, object_id, *, valid_until_ns, timeout_ns, footprint=(), allow_live=False):
        """绑定当前来源、场景和对象。仿真也须主动授权，实时模式额外要求可度量的位姿期限。"""
        self._check_thread()
        _key(context)
        _key(object_id)
        valid_until_ns = _integer(valid_until_ns)
        timeout_ns = _integer(timeout_ns)
        shape = tuple(_vector(point, 2) for point in footprint)
        if (shape and not 3 <= len(shape) <= 1024) or timeout_ns == 0:
            raise ValueError("authorization")
        self.revoke_intents()
        self.refresh_sources()
        if not self._can_propose() or valid_until_ns <= monotonic_ns():
            return False
        if self._policy.mode == "live" and allow_live is not True:
            return False
        if self.scene.entities and not any(e.entity_id == object_id and e.tracked for e in self.scene.entities):
            return False
        self._grant = _Grant(context, object_id, self._session, self.scene.revision,
                             valid_until_ns, timeout_ns, shape)
        self._arm_expiry()
        self._phase("ready")
        return True

    def _conclude(self, phase, reason="", *, revoke=False):
        pending, self._pending = self._pending, None
        self._draft = None
        self._undo.clear()
        if revoke:
            self._grant = None
        self._arm_expiry()
        if revoke and self._tool == "target":
            self.set_tool("select")
        self._phase(phase, reason, pending)

    def revoke_intents(self, reason=""):
        """结束当前编辑和回执匹配，不发送任何撤销或补偿操作。"""
        self._check_thread()
        if self._grant is not None:
            self._conclude("cancelled", reason, revoke=True)

    def _guard_intent(self):
        grant = self._grant
        if grant is None:
            return False
        now = monotonic_ns()
        if (grant.scope != self._session or grant.revision != self.scene.revision
                or self.scene.entities and not any(e.entity_id == grant.object_id and e.tracked
                                                  for e in self.scene.entities)):
            self._conclude("conflict", revoke=True)
        elif now >= grant.valid_until_ns or self._pending and now >= self._pending.deadline_ns:
            self._conclude("timeout", revoke=True)
        elif not self._can_propose():
            self.revoke_intents()
        else:
            return True
        return False

    def preview_pose(self, pose):
        self._check_thread()
        if not isinstance(pose, Pose):
            raise TypeError("pose")
        self.refresh_sources()
        if not self._guard_intent() or self._pending and not self._pending.continuous:
            return False
        if self._draft != pose:
            self._undo.append(self._draft)
            self._draft = pose
            self._phase("editing")
        return True

    def _move_target(self, drag, pos):
        """一次拖动只生成一步撤销。初次拖动设朝向，拖动已有草稿移动落点。"""
        if self._tool != "target" or self._pending or not self._guard_intent():
            return
        point = drag.camera.ground(*pos, self._plane_z)
        origin = drag.camera.ground(*drag.start, self._plane_z)
        if point is None or origin is None:
            self._set_hit_hint("parallel")
            return
        if drag.previous is None:
            yaw = atan2(point[1]-origin[1], point[0]-origin[0])
            pose = Pose(origin, (0., 0., sin(yaw/2), cos(yaw/2)))
        else:
            translation = tuple(old+x-y for old, x, y in zip(drag.previous.translation, point, origin))
            pose = replace(drag.previous, translation=translation)
        if not drag.staged:
            self._undo.append(drag.previous)
            drag.staged = True
        self._set_hit_hint("")
        self._draft = pose
        if self.intent_state.phase != "editing":
            self._phase("editing")
        else:
            self._refresh()

    def _target_at(self, pos):
        world = self.camera.ground(*pos, self._plane_z)
        if world is None:
            self._set_hit_hint("parallel")
            return
        self._set_hit_hint("")
        if self._draft is None:
            self.preview_pose(Pose(world))
        else:
            x, y, _ = self._draft.translation
            yaw = atan2(world[1]-y, world[0]-x)
            self.preview_pose(replace(self._draft, rotation=(0., 0., sin(yaw/2), cos(yaw/2))))

    def undo_draft(self):
        self._check_thread()
        if self._pending is not None or not self._undo:
            return False
        self._draft = self._undo.pop()
        self._phase("editing" if self._draft else "ready")
        return True

    def cancel_draft(self):
        self._check_thread()
        if self._draft is not None and self._pending is None:
            self._conclude("ready")
            return True
        return False

    def submit_intent(self, kind="pose", *, continuous=False):
        """提交一次。持续目标仅允许同种目标的最新值替换，接收端负责时限和联锁。"""
        self._check_thread()
        _key(kind)
        self.refresh_sources()
        if not self._guard_intent() or kind == "pose" and self._draft is None:
            return None
        if self._pending and not (continuous and self._pending.continuous and kind == self._pending.kind):
            return None
        grant = self._grant
        now = monotonic_ns()
        request = SpatialIntent(uuid4().hex, *self._session, grant.object_id, self.scene.revision,
                                self._generation, self._frame.sample("pose"), now,
                                min(now + grant.timeout_ns, grant.valid_until_ns), grant.context,
                                self._policy.mode, self._fixed, kind, self._draft if kind == "pose" else None,
                                bool(continuous))
        self._pending = request
        self._undo.clear()
        self._arm_expiry()
        self._phase("pending", request=request)
        if self._pending is not request or not self._guard_intent():
            return None
        signal = self.pose_requested if kind == "pose" else self.action_requested
        signal.emit(request)
        return request

    def resolve_request(self, request, phase, *, snapshot=None, reason=""):
        """匹配完整请求。只有带回请求号、对象和更新鲜观测的快照才能确认应用。"""
        self._check_thread()
        if phase not in ("accepted", "executed", "applied", "rejected", "conflict"):
            raise ValueError("phase")
        self.refresh_sources()
        if (not self._guard_intent() or not isinstance(request, SpatialIntent) or request != self._pending
                or request.generation != self._generation):
            return False
        if phase in ("accepted", "executed"):
            if snapshot is not None or self._intent_state.phase not in (
                    ("pending",) if phase == "accepted" else ("pending", "accepted")):
                return False
            self._phase(phase, reason, request)
            return True
        if phase == "applied":
            if (not isinstance(snapshot, SpatialFrame) or snapshot.scope != request.scope
                    or snapshot.revision != request.revision or snapshot.observed_request != request.request_id
                    or snapshot.observed_object != request.object_id or snapshot.pose is None
                    or snapshot.sample("pose") <= max(request.sample_ns, self._frame.sample("pose"))):
                return False
            now = monotonic_ns()
            source_now = now if self._external_time is None else self._external_time
            if source_state(snapshot, "pose", self._policy, now, now, source_now).quality != "valid":
                return False
            if not self.set_frame(snapshot) or self._pending != request:
                return False
        elif snapshot is not None:
            return False
        self._conclude(phase, reason, revoke=phase == "conflict")
        return True
