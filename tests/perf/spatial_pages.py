# -*- coding: utf-8 -*-
"""可复现磁盘分块。读取与解码在宿主线程，几何总量只统计原始叶页。"""

from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from math import pi, sin
from time import perf_counter_ns as now, sleep

import numpy as np
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.spatial import BlockInfo, CloudBlock, PagingPolicy, SceneIndex, upright
from demo.pages.spatial_pages import PageReader
from tests.perf.spatial_freshness import MS, periods, table
from tests.perf.spatial_inputs import ROWS

SAMPLE_STEP = 32


def page_camera(home, case, t):
    """同一视野近场检查和横跨多个仓库，放大与缩小采用相同的迟滞规则。"""
    t %= 60.
    if case == "L2-near":
        return replace(home, basis=upright(.5*sin(t*.2), 1.+.23*sin(.68*t)), zoom=1.2+.6*sin(t*.43),
                       target=(3*sin(.51*t), 2*sin(.38*t), 1.6))
    if case == "L2-cross":
        return replace(home, basis=upright(.13*sin(.57*t), pi/2), zoom=1.+.3*sin(.3*t),
                       target=(44*sin(.66*t), 30*sin(.47*t), 1.6))
    raise ValueError(case)


class FilePages:
    """一个父区域由同一空间范围的多个输入块组成。粗层和原始叶均保留输入编号。"""

    def __init__(self, source, root=None):
        self.source = source
        self.folder, self.meta = source.stage() if root is None else source.stage(root)
        self.records = self.meta["blocks"]
        self.log = []
        self.keys = {}
        items = []
        groups = defaultdict(list)
        for i in range(len(self.records)):
            groups[i % 300].append(i)
        for zone, rows in groups.items():
            ids = tuple(rows)
            if source.gs:
                parent = None
            else:
                parent = f"lod-{zone:03}"
                bounds = np.asarray([self.records[i]["bounds"] for i in ids])
                low, high = bounds[:, 0].min(axis=0), bounds[:, 1].max(axis=0)
                n = sum((self.records[i]["size"]+SAMPLE_STEP-1)//SAMPLE_STEP for i in ids)
                items.append(BlockInfo(parent, (low, high), n, error=.024))
                self.keys[parent] = ids
            for i in ids:
                key = f"{source.case}-{i:04d}"
                record = self.records[i]
                self.keys[key] = i
                items.append(BlockInfo(key, record["bounds"], record["size"], parent=parent,
                                       kind="gaussian" if source.gs else "cloud", digest=record["sha256"],
                                       bytes_per_element=236 if source.gs else 28))
        self.index = SceneIndex(tuple(items), version=1)
        if self.index.count != source.count:
            raise ValueError("叶页点数不完整")

    def read(self, info):
        start = now()
        key = info.block_id
        sequence = self.keys[key]
        if isinstance(sequence, int):
            rows = self.source.read(self.folder, self.records[sequence], sequence)
            loaded = now()
            result = self.source.block(sequence, rows)
            read_bytes = rows.nbytes
        else:
            # 读取时先校验整个源块，再走确定性采样，保留源行号。
            groups, locations, read_bytes = [], [], 0
            for i in sequence:
                rows = self.source.read(self.folder, self.records[i], i)
                groups.append(rows[::SAMPLE_STEP].copy())
                locations.append(i*ROWS+np.arange(0, len(rows), SAMPLE_STEP))
                read_bytes += rows.nbytes
            loaded = now()
            points = np.concatenate(groups)
            result = CloudBlock.from_xyz(key, points[:, :3], source_ids=np.concatenate(locations),
                                         intensity=points[:, 3])
        self.log.append(dict(start_ns=start, read_ns=loaded-start, decode_ns=now()-loaded, key=key,
                             bytes=read_bytes, payload_bytes=result.nbytes))
        return result


class LoadSequence:
    """用可复现的负载通知验证实时策略。没有压力通知时保留全部固定参数。"""

    schedule = ((12., True), (13., True), (14., True), (15., True),
                (26., False), (27., False), (28., False), (29., False))

    def __init__(self, view, case, start):
        self.view = view
        self.quality = view.runtime_policy.quality
        self.active = self.quality == "realtime" and case.startswith("L2-")
        self.index = 0
        self.log = [dict(at_ns=start, quality=self.quality, pressure=0, seconds=0.)]

    def step(self, t):
        if not self.active:
            return
        while self.index < len(self.schedule) and t >= self.schedule[self.index][0]:
            _, overloaded = self.schedule[self.index]
            stamp = now()
            self.view.report_pressure(overloaded)
            level = self.view.diagnostics()["pages"]["pressure"]
            self.log.append(dict(at_ns=stamp, quality=self.quality, pressure=level, seconds=t))
            self.index += 1

    def verify(self, rows):
        levels = [r["pressure"] for r in self.log]
        actual = {r["pressure"] for r in rows}
        if self.active:
            if levels != [0, 1, 2, 3, 4, 3, 2, 1, 0] or actual != set(range(5)):
                return ["未完整提交各级压力及恢复"]
            if not rows or rows[-1]["pressure"] != 0:
                return ["压力期结束后未恢复画质"]
        elif any(levels) or actual.difference({0}):
            return ["未通知过载时意外降级"]
        return []

    def recovery(self, rows, start, stop):
        if not self.active or len(self.log) != 9:
            return {}
        end = self.log[-1]["at_ns"]
        first = next((r["display_ns"] for r in rows if r["display_ns"] >= end and not r["pressure"]
                      and not r["holes"] and not r["coarse"] and r["target"] == r["visible"]), None)
        seen = sorted({r["pressure"] for r in rows if start <= r["display_ns"] < stop})
        return dict(displayed_levels=seen, relief_ns=end,
                    recovered_ns=first, restore_ms=(first-end)/MS if first is not None else None)


def frustum_points(files, camera):
    """计时区间外，逐页复核实际显示相机下源点中心的入锥数量。"""
    count = 0
    axes = np.array(camera.basis[:2])
    limit = np.array((camera.width, camera.height)) / (2*camera.scale)
    for i, record in enumerate(files.records):
        low, high = np.asarray(record["bounds"])
        center = np.abs(axes @ ((low+high)*.5-camera.center))
        radius = np.abs(axes) @ ((high-low)*.5)
        if np.any(center-radius > limit+1.e-6):
            continue
        if np.all(center+radius < limit-1.e-6):
            count += record["size"]
            continue
        rows = files.source.read(files.folder, record, i)
        xy = (rows[:, :3]-camera.center) @ axes.T
        count += np.count_nonzero((np.abs(xy) <= limit).all(axis=1))
    return int(count)


class Reader:
    def __init__(self, source, view):
        self.view = view
        self.files = FilePages(source)
        self.policy = PagingPolicy(resident_bytes=512 << 20, upload_bytes=12 << 20, upload_ns=4*MS,
                                   max_pending=12, near_distance=2., prefetch_bytes=48 << 20)
        if source.gs:
            self.policy = PagingPolicy(resident_bytes=4900 << 20, upload_bytes=32 << 20,
                                       upload_ns=6*MS, max_pending=6)
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="spatial-reader")
        self.reader = PageReader(view, self.pool)
        self.preflight = []

    def warm_route(self, home, case):
        """沿已冻结的压力轨迹预热区域。测量时仍以真实视锥选块，流送开销另记。"""
        from tests.perf.spatial_gaussians import gaussian_camera
        # 预热留出手势与边界的余量。以提交完整输入时的预算触发逐块加载。
        cameras = [gaussian_camera(home, case, t) for t in
                   (0, 18., 20., 22.5, *(31+i/12 for i in range(108)))]
        candidates = []
        for camera in cameras:
            c = replace(camera, zoom=camera.zoom*.91)
            keys = frozenset(self.files.index.plan(c, pad=4).target)
            candidates.append((c, keys))
        unseen = set().union(*(k for _, k in candidates))
        total = sum(self.files.index.by_id[k].estimated_bytes for k in unseen)
        if total > self.policy.available:
            raise RuntimeError(f"预热窗口超出既定驻留预算 {total} B")
        while unseen:
            cam, keys = max(candidates, key=lambda pair: len(pair[1] & unseen))
            self.prepare(cam)
            unseen.difference_update(keys)

    def prepare(self, camera):
        view = self.view
        view.set_camera(camera)
        self.reader.sequence = self.files
        start = now()
        if view.scene_index is None:
            view.set_scene_index(self.files.index, policy=self.policy)
        else:
            QApplication.processEvents()
        first = filled = None
        while now()-start < 90_000*MS:
            QApplication.processEvents()
            p = view.diagnostics()["pages"]
            if p["visible"] and first is None:
                first = (now()-start)/MS
            if p["visible"] and not p["holes"] and filled is None:
                filled = (now()-start)/MS
            if p["exhausted"] or p["failures"]:
                raise RuntimeError(f"预热容量或读取失败 {p['failures']}")
            if (p["visible"] == p["target"] and not p["pending"] and not p["holes"]
                    and p["prefetch_ready"] == p["prefetch"]):
                self.preflight.append(dict(elapsed_ms=(now()-start)/MS, resident_bytes=p["resident_bytes"],
                                           first_ready_ms=first, coverage_ready_ms=filled,
                                           target=p["target"], visible=p["visible"], prefetch=p["prefetch"]))
                return
            sleep(.002)
        raise RuntimeError("未在预热时限内完成初始页")

    def reset(self):
        self.reader.clear()
        self.view.set_scene_index(None)
        self.files.log.clear()
        self.preflight.clear()

    def close(self):
        self.reader.clear()
        self.pool.shutdown(wait=True, cancel_futures=True)

    def report(self, folder, shown, start, stop):
        records = sorted(self.files.log, key=lambda r: r["start_ns"])
        table(folder/"page_reads.csv", records)
        active = [r for r in records if start <= r["start_ns"] < stop]
        view = self.view
        page = view.diagnostics()["pages"]
        intervals = []
        for i, row in enumerate(shown):
            end = shown[i+1]["display_ns"] if i+1 < len(shown) else stop
            intervals.append((end-row["display_ns"], row))
        def duration(name):
            return sum(n for n, r in intervals if r[name])/MS
        gaps, current = [], 0
        for n, r in intervals:
            if r["holes"]:
                current += n
            elif current:
                gaps.append(current/MS)
                current = 0
        errors = []
        if any(r["failures"] or r["exhausted"] for r in shown) or page["failures"]:
            errors.append("分页读取失败或驻留预算耗尽")
        if not self.files.source.gs and (gaps or current):
            errors.append("完整粗层预热后可见区域仍有空洞")
        if page["peak_bytes"] > self.policy.available:
            errors.append("分页驻留超出预算")
        if any(r["page_bytes"] > self.policy.upload_bytes for r in shown):
            errors.append("逐帧上传量超过上限")
        return dict(policy=asdict(self.policy), preflight=self.preflight, reads=len(active),
                    read_bytes=sum(r["bytes"] for r in active),
                    read=periods([r["read_ns"] for r in active]), decode=periods([r["decode_ns"] for r in active]),
                    holes_ms=duration("holes"), recovered_ms=gaps, still_missing_ms=current/MS,
                    coarse_ms=duration("coarse"), pressure_ms=duration("pressure"), peak_bytes=page["peak_bytes"],
                    pressure_request_ms=page["degraded_ns"]/MS,
                    late=page["late"], evictions=page["evictions"], cancellations=page["cancelled"],
                    peak_visible=max((r["visible"] for r in shown), default=0),
                    peak_resident=max((r["resident"] for r in shown), default=0),
                    levels=sorted({z for r in shown for z in r["levels"]}), issues=errors)
