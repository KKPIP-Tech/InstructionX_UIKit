# -*- coding: utf-8 -*-
"""真实窗口，记录输入到 QWidget 绘制完成和每次窗口更新。无显示器呈现结论。"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from math import ceil
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np
from PySide6.QtCore import QEvent, QEventLoop, Qt, QTimer, qVersion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from InstructionX_UIKit import ThemeManager
from tests.perf.instrument_load import CASES, Load
from tests.perf.native_screen import read_window_client
from tests.perf.qt_frame_probe import EventStats, ProfiledApplication
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive
from tests.perf.run_realtime import process_sample


class App(ProfiledApplication):
    """仅关联本窗口新输入后的首次更新。忽略动画引发的重复绘制。"""

    target = None
    pending = None
    current = None

    def notify(self, receiver, event):
        if self.target is None:
            return super().notify(receiver, event)
        if receiver is self.target and event.type() == QEvent.UpdateRequest and self.current is None:
            row = self.pending
            if row is not None:
                self.current = row
                row[4] = perf_counter_ns()
                try:
                    return super().notify(receiver, event)
                finally:
                    if row[5]:
                        row[6] = perf_counter_ns()
                        if self.pending is row:
                            self.pending = None
                    self.current = None
        if self.current is not None and event.type() == QEvent.Paint and isinstance(receiver, QWidget):
            if receiver.window() is self.target:
                try:
                    return super().notify(receiver, event)
                finally:
                    self.current[5] = perf_counter_ns()
        return super().notify(receiver, event)


def stats(values):
    if not len(values):
        return {}
    ms = np.asarray(values, dtype=float)/1.e6
    p50, p95, p99 = np.percentile(ms, (50, 95, 99))
    return {key: round(float(value), 5) for key, value in (
        ("mean_ms", ms.mean()), ("p50_ms", p50), ("p95_ms", p95), ("p99_ms", p99), ("max_ms", ms.max()))}


def report(rows, start, stop, profiler):
    end = [row for row in rows if row[6] and start <= row[6] <= stop]
    seconds = (stop-start)/1.e9
    gaps = np.diff([r[6] for r in end])
    assert len(end) >= 2, "没有足够的新数据绘制结束事件"
    assert all(all(x <= y for x, y in zip(r, r[1:])) for r in end)
    return {
        "seconds": seconds, "sent": len(rows), "drawn": len(end),
        "coalesced": sum(not r[6] for r in rows), "draws_per_second": round(len(end)/seconds, 3),
        "workload": stats([r[2]-r[1] for r in rows]), "publish": stats([r[3]-r[2] for r in rows]),
        "paint": stats([r[5]-r[4] for r in end]), "update": stats([r[6]-r[4] for r in end]),
        "input_to_paint": stats([r[5]-r[2] for r in end]), "input_period": stats(np.diff([r[2] for r in rows])),
        "update_period": stats(gaps), "gaps_100_ms": int(np.count_nonzero(gaps >= 100_000_000)),
        "longest_event_ms": round(profiler.longest, 4), "slow_events": profiler.events,
        "presented_fps": None,
    }


def _capture(window, path):
    # Wayland 禁止把应用抓图标作系统回读，Windows 仅针对指定客户区。
    image = (read_window_client(window) if sys.platform == "win32" else window.grab().toImage())
    assert not image.isNull() and image.save(str(path))
    data = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(image.height(), -1, 4)
    assert data[:, :image.width(), :3].std() > 4
    return image.size().toTuple()


def _exercise(app, load, seconds, rate):
    timer = QTimer()
    timer.setTimerType(Qt.PreciseTimer)
    timer.setSingleShot(True)
    loop = QEventLoop()
    rows = []
    memory = [process_sample()]
    profiler = EventStats()
    start = perf_counter_ns()
    deadline = start+round(seconds*1.e9)

    def publish():
        now = perf_counter_ns()
        if now >= deadline:
            loop.quit()
            return
        n = len(rows)+1
        if now-start >= len(memory)*1_000_000_000:
            memory.append(process_sample())
        row = [n, perf_counter_ns(), 0, 0, 0, 0, 0]
        packet = load.payload(n)
        row[2] = perf_counter_ns()
        load.send(packet)
        row[3] = perf_counter_ns()
        rows.append(row)
        app.pending = row
        delay = (min(deadline, start+round(n*1.e9/rate))-perf_counter_ns()) if rate else 0
        timer.start(max(0, ceil(delay/1.e6)))

    timer.timeout.connect(publish)
    app.target = load.view
    app.profiler = profiler
    try:
        timer.start(0)
        loop.exec()
        stop = perf_counter_ns()
    finally:
        timer.stop()
        app.target = app.profiler = app.pending = app.current = None
    memory.append(process_sample())
    count = load.verify(len(rows))
    result = report(rows, start, stop, profiler)
    result.update(alert_transitions=count, resources=memory, start_ns=start, stop_ns=stop)
    return rows, result


def _round(app, screen, args, code, folder):
    load = Load(code)
    window = load.view
    window.setWindowFlag(Qt.FramelessWindowHint)
    passive(window)
    window.setWindowFlag(Qt.WindowStaysOnBottomHint)
    window.setScreen(screen)
    dpr = screen.devicePixelRatio()
    width, height = (int(round(v/dpr)) for v in args.pixels)
    assert width <= screen.geometry().width() and height <= screen.geometry().height()
    window.setGeometry(screen.geometry().x(), screen.geometry().y(), width, height)
    try:
        window.show()
        assert QTest.qWaitForWindowExposed(window, 4000)
        QTest.qWait(100)
        assert window.size().toTuple() == (width, height) and window.devicePixelRatioF() == dpr
        if args.warmup:
            # 使用相同场景预热，序号零与测量期首帧严格递增。
            load.send(load.payload(0))
            QTest.qWait(ceil(args.warmup*1000))
            load.verify(0)
            load.changes.clear()
            load.expected.clear()
            if code in ("B08", "B10"):
                # 重建告警序列，不让预热状态被算作测量期间的事件。
                load.view.instrument("alerts").reset_stream()
        assert _capture(window, folder/"before.png") == tuple(args.pixels)
        rows, result = _exercise(app, load, args.seconds, args.hz)
        with (folder/"events.csv").open("x", newline="", encoding="utf8") as stream:
            writer = csv.writer(stream)
            writer.writerow(("sequence", "prepare_ns", "received_ns", "accepted_ns", "update_ns",
                             "last_paint_ns", "flushed_ns"))
            writer.writerows(rows)
        QTest.qWait(80)
        assert _capture(window, folder/"after.png") == tuple(args.pixels)
        assert (folder/"before.png").read_bytes() != (folder/"after.png").read_bytes()
        assert window.windowHandle().isExposed() and not window.isMinimized()
        result.update(code=code, dpr=dpr, physical_size=args.pixels, screen=window.screen().name(),
                      logical_size=window.size().toTuple(), refresh_hz=window.screen().refreshRate())
        return result
    finally:
        dispose(window)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", choices=CASES, nargs="+", default=CASES)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pixels", type=int, nargs=2, default=(3840, 2160))
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--seconds", type=float, default=5)
    parser.add_argument("--warmup", type=float, default=.5)
    parser.add_argument("--hz", type=int, default=0, help="0 为最大吞吐，30 为交接包持续负载")
    parser.add_argument("--theme", choices=("light", "dark"), default="dark")
    args = parser.parse_args()
    if args.output.exists() or not (1 <= args.seconds <= 1800 and 0 <= args.warmup <= 30
                                   and 1 <= args.rounds <= 30 and 0 <= args.hz <= 240):
        parser.error("需要新输出目录和有效的测量时长、轮数、频率")
    app = App([])
    app.setQuitOnLastWindowClosed(False)
    if app.platformName() in ("offscreen", "minimal"):
        raise RuntimeError("需要真实桌面")
    ThemeManager.instance().set_mode(args.theme)
    ThemeManager.instance().apply(app)
    args.output.mkdir(parents=True)
    def sha(branch):
        return subprocess.check_output(["git", "rev-parse", branch], text=True).strip()
    header = {
        "scope": "真实窗口的 Qt 更新与绘制结束，不包含显示器实际呈现。",
        "date": datetime.now(timezone.utc).isoformat(), "qt": qVersion(), "python": sys.version,
        "platform": app.platformName(), "os": platform.platform(), "source": sha("uniform_style"),
        "tests": sha("HEAD"), "theme": args.theme, "input_hz": args.hz, "warmup": args.warmup,
        "dirty": bool(subprocess.check_output(["git", "status", "--porcelain"])),
    }
    with checked_callbacks():
        for run in range(1, args.rounds+1):
            for code in args.ids:
                target = args.output/f"{code}-{run:02}"
                target.mkdir()
                result = header | _round(app, app.primaryScreen(), args, code, target)
                (target/"report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
                print(code, run, "新输入绘制/秒", result["draws_per_second"],
                      "更新间隔 P95", result["update_period"]["p95_ms"],
                      "接收到绘制 P95", result["input_to_paint"]["p95_ms"],
                      "最长事件", result["longest_event_ms"], "ms，告警", result["alert_transitions"],
                      flush=True)


if __name__ == "__main__":
    main()
