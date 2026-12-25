# -*- coding: utf-8 -*-
"""医疗数据来源页。仅在用户操作后转到发布方的下载目录。"""

from ..manual.examples.medical import medical_sources
from .common import Card, make_page


def create_sources_page():
    card = Card()
    card.layout().addWidget(medical_sources(card))
    return make_page(
        "PTB-XL 十二导联心电数据",
        "这份公开心电记录由 PhysioNet 发布。头文件描述导联、采样率和增益，信号文件保存对应的采样值。",
        [card],
    )
