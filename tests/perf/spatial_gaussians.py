# -*- coding: utf-8 -*-
"""分区高斯的固定轨迹、实际屏幕覆盖和回读归属。高斯刷新率仅报告实测值。"""

from dataclasses import replace
from math import pi, sin

import numpy as np

from InstructionX_UIKit.spatial import upright
from tests.perf.spatial_freshness import table


GAUSSIANS = ("G1", "G2-30", "G2-50")


def gaussian_camera(home, case, t):
    """侧视密集重叠、靠墙放大、快速转动和返回。近墙按世界比例变化。"""
    trace = case.removeprefix("R1+")
    width, elevation = {"G1": (18.5, .058), "G2-30": (11.75, .141), "G2-50": (11.75, .223)}[trace]
    if t >= 0:
        t %= 60
    turn = min(1., max(0., (t-31)/9))
    near = sin(pi*(t-15)/15)**2 if 15 < t < 30 else 0.
    angle = .025*sin(.58*t)+2*pi*turn
    return replace(home, basis=upright(angle, elevation+.006*sin(.69*t)+.22*near),
                   span=(width, width*9/16), zoom=1.+.8*near,
                   target=(.15*sin(.69*t)+9.4*near, 0., 1.65))


def gaussian_report(directory, case, rows, display):
    """V、K 和贡献来自异步回读。只关联相同设备代与帧版本，不把上一帧统计套给本帧。"""
    versions = {}
    hazards = []
    for entry in rows:
        target = entry["targets"].get("spatial")
        if target is None:
            continue
        s = target["state"]
        if s["contribution_version"] is not None:
            versions[s["generation"], s["contribution_version"]] = s
        if s["overflow"] or s["invalid"] or s["gs_error"]:
            hazards.append(s["version"])
    samples, hist = [], []
    missing = partial = 0
    for shown in display:
        key = shown["generation"], shown["version"]
        stats = versions.get(key)
        if stats is None:
            missing += 1
            continue
        histogram = stats["tile_histogram"]
        w, h = shown["physical"]
        assert len(histogram) == 33 and sum(histogram) == ((w+15)//16)*((h+15)//16)
        values = dict(generation=key[0], version=key[1], display_ns=shown["display_ns"])
        hist.append(dict(values, **{f"bits_{k}": n for k, n in enumerate(histogram)}))
        complete = (not shown["holes"] and not shown["exhausted"] and not shown["failures"]
                    and stats["path"] == "compute" and not stats["overflow"] and not stats["invalid"])
        partial += int(not complete)
        samples.append(dict(values, complete=complete, V=stats["V"], K=stats["K"],
                            N=shown["N"], R=shown["R"], longest=stats["longest"],
                            contributions=stats["contributions"], temporary_bytes=shown["temporary_bytes"],
                            device_bytes=shown["device_bytes"], uploaded_bytes=shown["gs_upload"],
                            pairs=stats["K"]/max(stats["V"], 1)))
    table(directory/"gaussian_display.csv", samples)
    table(directory/"tile_histogram.csv", hist)
    v, pairs = (1_000_000, 4.) if case.endswith("G1") else (2_000_000, 12.)
    covered = [s for s in samples if s["complete"] and s["V"] >= v and s["pairs"] >= pairs]
    peak = {name: max((s[name] for s in samples), default=None)
            for name in ("N", "R", "V", "K", "longest", "contributions", "temporary_bytes", "device_bytes")}
    errors = []
    if hazards:
        errors.append("出现记录溢出、无效协方差或设备错误")
    if not covered:
        errors.append("同一实显帧的 V 和 K/V 未达到覆盖目标")
    if partial:
        errors.append("预热后转动时仍出现未加载完整的区域")
    if missing:
        errors.append("部分实显帧缺少对应的设备回读")
    p95 = int(np.percentile([s["K"] for s in samples], 95, method="higher")) if samples else None
    return dict(issues=errors, covered=len(covered), incomplete=partial, unknown=missing, matched=len(samples),
                hazards=hazards, target_v=v, target_k_per_v=pairs, peak=peak, k_p95=p95,
                representative=max(covered, key=lambda s: s["V"], default=None), fps_required=False)
