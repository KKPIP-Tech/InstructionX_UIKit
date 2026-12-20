# -*- coding: utf-8 -*-
"""逐帧核对浮层入场、宿主变化、堆叠和中断清理。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QAbstractAnimation, QEvent, QPoint
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid

from InstructionX_UIKit.components import Message, Notification
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def advance(animation, percent):
    animation.setCurrentTime(animation.duration() * percent // 100)


def flush():
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()


def check_stack(cls):
    host = QWidget()
    host.setGeometry(40, 50, 580, 430)
    host.show()
    flush()

    def create():
        if cls is Message:
            return Message.info(host, "提示", duration=0)
        return Notification.info(host, "提示", "内容", duration=0)

    first, second = create(), create()
    timer = second._dismiss_timer if cls is Message else second._timer
    assert not timer.isActive()
    start, end = second.pos(), second._target_pos()
    assert start != end and end.y() > first._target_pos().y()
    advance(second._slide, 40)
    advance(second._fade, 40)
    assert 0 < second.windowOpacity() < 1
    assert 0 < (second.pos() - end).manhattanLength() < (start - end).manhattanLength()
    first.close()
    assert first not in cls._active
    assert first._fade.state() == first._slide.state() == QAbstractAnimation.Stopped
    advance(second._slide, 100)
    advance(second._fade, 100)
    assert second.pos() == second._target_pos() and second.y() < end.y()
    assert second.windowOpacity() == 1
    before = second.pos()
    host.move(host.pos() + QPoint(20, 12))
    host.resize(host.width() + 40, host.height())
    flush()
    assert second.pos() == second._target_pos() and second.pos() != before
    third = create()
    second.deleteLater()
    flush()
    assert not isValid(second) and cls._active == [third]
    advance(third._slide, 100)
    advance(third._fade, 100)
    assert third.pos() == third._target_pos()
    third.dismiss()
    advance(third._fade, 40)
    assert 0 < third.windowOpacity() < 1
    advance(third._fade, 100)
    assert not cls._active and not third.isVisible()
    current = create()
    host.deleteLater()
    flush()
    flush()
    assert not cls._active and not isValid(current)
    print(f"[通过] {cls.__name__} 淡入淡出、宿主随动、入场中重排、关闭和直删")


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    check_stack(Message)
    check_stack(Notification)


if __name__ == "__main__":
    with checked_callbacks():
        main()
