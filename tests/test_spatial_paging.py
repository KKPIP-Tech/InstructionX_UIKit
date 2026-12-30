# -*- coding: utf-8 -*-
"""覆盖分批上传、异步取消、重试、精度提升及跨区逐出。可传 --desktop 核对实际 QRhi 表面。"""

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
from time import monotonic

from InstructionX_UIKit.spatial import BlockInfo, CloudBlock, PagingPolicy, SceneIndex, SpatialScene
from test_spatial_index import example


def until(check, view):
    deadline = monotonic()+4.
    while not check() and monotonic() < deadline:
        QTest.qWait(12)
    assert check(), view.diagnostics()


def page(request, offset=0):
    b = request.info
    a = np.linspace(*b.bounds, b.count, dtype=float)
    return request, CloudBlock.from_xyz(b.block_id, a, revision=b.revision, source_offset=offset)


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.resize(600, 400)
    view.show()
    view.set_scene(SpatialScene())
    QTest.qWait(40)
    view.set_camera("top")
    req, cancelled, errors, uploads = [], [], [], []
    view.blocks_requested.connect(req.extend)
    view.blocks_cancelled.connect(cancelled.extend)
    view.block_failed.connect(lambda *args: errors.append(args))
    view.frame_submitted.connect(lambda _: uploads.append(view.diagnostics()["page_upload_bytes"]))
    index = example()
    view.set_scene_index(index, policy=PagingPolicy(max_pending=2, upload_bytes=56))
    assert len(req) == 2
    first, second = req
    assert view.submit_cloud_blocks((page(first),)) == 1
    stats = lambda: view.diagnostics()["pages"]
    until(lambda: stats()["display"] == ("root",) and len(req) == 3, view)
    start = view.camera.project((-2, -2, 0))
    result = view.pick(*start)
    assert result.approximate and result.object_id == "root"
    view.set_tool("measure")
    view._click(start, False)
    assert not view.measurement and view._anchor is None
    assert view.submit_cloud_blocks((page(second, 50),)) == 1
    until(lambda: stats()["ready"] == 2, view)
    assert stats()["display"] == ("root",) and not stats()["holes"]
    assert view.submit_cloud_blocks((page(req[-1]),)) == 1
    until(lambda: stats()["display"] == ("a", "b"), view)
    assert view._anchor is not None and view._anchor.source_id == 50 and not view._anchor.approximate
    assert view.pick(*start).layer == "cloud" and not view.pick(*start).approximate
    assert stats()["visible"] == 8 and stats()["resident"] == 10
    if "--desktop" in sys.argv:
        assert view.backend == "rhi" and max(uploads) == 48 and sum(uploads) == 120, uploads
        assert view.diagnostics()["uploaded_bytes"] == 120
        before = view.diagnostics()["uploaded_bytes"]
        view.set_camera(view.camera.pan(1., 2.))
        QTest.qWait(100)
        assert view.diagnostics()["uploaded_bytes"] == before
    view.rebuild_surface()
    until(lambda: stats()["ready"] == 3, view)
    view.set_layer_visible("cloud", False)
    assert view.pick(*start) is None
    view.set_layer_visible("cloud", True)
    view.set_scene_index(None)
    req.clear()
    view.set_scene_index(index, policy=PagingPolicy())
    old = req[-1]
    view.set_camera(view.camera.pan(-1, -2))
    assert not view.submit_cloud_blocks((page(old),))
    until(lambda: old in cancelled and len(req) >= 6, view)
    assert view.fail_block(next(r for r in req[3:] if r.info.block_id == "b"), "test")
    assert errors[-1] == ("b", "test")
    view.retry_blocks()
    until(lambda: len(req) == 7, view)
    assert not view.submit_cloud_blocks(((req[-1], page(first)[1]),))
    assert errors[-1] == ("b", "metadata")
    view.set_scene_index(index, policy=PagingPolicy(resident_bytes=100, dynamic_reserve=16))
    assert stats()["exhausted"] and stats()["pending"] == 1
    waiting = req[-1]
    view.hide()
    assert waiting in cancelled and not view.submit_cloud_blocks((page(waiting),))
    view.show()
    until(lambda: stats()["pending"] == 1, view)
    view.set_scene_index(None)
    view.set_tool("select")
    req.clear()
    pages = SceneIndex(tuple(BlockInfo(str(i), ((i*100, -3, 0), (i*100+6, 3, 1)), 16)
                             for i in range(3)))
    view.set_scene_index(pages, policy=PagingPolicy(resident_bytes=512, dynamic_reserve=64))
    assert view.submit_cloud_blocks((page(req[-1]),)) == 1
    until(lambda: stats()["visible"] == 16, view)
    view.set_camera(replace(view.camera, target=(101., 0., 0.)))
    until(lambda: len(req) == 2, view)
    assert stats()["evictions"] == 1 and stats()["resident"] == 0
    assert view.submit_cloud_blocks((page(req[-1]),)) == 1
    until(lambda: stats()["display"] == ("1",), view)
    assert stats()["peak_bytes"] <= 448
    view.reset_stream()
    assert not stats() and not view.scene_index
    view.close()
    view.deleteLater()
    QTest.qWait(20)
    print("[通过] 父层原子替换、精查、版本隔离、限额、迟到取消、重试和逐出")


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
