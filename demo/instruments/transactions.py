# -*- coding: utf-8 -*-
"""模拟外部审批和迟到回执，仅供本地交互。"""

from PySide6.QtCore import QObject

from InstructionX_UIKit.components import Button

from ..pages.common import flow_row


class TargetHost(QObject):
    """只响应手动选择的结果，不定时重发，不改变实测通道。"""

    def __init__(self, lab, parent):
        super().__init__(parent)
        self.lab = lab
        self.current = None
        self.previous = None
        self.buttons = {}
        for key, text in (("accepted", "接收"), ("applied", "生效"), ("rejected", "拒绝"),
                          ("timeout", "超时"), ("late", "送达旧回执")):
            button = self.buttons[key] = Button(text, parent=parent)
            button.setProperty("result", key)
            button.clicked.connect(self._respond)
        parent.layout().addWidget(flow_row(*self.buttons.values()))
        lab.view.target_requested.connect(self._submit)
        self.reset()

    def reset(self):
        self.current = self.previous = None
        self.refresh()

    def refresh(self):
        for key, button in self.buttons.items():
            button.setEnabled(bool(self.previous if key == "late" else self.lab.view.request_id()))

    def _submit(self, value, request_id):
        self.current = value, request_id
        self.lab.result.setText(f"离线宿主收到目标 {value:g}，请求编号 {request_id}。请选择模拟回执。")
        self.refresh()

    def _respond(self):
        key = self.sender().property("result")
        late = key == "late"
        value, request = self.previous if late else self.current
        state = "applied" if late else key
        view = self.lab.view
        payload = dict(view.data())
        payload.update(state=state, request_id=request)
        if state == "applied":
            payload.update(active=value, revision=payload.get("revision", 0)+1)
        if state == "rejected":
            payload["reason"] = "模拟权限不足"
        view.set_data(payload)
        if not late and state != "accepted":
            self.previous = self.current
            self.current = None
        self.refresh()
        self.lab._load()
        self.lab.result.setText("旧回执已忽略，当前请求不变。" if late else view.accessibleDescription())


class IntentHost(QObject):
    """演示主机决定是否接收、生效或拒绝，所有操作均留在页面内。"""

    def __init__(self, lab, parent, signal):
        super().__init__(parent)
        self.lab = lab
        self.buttons = {}
        self.request = None
        self.arguments = ()
        for state, text in (("accepted", "接收"), ("applied", "生效"), ("rejected", "拒绝"),
                            ("timeout", "超时")):
            button = self.buttons[state] = Button(text, parent=parent)
            button.setProperty("result", state)
            button.clicked.connect(self._answer)
        parent.layout().addWidget(flow_row(*self.buttons.values()))
        signal.connect(self._receive)
        self.reset()

    def _receive(self, *values):
        self.request = self.lab.view.request_id()
        self.arguments = values
        self.lab.result.setText("模拟主机收到 " + " · ".join(map(str, values)) + "，请选择回执。")
        self.refresh()

    def _answer(self):
        state = self.sender().property("result")
        view = self.lab.view
        values = self.arguments
        payload = dict(self.lab.getter())
        if self.lab.code == "A23":
            payload.update(active=values[1], standby=payload["active"])
        elif self.lab.code == "A24":
            payload.update(active=values[1], standby=payload["active"], ident=None, status="TUNED")
        elif self.lab.code == "A25":
            from dataclasses import replace
            from InstructionX_UIKit.components import Reading
            item = payload.get("monitors")
            current = list(item.value if isinstance(item, Reading) else item)
            if values[1]:
                current.append(values[0])
            else:
                current.remove(values[0])
            payload["monitors"] = replace(item, value=current) if isinstance(item, Reading) else current
        elif self.lab.code == "A26":
            payload.update(code=values[0])
        elif self.lab.code == "R20":
            from dataclasses import replace
            from InstructionX_UIKit.components import Reading
            for key, value in ((values[0],values[1]),("revision",values[2]+1)):
                item = payload.get(key)
                payload[key] = replace(item,value=value) if isinstance(item,Reading) else value
        elif self.lab.code == "A27":
            payload[values[0]] = values[1]
        valid = view.resolve_request(self.request, state, payload if state == "applied" else None)
        self.lab.result.setText(view._status() if valid else "该回执不再匹配当前状态。")
        self.lab._load()
        self.refresh()

    def refresh(self):
        active = bool(self.request and self.request == self.lab.view.request_id())
        for key, button in self.buttons.items():
            button.setEnabled(active and (key != "accepted" or self.lab.view.edit_state() != "accepted"))

    def reset(self):
        self.request = None
        self.arguments = ()
        self.refresh()


class RadarHost(IntentHost):
    """权限和设备类型仅由 Demo 切换，参数回读走同一个模拟回执入口。"""

    def __init__(self,lab,parent):
        from InstructionX_UIKit.components import CheckBox,ComboBox
        self.allow = CheckBox("允许模拟编辑",parent=parent)
        self.profile = ComboBox(["船用雷达","机载雷达"],parent=parent)
        self.profile.setAccessibleName("雷达类型")
        parent.layout().addWidget(flow_row(self.allow,self.profile))
        super().__init__(lab,parent,lab.view.setting_requested)
        self.allow.toggled.connect(self._options)
        self.profile.currentIndexChanged.connect(self._options)

    def reset(self):
        from PySide6.QtCore import QSignalBlocker
        with QSignalBlocker(self.allow),QSignalBlocker(self.profile):
            self.allow.setChecked(self.lab.view.config()["editable"])
            self.profile.setCurrentIndex(int(self.lab.view.config()["profile"]=="airborne"))
        super().reset()

    def _options(self):
        view = self.lab.view
        profile = ("marine","airborne")[self.profile.currentIndex()]
        if view.config()["profile"]!=profile:
            view.reset_stream()
            view.set_config(profile=profile)
            if profile=="airborne":
                view.set_data(dict(device="WX-1",mode="SIM",range=40,gain="AUTO",tilt=1.5,revision=12))
            else:
                view.set_data(self.lab.initial)
        view.set_config(editable=self.allow.isChecked())
        self.lab._load()
        self.refresh()


class RouteHost(QObject):
    """本页模拟机对草稿做示例校验，并独立决定何时替换航路快照。"""

    def __init__(self, lab, panel):
        super().__init__(panel)
        self.lab = lab
        self.request = None
        self.buttons = {}
        for key, title in (("accepted", "模拟校验"), ("applied", "模拟生效"), ("rejected", "模拟拒绝")):
            button = self.buttons[key] = Button(title, parent=panel)
            button.setProperty("result", key)
            button.clicked.connect(self._respond)
        panel.layout().addWidget(flow_row(*self.buttons.values()))
        lab.view.draft_submitted.connect(self._receive)
        self.refresh()

    def _receive(self, key, text, revision):
        view = self.lab.view
        self.request = view.request_id(), key, view.selected_field(), text, revision
        self.lab.result.setText(f"模拟器收到行 {key} 的草稿 {text}，等待校验版本 {revision}。")
        self.refresh()

    def refresh(self):
        view = self.lab.view
        active = bool(self.request and view.request_id() == self.request[0])
        for key, button in self.buttons.items():
            enabled = key == "rejected" or (key == "applied") == (view.edit_state() == "accepted")
            button.setEnabled(active and enabled)

    def reset(self):
        self.request = None
        self.refresh()

    def _respond(self):
        if not self.request:
            return
        from dataclasses import replace
        from InstructionX_UIKit.components import PanelFrame, Reading

        token, key, column, text, revision = self.request
        state = self.sender().property("result")
        view = self.lab.view
        view.refresh_data()
        if token != view.request_id():
            self.refresh()
            return
        reason = ""
        payload = None
        if state == "accepted" and (not text.strip() or len(text) > 25):
            state = "rejected"
            reason = "示例要求输入 1 至 25 个有效字符"
        if state == "applied":
            current = view.frame()
            def revised(field, value):
                old = current.get(field)
                return replace(old, value=value) if isinstance(old, Reading) else value
            rows = [dict(row, **{column: text}) if row["key"] == key else row
                    for row in view._value("rows", trusted=True)]
            payload = PanelFrame(dict(current, rows=revised("rows", rows), revision=revised("revision", revision+1),
                                      status=revised("status", "已生效"), scratch=revised("scratch", "")),
                                 meta=current.meta)
        if view.resolve_request(token, state, payload, reason=reason):
            self.lab.result.setText("本页模拟器 · "+view._status())
            self.lab._load()
        self.refresh()
