# -*- coding: utf-8 -*-
"""单列阅读中的封面、插图说明、显示偏好与本地收藏。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea, QWidget

from InstructionX_UIKit.components import SegmentedControl
from InstructionX_UIKit.layouts import SingleColumn
from InstructionX_UIKit.theme import T, set_font

from ...manual.primitives import label
from .common import row
from .landscape import Landscape


class Journal(SingleColumn):
    def __init__(self):
        cover = Landscape("primary", 0)
        cover.setFixedHeight(T("space.16") * 3)
        cover.setAccessibleName("日出时的松林与山谷")
        tools = QWidget()
        line = row()
        tools.setLayout(line)
        self.caption = label(tools, "图 1   山谷的清晨", "md", role="secondary")
        line.addWidget(self.caption)
        line.addStretch(1)
        self.font_size = SegmentedControl(["标准", "大字"], parent=tools)
        self.font_size.setAccessibleName("正文大小")
        line.addWidget(self.font_size)
        self.paragraphs = [
            label(None, text, "title.sm", wrap=True) for text in (
                "五点四十分，我们从山脚的小站出发。林间还没有风，脚下的松针吸走了大半的脚步声。"
                "直到走过第二道弯，远处的山峰才从雾里露出一角。",
                "我把相机架在一块平石上。等太阳升起时，最先亮起来的并不是山顶，而是坡下那条细细的溪流。"
                "同伴收起地图，沿着光走了过去。",
            )
        ]
        super().__init__(
            kicker="自然笔记    /    第 07 期", title="在第一束光落下之前",
            subtitle="林澄    ·    徒步手记    ·    约 1 分钟", cover_key=cover,
            paragraphs=[tools, *self.paragraphs],
            quote="回程的时候再看，同一条路已经换了颜色。",
            actions=[("收藏手记", "primary"), ("回到开头", "text")],
        )
        self.font_size.currentChanged.connect(self._font)
        save, top = self.action_buttons
        save.setCheckable(True)
        save.toggled.connect(self._save)
        top.clicked.connect(self._top)

    def _save(self, saved):
        button = self.action_buttons[0]
        button.set_variant("default" if saved else "primary")
        button.setText("已收藏" if saved else "收藏手记")

    def _font(self, index):
        for line in self.paragraphs:
            set_font(line, "title.lg" if index else "title.sm")
            line.reflow()

    def _top(self):
        self.findChild(QScrollArea).verticalScrollBar().setValue(0)
        self.font_size.setFocus(Qt.OtherFocusReason)
