# -*- coding: utf-8 -*-
"""直接 Canvas 中文标签的窗口归属、像素密度和容量边界。"""

import gc
import os
from pathlib import Path
import sys
import weakref

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 中文标签回归需要真实桌面")
    sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtGui import QFontMetricsF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QHBoxLayout, QWidget

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive


def option(index):
    return {
        "animation": False, "title": {"text": f"数据批次 {index}"},
        "xAxis": {"type": "category", "data": [f"{i}日" for i in range(index, index + 3)]},
        "series": [{"type": "line", "name": f"流量 {index}", "data": [1, 2, 1]}],
    }


def add_chart(window, index):
    chart = ChartWidget(window)
    chart.set_option(option(index))
    window.layout().addWidget(chart)
    return chart


def check_cache(window, chart):
    cache = window._uikit_chart_labels
    assert cache._device is chart._viewport.rhi()
    assert cache.painter is not None and cache.painter._uikit_labels is None
    assert 0 < len(cache._labels) <= cache.MAX_LABELS
    assert 0 < cache._bytes <= cache.MAX_BYTES
    size = 0
    for (text, font, _color, ratio), (image, width, height, cost) in cache._labels.items():
        assert not image.isNull()
        assert image.width() >= width * ratio and image.height() >= height * ratio
        assert abs(width - QFontMetricsF(font).horizontalAdvance(text)) < .1
        size += cost
    assert cache._bytes == size
    assert any(key[3] == chart.devicePixelRatioF() for key in cache._labels)
    return cache


def collect_closed(app):
    """关闭共享画笔的独立窗口后，循环回收不应触发已失效的 Python 槽。"""
    def close_chart():
        chart = ChartWidget()
        passive(chart)
        chart.set_option(option(1))
        expose(chart, app.primaryScreen(), 536, 264)
        cache = check_cache(chart, chart)
        chart._viewport.close()
        chart.close()
        return weakref.ref(chart), weakref.ref(cache)

    for _ in range(3):
        window, labels = close_chart()
        gc.collect()
        app.processEvents()
        assert window() is None and labels() is None
    print("[通过] 独立视口和顶层窗口先后关闭，延迟回收无槽调用异常")


def exercise(app):
    left, right = QWidget(), QWidget()
    for window in (left, right):
        passive(window)
        QHBoxLayout(window)
    first, movable, second = add_chart(left, 1), add_chart(left, 2), add_chart(right, 3)
    try:
        screens = app.screens()
        expose(left, screens[0], 770, 300)
        expose(right, screens[-1], 770, 300)
        a = check_cache(left, first)
        b = check_cache(right, second)
        assert a is not b and a.painter is not b.painter
        print(f"[通过] 两个独立窗口的标签缓存，DPR {a.dpr} / {b.dpr}")
        left_entries = tuple(a._labels.values())
        for target, other in ((right, left), (left, right)):
            target.layout().addWidget(movable)
            movable.show()
            QTest.qWait(200)
            assert target._uikit_chart_labels is check_cache(target, movable)
            assert target._uikit_chart_labels is not other._uikit_chart_labels
            assert all(entry in a._labels.values() for entry in left_entries)
        print("[通过] 跨窗口重挂时未清除同窗其他图表的中文标签")
        a.MAX_LABELS = 12
        a.MAX_BYTES = 1024 * 128
        for index in range(5, 37):
            movable.set_option(option(index))
            QTest.qWait(40)
            assert check_cache(left, movable) is a
        assert any(key[0] == "数据批次 36" for key in a._labels)
        assert all(key[0] != "数据批次 1" for key in a._labels)
        print("[通过] 连续替换 32 组文字后仍满足条数、字节和原始字号边界")
    finally:
        dispose(left)
        dispose(right)
    for cache in (a, b):
        assert not cache._labels and not cache._used and cache._bytes == 0
        assert cache.painter is cache._device is None
    print("[通过] 两个窗口销毁后均已释放缓存引用")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        exercise(app)
        collect_closed(app)
