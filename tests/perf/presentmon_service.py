# -*- coding: utf-8 -*-
"""可选的 Windows PresentMon 服务采样。只跟踪运行此脚本的进程。"""

from __future__ import annotations

import csv
import ctypes as ct
from contextlib import ExitStack, contextmanager
from math import isfinite
import os
from pathlib import Path
import struct
import sys
from time import perf_counter_ns

from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest


# Intel PresentMon v2.5.1，API 3.3.0。参考 README-Service.md 和下述版本的 C 接口。
# https://github.com/GameTechDev/PresentMon/blob/v2.5.1/IntelPresentMon/PresentMonAPI2/PresentMonAPI.h
_FIELDS = (
    ("swapchain", 1, "Q"), ("present_qpc", 77, "Q"), ("until_display_ms", 81, "d"),
    ("displayed_ms", 17, "d"), ("dropped", 16, "?"), ("present_mode", 20, "I"),
    ("sync_interval", 18, "i"), ("frame_type", 63, "I"),
)
_CAPACITY = 512


class _Element(ct.Structure):
    _fields_ = [("metric", ct.c_uint32), ("stat", ct.c_uint32), ("device", ct.c_uint32),
                ("index", ct.c_uint32), ("offset", ct.c_uint64), ("size", ct.c_uint64)]


def _check(func, *args):
    status = func(*args)
    if status:
        raise RuntimeError(f"PresentMon {func.__name__} 返回 {status}")


def _frequency():
    ticks = ct.c_longlong()
    if not ct.windll.kernel32.QueryPerformanceFrequency(ct.byref(ticks)) or ticks.value <= 0:
        raise RuntimeError("无法读取系统计数器频率")
    counter = ct.c_longlong()
    before = perf_counter_ns()
    if not ct.windll.kernel32.QueryPerformanceCounter(ct.byref(counter)):
        raise RuntimeError("无法读取系统计数器")
    after = perf_counter_ns()
    if not before-1000 <= counter.value*10**9//ticks.value <= after+1000:
        raise RuntimeError("系统计数器和 Python 时钟原点不一致")
    return ticks.value


class _Query:
    """进程内分批搬运二进制事件，解码、匹配和写文件均在计时之后。"""

    def __init__(self, cleanup):
        if sys.platform != "win32" or ct.sizeof(ct.c_void_p) != 8:
            raise RuntimeError("PresentMon 采样需要 Windows 64 位桌面")
        path = Path(os.environ["ProgramW6432"])/"Intel"/"PresentMonSharedService"/"PresentMonAPI2.dll"
        if not path.is_absolute() or not path.is_file():
            raise RuntimeError("本机未安装受支持的 PresentMon Shared Service")
        api = ct.CDLL(str(path))
        version = ct.create_string_buffer(40)
        _check(api.pmGetApiVersion, ct.byref(version))
        if struct.unpack_from("<HHH", version) != (3, 3, 0):
            raise RuntimeError("仅适配 PresentMon API 3.3.0，不能假定其他版本的指标编号兼容")
        self.revision = version.raw[28:36].rstrip(b"\0").decode("ascii")
        self.frequency = _frequency()
        self.pid = os.getpid()
        session, self.handle, size = ct.c_void_p(), ct.c_void_p(), ct.c_uint32()
        _check(api.pmOpenSession, ct.byref(session))
        cleanup.callback(_check, api.pmCloseSession, session)
        _check(api.pmStartTrackingProcess, session, self.pid)
        cleanup.callback(_check, api.pmStopTrackingProcess, session, self.pid)
        elements = (_Element*len(_FIELDS))(*(_Element(index) for _, index, _ in _FIELDS))
        _check(api.pmRegisterFrameQuery, session, ct.byref(self.handle), elements,
               ct.c_uint64(len(_FIELDS)), ct.byref(size))
        cleanup.callback(_check, api.pmFreeFrameQuery, self.handle)
        self.stride = size.value
        self.fields = []
        for element, (_, _, fmt) in zip(elements, _FIELDS):
            field = struct.Struct("<"+fmt)
            if element.size != field.size or element.offset+field.size > self.stride or self.stride > 1024:
                raise RuntimeError("服务返回的指标布局与头文件不兼容")
            self.fields.append((element.offset, field))
        self.consume = api.pmConsumeFrames
        self.buffer = ct.create_string_buffer(_CAPACITY*self.stride)
        self.chunks = []

    def drain(self):
        for _ in range(16):
            count = ct.c_uint32(_CAPACITY)
            _check(self.consume, self.handle, self.pid, self.buffer, ct.byref(count))
            if count.value > _CAPACITY:
                raise RuntimeError("无效的服务记录长度")
            if count.value:
                self.chunks.append(self.buffer[:count.value*self.stride])
            if count.value < _CAPACITY:
                return
        raise RuntimeError("未能在单次读取预算内清空记录，拒绝使用截断数据")

    def frames(self):
        for chunk in self.chunks:
            for i in range(0, len(chunk), self.stride):
                yield tuple(f.unpack_from(chunk, i+offset)[0] for offset, f in self.fields)

    def finish(self, window, stop):
        # 服务要到下一帧出现才能确认上一帧的显示时长。用计时区间外的重绘冲出尾帧。
        from PySide6.QtWidgets import QWidget
        for _ in range(3):
            window.update()
            # 不透明子控件铺满顶层时，单独重绘背景不会产生呈现。仅在观测区间后补刷。
            for child in window.findChildren(QWidget):
                if child.isVisible() and not child.visibleRegion().isEmpty():
                    child.update()
            QTest.qWait(80)
        deadline = perf_counter_ns()+5*10**9
        while perf_counter_ns() < deadline:
            self.drain()
            if self.chunks:
                offset, field = self.fields[1]
                chunk = self.chunks[-1]
                last = field.unpack_from(chunk, len(chunk)-self.stride+offset)[0]
                if last*10**9//self.frequency > stop:
                    return
            QTest.qWait(80)
        raise RuntimeError("未读到测量区间之后的 Present 事件，不能验证尾帧或该窗口没有可跟踪的交换链")


@contextmanager
def trace():
    """使用已安装的服务，不启动 ETW 会话、不修改权限或采样设置。"""
    with ExitStack() as cleanup:
        query = _Query(cleanup)
        timer = QTimer()
        timer.timeout.connect(query.drain)
        timer.start(400)
        cleanup.callback(timer.stop)
        yield query


def write_report(query, rows, result, path, stats):
    """只计入窗口更新区间内的唯一 Present，并用实际显示时刻计算新内容间隔。"""
    start, stop = result["start_ns"], result["stop_ns"]
    updates = [r for r in rows if r[6] and start <= r[4] <= r[6] <= stop]
    selected = []
    for frame in query.frames():
        chain, qpc, delay, duration, dropped, _, _, kind = frame
        present = qpc*10**9//query.frequency
        if not start <= present <= stop:
            continue
        if not dropped and (not isfinite(delay) or delay < 0 or not isfinite(duration) or duration <= 0):
            raise AssertionError("缺少有效的显示时间")
        # 未指定类型和应用帧可以关联。拒绝重复帧、插帧或其他无法确认的帧。
        if kind not in (0, 1, 2):
            raise AssertionError("出现非应用帧，须另行核实归属")
        display = None if dropped else present+round(delay*1.e6)
        selected.append((present, display, frame))
    if len({f[0] for _, _, f in selected}) != 1:
        raise AssertionError("进程在同一测量期内需要恰好一个交换链")
    if any(a[0] >= b[0] for a, b in zip(selected, selected[1:])):
        raise AssertionError("Present 次序异常")
    index = 0
    matched, shown, latencies = set(), [], []
    dropped = 0
    with path.open("x", newline="", encoding="utf8") as file:
        writer = csv.writer(file)
        writer.writerow(("sequence", "present_ns", "display_ns", *(x[0] for x in _FIELDS)))
        for present, display, frame in selected:
            while index < len(updates) and updates[index][6] < present:
                index += 1
            sequence = None
            if index < len(updates) and updates[index][4] <= present:
                row = updates[index]
                sequence = row[0]
                if sequence in matched:
                    raise AssertionError("一次更新对应多次 Present，无法唯一关联")
                matched.add(sequence)
                if display is not None:
                    shown.append(display)
                    latencies.append(display-row[2])
                else:
                    dropped += 1
            writer.writerow((sequence, present, display, *frame))
    if len(matched) != len(updates):
        raise AssertionError(f"有 {len(updates)-len(matched)} 次窗口更新没有对应的 Present 记录")
    if len(shown) < 2 or any(a >= b for a, b in zip(shown, shown[1:])):
        raise AssertionError("新内容显示样本不足或显示时刻逆序")
    gaps = [b-a for a, b in zip(shown, shown[1:])]
    # 不把测量后才呈现的尾帧纳入区间 FPS。计算帧间隔和延迟仍保留这些尾帧。
    in_window = sum(t <= stop for t in shown)
    result["presentmon"] = {
        "api": "3.3.0", "revision": query.revision, "frequency": query.frequency,
        "present_calls": len(selected), "updates": len(updates), "unmatched_updates": len(updates)-len(matched),
        "unmatched_presents": len(selected)-len(matched), "dropped_updates": dropped,
        "shown": len(shown), "shown_in_window": in_window,
        "displayed_fps": round(in_window*1.e9/(stop-start), 4),
        "input_to_display": stats(latencies), "period": stats(gaps),
        "gaps_100_ms": sum(gap >= 100_000_000 for gap in gaps),
        "modes": sorted({f[5] for _, _, f in selected}),
    }
