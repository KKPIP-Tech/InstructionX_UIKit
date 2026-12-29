# -*- coding: utf-8 -*-
"""暂停采样显示再同步恢复。记录宿主接到的每条通知，并以实际导出核对读数。"""

from contextlib import ExitStack
from time import monotonic_ns
from unittest.mock import patch

from PySide6.QtCore import QEvent
from PySide6.QtTest import QSignalSpy

from InstructionX_UIKit.charts import channel
from tests._worker import in_worker
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.test_chart_channel import APP, ch, dispose


ACTIONS = ("sample", "silence", "pause", "resume", "auto", "manual", "follow")


def samples():
    return {
        "尚未投递时等待": ["silence", "pause", "resume", "sample"],
        "正常断流与自动提示": ["sample", "silence", "sample", "sample"],
        "暂停后积累再恢复": ["pause", "sample", "sample", "resume", "resume"],
        "断流后改为手动": ["auto", "sample", "silence", "manual", "sample", "resume"],
        "停用自动暂停保留自动恢复": ["sample", "follow", "pause", "silence", "sample"],
        "收到断流时已暂停": ["pause", "sample", "auto", "silence", "sample", "sample"],
        "断流后先手动恢复": ["auto", "sample", "silence", "resume", "sample"],
        "连续两次断流": ["auto", "sample", "silence", "sample", "silence", "sample"],
        "断流时开启跟随": ["sample", "pause", "silence", "follow", "sample"],
    }


def observe(events, *, live=False):
    with checked_callbacks():
        view = ch.ChartWidget()
        try:
            view.resize(560, 320)
            view.set_option({"animation": False, "series": [
                {"type": "line", "name": "x", "data": [[0, 0]]},
            ]})
            view.on_ui_activated()
            return _observe(view, events, live)
        finally:
            dispose(view)


def _observe(view, events, live):
    delay = 1200 if live else 60_000
    feed = view.data_channel("x", stale_ms=delay)
    applied = QSignalSpy(feed.applied)
    changes = QSignalSpy(feed.stale_changed)
    auto_pause = auto_resume = False

    def trigger(stale):
        if (auto_pause if stale else auto_resume):
            feed.set_paused(stale)

    def notifications():
        return [applied.at(i)[0] for i in range(applied.count())]

    def read():
        status = feed.status()
        sequence = status["visible_sequence"] or 0
        series, = view.export_data("raw")["series"]
        if series["data"][0][1] != sequence or status["problem"] or status["pending"]:
            raise AssertionError("数据未被正常消费，或可见序号与实际导出不符")
        signals = notifications()
        return [
            status.get("accepted", 0), status["buffered_sequence"] or 0, sequence,
            int(status["paused"]), int(status["stale"]), int(auto_pause), int(auto_resume),
            status["commits"], len(signals), signals[-1]["visible_sequence"] if signals else 0,
        ]

    feed.stale_changed.connect(trigger)
    rows = [read()]
    # 默认只控制通道得知的当前时刻，提交、超时处理和信号均走原实现。
    # 使用真实定时器重放时不干预时钟，另行保存实测时序。
    current = monotonic_ns()
    with ExitStack() as stack:
        if not live:
            stack.enter_context(patch.object(channel, "monotonic_ns", lambda: current))
            stack.enter_context(patch.object(feed._inbox, "_clock", lambda: current))
        for event in events:
            if event == "sample":
                k = rows[-1][0] + 1
                if not in_worker(lambda: feed.post([[0, k]], sequence=k)):
                    raise AssertionError("有效的连续快照被拒绝")
                APP.sendPostedEvents(feed, QEvent.MetaCall)
            elif event == "silence":
                if rows[-1][0] and not rows[-1][4]:
                    if live:
                        wait_for_scene(lambda: feed.status()["stale"], "断流计时器", timeout_ms=8000)
                    else:
                        current += (delay + 1) * 1_000_000
                        feed._timeout()
            elif event in ("pause", "resume"):
                feed.set_paused(event == "pause")
            elif event in ("auto", "manual", "follow"):
                auto_pause = event == "auto"
                auto_resume = event != "manual"
            else:
                raise ValueError(f"未知通道事件 {event}")
            rows.append(read())
    return dict(states=rows, clock="real" if live else "controlled",
                applied=[[s["commits"], s["visible_sequence"]] for s in notifications()],
                stale=[changes.at(i)[0] for i in range(changes.count())])


def violates(row):
    accepted, _, visible, paused, _, _, _, commits, count, last = row
    return commits != count or last != visible or (not paused and accepted != visible)
