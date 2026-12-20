# -*- coding: utf-8 -*-
"""轻提示与通知共用的折行、堆叠定位和移除逻辑。"""

from functools import partial
from weakref import ref

from PySide6.QtCore import QEvent, QObject, Qt
from shiboken6 import isValid

# 优先按词折行，连续路径、文件名等超长单词允许在行内断开。
WRAP_FLAGS = Qt.TextWordWrap | Qt.TextWrapAnywhere


def _discard(active, item_ref, *_):
    """销毁信号发出时接收者本身可能已失效，只操作仍存活的同组窗口。"""
    item = item_ref()
    if item is None or item not in active:
        return
    active.remove(item)
    anchor = item._anchor
    if not isValid(anchor):
        return
    for other in tuple(active):
        if isValid(other) and other._anchor is anchor:
            _move(other, animate=True)


def _move(item, *, animate):
    """位置由最新的堆叠顺序决定，旧动画不能把窗口带回之前的空位。"""
    target = item._target_pos()
    slide = item._slide
    slide.stop()
    if animate and item.isVisible() and item.pos() != target:
        slide.setStartValue(item.pos())
        slide.setEndValue(target)
        slide.start()
    else:
        item.move(target)


class PopupStackEntry(QObject):
    """管理一个浮层在锚点上显示期间的位置和生命周期。"""

    def __init__(self, item):
        super().__init__(item)
        anchor = item._anchor
        self._window = anchor.window()
        anchor.installEventFilter(self)
        if anchor is not self._window:
            self._window.installEventFilter(self)
        # 调用方可能直接 deleteLater，不能只依赖 closeEvent。
        item.destroyed.connect(partial(_discard, item._active, ref(item)))

    def enter(self, offset):
        item = self.parent()
        item._active.append(item)
        target = item._target_pos()
        item.move(target + offset)
        item.setWindowOpacity(0.0)
        item._slide.setStartValue(item.pos())
        item._slide.setEndValue(target)
        item._slide.start()
        item._fade.setStartValue(0.0)
        item._fade.setEndValue(1.0)
        item._fade.start()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Move, QEvent.Resize):
            item = self.parent()
            if item.isVisible() and isValid(item._anchor):
                _move(item, animate=False)
        return False

    def remove(self):
        item = self.parent()
        item._slide.stop()
        item._fade.stop()
        if isValid(item._anchor):
            item._anchor.removeEventFilter(self)
        if isValid(self._window) and self._window is not item._anchor:
            self._window.removeEventFilter(self)
        _discard(item._active, ref(item))
