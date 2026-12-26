# -*- coding: utf-8 -*-
"""持续流的有界测试记录。原始事件异步落盘，采集结束后再展开统计。"""

from __future__ import annotations

import csv
from queue import Full, Queue
from threading import Thread

import numpy as np

from tests.perf.spatial_freshness import periods, NS


class Journal(Thread):
    """一个生产者和一条写线程。任何队列溢出或写盘错误都让本轮失败。"""

    def __init__(self, dest, names, *, size=512, capacity=32):
        super().__init__(name="spatial-"+dest.stem, daemon=True)
        self.buffer = []
        self.dest = dest
        self.names = tuple(names.split())
        self.size = size
        self.batches = Queue(maxsize=capacity)
        self.error = None
        self.count = 0
        self.peak = 0
        self.start()

    def run(self):
        try:
            with self.dest.open("x", newline="", encoding="utf-8") as output:
                writer = csv.DictWriter(output, self.names)
                writer.writeheader()
                while (batch := self.batches.get()) is not None:
                    writer.writerows(batch)
                    output.flush()
        except Exception as exc:
            self.error = exc

    def append(self, row):
        if self.error is not None:
            raise RuntimeError("测试日志不可写") from self.error
        self.buffer.append(row)
        self.count += 1
        if len(self.buffer) >= self.size:
            try:
                self.batches.put_nowait(self.buffer)
            except Full as exc:
                self.error = exc
                raise RuntimeError("证据队列溢出") from exc
            self.peak = max(self.peak, self.batches.qsize())
            self.buffer = []

    def close(self):
        if self.buffer and self.is_alive():
            self.batches.put(self.buffer, timeout=10)
            self.buffer = []
        if self.is_alive():
            self.batches.put(None, timeout=10)
        self.join(timeout=10)
        if self.error or self.is_alive():
            raise RuntimeError("采集日志缺失") from self.error

    def read(self):
        if self.is_alive():
            raise RuntimeError("仍在采集")
        with self.dest.open("r", encoding="utf-8", newline="") as src:
            yield from csv.DictReader(src)


def analyze(source, rendered, alerts, start, stop):
    """按原始序号归属首个有效绘制。发布失败、被合并和临近截止的晚帧分别记录。"""
    issues = []
    first = last = 0
    sent = {}
    expected = []
    scans = deltas = 0
    for row in source.read():
        t = int(row["sample_ns"])
        if t < start or t >= stop:
            continue
        sequence = int(row["sequence"])
        if first and sequence != last+1:
            issues.append("生产序号不连续")
        if not first:
            first = sequence
        last = sequence
        if row["published"] != "True":
            issues.append("遥测发布失败")
        sent[sequence] = int(row.get("received_ns") or row["source_start_ns"])
        if row["alert"]:
            expected.append(int(row["alert"]))
        scans += int(bool(row["scan"]))
        deltas += int(bool(row["delta"]))
    if not sent:
        issues.append("未收到有效输入")
    actual = [int(row["sequence"]) for row in alerts.read()]
    if expected != actual:
        issues.append("告警丢失、重复或顺序错误")
    previous = completed = late = 0
    delays = []
    for row in rendered.read():
        sequence = int(row["sequence"])
        if sequence < previous:
            issues.append("绘制序号倒退")
        if sequence == previous or sequence not in sent:
            continue
        previous = sequence
        painted = int(row["recorded_ns"])
        delays.append(painted-sent[sequence])
        completed += 1
        late += int(painted >= stop)
    return dict(issued=len(sent), first=first, last=last, scans=scans, deltas=deltas, painted=completed,
                combined_or_missing=len(sent)-completed, late=late, alerts=len(expected), received=len(actual),
                receive_to_recorded=periods(delays), issues=sorted(set(issues)))


def stability(rows, start, stop):
    """对比热身结束后的首尾两段，保留每一秒的原始资源采样供复查。"""
    length = (stop-start)/NS
    skip = min(180, length*.2)
    width = min(300, length*.2)
    steady = [r for r in rows if start+skip*NS <= r["at_ns"] < stop]
    initial = [r for r in steady if r["at_ns"] < start+(skip+width)*NS]
    final = [r for r in steady if r["at_ns"] >= stop-width*NS]

    def stat(part, key):
        a = [r[key] for r in part if r.get(key) is not None]
        return float(np.median(a)) if a else None

    fields = ["working_set", "private_bytes", "dedicated_bytes", "shared_bytes", "handles", "gdi_objects",
              "user_objects", "threads"]
    result = {}
    for key in fields:
        a = stat(initial, key)
        b = stat(final, key)
        result[key] = dict(first=a, last=b, delta=b-a if a is not None and b is not None else None,
                           peak=max((r[key] for r in rows if r.get(key) is not None), default=None))
    return dict(window_s=width, skip_s=skip, samples=len(steady), metrics=result)
