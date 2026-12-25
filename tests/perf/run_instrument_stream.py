# -*- coding: utf-8 -*-
"""真实窗口，记录输入到 QWidget 绘制完成和每次窗口更新。Windows 可另用 PresentMon 服务关联显示。"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from math import ceil
import os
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
from tests.perf.qt_frame_probe import EventStats, ProfiledApplication, device_info
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive
from tests.perf.run_realtime import process_sample


class App(ProfiledApplication):
    """仅关联本窗口新输入后的首次更新。忽略动画引发的重复绘制。"""

    target = None
    pending = None
    current = None
    next_frame = None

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
                            if self.next_frame is not None:
                                self.next_frame.start(0)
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
    assert all(all(x <= y for x, y in zip(r, r[1:7])) for r in end)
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


class Submission:
    """只计入本次发布已绘制且设备内容对应当前快照的 Qt 提交。"""

    def __init__(self, app, load):
        from PySide6.QtWidgets import QRhiWidget
        self.app, self.load = app, load
        self.total = 0
        views = [v for v in load.view.findChildren(QRhiWidget) if v.isVisible()]
        assert len(views) <= 1, "多视口需要分别关联序号"
        self.view = views[0] if views else None
        if self.view is not None:
            if load.radar:
                self.radar = load.view if load.code.startswith("R") else load.view.instrument("radar")
            self.device = device_info(self.view)
            self.connection = self.view.frameSubmitted.connect(self.submitted)

    def _matches(self):
        if self.load.code in ("B01", "B02", "B03", "B08", "B13", "B14"):
            return self.view.painted_frame is self.load.view.frame()
        if self.load.radar:
            return self.radar._grid is not None and self.view._state.uploaded is self.radar._grid
        if self.load.code in ("R12", "B06"):
            scene = self.view.parentWidget()
            return scene.is_registered() and self.view.painted_scene is scene._surface
        if self.load.code in ("R21", "R22", "R23"):
            sonar = self.view.parentWidget()
            return sonar._scan is not None and self.view._state.uploaded is sonar._scan
        raise AssertionError("设备视口需要验证本次输入对应的绘制内容")

    def submitted(self):
        now = perf_counter_ns()
        self.total += 1
        row = self.app.current
        if (row is not None and row[5] and not row[7] and self._matches()
                and self.load.view._channels.packet.meta.sequence == row[0]):
            row[7] = now

    def close(self):
        if self.view is not None:
            self.view.disconnect(self.connection)
            assert self.view.isVisible() and not self.view._failed, "测试期间视口降级"

    def report(self, rows, start, stop):
        if self.view is None:
            return None
        submitted = [r for r in rows if start <= r[7] <= stop and r[6]]
        assert len(submitted) >= 2, "没有足够的当前快照提交记录"
        assert all(r[4] <= r[7] <= r[6] for r in submitted)
        gaps = np.diff([r[7] for r in submitted])
        return {
            "signal": "frameSubmitted", "device": self.device, "signals": self.total,
            "matched": len(submitted), "matched_per_second": round(len(submitted)*1.e9/(stop-start), 3),
            "input_to_submit": stats([r[7]-r[2] for r in submitted]),
            "period": stats(gaps), "gaps_100_ms": int(np.count_nonzero(gaps >= 100_000_000)),
        }


def _capture(window, path):
    # Wayland 禁止把应用抓图标作系统回读，Windows 仅针对指定客户区。
    image = (read_window_client(window) if sys.platform == "win32" else window.grab().toImage())
    assert not image.isNull() and image.save(str(path))
    data = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(image.height(), -1, 4)
    assert data[:, :image.width(), :3].std() > 4
    return image.size().toTuple()


def _exercise(app, load, seconds, rate, *, paced=False):
    timer = QTimer()
    timer.setTimerType(Qt.PreciseTimer)
    timer.setSingleShot(True)
    loop = QEventLoop()
    rows = []
    memory = [process_sample()]
    profiler = EventStats()
    submission = Submission(app, load)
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
        row = [n, perf_counter_ns(), 0, 0, 0, 0, 0, 0]
        packet = load.payload(n)
        row[2] = perf_counter_ns()
        load.send(packet)
        row[3] = perf_counter_ns()
        rows.append(row)
        app.pending = row
        if paced:
            # 仅由已经完成的窗口更新放行下一帧。无更新时到终点退出并让验收失败。
            timer.start(max(1, ceil((deadline-perf_counter_ns())/1.e6)))
            return
        delay = (min(deadline, start+round(n*1.e9/rate))-perf_counter_ns()) if rate else 0
        timer.start(max(0, ceil(delay/1.e6)))

    timer.timeout.connect(publish)
    app.target = load.view
    app.profiler = profiler
    app.next_frame = timer if paced else None
    try:
        timer.start(0)
        loop.exec()
        stop = perf_counter_ns()
    finally:
        timer.stop()
        app.target = app.profiler = app.pending = app.current = None
        app.next_frame = None
        submission.close()
    memory.append(process_sample())
    count = load.verify(len(rows))
    result = report(rows, start, stop, profiler)
    result["qt_submission"] = submission.report(rows, start, stop)
    if paced:
        assert result["sent"] == result["drawn"], "逐帧试验存在遗漏的窗口更新"
        if submission.view is not None:
            assert result["qt_submission"]["matched"] == result["sent"], "逐帧试验设备提交缺失"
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
        if args.presentmon:
            from tests.perf.presentmon_service import trace, write_report
            with trace() as query:
                # 新会话要先见到同一交换链的上一帧才能计算指标，预先提交两次原始画面。
                for _ in range(2):
                    window.update()
                    QTest.qWait(90)
                rows, result = _exercise(app, load, args.seconds, args.hz, paced=args.paced)
                query.finish(window, result["stop_ns"])
                write_report(query, rows, result, folder/"display.csv", stats)
        else:
            rows, result = _exercise(app, load, args.seconds, args.hz, paced=args.paced)
        with (folder/"events.csv").open("x", newline="", encoding="utf8") as stream:
            writer = csv.writer(stream)
            writer.writerow(("sequence", "prepare_ns", "received_ns", "accepted_ns", "update_ns",
                             "last_paint_ns", "flushed_ns", "qt_submitted_ns"))
            writer.writerows(rows)
        QTest.qWait(80)
        assert _capture(window, folder/"after.png") == tuple(args.pixels)
        initial = (folder/"before.png").read_bytes()
        if initial == (folder/"after.png").read_bytes():
            # 循环移位有可能恰好回到起点。保留原始证据，计时结束后再核对下一次移位。
            assert code in ("R01", "R21", "R22", "R23")
            load.send(load.payload(len(rows)+1))
            QTest.qWait(120)
            load.verify(len(rows)+1)
            assert _capture(window, folder/"next.png") == tuple(args.pixels)
            assert initial != (folder/"next.png").read_bytes()
            result["periodic_return"] = True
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
    parser.add_argument("--paced", action="store_true", help="每次窗口更新完成后立即发下一帧，验证逐帧吞吐和完整性")
    parser.add_argument("--theme", choices=("light", "dark"), default="dark")
    parser.add_argument("--presentmon", action="store_true", help="仅跟踪当前进程，要求 Windows 本机 PresentMon 服务")
    args = parser.parse_args()
    if args.paced and args.hz:
        parser.error("逐帧试验不支持固定频率")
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
        "scope": ("真实窗口更新与 PresentMon 服务确认的新数据实际显示。" if args.presentmon else
                  "真实窗口的 Qt 更新、绘制结束与可关联的帧提交，不包含显示器实际呈现。"),
        "qt_widgets_rhi": os.getenv("QT_WIDGETS_RHI"),
        "date": datetime.now(timezone.utc).isoformat(), "qt": qVersion(), "python": sys.version,
        "platform": app.platformName(), "os": platform.platform(), "source": sha("uniform_style"),
        "tests": sha("HEAD"), "theme": args.theme, "input_hz": args.hz, "warmup": args.warmup,
        "pacing": "after_update" if args.paced else "fixed" if args.hz else "unlimited",
        "dirty": bool(subprocess.check_output(["git", "status", "--porcelain"])),
    }
    with checked_callbacks():
        for run in range(1, args.rounds+1):
            for code in args.ids:
                target = args.output/f"{code}-{run:02}"
                target.mkdir()
                result = header | _round(app, app.primaryScreen(), args, code, target)
                (target/"report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
                if args.presentmon:
                    pm = result["presentmon"]
                    print(code, run, "实际新内容 FPS", pm["displayed_fps"],
                          "P95/P99", pm["period"]["p95_ms"], pm["period"]["p99_ms"],
                          "丢弃", pm["dropped_updates"], "未匹配更新", pm["unmatched_updates"], flush=True)
                qt = result["qt_submission"]
                print(code, run, "新输入绘制/秒", result["draws_per_second"],
                      "Qt 提交/秒", qt["matched_per_second"] if qt else "无此信号",
                      "更新间隔 P95", result["update_period"]["p95_ms"],
                      "接收到绘制 P95", result["input_to_paint"]["p95_ms"],
                      "最长事件", result["longest_event_ms"], "ms，告警", result["alert_transitions"],
                      flush=True)


if __name__ == "__main__":
    main()
