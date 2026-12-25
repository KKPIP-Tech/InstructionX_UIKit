# -*- coding: utf-8 -*-
"""医疗数据来源与可选的本地预览。"""

from pathlib import Path

from ..manual.examples.medical import medical_sources
from .common import Card, make_page


def source_panel(parent):
    """从项目根目录查找本地记录，不依赖启动 Demo 的工作目录。"""
    return medical_sources(parent, root=Path(__file__).resolve().parents[2])


def create_sources_page():
    card = Card()
    card.layout().addWidget(source_panel(card))
    return make_page(
        "PTB-XL 十二导联心电数据",
        "这份公开心电记录由 PhysioNet 发布。头文件描述导联、采样率和增益，信号文件保存对应的采样值。",
        [card],
    )


def page(key):
    """共享手册框架。Kit 只显示宿主装入的数据。"""
    def create():
        from ..manual.examples import lessons
        from ..manual.catalog import topics
        from InstructionX_UIKit.theme import T

        lesson = lessons()[key]
        card = Card()
        view = lesson.build(parent=card, root=Path(__file__).resolve().parents[2])
        view.setMinimumHeight(T("space.16") * 7)
        card.layout().addWidget(view)
        return make_page(topics()[key].label, lesson.action, [card])

    return create
