# -*- coding: utf-8 -*-
"""复算显示归属、采样年龄及 CPU 和上传记录。只读已有文件，不创建 Qt 应用。"""

from collections import Counter, defaultdict
import csv
from itertools import pairwise
from math import ceil

from tests.perf.chart_ledger import NS, ms, mib, read, size
from tests.perf.medical_display import project


def percentile(items, q):
    return sorted(items)[ceil(len(items)*q)-1] if items else None


def observed_age(frames, start, stop):
    """上帧在下次首次呈现前仍可见。需要完整边界，否则无从知道开始时的年龄。"""
    if not frames or frames[0][0]>start or frames[-1][0]<stop:
        return None
    values = []
    for (shown,origin),(next_shown,_) in pairwise(frames):
        end = min(stop,next_shown)
        if end<=max(start,shown):
            continue
        if not 0<origin<=shown:
            return None
        values.append(end-origin)
    return max(values,default=None)


def validate_events(folder, rows, clock, matched):
    """独立复算 CSV 中的单调时刻与唯一更新区间，丢弃事件不能贡献画面。"""
    start,stop = clock["start_ns"],clock["stop_ns"]
    records = []
    pairs, chains = set(), set()
    dropped = 0
    with (folder/"display.csv").open(encoding="utf8",newline="") as stream:
        for item in csv.DictReader(stream):
            if item["dropped"] not in ("False","True","0","1"):
                raise ValueError("未知丢弃标志")
            raw = (item["swapchain"],int(item["present_qpc"]),float(item["delay_ms"]),
                   float(item["duration_ms"]),item["dropped"] in ("True","1"),
                   int(item["mode"]),int(item["interval"]),int(item["kind"]))
            present,stamp = project(raw,clock["qpc_hz"])
            if present!=int(item["present_ns"]) or item["display_ns"]!=("" if stamp is None else str(stamp)):
                raise ValueError("呈现时刻与原始计数不一致")
            dropped += int(raw[4] and start<=present<stop)
            if not rows or present<rows[0]["begin"] or present>rows[-1]["end"]:
                continue
            chains.add(item["swapchain"])
            if not item["update"]:
                if start<=present<stop:
                    raise ValueError("无法确认呈现归属")
                continue
            i = int(item["update"])
            if i in pairs or not 0<=i<len(rows) or not rows[i]["begin"]<=present<=rows[i]["end"]:
                raise ValueError("外部呈现没有唯一对应的窗口更新")
            pairs.add(i)
            if stamp is not None:
                records.append([stamp,i])
    if len(chains)!=1 or records!=matched or any(a[0]>=b[0] for a,b in pairwise(records)):
        raise ValueError("交换链或实显映射不一致")
    if any(a["end"]>b["begin"] for a,b in pairwise(rows)):
        raise ValueError("主窗口更新区间重叠")
    if any(i not in pairs and row["targets"] and start<=row["begin"]<stop for i,row in enumerate(rows)):
        raise ValueError("记录中有未归属的目标提交")
    return dropped


def validate_tasks(folder, start, stop):
    """按原事件的完整时间核验，不能在测量边界处截短。"""
    count = longest = 0
    with (folder/"tasks.csv").open(newline="",encoding="utf8") as stream:
        for item in csv.DictReader(stream):
            a,b = int(item["begin_ns"]),int(item["end_ns"])
            if a<stop and b>=start:
                longest = max(longest,b-a)
                count += b-a>=100_000_000
    return count,longest


def series_events(events, rows, names, field):
    """按每次外部实显对应的实际帧，逐图和整窗同时去重。"""
    last, result = {}, defaultdict(list)
    for stamp,index in events:
        targets = rows[index]["targets"]
        versions = []
        for key,view in targets.items():
            if key not in names or view.get("stale") or not view.get(field):
                continue
            versions.append(view[field])
            if view[field]<=last.get(key,0):
                continue
            last[key] = view[field]
            result[key].append((stamp,view["sample"] if field=="data" else view["input"],view[field]))
        if len(names)>1 and len(versions)==len(names) and len(set(versions))==1:
            if versions[0]>last.get("window",0):
                last["window"] = versions[0]
                origin = min(v["sample" if field=="data" else "input"] for v in targets.values())
                result["window"].append((stamp,origin,versions[0]))
    return result


def check_score(frames, score, start, stop, produced):
    stamps = [t for t,s,n in frames]
    left = sum(t<start for t in stamps)
    right = sum(t<stop for t in stamps)
    intervals = [b-a for a,b in pairwise(stamps[max(0,left-1):right+1])]
    if not left or right>=len(stamps) or not score["covered"]:
        raise ValueError("缺少跨界显示证据")
    if (right-left!=score["unique"] or abs((right-left)*NS/(stop-start)-score["fps"])>1e-8
            or score["display_interval_ns"]["samples"]!=len(intervals)
            or max(intervals)!=score["display_interval_ns"]["maximum"]):
        raise ValueError("新版本数或最长间隔不一致")
    for p in (50,95,99):
        if percentile(intervals,p/100)!=score["display_interval_ns"][f"p{p}"]:
            raise ValueError("分位数与外部显示计数不符")
    source = score.get("source")
    if source:
        visible = produced.intersection(seq for t,s,seq in frames)
        if (source["produced"]!=len(produced) or source["visible"]!=len(visible)
                or source["missing"]!=len(produced-visible)):
            raise ValueError("采样窗批次归属不一致")


def target_stats(rows, start, stop):
    """样本单位为一次控件提交。几何含索引。显存占用、CPU 命令时长和提交不视为 GPU 用时。"""
    samples = [x for x in rows if start<=x["submitted"]<stop]
    result = dict(submissions=len(samples))
    for key in ("sync_ms","draw_ms"):
        values = [r[key] for r in samples if key in r]
        for p in (50,95):
            v = percentile(values,p/100)
            result[f"{key}_p{p}"] = round(v,6) if v is not None else None
    for name in ("gpu_delta","field_gpu_delta"):
        items = [x[name] for x in samples if name in x]
        if items:
            amounts = Counter()
            for item in items:
                if any(n<0 for n in item.values()):
                    raise ValueError("上传计数已复位，不能直接差分")
                amounts.update(item)
            result.update(amounts)
    planes = {size(plane["size"]) for x in samples for plane in x.get("field_sources",()) if plane.get("size")}
    if planes:
        result["plane_px"] = " / ".join(sorted(planes))
    stats = [x["gpu"] for x in samples if "gpu" in x]
    if stats:
        if any("lastIndexBytes" not in s for s in stats):
            raise ValueError("未记录三维索引字节数")
        result["index_subset"] = sum(x["lastIndexBytes"] for x in stats)
        if result["index_subset"]>result.get("geometryBytes",0):
            raise ValueError("索引上传量大于几何总量")
        clips = {size(x["plotScissor"][2:]) for x in stats if x.get("plotScissor")}
        if len(clips)==1:
            result["plot_px"] = next(iter(clips))
        for key in ("bufferBytes","volumeAllocated","depthPassBytes"):
            result[key] = max((x[key] for x in stats if key in x),default=None)
        result["camera_changes"] = sum(a.get("cameraRevision")!=b.get("cameraRevision")
                                       for a,b in pairwise(stats))
    return result


def cross_target(events, names, start, stop):
    """同一批次在最后一块视口与第一块视口首次可见的差值。缺图时不以零代替。"""
    if len(names)<2:
        return {}
    arrivals = defaultdict(list)
    for name in names:
        for stamp,origin,seq in events[name]:
            if start<=stamp<stop:
                arrivals[seq].append(stamp)
    complete = [max(a)-min(a) for a in arrivals.values() if len(a)==len(names)]
    return dict(incomplete=len(arrivals)-len(complete),aligned=len(complete),
                max_skew_ms=ms(max(complete,default=None)))


def window_frames(rows, events, window, start, stop):
    """按提交顺序复核每次 Qt 窗口状态与图表同屏。没有共同几何时不补齐缺帧。"""
    by_index = defaultdict(list)
    samples = window["frames"]
    for name,frames in samples.items():
        selected = [(i,r["targets"][name]["submitted"]) for i,r in enumerate(rows) if name in r["targets"]]
        if not frames and any(start<=t<stop for _,t in selected):
            raise ValueError("窗口提交没有几何记录")
        # note 与 submit 分别读取时钟，测量首尾有可能刚好落在两次读数之间。
        offset = 0
        for item in frames:
            while offset<len(selected) and selected[offset][1]<item["time"]:
                offset += 1
            if offset>=len(selected):
                raise ValueError("窗口几何与提交数不匹配")
            i,tick = selected[offset]
            if not rows[i]["begin"]<=item["time"]<=tick<=rows[i]["end"]:
                raise ValueError("窗口几何跨越了更新边界")
            state = (tuple(item["rect"]),item["maximized"],item["screen"],item["dpr"])
            by_index[i].append(state)
            offset += 1
    if any(start<=r["begin"] and r["end"]<stop and len(r["targets"])!=len(by_index[i])
           for i,r in enumerate(rows) if r["targets"]):
        raise ValueError("整窗几何记录缺失")
    requests = window["operations"]
    seen, previous = [], None
    for stamp,i in events:
        values = by_index.get(i,[])
        if len(values)!=len(samples) or len(set(values))!=1:
            continue
        state = values[0]
        if state==previous:
            continue
        previous = state
        if start<=stamp<stop:
            seen.append(stamp)
    intervals = [b-a for a,b in pairwise(seen)]
    names = {x["screen"] for v in samples.values() for x in v}
    dprs = {x["dpr"] for v in samples.values() for x in v}
    valid = all(x["visible"] and x["pixels"]==x["expected"] for frames in samples.values() for x in frames)
    return dict(geometry_requests=len(requests),geometry_observed=len(seen),geometry_valid=valid,
                screens=" / ".join(sorted(names)),dprs=" / ".join(str(x) for x in sorted(dprs)),
                geometry_interval_p95_ms=ms(percentile(intervals,.95)))


def inspect_trace(folder, report):
    """返回逐图诊断、整窗统计与数据年龄上界。异常时保留原文件并拒绝无证据统计。"""
    clock = report["clock"]
    start,stop = clock["start_ns"],clock["stop_ns"]
    if not report["external_verified"] or report.get("lost")!=0 or report.get("issues"):
        raise ValueError("缺少外部核验")
    rows = read(folder/"updates.json")
    matched = read(folder/"matched.json")
    if validate_events(folder,rows,clock,matched)!=report["dropped"]:
        raise ValueError("丢弃计数不一致")
    if validate_tasks(folder,start,stop)!=(report["long_tasks"],report["max_event_ns"]):
        raise ValueError("主线程长事件与记录不一致")
    if clock!=read(folder/"clock.json"):
        raise ValueError("时钟不符")
    samples = [s for s in read(folder/"samples.json") if start<=s["sample"]<stop]
    produced = {s["data"] for s in samples}
    if len(samples)!=report["sampled"] or len(produced)!=len(samples):
        raise ValueError("生产样本数不一致")
    ages,diagnostics = {},{}
    names = set(report["devices"])
    fields = set(k.rsplit(".",1)[1] for k in report["displays"])
    total = dict(max_event_ms=ms(report["max_event_ns"]),
                 hits=sum("hit" in s for s in samples) if report["settings"].get("pick") else None,
                 rejected=sum(bool(s.get("rejected")) for s in samples)
                 if report["settings"].get("queued_geometry") else None)
    if len(names)>1 and set(report.get("groups",{}))!=fields:
        raise ValueError("整窗与逐图指标不完整")
    for field in sorted(fields):
        series = series_events(matched,rows,names,field)
        for name in sorted(names | ({"window"} if len(names)>1 else set())):
            v = report["groups"][field] if name=="window" else report["displays"][name+"."+field]
            check_score(series[name],v,start,stop,produced)
            if field=="data":
                ages[name] = observed_age([(t,origin) for t,origin,n in series[name]],start,stop)
        total.update({field+"_"+k:v for k,v in cross_target(series,names,start,stop).items()})
    for name in sorted(names):
        entries = [r["targets"][name] for r in rows if name in r["targets"]]
        diagnostics[name] = target_stats(entries,start,stop)
    for a,b,label in (("received","dequeued","queue"),("dequeued","end","consume")):
        lengths = [s[b]-s[a] for s in samples if a in s and b in s]
        total[label+"_p50_ms"] = ms(percentile(lengths,.50))
        total[label+"_p95_ms"] = ms(percentile(lengths,.95))
    for key in ("sync_ms","draw_ms"):
        lengths = [sum(v[key] for v in row["targets"].values() if key in v) for row in rows
                   if start<=row["begin"]<stop and any(key in v for v in row["targets"].values())]
        total[key+"_sum_p50"] = round(percentile(lengths,.5),6) if lengths else None
        total[key+"_sum_p95"] = round(percentile(lengths,.95),6) if lengths else None
    if report["settings"]["profile"]=="window":
        total.update(window_frames(rows,matched,read(folder/"window.json"),start,stop))
        shots = read(folder/"positions.json")
        total["positions_valid"] = bool(shots and all(s["valid"] for s in shots))
    peaks = report["peaks"]
    for k in ("shared_bytes","dedicated_bytes","working_set","private_bytes"):
        total[k+"_mib"] = mib(peaks.get(k))
    for k in ("threads","handles","gdi_objects","user_objects"):
        total[k] = peaks.get(k)
    resources = [r for r in read(folder/"resources.json") if start<=r["at_ns"]<stop and "cpu_seconds" in r]
    if len(resources)>1:
        a,b = resources[0],resources[-1]
        total["cpu_cores"] = round((b["cpu_seconds"]-a["cpu_seconds"])*NS/(b["at_ns"]-a["at_ns"]),4)
    return diagnostics,total,ages
