# -*- coding: utf-8 -*-
"""工作台实显和 Qt 输入、仿真意图的验证宿主。所有事件直接发给测试视口。"""

from math import sin
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns as now

from PySide6.QtCore import QEvent, QPointF, QSignalBlocker, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.spatial import Pose
from tests.perf.spatial_freshness import MS, table


class Workbench:
    def __init__(self, duration):
        from demo.pages.spatial_view import SpatialWorkbench
        self.directory = TemporaryDirectory()
        self.board = board = SpatialWorkbench(root=Path(self.directory.name))
        self.duration = duration
        board.view.set_texts({})
        board.status.setText("合成压力测试 · 点云、关节、扫描与时效")
        with QSignalBlocker(board.dataset):
            board.dataset.addItem("本地仿真输入")
        board.stats.setText("100 Hz 位姿 · 10 Hz 扫描 · 5 Hz 地图增量")
        board.layers["scan"].setChecked(True)
        for key in ("sensors", "entities", "pose", "actual", "scan", "cloud", "labels"):
            board.view.set_layer_visible(key, True)
        board.play.setText("暂停")
        board.timeline.setRange(0, round(duration*1000))
        board.timeline.setEnabled(True)
        board.tracks.show()
        board.track_toggle.setEnabled(True)
        board.track_toggle.setText("收起时间轴")
        self.last = None

    def step(self, t):
        tick = int(t*30)
        if self.last == tick:
            return
        self.last = tick
        board = self.board
        t = t % self.duration
        with QSignalBlocker(board.timeline):
            board.timeline.setValue(round(t*1000))
        board.clock.setText(f"{int(t//60):02}:{t%60:04.1f}")
        board.station.setText(f"修订 {board.view.scene.revision}")
        board.tracks.set_data(dict(duration=self.duration, cursor=t, rate=1., paused=False,
                                   tracks=("位姿", "实时扫描", "地图"), markers=(self.duration*.5,), gaps=[]))

    def panels(self):
        b = self.board
        return {k: w.isVisible() for k, w in (("layers", b.layer_title), ("inspector", b.inspect),
                                              ("playback", b.tracks), ("status", b.status))}


def pointer(view, event_type, x, y, button, down):
    pos = QPointF(x, y)
    event = QMouseEvent(event_type, pos, view.mapToGlobal(pos), button, down, Qt.NoModifier)
    QApplication.sendEvent(view, event)
    return event.isAccepted()


def click(view, x, y):
    pointer(view, QEvent.MouseButtonPress, x, y, Qt.LeftButton, Qt.LeftButton)
    pointer(view, QEvent.MouseButtonRelease, x, y, Qt.LeftButton, Qt.NoButton)


class Simulation:
    """只在隔离仿真中收件。一次请求只回复一次，禁止冒充真实执行器。"""

    def __init__(self, view):
        self.view = view
        self.replies = []
        self.seen = set()
        self.inputs = []
        self.pending = []
        self.before = None
        view.set_config(read_only=False)
        view.pose_requested.connect(self.request)

    def request(self, request):
        v = self.view
        legal = (request.request_id not in self.seen and request.context == "simulation" and
                 request.scope == v.scene.scope and request.revision == v.scene.revision and
                 request.mode == "simulation" and now() < request.deadline_ns and request.object_id == "base")
        self.replies.append(dict(at_ns=now(), phase="requested", legal=legal, request_id=request.request_id,
                                 epoch=request.epoch, revision=request.revision, deadline_ns=request.deadline_ns))
        if legal:
            self.seen.add(request.request_id)
            self.pending.append(request)

    def step(self, t, *, accepting=True):
        v = self.view
        while self.pending:
            request = self.pending.pop(0)
            legal = v.resolve_request(request, "accepted")
            if legal:
                legal = v.resolve_request(request, "rejected", reason="模拟回执")
            phase = v.intent_state.phase
            late = request.revision != v.scene.revision or now() >= request.deadline_ns
            self.replies.append(dict(at_ns=now(), phase=phase, legal=bool(legal) != late,
                                     request_id=request.request_id, expired=late))
            self.replies.append(dict(at_ns=now(), phase="duplicate", request_id=request.request_id,
                                     legal=not v.resolve_request(request, "accepted")))
            v.revoke_intents()
        if t < 0 or v.frame is None or not accepting:
            return
        tick = int(t)
        if self.before != tick and .045 <= t-tick <= .17:
            self.before = tick
            grant = v.authorize_intents("simulation", "base", valid_until_ns=now()+500*MS, timeout_ns=350*MS)
            if grant:
                original = v.pose
                assert v.preview_pose(Pose((1., sin(t), .1)))
                v.submit_intent()
                assert v.pose is original
        # 使用窗口自己的输入链路，禁止全局鼠标移动或改变系统焦点。
        if self.inputs and t-self.inputs[-1]["seconds"] < .12:
            return
        center = v.width()*.5, v.height()*.5
        x, y = center
        stamp = now()
        pointer(v, QEvent.MouseButtonPress, x, y, Qt.MiddleButton, Qt.MiddleButton)
        pointer(v, QEvent.MouseMove, x+6, y-2, Qt.NoButton, Qt.MiddleButton)
        pointer(v, QEvent.MouseButtonRelease, x+9, y+1, Qt.MiddleButton, Qt.NoButton)
        row = dict(seconds=t, input_ns=stamp, scope=v.scene.scope, camera_revision=v.diagnostics()["camera_revision"])
        self.inputs.append(row)
        return row

    def report(self, directory, seconds):
        table(directory/"intents.csv", self.replies)
        table(directory/"gestures.csv", self.inputs)
        issues = []
        if any(not row["legal"] for row in self.replies):
            issues.append("回执过期、重复或身份绑定异常")
        if len(self.seen) < int(seconds*.8) or len(self.inputs) < int(seconds*3):
            issues.append("仿真意图或 Qt 输入覆盖不足")
        return dict(requests=len(self.seen), gestures=len(self.inputs), issues=issues,
                    acknowledged=sum(r["phase"] == "rejected" for r in self.replies),
                    cancelled=sum(bool(r.get("expired")) for r in self.replies))

    def reset(self):
        self.replies.clear()
        self.seen.clear()
        self.inputs.clear()
        self.pending.clear()
        self.before = None
