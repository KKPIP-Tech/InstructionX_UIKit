# -*- coding: utf-8 -*-
"""复核显示时间加权、尾帧、换时钟、冻结、缺失、合并和失序。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


import csv
import json
import numpy as np

from tests.perf.spatial_freshness import age_stats, new_content, responsiveness, MS, NS


def main():
    data = [dict(display_ns=100*MS, pose_ns=90*MS), dict(display_ns=110*MS, pose_ns=100*MS),
            dict(display_ns=150*MS, pose_ns=100*MS)]
    result = age_stats(data, 100*MS, 200*MS, "pose_ns", 30)
    assert result["max_ms"] == 100 and result["p95_ms"] == 95 and result["p99_ms"] == 99
    assert result["stale_time_percent"] == 70 and result["max_continuous_stale_ms"] == 70
    data[1]["pose_ns"] = None
    assert age_stats(data, 90*MS, 200*MS, "pose_ns", 30)["gaps_ns"] == [[0, 10*MS], [20*MS, 60*MS]]
    data[2]["pose_ns"] = 5
    with np.testing.assert_raises(ValueError):
        age_stats(data, 90*MS, 200*MS, "pose_ns", 30)
    data[2]["scope"] = ("demo", "run", 2, "clock")
    result = age_stats(data, 90*MS, 200*MS, "pose_ns", 30)
    assert result["available_ms"] == 60 and result["recovered"] == 2
    data[2]["synchronized"] = False
    assert age_stats(data, 90*MS, 200*MS, "pose_ns", 30)["unsynchronized_ms"] == 50
    assert "p95_ms" not in age_stats([], 0, NS, "scan_ns", 200)
    rows = [dict(targets=dict(spatial=dict(version=k, state=dict(camera_revision=k, scope="s"))))
            for k in (1, 2, 2, 3, 4)]
    samples, tail, rates = new_content(rows, [(i*10+5, i) for i in range(5)], 10, 40)
    assert [x["display_ns"] for x in samples] == [10, 15, 35] and rates["frames"] == 2
    events = [dict(input_ns=12, camera_revision=2, scope="s"),
              dict(input_ns=36, camera_revision=4, scope="s")]
    assert responsiveness(events, samples+tail, 10, 40)["outcomes"] == {"exact": 2}
    print("[通过] 首末帧、加权分位数、缺失、跨段、合并和迟到显示")
    path = os.getenv("UIKIT_SPATIAL_WORKLOADS")
    if path:
        from tests.perf.spatial_inputs import workload
        assert workload()["source"] == "handoff"
        folder = Path(path).parent
        with (folder/"display_joined.csv").open(encoding="utf-8-sig") as f:
            samples = [{k: int(v) for k, v in item.items()} for item in csv.DictReader(f)]
        expected = json.loads((folder/"synthetic.json").read_bytes())["cases"]
        for case in ("normal", "backlog", "freeze"):
            rows = []
            for i in range(600):
                stamp = 10*NS+round(i*NS/60)
                t = stamp-(250*MS if case == "backlog" else 0)
                if case == "freeze" and 14*NS <= t < 14*NS+500*MS:
                    t = 14*NS
                rows.append(dict(display_ns=stamp, pose_ns=(t-20*MS)//(10*MS)*(10*MS),
                                 scan_ns=(t-30*MS)//(100*MS)*(100*MS)))
            if case == "freeze":
                assert samples == rows
            for channel, limit in (("pose", 80), ("scan", 200)):
                assert {"p50_ms", "p95_ms", "p99_ms", "max_ms", "threshold_ms",
                        "stale_time_percent", "max_continuous_stale_ms"} <= expected[case][channel].keys()
                result = age_stats(rows, 10*NS, 20*NS, channel+"_ns", limit)
                for k, value in expected[case][channel].items():
                    assert abs(result[k]-value) < 1.e-5, (case, channel, k, result[k], value)
        print("[通过] 独立计算结果与交接文件的十秒双通道分布一致")
    else:
        print("[跳过] 未指定 UIKIT_SPATIAL_WORKLOADS，未对照十秒参考分布")


if __name__ == "__main__":
    main()
