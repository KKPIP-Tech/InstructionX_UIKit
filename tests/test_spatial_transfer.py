# -*- coding: utf-8 -*-
"""以小于一条属性的预算交错提交点云与高斯。可传 --desktop 验证真实资源。"""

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

from InstructionX_UIKit.spatial import BlockInfo, Camera, CloudBlock, PagingPolicy, SceneIndex, SpatialScene
from test_spatial_paging import until
from test_spatial_splat import atom


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.resize(360, 220)
    view.show()
    view.set_scene(SpatialScene())
    view.set_camera(replace(Camera(360, 220).view(1), target=(0., 0., 0.), span=(2., 2.)))
    requests, transfers = [], []
    view.blocks_requested.connect(requests.extend)
    view.frame_submitted.connect(lambda _: transfers.append(view.diagnostics()["page_upload_bytes"]))
    blocks = [atom("a", .1, (1., 0., 0.)), atom("b", .15, (0., 1., 0.)),
              CloudBlock.from_xyz("c", np.array([[.5, .7, .1], [.45, .74, .12]]))]
    entries = tuple(BlockInfo(b.block_id, b.bounds, 1 if i<2 else 2, kind="gaussian" if i<2 else "cloud")
                    for i, b in enumerate(blocks))
    view.set_scene_index(SceneIndex(entries), policy=PagingPolicy(upload_bytes=28))
    assert len(requests) == 3
    for request in requests:
        block = next(b for b in blocks if b.block_id == request.info.block_id)
        send = view.submit_cloud_blocks if request.info.kind == "cloud" else view.submit_gaussian_blocks
        assert send(((request, block),)) == 1
    assert view.diagnostics()["pages"]["ready"] == 0
    until(lambda: view.diagnostics()["pages"]["visible"] == 4, view)
    QTest.qWait(80)
    view.grab()
    d = view.diagnostics()
    assert d["gaussians"]["V"] == 2 and d["gaussians"]["contributions"] > 0
    if "--desktop" in sys.argv:
        assert view.backend == "rhi" and d["capabilities"]["adapter"]
        assert max(transfers) == 28 and sum(transfers) == 136, transfers
        assert d["gaussians"]["uploaded_bytes"] == 112 and d["uploaded_bytes"] == 24
        print("[通过] 真实设备", d["capabilities"]["adapter"], "逐次上传", [n for n in transfers if n])
    view.resize(431, 280)
    view.set_layer_visible("gaussian", False)
    QTest.qWait(40)
    view.set_layer_visible("gaussian", True)
    until(lambda: view.diagnostics()["pages"]["visible"] == 4, view)
    view.grab()
    final = view.diagnostics()
    if "--desktop" in sys.argv:
        assert final["gaussians"]["uploaded_bytes"] == 112 and final["uploaded_bytes"] == 24
        assert sum(transfers) == 136
    view.rebuild_surface()
    until(lambda: view.diagnostics()["pages"]["visible"] == 4, view)
    view.grab()
    assert not view.diagnostics()["pages"]["holes"]
    view.close()
    view.deleteLater()
    QTest.qWait(20)
    print("[通过] 点云与高斯共享分帧预算、缩放、图层显隐与设备重建")


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
