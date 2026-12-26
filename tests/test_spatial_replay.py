# -*- coding: utf-8 -*-
"""时间线步进与故障演示必须由 Demo 驱动，图层与容量数字彼此独立。"""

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
from time import sleep, monotonic
from test_spatial_data import fixtures
from test_spatial_demo import ready
from demo.pages.spatial_view import SpatialWorkbench


def main():
    app = QApplication.instance() or QApplication([])
    with TemporaryDirectory() as folder:
        root = Path(folder)
        fixtures(root)
        board = SpatialWorkbench(root=root)
        board.resize(1100, 640)
        board.show()
        ready(app, board)
        replay = board.replay
        assert replay.playing
        board.play.click()
        assert not replay.playing
        board.next.click()
        assert replay.station == 1 and board.view.pose.translation[0] == 2
        board.prev.click()
        assert replay.station == 0 and board.view.pose.translation[0] == 0
        before = board.view.frame.epoch
        board.timeline.setValue(16000)
        assert board.view.frame.epoch > before
        assert board.view.pose.translation[0] == 1.
        board.layers["scan"].setChecked(True)
        deadline = monotonic()+5
        while not board.view.frame.scans and monotonic() < deadline:
            sleep(.01)
            app.processEvents()
        assert board.view.frame.scans
        board.layers["scan"].setChecked(False)
        assert board.view.source_states()["scan"].quality == "missing"
        assert not board.view._status_key() and not board.view._status_details()
        board.layers["scan"].setChecked(True)
        assert board.view.frame.scans and board.view.source_states()["scan"].current
        board.tabs.set_current(0)
        board.faults.set_current(1)
        assert not board.view.source_states()["pose"].current
        assert not board.view.source_states()["scan"].current
        board.faults.set_current(2)
        replay.seconds += .5
        replay._emit()
        assert board.view.source_states()["pose"].age_ns >= 500_000_000
        board.faults.set_current(0)
        assert board.view.source_states()["pose"].current
        count = board.view.diagnostics()["points"]
        board.sizes.set_current(2)
        assert "11,800" in board.capacity.text() and board.view.diagnostics()["points"] == count
        board.play.click()
        board.hide()
        assert not replay.timer.isActive()
        board.deleteLater()
        QTest.qWait(20)
    print("[通过] 回放、步进、扫描、断流、积压及容量估算隔离")


if __name__ == "__main__":
    main()
