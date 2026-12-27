# -*- coding: utf-8 -*-
"""手册的面板回放。两种飞行视图共享一个暂停时刻，操船样例重演定位断流。"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QStackedWidget

from InstructionX_UIKit import components
from InstructionX_UIKit.components import Button, FlightFrame, Reading, VesselFrame

from .page import Playback
from .replay import Replay, ReplayClock, Step


def _flight(base):
    yield Step(0, "初始姿态。切换面板可对照同一组读数和侧滑球位置。", base)
    climb = FlightFrame(dict(base) | {
        "airspeed": {"ias": 136},
        "attitude": {"pitch": 8, "roll": -18},
        "turn": {"turn_indication": -.4, "slip": -.3, "turn_rate": -1.2},
        "heading": {"heading": 72, "selected_heading": 100, "reference": "M"},
        "baro_altitude": dict(base["baro_altitude"]) | {"altitude": 4650},
        "climb": {"vertical_speed": 800, "selected_rate": 1000},
    })
    yield Step(1, "左转爬升。暂停后检查同一时刻的空速、高度和航向。", climb)
    yield Step(2, "仅高度失效。相邻区域继续显示各自的输入。",
               FlightFrame(dict(climb) | {"baro_altitude": Reading(quality="invalid")}))
    yield Step(3, "高度恢复，姿态暂不可用。其余表位不移动。",
               FlightFrame(dict(climb) | {"attitude": Reading(quality="invalid"), "airspeed": {"ias": 142}}))
    yield Step(4, "恢复平飞。零俯仰、零滚转和零升降率均为有效读数。",
               FlightFrame(dict(climb) | {"attitude": {"pitch": 0, "roll": 0},
                                         "climb": {"vertical_speed": 0},
                                         "turn": {"turn_indication": 0, "slip": 0, "turn_rate": 0}}))


def _vessel(base):
    def packet(sequence, cog, sog, hdg=85, stw=7.2):
        def fix(value, key):
            return Reading(value, source="GNSS", channel=key, sequence=sequence, ttl_s=2)
        return VesselFrame(dict(base) | {
            "heading": dict(base["heading"]) | {"heading": hdg, "course_over_ground": fix(cog, "cog")},
            "speed": dict(base["speed"]) | {"speed_through_water": stw, "speed_over_ground": fix(sog, "sog")},
        })
    yield Step(0, "接收定位包 1，航迹为 097° T，对地航速为 8.4 kn。", packet(1, 97, 8.4, 84, 7.1))
    yield Step(1.9, "仅船首向与对水航速更新，定位读数已持续 1.9 秒。", packet(1, 97, 8.4))
    yield Step(2.1, "静默超时。只有航迹与对地航速过期。")
    yield Step(2.5, "收到定位包 3，航迹与对地航速一同恢复。", packet(3, 98, 8.5))
    yield Step(2.7, "迟到的定位包 2 被拒收，仍显示 098° T 和 8.5 kn。", packet(2, 40, 3))


class _PanelReplay(Replay):
    def __init__(self, code, original):
        self.config = original.config()
        # 只用未附加历史序号的原始帧驱动连续输入，断流、迟到包仍由回放单独提供。
        self.simulation_base = original.frame()
        self.steps = tuple((_vessel if code == "B03" else _flight)(self.simulation_base))
        self.clock = ReplayClock()
        self.index = -1


class PanelPlayback(Playback):
    """复用仪表的播放条，手工改值时冻结播放，跳转时重建整个快照。"""

    advanced = Signal()

    def __init__(self, parent, code, name, lesson):
        original = lesson.build()
        replay = _PanelReplay(code, original)
        original.deleteLater()
        super().__init__(parent, code, name, replay=replay)

    def _display(self, name):
        self.stack = QStackedWidget(self)
        self.view = getattr(components, name)(self.stack, clock=self.replay.clock)
        self.stack.addWidget(self.view)
        partner = {"SixPack": components.PrimaryFlightDisplay, "PrimaryFlightDisplay": components.SixPack}
        if name in partner:
            self.stack.addWidget(partner[name](self.stack, clock=self.replay.clock))
        self.views = tuple(self.stack.widget(i) for i in range(self.stack.count()))
        self.stack.setMinimumHeight(490)
        return self.stack

    def _more_actions(self, actions):
        if len(self.views) > 1:
            self.swap = Button("", parent=self)
            self.swap.clicked.connect(self._swap)
            actions.append(self.swap)
            self._switch_text()

    def _switch_text(self):
        other = self.views[1 - self.stack.currentIndex()]
        self.swap.setText("切至" + ("六联表" if isinstance(other, components.SixPack) else "主飞行显示"))

    def _swap(self):
        current = self.stack.currentWidget()
        other = self.views[1 - self.stack.currentIndex()]
        other.set_focus_instrument(current.focused_instrument())
        self.stack.setCurrentWidget(other)
        self._switch_text()

    def _reduce(self, reduced):
        for view in self.views:
            view.set_reduced_motion(reduced)

    def _reset(self):
        for view in self.views:
            view.reset_stream()
        self.view.set_config(**self.replay.config)

    def _deliver(self, step):
        for view in self.views:
            if step.packet is None:
                view.refresh_data()
            else:
                view.set_frame(step.packet)

    def _send_live(self, packet):
        for view in self.views:
            view.set_frame(packet)

    def edit(self, frame):
        self._stop_live()
        self._timer.stop()
        self._playing = False
        for view in self.views:
            view.set_frame(frame)
        if self.replay.index >= 0:
            self._sync()
        else:
            self.advanced.emit()
        self.caption.setText("已暂停并使用手工输入。拖动进度条或回到起点可恢复样本。")

    def _sync(self):
        super()._sync()
        self.advanced.emit()
