# -*- coding: utf-8 -*-
"""用被动真实窗口核对加载动画与轮播随窗口最小化、切页和更换宿主暂停。"""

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

from InstructionX_UIKit.components import Button, Carousel, Skeleton, Spinner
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


def check_indicators():
    root, pages = host()
    panel = QWidget(pages)
    layout = QVBoxLayout(panel)
    spinner, skeleton = Spinner(), Skeleton()
    controls = (spinner, skeleton)
    for control in controls:
        layout.addWidget(control)
    pages.addWidget(panel)
    pages.addWidget(QWidget(pages))
    frames = [0, 0]

    def record(i):
        frames[i] += 1

    spinner._timer.timeout.connect(lambda: record(0))
    skeleton._timer.timeout.connect(lambda: record(1))

    def still():
        before = list(frames)
        assert not any(w._timer.isActive() for w in controls)
        QTest.qWait(150)
        assert frames == before

    def moving():
        before = list(frames)
        assert wait_until(lambda: all(cur > old for cur, old in zip(frames, before)), 1200)

    try:
        still()
        restore(root)
        moving()
        minimize(root)
        still()
        assert spinner.is_spinning() and skeleton.is_active()
        for control in controls:
            control.start()
        still()
        restore(root)
        moving()
        pages.setCurrentIndex(1)
        still()
        assert all(w._activity._window_ref is None for w in controls)
        pages.setCurrentIndex(0)
        moving()
        minimize(root)
        spinner.set_spinning(False)
        skeleton.set_active(False)
        restore(root)
        still()
        assert not spinner.is_spinning() and not skeleton.is_active()
        for control in controls:
            control.start()
        moving()
        root.hide()
        still()
        print("[通过] 指示器与骨架屏在最小化和切页时暂停，恢复不覆盖主动停用")
    finally:
        dispose(root)
    assert not any(isValid(w) for w in controls)


def check_carousel():
    root, pages = host()
    carousel = Carousel(autoplay=140)
    pages.addWidget(carousel)
    pages.addWidget(QWidget(pages))
    seen = []
    carousel.currentChanged.connect(seen.append)
    carousel.add_page(QWidget(carousel))

    def still():
        assert not carousel._timer.isActive() and not carousel._hover_check.isActive()
        index = carousel.current_index()
        changes = len(seen)
        animation = carousel._anim
        stamp = animation.currentTime() if animation is not None else None
        QTest.qWait(220)
        assert changes == len(seen) and index == carousel.current_index()
        if animation is not None:
            assert stamp == animation.currentTime()

    def playing():
        changes = len(seen)
        carousel._set_hover(False)
        assert wait_until(lambda: len(seen) > changes, 1500)
        assert carousel._timer.isActive()

    try:
        still()
        restore(root)
        still()
        carousel.add_page(QWidget(carousel))
        playing()
        minimize(root)
        still()
        carousel.set_autoplay(120)
        still()
        restore(root)
        playing()
        carousel._set_hover(True)
        index = carousel.current_index()
        QTest.qWait(250)
        assert carousel.current_index() == index and not carousel._timer.isActive()
        carousel._set_hover(False)
        pages.setCurrentIndex(1)
        still()
        carousel.set_autoplay(0)
        pages.setCurrentIndex(0)
        assert wait_until(lambda: carousel._anim.state() == QAbstractAnimation.Stopped, 1200)
        still()
        carousel.next()
        transition = carousel._anim
        transition.setCurrentTime(transition.duration() // 4)
        pages.setCurrentIndex(1)
        assert transition.state() == QAbstractAnimation.Paused
        still()
        root.resize(440, 256)
        pages.setCurrentIndex(0)
        assert wait_until(lambda: transition.state() == QAbstractAnimation.Stopped, 1200)
        assert carousel.page(carousel.current_index()).geometry() == carousel._viewport.rect()
        assert sum(p.isVisible() for p in carousel._pages) == 1
        minimize(root)
        carousel.set_autoplay(120)
        carousel.set_autoplay(0)
        restore(root)
        still()
        print("[通过] 走马灯自动翻页、悬停、切页、最小化、滑动恢复和尺寸变化")
    finally:
        dispose(root)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        check_button()
        check_indicators()
        check_carousel()
