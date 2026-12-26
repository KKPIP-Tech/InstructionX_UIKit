# -*- coding: utf-8 -*-
"""工作台必须显示完整面板，仿真意图由测试宿主接收并且不冒充观测。"""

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
from time import monotonic_ns

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.spatial import FrameMeta, Pose, RuntimePolicy, SpatialFrame, SpatialScene
from tests.perf.spatial_host import Simulation, Workbench


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    host = Workbench(60)
    v = host.board.view
    host.board.resize(1720, 1240)
    host.board.show()
    QTest.qWait(100)
    host.step(5.4)
    assert all(host.panels().values()), host.panels()
    assert host.board.timeline.value() == 5400
    host.board.close()
    host.board.deleteLater()
    QTest.qWait(30)
    host.directory.cleanup()
    v = SpatialView()
    v.show()
    v.set_runtime_policy(RuntimePolicy(mode="simulation", synchronized=True))
    v.set_scene(SpatialScene())
    simulation = Simulation(v)
    assert v.set_frame(SpatialFrame(FrameMeta(), monotonic_ns(), 0, pose=Pose()))
    start = v.camera
    simulation.step(.1)
    assert v.pose == Pose() and v.pending_intent and v.camera != start
    simulation.step(.12)
    assert not v.pending_intent and len(simulation.seen) == 1
    for t in (.25, .4, .6, .8):
        simulation.step(t)
    with TemporaryDirectory() as directory:
        summary = simulation.report(Path(directory), 1)
        assert summary["acknowledged"] == 1 and not summary["issues"], summary
    v.close()
    v.deleteLater()
    QTest.qWait(40)
    print("[通过] 工作台必需面板、窗口内鼠标输入、收件、重复与独立观测")


if __name__ == "__main__":
    main()
