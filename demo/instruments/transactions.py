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
