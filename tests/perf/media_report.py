# -*- coding: utf-8 -*-
"""由逐轮原始记录重建显示事件与应用任务表，同一场景和配置单独核查。"""

from argparse import ArgumentParser
from bisect import bisect_left, bisect_right
from hashlib import sha256
from pathlib import Path
import csv
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.perf.medical_display import NS, UHD, project, save

ROUNDS = ("round", "scene", "config", "session", "trace", "pid", "swapchain", "source",
          "max_millihz", "warmup_start_ns", "start_ns", "end_ns", "task_start_ns", "task_end_ns",
          "max_app_task_ns", "lost_events")
EVENTS = ("round", "trace", "pid", "swapchain", "index", "display_ns", "width", "height")
TARGETS = dict(A1="video", A2="video", B="masks", C="panner", D1="timeline", D2="timeline", E="video")


def require(value, reason):
    if not value:
        raise ValueError(reason)


def read(path):
    return json.loads(Path(path).read_text("utf8"))


def tasks(folder, start, stop):
    """逐项还原与观察窗口相交的完整任务。"""
    first = last = longest = None
    with (folder/"tasks.csv").open(encoding="utf8", newline="") as f:
        for row in csv.DictReader(f):
            begin, end = int(row["begin_ns"]), int(row["end_ns"])
            if first is None:
                first = begin
            require(end >= begin and (last is None or begin >= last), "任务时钟倒序或嵌套")
            last = end
            if begin < stop and end >= start:
                longest = max(longest or 0, end-begin)
    require(longest and first <= start and last >= stop, "任务记录不足")
    return first, last, longest


def displayed(folder, clock, updates, prior=None):
    """使用原始 QPC 和 PresentMon 显示等待时间复算。保留真正显示且属于该进程的边界帧。"""
    stamps, chains, seen, records = [], set(), set(), []
    start, end = clock["start_ns"], clock["stop_ns"]
    with (folder/"display.csv").open(encoding="utf8", newline="") as f:
        for row in csv.DictReader(f):
            require(row["dropped"] in ("True", "False"), "缺少系统丢帧标志")
            if row["dropped"] == "True":
                require(not row["display_ns"], "丢弃帧带有显示时刻")
                continue
            raw = (int(row["swapchain"]), int(row["present_qpc"]), float(row["delay_ms"]),
                   float(row["duration_ms"]), False, int(row["mode"]), int(row["interval"]), int(row["kind"]))
            present, shown = project(raw, clock["qpc_hz"])
            require(present == int(row["present_ns"]) and shown == int(row["display_ns"]), "系统时钟复算不符")
            if not (clock["origin_ns"] <= present < clock["end_ns"]):
                continue
            if not row["update"]:
                require(not (start <= shown < end), "有未归属的显示记录")
                continue
            key = int(row["update"])
            require(0 <= key < len(updates) and key not in seen, "更新索引越界或重复")
            item = updates[key]
            require(item["begin"] <= present <= item["end"], "呈现与应用更新无法对应")
            require(not stamps or stamps[-1] < shown, "显示时刻倒序")
            chains.add(raw[0])
            seen.add(key)
            stamps.append(shown)
            records.append(item["targets"])
    require(len(chains) == 1, "显示交换链不唯一")
    low, high = bisect_right(stamps, start)-1, bisect_left(stamps, end)
    require(low >= 0 and high < len(stamps) and high > low, "没有窗口首尾边界")
    if prior is not None:
        for row in records[:low]:
            prior.update({key: value["version"] for key, value in row.items()})
    return chains.pop(), stamps[low:high+1], records[low:high+1]


def versions(stamps, records, name, start, end, prior=None):
    """窗口事件不等于所有区域都更新。按每个表面真实提交的版本计数。"""
    previous = prior
    visible, latency, schedule = [], [], []
    repeated = skipped = reverse = blank = 0
    for stamp, targets in zip(stamps, records, strict=True):
        if stamp >= end:
            break
        row = targets.get(name)
        if row is None:
            blank += int(stamp >= start)
            continue
        n = row["version"]
        if stamp >= start:
            if previous is not None:
                repeated += int(n == previous)
                skipped += max(0, n-previous-1)
                reverse += int(n < previous)
            if n != previous:
                visible.append(stamp)
                if row.get("arrival") is not None:
                    latency.append(stamp-row["arrival"])
                if row.get("pts_ns") is not None:
                    schedule.append(stamp-row["pts_ns"])
        previous = n

    def times(seq):
        data = sorted(seq)
        n = len(data)
        def rank(q):
            return data[(q*n+99)//100-1] if n else None
        return dict(samples=n, p50=rank(50), p95=rank(95), p99=rank(99), maximum=rank(100))

    return dict(new_frames=len(visible), new_fps=len(visible)*NS/(end-start), missed_versions=skipped,
                repeated=repeated, reversed=reverse, unassigned=blank, first_ns=visible[0]-start if visible else None,
                tail_ns=end-visible[-1] if visible else None, arrival_to_display_ns=times(latency),
                pts_to_display_ns=times(schedule), content_intervals_ns=times(b-a for a, b in zip(visible, visible[1:])),
                per_second=[bisect_left(visible, t+NS)-bisect_left(visible, t)
                            for t in range(start, end-NS+1, NS)])


def visible_sync(stamps, records, start, end, prior=None):
    """只更新表头的窗口帧也要与上一幅仍在显示的视频比较。"""
    latest = dict(prior or {})
    result = {k: dict(comparable=0, different=0, max_frames=0, first_difference=None)
              for k in ("timeline", "panner", "meter")}
    for stamp, row in zip(stamps, records, strict=True):
        if stamp >= end:
            break
        latest.update((key, value["version"]) for key, value in row.items())
        if stamp < start or "video" not in latest:
            continue
        for k, record in result.items():
            if k not in latest:
                continue
            gap = latest[k]-latest["video"]
            record["comparable"] += 1
            if gap:
                record["different"] += 1
                record["max_frames"] = max(record["max_frames"], abs(gap))
                if record["first_difference"] is None:
                    record["first_difference"] = dict(display_ns=stamp, video=latest["video"], other=latest[k])
    return result


def evaluate(stamps, records, target, start, end, report, prior=None):
    """保留窗口与新内容两个读数，低帧率源更新及手势版本也分开计算。"""
    samples = [(s, r) for s, r in zip(stamps, records, strict=True) if start <= s < end]
    count = len(samples)
    intervals = sorted(b-a for a, b in zip(stamps, stamps[1:]))
    ranks = {q:intervals[(q*len(intervals)+99)//100-1] for q in (95, 99)}
    require(count == report["displayed"] and ranks[95] == report["display_interval_ns"]["p95"]
            and ranks[99] == report["display_interval_ns"]["p99"], "显示数或分位数与原始证据不符")
    span = end-start
    errors = list(report["issues"])
    for flag, issue in ((count*NS < span*60, "实显低于 60 FPS"),
                        (ranks[95] > 16_670_000, "P95 超过 16.67 ms"),
                        (ranks[99] > 33_330_000, "P99 超过 33.33 ms"),
                        (intervals[-1] >= 100_000_000, "至少一次显示间隔达到 100 ms"),
                        (report["max_task_ns"] >= 100_000_000, "至少一项应用任务达到 100 ms"),
                        (report["collector_loss"] != 0, "采集丢失或证据不足")):
        if flag:
            errors.append(issue)
    content = {}
    scene = report["scene"]
    watched = {target: scene["rate"]}
    if report.get("interaction"):
        watched["view"] = 60
    if target == "panner":
        watched.update(meter=60, spectrum=60, waves=60)
    if target == "video" and "masks" in scene:
        watched.update(meter=60, panner=60, timeline=60)
    for name, rate in watched.items():
        stats = versions(stamps, records, name, start, end, (prior or {}).get(name))
        expected = report if name == target else report.get("interaction") if name == "view" else None
        if expected:
            for k, value in stats.items():
                require(value == expected[k], "区域版本复算失败 "+name+" "+k)
        content[name] = stats
        if stats["new_frames"]*NS < rate*span or stats["reversed"] or stats["missed_versions"]:
            errors.append(f"{name} 有效帧率不足、倒序或漏帧")
    if scene.get("missed_overloads"):
        errors.append("漏报过载")
    if scene.get("decoder_error"):
        errors.append("宿主解码异常")
    sync, visible = {}, {}
    if "masks" in scene and target == "video":
        for name in ("timeline", "meter", "panner", "film"):
            pairs = [r[name]["version"]-r[target]["version"] for _, r in samples if name in r and target in r]
            sync[name] = dict(comparable=len(pairs), different=sum(x != 0 for x in pairs),
                              max_frames=max(map(abs, pairs), default=None))
        v = [r[target] for _, r in samples if target in r]
        sync["caption"] = dict(comparable=len(v), different=sum(x["cue"][0] != x["version"] for x in v))
        sync["playhead"] = dict(comparable=sum("timeline" in r for _, r in samples),
                                different=sum(r["timeline"]["frame"] != r["timeline"]["version"] % 480
                                              for _, r in samples if "timeline" in r))
        sync["caption_text"] = dict(comparable=len(v),
                                    different=sum(x["cue"][1] != f"cc{x['version'] % 480//60}" for x in v))
        visible = visible_sync(stamps, records, start, end, prior)
        if any(row["comparable"] != count or row["different"] for row in visible.values()):
            errors.append("存在局部更新后的音画版本偏差，或缺少可比较的初始帧")
        if any(sync[key]["different"] or not sync[key]["comparable"]
               for key in ("timeline", "meter", "caption", "panner", "playhead", "caption_text")):
            errors.append("同一次显示包含不同版本的字幕、时间线或表头，需复核")
    return dict(fps=count*NS/span, p95_ms=ranks[95]/1e6, p99_ms=ranks[99]/1e6, max_gap_ms=intervals[-1]/1e6,
                max_task_ms=report["max_task_ns"]/1e6, issues=errors, regions=content,
                sync=sync, visible_sync=visible, resources=report["resources"])


def table(path, header, rows):
    with path.open("x", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def supply(folder, start, stop):
    """分列产生素材、交付线程、显示时钟三段。只读原始记录，不改变任何显示区间。"""
    source = folder/"source.json"
    if not source.exists():
        return {}
    samples = read(source)
    active = [row for row in samples if start <= row[3] < stop]
    require(active, "测量期间无源帧")
    gaps = [(b[4]-a[4], a[0], b[0]) for a, b in zip(samples, samples[1:])
            if a[4] < stop and b[4] >= start]
    require(gaps and all(t >= 0 and b == a+1 for t, a, b in gaps), "输入时钟或源帧顺序异常")
    late = sorted(published-due for _, _, _, due, published in active)
    decode = folder/"decoder.json"
    result = dict(frames=len(active), maximum_gap_ns=max(gaps)[0],
                  production_ns=max(ready-begin for _, begin, ready, _, _ in active),
                  published_late_ns=dict(p95=late[(len(late)*95+99)//100-1],
                                         maximum=late[-1]), stalls=[list(row) for row in gaps if row[0] >= NS//10])
    if decode.exists():
        rows = read(decode)
        require(all(k == i for i, (k, *_) in enumerate(rows)), "解码帧号不连续")
        ticks = [ready-begin for _, begin, ready, _, _ in rows if start <= ready < stop]
        require(ticks, "测量期间无解码记录")
        result.update(decode_maximum_ns=max(ticks), decoded_frames=len(ticks))
    return result


def resources(folder, start, stop):
    rows = [r for r in read(folder/"resources.json") if start <= r["at_ns"] < stop]
    if len(rows) < 2:
        return {"samples": len(rows)}
    fields = ("page_faults", "working_set", "private_bytes", "dedicated_bytes", "shared_bytes",
              "handles", "threads", "gdi_objects", "user_objects")
    return dict(samples=len(rows), max_interval_ns=max(b["at_ns"]-a["at_ns"] for a, b in zip(rows, rows[1:])),
                delta={key:rows[-1][key]-rows[0][key] for key in fields
                       if rows[-1].get(key) is not None and rows[0].get(key) is not None})


def export(root, destination):
    config = read(root/"configuration.json")
    require(tuple(config["physical"]) == UHD, "物理尺寸不符")
    scene = config["scene"]
    pid = int(config["pid"])
    key = sha256((root/"configuration.json").read_bytes()).hexdigest()[:16]
    summary, rounds, events = [], [], []
    session = None
    for i, folder in enumerate(sorted(root.glob("round-*")), 1):
        require(folder.name == f"round-{i:02d}", "轮次不连续")
        clock, result = read(folder/"clock.json"), read(folder/"report.json")
        start, stop = clock["start_ns"], clock["stop_ns"]
        require(clock["pid"] == pid and clock["end_ns"] >= stop and stop-start == result["duration_ns"] > 0,
                "时长、进程或覆盖范围不一致")
        if not session:
            session = f"{pid}-{clock['origin_ns']}"
        require(not rounds or rounds[-1][11] <= clock["origin_ns"], "轮次时间重叠")
        first, last, maximum = tasks(folder, start, stop)
        require(maximum == result["max_task_ns"], "最大任务时长与原始采样不符")
        prior = {}
        chain, stamps, records = displayed(folder, clock, read(folder/"updates.json"), prior)
        require(sum(start <= x < stop for x in stamps) <= (round(1000*config["hz"])*(stop-start)+1000*NS-1)//(1000*NS),
                "显示事件超过本机刷新率")
        trace = f"{pid}-{clock['origin_ns']}-{i}"
        stat = evaluate(stamps, records, TARGETS[scene], start, stop, result, prior)
        stat.update(supply=supply(folder, start, stop), resource_series=resources(folder, start, stop))
        if any(f["physical"] != list(UHD) or f["std"] < 1 or f["black"] > .99 for f in result["images"]):
            stat["issues"].append("客户区尺寸或像素异常")
        if config["diagnostic"] or config["patch_digest"] or stop-start < 60*NS or start-clock["origin_ns"] < 5*NS:
            stat["issues"].append("调试版、非整洁版本或时长不足")
        summary.append(dict(round=i, **stat))
        # 缺失的证据输出明确的 unknown，让外部整数检查拒绝该轮。
        loss = result["collector_loss"] if result["collector_loss"] is not None else "unknown"
        rounds.append((i, scene, key, session, trace, pid, chain, "system_displayed",
                       round(1000*config["hz"]), clock["origin_ns"], start, stop, first, last, maximum, loss))
        events.extend((i, trace, pid, chain, index, stamp, *config["physical"]) for index, stamp in enumerate(stamps))
    require(rounds, "无轮次")
    destination.mkdir(parents=True, exist_ok=False)
    table(destination/"rounds.csv", ROUNDS, rounds)
    table(destination/"events.csv", EVENTS, events)
    save(destination/"review.json", dict(config=key, reference="../configuration.json", build=config["build_id"],
                                         scene=scene, rounds=summary))
    return summary


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("--name", default="review")
    args = cli.parse_args()
    if not args.name or Path(args.name).name != args.name or args.name in (".", ".."):
        cli.error("输出名称必须是当前证据目录内的新文件夹名")
    try:
        rows = export(args.root, args.root/args.name)
    except (OSError, KeyError, ValueError, IndexError, TypeError, csv.Error) as exc:
        print("证据不足或不一致", exc)
        return 2
    for r in rows:
        print(r["round"], f"{r['fps']:.4f} FPS", r["p95_ms"], r["p99_ms"], r["max_task_ms"], *r["issues"])
    if len(rows) < 5:
        print("少于 5 轮")
        return 2
    return int(any(r["issues"] for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
