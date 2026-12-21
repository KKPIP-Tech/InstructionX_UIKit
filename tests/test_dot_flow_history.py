# -*- coding: utf-8 -*-
"""点阵任务流等宽上收、折叠与大量步骤滚动。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget
from shiboken6 import delete

from InstructionX_UIKit.components import DotFlow
from InstructionX_UIKit.theme import T, ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    host = QWidget()
    host.setAttribute(Qt.WA_ShowWithoutActivating)
    host.resize(670, 660)
    layout = QVBoxLayout(host)
    w = DotFlow([f"步骤 {i + 1}" for i in range(32)], parent=host)
    layout.addWidget(w)
    layout.addStretch()
    host.show()
    w.set_step(0)
    for _ in range(3):
        w.advance(elapsed=2.25)
    w.set_paused(True)
    wait_for_scene(lambda: not w._frame_timer.isActive(), "三步历史")
    assert not w._fold.isVisible() and not w.history_expanded()
    assert w._history_area.height() == 3 * w._row_height()
    boxes = []
    draw = w._panel
    def capture(painter, rect, fill, pen):
        boxes.append(rect)
        draw(painter, rect, fill, pen)
    w._panel = capture
    w.grab()
    w._panel = draw
    history = [r for r in boxes if r.top() < w._history_area.bottom()]
    assert len(history) == 3 and len({(r.left(), r.right()) for r in history}) == 1
    assert history[0].left() == T("space.1") and history[0].width() == boxes[-1].width()
    w.advance(elapsed=3.5)
    w.set_paused(True)
    wait_for_scene(lambda: w._fold.isVisible() and not w._frame_timer.isActive(), "第四步折叠")
    assert w._history_area.height() == 3 * w._row_height()
    changes = []
    w.history_expanded_changed.connect(changes.append)
    QTest.keyClick(w._fold, Qt.Key_Space)
    wait_for_scene(lambda: w.history_expanded() and not w._frame_timer.isActive(), "键盘展开")
    assert w._history_area.height() == 4 * w._row_height()
    snapshot = w.step_durations()
    w._fold.click()
    wait_for_scene(lambda: not w._frame_timer.isActive(), "收回")
    assert changes == [True, False] and w.step_durations() == snapshot
    print("[通过] 等宽上收、三步边界、键盘展开与折叠")
    w.set_reduced_motion(True)
    for i in range(22):
        w.advance(elapsed=i / 10)
    w.set_history_expanded(True)
    QTest.qWait(80)
    assert w._scroll.isVisible() and w._history_area.height() == w._row_height() * 10
    assert w._scroll.maximum() == 16 * w._row_height()
    w._scroll.setValue(17)
    for value in range(501):
        w.set_progress(value / 500, elapsed=value / 100)
    assert w.progress() == 1 and w.current_step() == 26 and w.status() == "running"
    theme.toggle()
    QTest.qWait(50)
    assert w._scroll.value() == 17 and w.history_expanded()
    w.set_step(2, progress=0.35)
    assert not w._fold.isVisible() and not w._scroll.isVisible() and not w.history_expanded()
    assert changes == [True, False, True, False]
    w.reset()
    assert w._history_area.height() == 0
    w.set_steps(["单步"])
    w.set_step(0)
    w.finish()
    assert not w._fold.isVisible()
    delete(host)
    theme.toggle()
    app.processEvents()
    print("[通过] 滚动回看、实时更新、切换主题、回退、重置及销毁")


if __name__ == "__main__":
    with checked_callbacks():
        main()
