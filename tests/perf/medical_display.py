# -*- coding: utf-8 -*-
"""把目标窗口更新与系统实际呈现配对。单一时钟域，保留无法关联的事件。"""

from bisect import bisect_left
from math import isfinite
from pathlib import Path
import csv
import json

NS = 1_000_000_000
UHD = (3840, 2160)


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, allow_nan=False,
                                     separators=(",", ":")) + "\n", encoding="utf8")


def project(raw, frequency):
    """由 PresentMon 原始计数与显示等待重建显示时刻。绝不按接近程度匹配。"""
    chain, qpc, delay, duration, dropped, mode, interval, kind = raw
    present = qpc * NS // frequency
    if dropped:
        return present, None
    if (kind not in (0, 1, 2) or not isfinite(delay) or delay < 0 or
            not isfinite(duration) or duration <= 0):
        raise ValueError("外部帧类型或显示时间不可用")
    return present, present + round(delay * 1e6)


def match(rows, frames, frequency, start, stop, path):
    """每次 Present 只能落在一次主窗口 UpdateRequest 内，丢弃帧不沿用提交时刻。"""
    ends = [row["end"] for row in rows]
    if any(a["end"] > b["begin"] for a, b in zip(rows, rows[1:])):
        raise ValueError("主窗口更新必须互不重叠")
    chains, paired, events, issues = set(), set(), [], []
    previous = -1
    with Path(path).open("x", newline="", encoding="utf8") as handle:
        out = csv.writer(handle)
        out.writerow(("update", "present_ns", "display_ns", "swapchain", "present_qpc", "delay_ms",
                      "duration_ms", "dropped", "mode", "interval", "kind"))
        for raw in frames:
            try:
                present, display = project(raw, frequency)
            except ValueError as error:
                present = raw[1] * NS // frequency
                display = None
                if start <= present < stop:
                    issues.append(str(error))
            i = bisect_left(ends, present)
            index = i if i < len(rows) and rows[i]["begin"] <= present else None
            out.writerow((index, present, display, *raw))
            if not rows or not rows[0]["begin"] <= present <= ends[-1]:
                continue
            chains.add(raw[0])
            if present <= previous:
                issues.append("系统呈现次序异常")
            previous = present
            if index is None:
                if start <= present < stop:
                    issues.append("窗口更新区间外有未归属的呈现")
                continue
            if index in paired:
                issues.append("一个窗口更新对应多次呈现")
                continue
            paired.add(index)
            if display is not None:
                if events and display <= events[-1][0]:
                    issues.append("显示事件顺序异常")
                events.append((display, index))
    if len(chains) != 1:
        issues.append("未取得唯一交换链")
    missing = sum(i not in paired and bool(row["targets"]) and start <= row["begin"] < stop
                  for i, row in enumerate(rows))
    if missing:
        issues.append(f"{missing} 次目标区域内容更新找不到系统呈现")
    return events, sorted(set(issues))


def timeline(rows, events, target, start, stop):
    """首次可见的区域内容严格递增，主窗口其他控件的绘制不能替代。"""
    first = None
    last = -1
    visible = []
    for display, i in events:
        sample = rows[i]["targets"].get(target)
        if sample is None:
            continue
        version = sample["version"]
        if version < last:
            raise ValueError("内容版本发生倒退")
        if version == last:
            continue
        last = version
        item = [display - start, version]
        if display < start:
            first = item
        else:
            visible.append(item)
    if first is None:
        raise ValueError("观测开始前没有已显示的目标版本")
    return first, visible


def first_display(first, visible, arrivals, start, stop):
    """合并显示时，逐个块追到实际显示它的窗口，不允许跨出十秒历史。"""
    by_seq = {seq: (sample, queued) for seq, sample, queued in arrivals}
    if len(by_seq) != len(arrivals):
        raise ValueError("同一来源有重复的块序号")
    records = []
    previous = first[1] - 10
    for timestamp, end in (first, *visible):
        if end - previous > 10_000 or end <= previous or (end - previous) % 10:
            raise ValueError("不能证实中间完整数据块仍在可见窗内")
        for n in range(previous + 10, end + 1, 10):
            if n not in by_seq:
                raise ValueError("实际交付记录缺失")
            source, queued = by_seq[n]
            if source > queued or queued > start + timestamp:
                raise ValueError("采样、入队与首次显示的因果次序异常")
            records.append([n, source - start, queued - start, timestamp])
        previous = end
        if by_seq[end][0] >= stop:
            break
    if records[-1][1] < stop - start - 10_000_000:
        raise ValueError("测量末段的块未排空")
    return records


def metrics(first, visible, duration):
    stamps = [time for time, seq in visible if 0 <= time < duration and seq > first[1]]
    points = [0, *stamps, duration]
    gaps = sorted(b-a for a, b in zip(points, points[1:]))
    return dict(updates=len(stamps), fps=len(stamps)*NS/duration, longest_ns=gaps[-1],
                p95_ns=gaps[(95*len(gaps)-1)//100], p99_ns=gaps[(99*len(gaps)-1)//100])
