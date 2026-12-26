# -*- coding: utf-8 -*-
"""从原始 Qt、系统显示与输入事件重算每轮指标。保留全部轮次，禁止挑选通过样本。"""

from __future__ import annotations

from argparse import ArgumentParser
from bisect import bisect_left
import csv
from hashlib import file_digest
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.perf.medical_display import project, save
from tests.perf.spatial_freshness import NS, MS, periods, new_content, age_stats, responsiveness, table


def read_json(path):
    return json.loads(path.read_bytes())


def read_csv(path):
    with path.open("r", encoding="utf-8", newline="") as src:
        yield from csv.DictReader(src)


def raw_intervals(rows, events, start, stop):
    """取相邻不同内容实际显示的完整间隔。跨边界的停留不可截去或当作零时长。"""
    previous_time = previous_id = None
    intervals = []
    duplicates = 0
    left = right = False
    for when, row in events:
        target = rows[row]["targets"].get("spatial")
        if target is None:
            continue
        if target["version"] == previous_id:
            duplicates += int(start <= when < stop)
            continue
        if when <= start:
            left = True
        if when > start and previous_time is not None and previous_time < stop:
            intervals.append(when-previous_time)
        previous_time, previous_id = when, target["version"]
        if when >= stop:
            right = True
            break
    return dict(periods(intervals), left=left, right=right, duplicates=duplicates,
                gaps_100_ms=sum(n >= 100*MS for n in intervals))


def match_telemetry(records, displayed, start, stop, issues):
    """复算实显帧与原始仿真发布的对应关系，同时保留明确无数据的帧。"""
    sent = {}
    active = []
    for e in records:
        when = int(e["sample_ns"])
        if start <= when < stop:
            active.append(e)
        if e.get("published") != "True":
            continue
        key = int(e["sequence"])
        if key in sent or when != start+int(e["tick"])*10*MS:
            issues.append("输入序号重复或偏离位姿时钟")
            break
        sent[key] = e
    received, rendered, absent = [], [], 0
    seen = set()
    for frame in displayed:
        seq = frame["sequence"]
        if seq is None and frame["pose_ns"] is None and frame["scan_ns"] is None:
            absent += 1
            continue
        e = sent.get(seq)
        if e is None or (frame["revision"], frame["pose_ns"], frame["scan_ns"]) != (
                int(e["revision"]), int(e["sample_ns"]), int(e["scan_ns"])):
            issues.append("实显地图、位姿或扫描与发布记录不符")
            break
        arrival = int(e["received_ns"])
        if not arrival <= frame["recorded_ns"] <= frame["display_ns"]:
            issues.append("接收、记录与实显时间倒置")
            break
        if seq not in seen and start <= int(e["sample_ns"]) < stop:
            seen.add(seq)
            received.append(frame["display_ns"]-arrival)
            rendered.append(frame["recorded_ns"]-arrival)
    counts = dict(poses=sum(e.get("published") == "True" for e in active),
                  scans=sum(bool(e.get("scan")) for e in active),
                  deltas=sum(bool(e.get("delta")) for e in active),
                  loop_closures=sum(e.get("loop") == "True" for e in active))
    return counts, dict(telemetry_absent=absent, shown_samples=len(seen),
                        arrival_to_display_p95_ms=periods(received).get("p95_ms"),
                        arrival_to_record_p95_ms=periods(rendered).get("p95_ms"))


def check_control(records, expected, start, stop):
    """仿真子进程独立于 GUI。由实际开始和完成时刻重算超期、连续超期和抖动。"""
    period = expected["period_ns"]
    if period <= 0 or not 0 < expected["deadline_ns"] or len(records) != (stop-start+period-1)//period:
        return False
    metrics = {k: [] for k in ("delay_ns", "execution_ns", "overrun_ns", "abs_jitter_ns")}
    peak = current = misses = 0
    previous = None
    for tick, e in enumerate(records):
        planned = start+tick*period
        begin, end = int(e["start_ns"]), int(e["finish_ns"])
        if (int(e["tick"]) != tick or int(e["scheduled_ns"]) != planned or not planned <= begin <= end):
            return False
        over = max(0, end-planned-expected["deadline_ns"])
        values = dict(delay_ns=begin-planned, execution_ns=end-begin, overrun_ns=over)
        if previous is not None:
            jitter = begin-previous-period
            if int(e["jitter_ns"]) != jitter:
                return False
            values["abs_jitter_ns"] = abs(jitter)
        elif e.get("jitter_ns") or e.get("abs_jitter_ns"):
            return False
        for key, value in values.items():
            if int(e[key]) != value:
                return False
            metrics[key].append(value)
        previous = begin
        current = current+1 if over else 0
        peak = max(peak, current)
        misses += int(over > 0)
    if (misses, peak, len(records)) != (expected["overruns"], expected["consecutive_overruns"], expected["count"]):
        return False
    return all(quantiles(items) == expected["metrics"].get(key) for key, items in metrics.items() if items)


def quantiles(values):
    ordered = sorted(values)
    return {f"p{q}": ordered[(len(ordered)*q-1)//100] for q in (50, 95, 99, 100)} if ordered else {}


def check_simulation(records, expected, issues):
    pending = {}
    replies = {}
    rejected = []
    expired = 0
    for e in records:
        key, t = e["request_id"], int(e["at_ns"])
        phase = e["phase"]
        if e["legal"] != "True":
            issues.append("模拟回执合法性检查失败")
            break
        if phase == "requested" and key not in pending and key not in replies:
            pending[key] = t
        elif phase == "duplicate" and replies.get(key) is False:
            replies[key] = True
        elif phase != "duplicate" and key in pending:
            dt = t-pending.pop(key)
            replies[key] = False
            if phase == "rejected":
                rejected.append(dt)
            expired += int(e.get("expired") == "True")
        else:
            issues.append("模拟意图与回复缺失或多次生效")
            break
    if (pending or not all(replies.values()) or len(replies) != expected["requests"]
            or expired != expected["cancelled"] or len(rejected) != expected["acknowledged"]):
        issues.append("模拟请求、过期或回执数量错误")
    return {"reply_"+key: value for key, value in periods(rejected).items()}


def reconstruct(path):
    """从原始 QPC、交换链、窗口区间和场景版本建立关联，忽略手填的摘要字段。"""
    clock = read_json(path/"clock_alignment.json")
    start, stop = clock["start_ns"], clock["stop_ns"]
    frequency = clock["qpc_hz"]
    rows = []
    previous_record = None
    reused = 0
    for e in read_csv(path/"events.csv"):
        begin, end = int(e["begin_ns"]), int(e["end_ns"])
        if begin > end or rows and rows[-1]["end"] > begin:
            raise ValueError("窗口更新时间不可唯一归属")
        targets = {}
        if e["content_version"]:
            state = dict(scope=e["scope"], **{k: int(e[k]) if e.get(k) else None for k in (
                "version", "camera_revision", "generation", "revision", "pose_ns", "scan_ns",
                "recorded_ns", "submitted_ns", "sequence", "start_ns")})
            if not (begin <= state["submitted_ns"] <= end and
                    state["start_ns"] <= state["recorded_ns"] <= state["submitted_ns"]):
                raise ValueError("提交记录越界")
            # 调整窗口时，合成器可能再次提交刚绘制的同一张纹理。必须精确匹配前次记录。
            key = (e["content_version"], e.get("physical"), e.get("dpr"),
                   tuple((k, v) for k, v in state.items() if k != "submitted_ns"))
            if state["start_ns"] < begin:
                if key != previous_record:
                    raise ValueError("窗口更新外的绘制没有对应的原始版本")
                reused += 1
            previous_record = key
            targets["spatial"] = dict(version=int(e["content_version"]), state=state)
        rows.append(dict(begin=begin, end=end, targets=targets))
    ends = [r["end"] for r in rows]
    paired, chains = set(), set()
    events, issues = [], set()
    previous = dropped = late = 0
    for e in read_csv(path/"display.csv"):
        raw = int(e["swapchain"]), int(e["present_qpc"]), float(e["delay_ms"]), float(e["duration_ms"]), \
            e["dropped"] == "True", int(e["mode"]), int(e["interval"]), int(e["kind"])
        at, show = project(raw, frequency)
        if at != int(e["present_ns"]) or show != (int(e["display_ns"]) if e["display_ns"] else None):
            issues.add("系统显示时间复算不一致")
        if not rows or not rows[0]["begin"] <= at <= ends[-1]:
            continue
        chains.add(raw[0])
        j = bisect_left(ends, at)
        if j >= len(rows) or rows[j]["begin"] > at:
            if start <= at < stop:
                issues.add("窗口更新外的系统呈现")
            continue
        if e["update"] != str(j):
            issues.add("呈现行与原始 QPC 不一致")
        if j in paired:
            issues.add("同一窗口更新多次呈现")
            continue
        paired.add(j)
        if show is None:
            dropped += int(start <= at < stop)
            continue
        if previous >= at or events and events[-1][0] >= show:
            issues.add("系统事件乱序")
        previous = at
        late += int(start <= at < stop <= show and bool(rows[j]["targets"]))
        events.append((show, j))
    if len(chains) != 1:
        issues.add("交换链数量异常")
    missing = sum(i not in paired and bool(row["targets"]) and start <= row["begin"] < stop
                  for i, row in enumerate(rows))
    if missing:
        issues.add("有未匹配的目标提交")
    data, tail, display = new_content(rows, events, start, stop)
    whole = raw_intervals(rows, events, start, stop)
    original = list(read_csv(path/"display_joined.csv"))
    if len(data) != len(original):
        issues.add("可见内容数量不一致")
    else:
        for check, stored in zip(data, original):
            if (any(str(value) != stored.get(key) for key, value in check.items() if value is not None)
                    or any(stored.get(key) for key, value in check.items() if value is None)):
                issues.add("可见内容行与原始记录不一致")
                break
    return dict(start=start, stop=stop, display=display, data=data, tail=tail, issues=sorted(issues),
                missed_present=missing, after_deadline=late, dropped=dropped, repeated=whole["duplicates"],
                whole=whole, resubmitted=reused, warmup=(start-clock.get("origin_ns", start))/NS)


def digest(path):
    with path.open("rb") as src:
        return file_digest(src, "sha256").hexdigest()


def gaussian_peaks(path, data, expected, issues):
    """从设备异步统计提取真实峰值，匹配设备代、显示版本和分区直方图。"""
    source = {}
    for e in read_csv(path/"events.csv"):
        if e.get("contribution_version"):
            source[int(e["generation"]), int(e["contribution_version"])] = e
    rows = list(read_csv(path/"gaussian_display.csv"))
    hist = list(read_csv(path/"tile_histogram.csv"))
    joined = list(read_csv(path/"display_joined.csv"))
    samples = []
    names = ("V", "K", "longest", "contributions")
    present = ("N", "R", "device_bytes", "temporary_bytes")
    for shown, active in zip(joined, data, strict=True):
        key = active["generation"], active["version"]
        if key not in source:
            continue
        stats = source[key]
        w, h = (int(n) for n in shown["physical"].strip("()").split(","))
        bins = [int(n) for n in stats["tile_histogram"].strip("()[]").split(",") if n.strip()]
        if len(bins) != 33 or sum(bins) != ((w+15)//16)*((h+15)//16):
            raise ValueError("分区总数不完整")
        complete = (not int(shown["holes"]) and shown["exhausted"] == "False" and not int(shown["failures"])
                    and stats["path"] == "compute" and stats["overflow"] == stats["invalid"] == "False")
        sample = dict(generation=key[0], version=key[1], display_ns=active["display_ns"], complete=complete,
                      **{k: int(stats[k]) for k in names}, **{k: int(shown[k]) for k in present},
                      uploaded_bytes=int(shown["gs_upload"]))
        sample["pairs"] = sample["K"]/max(sample["V"], 1)
        i = len(samples)
        if (i >= len(rows) or i >= len(hist)
                or any(rows[i].get(k) != str(v) for k, v in sample.items())
                or any(hist[i].get(k) != str(sample[k]) for k in ("generation", "version", "display_ns"))
                or any(hist[i].get("bits_"+str(j)) != str(v) for j, v in enumerate(bins))):
            raise ValueError("高斯回读与可见帧不一致")
        samples.append(sample)
    if len(rows) != len(hist) or len(samples) != len(rows) or len(data)-len(rows) != expected["unknown"]:
        issues.append("回读统计缺失或冗余")
    qualified = [r for r in samples if r["complete"] and r["V"] >= expected["target_v"]
                 and r["pairs"] >= expected["target_k_per_v"]]
    worst = max(samples, key=lambda r: r["K"], default={})
    count = len(samples)
    k95 = sorted(r["K"] for r in samples)[((count-1)*95+99)//100] if count else None
    if (len(qualified) != expected["covered"] or len(samples) != expected["matched"]
            or sum(not r["complete"] for r in samples) != expected["incomplete"]
            or max(qualified, key=lambda r: r["V"], default=None) != expected["representative"]
            or k95 != expected["k_p95"] or any(max((s[k] for s in samples), default=None) != expected["peak"][k]
                                               for k in names+present)):
        issues.append("高斯可见量、压力覆盖或显存统计错误")
    summary = dict(k_version=worst.get("version"), k_display_ns=worst.get("display_ns"),
                   k_generation=worst.get("generation"), k_visible=worst.get("V"), k_ratio=worst.get("pairs"))
    for key in (*names, *present, "pairs"):
        for q, n in quantiles([r[key] for r in samples if key != "pairs" or r["V"]]).items():
            summary["gs_"+key+"_"+q] = n
        if samples:
            summary["gs_"+key+"_version"] = max(samples, key=lambda r: r[key])["version"]
    return summary


def check_paging(path, start, stop, expected, issues):
    samples = list(read_csv(path/"display_joined.csv"))
    costs = {"holes": 0, "coarse": 0, "pressure": 0}
    seen = set()
    uploads = []
    for i, e in enumerate(samples):
        begin = int(e["display_ns"])
        end = int(samples[i+1]["display_ns"]) if i+1 < len(samples) else stop
        for key in costs:
            if int(e[key]):
                costs[key] += end-begin
        seen.add(int(e["pressure"]))
        uploads.append(int(e["page_bytes"]))
    if any(expected[k+"_ms"] != v/MS for k, v in costs.items()):
        issues.append("分页缺失、粗层或降级时长不符")
    policy = expected["policy"]
    if (expected["peak_bytes"] > policy["resident_bytes"]-policy["dynamic_reserve"]
            or max(uploads, default=0) > policy["upload_bytes"]):
        issues.append("分页驻留或上传超过预算")
    changes = list(read_csv(path/"quality_changes.csv"))
    trace = [int(e["pressure"]) for e in changes]
    if (any(trace) and trace != [0, 1, 2, 3, 4, 3, 2, 1, 0]) or not seen.issubset(trace):
        issues.append("呈现质量与过载序列不符")
    reads = [e for e in read_csv(path/"page_reads.csv") if start <= int(e["start_ns"]) < stop]
    if len(reads) != expected["reads"] or sum(int(e["bytes"]) for e in reads) != expected["read_bytes"]:
        issues.append("磁盘读取次数或字节数不符")
    return dict(max_page_upload=max(uploads, default=0), requested_pressure=trace,
                read_p95_ms=expected["read"].get("p95_ms"), decode_p95_ms=expected["decode"].get("p95_ms"))


def fault_windows(path, start, stop, expected, summary, issues):
    """故障轮计入各段停留时长。冻结的画面在新帧到达前仍占用这段显示时间。"""
    positions = list(read_csv(path/"display_joined.csv"))
    frames = [(int(e["display_ns"]), e) for e in positions]
    result = {}
    for entry in expected["windows"]:
        name = entry["kind"]
        lo, hi = entry["before_ns"], entry["after_ns"]
        active = [(time, e) for time, e in frames if lo <= time < hi]
        fresh = next((time for time, e in frames if hi <= time < hi+NS and e.get("pose_ns")
                      and int(e["pose_ns"]) >= hi and e["pose_quality"] == "valid"), None)
        stale = [(time, e) for time, e in active if e["pose_quality"] in ("invalid", "stale")]
        if ((len(active), len(stale), fresh) != (entry["presented"], entry["stale"], entry["first_fresh_ns"])
                or name == "loss" and len({e["pose_ns"] for _, e in stale}) > 1):
            issues.append(name+" 失效与恢复时间复算不符")
        durations = {}
        for i, (begin, e) in enumerate(frames):
            end = frames[i+1][0] if i+1 < len(frames) else stop
            elapsed = min(end, hi)-max(begin, lo)
            if elapsed > 0:
                q = e["pose_quality"] if e["pose_ns"] and e["pose_quality"] else "missing"
                durations[q] = durations.get(q, 0)+elapsed
        if sum(durations.values()) != hi-lo:
            issues.append(name+" 的状态区间不完整")
        result.update({name+"_"+k+"_ms": v/MS for k, v in durations.items()})
        result[name+"_warning_ms"] = (stale[0][0]-lo)/MS if stale else None
        result[name+"_recovery_ms"] = (fresh-hi)/MS if fresh is not None else None
    actions = list(read_csv(path/"faults.csv"))
    if ([(e["kind"], int(e["at_ns"])) for e in actions] != [(e["kind"], e["at_ns"]) for e in summary["actions"]]
            or any(e["success"] != "True" for e in actions)):
        issues.append("故障动作不完整或有过期请求")
    missed = sent = 0
    for epoch, session in enumerate(summary["sessions"]):
        folder = path/f"epoch-{epoch}"
        sent += int(session["alerts"])
        origin = start if epoch == 0 else start+6500*MS
        records = list(read_csv(folder/"producer.csv"))
        valid = [r for r in records if origin <= int(r["sample_ns"]) < stop]
        log = [int(r["alert"]) for r in valid if r.get("alert")]
        alerts = [int(r["sequence"]) for r in read_csv(folder/"alerts.csv")]
        if log != alerts or len(log) != session["alerts"]:
            issues.append(f"故障分段 {epoch} 告警有差异")
        missed += len(set(log)-set(alerts))
        if epoch == 0:
            delays = [int(r["published_ns"])-int(r["sample_ns"]) for r in valid if r.get("delay_ns")]
            loss = sum(e.get("drop") == "loss" for e in valid)
            if (len(delays) != 100 or min(delays) < 250*MS or loss != 50
                    or loss != summary["lost_samples"] or len(delays) != summary["backlog_count"]):
                issues.append("积压或断流输入未覆盖")
    return dict(result, fault_alerts=sent, fault_missed=missed, lost=summary["lost_samples"])


def audit(path):
    summary = read_json(path/"summary.json")
    env = read_json(path/"environment.json")
    source = reconstruct(path)
    start, stop = source["start"], source["stop"]
    data, tail, display = source["data"], source["tail"], source["display"]
    issues, extra = source["issues"], {}
    whole = source["whole"]
    extra.update({"whole_"+k: v for k, v in whole.items() if k != "duplicates"})
    extra.update(warmup=source["warmup"], resubmitted=source["resubmitted"])
    if not whole["left"] or not whole["right"]:
        issues.append("无法从实显时刻重建完整首尾帧间隔")
    if (stop-start)/NS != summary.get("duration_s", summary.get("seconds")):
        issues.append("测量时长与原始记录不一致")
    if read_json(path/"slow.json")["peak_ns"]/MS != summary["max_event_ms"]:
        issues.append("最长应用事件与原始记录不一致")
    peak = {}
    for entry in read_csv(path/"resources.csv"):
        for k in (*summary["resources"], "threads"):
            if entry.get(k):
                peak[k] = max(peak.get(k, 0), int(entry[k]))
    if any(peak.get(k) != v for k, v in summary["resources"].items()):
        issues.append("资源峰值与原始记录不一致")
    extra["threads"] = peak.get("threads")
    if display != summary["display"]:
        issues.append("帧间隔或实显数与摘要不符")
    if summary.get("measured_trace_hash") and digest(path/"inputs.csv") != summary["measured_trace_hash"]:
        issues.append("输入序列摘要不符")
    for name, key in (("inputs", "feedback"), ("gestures", "gestures"), ("inputs", "release")):
        if key not in summary:
            continue
        samples = [dict(input_ns=int(row["input_ns"]), camera_revision=int(row["camera_revision"]),
                        scope=row["scope"]) for row in read_csv(path/(name+".csv"))
                   if key != "release" or row.get("release") == "True"]
        if responsiveness(samples, data+tail, start, stop) != summary[key]:
            issues.append(key+" 输入反馈复算不一致")
    for channel, limit in (("pose", 80), ("scan", 200)):
        if channel in summary and age_stats(data, start, stop, channel+"_ns", limit) != summary[channel]:
            issues.append(channel+" 时效复算不一致")
    if env["pyside"] != "6.12.0" or env["qt"] != "6.12.0" or env.get("patch_digest"):
        issues.append("版本或工作区不符合正式测量要求")
    if "faults" in summary:
        extra.update(fault_windows(path, start, stop, summary["fault_display"], summary["faults"], issues))
    if "gaussian" in summary:
        extra.update(gaussian_peaks(path, data, summary["gaussian"], issues))
    if "paging" in summary:
        extra.update(check_paging(path, start, stop, summary["paging"], issues))
    if "control" in summary:
        records = list(read_csv(path/"control.csv"))
        expected = summary["control"]
        if not check_control(records, expected, start, stop):
            issues.append("独立时钟计数或时限复算不一致")
    if "simulation" in summary:
        extra.update(check_simulation(read_csv(path/"intents.csv"), summary["simulation"], issues))
    if "producer" in summary:
        alerts = list(read_csv(path/"alerts.csv"))
        records = list(read_csv(path/"producer.csv"))
        counts, latency = match_telemetry(records, data, start, stop, issues)
        extra.update(latency)
        if any(summary["producer"][k] != v for k, v in counts.items()):
            issues.append("发布频率或回环计数不一致")
        expected = [int(e["alert"]) for e in records if e.get("alert")
                    and start <= int(e["sample_ns"]) < stop]
        if [int(e["sequence"]) for e in alerts] != expected:
            issues.append("告警序列不一致")
    return dict(recalculated=not issues, audit_issues=issues, **extra,
                **{k: source[k] for k in ("missed_present", "after_deadline", "dropped", "repeated")})


def thresholds(summary, kind, env, check):
    """保留执行器结论，附加原始数据核查，仅可将未证实项标为未通过。"""
    reasons = []
    expected = summary.get("fault_ok" if kind == "fault" else "workbench_ok" if kind == "workbench" else "passed")
    display = summary.get("display", {})
    if kind != "window" and summary["duration_s"] < 60 or kind == "window" and summary.get("seconds", 0) < 30:
        reasons.append("时长不足")
    if check.get("warmup", env.get("warmup", 0)) < 5:
        reasons.append("预热不足")
    if kind not in ("fault", "gaussian"):
        if display.get("fps", 0) < 60:
            reasons.append("新内容不足 60 FPS")
        for q, limit in (("p95_ms", 16.67), ("p99_ms", 33.33)):
            value = display.get("intervals", {}).get(q, float("inf"))
            if max(value, check.get("whole_"+q, value)) > limit:
                reasons.append(f"帧间隔 {q[:3].upper()} 超过 {limit} ms")
    if kind != "fault" and summary.get("max_event_ms", float("inf")) >= 100:
        reasons.append("应用事件达到 100 ms")
    if kind in ("viewport", "gaussian") and env["device"]["target_pixels"] != [3840, 2160]:
        reasons.append("视口不是物理 4K")
    if kind != "fault":
        for key, a, b in (("feedback", 33.33, 50), ("gestures", 33.33, 50), ("pose", 50, 80), ("scan", 150, 200)):
            value = summary.get(key)
            if key != "feedback" and value is None:
                continue
            if not value or (value.get("p95_ms", float("inf")) > a or value.get("p99_ms", float("inf")) > b
                    or value.get("unavailable_ms") or value.get("outcomes", {}).get("unseen")):
                reasons.append(key+" 超时或缺测")
        if check.get("telemetry_absent"):
            reasons.append("实显帧缺测遥测")
    if not expected and not reasons and not summary.get("issues"):
        reasons.append("原始执行器未签收")
    return reasons


def flatten(path, *, validate=True):
    """写入每一轮的绝对值。零表示测得零，缺测项保留空白。"""
    summary = read_json(path/"summary.json")
    env = read_json(path/"environment.json")
    check = {}
    if validate:
        try:
            check = audit(path)
        except (KeyError, OSError, TypeError, ValueError, IndexError, ZeroDivisionError) as exc:
            check = dict(recalculated=False, audit_issues=[str(exc)])
    display = summary.get("display", {})
    all_issues = [*summary.get("issues", ()), *check.get("audit_issues", ())]
    case = summary["case"]
    fault = case == "F1"
    workbench = case == "S4"
    expected = summary.get("fault_ok" if fault else "workbench_ok" if workbench else "passed")
    kind = ("fault" if fault else "workbench" if workbench else
            "window" if "scene" not in env else "gaussian" if "gaussian" in summary else "viewport")
    all_issues.extend(thresholds(summary, kind, env, check))
    valid = bool(expected and check.get("recalculated") and not all_issues)
    gpu = env.get("device", {})
    gaussian = summary.get("gaussian", {})
    peak = gaussian.get("peak", {})
    representative = gaussian.get("representative") or {}
    metrics = summary.get("control", {}).get("metrics", {})
    ctrl = summary.get("control", {})
    producer = summary.get("producer", {})
    paging = summary.get("paging", {})
    initial = next(iter(paging.get("preflight", ())), {})
    sequence = summary.get("recovery", {})
    driver = next((card["DriverVersion"] for card in env.get("graphics", ())
                   if card.get("Name") == gpu.get("device")), None)
    row = dict(folder=path.as_posix(), case=case, group=kind, verified=valid, issues="、".join(all_issues),
               build_id=env["build_id"], source_sha=env["source_sha"], test_sha=env["test_sha"],
               original_ok=expected, time=env["local_time"], theme=env["theme"], quality=summary.get("quality"),
               driver=driver, screen=env.get("screen"), qt_version=env.get("qt"), input=env.get("input"),
               platform=env.get("os"), control_period=summary.get("control", {}).get("period_ns"),
               script_hash=env["workload"].get("sha256"), source_cloud=env.get("cloud_hash"),
               source=env.get("seed_data"), reference_hash=env["seed_hash"], curve=summary.get("camera_trace_hash"),
               asset=env.get("data_hash", env.get("hash")), gpu=gpu.get("device"), api=gpu.get("api"),
               target=gpu.get("target_pixels"), dpr=env["dpr"], hz=env["hz"],
               seconds=summary.get("duration_s", summary.get("seconds")), qt=summary.get("qt_submissions"),
               frames=display.get("frames"), fps=display.get("fps"), max_event_ms=summary.get("max_event_ms"),
               display_gaps_100ms=display.get("gaps_100_ms"), rate_ok=summary.get("rate_ok"),
               rate_required=kind not in ("fault", "gaussian"), summary_digest=digest(path/"summary.json"),
               operations=summary.get("operations"), inconsistent_frames=summary.get("inconsistent_frames"),
               wrong_pixels=summary.get("wrong_pixels"), display_screens=summary.get("screens"),
               actual_dpr=summary.get("dpr"), actual_sizes=summary.get("physical_sizes"),
               points_in_frustum=summary.get("verified_frustum"), camera_upload=summary.get("bytes_after_warmup"),
               mesh_triangles=summary.get("peak_triangles"), instances=summary.get("peak_instances"),
               alerts=producer.get("alerts"), delivered=producer.get("received"),
               poses=producer.get("poses"), scans=producer.get("scans"), deltas=producer.get("deltas"),
               scan_upload=summary.get("scan_upload"), loop_closures=producer.get("loop_closures"),
               simulation_requests=summary.get("simulation", {}).get("requests"),
               simulation_acks=summary.get("simulation", {}).get("acknowledged"),
               simulation_expired=summary.get("simulation", {}).get("cancelled"),
               control_count=ctrl.get("count"), overruns=ctrl.get("overruns"),
               jitter99_ns=metrics.get("abs_jitter_ns", {}).get("p99"),
               jitter_max_ns=metrics.get("abs_jitter_ns", {}).get("p100"),
               consecutive_overruns=ctrl.get("consecutive_overruns"), deadline_ns=ctrl.get("deadline_ns"),
               execution_max_ns=metrics.get("execution_ns", {}).get("p100"),
               first_ready_ms=initial.get("first_ready_ms"), coverage_ready_ms=initial.get("coverage_ready_ms"),
               preflight_ms=sum(r["elapsed_ms"] for r in paging.get("preflight", ())) if initial else None,
               restore_ms=sequence.get("restore_ms"), pressure_levels=sequence.get("displayed_levels"),
               level_ids=paging.get("levels"), page_count=paging.get("reads"), page_bytes=paging.get("read_bytes"),
               peak_visible=paging.get("peak_visible"), peak_items=paging.get("peak_resident"),
               evictions=paging.get("evictions"), read_cancelled=paging.get("cancellations"),
               holes_ms=paging.get("holes_ms"), coarse_ms=paging.get("coarse_ms"), peak_resident=paging.get("peak_bytes"),
               pressure_ms=paging.get("pressure_ms"), N=summary.get("source_n", env.get("count")),
               R=peak.get("R"), V=peak.get("V"), K=peak.get("K"), longest=peak.get("longest"),
               covered=gaussian.get("covered"), incomplete=gaussian.get("incomplete"), unknown=gaussian.get("unknown"),
               k_p95=gaussian.get("k_p95"), v_frame=representative.get("V"), k_frame=representative.get("K"),
               pairs=representative.get("pairs"), version=representative.get("version"),
               device_bytes=peak.get("device_bytes"),
               contributions=peak.get("contributions"), temporary_bytes=peak.get("temporary_bytes"),
               **summary.get("resources", {}), **{k: v for k, v in check.items() if k != "audit_issues"})
    for section in ("intervals", "feedback", "gestures", "release", "pose", "scan", "render_record", "update"):
        item = display.get("intervals", {}) if section == "intervals" else summary.get(section, {})
        if section in ("feedback", "gestures", "release") and item:
            for code in ("exact", "covered_by_later_revision", "unseen"):
                row[section+"_"+code] = item.get("outcomes", {}).get(code, 0)
        for name in ("count", "p50_ms", "p95_ms", "p99_ms", "max_ms", "unavailable_ms",
                     "stale_time_percent", "max_continuous_stale_ms"):
            if name in item:
                row[section+"_"+name] = item[name]
    for tag in ("pick", "measure"):
        times = [round(r["elapsed_ms"]*MS) for r in summary.get("actions", ()) if r["kind"] == tag]
        if times:
            row.update({tag+"_"+k: v for k, v in periods(times).items()})
    return row


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    rows, problems, groups, seen = [], [], {}, set()
    for base in args.paths:
        paths = sorted(p.parent for p in base.rglob("environment.json"))
        if not paths:
            problems.append((str(base), "找不到测量记录"))
        for path in paths:
            identity = path.resolve()
            if identity in seen:
                problems.append((str(path), "同一轮不能重复计数"))
                continue
            seen.add(identity)
            try:
                row = flatten(path)
            except (FileNotFoundError, KeyError, ValueError, TypeError) as exc:
                problems.append((str(path), str(exc)))
                continue
            rows.append(row)
            group = tuple(str(row[k]) for k in
                          ("case", "theme", "quality", "build_id", "target", "gpu", "asset", "curve", "driver",
                           "platform", "screen", "dpr", "hz", "api", "script_hash", "control_period", "deadline_ns"))
            groups.setdefault(group, []).append(row)
    table(args.out/"rounds.csv", rows)
    verdict = []
    for key, records in groups.items():
        ok = sum(r["verified"] for r in records)
        success = len(records) >= 5 and ok == len(records)
        verdict.append(dict(case=key[0], key=key, rounds=len(records), verified=ok, passed=success,
                            paths=[r["folder"] for r in records]))
        print(f"{' / '.join(key[:3])}，逐轮核对 {ok}/{len(records)}，整组 {success}", flush=True)
    save(args.out/"audit.json", dict(groups=verdict, unresolved=problems))
    return int(bool(problems) or not groups or any(not x["passed"] for x in verdict))


if __name__ == "__main__":
    raise SystemExit(main())
