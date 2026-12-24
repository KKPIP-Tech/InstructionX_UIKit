# -*- coding: utf-8 -*-
"""使用合成计数器事件校验显示统计，不连接服务、不声称实机验收。"""

import csv
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.perf.presentmon_service import write_report
from tests.perf.run_instrument_stream import stats


class Query:
    frequency = 10**7
    revision = "test"

    def __init__(self, events):
        self.events = events

    def frames(self):
        return iter(self.events)


def frame(t, *, delay=4, lost=False, chain=22, kind=0):
    return (chain, t*10000, float("nan") if lost else delay,
            float("nan") if lost else 10, lost, 8, 1, kind)


def result(events):
    rows = [[n, 0, (t-2)*10**6, 0, t*10**6, 0, (t+5)*10**6, 0]
            for n, t in enumerate(range(10, 60, 10), 1)]
    report = dict(start_ns=10**6, stop_ns=56*10**6)
    with TemporaryDirectory() as temp:
        output = Path(temp)/"display.csv"
        write_report(Query(events), rows, report, output, stats)
        with output.open(newline="", encoding="utf8") as file:
            records = list(csv.DictReader(file))
    return report["presentmon"], records


def main():
    frames = [frame(0, chain=33), frame(12), frame(17), frame(22, lost=True),
              frame(32), frame(42), frame(52, delay=8), frame(60, chain=44)]
    pm, records = result(frames)
    assert pm["unmatched_updates"] == 0 and pm["unmatched_presents"] == 1
    assert pm["dropped_updates"] == 1 and pm["shown"] == 4 and pm["shown_in_window"] == 3
    assert pm["displayed_fps"] == round(3/.055, 4)
    assert pm["period"]["max_ms"] == 20 and pm["input_to_display"]["max_ms"] == 12
    assert [r["sequence"] for r in records] == ["1", "", "2", "3", "4", "5"]
    assert not records[2]["display_ns"] and records[2]["dropped"] == "True"
    for invalid in (frames[:4]+frames[5:], [frame(12, delay=30), frame(22), frame(32), frame(42), frame(52)]):
        try:
            result(invalid)
        except AssertionError:
            continue
        raise AssertionError("没有拦截缺失事件或显示顺序异常")
    for event in (frame(23), frame(22), frame(19), frame(27, chain=5), frame(27, kind=3),
                  frame(27, delay=float("nan")), frame(27, delay=-1), frame(26, delay=100, kind=50)):
        try:
            result([frame(12), frame(22), event, frame(32), frame(42), frame(52)])
        except AssertionError:
            continue
        raise AssertionError("没有拦截重复、逆序或无效事件")
    print("通过：逐序号匹配，计数器换算，额外帧、丢帧、尾帧、歧义、插帧及逆序拒绝。")


if __name__ == "__main__":
    main()
