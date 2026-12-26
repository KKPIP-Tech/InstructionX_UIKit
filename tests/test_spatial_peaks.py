# -*- coding: utf-8 -*-
"""从事件重放可重复的压力波形，使用原始点数复算分页视锥。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from tempfile import TemporaryDirectory
from types import SimpleNamespace
import numpy as np
from InstructionX_UIKit.spatial import Camera
from tests.perf.spatial_inputs import Inputs
from tests.perf.spatial_pages import FilePages, LoadSequence, frustum_points, page_camera


class Receiver:
    def __init__(self, quality):
        self.runtime_policy = SimpleNamespace(quality=quality)
        self.pressure = 0

    def report_pressure(self, overloaded):
        self.pressure += 1 if overloaded else -1

    def diagnostics(self):
        return dict(pages=dict(pressure=self.pressure))


def main():
    with TemporaryDirectory() as tmp:
        src = Inputs("L2", limit=2*65536+45)
        pages = FilePages(src, tmp)
        points = np.concatenate([src.generate(i)[:, :3] for i in range(len(src))])
        for t in (0., 2., 5., 12.2):
            cam = page_camera(Camera(2560, 1440), "L2-cross", t)
            xy = (points-cam.center) @ np.array(cam.basis[:2]).T
            visible = np.all(np.abs(xy*cam.scale) <= (1280, 720), axis=1)
            assert frustum_points(pages, cam) == np.count_nonzero(visible)
    for case, quality in (("L2-near", "realtime"), ("L2-cross", "fixed"), ("R1", "realtime")):
        runner = LoadSequence(Receiver(quality), case, 0)
        rows = []
        for t in range(60):
            runner.step(t)
            rows.append(dict(pressure=runner.view.pressure, display_ns=runner.log[-1]["at_ns"]+t*1000000,
                             holes=0, coarse=0, target=45, visible=45))
        assert runner.verify(rows) == []
        report = runner.recovery(rows, 0, rows[-1]["display_ns"])
        if runner.active:
            assert report["displayed_levels"] == list(range(5)) and report["restore_ms"] == 29.
            assert runner.verify(rows[:14])
        else:
            assert not report and len(runner.log) == 1
            assert runner.verify([dict(pressure=1)])
    print("[通过] 源点入锥复算、过载和恢复轨迹、固定质量无隐式降档")


if __name__ == "__main__":
    main()
