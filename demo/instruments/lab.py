# -*- coding: utf-8 -*-
"""单表试用台。真实数据、故障注入、复位和意图响应只存在于示例一侧。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QLabel, QWidget

from InstructionX_UIKit.components import Button, ComboBox, DoubleSpinBox, Reading
from InstructionX_UIKit.theme import T

from ..pages.common import Section, flow_row, hint_label, make_page


class Lab:
    """用可复制脚本构造同一实例，允许编辑单个外部通道。"""

    def __init__(self, lesson, code, name, title, *, deferred=False):
        panel = Section("交互示例", description=lesson.action)
        self.playback = None
        if code in ("B01", "B02", "B03"):
            from .panel_replay import PanelPlayback
            self.playback = PanelPlayback(panel, code, name, lesson)
            self.view = view = self.playback.view
            panel.layout().addWidget(self.playback)
        else:
            view = lesson.build()
            if code in ("C01", "C09", "A23", "A24", "A25", "A26", "A27", "R20"):
                original = view
                view = type(original)(panel)
                view.resize(original.size())
                view.set_config(**original.config())
                if hasattr(view, "set_frame"):
                    view.set_frame(original.frame())
                else:
                    view.set_data(original.data())
                original.deleteLater()
            self.view = view
            view.setParent(panel)
            view.setMinimumHeight(max(228, min(view.height(), 540)))
            panel.layout().addWidget(view)
        self.code = code
        self.initial_config = dict(view.config())
        self.getter, self.setter = self._ports()
        self.initial = self.getter()
        if self.playback:
            self.live = self.playback.live
        else:
            from .live import LiveBar
            self.live = LiveBar.create(panel, view, code, self.initial, self.setter)
            if self.live:
                panel.layout().insertWidget(panel.layout().indexOf(view), self.live)
        from .scenarios import alternatives
        self.scenarios = alternatives(code, self.initial)
        if self.scenarios:
            self.choices = ComboBox(["基础样本", *(title for title, _ in self.scenarios)], parent=panel)
            self.choices.setAccessibleName("选择模拟场景")
            self.choices.currentIndexChanged.connect(self._scene)
            panel.layout().addWidget(self.choices)
        self._keys = ("traffic",) if self.code == "R06" else tuple(view._fields)
        self.fields = ComboBox([view._name(k) for k in self._keys], parent=panel)
        self.fields.setAccessibleName("选择输入通道")
        self.number = DoubleSpinBox(-1e9, 1e9, decimals=2, parent=panel)
        self.number.setAccessibleName("通道数值")
        self.number.setMinimumWidth(130)
        self.state = ComboBox(["有效", "缺测", "可疑", "过期", "无效"], parent=panel)
        self.state.setAccessibleName("模拟输入状态")
        reset = Button("恢复示例", parent=panel)
        reset.clicked.connect(self.restore)
        clear = Button("清空", variant="text", parent=panel)
        clear.clicked.connect(self.clear)
        self.controls = flow_row(self.fields, self.number, self.state, reset, clear)
        panel.layout().addWidget(self.controls)
        self._note = lesson.note
        self.result = hint_label(self._note)
        self.result.setWordWrap(True)
        panel.layout().addWidget(self.result)
        self.host = None
        if code == "C01":
            from .transactions import TargetHost
            self.host = TargetHost(self, panel)
        elif code == "B13":
            from PySide6.QtCore import QTimer
            self._response = view.findChild(QTimer, "vehicleReply")
            self._response.timeout.connect(self._received_vehicle)
            self._vehicle_sample = self.initial
            self._resume_vehicle = False
            view.vehicle_selected.connect(self._waiting_vehicle)
        elif code == "M24":
            view.unit_selected.connect(self._device)
        elif code == "M23":
            view.shaft_selected.connect(self._device)
        elif code == "M31":
            view.space_selected.connect(self._device)
        elif code == "M43":
            view.message_opened.connect(self._opened)
        elif code == "B07":
            from .transactions import RouteHost
            self.host = RouteHost(self, panel)
        elif code == "C05":
            from .timeline import ClockHost
            self.host = ClockHost(self)
        elif code == "C07":
            from InstructionX_UIKit.components import LineEdit
            self.search_event = LineEdit(parent=panel)
            self.search_event.setPlaceholderText("输入事件编号、设备或历史，按回车定位下一条")
            self.search_event.setAccessibleName("查找仪表事件")
            self.search_event.returnPressed.connect(self._find_event)
            panel.layout().addWidget(self.search_event)
            view.seek_requested.connect(self._locate_event)
        elif code == "C09":
            from .timeline import TimelineHost
            self.host = TimelineHost(self)
        elif code == "A23":
            from .transactions import IntentHost
            self.host = IntentHost(self, panel, view.swap_requested)
        elif code == "A24":
            from .transactions import IntentHost
            self.host = IntentHost(self, panel, view.tune_requested)
        elif code == "A25":
            from .transactions import IntentHost
            self.host = IntentHost(self, panel, view.monitor_requested)
        elif code == "A26":
            from .transactions import IntentHost
            self.host = IntentHost(self, panel, view.code_requested)
        elif code == "R20":
            from .transactions import RadarHost
            self.host = RadarHost(self,panel)
        elif code == "A27":
            from .transactions import IntentHost
            self.host = IntentHost(self, panel, view.target_requested)
        self.fields.currentIndexChanged.connect(self._load)
        self.number.valueChanged.connect(self._apply)
        self.state.currentIndexChanged.connect(self._apply)
        self._states = ("valid", "missing", "suspect", "stale", "invalid")
        if self.playback:
            self.playback.advanced.connect(self._load)
        if self.live:
            self.live.watch_editor(self.number)
            self.live.sampled.connect(self._load)
            self.live.started.connect(self._on_simulation)
        self._load()
        from .overlays import sections_for
        sections = sections_for(lesson.build.__name__, deferred=deferred)
        self.page = make_page(name + " " + title, lesson.summary, [panel, *sections])
        self.page.instrument_lab = self

    def _on_simulation(self):
        if self.code == "M23":
            self.view.set_config(limits=self.initial_config["limits"])
        if self.code in ("R21", "R22", "R23") and self.view.is_frozen() and self.live.seconds == 0:
            self.view.set_frozen(False)
        if self.scenarios:
            with QSignalBlocker(self.choices):
                self.choices.setCurrentIndex(0)
        if self.result.text() != self._note:
            self.result.setText(self._note)

    def _take_control(self):
        if self.playback:
            self.playback._stop_live()
        elif self.live:
            self.live.release()

    def _find_event(self):
        ids = self.view.find_events(self.search_event.text())
        if not ids:
            self.result.setText("未找到匹配事件。")
            return
        key = self.view.selected_id()
        i = (ids.index(key)+1)%len(ids) if key in ids else 0
        self.view.set_selected_id(ids[i])
        self.result.setText(f"匹配事件 {i+1} / {len(ids)}    {ids[i]}")

    def _locate_event(self, key):
        from datetime import timezone
        rows = self.view.data()["events"]
        if isinstance(rows, Reading):
            rows = rows.value
        event = next(r for r in rows if r["id"] == key)
        stamp = event["source_at"].astimezone(timezone.utc)
        self.result.setText(f"本页回放定位到 {key} 的源时刻 {stamp.isoformat(timespec='milliseconds')}。")

    def _opened(self, index):
        sample = dict(self.getter() or {})
        raw = sample.get("messages", ())
        messages = list(raw.value if isinstance(raw, Reading) else raw)
        if 0 <= index < len(messages):
            messages[index] = dict(messages[index], read=True)
            value = replace(raw, value=messages) if isinstance(raw, Reading) else messages
            self.setter(sample | {"messages": value})
            self.result.setText("仅在本页副本中标为已读，未对外发送告警确认。")

    def _waiting_vehicle(self, key):
        if self.live.isEnabled():
            self._resume_vehicle = self.live.running
        self.live.pause()
        self.live.setEnabled(False)
        self.choices.setEnabled(False)
        self.state.setEnabled(False)
        self.result.setText(f"已选择 {key}，等待模拟遥测回传。")

    def _received_vehicle(self):
        self.choices.setEnabled(True)
        self.state.setEnabled(True)
        if self.getter() is not None:
            self._vehicle_sample = self.getter()
            self.live.replace_sample(self.code, self._vehicle_sample, run=self._resume_vehicle)
            self._resume_vehicle = False
            from .scenarios import alternatives
            self.scenarios = alternatives(self.code, self._vehicle_sample)
            with QSignalBlocker(self.choices):
                self.choices.setCurrentIndex(0)
            self._load()
            self.result.setText("已收到 "+self.view.selected_vehicle()+" 的模拟遥测。")

    def _device(self, key):
        field = self.view._device_key
        index = next((i for i, (_, changes) in enumerate(self.scenarios, 1)
                      if changes.get(field) == key), 0)
        if self.choices.currentIndex() == index:
            self._scene(index)
        else:
            self.choices.setCurrentIndex(index)

    def _scene(self, index):
        self._take_control()
        if self.code == "B13" and not index:
            self.setter(self._vehicle_sample)
            self._load()
            self.result.setText("已恢复当前载具的遥测。")
            return
        if not index:
            self.restore()
            return
        title, changes = self.scenarios[index - 1]
        if self.code == "M23":
            self.view.set_config(limits=(-20, 30) if changes.get("shaft_id") == "S2" else (-100, 100))
        initial = self._vehicle_sample if self.code == "B13" else self.initial
        self.setter(dict(initial) | changes)
        if self.host:
            self.host.refresh()
        self._load()
        self.result.setText("已载入" + title + "。可继续逐项调整通道。")

    def _ports(self):
        if self.playback:
            return self.view.frame, self.playback.edit
        if self.code == "R06":
            return (lambda: self.view.targets().get("TCAS")), self.view.set_targets
        for key in ("frame", "data", "echo_frame", "view_state", "targets"):
            if hasattr(self.view, "set_" + key):
                return getattr(self.view, key), getattr(self.view, "set_" + key)
        raise TypeError(self.code)

    def _entry(self):
        key = self._keys[self.fields.currentIndex()]
        return key, (self.getter() or {}).get(key)

    def _load(self):
        key, item = self._entry()
        value = item.value if isinstance(item, Reading) else item
        with QSignalBlocker(self.number), QSignalBlocker(self.state):
            self.state.setCurrentIndex(self._states.index(self.view.quality(key)))
            if value is None and self.initial is not None:
                value = self.initial.get(key)
                value = value.value if isinstance(value, Reading) else value
            numeric = type(value) in (int, float)
            self.number.setVisible(numeric)
            self.number.setSingleStep(1 if type(value) is int else .1)
            self.number.setDecimals(0 if type(value) is int else 2)
            if numeric:
                self.number.setValue(value)
                self.number.setAccessibleName(self.view._name(key) + " " + self.view._unit(key))

    def _apply(self):
        self._take_control()
        key, item = self._entry()
        if item is None and self.initial is not None:
            initial = self._vehicle_sample if self.code == "B13" else self.initial
            item = initial.get(key)
        value = item.value if isinstance(item, Reading) else item
        if type(value) in (int, float):
            value = type(value)(self.number.value())
        quality = self._states[self.state.currentIndex()]
        sample = dict(self.getter() or {})
        if self.code == "R06":
            sample.setdefault("source", "TCAS")
        if quality == "missing":
            sample.pop(key, None)
        elif isinstance(item, Reading):
            sample[key] = replace(item, value=value, quality=quality)
        else:
            sample[key] = Reading(value, quality=quality)
        if self.code == "C01":
            sample.pop("request_id", None)
            if key != "state":
                sample["state"] = "active"
            if key == "draft" and quality == "valid" and value is not None:
                self.view.edit(value)
        self.setter(sample)
        if self.host:
            self.host.refresh()
        self.result.setText(self.view._summary() if self.code == "R06" else self.view._describe(key))
        self._load()

    def restore(self):
        self._take_control()
        if self.scenarios:
            with QSignalBlocker(self.choices):
                self.choices.setCurrentIndex(0)
        if self.playback:
            self.playback.seek(0)
        else:
            self.view.reset_stream()
            self.view.set_config(**self.initial_config)
            self.setter(self.initial)
            if self.code == "B13":
                self._response.stop()
                self._resume_vehicle = False
                self._received_vehicle()
        if self.host:
            self.host.reset()
        self._load()
        self.result.setText("已恢复本页的示例输入和显示选项。")

    def clear(self):
        self._take_control()
        if self.code == "B13":
            self._response.stop()
            self._resume_vehicle = False
            if self.view.selected_vehicle() != self._vehicle_sample["vehicle"]:
                # 回传前清空时取消未完成的切换，避免继续向新编号投递旧载具。
                self.view.reset_stream()
            self.live.setEnabled(True)
            self.choices.setEnabled(True)
            self.state.setEnabled(True)
        self.setter(None)
        if self.host:
            self.host.reset()
        self._load()
        self.result.setText("已清空外部输入。选择恢复示例可重新接入。")
