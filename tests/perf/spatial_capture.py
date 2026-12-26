# -*- coding: utf-8 -*-
"""空间验收的设备、进程显存与实显追踪。只读取本测试进程的图形资源。"""

from __future__ import annotations

import ctypes as ct
from ctypes import wintypes
from contextlib import nullcontext
from datetime import datetime
import json
import os
import platform
import subprocess
import sys
from threading import Event, Thread
from time import perf_counter_ns as now

import numpy as np
from PySide6 import __version__
from PySide6.QtCore import QEventLoop, QTimer, Qt, qVersion

from tests.perf.medical_capture import Recorder, identity
from tests.perf.medical_display import NS, UHD, match, save
from tests.perf.native_screen import read_window_client
from tests.perf.presentmon_service import trace
from tests.perf.qt_frame_probe import EventStats, device_info
from tests.perf.run_realtime import process_sample
from tests.perf.spatial_freshness import table


class _Value(ct.Structure):
    _fields_ = [("status", wintypes.DWORD), ("amount", ct.c_longlong)]


class _Item(ct.Structure):
    _fields_ = [("name", wintypes.LPWSTR), ("data", _Value)]


class VideoMemory:
    """Windows WDDM 每进程各适配器的专用与共享用量。没有读数就留空。"""

    def __init__(self):
        self.pid = f"pid_{os.getpid()}_"
        self.fields = {}
        self.query = wintypes.HANDLE()
        if sys.platform != "win32":
            return
        api = ct.WinDLL("pdh")
        self.api = api
        api.PdhOpenQueryW.argtypes = (wintypes.LPCWSTR, ct.c_size_t, ct.POINTER(wintypes.HANDLE))
        api.PdhAddEnglishCounterW.argtypes = (wintypes.HANDLE, wintypes.LPCWSTR, ct.c_size_t, ct.POINTER(wintypes.HANDLE))
        api.PdhCollectQueryData.argtypes = (wintypes.HANDLE,)
        api.PdhCloseQuery.argtypes = (wintypes.HANDLE,)
        api.PdhGetFormattedCounterArrayW.argtypes = (wintypes.HANDLE, wintypes.DWORD, ct.POINTER(wintypes.DWORD),
                                                     ct.POINTER(wintypes.DWORD), ct.c_void_p)
        if api.PdhOpenQueryW(None, 0, ct.byref(self.query)):
            return
        for name in ("Dedicated", "Shared"):
            key = rf"\GPU Process Memory(*)\{name} Usage"
            handle = wintypes.HANDLE()
            if not api.PdhAddEnglishCounterW(self.query, key, 0, ct.byref(handle)):
                self.fields[name.lower()+"_bytes"] = handle

    def sample(self):
        result = {}
        if not self.fields or self.api.PdhCollectQueryData(self.query):
            return result
        for key, handle in self.fields.items():
            size, n = wintypes.DWORD(), wintypes.DWORD()
            get = self.api.PdhGetFormattedCounterArrayW
            get(handle, 0x400, ct.byref(size), ct.byref(n), None)
            if not 0 < size.value < 64 << 20:
                continue
            buf = ct.create_string_buffer(size.value)
            if get(handle, 0x400, ct.byref(size), ct.byref(n), buf) or n.value*ct.sizeof(_Item) > size.value:
                continue
            entries = ct.cast(buf, ct.POINTER(_Item))
            values = [entries[i].data.amount for i in range(n.value) if entries[i].name.startswith(self.pid)
                      and entries[i].data.status in (0, 1)]
            if values:
                result[key] = sum(values)
        return result

    def close(self):
        if self.query:
            self.api.PdhCloseQuery(self.query)
            self.query = None


def native_threads():
    """计算本进程中的系统线程，包含 Qt 与图形驱动的线程。缺读数时保留空值。"""
    if sys.platform == "win32":
        class ThreadEntry(ct.Structure):
            _fields_ = [(key, wintypes.DWORD) for key in
                        ("dwSize", "cntUsage", "id", "owner", "base", "delta", "flags")]
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        snapshot = kernel.CreateToolhelp32Snapshot
        snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
        snapshot.restype = wintypes.HANDLE
        first, step = kernel.Thread32First, kernel.Thread32Next
        first.argtypes = step.argtypes = wintypes.HANDLE, ct.POINTER(ThreadEntry)
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = snapshot(4, 0)
        if handle == wintypes.HANDLE(-1).value:
            return None
        try:
            pid = os.getpid()
            entry = ThreadEntry(dwSize=ct.sizeof(ThreadEntry))
            ok = first(handle, ct.byref(entry))
            count = 0
            while ok:
                count += int(entry.owner == pid)
                entry.dwSize = ct.sizeof(ThreadEntry)
                ok = step(handle, ct.byref(entry))
            return count or None
        finally:
            kernel.CloseHandle(handle)
    if os.path.isdir("/proc/self/task"):
        return len(os.listdir("/proc/self/task"))
    return None


class Resources(Thread):
    """测试线程每秒独立采样，避免在窗口更新区间内同步查询性能计数器。"""

    def __init__(self):
        super().__init__(name="spatial-resources", daemon=True)
        self.stop = Event()
        self.rows = []
        self.problem = ""

    def run(self):
        video = None
        try:
            video = VideoMemory()
            while True:
                self.rows.append(dict(at_ns=now(), threads=native_threads(), **process_sample(), **video.sample()))
                if self.stop.wait(1):
                    break
        except Exception as error:
            self.problem = str(error)
        finally:
            if video is not None:
                video.close()

    def finish(self):
        self.stop.set()
        self.join(timeout=5)
        if self.is_alive():
            self.problem = "进程资源采样线程未退出"
        return self.rows


def hardware():
    if sys.platform != "win32":
        return dict(cpu=platform.processor())
    script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8\n"
              "$machine=Get-CimInstance Win32_ComputerSystem\n"
              "[pscustomobject]@{cpu=(Get-CimInstance Win32_Processor).Name;"
              "memory=$machine.TotalPhysicalMemory;power=(powercfg.exe /getactivescheme);"
              "graphics=@(Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion,CurrentRefreshRate)}"
              " | ConvertTo-Json -Depth 3 -Compress")
    data = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                                   timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
    return json.loads(data.decode("utf-8-sig"))


def environment(app, theme, screen, inputs):
    if __version__ != "6.12.0":
        raise ValueError("测试须使用仓库锁定的 PySide6 6.12.0")
    return dict(**identity(), **hardware(), python=platform.python_version(), pyside=__version__, qt=qVersion(),
                os=platform.platform(), numpy=np.__version__, platform=app.platformName(), dpr=screen.devicePixelRatio(),
                screen=screen.name(), hz=screen.refreshRate(), theme=theme, logical=screen.geometry().size().toTuple(),
                physical=(screen.geometry().size()*screen.devicePixelRatio()).toTuple(),
                command=subprocess.list2cmdline([sys.executable, *sys.argv]),
                local_time=datetime.now().astimezone().isoformat(), workload=inputs.spec, seed_data=inputs.source,
                seed_hash=inputs.source_hash, adapter_hint=os.getenv("QT_D3D_ADAPTER_INDEX"),
                window="passive, bottom, occlusion unknown", pid=os.getpid())


def device(view):
    if view.backend != "rhi" or view.diagnostics()["failure"]:
        raise ValueError(f"未获得真实视口 {view.diagnostics()['failure']}")
    asset = device_info(view._surface)
    if asset["target_pixels"] != (view.size()*view.devicePixelRatioF()).toTuple():
        raise ValueError("物理像素与渲染目标不一致")
    return asset


def capture(window, name):
    image = read_window_client(window)
    if image.isNull() or not image.save(str(name)):
        raise RuntimeError("无法读取原生窗口客户区")
    data = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
    samples = data[::4, :image.width()*4].reshape(-1, 4)[::4, :3]
    return dict(physical=image.size().toTuple(), std=float(samples.std()),
                black=float((samples.max(axis=1) < 5).mean()))


def observe(app: Recorder, window, directory, scene, seconds, warmup, *, external=True):
    """按窗口更新区间匹配系统呈现。预热和排空只用于建立首尾边界。"""
    log = []
    problems = []
    clock = dict(api=None, pid=os.getpid(), clock="perf_counter_ns")
    images = {}
    images["before"] = capture(window, directory/"before.png")
    resources = Resources()
    loop = QEventLoop()
    end = QTimer()
    end.setTimerType(Qt.PreciseTimer)
    end.setSingleShot(True)
    end.timeout.connect(loop.quit)
    profiler = EventStats()
    shown = []
    app.maximum = 0
    rows = []
    resources.start()
    try:
        with trace() if external else nullcontext() as query:
            if query:
                clock.update(qpc_hz=query.frequency, api=query.revision, tick_ns=(NS+query.frequency-1)//query.frequency)
            app.window, app.errors, app.maximum = window, [], 0
            app.profiler = profiler
            origin = now()
            start = origin+round(warmup*NS)
            stop = start+round(seconds*NS)
            clock.update(origin_ns=origin, start_ns=start, stop_ns=stop)
            app.start_ns, app.end_ns, app.rows = start, stop, rows
            try:
                end.start(round(1000*(warmup+seconds))+900)
                scene.launch(origin, start, stop)
                loop.exec()
            finally:
                end.stop()
                app.profiler = app.rows = app.window = None
                scene.conclude()
            finished = now()
            clock["finished_ns"] = finished
            problems.extend(app.errors)
            if finished < stop:
                problems.append("测量提前终止")
            if query:
                try:
                    query.finish(window, finished)
                except RuntimeError as error:
                    problems.append(str(error))
                shown, issues = match(rows, query.frames(), query.frequency, start, stop, directory/"display.csv")
                problems.extend(issues)
            else:
                problems.append("本轮未接入平台实显观测")
    finally:
        samples = resources.finish()
        if resources.problem:
            problems.append(resources.problem)
        table(directory/"resources.csv", samples)
        save(directory/"clock_alignment.json", clock)
        for i, event in enumerate(rows):
            target = event["targets"].get("spatial")
            log.append(dict(row=i, begin_ns=event["begin"], end_ns=event["end"],
                            content_version=target["version"] if target else None, **(target["state"] if target else {})))
        table(directory/"events.csv", log)
        save(directory/"slow.json", dict(peak_ns=app.maximum, slow=profiler.events))
    images["after"] = capture(window, directory/"after.png")
    if not window.isVisible() or window.isMinimized() or not window.windowHandle().isExposed():
        problems.append("窗口未实际暴露")
    if any(info["physical"] != UHD or info["std"] < 1 or info["black"] > .99 for info in images.values()):
        problems.append("客户区尺寸异常、空白或黑帧")
    return dict(issues=sorted(set(problems)), images=images, max_event_ms=app.maximum/1.e6,
                resources={k: max((r[k] for r in samples if k in r and r[k] is not None), default=None)
                           for k in ("working_set", "private_bytes", "dedicated_bytes", "shared_bytes",
                                     "handles", "gdi_objects", "user_objects")}), rows, shown, clock
