# -*- coding: utf-8 -*-
"""用被动真实窗口核对加载动画随窗口最小化、切页和更换宿主暂停。"""

import os
from pathlib import Path
import sys
import time

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 组件动画窗口检查需要真实桌面")
    sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QAbstractAnimation, QCoreApplication, QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStackedWidget, QVBoxLayout, QWidget
from shiboken6 import isValid

from InstructionX_UIKit.components import Button
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive


def host():
    root = QWidget()
    passive(root)
    root.resize(360, 210)
    layout = QVBoxLayout(root)
    stack = QStackedWidget(root)
    layout.addWidget(stack)
    return root, stack


def wait_until(condition, timeout_ms):
    deadline = time.monotonic() + timeout_ms / 1000
    while not condition() and time.monotonic() < deadline:
        QTest.qWait(12)
    return condition()


def minimize(root):
    root.showMinimized()
    assert wait_until(root.isMinimized, 1800)
    QTest.qWait(100)


def restore(root):
    root.showNormal()
    assert QTest.qWaitForWindowExposed(root, 2500)
    assert wait_until(lambda: not root.isMinimized(), 1800)
    QTest.qWait(100)


def check_button():
    first, stack = host()
    second, other = host()
    button = Button("确认", variant="primary", loading=True)
    stack.addWidget(button)
    stack.addWidget(QWidget(stack))
    animation = button._spin

    def frozen():
        assert animation.state() == QAbstractAnimation.Paused
        stamp = animation.currentTime()
        QTest.qWait(140)
        assert animation.currentTime() == stamp
        return stamp

    def moving(previous):
        assert wait_until(
            lambda: animation.state() == QAbstractAnimation.Running
            and animation.currentTime() > previous, 1200)

    try:
        assert animation.state() == QAbstractAnimation.Stopped
        restore(first)
        moving(0)
        minimize(first)
        previous = frozen()
        restore(first)
        moving(previous)
        stack.setCurrentIndex(1)
        previous = frozen()
        assert button._spin_activity._window_ref is None
        minimize(first)
        restore(first)
        assert frozen() == previous
        stack.setCurrentIndex(0)
        moving(previous)
        stack.removeWidget(button)
        other.addWidget(button)
        restore(second)
        moving(previous)
        assert button._spin_activity._window_ref() is second
        minimize(first)
        moving(animation.currentTime())
        minimize(second)
        frozen()
        button.set_loading(False)
        restore(second)
        assert animation.state() == QAbstractAnimation.Stopped
        assert button._spin_activity._window_ref is None
        button.set_loading(True)
        moving(0)
        button.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        assert not isValid(button) and not isValid(animation)
        minimize(second)
        restore(second)
        print("[通过] 真实窗口加载按钮切页、最小化、换宿主、停载与销毁")
    finally:
        dispose(second)
        dispose(first)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        check_button()
