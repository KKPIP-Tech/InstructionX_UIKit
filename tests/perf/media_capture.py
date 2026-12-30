# -*- coding: utf-8 -*-
"""媒体实显证据。只认系统显示时刻，Qt 提交用于匹配帧号，不用于补帧。"""

from __future__ import annotations

from array import array
from bisect import bisect_left, bisect_right
from contextlib import nullcontext
import csv
from math import ceil
import sys
import os
from time import perf_counter_ns as now, thread_time_ns

from PySide6.QtCore import QEvent, QEventLoop, QTimer, Qt
from PySide6.QtWidgets import QApplication

from tests.perf.medical_capture import Recorder
from tests.perf.medical_display import NS, UHD, match, save
from tests.perf.presentmon_service import trace
from tests.perf.spatial_capture import Resources, capture


def quantile(seq, probability):
    return sorted(seq)[ceil(len(seq)*probability)-1] if seq else None


def times(values):
    """单位为纳秒。空样本和零延迟严格区分。"""
    return dict(samples=len(values), p50=quantile(values, .50), p95=quantile(values, .95),
                p99=quantile(values, .99), maximum=max(values, default=None))


class MediaRecorder(Recorder):
    """逐任务记录完整时长，嵌套调用只计一次。记录窗口刷新区间的内容版本。"""

    depth = 0
    tasks = None

    def notify(self, receiver, event):
        if self.rows is None:
            return QApplication.notify(self, receiver, event)
        root = not self.depth
        if root:
            begin, cpu = now(), thread_time_ns()
        self.depth += 1
        try:
            if receiver is self.window and event.type() == QEvent.UpdateRequest:
                return self._record(receiver, event)
            return QApplication.notify(self, receiver, event)
        finally:
            self.depth -= 1
            if root:
                end = now()
                self.tasks.extend((begin, end, thread_time_ns()-cpu, int(event.type())))
                if end-begin >= 30_000_000:
                    self.slow.append((begin, end, type(receiver).__name__, event.type().name))

    def before_flush(self):
        if hasattr(self.scene, "flushed"):
            self.scene.flushed(self)


def save_tasks(app, path, start, stop):
    maximum = count = 0
    with path.open("x", encoding="utf8", newline="") as file:
        out = csv.writer(file)
        out.writerow(("begin_ns", "end_ns", "thread_ns", "event"))
        data = iter(app.tasks)
        for a, b, cpu, event in zip(data, data, data, data, strict=True):
            out.writerow((a, b, cpu, event))
            if a < stop and b >= start:
                maximum = max(maximum, b-a)
                count += b-a >= 100_000_000
    return maximum, count


def measure(events, rows, start, stop, target):
    """系统显示间隔包含两个边界，版本统计只计算可识别的目标区域。"""
    stamps = [s for s, _ in events]
    a, b = bisect_right(stamps, start)-1, bisect_left(stamps, stop)
    edges = stamps[max(0, a):b+1]
    gaps = [y-x for x, y in zip(edges, edges[1:])]
    shown = [(s, rows[i]["targets"].get(target)) for s, i in events if start <= s < stop]
    previous = next((rows[i]["targets"][target]["version"] for s, i in reversed(events)
                     if s < start and target in rows[i]["targets"]), None)
    duplicates = missing = reverse = unknown = 0
    unique, latency, pts = [], [], []
    for s, record in shown:
        if record is None:
            unknown += 1
            continue
        version = record["version"]
        if previous is not None:
            duplicates += version == previous
            missing += max(0, version-previous-1)
            reverse += version < previous
        if version != previous:
            unique.append(s)
            if record.get("arrival") is not None:
                latency.append(s-record["arrival"])
            if record.get("pts_ns") is not None:
                pts.append(s-record["pts_ns"])
        previous = version
    per_second = [bisect_left(unique, q+NS)-bisect_left(unique, q)
                  for q in range(start, stop-NS+1, NS)]
    submissions = [row for row in rows if start <= row["begin"] < stop and target in row["targets"]]
    return dict(covered=a >= 0 and b < len(stamps), displayed=len(shown),
                displayed_fps=len(shown)*NS/(stop-start), display_interval_ns=times(gaps),
                stalls_100ms=sum(t >= NS//10 for t in gaps), app_updates=len(submissions),
                new_frames=len(unique), new_fps=len(unique)*NS/(stop-start), per_second=per_second,
                content_intervals_ns=times([y-x for x, y in zip(unique, unique[1:])]),
                missed_versions=missing, repeated=duplicates, reversed=reverse, unassigned=unknown,
                arrival_to_display_ns=times(latency), pts_to_display_ns=times(pts),
                first_ns=unique[0]-start if unique else None, tail_ns=stop-unique[-1] if unique else None)


def uploads(rows, target, start, stop):
    """按实际应用提交区间计算字节增量。不得拿源帧数乘图像尺寸替代上传。"""
    points = [entry for row in rows if target in row["targets"] and
              "uploaded" in (entry := row["targets"][target])]
    if not points:
        return None
    active = [r for r in points if start <= r["submitted"] < stop]
    prior = next((r for r in reversed(points) if r["submitted"] < start), None)
    if not prior or not active or any(a["uploaded"] > b["uploaded"] for a, b in zip(points, points[1:])):
        return None
    delta = active[-1]["uploaded"]-prior["uploaded"]
    return dict(submissions=len(active), bytes=delta, mib_per_second=delta*NS/(stop-start)/2**20)


def displayed_peaks(events, rows, expected, origin, rate, start, stop):
    """只核对系统实际显示的表头。报告可见时间与削波采样时刻之差。"""
    first = {}
    for stamp, index in events:
        if start <= stamp < stop:
            entry = rows[index]["targets"].get("meter", {})
            for key, sample in enumerate(entry.get("clips", ())):
                if sample is not None:
                    first.setdefault((key, sample), stamp)
    wanted = set(map(tuple, expected))
    shown = wanted & first.keys()
    return dict(expected=len(wanted), visible=len(shown), missing=sorted(wanted-shown),
                latency_ns=times([first[key]-(origin+key[1]*NS//rate) for key in shown]))


def session_count():
    """只读本机既有 PresentMon 服务的 ETW 计数器，不启动或调整系统采集器。"""
    if os.name != "nt":
        return {"error": "当前平台没有 Windows ETW"}
    import json
    import shutil
    import subprocess
    command = """
$ErrorActionPreference='Stop'
$s=Get-CimInstance Win32_Service -Filter "Name='PresentMonSharedService' AND State='Running'"
$c=Get-CimInstance Win32_PerfRawData_Counters_EventTracingforWindowsSession -Filter "Name='PMService'"
if(-not $s -or -not $c -or $s.PathName -notmatch 'PresentMonService[.]exe"?$'){throw 'Unknown ETW session'}
[ordered]@{pid=$s.ProcessId;session=$c.Name;consumers=$c.NumberofRealTimeConsumers;
qpc=$c.Timestamp_PerfTime;frequency=$c.Frequency_PerfTime;events=$c.EventsLoggedpersec;
lost=$c.EventsLost} | ConvertTo-Json -Compress
"""
    shell = shutil.which("pwsh.exe") or "powershell.exe"
    # 只在观测窗口之外读取。主机繁忙时允许一次超时重试，不沿用其他轮次的值。
    for attempt, timeout in enumerate((15, 30), 1):
        try:
            result = subprocess.check_output([shell, "-NoProfile", "-NonInteractive", "-Command", command],
                                             timeout=timeout, stderr=subprocess.DEVNULL,
                                             creationflags=subprocess.CREATE_NO_WINDOW)
            return dict(json.loads(result), attempts=attempt)
        except subprocess.TimeoutExpired:
            continue
        except (OSError, subprocess.SubprocessError, ValueError, TypeError) as exc:
            return {"error": type(exc).__name__, "attempts": attempt}
    return {"error": "TimeoutExpired", "attempts": 2}


def lost_events(before, after, clock):
    """两端必须是同一活动会话且覆盖测量窗。重启、计数回绕与缺证据均返回未知。"""
    for sample in (before, after):
        if sample.get("session") != "PMService":
            return None
        for key in ("pid", "consumers", "qpc", "frequency", "events", "lost"):
            if type(sample.get(key)) is not int or sample[key] < (0 if key == "lost" else 1):
                return None
    if (before["pid"] != after["pid"] or before["frequency"] != after["frequency"]
            or before["frequency"] != clock["qpc_hz"] or before["events"] >= after["events"]
            or before["lost"] > after["lost"]):
        return None
    if (before["qpc"]*NS > clock["start_ns"]*clock["qpc_hz"]
            or after["qpc"]*NS < clock["stop_ns"]*clock["qpc_hz"]):
        return None
    return after["lost"]-before["lost"]


def observe(app, scene, folder, warmup, duration, *, external=True):
    """按独立时钟限定测量区间。外部采集只使用用户机器上已经安装的服务。"""
    folder.mkdir(parents=True, exist_ok=False)
    win = scene.window
    initial = capture(win, folder/"before.png")
    loop = QEventLoop()
    end = QTimer(loop)
    end.setTimerType(Qt.PreciseTimer)
    end.setSingleShot(True)
    end.timeout.connect(loop.quit)
    resources = Resources()
    rows, events, issues = [], [], []
    counter = session_count() if external else {}
    loss = None
    app.scene, app.window, app.errors = scene, win, []
    app.tasks, app.slow = array("Q"), []
    old_hook = sys.excepthook
    def report_error(kind, value, tb):
        issues.append(f"事件回调异常 {kind.__name__} {value}")
        old_hook(kind, value, tb)
        loop.quit()
    resources.start()
    sys.excepthook = report_error
    try:
        with trace() if external else nullcontext() as query:
            clock = dict(pid=os.getpid(), counter="perf_counter_ns", api=None)
            if query:
                clock.update(qpc_hz=query.frequency, api=query.revision)
            app.rows = rows
            try:
                origin = now()
                start, stop = origin+warmup, origin+warmup+duration
                end.start(ceil((warmup+duration)*1000/NS)+1000)
                scene.launch(origin, start, stop)
                loop.exec()
            finally:
                finished = now()
                app.rows = None
                scene.conclude()
            clock.update(origin_ns=origin, start_ns=start, stop_ns=stop, end_ns=finished)
            if finished < stop:
                issues.append("未观察完整时段")
            if query:
                try:
                    query.finish(win, finished)
                except RuntimeError as error:
                    issues.append(str(error))
                events, problems = match(rows, query.frames(), query.frequency, start, stop, folder/"display.csv")
                issues.extend(problems)
            else:
                issues.append("没有外部呈现记录")
    finally:
        sys.excepthook = old_hook
        samples = resources.finish()
        app.scene = app.window = None
    if external:
        after = session_count()
        save(folder/"collector.json", dict(before=counter, after=after))
        # 应用侧使用可增长数组且记录完整区间。采集异常或未匹配的目标提交单独判为缺证据。
        if not issues and not app.errors and finished >= stop:
            loss = lost_events(counter, after, clock)
        if loss is None:
            issues.append("无法确认系统与应用采集器的丢失计数")
        elif loss:
            issues.append(f"系统 ETW 会话丢失 {loss} 条记录")
    final = capture(win, folder/"after.png")
    for shot in (initial, final):
        if shot["physical"] != UHD or shot["std"] < 1 or shot["black"] > .99:
            issues.append("客户区尺寸、空白或黑帧异常")
    if not win.isVisible() or win.isMinimized() or not win.windowHandle().isExposed():
        issues.append("窗口不可见")
    if resources.problem:
        issues.append(resources.problem)
    issues.extend(app.errors)
    if any(a[0] >= b[0] for a, b in zip(events, events[1:])):
        issues.append("外部显示时刻不单调")
        events = []
    metrics = measure(events, rows, start, stop, scene.target)
    if not metrics["covered"]:
        issues.append("系统显示事件没有覆盖完整首尾")
    maximum, count = save_tasks(app, folder/"tasks.csv", start, stop)
    save(folder/"updates.json", rows)
    save(folder/"clock.json", clock)
    save(folder/"slow.json", app.slow)
    save(folder/"resources.json", samples)
    save(folder/"samples.json", scene.samples)
    if hasattr(scene.timer, "work"):
        save(folder/"source.json", scene.timer.work)
    report = dict(**metrics, max_task_ns=maximum, long_tasks=count,
                  upload=uploads(rows, scene.target, start, stop),
                  resources={k: max((r[k] for r in samples if k in r and r[k] is not None), default=None)
                             for k in ("working_set", "private_bytes", "dedicated_bytes", "shared_bytes",
                                       "handles", "gdi_objects", "user_objects", "threads")},
                  images=(initial, final), issues=sorted(set(issues)), scene=scene.result(),
                  warmup_ns=warmup, duration_ns=duration, collector_loss=loss)
    details = report["scene"]
    if "expected_overloads" in details:
        report["overloads"] = displayed_peaks(events, rows, details["expected_overloads"], origin,
                                             details["sample_rate"], start, stop)
        if report["overloads"]["missing"]:
            report["issues"].append("实显表头未显示全部单采样过载")
    if getattr(scene, "view_timer", None) is not None:
        save(folder/"interaction.json", scene.view_timer.work)
        report["interaction"] = measure(events, rows, start, stop, "view")
    save(folder/"report.json", report)
    return report
