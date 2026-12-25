# -*- coding: utf-8 -*-
"""无边框窗口的手动拖动回退。系统支持窗口手势时先使用 startSystemMove。"""

from PySide6.QtCore import QPointF, QRectF, QSize
from PySide6.QtGui import QGuiApplication

from ._screen import window_screen


def _displacement(handle, screen, pointer: QPointF, anchor: QPointF, size: QSize, *, switched: bool):
    # 两块屏幕的全局逻辑坐标可能不连续。由 Qt 先经过原生坐标映射，
    # 再在同一个窗口局部坐标系内求位移。
    delta = handle.mapFromGlobal(pointer) - anchor
    if screen is None or delta.isNull():
        return delta.toPoint()
    center = QPointF(size.width() / 2, size.height() / 2)
    projected = center + delta
    area = QRectF(screen.geometry())
    point = QPointF(handle.position()) + projected
    if area.adjusted(1, 1, -1, -1).contains(point):
        return delta.toPoint()
    # 中心恰在边界时按下一像素识别相邻显示器，避免系统取整后往返切屏。
    probe = QPointF(projected)
    if point.x() <= area.left() + 1:
        probe.setX(probe.x() - 2)
    elif point.x() >= area.right() - 1:
        probe.setX(probe.x() + 2)
    if point.y() <= area.top() + 1:
        probe.setY(probe.y() - 2)
    elif point.y() >= area.bottom() - 1:
        probe.setY(probe.y() + 2)
    other = QGuiApplication.screenAt(handle.mapToGlobal(probe).toPoint())
    if other is None or screen is other:
        return delta.toPoint()
    ratio = other.devicePixelRatio() / screen.devicePixelRatio()
    if ratio == 1:
        return delta.toPoint()

    # 从标题栏边缘拖动时，换屏后的窗口中心可能立即落回原屏。
    # 用两种缩放下中心的中点决定归属，避免同一次移动来回切换屏幕。
    # 同一物理点往返取整可能相差一个逻辑像素，在边界保留这一个像素。
    middle = point + (center - anchor) * ((ratio - 1) / 2)
    if switched or area.adjusted(-1, -1, 1, 1).contains(middle):
        bounded = QPointF(min(max(point.x(), area.left() + 1), area.right() - 1),
                          min(max(point.y(), area.top() + 1), area.bottom() - 1))
        delta += bounded - point
    return delta.toPoint()


def move_frameless(window, pointer: QPointF, anchor: QPointF, size: QSize) -> None:
    """在手动拖动期间维持按下时的逻辑大小与局部锚点。"""
    handle = window.windowHandle()
    if handle is None:
        window.move((pointer - anchor).toPoint())
        return
    # 跨屏时 QWidget.setGeometry 会按目标矩形再次选择屏幕，处在逻辑
    # 空隙时可能连续放大或缩小。改用当前窗口的原生边框位置，只在
    # 屏幕实际切换后按新比例再定位一次，不创建窗口或强制重绘。
    for switched in (False, True):
        screen = window_screen(handle)
        dpr = handle.devicePixelRatio()
        delta = _displacement(handle, screen, pointer, anchor, size, switched=switched)
        if handle.size() != size:
            handle.resize(size)
        if not delta.isNull():
            handle.setFramePosition(handle.framePosition() + delta)
        if handle.devicePixelRatio() == dpr:
            return
    if handle.size() != size:
        handle.resize(size)
