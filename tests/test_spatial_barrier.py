# -*- coding: utf-8 -*-
"""失同步时的分页隔离、重置回调和时钟回退测试。"""
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace
from time import sleep

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import (
    BlockInfo, CloudBlock, FrameMeta, PagingPolicy, Pose, SceneDelta, SceneIndex,
    SpatialEvent, SpatialFrame, SpatialScene,
)


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView(backend="raster")
    view.resize(420, 240)
    view.show()
    app.processEvents()
    scene = SpatialScene(FrameMeta(source="local", session="session"), revision=2)
    index = SceneIndex(tuple(BlockInfo(i, ((-1., 0., 0.), (1., 0., 1.)), 1) for i in ("a", "b")))
    requests, cancelled, failed, resync = [], [], [], []
    view.blocks_requested.connect(requests.extend)
    view.blocks_cancelled.connect(cancelled.extend)
    view.block_failed.connect(lambda key, reason: failed.append((key, reason)))
    view.resync_requested.connect(resync.append)

    def deliver(request):
        cloud = CloudBlock.from_xyz(request.info.block_id, [(0., 0., 0.)])
        return view.submit_cloud_blocks(((request, cloud),))

    for cause in ("delta", "clock", "overflow"):
        view.reset_stream()
        requests.clear()
        cancelled.clear()
        view.set_scene(scene)
        view.set_scene_index(index)
        old = tuple(requests)
        assert len(old) == 2 and not failed
        # 取消时同步返回也不允许越过屏障。
        late = []
        connection = view.blocks_cancelled.connect(lambda items: late.extend(deliver(q) for q in items))
        if cause == "delta":
            assert not view.apply_delta(SceneDelta(9, 10, 10, scene.meta))
        elif cause == "clock":
            assert view.set_frame(SpatialFrame(scene.meta, 10, 2, pose=Pose()), now_ns=20)
            view.refresh_sources(19)
        else:
            box = view.open_inbox(capacity=1)
            event = SpatialEvent(*scene.scope[:3], 1, "alert")
            assert box.publish(event) and not box.publish(replace(event, sequence=2))
            view.drain_inbox()
            assert box.status()["closed"]
        view.blocks_cancelled.disconnect(connection)
        assert view.diagnostics()["resync"] and resync
        assert not deliver(old[0]) and not view.fail_block(old[1], "late"), cause
        assert tuple(cancelled) == old and late == [0, 0] and not failed
        QTest.qWait(5)
        assert len(requests) == 2 and not view.diagnostics()["pages"]["pending"]
        view.set_scene(scene)
        QTest.qWait(20)
        assert len(requests) == 4 and not view.diagnostics()["resync"]
        assert not deliver(old[0]) and deliver(requests[2]) == deliver(requests[3]) == 1
        QTest.qWait(10)
        assert view.diagnostics()["pages"]["ready"] == 2
    assert len(resync) == 3
    view.reset_stream()
    view.set_scene(scene)
    requests.clear()
    view.set_scene_index(index, policy=PagingPolicy(request_ns=5_000_000))
    assert len(requests) == 2
    # 已过时的相机请求即使超时也只应撤销，不能挡住同一块在新视角的请求。
    sleep(.012)
    view.set_camera(view.camera.pan(1., 0.))
    view._plan_pages()
    assert len(requests) == 4 and not failed and not view._faults
    assert view.diagnostics()["pages"]["pending"] == 2
    # 首个超时回调直接重置会话，下一项旧失败不能写入新会话。
    connection = view.block_failed.connect(lambda *_: view.reset_stream())
    sleep(.012)
    view._plan_pages()
    view.block_failed.disconnect(connection)
    assert len(failed) == 1 and failed[0][1] == "timeout" and not view.scene_index
    assert not view._faults and not view._wanted and not view._page_timer.isActive()
    view.close()
    view.deleteLater()
    app.processEvents()
    print("[通过] 地图断代、时钟回退和可靠通道溢出均取消旧分页，超时回调重置不串用")


if __name__ == "__main__":
    main()
