# -*- coding: utf-8 -*-
"""图表实显统计。只使用唯一归属的显示事件，数据和视角各有独立的内容编号。"""

from bisect import bisect_left
from itertools import pairwise

from tests.perf.medical_display import NS
from tests.perf.media_capture import times


def fresh(events, rows, name, field):
    """对提交序列和显示序列使用相同的去重规则。其他区域的刷新不代表本图重绘。"""
    out = []
    counts = {"repeat": [], "reverse": [], "skip": [], "stale": []}
    last = None
    for stamp, index in events:
        row = rows[index]["targets"].get(name)
        if row is None or not row.get(field):
            continue
        version = row[field]
        if row.get("stale"):
            counts["stale"].append(stamp)
            continue
        if last is not None:
            if version < last:
                counts["reverse"].append(stamp)
                continue
            if version == last:
                counts["repeat"].append(stamp)
                continue
            if version > last+1:
                counts["skip"].append((stamp, version-last-1))
        out.append((stamp, index))
        last = version
    return out, counts


def source_audit(samples, shows, rows, name, field, start, stop):
    """按采样窗核对首次显示，即使第一批或最后一批在显示窗外也不丢失归属。"""
    expected = {s["data"]:s for s in samples if start <= s["sample"] < stop}
    visible = {rows[i]["targets"][name][field]: stamp for stamp,i in shows}
    missing = sorted(expected.keys()-visible.keys())
    delays, ages = [], []
    merged = inconsistency = 0
    for seq,sample in expected.items():
        skipped = bool(sample.get("merged"))
        merged += skipped
        if seq not in visible:
            continue
        received = sample.get("received" if field=="data" else "input")
        shown = visible[seq]
        if skipped or received is None or shown < received:
            inconsistency += 1
            continue
        delays.append(shown-received)
        ages.append(shown-sample["sample"])
    late = sum(visible[seq]>=stop for seq in expected.keys() & visible.keys())
    missing_ranges = []
    for seq in missing:
        if missing_ranges and missing_ranges[-1][1] == seq:
            missing_ranges[-1][1] += 1
        else:
            missing_ranges.append([seq,seq+1])
    return dict(produced=len(expected), merged=merged, visible=len(expected)-len(missing),
                first_after_stop=late, missing=len(missing), missing_ranges=missing_ranges,
                invalid=inconsistency, arrival_ns=times(delays), capture_ns=times(ages))


def metrics(events, rows, name, field, start, stop, *, source=None):
    """边界前后的最近两个新内容作为完整样本，不以测量窗裁掉慢帧。"""
    if stop <= start:
        raise ValueError("计时区间无效")
    shows, counts = fresh(events, rows, name, field)
    stamps = [t for t, _ in shows]
    left, right = bisect_left(stamps, start), bisect_left(stamps, stop)
    covered = left > 0 and right < len(shows)
    edges = stamps[max(0, left-1):right+1]
    displayed = stamps[left:right]
    frames = [rows[i]["targets"][name] for _, i in shows[left:right]]
    samples = [(r["targets"][name]["submitted"], i) for i,r in enumerate(rows) if name in r["targets"]]
    submits, diagnostics = fresh(samples, rows, name, field)
    qt = [t for t,_ in submits if start <= t < stop]
    hz = NS/(stop-start)

    def latency(label):
        return times([stamp-row[label] for stamp,row in zip(displayed,frames) if row.get(label)])

    def count(values):
        return sum(start <= t < stop for t in values)

    audit = None if source is None else source_audit(source,shows,rows,name,field,start,stop)
    return dict(covered=covered, fps=len(displayed)*hz, unique=len(displayed), source=audit,
                system_shown=count(t for t,_ in events), repeated=count(counts["repeat"]),
                missed=sum(n for t,n in counts["skip"] if start <= t < stop),
                reverse=count(counts["reverse"]), stale=count(diagnostics["stale"]),
                qt_submitted=count(t for t,_ in samples), qt_reverse=count(diagnostics["reverse"]),
                qt_fresh=len(qt), qt_hz=len(qt)*hz,
                qt_span_hz=(len(qt)-1)*NS/(qt[-1]-qt[0]) if len(qt)>1 and qt[-1]>qt[0] else None,
                qt_max_gap_ns=max(b-a for a,b in pairwise([start,*qt,stop])),
                display_interval_ns=times([b-a for a,b in pairwise(edges)]),
                head_ns=displayed[0]-start if displayed else None,
                tail_ns=stop-displayed[-1] if displayed else None,
                per_second=[bisect_left(stamps,t+NS)-bisect_left(stamps,t)
                            for t in range(start,stop-NS+1,NS)],
                arrival_ns=latency("received" if field=="data" else "input"),
                capture_ns=latency("sample" if field=="data" else "input"),
                submit_to_display_ns=latency("submitted"))


def gate(result, *, high_rate=True):
    """按单图判定。设备、采集完整性、时长、长任务、源节拍和正确性由外层另外检查。"""
    faults = []
    if not result["covered"]:
        faults.append("新内容未覆盖两个边界")
    if result["reverse"] or result["qt_reverse"] or result["stale"]:
        faults.append("提交或显示过期内容")
    audit = result.get("source")
    if audit and (audit["invalid"] or not audit["produced"]):
        faults.append("采样批次与显示时刻不匹配")
    if high_rate:
        if result["fps"] < 60:
            faults.append("新内容实显不足 60 FPS")
        for key,limit in (("p95",16_670_000),("p99",33_330_000),("maximum",99_999_999)):
            if (result["display_interval_ns"][key] or NS)>limit:
                faults.append(f"相邻有效显示间隔 {key} 超限或缺测")
    else:
        missing = audit["missing"] if audit else result["missed"]
        if missing:
            faults.append("低频样本缺失")
        if audit and audit["arrival_ns"]["samples"]:
            delay = audit["arrival_ns"]
            if delay["p95"] > 50_000_000 or delay["p99"] > 100_000_000:
                faults.append("采样窗可见延迟超限")
    delay = result["arrival_ns"]
    if not result["unique"] or delay["samples"] != result["unique"]:
        faults.append("缺少延迟对应记录")
    elif delay["p95"] > 50_000_000 or delay["p99"] > 100_000_000:
        faults.append("可见延迟超限")
    return faults


def group_metrics(events,rows,targets,field,start,stop,*,source=None):
    """整窗只计本次有证据的同版本图。复用旧帧或窗口内局部更新单列。"""
    targets = tuple(targets)
    combined = []
    partial = mixed = stale = 0
    shown = {i for time,i in events if start<=time<stop}
    for i,entry in enumerate(rows):
        group = [entry["targets"][n] for n in targets if n in entry["targets"]]
        versions = {item[field] for item in group}
        aligned = {}
        if len(group)!=len(targets):
            partial += int(i in shown and bool(group))
        elif len(versions)!=1:
            mixed += int(i in shown)
        elif any(item.get("stale",False) for item in group):
            stale += int(i in shown)
        elif group:
            row = dict(group[0], submitted=max(v["submitted"] for v in group))
            for label in ("input","received","sample"):
                row[label] = min(r.get(label,0) for r in group)
            aligned["window"] = row
        combined.append(dict(targets=aligned))
    report = metrics(events,combined,"window",field,start,stop,source=source)
    return dict(report, partial=partial,mixed=mixed,invalid_group=stale)
