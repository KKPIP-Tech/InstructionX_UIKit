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


def reconstruct(path):
    """从原始 QPC、交换链、窗口区间和场景版本建立关联，忽略手填的摘要字段。"""
    clock = read_json(path/"clock_alignment.json")
    start, stop = clock["start_ns"], clock["stop_ns"]
    frequency = clock["qpc_hz"]
    rows = []
    for e in read_csv(path/"events.csv"):
        begin, end = int(e["begin_ns"]), int(e["end_ns"])
        if begin > end or rows and rows[-1]["end"] > begin:
            raise ValueError("窗口更新时间不可唯一归属")
        targets = {}
        if e["content_version"]:
            state = dict(scope=e["scope"], **{k: int(e[k]) if e.get(k) else None for k in (
                "version", "camera_revision", "generation", "revision", "pose_ns", "scan_ns",
                "recorded_ns", "submitted_ns", "sequence", "start_ns")})
            if not begin <= state["start_ns"] <= state["recorded_ns"] <= state["submitted_ns"] <= end:
                raise ValueError("提交记录越界")
            targets["spatial"] = dict(version=int(e["content_version"]), state=state)
        rows.append(dict(begin=begin, end=end, targets=targets))
    ends = [r["end"] for r in rows]
    paired, chains = set(), set()
    events, issues = [], set()
    previous = dropped = late = duplicate = 0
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
        if start <= show < stop and events and rows[j]["targets"]:
            item = rows[events[-1][1]]["targets"].get("spatial")
            duplicate += int(item is not None and item["version"] == rows[j]["targets"]["spatial"]["version"])
        events.append((show, j))
    if len(chains) != 1:
        issues.add("交换链数量异常")
    missing = sum(i not in paired and bool(row["targets"]) and start <= row["begin"] < stop
                  for i, row in enumerate(rows))
    if missing:
        issues.add("有未匹配的目标提交")
    data, tail, display = new_content(rows, events, start, stop)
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
                missed_present=missing, after_deadline=late, dropped=dropped, repeated=duplicate)


def digest(path):
    with path.open("rb") as src:
        return file_digest(src, "sha256").hexdigest()


def audit(path):
    summary = read_json(path/"summary.json")
    env = read_json(path/"environment.json")
    source = reconstruct(path)
    start, stop = source["start"], source["stop"]
    data, tail, display = source["data"], source["tail"], source["display"]
    issues = source["issues"]
    if display != summary["display"]:
        issues.append("帧间隔或实显数与摘要不符")
    if summary.get("measured_trace_hash") and digest(path/"inputs.csv") != summary["measured_trace_hash"]:
        issues.append("输入序列摘要不符")
    for name, key in (("inputs", "feedback"), ("gestures", "gestures")):
        if key not in summary:
            continue
        samples = [dict(input_ns=int(row["input_ns"]), camera_revision=int(row["camera_revision"]),
                        scope=row["scope"]) for row in read_csv(path/(name+".csv"))]
        if responsiveness(samples, data+tail, start, stop) != summary[key]:
            issues.append("输入反馈复算不一致")
    for channel, limit in (("pose", 80), ("scan", 200)):
        if channel in summary and age_stats(data, start, stop, channel+"_ns", limit) != summary[channel]:
            issues.append(channel+" 时效复算不一致")
    if env["pyside"] != "6.12.0" or env.get("patch_digest"):
        issues.append("版本或工作区不符合正式测量要求")
    if "control" in summary:
        records = list(read_csv(path/"control.csv"))
        expected = summary["control"]
        if len(records) != expected["count"] or sum(int(e["overrun_ns"]) > 0 for e in records) != expected["overruns"]:
            issues.append("独立时钟计数不一致")
    if "producer" in summary:
        alerts = list(read_csv(path/"alerts.csv"))
        expected = [int(e["alert"]) for e in read_csv(path/"producer.csv") if e.get("alert")
                    and start <= int(e["sample_ns"]) < stop]
        if [int(e["sequence"]) for e in alerts] != expected:
            issues.append("告警序列不一致")
    return dict(recalculated=not issues, audit_issues=issues,
                **{k: source[k] for k in ("missed_present", "after_deadline", "dropped", "repeated")})

def flatten(path, *, validate=True):
    """写入每一轮的绝对值。零表示测得零，缺测项保留空白。"""
    summary = read_json(path/"summary.json")
    env = read_json(path/"environment.json")
    check = {}
    if validate:
        try:
            check = audit(path)
        except (KeyError, OSError, TypeError, ValueError, IndexError) as exc:
            check = dict(recalculated=False, audit_issues=[str(exc)])
    display = summary.get("display", {})
    all_issues = [*summary.get("issues", ()), *check.get("audit_issues", ())]
    case = summary["case"]
    fault = case == "F1"
    workbench = case == "S4"
    expected = summary.get("fault_ok" if fault else "workbench_ok" if workbench else "passed")
    kind = ("fault" if fault else "workbench" if workbench else
            "window" if "scene" not in env else "gaussian" if "gaussian" in summary else "viewport")
    valid = bool(expected and check.get("recalculated") and not all_issues)
    if kind != "window" and (summary["duration_s"] < 60 or env["warmup"] < 5):
        valid = False
    if kind == "window" and summary.get("seconds", 0) < 30:
        valid = False
    gpu = env.get("device", {})
    peak = summary.get("gaussian", {}).get("peak", {})
    ctrl = summary.get("control", {})
    producer = summary.get("producer", {})
    paging = summary.get("paging", {})
    row = dict(folder=path.as_posix(), case=case, group=kind, verified=valid, issues="、".join(all_issues),
               build_id=env["build_id"], time=env["local_time"], theme=env["theme"], quality=summary.get("quality"),
               source=env.get("seed_data"), reference_hash=env["seed_hash"], curve=summary.get("camera_trace_hash"),
               asset=env.get("data_hash", env.get("hash")), gpu=gpu.get("device"), api=gpu.get("api"),
               target=gpu.get("target_pixels"), dpr=env["dpr"], hz=env["hz"],
               seconds=summary.get("duration_s", summary.get("seconds")), qt=summary.get("qt_submissions"),
               frames=display.get("frames"), fps=display.get("fps"), max_event_ms=summary.get("max_event_ms"),
               display_gaps_100ms=display.get("gaps_100_ms"), rate_ok=summary.get("rate_ok"),
               rate_required=summary.get("rate_required", kind != "fault"), summary_digest=digest(path/"summary.json"),
               points_in_frustum=summary.get("verified_frustum"), camera_upload=summary.get("bytes_after_warmup"),
               mesh_triangles=summary.get("peak_triangles"), instances=summary.get("peak_instances"),
               alerts=producer.get("alerts"), delivered=producer.get("received"),
               control_count=ctrl.get("count"), overruns=ctrl.get("overruns"),
               jitter99_ns=ctrl.get("metrics", {}).get("abs_jitter_ns", {}).get("p99"),
               holes_ms=paging.get("holes_ms"), coarse_ms=paging.get("coarse_ms"), peak_resident=paging.get("peak_bytes"),
               pressure_ms=paging.get("pressure_ms"), N=summary.get("source_n", env.get("count")),
               R=peak.get("R"), V=peak.get("V"), K=peak.get("K"), longest=peak.get("longest"),
               contributions=peak.get("contributions"), temporary_bytes=peak.get("temporary_bytes"),
               **summary.get("resources", {}), **{k: v for k, v in check.items() if k != "audit_issues"})
    for section in ("intervals", "feedback", "gestures", "release", "pose", "scan", "render_record", "update"):
        item = display.get("intervals", {}) if section == "intervals" else summary.get(section, {})
        for name in ("p50_ms", "p95_ms", "p99_ms", "max_ms", "unavailable_ms",
                     "stale_time_percent", "max_continuous_stale_ms"):
            if name in item:
                row[section+"_"+name] = item[name]
    return row


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    rows, problems, groups = [], [], {}
    for base in args.paths:
        paths = sorted(p.parent for p in base.rglob("environment.json"))
        if not paths:
            problems.append((str(base), "找不到测量记录"))
        for path in paths:
            try:
                row = flatten(path)
            except (FileNotFoundError, KeyError, ValueError, TypeError) as exc:
                problems.append((str(path), str(exc)))
                continue
            rows.append(row)
            group = tuple(str(row[k]) for k in
                          ("case", "theme", "quality", "build_id", "target", "gpu", "asset", "curve"))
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
