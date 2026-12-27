# -*- coding: utf-8 -*-
"""仪表试用页。场景、播放、跳转和业务事件均由 Demo 驱动。"""

from PySide6.QtCore import QSignalBlocker, QTimer
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from InstructionX_UIKit import components
from InstructionX_UIKit._viewport_activity import ViewportActivity
from InstructionX_UIKit.components import Button, Slider
from InstructionX_UIKit.theme import T, set_property

from ..manual.examples import lessons
from ..pages.common import Section, flow_row, hint_label, make_page
from .replay import Replay, SCENARIOS
from .overlays import sections_for


class Playback(QWidget):
    """实时模拟、检查点回放与手动量测互斥。"""

    def __init__(self, parent, code, name, *, replay=None):
        super().__init__(parent)
        self.replay = Replay(code) if replay is None else replay
        self.live = None
        self._playing = False
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._tick)
        self._activity = ViewportActivity(self)
        set_property(self, "role", "plain")
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(T("layout.gutter"))
        display = self._display(name)
        if code == "M04":
            self.replay.config["rudder_ids"] = ("R1", "R2")
            self.view.rudder_changed.connect(self._rudder)
        display.setMinimumHeight(max(display.minimumHeight(), 344 if code.startswith("R") else 292))
        body.addWidget(display)
        self.play = Button("播放", variant="primary", parent=self)
        self.play.clicked.connect(self._toggle)
        self.back = Button("上一步", parent=self)
        self.back.clicked.connect(self._back)
        self.forward = Button("下一步", parent=self)
        self.forward.clicked.connect(self._next)
        start = Button("回到起点", variant="text", parent=self)
        start.clicked.connect(self._start)
        self.time = QLabel(self)
        actions = [self.play, self.back, self.forward, start]
        self._more_actions(actions)
        self.scan = None
        if code in ("R01", "R02"):
            self.scan = Button("密集回波", parent=self)
            self.scan.clicked.connect(self._scan)
            actions.insert(0, self.scan)
        body.addWidget(flow_row(*actions, self.time))
        self.track = Slider(maximum=len(self.replay.steps) - 1, parent=self)
        self.track.setAccessibleName("回放检查点")
        self.track.valueChanged.connect(self.seek)
        body.addWidget(self.track)
        self.caption = hint_label("")
        self.caption.setWordWrap(True)
        self.caption.setMinimumHeight(44)
        body.addWidget(self.caption)
        self.seek(0)
        if self.scan:
            self._scan()
        self._add_live(code, display, body)

    def _add_live(self, code, display, body):
        from .live import LiveBar
        base = self.view.echo_frame() if self.scan else getattr(
            self.replay, "simulation_base", self.replay.steps[0].packet)
        if base.meta.sequence is not None:
            base = type(base)(dict(base))
        self.live = LiveBar.create(self, display, code, base, self._send_live)
        if self.live:
            self.live.started.connect(self._begin_live)
            body.insertWidget(0, self.live)
            if self.scan:
                from .sweep import Sweep
                self.sweep = Sweep(self.view)

    def _begin_live(self):
        self._timer.stop()
        self._playing = False
        self.replay.clock.set_time(0.)
        self.replay.index = -1
        # 连续扫描和量测不依赖回放序号。保留首次计时前已选的切片、朝向及游标。
        if not self.scan or self.live.seconds == 0:
            self._reset()
        self._reduce(True)
        self.play.setText("播放样本")
        self.back.setEnabled(False)
        self.forward.setEnabled(True)
        with QSignalBlocker(self.track):
            self.track.setValue(0)
        self.track.setEnabled(True)
        self.time.setText("逐帧检查")
        self.caption.setText("当前为连续模拟。选择「播放样本」或拖动进度条可检查预设场景。")

    def _send_live(self, packet):
        if self.scan:
            if isinstance(self.view, components.WeatherRadar):
                self.view.set_slice("horizontal", packet[0])
                self.view.set_slice("vertical", packet[1])
            else:
                self.view.set_echo_frame(packet)
            self.sweep.advance(self.live.seconds)
        else:
            self.view.set_data(packet)

    def _stop_live(self):
        if self.live and not self.live.manual:
            self.live.release()
            self._reduce(False)
            if self.scan:
                self.sweep.hide()

    def _display(self, name):
        self.view = getattr(components, name)(self, clock=self.replay.clock)
        return self.view

    def _more_actions(self, actions):
        pass

    def _scan(self):
        from .scans import weather, marine
        self._stop_live()
        self._playing = False
        self._timer.stop()
        self._reset()
        marine_view = isinstance(self.view, components.MarineRadar)
        self.view.set_echo_frame(marine() if marine_view else weather())
        if marine_view:
            self.view.set_cursor(42, 3.6)
        self.replay.index = -1
        self.play.setText("播放样本")
        self.back.setEnabled(False)
        self.forward.setEnabled(True)
        self.track.setEnabled(False)
        self.time.setText("手动量测")
        self.caption.setText("点击画面量测。选择「播放样本」查看原始低分辨率回放，或用「下一步」逐帧检查。")

    def _rudder(self, key):
        self.seek(next(i for i, step in enumerate(self.replay.steps)
                       if step.packet and step.packet.get("rudder_id") == key))

    def _reset(self):
        self.view.reset_stream()
        self.view.set_config(**self.replay.config)
        if self.view.__class__ is components.WeatherRadar:
            self.view.set_slice("vertical", {
                "scan_id": "V1", "range": 80, "sector": [-15, 18],
                "intensity": [[0, 0, 0, 1], [0, 2, 0, 0], [1, 1, 0, 0]],
                "valid": [[True] * 4 for _ in range(3)],
                "tilt": 1.5, "gain": "AUTO", "mode": "WX",
            })

    def _deliver(self, step):
        if step.reconnect:
            meta = step.packet.meta
            self.view.activate_session(meta.source, meta.session, meta.channel)
        if step.packet is None:
            self.view.refresh_data()
        elif isinstance(self.view, components.WeatherRadar):
            self.view.set_slice("horizontal", step.packet)
        elif hasattr(self.view, "set_echo_frame"):
            self.view.set_echo_frame(step.packet)
        else:
            self.view.set_data(step.packet)
        if step.probe:
            self.view.set_cursor(*step.probe)
        if step.key:
            self.view.set_orientation({"H": "heading", "N": "north"}[step.key])

    def _sync(self):
        index = self.replay.index
        step = self.replay.steps[index]
        with QSignalBlocker(self.track):
            self.track.setValue(index)
        self.back.setEnabled(index > 0)
        self.forward.setEnabled(index < self.track.maximum())
        self.play.setText("暂停样本" if self._playing else "播放样本")
        self.track.setEnabled(True)
        self.time.setText(f"{index + 1} / {len(self.replay.steps)}    {step.seconds:g} s")
        self.caption.setText(step.expected)

    def seek(self, index):
        self._stop_live()
        self._playing = False
        self._timer.stop()
        self._reduce(True)
        try:
            self.replay.seek(index, self._reset, self._deliver)
        finally:
            self._reduce(False)
        self._sync()

    def _reduce(self, reduced):
        if hasattr(self.view, "set_reduced_motion"):
            self.view.set_reduced_motion(reduced)

    def _start(self):
        self.seek(0)

    def _back(self):
        self.seek(self.replay.index - 1)

    def _next(self):
        self._stop_live()
        if self.replay.index < 0:
            self.seek(0)
            return
        self._playing = False
        self._timer.stop()
        self.replay.advance(self._deliver)
        self._sync()

    def _toggle(self):
        self._stop_live()
        if self.replay.index in (-1, self.track.maximum()):
            self.seek(0)
        self._playing = not self._playing
        self._sync()
        self._restore()

    def _tick(self):
        if self._playing and self.isVisible() and not self.window().isMinimized():
            self.replay.advance(self._deliver)
            self._playing = self.replay.index < self.track.maximum()
            self._sync()
            self._restore()

    def _suspend(self):
        self._timer.stop()

    def _restore(self):
        self._timer.stop()
        if self._playing and self.isVisible() and not self.window().isMinimized():
            following = self.replay.steps[self.replay.index + 1]
            self._timer.start(round((following.seconds - self.replay.clock()) * 1000))

    def showEvent(self, event):
        super().showEvent(event)
        if self._activity.attach():
            self._restore()

    def hideEvent(self, event):
        self._activity.detach()
        self._suspend()
        super().hideEvent(event)


def create_page(code, key, name, title, *, deferred=False):
    lesson = lessons()[key]
    if code not in SCENARIOS:
        from .lab import Lab
        return Lab(lesson, code, name, title, deferred=deferred).page
    panel = Section("交互示例", description=lesson.action)
    panel.layout().addWidget(Playback(panel, code, name))
    return make_page(name + " " + title, lesson.summary, [panel, *sections_for(key, deferred=deferred)])
