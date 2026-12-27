# -*- coding: utf-8 -*-
"""交替图文教程。三段操作依次演示选景、阅读进度和发布确认。"""

from PySide6.QtCore import Qt

from InstructionX_UIKit.components import CircleProgress, HoldToButton, Slider
from InstructionX_UIKit.layouts import MediaLeftRight
from InstructionX_UIKit.theme import T

from ...manual.primitives import label
from .common import Panel, row
from .landscape import Landscape


class Studio(MediaLeftRight):
    def __init__(self):
        self.cover = Landscape("success", 1)
        self.cover.setFixedHeight(T("space.16") * 2 + T("space.8"))
        self.cover.setAccessibleName("封面插图")
        progress = Panel()
        tools = row()
        self.ring = CircleProgress(value=65, width=T("space.16") + T("space.5"),
                                   stroke=T("space.2"), parent=progress)
        tools.addWidget(self.ring)
        self.count = label(progress, "", "title.sm", "medium", wrap=True)
        tools.addWidget(self.count, 1)
        progress.body.addLayout(tools)
        self.amount = Slider(minimum=0, maximum=20, value=13, parent=progress)
        self.amount.setAccessibleName("已整理的照片数量")
        progress.body.addWidget(self.amount)
        publish = Panel()
        publish.setMinimumHeight(T("space.16") * 2 + T("space.8"))
        publish.body.addStretch(1)
        self.action = HoldToButton(
            "按住发布", color="success", duration=1200, done_text="已确认",
            holding_text="正在确认 · {percent}%", parent=publish,
        )
        publish.body.addWidget(self.action, 0, Qt.AlignHCenter)
        self.status = label(publish, "本地预览，不会对外发送", "md", role="secondary", wrap=True)
        self.status.setAlignment(Qt.AlignCenter)
        publish.body.addWidget(self.status)
        publish.body.addStretch(1)
        super().__init__(
            sections=[
                ("01   挑选相册封面", "为这次旅行选一个开场。试着在湖畔、山谷与夜色之间切换。", self.cover),
                ("02   整理照片", "拖动滑块改变已整理的张数，进度环会根据总数同步更新。", progress),
                ("03   确认发布", "保持按压 1.2 秒完成演练。提前松手会取消本次操作。", publish),
            ],
            link_text="操作",
        )
        self._scene = 0
        for button, text, callback in zip(
            self.link_buttons, ("换一张封面", "整理全部", "重置确认"),
            (self._next, self._finish, self._reset),
        ):
            button.setText(text)
            button.clicked.connect(callback)
        self.amount.valueChanged.connect(self._progress)
        self.action.confirmed.connect(self._published)
        self._progress(self.amount.value())

    def _next(self):
        scenes = (("success", 1), ("warning", 2), ("primary", 8))
        self._scene = (self._scene + 1) % len(scenes)
        self.cover.style_key, self.cover.variant = scenes[self._scene]
        self.cover.update()
        self._reset()

    def _progress(self, value):
        self.ring.set_value(value * 5)
        self.ring.set_status("success" if value == 20 else "normal")
        self.count.setText(f"{value} / 20 张")
        self._reset()

    def _finish(self):
        self.amount.setValue(20)

    def _published(self):
        self.status.setText(f"演练完成，已选 {self.amount.value()} 张照片")

    def _reset(self):
        self.action.reset()
        self.status.setText("本地预览，不会对外发送")
