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
        elif self.lab.code == "A26":
            payload.update(code=values[0])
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
