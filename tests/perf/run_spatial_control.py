# -*- coding: utf-8 -*-
"""不创建图形窗口的对照进程，命令行参数与 run_spatial_scene --control 一致。"""

from argparse import ArgumentParser
from pathlib import Path
import sys
from time import perf_counter_ns as now
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.perf.medical_capture import identity
from tests.perf.medical_display import save, NS
from tests.perf.spatial_capture import hardware
from tests.perf.spatial_control import Control


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--period-us", type=int, default=10000)
    parser.add_argument("--deadline-us", type=int, default=10000)
    parser.add_argument("--out", type=Path, default=Path("temp/spatial-evidence"))
    args = parser.parse_args()
    if args.seconds <= 0 or args.rounds < 1:
        parser.error("时长和轮数必须大于零")
    env = dict(**hardware(), **identity(), command=sys.argv, scene="off", simulation_only=True)
    for i in range(args.rounds):
        folder = args.out/f"off-{i+1:02}-{uuid4().hex[:8]}"
        folder.mkdir(parents=True, exist_ok=False)
        save(folder/"environment.json", env)
        probe = Control(args.period_us, args.deadline_us)
        try:
            start = now()+250_000_000
            probe.launch(start, start+round(args.seconds*NS))
            result = probe.report(folder)
            save(folder/"control.json", result)
            print(f"[完成] {folder} 采样 {result['count']}，超期 {result['overruns']}", flush=True)
        finally:
            probe.close()


if __name__ == "__main__":
    main()
