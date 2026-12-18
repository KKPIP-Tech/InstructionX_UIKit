# -*- coding: utf-8 -*-
"""独立进程记录 Windows 系统内存压力，可选按 PID 关联指定测试进程。

使用 Python perf_counter 和测试报告对齐。采样不访问进程命令行、文件
或窗口内容。硬缺页可能来自文件映射。缺少指标时留空，不把缺失当作零。
"""

import argparse
import csv
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import math
import os
from pathlib import Path
import sys
import time


COUNTERS = {
    "available_mib": r"\Memory\Available MBytes",
    "commit_bytes": r"\Memory\Committed Bytes",
    "limit_bytes": r"\Memory\Commit Limit",
    "nonpaged_bytes": r"\Memory\Pool Nonpaged Bytes",
    "paged_bytes": r"\Memory\Pool Paged Bytes",
    "page_reads_sec": r"\Memory\Page Reads/sec",
    "pages_in_sec": r"\Memory\Pages Input/sec",
    "pages_out_sec": r"\Memory\Pages Output/sec",
    "disk_queue": r"\LogicalDisk(_Total)\Avg. Disk Queue Length",
    "disk_read_ms": r"\LogicalDisk(_Total)\Avg. Disk sec/Read",
    "disk_read_bytes_sec": r"\LogicalDisk(_Total)\Disk Read Bytes/sec",
    "cpu_percent": r"\Processor(_Total)\% Processor Time",
    "paging_file_percent": r"\Paging File(_Total)\% Usage",
}


class _FormattedCounter(ctypes.Structure):
    _fields_ = [("status", wintypes.DWORD), ("value", ctypes.c_double)]


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD),
                ("physical", ctypes.c_ulonglong), ("available", ctypes.c_ulonglong),
                ("pagefile", ctypes.c_ulonglong), ("free_pagefile", ctypes.c_ulonglong),
                ("virtual", ctypes.c_ulonglong), ("available_virtual", ctypes.c_ulonglong),
                ("extended", ctypes.c_ulonglong)]


class SystemCounters:
    """使用英文计数器路径，系统显示语言不影响读取。"""

    def __init__(self):
        self.query = wintypes.HANDLE()
        self.handles = {}
        pdh = ctypes.WinDLL("pdh")
        start = pdh.PdhOpenQueryW
        start.argtypes = [wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(wintypes.HANDLE)]
        add = pdh.PdhAddEnglishCounterW
        add.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, ctypes.c_size_t,
                        ctypes.POINTER(wintypes.HANDLE)]
        self._collect = pdh.PdhCollectQueryData
        self._collect.argtypes = [wintypes.HANDLE]
        self._get = pdh.PdhGetFormattedCounterValue
        self._get.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                              ctypes.POINTER(_FormattedCounter)]
        self._close = pdh.PdhCloseQuery
        self._close.argtypes = [wintypes.HANDLE]
        self._memory = ctypes.WinDLL("kernel32").GlobalMemoryStatusEx
        self._memory.argtypes = [ctypes.POINTER(_MemoryStatus)]
        self._memory.restype = wintypes.BOOL
        if start(None, 0, ctypes.byref(self.query)):
            raise RuntimeError("无法建立 Windows 性能计数查询")
        try:
            for name, path in COUNTERS.items():
                handle = wintypes.HANDLE()
                if not add(self.query, path, 0, ctypes.byref(handle)):
                    self.handles[name] = handle
            if self._collect(self.query):
                raise RuntimeError("系统性能计数器不可用")
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.query:
            self._close(self.query)
            self.query = None

    def sample(self):
        result = {}
        memory = _MemoryStatus()
        memory.length = ctypes.sizeof(memory)
        if self._memory(ctypes.byref(memory)):
            result["physical_bytes"] = memory.physical
            result["available_mib"] = memory.available / 2 ** 20
        if not self._collect(self.query):
            for name, handle in self.handles.items():
                item = _FormattedCounter()
                # PDH_FMT_DOUBLE 和 PDH_FMT_NOCAP100，保留按秒计算的真实速率。
                rc = self._get(handle, 0x200 | 0x8000, None, ctypes.byref(item))
                if not rc and item.status in (0, 1) and math.isfinite(item.value):
                    result[name] = item.value * (1000 if name.endswith("_ms") else 1)
        return result


class _ProcessPrefix(ctypes.Structure):
    """64 位 Windows 的进程统计前缀，仅按目标 PID 取累计硬缺页数。"""

    _fields_ = [("next", wintypes.ULONG), ("threads", wintypes.ULONG),
                ("private_ws", ctypes.c_int64), ("hard_faults", wintypes.ULONG),
                ("high_threads", wintypes.ULONG), ("cycle", ctypes.c_uint64),
                ("created", ctypes.c_int64), ("user", ctypes.c_int64),
                ("kernel", ctypes.c_int64), ("image", ctypes.c_byte * 16),
                ("priority", wintypes.LONG), ("pid", ctypes.c_size_t)]


class ProcessFaults:
    """只作诊断。系统接口或布局不匹配时，禁用该字段，其他指标继续采样。"""

    def __init__(self, pid):
        self.pid = pid
        self.created = None
        self._query = None
        if not pid or ctypes.sizeof(ctypes.c_void_p) != 8 or _ProcessPrefix.pid.offset != 80:
            return
        self._query = getattr(ctypes.WinDLL("ntdll"), "NtQuerySystemInformation", None)
        if self._query:
            self._query.argtypes = [wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG,
                                    ctypes.POINTER(wintypes.ULONG)]
            self._query.restype = wintypes.LONG
            self._buffer = ctypes.create_string_buffer(2 ** 20)

    def sample(self):
        if not self._query:
            return None
        size = wintypes.ULONG()
        rc = self._query(5, self._buffer, len(self._buffer), ctypes.byref(size))
        if rc & 0xffffffff == 0xc0000004 and 0 < size.value <= 32 * 2 ** 20:
            self._buffer = ctypes.create_string_buffer(size.value + 65536)
            rc = self._query(5, self._buffer, len(self._buffer), ctypes.byref(size))
        if rc or size.value > len(self._buffer):
            return None
        offset = 0
        while offset + ctypes.sizeof(_ProcessPrefix) <= size.value:
            info = _ProcessPrefix.from_buffer(self._buffer, offset)
            if info.pid == self.pid:
                if self.created is None:
                    self.created = info.created
                if self.created == info.created:
                    return info.hard_faults
                return None
            if info.next < ctypes.sizeof(_ProcessPrefix):
                break
            offset += info.next
        return None


def run(output, seconds, interval, pid=None, control=None):
    counters = SystemCounters()
    try:
        faults = ProcessFaults(pid)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8", newline="") as stream:
            columns = ["utc", "time", "span", "read_ms", "physical_bytes", *COUNTERS,
                       "pid", "process_hard_faults"]
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            start = previous = last_flush = time.perf_counter()
            if control is not None:
                print("就绪", flush=True)
            while True:
                if control is not None:
                    done = control.wait(interval)
                else:
                    time.sleep(interval)
                    done = False
                begin = time.perf_counter()
                hard = faults.sample()
                data = counters.sample()
                now = time.perf_counter()
                writer.writerow({
                    "utc": datetime.now(timezone.utc).isoformat(), "time": now,
                    "span": now - previous, "read_ms": 1000 * (now - begin), **data,
                    "pid": pid, "process_hard_faults": hard,
                })
                if now - last_flush >= 1:
                    stream.flush()
                    last_flush = now
                previous = now
                if done or (seconds is not None and now - start >= seconds):
                    break
    finally:
        counters.close()


def main():
    import threading

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=90)
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--pid", type=int)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--controlled", action="store_true", help="由测试脚本通过标准输入控制结束")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("系统计数器诊断仅适用于 Windows")
    if (not math.isfinite(args.interval) or args.interval < 0.1
            or not math.isfinite(args.seconds) or args.seconds <= 0
            or (args.pid is not None and args.pid <= 0)):
        parser.error("时长与进程号必须为正，采样间隔至少 0.1 秒")
    if args.output.exists():
        parser.error("报告已存在，请保留原始记录并指定新路径")
    control = None
    if args.controlled:
        control = threading.Event()

        def stop_on_input():
            try:
                os.read(sys.stdin.fileno(), 1)
            finally:
                control.set()

        threading.Thread(target=stop_on_input, daemon=True).start()
    run(args.output, None if args.controlled else args.seconds, args.interval, args.pid, control)


if __name__ == "__main__":
    main()
