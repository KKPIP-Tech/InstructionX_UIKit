# -*- coding: utf-8 -*-
"""实时优先会显示负载等级，固定质量、热点和累计时长不受误报影响。"""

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

from unittest.mock import patch
from InstructionX_UIKit.spatial import BlockInfo, Camera, CloudBlock, RuntimePolicy, SceneIndex, SpatialScene


def main():
    app = QApplication.instance() or QApplication([])
    v = SpatialView()
    v.resize(600, 400)
    v.show()
    v.set_scene(SpatialScene())
    v.set_camera(Camera(600, 400).view(1))
    v.set_texts({"adjusted": "L-{level}"})
    QTest.qWait(10)
    bounds = ((-2., -2., 0.), (2., 2., 1.))
    index = SceneIndex((BlockInfo("base", bounds, 1, error=.3),
                        BlockInfo("raw", bounds, 1, parent="base")))
    req = []
    v.blocks_requested.connect(req.extend)
    v.set_scene_index(index)
    assert v.submit_cloud_blocks((r, CloudBlock.from_xyz(r.info.block_id, [[0., 0., .2]])) for r in req) == 2
    v._plan_pages()

    def stats():
        return v.diagnostics()["pages"]

    v.report_pressure(True)
    assert stats()["display"] == ("raw",) and stats()["pressure"] == 0
    assert "L-" not in v.accessibleDescription()
    with patch("InstructionX_UIKit.spatial.paging.monotonic_ns") as clock:
        clock.return_value = 1000
        v.set_runtime_policy(RuntimePolicy(quality="realtime"))
        for _ in range(6):
            v.report_pressure(True)
        v._plan_pages()
        assert stats()["pressure"] == 4 and stats()["display"] == ("base",)
        assert "L-4" in v.accessibleDescription()
        v.set_hotspots([(0., 0., .2)])
        v._plan_pages()
        assert stats()["display"] == ("raw",)
        v.set_hotspots([])
        clock.return_value = 1600
        assert stats()["degraded_ns"] == 600
        v.set_runtime_policy(RuntimePolicy(quality="fixed"))
        clock.return_value = 2700
        v._plan_pages()
        assert stats()["degraded_ns"] == 600 and stats()["pressure"] == 0
        assert "L-" not in v.accessibleDescription() and stats()["display"] == ("raw",)
        v.set_runtime_policy(RuntimePolicy(quality="realtime"))
        v.report_pressure(True)
        assert "L-1" in v.accessibleDescription()
        clock.return_value = 3000
        v.report_pressure(False)
        v.report_pressure(False)
        assert stats()["degraded_ns"] == 900 and stats()["pressure"] == 0
        assert "L-" not in v.accessibleDescription()
    v.set_scene_index(None)
    assert not stats()
    v.close()
    v.deleteLater()
    QTest.qWait(10)
    print("[通过] 实时优先等级、固定质量、热区保护、文案覆盖、读屏与跨策略累计时间")


if __name__ == "__main__":
    main()
