# -*- coding: utf-8 -*-
"""校验自绘时钟的休眠、最小化恢复、强制静止和大步长反向。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from InstructionX_UIKit.components._motion import MotionMixin, Spring


class Probe(MotionMixin, QWidget):
    def __init__(self):
        super().__init__()
        self._init_motion()
        self.offset = Spring()
        self.frames = 0

    def _advance(self, dt):
        self.frames += 1
        return self.offset.advance(dt, self.reduced_motion())


def main():
    app = QApplication([])
    ThemeManager.instance().apply(app)
    motion = Spring()
    motion.target = 100
    assert motion.advance(0.025)
    first = motion.value
    motion.target = -100
    assert motion.advance(0.001) and motion.value > first
    for _ in range(30):
        motion.advance(5)
    assert motion.value == -100
    w = Probe()
    w.offset.target = 180
    w._wake()
    assert not w._frame_timer.isActive()
    for hide, show in ((w.hide, w.show), (w.showMinimized, w.showNormal)):
        w.show()
        wait_for_scene(lambda: w._active, "显示组件")
        before = w.frames
        w.offset.target += 100
        w._wake()
        wait_for_scene(lambda: w.frames > before, "启动动画")
        hide()
        wait_for_scene(lambda: not w._active, "停止帧时钟")
        frozen = (w.frames, w.offset.value)
        QTest.qWait(80)
        assert not w._frame_timer.isActive() and (w.frames, w.offset.value) == frozen
        show()
        wait_for_scene(lambda: w.frames > frozen[0], "重新开始更新")
        wait_for_scene(lambda: not w._frame_timer.isActive(), "弹簧收敛后休眠")
        assert w.offset.value == w.offset.target
    w.offset.target = -80
    w.set_reduced_motion(True)
    wait_for_scene(lambda: w.offset.value == -80, "省略过渡")
    assert not w._frame_timer.isActive()
    w.set_reduced_motion(False)
    delete(w)
    app.processEvents()
    print("[通过] 动效时钟反向、休眠、最小化恢复和立即销毁")


if __name__ == "__main__":
    with checked_callbacks():
        main()
