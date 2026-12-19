# -*- coding: utf-8 -*-
"""普通标签和工作区共用的触控标签栏，保留 Qt 的绘制与输入行为。"""

from PySide6.QtCore import QCoreApplication, QEvent, QSize, Qt
from PySide6.QtGui import QInputDevice, QMouseEvent
from PySide6.QtWidgets import QAbstractButton, QStyle, QTabBar, QTabWidget

from .theme import T
from .tokens import DENSITY_PROFILES


class _TabBar(QTabBar):
    """按密度扩展标题和 Qt 关闭按钮，宿主附加的自定义按钮仍由宿主负责。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("qt_tabwidget_tabbar")
        self.setDrawBase(False)
        self._last_touch = -1

    def _touch_target(self, event):
        if (self.property("density") == "touch" and event.button() == Qt.LeftButton
                and event.pointingDevice().type() == QInputDevice.DeviceType.TouchScreen):
            return self.tabAt(event.position().toPoint())
        return -1

    def mousePressEvent(self, event):
        self._last_touch = self._touch_target(event)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        # 触屏双击容差可大于一个短标题。跨标签连点仍应依次选择。
        index = self._touch_target(event)
        if index >= 0 and (index != self._last_touch or index != self.currentIndex()):
            press = QMouseEvent(
                QEvent.MouseButtonPress, event.position(), event.scenePosition(),
                event.globalPosition(), event.button(), event.buttons(), event.modifiers(),
                event.pointingDevice(),
            )
            press.setTimestamp(event.timestamp())
            self.mousePressEvent(press)
            event.setAccepted(press.isAccepted())
            return
        super().mouseDoubleClickEvent(event)

    def _close_button(self, index):
        for side in (QTabBar.LeftSide, QTabBar.RightSide):
            button = self.tabButton(index, side)
            if getattr(button, "_uik_tab_close", False):
                return side, button
        return None, None

    def _adopt_close(self, index):
        """仅在 Qt 新建默认按钮时记录，避免按当前平台的左右习惯推测。"""
        position = self.style().styleHint(QStyle.SH_TabBar_CloseButtonPosition, None, self)
        button = self.tabButton(index, QTabBar.ButtonPosition(position))
        if self.tabsClosable() and isinstance(button, QAbstractButton):
            button._uik_tab_close = True

    def remove_close_button(self, index):
        side, button = self._close_button(index)
        if button is not None:
            self.setTabButton(index, side, None)
            button.deleteLater()

    def _sync_close(self, index):
        _, button = self._close_button(index)
        if button is None:
            return False
        label = f"关闭标签 {self.tabText(index)}".strip()
        button.setAccessibleName(label)
        button.setToolTip(label)
        original = getattr(button, "_uik_close_constraints", None)
        if self.property("density") == "touch":
            if original is None:
                button._uik_close_constraints = (button.minimumSize(), button.maximumSize())
            side = DENSITY_PROFILES["touch"].hit_target
            button.setFixedSize(side, side)
            return True
        if original is not None:
            button.setMinimumSize(original[0])
            button.setMaximumSize(original[1])
            del button._uik_close_constraints
            button.resize(button.sizeHint())
            return True
        return False

    def _relayout(self):
        # QTabBar 缓存各项尺寸。通知样式变化可同时刷新命中、按钮位置和父布局。
        QCoreApplication.sendEvent(self, QEvent(QEvent.StyleChange))
        self.updateGeometry()

    def event(self, event):
        handled = super().event(event)
        if event.type() == QEvent.DynamicPropertyChange and bytes(event.propertyName()) == b"density":
            for index in range(self.count()):
                self._sync_close(index)
            self._relayout()
        return handled

    def tabInserted(self, index):
        super().tabInserted(index)
        self._adopt_close(index)
        if self._sync_close(index):
            self._relayout()

    def tabSizeHint(self, index):
        size = super().tabSizeHint(index)
        if self.property("density") != "touch":
            return size
        side = DENSITY_PROFILES["touch"].hit_target
        _, close = self._close_button(index)
        length = side if close is None else 2 * side + int(T("space.1"))
        vertical = self.shape() in (
            QTabBar.RoundedWest, QTabBar.RoundedEast, QTabBar.TriangularWest, QTabBar.TriangularEast,
        )
        return size.expandedTo(QSize(side, length) if vertical else QSize(length, side))


class _TabContainer(QTabWidget):
    """与 QTabWidget 的标题更新、运行中启用关闭按钮保持同步。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setTabBar(_TabBar(self))

    def setTabText(self, index, text):
        super().setTabText(index, text)
        if isinstance(self.tabBar(), _TabBar) and 0 <= index < self.count():
            self.tabBar()._sync_close(index)

    def setTabsClosable(self, closable):
        changed = bool(closable) != self.tabsClosable()
        super().setTabsClosable(closable)
        bar = self.tabBar()
        if changed and closable and isinstance(bar, _TabBar):
            for index in range(self.count()):
                bar._adopt_close(index)
                bar._sync_close(index)
            bar._relayout()
