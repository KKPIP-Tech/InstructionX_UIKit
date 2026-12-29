# -*- coding: utf-8 -*-
"""在当前手册的真实入口逐项展示图表，供原生 Canvas 和 RHI 测试共用。"""

from PySide6.QtTest import QSignalSpy

from InstructionX_UIKit.charts import ChartWidget
from tests.perf.qt_window_check import wait_for_scene, wait_for_worker


def visit_chart_pages(window, backend, check_view):
    """首次只创建图鉴，另外走完巨量数据和全部 27 张参数对照卡。"""
    window.navigate("charts")
    assert window._current == "charts"
    page = window._page_cache["charts"]
    reader = page.gallery.reader
    assert reader.panel.entry.key == "line"
    first = reader.panel.player.widget
    assert page.findChildren(ChartWidget) == [first]
    assert reader.compare is reader.massive is reader.wall is None

    def confirm(chart, label):
        view = chart._viewport
        assert chart.isVisible() and view.isVisible(), label
        assert view.active_backend() == backend, (label, view.active_backend())
        check_view(view, label)

    confirm(first, "图鉴首张折线图")
    reader.directory.massive.click()
    massive = reader.massive
    wait_for_worker(lambda: massive.chart.isVisible() and massive._worker is None,
                    "巨量数据后台生成并展示")
    assert massive._threaded_used and len(massive._ys) == 1_500_000
    assert not first.isVisible()
    confirm(massive.chart, "巨量曲线")
    window.navigate("charts#example/all")
    comparison = reader.compare
    cards = comparison.findChildren(ChartWidget)
    assert len(cards) == 27
    assert not first.isVisible() and not massive.chart.isVisible()
    for index, chart in enumerate(cards, 1):
        # 被滚动区裁掉的视口不一定已经绘制。仅通过滚动使其进入可见区域。
        comparison.ensureWidgetVisible(chart)
        wait_for_scene(lambda: not chart._viewport.visibleRegion().isEmpty(), f"参数卡 {index} 进入视口")
        confirm(chart, f"参数卡 {index}")
    assert set(page.findChildren(ChartWidget)) == {first, massive.chart, *cards}
    restored = QSignalSpy(first._viewport.frameSwapped)
    window.navigate("charts#atlas/line")
    assert reader.panel.player.widget is first
    assert all(not c.isVisible() for c in cards)
    assert reader.wall is None
    confirm(first, "返回图鉴")
    wait_for_scene(lambda: restored.count() > 0, "切回图鉴产生新帧", timeout_ms=8000)
    print(f"[通过] {backend} 图鉴、巨量曲线、{len(cards)} 个参数视口及返回导航", flush=True)
    return first
