# -*- coding: utf-8 -*-
"""本地空间分块索引与校验缓存。构造文件只写入临时文件夹。"""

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
from time import monotonic, sleep

from concurrent.futures import Future

from demo.pages.spatial_pages import PageReader, build
from InstructionX_UIKit.spatial import Camera, SpatialScene
from demo.pages.spatial_data import DATA, sources
from demo.pages.spatial_view import SpatialWorkbench
from test_spatial_data import fixtures


class Events:
    def __init__(self):
        self.count = 0

    def submit(self, fn, info):
        self.count += 1
        future = Future()
        future.set_result(fn(info))
        return future


def moving(seq):
    view = SpatialView()
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.resize(800, 540)
    view.show()
    view.set_scene(SpatialScene())
    view.set_camera(Camera(800, 540).fitted(*seq.index.bounds(())))
    events = Events()
    pages = PageReader(view, events)
    pages.sequence = seq
    view.set_scene_index(seq.index)
    count = events.count
    assert count and pages.pending
    for _ in range(20):
        view.set_camera(view.camera.orbit(1., .5))
        pages._drain()
        view._plan_pages()
    assert events.count == count and len(pages.pending) == count
    pages._drain()
    QTest.qWait(75)
    stats = view.diagnostics()["pages"]
    assert stats["visible"] == 4 and not stats["late"] and not stats["failures"], stats
    assert not pages.pending and not pages._released
    view.set_scene_index(None)
    view.set_scene_index(seq.index)
    assert events.count == 2*count
    pages.clear()
    assert not pages.pending and not pages._released and not pages.timer.isActive()
    view.close()
    view.deleteLater()
    QTest.qWait(10)


def main():
    app = QApplication.instance() or QApplication([])
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = fixtures(root)
        with np.testing.assert_raises(InterruptedError):
            build(path, cancelled=lambda: True)
        progress = []
        seq = build(path, cancelled=lambda: False, progress=lambda n, total: progress.append((n, total)))
        assert seq.count == 4 and not seq.clouds and progress == [(1, 2), (2, 2)]
        assert all(seq.read(b).block_id == b.block_id for b in seq.index.blocks)
        moving(seq)
        progress.clear()
        old = build(path, cancelled=lambda: False, progress=lambda *x: progress.append(x))
        assert not progress and old.index.blocks == seq.index.blocks
        board = SpatialWorkbench(root=root)
        board.resize(1160, 600)
        board.resolution.set_current(2)
        board.show()
        end = monotonic()+12
        while monotonic() < end and board.view.diagnostics()["pages"].get("visible") != 4:
            sleep(.015)
            app.processEvents()
        assert board.view.diagnostics()["pages"]["visible"] == 4, board.view.diagnostics()
        board.replay.seek(2.)
        board.hide()
        assert not board.pages.timer.isActive()
        board.deleteLater()
        QTest.qWait(10)
        key = seq.index.blocks[0]
        (seq.folder/(key.digest+".npz")).write_bytes(bytes(key.compressed_bytes))
        with np.testing.assert_raises(ValueError):
            seq.read(key)
    print("[通过] 临时站点、异步分页、缓存复用、取消与损坏检测")
    for path in sources(Path(os.getenv("UIKIT_SPATIAL_DATA", DATA))):
        seq = build(path, cancelled=lambda: False)
        assert len(seq.index.roots) == len(seq.scans)
        assert seq.count > 0
        total = sum(len(seq.read(b).xyz) for b in seq.index.blocks if b.parent is not None)
        assert total == seq.count
        print(f"[通过] 本地 {total:,} 个原始点，{len(seq.index.blocks)} 个文件逐页复核")


if __name__ == "__main__":
    main()
