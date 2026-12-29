# -*- coding: utf-8 -*-
"""检查冻结位姿、撤下扫描、同一帧身份、设备代和提交记录的生命周期。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import numpy as np

from InstructionX_UIKit.components import SpatialView

from dataclasses import replace

from InstructionX_UIKit.spatial import FrameMeta, SpatialFrame, SpatialScene, Pose, CloudBlock, RuntimePolicy


def main():
    desktop = "--desktop" in sys.argv
    app = QApplication.instance() or QApplication([])
    view = SpatialView(backend="rhi" if desktop else "raster")
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.resize(580, 300)
    view.set_runtime_policy(RuntimePolicy(mode="simulation", synchronized=True, pose_age_ns=30, scan_age_ns=30))
    meta = FrameMeta(source="simulation", session="test", sequence=2)
    view.set_scene(SpatialScene(meta, revision=2))
    block = CloudBlock.from_xyz("laser", [[0, 0, 1]], layer="scan")
    frame = SpatialFrame(meta, 13, 2, pose=Pose(), pose_stamp_ns=10, scan_stamp_ns=5, scans=(block,))
    assert view.set_frame(frame, now_ns=15)
    records = []
    view.frame_submitted.connect(lambda pair: records.append((pair, view.diagnostics()["last_submission"])))
    view.show()
    QTest.qWait(120)
    if desktop:
        assert view.backend == "rhi" and records, view.diagnostics()
        pair, record = records[-1]
        assert record["scope"] == frame.scope and record["sequence"] == 2
        assert record["revision"] == 2 and record["version"] == pair[0]
        assert record["camera_revision"] == view.diagnostics()["camera_revision"]
        assert record["start_ns"] <= record["recorded_ns"] <= record["submitted_ns"] == pair[1]
        assert record["physical"] == (view.size()*view.devicePixelRatioF()).toTuple()
        assert record["pose_ns"] == 10 and record["scan_ns"] == 5
        assert record["last_completed_gpu_ms"] is None or record["last_completed_gpu_ms"] > 0
        record.clear()
        assert view.diagnostics()["last_submission"]["pose_ns"] == 10
    else:
        assert view.diagnostics()["last_submission"] is None and not records
    stale = replace(frame, meta=replace(meta, sequence=3), stamp_ns=30, pose=Pose((1, 0, 0)),
                    pose_stamp_ns=25, scan_stamp_ns=19)
    assert view.set_frame(stale, now_ns=90)
    QTest.qWait(100)
    assert view.pose == frame.pose and not view._draw_clouds()
    if desktop:
        record = records[-1][1]
        assert record["pose_ns"] == 10 and record["dynamic_ns"] == 30 and record["pose_quality"] == "stale"
        assert record["scan_ns"] is None and record["scan_quality"] == "stale"
        before = record["generation"]
        view.rebuild_surface()
        QTest.qWait(120)
        assert view.diagnostics()["last_submission"]["generation"] > before
    view.reset_stream()
    assert view.diagnostics()["last_submission"] is None
    view.close()
    view.deleteLater()
    QTest.qWait(30)
    print("[通过] 位姿冻结、失效扫描、采样时刻和设备代隔离", "真实 QRhi" if desktop else "离屏")


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
