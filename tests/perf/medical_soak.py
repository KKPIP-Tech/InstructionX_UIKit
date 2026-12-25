# -*- coding: utf-8 -*-
"""W01 连续输入与窗口容量检查。离屏时仅记录软件路径稳定性，无实际显示结果。"""

import argparse
import ctypes
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from threading import Event, Thread
from time import monotonic_ns, process_time

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6 import __version__
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication
from shiboken6 import delete
from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.medical import Channel, ClockMap, SignalBlock, SourceToken, WaveformView


def rss():
    if sys.platform == "win32":
        class Counters(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                        ("peak", ctypes.c_size_t), ("rss", ctypes.c_size_t),
                        ("other", ctypes.c_size_t * 6)]
        values = Counters()
        values.size = ctypes.sizeof(values)
        if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(values), values.size):
            return values.rss
    path = Path("/proc/self/statm")
    if path.exists():
        return int(path.read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    return None


def sha(branch):
    return subprocess.check_output(["git", "rev-parse", branch], text=True).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=28_800)
    ap.add_argument("--report", type=Path, required=True)
    options = ap.parse_args()
    if options.seconds < 1:
        ap.error("持续时间至少为 1 秒")
    app = QApplication([])
    ThemeManager.instance().apply(app)
    view = WaveformView()
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    view.setWindowFlag(Qt.WindowTransparentForInput)
    view.resize(960, 600)
    view.show()
    app.processEvents()
    token = SourceToken("mechanical-load", 1)
    channels = tuple(Channel(str(i), "u", 0.01) for i in range(16))
    # 合成整数斜坡用来校验样本身份和边界。它没有任何生理含义。
    data = ((np.arange(10)[:, None] + 7*np.arange(16)[None, :]) % 101).astype(np.int16)
    options.report.parent.mkdir(exist_ok=True, parents=True)
    log = options.report.open("x", encoding="utf8", buffering=1)

    def record(**values):
        print(json.dumps(values, ensure_ascii=False), file=log)

    record(source=sha("uniform_style"), test=sha("uniform_test"), qt=__version__,
           system=platform.platform(), platform=app.platformName(), seconds=options.seconds,
           size=[view.width(), view.height()], channels=16, rate=1000, block_ms=10, window_s=10,
           present=None, gpu=None, vram=None)
    errors = []
    finish = Event()
    submitted = 0
    started = monotonic_ns()
    push = view.bind_source(token, clock_map=ClockMap(0, started, 0), history_seconds=10, capacity=1000)
    view.set_window(10.)

    def produce():
        nonlocal submitted
        try:
            for n in range(options.seconds * 100):
                due = started + (n+1) * 10_000_000
                if finish.wait(max(0., (due - monotonic_ns()) / 1e9)):
                    return
                block = SignalBlock(token, channels, (data+n*10 % 101) % 101, 1000, n*10, n*10_000_000)
                if not push(block):
                    raise AssertionError("块被拒收")
                submitted = n+1
        except Exception as ex:
            errors.append(type(ex).__name__ + " " + str(ex))

    def abort(kind, value, traceback):
        errors.append(kind.__name__ + " " + str(value))
        app.exit(1)

    sys.excepthook = abort
    worker = Thread(target=produce, daemon=True)
    worker.start()
    samples = 0
    last_seen = last_report = max_rss = max_bytes = max_blocks = 0
    timer = QTimer(view)

    def check():
        nonlocal samples, last_seen, last_report, max_rss, max_bytes, max_blocks
        elapsed = (monotonic_ns() - started) / 1e9
        state = view.stream_status()["counters"]
        size = rss()
        max_rss = max(max_rss, size or 0)
        max_bytes = max(max_bytes, state["bytes"])
        max_blocks = max(max_blocks, state["blocks"])
        doc = view.document
        if doc is not None:
            seq = doc.blocks[-1].end_seq
            assert seq >= last_seen and len(doc.blocks) <= 1000
            assert len(view._series) == 16 and doc.token == token
            for i, series in enumerate(view._series.values()):
                sample = series.sample(len(series.times)-1)
                assert sample.sequence == seq-1 and sample.raw == (seq-1+7*int(sample.channel.key)) % 101
            last_seen = seq
            samples += 1
        if max_blocks > 1000 or any(state[k] for k in ("overflow", "rejected", "missing")):
            errors.append("容量或连续性异常")
        done = (submitted == options.seconds*100 and last_seen == submitted*10 and elapsed >= options.seconds)
        if elapsed > options.seconds+30 and not done:
            errors.append("末块未到达")
        if elapsed >= last_report+30 or not last_report or done or errors:
            record(elapsed_s=elapsed, cpu_s=process_time(), rss=size, peak_sampled_rss=max_rss,
                   peak_blocks=max_blocks, peak_bytes=max_bytes, submitted=submitted, seen=last_seen,
                   checks=samples, counters=state, state=view.input_state, done=done, errors=errors)
            last_report = elapsed
        if done or errors:
            app.exit(int(bool(errors)))

    timer.timeout.connect(check)
    timer.start(500)
    code = app.exec()
    timer.stop()
    finish.set()
    worker.join(5)
    view.clear()
    delete(view)
    app.processEvents()
    record(closed=True, rss=rss(), cpu_s=process_time(), errors=errors, exit_code=code)
    log.close()
    print("通过" if not code else "失败", "监测次数", samples, "提交块", submitted, "末序号上界", last_seen, errors)
    return code


if __name__ == "__main__":
    sys.exit(main())
