# -*- coding: utf-8 -*-
"""按真实显示时刻统计样本年龄。冻结保留原始时刻，缺测、异步时钟和换段独立记账。"""

from __future__ import annotations

from collections import Counter
import csv
from math import ceil

import numpy as np

MS = 1_000_000
NS = 1000*MS


def periods(values):
    numbers = np.asarray(values, dtype=np.int64)
    if not len(numbers):
        return dict(count=0)
    if numbers.min() < 0:
        raise ValueError("时间顺序错误")
    ordered = np.sort(numbers)
    result = {f"p{q}_ms": int(ordered[ceil(len(ordered)*q/100)-1])/MS for q in (50, 95, 99)}
    return dict(count=len(numbers), mean_ms=float(numbers.mean()/MS), max_ms=int(ordered[-1])/MS, **result)


def new_content(rows, events, start, stop):
    """按单交换链内的有效画面标识过滤重复刷新。截取边界时保留预热期最后一帧。"""
    previous = first = None
    active, late = [], []
    last_time = -1
    for display, index in events:
        target = rows[index]["targets"].get("spatial")
        if target is None:
            continue
        if display <= last_time:
            raise ValueError("实显时刻未严格递增")
        last_time = display
        state = target["state"]
        if previous == target["version"]:
            continue
        if previous is not None and target["version"] < previous:
            raise ValueError("内容版本倒退")
        previous = target["version"]
        entry = dict(display_ns=display, row=index, **state)
        if display < start:
            first = entry
        elif display < stop:
            active.append(entry)
        else:
            late.append(entry)
    timestamps = [entry["display_ns"] for entry in active]
    intervals = np.diff([start, *timestamps, stop])
    stats = dict(frames=len(active), fps=len(active)*NS/(stop-start), intervals=periods(intervals),
                 initial_available=bool(first), after_stop=len(late), gaps_100_ms=int((intervals >= 100*MS).sum()))
    joined = [dict(first, display_ns=start)] if first and (not active or timestamps[0] > start) else []
    return joined+active, late, stats


def age_stats(samples, start, stop, key, threshold_ms):
    """计算显示年龄在整个时间区间的分布，严格纳入最后一帧的停留时间。"""
    if stop <= start:
        raise ValueError("无观测区间")
    limit = int(threshold_ms*MS)
    spans = []
    gaps = []
    unknown = 0
    previous = scope = None
    over = streak = longest = 0
    gap = start
    if samples and samples[0]["display_ns"] < start:
        raise ValueError("尚未裁剪到观测起点")
    for i, row in enumerate(samples):
        stamp = row.get(key)
        begin = row["display_ns"]
        end = samples[i+1]["display_ns"] if i+1 < len(samples) else stop
        if begin < start or begin >= end or end > stop:
            raise ValueError("实显时刻错误")
        if row.get("scope") != scope:
            previous, scope, streak = None, row.get("scope"), 0
        if stamp is None or not row.get("synchronized", True):
            if not row.get("synchronized", True):
                unknown += end-begin
            if gap is None:
                gap = begin
            streak = 0
            continue
        if not 0 <= stamp <= begin or previous is not None and stamp < previous:
            raise ValueError("同一时钟分段内采样倒退或晚于实显")
        previous = stamp
        if gap is not None and gap < begin:
            gaps.append([gap-start, begin-start])
        gap = None
        lo, hi = begin-stamp, end-stamp
        spans.append((lo, hi))
        if lo < limit:
            streak = 0
        expired = max(0, hi-max(lo, limit))
        over += expired
        streak += expired
        longest = max(longest, streak)
    if gap is not None:
        gaps.append([gap-start, stop-start])
    observed = sum(b-a for a, b in spans)
    missing = sum(b-a for a, b in gaps)
    if observed+missing != stop-start:
        raise ValueError("可用与缺失区间不完整")
    result = dict(available_ms=observed/MS, unavailable_ms=missing/MS, unsynchronized_ms=unknown/MS,
                  gaps_ns=gaps, recovered=len([b for a, b in gaps if b < stop-start]),
                  longest_unavailable_ms=max((b-a for a, b in gaps), default=0)/MS)
    if not spans:
        return result
    bounds = np.asarray(spans, dtype=np.int64)
    peak = int(bounds[:, 1].max())

    def quantile(percent):
        left, right = 0, peak
        while left < right:
            middle = (left+right)//2
            portion = np.maximum(0, np.minimum(middle, bounds[:, 1])-bounds[:, 0])
            if int(portion.sum())*100 < observed*percent:
                left = middle+1
            else:
                right = middle
        return left/MS

    result.update(p50_ms=quantile(50), p95_ms=quantile(95), p99_ms=quantile(99), max_ms=peak/MS,
                  threshold_ms=threshold_ms, stale_time_percent=100*over/observed,
                  max_continuous_stale_ms=longest/MS)
    return result


def responsiveness(inputs, displayed, start, stop):
    """每次输入追至首个覆盖其修订的画面。合并的中间状态另记。"""
    outcomes, latencies = Counter(), []
    cursor = 0
    for event in inputs:
        when, revision = event["input_ns"], event["camera_revision"]
        if not start <= when < stop:
            continue
        while cursor < len(displayed) and displayed[cursor]["display_ns"] < when:
            cursor += 1
        index = cursor
        while index < len(displayed) and displayed[index]["camera_revision"] < revision:
            index += 1
        if index >= len(displayed) or displayed[index]["scope"] != event["scope"]:
            outcomes["unseen"] += 1
            continue
        sample = displayed[index]
        if sample["camera_revision"] == revision:
            outcomes["exact"] += 1
        else:
            outcomes["covered_by_later_revision"] += 1
        latencies.append(sample["display_ns"]-when)
    return dict(periods(latencies), outcomes=dict(outcomes))


def table(path, data, fields=None):
    if fields is None:
        fields = tuple(dict.fromkeys(k for row in data for k in row))
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(data)
