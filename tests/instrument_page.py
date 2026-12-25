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


def check_focus_frame(view, pixels):
    """单独核对仪表焦点框的四条边和移除后的完整画面，不申请系统焦点。"""
    from math import ceil
    from unittest.mock import patch

    import numpy as np
    from tests.perf.qt_window_check import wait_for_scene

    assert not view.hasFocus()
    plain = pixels(view)
    height, width = plain.shape
    inset = ceil(3 * view.devicePixelRatioF())
    with patch.object(view, "hasFocus", return_value=True):
        view.update()
        wait_for_scene(lambda: not np.array_equal(plain, pixels(view)), "仪表焦点框出现")
        delta = plain != pixels(view)
        assert delta[:inset, width//2].any() and delta[-inset:, width//2].any()
        assert delta[height//2, :inset].any() and delta[height//2, -inset:].any()
        assert not delta[inset:-inset, inset:-inset].any(), "焦点框影响了仪表内部画面"
    view.update()
    wait_for_scene(lambda: np.array_equal(plain, pixels(view)), "移除焦点框后完整画面恢复")
    print("[通过]", type(view).__name__, "焦点框四边、内部像素与移除恢复")
