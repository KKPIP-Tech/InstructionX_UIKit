# -*- coding: utf-8 -*-
"""缺少真实外观文件时仍核对完整单件、轮播和按视角读取流程。"""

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

from demo.pages.spatial_view import SpatialWorkbench
from demo.pages.spatial_gallery import FILE, sources
from demo.pages.spatial_data import DATA
from test_spatial_gallery import fixture


def until(app, check):
    limit = monotonic()+30
    while monotonic() < limit and not check():
        sleep(.01)
        app.processEvents()
    assert check()


def main():
    app = QApplication.instance() or QApplication([])
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        board = SpatialWorkbench(root=root)
        board.resize(1100, 660)
        board.show()
        board.assets.setCurrentIndex(2)
        app.processEvents()
        assert board.artrow.isVisible() and not board.turn.isEnabled() and board.gallery is None
        fixture(root / FILE)
        fixture(root / "100.ply")
        board.reload.click()
        until(app, lambda: board.gallery is not None)
        board.alpha.setValue(49)
        assert board.view.gaussian_policy.opacity == .49
        old = board.view.camera
        board.turn.click()
        until(app, lambda: board.view.camera != old)
        assert board._turn.isActive()
        board.hide()
        assert not board._turn.isActive()
        board.show()
        board.view.set_camera(board.view.camera.orbit(10, 0))
        assert not board._turning
        board.gallery_mode.set_current(1)
        until(app, lambda: board.view.diagnostics()["pages"].get("visible") == 64)
        assert not board.turn.isEnabled() and not board.playrow.isVisible()
        board.art.setCurrentIndex(1)
        assert board.view.camera.target == (-1.7, 0., 0.)
        board.fit.click()
        assert board.view.camera.target != (-1.7, 0., 0.)
        board.art.activated.emit(1)
        assert board.view.camera.target == (-1.7, 0., 0.)
        board.fit.click()
        board.objects.tree.activated.emit(board.objects.model.index(1, 0))
        assert board.view.camera.target == (-1.7, 0., 0.)
        board.fit.click()
        until(app, lambda: "2 / 2" in board.stats.text())
        board.layers["gaussian"].setChecked(False)
        until(app, lambda: "0 / 2" in board.stats.text())
        board.layers["gaussian"].setChecked(True)
        until(app, lambda: "2 / 2" in board.stats.text())
        board.assets.setCurrentIndex(0)
        assert not board.view.scene.gaussians and not board.pages.pending
        board.close()
        board.deleteLater()
        QTest.qWait(10)
    root = Path(os.getenv("UIKIT_SPATIAL_DATA", DATA))
    if "--desktop" in sys.argv and sources(root):
        board = SpatialWorkbench(root=root)
        board.resize(1080, 600)
        board.show()
        board.assets.setCurrentIndex(2)
        until(app, lambda: board.gallery is not None)
        board.view.grab()
        assert board.view.backend == "rhi"
        assert board.view.diagnostics()["gaussians"]["V"] > 0
        if len(board.artworks) > 1:
            board.gallery_mode.set_current(1)
            until(app, lambda: (p := board.view.diagnostics()["pages"]) and
                  p["visible"] and not p["pending"] and not p["holes"] and not p["failures"])
            board.view.grab()
            stats = board.view.diagnostics()["gaussians"]
            assert stats["R"] > 32768 and stats["V"] > 0 and not stats["overflow"]
            print(f"[通过] 本地展墙 {stats['N']:,} 个源高斯，{stats['V']:,} 个参与合成")
        board.close()
        board.deleteLater()
        QTest.qWait(30)
    print("[通过] 空态、单件旋转、分页展墙、转场与暂停")


if __name__ == "__main__":
    main()
