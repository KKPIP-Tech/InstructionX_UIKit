# -*- coding: utf-8 -*-
"""点阵步骤、任务时钟分离、异常输入及完成和失败动效。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from InstructionX_UIKit.components.dot_flow import DotFlow, DotFlowStep


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    w = DotFlow()
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.resize(656, 252)
    w.show()
    wait_for_scene(lambda: w._active and not w._frame_timer.isActive(), "空态时钟停止")
    assert not w.steps() and w.current_step() == -1 and w.status() == "idle"
    assert not w._frame_timer.isActive()
    assert w.log() == ("", "")
    records = [DotFlowStep("首步", "flash"), {"title": "第二步", "icon": "folder"},
               "第三步", DotFlowStep("第四步", "check", "success")]
    w.set_steps(records)
    positions, states, progress = [], [], []
    w.step_changed.connect(positions.append)
    w.status_changed.connect(states.append)
    w.progress_changed.connect(progress.append)
    for bad in ([""], [None], ["A", {"title": "B", "color": "未知"}], "单个字符串"):
        try:
            w.set_steps(bad)
        except (ValueError, TypeError):
            pass
        else:
            raise AssertionError(bad)
    assert len(w.steps()) == 4
    w.set_step(0, progress=0.25, elapsed=2.5, timestamp="09:01", message="准备资料")
    assert w.log() == ("09:01", "准备资料")
    assert w.elapsed() == 2.5 and w.progress() == 0.25
    for bad in (True, -1, 1.01, float("inf"), float("nan")):
        try:
            w.set_progress(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)
    assert w.progress() == 0.25 and progress == [0.25]
    QTest.qWait(80)
    first = w.grab().toImage()
    QTest.qWait(100)
    assert w.grab().toImage() != first
    assert w.elapsed() == 2.5 and w.progress() == 0.25
    w.set_paused(True)
    wait_for_scene(lambda: not w._frame_timer.isActive(), "点阵暂停")
    before = w.grab().toImage()
    QTest.qWait(90)
    assert w.grab().toImage() == before and w.is_paused()
    w.set_paused(False)
    wait_for_scene(lambda: w._frame_timer.isActive(), "点阵恢复")
    w.hide()
    phase = w._wave
    QTest.qWait(90)
    assert w._wave == phase and not w._frame_timer.isActive()
    w.show()
    wait_for_scene(lambda: w._wave > phase, "恢复最新进度")
    w.set_progress(1, elapsed=3)
    assert w.current_step() == 0 and w.status() == "running"
    w.advance(message="开始处理", timestamp="09:02")
    w.advance(elapsed=4)
    w.advance(elapsed=2)
    assert positions == [0, 1, 2, 3] and w.step_durations() == (3, 4, 2, None)
    w.set_progress(0.61, elapsed=4.3)
    w.fail("处理中断", timestamp="09:06")
    wait_for_scene(lambda: not w._frame_timer.isActive(), "失败动效休眠")
    assert w.status() == "failed" and w.progress() == 0.61 and "失败" in w.accessibleName()
    assert w.log() == ("09:06", "处理中断")
    stopped = w.grab().toImage()
    QTest.qWait(70)
    assert stopped == w.grab().toImage()
    theme.toggle()
    assert stopped != w.grab().toImage()
    print("[通过] 步骤校验、动画与业务时间分离、显隐暂停和故障静止")

    w.set_step(3)
    w.advance(elapsed=5.5, message="已完成")
    wait_for_scene(lambda: not w._frame_timer.isActive(), "步骤摘要显示")
    assert w.progress() == 1 and w.elapsed() == 14.5
    assert w.status() == "done" and w.step_durations() == (3, 4, 2, 5.5)
    assert states == ["running", "failed", "running", "done"]
    w.resize(210, w.sizeHint().height())
    w.grab()
    w.reset()
    w.set_reduced_motion(True)
    w.set_step(2, progress=0.4, elapsed=7)
    w.set_log("只展示当前日志")
    wait_for_scene(lambda: not w._frame_timer.isActive(), "减少动效")
    assert w._fill.value == 0.4 and w.log() == ("", "只展示当前日志")
    w.finish("结束", total=50)
    assert w.elapsed() == 50 and w.step_durations() == (None, None, 7, None)
    w.set_steps([])
    assert not w.step_durations() and w.progress() == 0 and w.elapsed() == 0
    delete(w)
    app.processEvents()
    print("[通过] 重试、耗时汇总、窄栏、减少动效和空态")


if __name__ == "__main__":
    with checked_callbacks():
        main()
