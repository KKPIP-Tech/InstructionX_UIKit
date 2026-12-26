# -*- coding: utf-8 -*-
"""验证压力相机轨迹、实际入锥覆盖及无数据路径，无需显示设备。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))



from dataclasses import replace

from InstructionX_UIKit.spatial import Camera, CloudBlock
from tests.perf.run_spatial_scene import coverage, trace_camera, trace_hash
from tests.perf.spatial_inputs import Inputs


def main():
    home = Camera(2560, 1440)
    blocks, _ = Inputs("L1", limit=12*65536).static()
    for t in (0, 1.6, 4.7, 9, 14.9):
        cam = trace_camera(home, "L1", t)
        assert coverage(cam, blocks) == 12*65536
    assert trace_hash(home, "S1") == trace_hash(home, "S1") != trace_hash(home, "L1")
    assert trace_camera(home, "S1", 32).camera == 2
    assert trace_camera(home, "S1", 22.5).zoom > 3
    assert trace_camera(home, "S1", 60) == home
    center = replace(home.view(1), target=(1e7, -1e7, 1.))
    block = CloudBlock.from_xyz("sample", [[1e7, -1e7, 0], [1e7+50., -1e7, .5]])
    assert coverage(center, [block]) == 1
    print("[通过] 静态负载、脚本相机、覆盖统计和独立复现摘要")


if __name__ == "__main__":
    main()
