# -*- coding: utf-8 -*-
"""固定容量性能指标回归测试（直接运行，不使用 pytest）。"""

import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit._metrics import MetricRing

_FAILURES = []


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


@check("固定容量样本与精确计数")
def _():
    ring = MetricRing(capacity=2)
    ring.add("paint", 0.001)
    ring.add("paint", 0.003)
    ring.add("paint", 0.005)
    ring.count("hidden_update", 2)
    result = ring.snapshot()
    assert result["paint"]["count"] == 2
    assert abs(result["paint"]["mean"] - 0.004) < 1e-12
    assert result["paint"]["p95"] == 0.005
    assert result["hidden_update"] == 2


@check("空指标与最小容量")
def _():
    ring = MetricRing(capacity=0)
    assert ring.snapshot() == {}
    ring.add("empty", 1.0)
    ring.add("empty", 2.0)
    result = ring.snapshot()
    assert result["empty"]["count"] == 1
    assert result["empty"]["mean"] == 2.0


@check("图表 option、重建与布局指标")
def _():
    from PySide6.QtWidgets import QApplication
    from InstructionX_UIKit.charts import ChartWidget
    from InstructionX_UIKit.theme import ThemeManager

    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    chart = ChartWidget()
    chart.set_option({"xAxis": {"type": "value"},
                      "yAxis": {"type": "value"},
                      "series": [{"type": "line", "data": [1, 2, 3]}]})
    chart.update_option({"series": [{"type": "line", "data": [2, 3, 4]}]})
    chart.anim.stop()
    chart.anim.set_progress(1.0)
    result = chart._perf_snapshot()
    assert result["option_update_ms"]["count"] == 2, result
    assert result["_rebuild_ms"]["count"] == 2, result
    assert result["layout_ms"]["count"] >= 2, result
    assert result["physical_width"] > 0 and result["physical_height"] > 0
    assert result["backend"]
    chart.close()
    app.quit()


@check("交换帧统计明确判定帧率红线")
def _():
    from tests.perf.run_realtime import frame_metrics

    good = frame_metrics("good", [index / 120 for index in range(121)])
    assert good["pass"] is True, good
    assert good["average_fps"] >= 60
    slow = frame_metrics("slow", [index / 30 for index in range(61)])
    assert slow["pass"] is False, slow
    assert frame_metrics("empty", [0.0])["pass"] is False


@check("同屏各图独立判定，保留单次长间隔、缺样和采样过短的失败")
def _():
    from tests.perf.run_multi_chart_wall import FrameSamples, summarize_frames

    def series(stamps):
        samples = FrameSamples()
        for i, stamp in enumerate(stamps):
            samples.append(stamp, i, 1.5, 2.5)
        return samples

    regular = [n / 120 for n in range(121)]
    rows = [series(regular), series(regular[:-1]), series([]), series([0.0]),
            series([0] + [t + 0.125 for t in regular])]
    result = summarize_frames(rows, 1.0)
    assert result["0"]["pass"] and result["0"]["requested_span"]
    assert all(not result[key]["pass"] for key in ("1", "2", "3", "4"))
    assert all(not result[key]["requested_span"] for key in ("1", "2", "3"))
    assert result["4"]["at_least_100_ms"] == 1 and result["4"]["average_fps"] > 60


@check("逐图帧与生产记录分离，文件摘要及相对时间可复算")
def _():
    import csv
    import hashlib
    from tempfile import TemporaryDirectory
    from tests.perf.run_multi_chart_wall import FrameSamples, write_trace

    frames = FrameSamples()
    frames.append(2.5, 7, 1.5, 2.5)
    frames.append(2.625, 8, 1.0, 2.1)
    (ROOT / "temp").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=ROOT / "temp") as directory:
        trace = Path(directory, "wall.01.csv")
        ticks = trace.with_suffix(".ticks.csv")
        checks = write_trace(trace, [frames, frames], 2, [(7, 2.25, 3), (8, 2.6, 4)])
        for path in (trace, ticks):
            assert hashlib.sha256(path.read_bytes()).hexdigest() == checks[path.name]
        samples = list(csv.DictReader(trace.read_text(encoding="utf-8").splitlines()))
        assert [s["gap_ms"] for s in samples] == ["", "125.0", "", "125.0"]
        assert samples[3]["chart"] == "1" and samples[3]["latest_producer_tick"] == "8"
        assert samples[3]["submission_ms"] == "625.0"
        updates = list(csv.DictReader(ticks.read_text(encoding="utf-8").splitlines()))
        assert [s["tick"] for s in updates] == ["7", "8"]
        assert updates[0]["start_ms"] == "250.0"


@check("直接 Canvas 同时提供兼容信号时只计真实提交，软件回退不计交换")
def _():
    from types import SimpleNamespace
    from tests.perf.qt_frame_probe import frame_signal

    assert frame_signal(SimpleNamespace(frameSubmitted=True, frameSwapped=True)) == "frameSubmitted"
    assert frame_signal(SimpleNamespace(frameSwapped=True)) == "frameSwapped"
    assert frame_signal(SimpleNamespace()) is None


@check("共享窗口的空提交、重绘旧版本和已经同步但尚未绘制的新数据独立计数")
def _():
    from types import SimpleNamespace
    from tests.perf.run_realtime import CanvasTrace

    def series(version):
        geometry = object()
        renderer = SimpleNamespace(_stream_revision=version, _gpu_geometry=geometry)
        return SimpleNamespace(_renderer=renderer, _screen_geometry=geometry)

    trace = CanvasTrace(chart=True, first_revision=5)
    trace.submit(0)
    old = [series(5) for _ in range(4)]
    trace.sync(old)
    trace.paint(old)
    trace.submit(1)
    models = [series(6) for _ in range(4)]
    trace.sync(models)
    trace.submit(2)
    trace.paint(models)
    trace.submit(3)
    trace.paint(models)
    trace.submit(4)
    trace.paint(models)
    latest = [series(8) for _ in range(4)]
    trace.sync(latest)
    trace.submit(5)
    trace.paint(latest)
    trace.submit(6)
    assert trace.rows == [
        (False, None, False), (True, 5, False), (False, None, False),
        (True, 6, True), (True, 6, False), (True, 6, False), (True, 8, True),
    ]
    assert trace.fresh == [3, 6] and not trace.errors
    trace.paint(models)
    trace.submit(7)
    trace.sync([*models[:3], latest[-1]])
    trace.paint(models)
    trace.submit(8)
    assert len(trace.errors) == 2 and trace.fresh == [3, 6]


@check("入图延迟只追踪新版本首次提交，区分未绘制、旧图、合并与收尾待画")
def _():
    from tests.perf.run_realtime import chart_delivery

    frames = [10.0, 10.21, 10.22, 10.23, 10.43, 10.5, 10.6]
    writes = [10.1, 10.2, 10.3, 10.4, 10.55]
    rows = [(True, None, False), (False, None, False), (True, 6, True),
            (True, 6, False), (True, 9, True), (True, 9, False), (False, None, False)]
    summary, details = chart_delivery(frames, rows, 5, writes)
    assert [r[0] for r in details] == [5, 7, 7, 7, 9, 9, 10]
    assert [r[1] for r in details] == [0, 2, 1, 1, 0, 0, 1]
    assert [round(r[2]) for r in details if r[2] is not None] == [120, 30]
    assert summary["write_to_first_submit_ms"]["count"] == 2
    assert round(summary["write_to_first_submit_ms"]["mean_ms"]) == 75
    assert summary["stale_paints"] == 2 and summary["submissions_behind"] == 4
    assert summary["combined_revisions"] == 2 and summary["pending_at_end"] == 1
    for invalid in ([10.21, 10.3], [10.3, 10.2], []):
        try:
            chart_delivery([10.2], [(True, 6, True)], 5, invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("不能使用未到达的版本或乱序时间")
    empty, _ = chart_delivery([3.0], [(True, 4, False)], 4, [])
    assert empty["write_to_first_submit_ms"] == {}
    assert empty["pending_at_end"] == 0


@check("高提交频率不能掩盖过期折线和轮次首尾长停顿，合法合并仍可通过")
def _():
    from types import SimpleNamespace
    from tests.perf.run_realtime import chart_result

    frames = [0.01 * i for i in range(1, 101)]
    writes = [stamp - 0.005 for stamp in frames]
    rows = [(True, version, True) for version in range(1, 101)]
    trace = SimpleNamespace(fresh=frames, rows=rows)
    metric, _, errors = chart_result("左图", trace, frames, 0, writes, 0, 1.01)
    assert metric["pass"] and not errors
    assert metric["longest_gap_including_ends_ms"] < 11

    # 同窗提交可能没有本图绘制，不误报过期。额外写入若已被新版本覆盖，也允许合并。
    combined = SimpleNamespace(fresh=frames, rows=[(False, None, False)] +
                               [(True, i, True) for i in range(2, 102)])
    metric, _, errors = chart_result(
        "左图", combined, [0.004, *frames], 0, [0.001, *writes], 0, 1.01
    )
    assert metric["pass"] and not errors and metric["combined_revisions"] == 1
    assert metric["submissions_behind"] == 1 and metric["stale_paints"] == 0

    # 100 次新绘制均落后一版，时间分位数依旧完全合格。
    metric, _, errors = chart_result("左图", trace, frames, 0, [0.001, *writes], 0, 1.01)
    assert metric["average_fps"] >= 99 and metric["p95_ms"] < 11
    assert not metric["pass"] and metric["stale_paints"] == 100
    assert len(errors) == 1 and "过期" in errors[0]

    for start in (-0.2, 0):
        metric, _, errors = chart_result("左图", trace, frames, 0, writes, start, 1.21)
        assert not errors and not metric["pass"]
        assert metric["longest_gap_including_ends_ms"] > 200
    empty = SimpleNamespace(fresh=[], rows=[])
    metric, _, errors = chart_result("右图", empty, [], 0, [], 0, 1)
    assert errors and not metric["pass"]


@check("蓝图流动层只计实际描边的新相位，空提交、重复绘制和整周期不计")
def _():
    from types import SimpleNamespace
    from tests.perf.run_realtime import FlowTrace

    def models(offset, count=11, empty=False):
        active = tuple((i, offset, ()) for i in range(count))
        stroke = ("stroke_pen", SimpleNamespace(isEmpty=lambda: empty))
        scene = SimpleNamespace(key=(1, (0, 0), active), commands=(stroke,))
        return [SimpleNamespace(_scene=scene, _visible=True)]

    first, second, third = models(0), models(-1.6), models(-3.2)
    trace = FlowTrace(first)
    trace.submit(0.01)
    trace.paint(first)
    trace.submit(0.02)
    trace.sync(second)
    trace.ticks[-1.6] = 0.025
    trace.submit(0.03)
    trace.paint(second)
    trace.sync(third)
    trace.submit(0.05)
    trace.paint(third)
    trace.submit(0.10)
    trace.paint(third)
    trace.submit(0.13)
    cycle = models(-9.2)
    trace.sync(cycle)
    trace.paint(cycle)
    trace.submit(0.15)
    assert trace.flow_rows == [(None, False, None), (0, False, None), (None, False, None),
                               (-1.6, True, 25), (-3.2, True, None),
                               (-3.2, False, None), (-9.2, False, None)]
    assert all(row[1:] == (None, False) for row in trace.rows)
    assert trace.fresh == [0.05, 0.10] and not trace.errors
    data = trace.summary(0, 0.25)
    assert data["intervals_ms"]["count"] == 1 and data["changes"] == 2
    assert data["intervals_ms"]["max_ms"] == 50 and data["per_recorded_second"] == 8
    assert data["after_tick_to_submit_ms"]["count"] == 1
    assert data["after_tick_to_submit_ms"]["max_ms"] == 25
    assert data["longest_gap_including_ends_ms"] == 150
    trace.paint(first)
    trace.submit(0.20)
    trace.sync(first)
    trace.paint(first)
    trace.submit(0.21)
    trace.sync(models(-12.8, count=10))
    trace.sync(models(-12.8, empty=True))
    trace.sync(models(float("nan")))
    trace.sync([])
    assert len(trace.errors) == 6 and trace.fresh == [0.05, 0.10]
    idle = FlowTrace(first)
    assert idle.summary(0, 0.2)["longest_gap_including_ends_ms"] == 200


@check("对话逐轮还原原文，分开核对待刷分片、正文绘制和普通控件")
def _():
    from tests.perf.run_realtime import ChatTrace, chat_workload

    text = ""
    for step in range(490):
        if step % 240 == 0:
            text = "新一轮实时 Markdown 负载"
        elif step % 240 != 239:
            text += f" 第 {step} 个 **Markdown 分片**"
        if step % 4 == 0:
            value = step % 101
        assert chat_workload(step + 1) == (text, value)
    source, value = chat_workload(248)
    prefix, _ = chat_workload(246)
    plain = prefix.replace("**", "")
    trace = ChatTrace(7)
    trace.record(0.01, 7, 20)
    trace.record(0.02, 8, 30)
    trace.record(0.03, 8, 30)
    trace.record(0.07, 9, len(plain))
    result, errors = trace.summary(248, source, prefix, plain, len(prefix), value, value)
    assert not errors and result["paints"] == 4 and result["changed_paints"] == 2
    assert result["intervals_ms"]["count"] == 1 and result["intervals_ms"]["max_ms"] == 50
    assert result["pending_offset"] == len(prefix)
    assert not trace.summary(248, source, source, source.replace("**", ""), None, value, value)[1]
    for args in [
        ("缺失", prefix, plain, len(prefix), value, value),
        (source, prefix, plain, None, value, value),
        (source, prefix, plain, len(source), value, value),
        (source, prefix, plain, -1, value, value),
        (source, prefix, "", len(prefix), value, value),
        (source, prefix, plain, len(prefix), 0, value),
        (source, prefix, plain, len(prefix), value, 0),
    ]:
        assert trace.summary(248, *args)[1]
    stuck = ChatTrace(7)
    stuck.record(0.01, 7, 20)
    stuck.record(0.02, 8, 0)
    assert stuck.summary(248, source, prefix, plain, len(prefix), value, value)[1]


@check("同窗事件按新版本半开区间分组，边界事件不重记，异常样本拒绝汇总")
def _():
    from tests.perf.report_frame_gaps import group_gaps

    times = [1, 2, 4, 7, 11, 16]
    groups = group_gaps(times, [0, 4, 4.1, 8, 16], [2, 3, 7, 16])
    assert groups == {"两者均无": [1000, 5000], "进度条": [2000],
                      "正文": [3000], "正文与进度条": [4000]}
    for args in (([], [], []), ([1], [], []), ([1, 1], [], []), ([1, 0], [], []),
                 ([1, float("nan")], [], []), ([1, 2], [float("inf")], []),
                 ([1, 2], [], [float("-inf")])):
        try:
            group_gaps(*args)
        except ValueError:
            continue
        raise AssertionError(f"未拒绝错误时间 {args}")


@check("同窗合成按同一顶层请求配对，空区域保留，缺失、嵌套或乱序分别计入异常")
def _():
    from tests.perf.qt_composition import region_bounds, summarize

    for raw, bounds in (
        ("QRegion(null)", (0, 0)),
        ("QRegion(264,176 848x678)", (848, 678)),
        ("QRegion(size=4, bounds=(-2,75 1160x809) - [...])", (1160, 809)),
        ("未知区域", None),
    ):
        assert region_bounds("Composing and flushing " + raw + " of 示例窗口") == bounds

    base = {"start": 1.0, "compose": 1.003, "submit": 1.008, "end": 1.01,
            "paint_ms": {"text": 1.2, "chart_left": 1.8}, "bounds": (17, 31)}
    sample = summarize([
        base, dict(base, submit=1.009, bounds=(0, 0)),
        dict(base, paint_ms={"blueprint": 0.7}),
        dict(base, invalid=True), dict(base, bounds=None), dict(base, compose=0.2),
        dict(base, submit=1.012), dict(base, start=float("nan")), dict(base, end=None), {},
    ])
    assert sample["requests"] == 10 and sample["unmatched"] == 7
    group = sample["groups"]["chart_left+text"]
    assert group["count"] == 2 and group["mean_bounds_area"] == 17 * 31 / 2
    assert abs(group["mean_after_compose_ms"] - 5.5) < 1e-9
    assert abs(group["mean_to_submit_ms"] - 8.5) < 1e-9
    assert group["mean_paint_ms"] == base["paint_ms"]
    assert sample["groups"]["blueprint"]["count"] == 1


if __name__ == "__main__":
    raise SystemExit(1 if _FAILURES else 0)
