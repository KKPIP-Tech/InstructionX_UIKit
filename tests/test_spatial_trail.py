# -*- coding: utf-8 -*-
"""核对轨迹回绕、扩缩、同一采样修正、长时间连续段及逐像素等价。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace
from itertools import groupby

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import (
    Camera, FrameMeta, Pose, Route, RuntimePolicy, SceneDelta, SpatialFrame, SpatialScene,
)
from InstructionX_UIKit.spatial.realtime import _Trajectory


def reference(rows):
    for _, group in groupby(rows, key=lambda r: r[0]):
        points = [k[2] for k in group]
        if len(points) > 1:
            yield points


def compare(trail, rows):
    assert len(trail) == len(rows) <= len(trail.xyz) <= trail.limit
    assert tuple(trail) == tuple(rows)
    assert len(trail.breaks) < max(1, len(rows))
    for observed, expected in zip(trail.lines(), reference(rows), strict=True):
        assert observed.dtype == np.float64
        np.testing.assert_array_equal(observed, expected)


def rings():
    rng = np.random.default_rng(313)
    for limit in (2, 7, 255, 256, 257, 1023, 4096):
        trail = _Trajectory(limit)
        rows = []
        segment = 0
        for i in range(2*limit+13):
            segment += int(i % 37 in (0, 1, 2))
            row = (segment, 10**19+i, tuple(rng.normal(size=3)))
            rows.append(row)
            if len(rows) > limit:
                rows.pop(0)
            trail.append(row)
            if i < 8 or abs(i-limit) < 5 or i % 701 == 0:
                compare(trail, rows)
            if i % 13 == 0:
                row = (*row[:2], tuple(rng.random(3)))
                trail.append(row)
                rows[-1] = row
        compare(trail, rows)
        compare(_Trajectory(3, trail), rows[-3:])
        compare(_Trajectory(limit*2, trail), rows)
        trail.clear()
        compare(trail, [])
        for i in range(limit+1):
            trail.append((i, i, (1., 2., 3.)))
        assert not tuple(trail.lines())
        assert len(trail.breaks) == limit-1


def main():
    rings()
    app = QApplication.instance() or QApplication([])
    v = SpatialView()
    v.setWindowFlags(v.windowFlags() | Qt.WindowDoesNotAcceptFocus | Qt.WindowStaysOnBottomHint
                     | Qt.WindowTransparentForInput)
    v.setAttribute(Qt.WA_ShowWithoutActivating)
    v.resize(700, 410)
    v.show()
    v.set_scene(SpatialScene())
    v.set_runtime_policy(RuntimePolicy(mode="simulation", history=259, show_status=False))
    v.set_layer_visible("pose", False)
    v.set_camera(Camera(v.width(), v.height()).view(1))
    meta = FrameMeta()
    for n in range(1050):
        if n == 904:
            assert v.apply_delta(SceneDelta(0, 1, n, loop_closure=True))
        frame = SpatialFrame(meta, n, v.scene.revision, pose=Pose((n*.01-9., np.sin(n*.04), .08*n)))
        assert v.set_frame(frame)
    assert len(v.trajectory()) == 259
    # 同一原始采样时间的坐标校正替换最后一个点，不重复计数。
    correction = Pose((2., 0., 0.))
    assert v.set_frame(replace(frame, stamp_ns=1050, pose_stamp_ns=1049, pose=correction))
    rows = v.trajectory()
    assert len(rows) == 259 and rows[-1][2] == correction.translation
    routes = tuple(Route(str(i), group) for i, group in enumerate(reference(rows)))
    assert len(routes) == 2 and sum(len(r.xyz) for r in routes) == len(rows)
    QTest.qWait(60)
    original = v.grab().toImage()
    assert not original.isNull()
    v.set_runtime_policy(replace(v.runtime_policy, history=5))
    assert v.trajectory() == rows[-5:]
    v.set_runtime_policy(replace(v.runtime_policy, history=512))
    assert v.trajectory() == rows[-5:]
    v.reset_stream()
    assert not v.trajectory()
    v.set_scene(SpatialScene(revision=1))
    QTest.qWait(60)
    assert original != v.grab().toImage()
    assert v.set_frame(SpatialFrame(meta, 1050, 1, routes=routes))
    QTest.qWait(60)
    assert original == v.grab().toImage()
    if "--desktop" in sys.argv:
        assert v.backend == "rhi"
    v.close()
    v.deleteLater()
    QTest.qWait(20)
    print("[通过] 轨迹逐行、分段、回绕、同源校正和全量路径像素一致")


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
