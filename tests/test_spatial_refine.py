# -*- coding: utf-8 -*-
"""点云精查不得覆盖新的选择、越过分支，或清除恰好同名的部件。"""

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

from InstructionX_UIKit.spatial import BlockInfo, CloudBlock, Entity, SceneIndex, SpatialScene


def main():
    app = QApplication.instance() or QApplication([])
    v = SpatialView()
    v.resize(600, 400)
    v.show()
    v.set_scene(SpatialScene(entities=(Entity("base"), Entity("arm"))))
    v.set_camera("top")
    QTest.qWait(15)
    pos = v.camera.project((0., 0., 0.))
    region = ((-1., -1., 0.), (1., 1., 2.))
    index = SceneIndex((BlockInfo("base", region, 1, error=1),
                        BlockInfo("child", region, 1, parent="base"),
                        BlockInfo("other", region, 1)))
    requests = {}
    v.blocks_requested.connect(lambda batch: requests.update((r.info.block_id, r) for r in batch))

    def deliver(*ids):
        for key in ids:
            z = {"base": 0., "child": .5, "other": 1.}[key]
            block = CloudBlock.from_xyz(key, [[0., 0., z]])
            assert v.submit_cloud_blocks([(requests[key], block)]) == 1
        v._plan_pages()

    def start():
        v.set_scene_index(None)
        requests.clear()
        v.set_scene_index(index)
        deliver("base")
        v._click(pos, False)
        assert v._refine and v._hint == "partial"

    start()
    assert v.select_object("arm")
    deliver("child", "other")
    assert v.selection.snap == "object" and v.selection.object_id == "arm"
    assert v._refine is None and not v._hint
    start()
    assert v.select_object("base")
    v.set_scene_index(None)
    assert v.selection and v.selection.snap == "object" and v.selection.object_id == "base"
    assert not v._hint and not v._page_status
    start()
    v.clear_selection()
    deliver("child", "other")
    assert v.selection is None and not v._hint
    start()
    v.set_scene_index(None)
    assert not v._hint and v._text("partial") not in v.accessibleDescription()
    v.set_tool("measure")
    start()
    deliver("child", "other")
    assert v._anchor is None and v._hint == "precise"
    start()
    # 无关分支缺页不阻塞正确子块的精查。
    deliver("child")
    assert v._anchor and v._anchor.object_id == "child" and not v._anchor.approximate
    assert not v._refine and not v._hint
    v.set_tool("select")
    start()
    v.set_camera(v.camera.pan(1, 0))
    v._plan_pages()
    deliver("child", "other")
    assert not v._refine and not v._hint and v.selection.approximate
    v.close()
    v.deleteLater()
    QTest.qWait(5)
    print("[通过] 精查仅接收同一分支，切换选择、视口和索引后不串用结果")


if __name__ == "__main__":
    main()
