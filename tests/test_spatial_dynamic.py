# -*- coding: utf-8 -*-
"""验证压力输入的完整点数、采样节拍、最新快照、增量保序及可靠事件。"""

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

from tempfile import TemporaryDirectory
from time import perf_counter_ns

from InstructionX_UIKit.spatial import FrameMeta, RuntimePolicy
from tests.perf.spatial_inputs import Inputs
from tests.perf.spatial_stream import MS, Stream, dynamic_scene, scan_ring


def main():
    app = QApplication.instance() or QApplication([])
    v = SpatialView()
    v.set_runtime_policy(RuntimePolicy(mode="simulation", synchronized=True))
    meta = FrameMeta(source="simulation", session="test")
    blocks, _ = Inputs("S1", limit=120000).static()
    scene = dynamic_scene(meta, blocks, robot=True)
    assert sum(len(b.xyz) for b in scene.clouds) == 120000
    assert np.array_equal(np.concatenate([b.xyz for b in scene.clouds]), np.concatenate([b.xyz for b in blocks]))
    assert len(scene.entities) == 112
    v.set_scene(scene)
    scans = scan_ring()
    start = perf_counter_ns()+25*MS
    stream = Stream(v.open_inbox(), scene, scans, start, start+300*MS)
    v.event_received.connect(stream.receive)
    stream.start()
    stream.join(timeout=5)
    assert not stream.is_alive()
    v.drain_inbox()
    assert v.frame.stamp_ns == start+290*MS and v.frame.scan_stamp_ns == start+200*MS
    assert v.frame.scans[0] is scans[2] and len(v._parts) == 112
    assert not v.diagnostics()["rejected"] and v.frame.revision == v.scene.revision
    assert v.scene.clouds[0].revision == v.frame.revision
    assert len(v.scene.clouds[0].xyz) == 50000
    with TemporaryDirectory() as name:
        report = stream.summary(Path(name))
        assert not report["issues"] and report["inbox"]["superseded"] >= 29
        assert (report["poses"], report["scans"], report["deltas"], report["received"]) == (30, 3, 2, 1)
    v.close()
    v.deleteLater()
    QTest.qWait(5)
    print("[通过] 动态负载、姿态与扫描的独立时间、地图增量、关节和告警")


if __name__ == "__main__":
    main()
