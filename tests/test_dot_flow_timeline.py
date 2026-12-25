# -*- coding: utf-8 -*-
"""点阵任务流横向时间线的视图切换、跟随与实时状态。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QHelpEvent, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QToolTip, QVBoxLayout, QWidget
from shiboken6 import delete

from InstructionX_UIKit.components import DotFlow
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene


def snapshot(flow):
    return (flow.status(), flow.current_step(), flow.progress(), flow.elapsed(),
            flow.is_paused(), flow.log(), flow.step_durations(), flow.history_expanded())


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    host = QWidget()
    host.setAttribute(Qt.WA_ShowWithoutActivating)
    host.resize(430, 630)
    layout = QVBoxLayout(host)
    w = DotFlow(presentation="timeline", reduced_motion=True, parent=host)
    layout.addWidget(w)
    layout.addStretch()
    host.show()
    QTest.qWait(60)
    assert w.presentation() == "timeline" and w._history_area.isEmpty()
    try:
        w.set_presentation("未知")
    except ValueError:
        pass
    else:
        raise AssertionError("应拒绝无效展示方式")
    w.set_steps([f"步骤 {i + 1} <明细>" for i in range(1000)])
    w.set_step(0)
    for i in range(6):
        w.advance(elapsed=1.2 + i / 10)
    w.set_paused(True)
    w.set_history_expanded(True)
    w.set_progress(0.2, elapsed=2)
    w.set_log("正在执行", "09:12")
    wait_for_scene(lambda: w._track.isVisible() and w._track.value() > 0, "横向跟随")
    assert not w._fold.isVisible() and not w._scroll.isVisible()
    before = snapshot(w)
    start = w.grab().toImage()
    w.set_presentation("stack")
    wait_for_scene(lambda: w._fold.isVisible() and not w._track.isVisible(), "还原记录")
    assert snapshot(w) == before and w._fold.isChecked()
    w.set_presentation("timeline")
    wait_for_scene(lambda: w._track.isVisible(), "恢复横向")
    assert snapshot(w) == before
    w.set_progress(0.9, elapsed=9)
    assert w.grab().toImage() != start
    print("[通过] 切换等宽和横向保留原任务与展开状态，实时进度驱动绘制")

    bar = w._track
    QTest.keyClick(bar, Qt.Key_Home)
    assert bar.value() == 0
    pos = QPoint(40, 24)
    event = QWheelEvent(QPointF(pos), QPointF(w.mapToGlobal(pos)), QPoint(), QPoint(-120, 0),
                        Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    app.sendEvent(w, event)
    assert event.isAccepted() and bar.value() == bar.singleStep()
    app.sendEvent(w, QHelpEvent(QEvent.ToolTip, pos, w.mapToGlobal(pos)))
    assert "步骤 2" in QToolTip.text() and "<明细>" not in QToolTip.text()
    QToolTip.hideText()
    old = bar.value()
    for i in range(201):
        w.set_progress(i / 200)
        w.set_log(str(i))
    theme.toggle()
    QTest.qWait(50)
    assert bar.value() == old and w.current_step() == 6 and w.status() == "running"
    w.advance()
    assert bar.value() > old
    w.set_step(998, progress=0.79)
    w.fail("停止")
    assert w.status() == "failed" and bar.value() == bar.maximum()
    failed = w.grab().toImage()
    w.set_step(998)
    w.advance()
    w.advance(elapsed=1.25)
    assert w.status() == "done" and w.grab().toImage() != failed
    w.reset()
    assert bar.value() == 0 and not w.history_expanded()
    w.set_steps(["单步"])
    app.processEvents()
    assert not bar.isVisible() and w._history_area.width() == w._stride
    delete(host)
    theme.toggle()
    app.processEvents()
    print("[通过] 千步回看、滚轮、标题提示、主题、失败、重试与结束")


if __name__ == "__main__":
    with checked_callbacks():
        main()
