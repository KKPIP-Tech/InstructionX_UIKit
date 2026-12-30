# -*- coding: utf-8 -*-
"""面向测试窗口的定向输入、屏幕选择和关闭检查。"""

from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from InstructionX_UIKit._screen import window_screen
from tests.perf.qt_frame_probe import position_window


def passive(window):
    """不申请焦点，宿主忽略真实输入。"""
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.setWindowFlag(Qt.WindowTransparentForInput)
    window.setWindowFlag(Qt.WindowDoesNotAcceptFocus)


def passive_render_window(window):
    """隔离不应被抢焦中断或触发额外绘制的测试，不用于真实窗口管理手势。"""
    passive(window)
    if QApplication.platformName() == "xcb":
        # 部分 X11 管理器仍会激活无焦点窗口，引发 WindowDeactivate 和二次曝光。
        window.setWindowFlag(Qt.X11BypassWindowManagerHint)


def distinct_screen_indices(app):
    """每种屏幕缩放至少测一次。避免窗口销毁后继续持有失效的 QScreen 包装。"""
    seen = set()
    for index in range(len(app.screens())):
        dpr = app.screens()[index].devicePixelRatio()
        if dpr not in seen:
            seen.add(dpr)
            yield index
    assert seen, "没有可用的图形桌面"


def expose(window, screen, width, height):
    position_window(window, screen, width, height)
    window.show()
    assert QTest.qWaitForWindowExposed(window, 2500), "窗口未实际显示"
    QTest.qWait(50)
    if window.size().toTuple() != (width, height):
        position_window(window, screen, width, height)
        QTest.qWait(50)
    assert window_screen(window) is screen and window.windowHandle().isExposed()
    assert window.size().toTuple() == (width, height)


def send_mouse(target, kind, position):
    """在每次动作时按新的窗口坐标换算局部坐标，避免移动系统指针。"""
    point = QPointF(position)
    event = QMouseEvent(
        kind, target.mapFromGlobal(point), target.window().mapFromGlobal(point), point,
        Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton,
        Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton, Qt.NoModifier,
    )
    QApplication.sendEvent(target, event)


def dispose(window):
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()
    assert not isValid(window), "窗口未释放"
