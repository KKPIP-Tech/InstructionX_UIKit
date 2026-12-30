# -*- coding: utf-8 -*-
"""原生长按输入与信号。只控制单调时钟和刷新时点，按键、取消与宿主回调均经过真实组件。"""

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFocusEvent, QKeyEvent
from PySide6.QtTest import QSignalSpy, QTest

from InstructionX_UIKit.components.hold_to_button import HoldToButton
from tests.formal.protocol import Scenario
from tests.perf.qt_window_check import wait_for_scene
from tests.perf.qt_workspace import dispose, passive
from tests.test_invariant_actions import APP, Elapsed

KEYS = {2: Qt.Key_Space, 3: Qt.Key_Enter, 4: Qt.Key_Return}
PHASE = {"idle": 0, "holding": 1, "release": 2, "done": 3}


def samples():
    for wait, remaining in ((0, 400), (120, 600), (240, 800)):
        for delta in (-1, 0):
            yield Scenario(f"中止后等待 {wait} 毫秒续按，阈值偏差 {delta}",
                           [[0, 0, 800], [1, 1, 0], [3, 400], [2, 1, 400],
                            [1, 2, wait], [2, 2, remaining + delta]])
    for i, reason in enumerate(("按下 Esc", "失焦", "窗口停用")):
        yield Scenario(reason+"后换键，旧鼠标释放",
                       [[0, 0, 800], [1, 1, 0], [3, 400], [4, i], [1, 2, 0], [2, 1, 799],
                        [2, 2, 799], [5], [1, 4, 0], [2, 4, 800]])
    for cb, action in enumerate(("正常完成", "进度回调抢先重置", "确认回调重置")):
        yield Scenario(action+"随后再收到释放",
                       [[1, cb, 800], [1, 2, 0], [6], [3, 800], [2, 2, 801], [2, 2, 801]])
    yield Scenario("鼠标保持期间空格和重复按键不抢占",
                   [[0, 0, 800], [1, 1, 0], [1, 2, 0], [6], [2, 2, 450], [2, 1, 800]])
    yield Scenario("错过绘制帧仍按真实经过的时间确认",
                   [[0, 0, 617], [1, 3, 0], [2, 3, 617], [2, 3, 700]])


def observe(events):
    reduced, cb, duration = events[0]
    host = HoldToButton(text="确认", duration=duration, reduced_motion=bool(reduced))
    try:
        passive(host)
        host.resize(480, host.sizeHint().height())
        host.show()
        wait_for_scene(host.isVisible, "等待长按按钮")
        APP.processEvents()
        button = host.button()
        clock = button._clock = Elapsed()
        done, cancelled = QSignalSpy(host.confirmed), QSignalSpy(host.canceled)
        if cb == 1:
            def reset_on_full(value):
                if value == 1:
                    host.reset()
            button.progress_changed.connect(reset_on_full)
        if cb == 2:
            host.confirmed.connect(host.reset)
        trace = []
        for event in [None, *events[1:]]:
            match event:
                case None:
                    pass
                case [1, device, wait]:
                    if host.phase() == "release":
                        clock.elapsed_ms = wait
                    if device == 1:
                        QTest.mousePress(button, Qt.LeftButton)
                    else:
                        QTest.keyPress(button, KEYS[device])
                case [2, device, elapsed]:
                    if host.phase() == "holding":
                        clock.elapsed_ms = elapsed
                    if device == 1:
                        QTest.mouseRelease(button, Qt.LeftButton)
                    else:
                        QTest.keyRelease(button, KEYS[device])
                case [3, elapsed]:
                    clock.elapsed_ms = elapsed
                    button._advance(0.016)
                case [4, 0]:
                    QTest.keyClick(button, Qt.Key_Escape)
                case [4, 1]:
                    APP.sendEvent(button, QFocusEvent(QEvent.FocusOut))
                case [4, 2]:
                    APP.sendEvent(button, QEvent(QEvent.WindowDeactivate))
                case [5]:
                    host.reset()
                case [6]:
                    for event_type in (QEvent.KeyPress, QEvent.KeyRelease):
                        APP.sendEvent(button, QKeyEvent(event_type, Qt.Key_Space, Qt.NoModifier, " ", True))
                case _:
                    raise ValueError(f"未知按住操作 {event}")
            phase = PHASE[host.phase()]
            if phase in (0, 3):
                assert host.progress() == float(phase == 3)
            assert 0 <= host.progress() <= 1
            trace.append([phase, int(button.isDown()), done.count(), cancelled.count()])
        return trace
    finally:
        dispose(host)


def violation(observed):
    for previous, current in zip(observed, observed[1:]):
        delta = current[2] + current[3] - previous[2] - previous[3]
        if delta not in (0, 1) or (delta and previous[1] != 1):
            raise AssertionError("未按下或同一操作产生多次终态信号")
    return ""
