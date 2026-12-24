# -*- coding: utf-8 -*-
"""单帧像素和外部数据注入测试先显式暂停 Demo，实时演示另行验收。"""

from demo.instruments.catalog import _create
from demo.instruments.live import LiveBar


def paused_page(code):
    """保持页面初始数据，让测试成为唯一发布者。"""
    page = _create(code)
    for live in page.findChildren(LiveBar):
        live.pause()
    return page
