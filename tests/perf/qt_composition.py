# -*- coding: utf-8 -*-
"""仅在同窗 Canvas 诊断中分开记录控件绘制、合成起点与 Qt 提交。"""

from collections import defaultdict
from contextlib import contextmanager
import math
import re
from statistics import fmean
import sys
import time

from PySide6.QtCore import QEvent, qInstallMessageHandler

from .qt_frame_probe import ProfiledApplication


# Qt 的调试输出用于定位合成起点。只解析更新区域，不保存窗口标题、对象地址或日志原文。
_REGION = re.compile(r"^QRegion\((?:size=\d+, bounds=\()?-?\d+,-?\d+ (\d+)x(\d+)\)")


def region_bounds(message):
    """返回更新区域外接矩形的逻辑尺寸。无法识别的格式绝不视为空区域。"""
    region = message.removeprefix("Composing and flushing ").split(" of ", 1)[0]
    if region == "QRegion(null)":
        return 0, 0
    match = _REGION.match(region)
    if not match:
        return None
    return int(match[1]), int(match[2])


def summarize(rows):
    """按同一更新请求内实际画过的控件分组，嵌套事件耗时不能直接加总。"""
    groups = defaultdict(list)
    rejected = 0
    for row in rows:
        start, compose, submit, end = (row.get(key) for key in ("start", "compose", "submit", "end"))
        if (row.get("invalid") or row.get("bounds") is None
                or not all(t is not None and math.isfinite(t) for t in (start, compose, submit, end))
                or not start <= compose <= submit <= end):
            rejected += 1
            continue
        names = row["paint_ms"]
        group = "+".join(sorted(names)) or "none"
        groups[group].append(row)
    result = {}
    for group, records in sorted(groups.items()):
        result[group] = {
            "count": len(records),
            "mean_to_submit_ms": 1000 * fmean(r["submit"] - r["start"] for r in records),
            "mean_after_compose_ms": 1000 * fmean(r["submit"] - r["compose"] for r in records),
            "mean_bounds_area": fmean(w * h for w, h in (r["bounds"] for r in records)),
            "mean_paint_ms": {name: fmean(r["paint_ms"][name] for r in records)
                              for name in sorted(records[0]["paint_ms"])},
        }
    return {"requests": len(rows), "unmatched": rejected, "groups": result}


class CompositionApplication(ProfiledApplication):
    """只观察本轮指定窗口。用左图提交时间配对，一次更新至多计一条。"""

    _target = None
    _current = None
    _trace = None

    def watch(self, target, widgets):
        self._target = target
        # 持有控件的 Python 包装，避免 viewport() 的临时对象被回收后复用地址。
        self._names = {w: name for name, w in widgets.items()}

    @contextmanager
    def recording(self):
        def on_message(kind, context, message):
            if (context.category == "qt.qpa.backingstore"
                    and message.startswith("Composing and flushing ")):
                row = self._current
                if row is not None:
                    if "compose" in row:
                        row["invalid"] = True
                    row["compose"] = time.perf_counter()
                    row["bounds"] = region_bounds(message)
            elif previous is not None:
                previous(kind, context, message)
            else:
                print(message, file=sys.stderr)

        previous = None
        previous = qInstallMessageHandler(on_message)
        try:
            yield
        finally:
            qInstallMessageHandler(previous)
            self._target = self._trace = self._current = None
            self._names.clear()

    def start_trace(self):
        self._trace = []
        self._overflow = False

    def submit(self, stamp):
        row = self._current
        if row is not None:
            if "submit" in row:
                row["invalid"] = True
            row["submit"] = stamp

    def finish_trace(self):
        trace, self._trace = self._trace, None
        summary = summarize(trace)
        summary["overflow"] = self._overflow
        return trace, summary

    def notify(self, receiver, event):
        if self._trace is None:
            return super().notify(receiver, event)
        row = self._current
        if receiver is self._target and event.type() == QEvent.UpdateRequest:
            if row is not None:
                row["invalid"] = True
            if len(self._trace) >= 65536:
                self._overflow = True
                return super().notify(receiver, event)
            current = {"start": time.perf_counter(), "paint_ms": {}, "invalid": row is not None}
            self._trace.append(current)
            self._current = current
            try:
                return super().notify(receiver, event)
            finally:
                current["end"] = time.perf_counter()
                self._current = row
        if row is not None and event.type() == QEvent.Paint:
            name = self._names.get(receiver)
            if name is not None:
                started = time.perf_counter()
                try:
                    return super().notify(receiver, event)
                finally:
                    times = row["paint_ms"]
                    times[name] = times.get(name, 0.0) + 1000 * (time.perf_counter() - started)
        return super().notify(receiver, event)
