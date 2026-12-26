# -*- coding: utf-8 -*-
"""核对高级组件归属、空态、后台读取与复制示例。"""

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

from demo.manual.catalog import topics
from demo.manual.reference import import_line
from demo.manual.examples import lessons
from demo.pages.spatial_data import DATA, sources
from demo.pages.spatial_view import SpatialWorkbench
from test_spatial_data import fixtures


def ready(app, board):
    deadline = monotonic() + 90
    while board._job is not None and monotonic() < deadline:
        app.processEvents()
        sleep(.01)
    assert board.sequence is not None, board.status.text()
    assert board.view.diagnostics()["points"] == board.sequence.count
    assert not board.view.grab().isNull()


def main():
    app = QApplication.instance() or QApplication([])
    topic = topics()["spatial_view"]
    assert (topic.title, topic.name, topic.group, topic.wide) == ("空间视图（EXP）", "SpatialView", "advanced", True)
    assert import_line(topic.key, "SpatialView") == "from InstructionX_UIKit.components import SpatialView"
    assert import_line(topic.key, "CloudBlock") == "from InstructionX_UIKit.spatial import CloudBlock"
    example = lessons()[topic.key].build()
    assert isinstance(example, SpatialView)
    example.deleteLater()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        board = SpatialWorkbench(root=root)
        board.resize(1050, 600)
        board.show()
        app.processEvents()
        assert not board.view.scene.clouds and board.download.isVisible()
        assert "data/spatial/" in board.status.text()
        fixtures(root)
        board.reload.click()
        ready(app, board)
        board.resolution.set_current(1)
        ready(app, board)
        assert board.sequence.count == 4
        board.angles.set_current(1)
        assert board.view.camera.camera == 1
        board.tools.set_current(2)
        assert board.view._tool == "ground"
        board.panel_btn.click()
        assert board.panel.isHidden()
        board.hide()
        board.deleteLater()
        QTest.qWait(10)
    root = Path(os.getenv("UIKIT_SPATIAL_DATA", DATA))
    if sources(root):
        board = SpatialWorkbench(root=root)
        board.resize(1080, 600)
        board.show()
        ready(app, board)
        print(f"[通过] 实际加载 {board.sequence.count:,} 点并读取最终图像")
        board.hide()
        board.deleteLater()
        QTest.qWait(10)
    print("[通过] 高级组件、实验标记、空态、离线加载与手册导入")


if __name__ == "__main__":
    main()
