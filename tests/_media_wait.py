# -*- coding: utf-8 -*-
"""等待异步视口的指定事件，多进程并行测试时避免依赖单次定时回调的耗时。"""

from time import monotonic

from PySide6.QtTest import QTest


def until(ready, timeout=4):
    end = monotonic()+timeout
    while not ready():
        if monotonic() >= end:
            raise AssertionError("等待媒体视口事件超时")
        QTest.qWait(8)
