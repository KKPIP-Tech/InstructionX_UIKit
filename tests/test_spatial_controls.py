# -*- coding: utf-8 -*-
"""检查器在窄窗口内可展开，键盘可定位全部三类对象。"""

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

from InstructionX_UIKit import ThemeManager
from demo.pages import spatial_gallery, spatial_robot
from demo.pages.spatial_view import SpatialWorkbench
from test_spatial_data import fixtures
from test_spatial_demo import ready
from test_spatial_gallery import fixture as ply
from test_spatial_gallery_demo import until
from test_spatial_robot import fixture as robot


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        board = SpatialWorkbench(root=root)
        board.resize(390, 720)
        board.show()
        for width in (390, 320, 750, 930, 1120, 390):
            board.resize(width, 740)
            app.processEvents()
            assert board.width() == width and board.view.width() >= width - 48 - (270 if width >= 1024 else 0)
            assert board.panel.isVisible() == (width >= 1024)
            assert board.playrow.geometry().right() < width and board.footer.geometry().right() < width
            assert board.view.height() >= 220
        board.panel_btn.click()
        app.processEvents()
        assert board.panel.isVisible() and board.panel.y() >= board.view.y() + board.view.height()
        QTest.keyClick(board.panel_btn, Qt.Key_Escape)
        assert not board.panel.isVisible()
        board.resize(1140, 720)
        board.panel_btn.click()
        fixtures(root)
        robot(root/spatial_robot.FILE)
        ply(root/spatial_gallery.FILE)
        ply(root/"1234.ply")
        board.reload.click()
        ready(app, board)
        board.tabs.set_current(2)
        tree = board.objects.tree
        tree.setFocus()
        tree.setCurrentIndex(board.objects.model.index(0, 0))
        QTest.keyClick(tree, Qt.Key_Down)
        assert board.replay.station == 1 and not board.replay.playing
        assert not any(row.editable for row in board.objects.grid.entries())
        assert board.objects.grid.entries()[0].value == 2
        QTest.keyClick(tree, Qt.Key_Return)
        assert board.view.camera.camera == 2
        board.view.setFocus()
        for k in (2, 3, 1):
            QTest.keyClick(board.view, Qt.Key_0+k)
            assert board.replay.fault == k-1 and board.tabs.current() == 0
        zoom = board.view.camera.zoom
        board.closer.click()
        assert board.view.camera.zoom > zoom
        board.farther.click()
        assert np.isclose(board.view.camera.zoom, zoom)
        board.tabs.set_current(1)
        assert board.dataset.isVisible() and board.layers["ground"].isVisible()
        assert not board.layers["gaussian"].isVisible()
        board.clip.set_current(1)
        assert board.view.depth_range[0] == 0
        board.clip.set_current(2)
        assert board.view.depth_range[1] == 0
        board.assets.setCurrentIndex(1)
        until(app, lambda: board.robot is not None)
        assert board.tabs.current() == 2 and board.view.depth_range is None
        board.tabs.set_current(1)
        assert not board.dataset.isVisible() and board.layers["robot"].isVisible()
        board.layers["robot"].click()
        assert not board.view.layer_visible("robot")
        board.layers["robot"].click()
        assert board.view.layer_visible("robot")
        board.tabs.set_current(2)
        tree.setCurrentIndex(board.objects.model.index(0, 0))
        assert board.view.selection.object_id == "base"
        QTest.keyClick(tree, Qt.Key_Down)
        assert board.view.selection.object_id == "wheel" and board.objects.grid.entries()
        board.assets.setCurrentIndex(2)
        until(app, lambda: board.gallery is not None)
        assert board.layers["gaussian"].isVisible() and not board.tools.isVisible()
        assert not board.view.layer_visible("ground") and not board.dataset.isVisible()
        board.tabs.set_current(0)
        assert not board.faults.isVisible() and board.device.isVisible()
        assert "N" in board.metrics.text()
        board.tabs.set_current(2)
        assert not board.view.selection
        tree.setCurrentIndex(board.objects.model.index(1, 0))
        QTest.keyClick(tree, Qt.Key_Return)
        until(app, lambda: board.gallery is not None and board.art.currentIndex() == 1)
        board.close()
        board.deleteLater()
        QTest.qWait(20)
    print("[通过] 窄屏布局、面板与焦点、测站键盘定位、时效切换、缩放、部件与藏品选择")


if __name__ == "__main__":
    main()
