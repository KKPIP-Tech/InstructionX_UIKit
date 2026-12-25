# -*- coding: utf-8 -*-
"""供离屏与真实窗口检查共用的 Qt 触摸序列和事件计数。"""

from PySide6.QtCore import QEvent, QObject
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QTabBar


def close_button(bar, index):
    return bar.tabButton(index, QTabBar.RightSide) or bar.tabButton(index, QTabBar.LeftSide)


class TouchProbe(QObject):
    """在 Qt 将触摸序列分派给控件之前计数，排除直接调用槽函数的情况。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.starts = self.moves = self.ends = self.extra_fingers = 0
        self.device = QTest.createTouchDevice()
        parent.windowHandle().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.TouchBegin:
            if event.pointCount() == 1:
                self.starts += 1
            else:
                self.extra_fingers += 1
        elif event.type() == QEvent.TouchUpdate:
            self.moves += 1
        elif event.type() == QEvent.TouchEnd:
            self.ends += 1
        return False

    def tap(self, widget, point):
        root = self.parent()
        assert widget.rect().contains(point), (widget, point, widget.rect())
        dest = widget.mapTo(root, point)
        assert root.rect().contains(dest)
        before = (self.starts, self.ends)
        QTest.touchEvent(root, self.device).press(0, dest, root).commit()
        QTest.qWait(10)
        QTest.touchEvent(root, self.device).release(0, dest, root).commit()
        QTest.qWait(10)
        assert (self.starts, self.ends) == (before[0] + 1, before[1] + 1)

    def drag_slider(self, widget, points):
        root = self.parent()
        sequence = QTest.touchEvent(root, self.device)
        before = (self.starts, self.moves, self.ends)
        log = []
        for i, point in enumerate(points):
            assert widget.rect().contains(point)
            target = widget.mapTo(root, point)
            action = sequence.press if i == 0 else sequence.move
            if i == len(points) - 1:
                action = sequence.release
            action(0, target, root).commit()
            QTest.qWait(5)
            log.append((widget.value(), widget.isSliderDown()))
        assert (self.starts, self.moves, self.ends) == (
            before[0] + 1, before[1] + len(points) - 2, before[2] + 1)
        assert [down for _, down in log] == [True] * (len(points) - 1) + [False]
        return [value for value, _ in log]
