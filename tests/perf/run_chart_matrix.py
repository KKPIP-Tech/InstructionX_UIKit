# -*- coding: utf-8 -*-
"""串行测量同一台物理显示器的图表负载，保留各轮原始数据与非零退出码。"""

import argparse
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# B01、C01 沿用原诊断，B02、B04 使用 run_chart_cold.py；A01 还需复跑原 complex。
LIVE = ("B06", "C02", "C03", "D01", "E01", "E03", "F01", "F02", "F03", "G01",
        *(f"{prefix}{i:02}" for prefix, n in (("H",8), ("I",6), ("J",4), ("K",6), ("L",1))
          for i in range(1, n+1)))
VIEWS = ("B03", "B05", "E02")
OPS = ("move", "left", "right", "top", "bottom", "top_left", "top_right",
       "bottom_left", "bottom_right", "maximize", "cross")
PROFILES = ("data16", "view", "both", "data90", "source", "window")


@dataclass(frozen=True)
class Job:
    key: str
    profile: str

    @property
    def name(self):
        return f"{self.key}.{self.profile}"

    @property
    def seconds(self):
        return 30 if self.profile == "window" else 60

    def arguments(self):
        args = [self.key, "--profile", self.profile, "--rounds", "5", "--seconds",
                str(self.seconds), "--warmup", "2"]
        if self.key.startswith("J") and self.profile == "both":
            args.append("--pick")
        return args


def jobs():
    for profile in PROFILES:
        if profile == "window":
            for op in OPS:
                yield Job("A03_"+op, profile)
            continue
        yield Job("A01" if profile == "data16" else "A02", profile)
        for key in LIVE:
            yield Job(key, profile)
        if profile == "view":
            for key in VIEWS:
                yield Job(key, profile)


def plan(include, skip):
    all_jobs = list(jobs())
    names = {j.name for j in all_jobs}
    for item in (*include, *skip):
        if item not in names and item not in PROFILES:
            raise ValueError(f"未知图表或工况 {item}")
    return [j for j in all_jobs if (not include or j.name in include or j.profile in include)
            and j.name not in skip and j.profile not in skip]


def collect(folder, job, identity):
    env = json.loads((folder/"environment.json").read_text("utf-8"))
    if env["build_id"] != identity or env["patch_digest"]:
        raise RuntimeError("采集版本与本组开始时不符")
    reports = [json.loads((folder/f"{n:02}-{job.key}"/"report.json").read_text("utf-8"))
               for n in range(1,6)]
    if not (folder/"collector.json").is_file():
        raise ValueError("采集器缺少丢失统计")
    spans = [r["clock"]["stop_ns"]-r["clock"]["start_ns"] for r in reports]
    if min(spans) < job.seconds*1_000_000_000 or any(
            r["settings"]["profile"] != job.profile for r in reports):
        raise ValueError("录制时长或工况错误")
    return dict(external=sum(r["external_verified"] for r in reports),
                failed=sum(bool(r["faults"]) for r in reports),
                long_tasks=sum(r["long_tasks"] for r in reports),
                issues=sorted(set(i for r in reports for i in r["issues"])),
                min_fps=min(v["fps"] for r in reports for v in r["displays"].values()))


def measure(job, folder, build):
    """退出失败与实测未过分开记录，后续项目仍独立取证。"""
    start = monotonic()
    command = [sys.executable, "-X", "faulthandler", "tests/perf/run_chart_display.py",
               *job.arguments()]
    log = folder/(job.name+".log")
    with log.open("xb") as f:
        proc = subprocess.run(command, stdout=f, stderr=subprocess.STDOUT, cwd=ROOT)
    row = dict(job=job.name, elapsed=round(monotonic()-start, 2), exit_code=proc.returncode)
    try:
        path = next(s for s in log.read_text("utf-8",errors="replace").splitlines()
                    if s.replace("\\","/").startswith("temp/performance/"))
        root = (ROOT/path).resolve()
        row["folder"] = root.relative_to(ROOT/"temp/performance").as_posix()
        row.update(collect(root, job, build))
    except (KeyError, StopIteration, ValueError, OSError) as exc:
        row.update(error=str(exc) or "无原始记录")
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("include", nargs="*", help="留空测全部，也可以传 data16 G01.both")
    parser.add_argument("--skip", nargs="+", default=[])
    parser.add_argument("--list", action="store_true", help="只列清单，不采集")
    args = parser.parse_args()
    try:
        items = plan(args.include, args.skip)
    except ValueError as e:
        parser.error(str(e))
    if not items:
        parser.error("没有选中的实显项目")
    print(f"{len(items)} 项，纯测量 {5*sum(j.seconds for j in items)} 秒", flush=True)
    if args.list:
        print(" ".join(j.name for j in items))
        return
    from tests.perf.medical_capture import identity
    info = identity()
    if ROOT != Path.cwd() or info["patch_digest"]:
        parser.error("请从同步后的干净测试分支根目录运行")
    root = (ROOT/"temp/performance"/info["source_sha"]/"realtime"/
            datetime.now().strftime("matrix-%y%m%d-%H%M%S-%f"))
    root.mkdir(parents=True)
    print(root.relative_to(ROOT), flush=True)
    (root/"plan.json").write_text(json.dumps(dict(info, command=sys.argv,
                       jobs=[j.name for j in items]),ensure_ascii=False), encoding="utf-8")
    errors = failures = 0
    with (root/"index.jsonl").open("x", encoding="utf-8") as stream:
        for n, job in enumerate(items, 1):
            if identity()["build_id"] != info["build_id"]:
                raise RuntimeError("采集版本已变动")
            print(f"{n}/{len(items)} {job.name}", flush=True)
            result = measure(job, root, info["build_id"])
            errors += int(bool(result["exit_code"] or result.get("external") != 5))
            failures += int(bool(result.get("failed")))
            print(json.dumps(result, ensure_ascii=False), file=stream, flush=True)
            print(result, flush=True)
    print(f"取证异常 {errors} 项，时序超限 {failures} 项", flush=True)
    if failures or errors:
        raise SystemExit(2 if errors else 1)


if __name__ == "__main__":
    main()
