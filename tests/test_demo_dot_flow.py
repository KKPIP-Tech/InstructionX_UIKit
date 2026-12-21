# -*- coding: utf-8 -*-
"""点阵 Demo 的计时、暂停、两种终态及重播。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget, QLabel, QPushButton
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from demo.main_window import MainWindow
from demo.pages.dot_flow import _DURATIONS, _Preview


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.resize(1080, 720)
    window.show()
    window.navigate("dot_flow")
    page = window._page_cache["dot_flow"]
    stage = page.findChild(_Preview)
    flow = stage.flow
    wait_for_scene(lambda: flow.isVisible() and stage._timer.isActive(), "点阵任务启动")
    assert flow.status() == "running" and not page.horizontalScrollBar().maximum()
    stage.pause_button.click()
    pos = flow.elapsed()
    QTest.qWait(120)
    assert flow.elapsed() == pos and not stage._timer.isActive()
    window.navigate("tokens")
    assert not flow._frame_timer.isActive()
    window.navigate("dot_flow")
    assert flow.is_paused() and flow.elapsed() == pos
    stage.pause_button.click()
    wait_for_scene(lambda: flow.elapsed() != pos, "恢复模拟任务")
    window.navigate("tokens")
    assert not stage._timer.isActive() and not flow._frame_timer.isActive()
    window.navigate("dot_flow")
    stage.failed.setChecked(True)
    stage.restart()
    assert flow.current_step() == 0
    stage._seconds = sum(_DURATIONS[:3]) + 3.2
    stage._tick()
    assert flow.status() == "failed" and flow.current_step() == 3
    assert not stage._timer.isActive() and not stage.pause_button.isEnabled()
    stage.failed.setChecked(False)
    stage.restart()
    stage._seconds = sum(_DURATIONS) + 0.1
    stage._tick()
    assert flow.status() == "done" and flow.step_durations() == _DURATIONS
    assert not stage._timer.isActive() and not stage.pause_button.isEnabled()
    stage.restart()
    window.showMinimized()
    wait_for_scene(lambda: not stage._active, "最小化")
    assert not stage._timer.isActive() and not flow._frame_timer.isActive()
    window.showNormal()
    wait_for_scene(lambda: stage._timer.isActive(), "恢复窗口")
    print("[通过] 点阵示例的模拟故障、重试、暂停、完成和最小化")
    delete(window)
    theme.toggle()
    app.processEvents()


if __name__ == "__main__":
    with checked_callbacks():
        main()
