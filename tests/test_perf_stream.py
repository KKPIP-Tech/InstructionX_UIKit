# -*- coding: utf-8 -*-
"""流式原子提交、轴降频与生命周期回归（直接运行）。"""

import sys
import weakref
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager
import InstructionX_UIKit.charts.stream as stream_module

_FAILURES = []
app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)


def check(name):
    def decorate(function):
        try:
            function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
    return decorate


def make_stream(auto_scale=True, fixed=False):
    chart = ChartWidget()
    chart.resize(800, 400)
    y_axis = {"type": "value"}
    if fixed:
        y_axis.update({"min": -5, "max": 5})
    chart.set_option({
        "xAxis": {"type": "category", "data": []},
        "yAxis": y_axis,
        "series": [{"type": "line", "name": "信号", "data": []}],
    })
    session = chart.stream(series="信号", auto_scale=auto_scale)
    session._timer.stop()
    return chart, session


@check("auto-scale 不经过全量 rebuild 或 update_option")
def _():
    chart, session = make_stream()
    chart.update_option = lambda _option: (_ for _ in ()).throw(
        AssertionError("禁止 update_option"))
    chart._rebuild = lambda: (_ for _ in ()).throw(
        AssertionError("禁止全量 rebuild"))
    values = np.linspace(-1, 1, 20000)
    for _ in range(10):
        session._apply(values)
    assert not chart.anim.is_running()
    renderer = chart.series_renderers[0]
    assert renderer.opt["data"] is chart._option["series"][0]["data"]
    assert len(chart.option()["series"][0]["data"]) == 20000
    chart._layout_all(force=True)
    points = [point for point in renderer._points if point is not None]
    plot = chart.primary_coord().plot
    span = max(point.x() for point in points) - min(point.x() for point in points)
    assert span >= plot.width() * 0.8, (span, plot.width())
    session.close()
    chart.close()


@check("auto 轴范围最多按 8 Hz 更新")
def _():
    chart, session = make_stream()
    ranges = []
    original = chart._apply_stream_data

    def record(values, series=0, y_range=None, refresh_axes=None):
        if y_range is not None:
            ranges.append(y_range)
        return original(values, series, y_range, refresh_axes)

    chart._apply_stream_data = record
    current = [0.0]
    original_clock = stream_module.time.monotonic
    try:
        stream_module.time.monotonic = lambda: current[0]
        for index in range(10):
            current[0] = index * 0.01
            session._apply(np.linspace(-1, 1 + index, 20000))
        current[0] = 0.06
        session._apply(np.linspace(-1, 2, 20000))
        current[0] = 0.13
        session._apply(np.linspace(-1, 3, 20000))
    finally:
        stream_module.time.monotonic = original_clock
    assert len(ranges) == 2, ranges
    session.close()
    chart.close()


@check("限频间隔内的最后一批可见且只补算一次，不覆盖新配置和后续主动提交")
def _():
    for action in ("settle", "direct", "replace", "close", "hidden", "close_direct", "close_replace"):
        chart = ChartWidget()
        chart.set_option({"animation": False, "series": [{"type": "line", "data": []}]})
        chart.show()
        session = chart.stream(window=3)
        session._timer.stop()
        with patch.object(stream_module.time, "monotonic") as clock:
            clock.return_value = 0.
            session.write([1, 2, 3])
            session._on_tick()
            axis = chart.primary_coord().y_axis
            assert (axis.vmin, axis.vmax) == (.9, 3.1)
            clock.return_value = .06
            session.write([1000, 2000, 3000])
            session._on_tick()
            assert axis.vmax == 3.1 and session.stats["frames"] == 2
            if action.endswith("direct"):
                chart.set_stream_data([4, 6, 8])
            elif action.endswith("replace"):
                chart.update_option({"yAxis": {"min": -5, "max": 5}})
                axis = chart.primary_coord().y_axis
            if action == "hidden":
                chart.hide()
                session.write([11, 12, 13])
                with patch.object(chart, "update") as update:
                    session.close()
                    update.assert_not_called()
                chart.show()
            elif action.startswith("close"):
                session.write([11, 12, 13])
                session.close()
            clock.return_value = .14
            session._on_tick()
            assert session.stats["frames"] == 2
            if action in ("settle", "close", "hidden"):
                assert (axis.vmin, axis.vmax) == (900, 3100)
                assert chart.option()["yAxis"] == {"min": 900, "max": 3100}
                assert list(chart.series_renderers[0].data_view()) == [1000, 2000, 3000]
                chart._layout_all()
                assert all(chart.primary_coord().plot.contains(p)
                           for p in chart.series_renderers[0]._points)
            elif action.endswith("direct"):
                assert axis.vmax == 8 and chart.series_renderers[0].data() == [4, 6, 8]
            else:
                assert (axis.vmin, axis.vmax) == (-5, 5)
            clock.return_value = .4
            with patch.object(chart, "update") as update:
                session._on_tick()
                update.assert_not_called()
        session.close()
        chart.close()


@check("会话自动量程覆盖所有同轴系列、堆叠基线和调用方单侧约束")
def _():
    for kind, horizontal in (("line", False), ("bar", False), ("bar", True)):
        chart = ChartWidget()
        series = [{"type": kind, "name": "甲", "stack": "总计", "data": []},
                  {"type": kind, "name": "乙", "stack": "总计", "data": [400, 300, 200]}]
        option = {"animation": False, "series": series}
        if horizontal:
            option["yAxis"] = {"type": "category", "data": ["一", "二", "三"]}
        chart.set_option(option)
        session = chart.stream("甲")
        axis_key = "xAxis" if horizontal else "yAxis"
        coord = chart.primary_coord()
        axis = coord.x_axis if horizontal else coord.y_axis
        session._apply(np.array([1, 2, 3]))
        assert axis.vmin <= 0 and axis.vmax >= (400 if kind == "line" else 401)
        chart.update_option({axis_key: {"min": -35}})
        session._apply(np.array([1000, 2000, 3000]))
        coord = chart.primary_coord()
        axis = coord.x_axis if horizontal else coord.y_axis
        assert axis.vmin == -35 and axis.vmax >= (3000 if kind == "line" else 3200)
        assert chart.option()[axis_key] == {"min": -35}
        session.close()
        chart.close()


@check("固定 y 轴不计算数据范围")
def _():
    chart, session = make_stream(fixed=True)
    session._auto_axis_range = lambda _values: (_ for _ in ()).throw(
        AssertionError("固定轴不应扫描 min/max"))
    calls = []
    original = chart._apply_stream_data

    def record(values, series=0, y_range=None, refresh_axes=None):
        calls.append(y_range)
        return original(values, series, y_range, refresh_axes)

    chart._apply_stream_data = record
    session._apply(np.linspace(-100, 100, 20000))
    assert calls == [None], calls
    session.close()
    chart.close()


@check("隐藏时停更且恢复只提交最新窗口")
def _():
    chart, session = make_stream()
    updates = []
    original_update = chart.update

    def counted_update(*args):
        updates.append(args)
        return original_update(*args)

    chart.update = counted_update
    session.set_active(False)
    session.write([1, 2, 3])
    session._on_tick()
    assert not updates
    assert session.coalescer.pending_points == 0
    session.write([4, 5])
    session._on_tick()
    assert not updates
    session.set_active(True)
    session._on_tick()
    assert len(updates) == 1
    assert list(chart.series_renderers[0].data_view()) == [1, 2, 3, 4, 5]
    session.close()
    assert not session.alive and not session._timer.isActive()
    chart.close()


@check("后台写入只保留最新窗口，恢复后不重复入图，独立合并器仍保留所有批次")
def _():
    chart = ChartWidget()
    chart.set_option({"animation": False, "series": [{"type": "line", "data": []}]})
    chart.show()
    session = chart.stream(window=10)
    chart.hide()
    calls = []
    original = session._apply

    def apply(values):
        calls.append(list(values))
        return original(values)

    def produce():
        for i in range(3500):
            data = np.array([i], dtype=np.float64)
            assert session.write(data) == 1
        return weakref.ref(data)

    session._apply = apply
    with ThreadPoolExecutor(max_workers=1) as pool:
        last = pool.submit(produce).result(timeout=15)
    assert last() is None
    assert not calls and session.coalescer.pending_points == 10
    chart.show()
    session._on_tick()
    assert calls == [list(range(3490, 3500))]
    assert session.coalescer.pending_points == 0
    assert session.stats == {"points": 3500, "frames": 1, "batches": 3500,
                             "merged": 3499, "dropped": 3490, "buffered": 10}
    session.close()
    chart.close()
    coalescer = stream_module.FrameCoalescer()
    coalescer.push([1, 2])
    coalescer.push([3, 4, 5])
    assert list(coalescer.take()) == [1, 2, 3, 4, 5]
    assert coalescer.take() is None


@check("超长批次累计输入和丢点计数完整，快照不随下一次写入改变")
def _():
    for backend in (np, None):
        with patch.object(stream_module, "_np", backend):
            ring = stream_module.RingBuffer(5)
            assert ring.write([0, 1, 2]) == 3
            assert ring.write(list(range(3, 12))) == 5
            snapshot = ring.read()
            assert list(snapshot) == list(range(7, 12))
            assert ring.total_written == 12 and ring.dropped == 7
            assert ring.write([12, 13]) == 2
            assert list(snapshot) == list(range(7, 12))
            assert list(ring.read()) == list(range(9, 14))
            assert list(ring.read(2)) == [12, 13]
            assert ring.read(0) is None and ring.read(-1) is None
            assert ring.write([14, 15, 16, 17]) == 4
            assert list(ring.read()) == list(range(13, 18))
            ring.clear()
            assert ring.read() is None and ring.write(None) == 0


@check("采集线程持续跨越缓冲末端时，读取的每个快照都严格连续")
def _():
    capacity = 32768
    ring = stream_module.RingBuffer(capacity)
    ring.write(np.arange(capacity))
    stop = Event()
    started = Event()

    def produce():
        index = capacity
        while not stop.is_set():
            size = 8193
            ring.write(np.arange(index, index + size, dtype=np.float64))
            index += size
            started.set()
        return index

    with ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(produce)
        try:
            assert started.wait(timeout=5)
            for _ in range(240):
                snapshot = ring.read()
                assert len(snapshot) == capacity and np.all(np.diff(snapshot) == 1)
        finally:
            stop.set()
        count = task.result(timeout=5)
    assert ring.total_written == count and ring.dropped == count - capacity
    assert np.array_equal(ring.read(), np.arange(count - capacity, count))


@check("关闭流式会话后切页不再写回旧数据，图表销毁后外部引用失效")
def _():
    chart = ChartWidget()
    chart.resize(620, 360)
    chart.show()
    chart.set_option({"animation": False, "series": [{"type": "line", "data": [1, 2]}]})
    baseline = len(chart.findChildren(QTimer))
    for _ in range(8):
        session = chart.stream(window=10, auto_scale=False)
        session.write([7, 8, 9])
        session.close()
        session.close()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        session.set_active(True)
        assert not chart._streams and len(chart.findChildren(QTimer)) == baseline
        assert not session.alive and not isValid(session._timer)
        assert session.write([1]) == 0 and session.coalescer.pending_points == 0
    chart.set_option({"animation": False, "series": [{"type": "line", "data": [26, 31]}]})
    chart.hide()
    chart.show()
    assert list(chart.option()["series"][0]["data"]) == [26, 31]
    live = chart.stream(window=10, auto_scale=False)
    chart.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not isValid(chart) and not live.alive
    assert live.write([62]) == 0
    live.set_active(False)
    live.close()


@check("同长度提交按新量程布局，涵盖柱图、单轴、极坐标和显式横坐标")
def _():
    chart = ChartWidget()
    chart.resize(640, 380)
    for mode in ("line", "bar", "horizontal", "singleAxis", "polar", "matrix"):
        series = {"type": "bar" if mode in ("bar", "horizontal") else "line", "data": []}
        option = {"animation": False, "series": [series]}
        if mode in ("singleAxis", "polar"):
            series["coordinateSystem"] = mode
            option[mode] = {}
        if mode == "horizontal":
            option["yAxis"] = {"type": "category", "data": ["甲", "乙", "丙"]}
        if mode == "matrix":
            option["dataZoom"] = [{"type": "inside", "start": 25, "end": 75}]
        chart.set_option(option)
        coord = chart.primary_coord()
        field = {"horizontal": "x_axis", "singleAxis": "axis", "polar": "radius_axis"}
        axis = getattr(coord, field.get(mode, "y_axis"))
        for scale in (1, 1000, 2):
            values = np.array([1., 2., 3.]) * scale
            if mode == "matrix":
                values = np.column_stack((values + 300, values))
            assert chart.set_stream_data(values)
            chart._layout_all()
            assert axis.vmin <= scale and 3 * scale <= axis.vmax < 5 * scale
            if mode == "matrix":
                assert coord._full_x_range == (300 + scale, 300 + 3 * scale)
                assert (coord.x_axis.vmin, coord.x_axis.vmax) == (
                    300 + 1.5 * scale, 300 + 2.5 * scale)
                assert coord.plot.contains(chart.series_renderers[0]._points[1])
    chart.close()


@check("量程稳定时复用静态层，替换后不保留上一帧数组")
def _():
    from InstructionX_UIKit.charts.scene_snapshot import build_scene_snapshot

    chart = ChartWidget()
    chart.set_option({"animation": False, "series": [{"type": "line", "data": []}]})
    old = np.arange(1024, dtype=np.float64)
    ref = weakref.ref(old)
    assert chart.set_stream_data(old)
    build_scene_snapshot(chart, 1)
    static = chart._static_pixmap_cache
    assert static is not None and chart.static_layer_valid()
    assert chart.set_stream_data(np.roll(old, 7))
    del old
    assert ref() is None
    build_scene_snapshot(chart, 1)
    assert chart._static_pixmap_cache is static
    assert chart.set_stream_data(np.arange(1024, dtype=np.float64) * 100)
    assert not chart.static_layer_valid()
    build_scene_snapshot(chart, 1)
    assert chart._static_pixmap_cache is not static
    chart.close()


@check("名称重排和目标移除时只更新指定系列，跳过无渲染器的配置")
def _():
    chart = ChartWidget()
    a = {"type": "line", "name": "甲", "data": [1, 2, 3]}
    b = {"type": "line", "name": "乙", "data": [4, 5, 6], "smooth": True}
    original = {"type": "未注册图形", "name": "占位", "data": [8]}
    chart.set_option({"animation": False, "series": [a, b]})
    session = chart.stream(series="乙", auto_scale=False)
    chart.update_option({"series": [b, a]})
    session._apply([20, 30, 40])
    assert chart.option()["series"] == [dict(b, data=[20, 30, 40]), a]
    chart.update_option({"series": [a]})
    session._apply([77])
    for invalid in ("乙", "0", True, -1, 1, 0.5, None):
        assert not chart.set_stream_data([100], series=invalid)
    assert chart.option()["series"] == [a]
    chart.set_option({"animation": False, "series": [original, None, a, b]})
    session._apply([45, 46, 47])
    assert chart.option()["series"] == [original, None, a, dict(b, data=[45, 46, 47])]
    assert chart.set_stream_data([88], series="乙")
    assert chart.set_stream_data([99], series=np.int64(0))
    assert chart.option()["series"] == [original, None, dict(a, data=[99]), dict(b, data=[88])]
    assert [r.data() for r in chart.series_renderers] == [[99], [88]]
    session.close()
    chart.close()


@check("缺少原子提交的旧宿主在整表替换时保留其他系列、样式和数据")
def _():
    chart = ChartWidget()
    series = [{"type": "line", "name": key, "data": [i], "smooth": True}
              for i, key in enumerate(("甲", "乙", "丙"))]
    chart.set_option({"animation": False, "series": series})
    session = chart.stream("乙")
    chart._apply_stream_data = None
    session._apply([10, 11])
    assert chart.option()["series"] == [series[0], dict(series[1], data=[10, 11]), series[2]]
    session.close()
    chart.close()


@check("公共 set_stream_data 同长度也同步 option 且不重建")
def _():
    chart, _session = make_stream(auto_scale=False)
    rebuilds = []
    original = chart._rebuild

    def counted():
        rebuilds.append(1)
        return original()

    chart._rebuild = counted
    assert chart.set_stream_data([1, 2, 3])
    assert chart.set_stream_data([4, 5, 6])
    assert chart.option()["series"][0]["data"] == [4, 5, 6]
    assert not rebuilds
    chart.close()


@check("会话只统计成功入图，失败和例外不污染读数或吞掉待校正量程")
def _():
    chart, session = make_stream()
    session.set_active(True)
    session._timer.stop()
    with patch.object(stream_module, "time") as clock:
        clock.monotonic.return_value = 1.0

        def tick(value, *times):
            clock.perf_counter.side_effect = times
            session.write(value)
            session._on_tick()
            return (session.last_apply_seconds, session.last_apply_interval,
                    session.mean_apply_interval())

        assert tick(1, -0.125, 0.0) == (0.125, 0.0, 0.0)
        pair = (0.25, 0.5, 0.5)
        assert tick(2, 0.25, 0.5) == pair
        pending = session._pending_axis
        assert pending is not None
        with patch.object(chart, "_apply_stream_data", return_value=False):
            assert tick(3, 0.625) == pair
        with patch.object(chart, "_apply_stream_data", side_effect=ValueError("模拟异常")), \
                patch("InstructionX_UIKit.charts._utils.warn_once") as warn:
            assert tick(4, 0.75) == pair
            warn.assert_called_once()
        assert session._pending_axis == pending
        clock.monotonic.return_value = 2.0
        session._on_tick()
        assert session._pending_axis is None
        assert len(chart.series_renderers[0].data_view()) == 2
        with patch.object(session, "_series_key", "已移除"):
            assert tick(5, 0.875) == pair
        assert tick(6, 1.375, 1.5) == (0.125, 1.0, 0.75)
        assert session.stats["frames"] == 6
        assert len(chart.series_renderers[0].data_view()) == 6
    session.close()
    chart.close()


@check("入图均值只保留本次激活的最近 60 个间隔，恢复时补写不参与计时")
def _():
    for auto_scale, fixed in ((False, False), (True, True), (True, False)):
        chart, session = make_stream(auto_scale, fixed)
        session.set_active(True)
        session._timer.stop()
        with patch.object(stream_module, "time") as clock:
            clock.monotonic.return_value = 2.0
            for end in [1, *range(10, 71)]:
                clock.perf_counter.side_effect = [end - 0.125, end]
                session.write(end)
                session._on_tick()
            assert session.mean_apply_interval() == 1.0
            assert len(session._apply_intervals) == 60
            session.set_active(False)
            session.write(71)
            assert session.last_apply_seconds == session.last_apply_interval == 0
            assert session.mean_apply_interval() == 0
            session.set_active(True)
            session._timer.stop()
            assert len(chart.series_renderers[0].data_view()) == 63
            clock.perf_counter.side_effect = [999.875, 1000.0]
            session.write(72)
            session._on_tick()
            assert session.last_apply_seconds == 0.125
            assert session.last_apply_interval == session.mean_apply_interval() == 0
        session.close()
        chart.close()


@check("一次无动画写入只请求一次重绘，手动进度与暂停恢复仍有独立通知")
def _():
    chart = ChartWidget()
    chart.show()
    viewport = chart._viewport
    with patch.object(viewport, "update", wraps=viewport.update) as redraw:
        chart.set_option({"animation": False, "series": [
            {"type": "line", "name": str(i), "data": [0, 3, 1]} for i in range(4)]})
        assert redraw.call_count == 1 and chart.anim.t == 1
        chart.update_option({"title": {"text": "一次更新"}})
        assert redraw.call_count == 2 and chart.anim.t == 1
        chart.anim.set_progress(.625)
        assert redraw.call_count == 3 and chart.anim.t == .625
        chart.anim.start()
        assert chart.anim.is_running()
        redraw.reset_mock()
        for i in range(4):
            assert chart.set_stream_data([i, 1, 4], series=i)
            assert redraw.call_count == i + 1
            assert chart.anim.t == 1 and not chart.anim.is_running()
        assert not chart.set_stream_data([0, 1, 2], series="未知")
        assert redraw.call_count == 4
        chart.anim.set_progress(1.0)
        assert redraw.call_count == 5
    session = chart.stream("0")
    chart.anim.start()
    chart.anim.set_progress(.375)
    chart.hide()
    session.write([5, 7, 9])
    chart.show()
    assert chart.anim.t == .375 and chart.anim.is_running()
    assert list(chart.series_renderers[0].data_view()) == [5, 7, 9]
    session.close()
    chart.close()


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
