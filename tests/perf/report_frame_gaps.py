# -*- coding: utf-8 -*-
"""离线复核同窗新版本间隔。按事件开始时间分组，不能从同一时段出现推断因果。"""

import argparse
from bisect import bisect_left
import csv
import json
import math
from pathlib import Path
from statistics import fmean


GROUPS = ("两者均无", "进度条", "正文", "正文与进度条")


def group_gaps(stamps, chat_paints, progress_updates):
    """逐个相邻新版本统计 [前次提交, 本次提交)，同类事件在同段内只算一次。"""
    if not all(math.isfinite(t) for t in stamps):
        raise ValueError("提交时间不是有限值")
    if len(stamps) < 2:
        raise ValueError("新版本不足两个，无法比较间隔")
    chat, progress = sorted(chat_paints), sorted(progress_updates)
    if not all(math.isfinite(t) for times in (chat, progress) for t in times):
        raise ValueError("事件时间不是有限值")
    groups = {key: [] for key in GROUPS}
    for start, end in zip(stamps, stamps[1:]):
        if end <= start:
            raise ValueError("相邻新版本的时间没有递增")
        has_text = bisect_left(chat, start) != bisect_left(chat, end)
        has_progress = bisect_left(progress, start) != bisect_left(progress, end)
        groups[GROUPS[2 * has_text + has_progress]].append((end - start) * 1000)
    return groups


def csv_rows(root, number, name):
    path = root / f"round_{number:02d}_{name}.csv"
    with path.open(newline="", encoding="utf-8-sig") as stream:
        yield from csv.DictReader(stream)


def collect(root, viewport):
    """按轮检查 CSV 与报告中的计数，禁止跨轮拼接首尾间隔。"""
    rounds = json.loads((root / "summary.json").read_text(encoding="utf-8"))["rounds"]
    groups = {key: [] for key in GROUPS}
    if not rounds:
        raise ValueError("报告没有测量轮次")
    for number, report in enumerate(rounds, 1):
        if report["round"] != number or report["only"] != "complex":
            raise ValueError("需要完整同窗场景及连续轮次")
        metrics = {item["viewport"]: item for item in report["fresh_chart_metrics"]}
        if viewport not in metrics:
            raise ValueError(f"未记录 {viewport} 的新版本统计")
        stamps = []
        for row in csv_rows(root, number, "frames"):
            if row["viewport"] != viewport:
                continue
            if row["fresh_chart"] not in ("True", "False"):
                raise ValueError("缺少图表版本变化标志")
            if row["fresh_chart"] == "True":
                if row["painted"] != "True":
                    raise ValueError("未绘制的提交不能算作新版本")
                stamps.append(float(row["timestamp"]))
        chat = [float(row["timestamp"]) for row in csv_rows(root, number, "chat_paints")]
        updates = [float(row["started"]) for row in csv_rows(root, number, "ui_tasks")
                   if row["source"] == "load.progress"]
        metric = metrics[viewport]
        if (len(stamps) != metric["frames"] or len(chat) != report["conversation"]["paints"]
                or len(updates) != report["producer_parts_ms"]["progress"].get("count", 0)):
            raise ValueError(f"第 {number} 轮绘制、提交或控件记录数量不符")
        if not report["functional_pass"]:
            raise ValueError(f"第 {number} 轮功能检查失败，不能作为有效性能样本")
        start = report["start_counter"]
        if not start <= stamps[0] <= stamps[-1] <= start + report["elapsed_seconds"]:
            raise ValueError(f"第 {number} 轮提交时间超出测量范围")
        current = group_gaps(stamps, chat, updates)
        for threshold, key in ((16.67, "over_16_67_ms"), (33.33, "over_33_33_ms")):
            count = sum(t > threshold for gaps in current.values() for t in gaps)
            if count != metric[key]:
                raise ValueError(f"第 {number} 轮超过 {threshold} 毫秒的间隔数不符")
        for key, gaps in current.items():
            groups[key].extend(gaps)
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="run_realtime 的同窗报告目录")
    parser.add_argument("--viewport", choices=("chart_left", "chart_right"), default="chart_left")
    args = parser.parse_args()
    groups = collect(args.folder, args.viewport)
    print(f"{args.viewport}  同期事件  间隔数  平均毫秒  超过16.67  超过33.33")
    for key, gaps in groups.items():
        mean = f"{fmean(gaps):.2f}" if gaps else "无"
        print(key, len(gaps), mean, sum(t > 16.67 for t in gaps), sum(t > 33.33 for t in gaps))
    print("仅统计相邻新版本之间的事件，不含首尾等待，不代表显示器呈现时间。")


if __name__ == "__main__":
    main()
